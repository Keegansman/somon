"""Overlay protocol and hidden-window checks; no test displays an overlay."""
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import queue
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import zlib

import notifications
import overlay
import overlay_worker
from test_notifications import FakeProcess


ROOT = Path(__file__).resolve().parents[1]


def purchase_item(**changes):
    item = {'id': 1001, 'name': 'Botas', 'cost': 300, 'missing_gold': 0,
            'affordable': True, 'icon_ref': 'item-1001-0123456789abcdef.png'}
    item.update(changes)
    return item


def small_png(width=1, height=1):
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress((b'\x00' + b'\x00\x80\xff\xff' * width) * height)) + chunk(b'IEND', b''))


class OverlayWorkerProtocolTests(unittest.TestCase):
    def packet(self, **changes):
        packet = {
            'type': 'notify', 'id': '1', 'title': 'Vida', 'body': 'Vida baixa.',
            'kind': 'health', 'created_at': 1000.0,
        }
        packet.update(changes)
        return json.dumps(packet)

    def test_invalid_timestamps_cannot_enter_the_worker_queue(self):
        invalid = [True, False, None, '1000', float('nan'), float('inf'), float('-inf'), 1005.1]
        with patch.object(overlay_worker.time, 'time', return_value=1000.0):
            for value in invalid:
                with self.subTest(timestamp=value), self.assertRaises(ValueError):
                    overlay_worker._parse_packet(self.packet(created_at=value))
            valid = overlay_worker._parse_packet(self.packet(created_at=1000.0))
        self.assertEqual(valid['created_at'], 1000.0)

    def test_json_text_is_sanitized_and_bounded_without_interpreting_commands(self):
        text = '$(whoami); <toast> & "aspas" `comando`'
        parsed = overlay_worker._parse_packet(self.packet(
            title=' \x00Vida\n\u202e ', body=text + '\x00\ud800\u202e', kind='unknown',
        ))
        self.assertEqual(parsed['title'], 'Vida')
        self.assertEqual(parsed['body'], text)
        self.assertEqual(parsed['kind'], 'info')
        self.assertEqual(parsed['monitor'], 'primary')
        self.assertEqual(overlay_worker._parse_packet(self.packet(monitor='active'))['monitor'], 'active')
        self.assertEqual(overlay_worker._parse_packet(self.packet(monitor='secondary'))['monitor'], 'secondary')
        bounded = overlay_worker._parse_packet(self.packet(title='á' * 150, body='😀\ud800' * 600))
        self.assertEqual(bounded['title'], 'á' * 100)
        self.assertEqual(bounded['body'], '😀' * 500)

    def test_only_explicit_preview_packets_bypass_game_focus(self):
        self.assertNotIn('preview', overlay_worker._parse_packet(self.packet()))
        self.assertTrue(overlay_worker._parse_packet(self.packet(preview=True))['preview'])
        purchase = self.packet(type='purchase', gold=500, items=[purchase_item()], preview=True)
        self.assertTrue(overlay_worker._parse_packet(purchase)['preview'])
        for invalid in (1, 'true', None):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                overlay_worker._parse_packet(self.packet(preview=invalid))

    def test_duration_defaults_to_six_and_accepts_only_integers_from_two_to_eight(self):
        self.assertEqual(overlay_worker._parse_packet(self.packet())['duration_seconds'], 6)
        for duration in (2, 3, 8):
            with self.subTest(duration=duration):
                parsed = overlay_worker._parse_packet(self.packet(duration_seconds=duration))
                self.assertEqual(parsed['duration_seconds'], duration)
        for duration in (None, True, False, -1, 0, 1, 9, 3.0, '3', [], {}, float('nan')):
            with self.subTest(invalid=duration):
                parsed = overlay_worker._parse_packet(self.packet(duration_seconds=duration))
                self.assertEqual(parsed['duration_seconds'], 6)

    def test_transparency_defaults_and_strict_percent_to_native_alpha(self):
        self.assertEqual(overlay_worker._parse_packet(self.packet())['transparency'], 20)
        for value, alpha in ((0, 255), (20, 204), (50, 128), (80, 51)):
            with self.subTest(value=value):
                self.assertEqual(overlay_worker._parse_packet(self.packet(transparency=value))['transparency'], value)
                purchase = overlay_worker._parse_packet(self.packet(type='purchase', gold=1, items=[purchase_item()], transparency=value))
                self.assertEqual(purchase['transparency'], value)
                self.assertEqual(overlay_worker._transparency_alpha(value), alpha)
        for value in (None, True, False, -1, 81, 20.0, '20', [], {}, float('nan')):
            for command in ('notify', 'purchase'):
                with self.subTest(value=value, command=command), self.assertRaises(ValueError):
                    overlay_worker._parse_packet(self.packet(type=command, gold=1, items=[purchase_item()], transparency=value))

    def test_appearance_control_is_bounded_validated_and_not_a_notice(self):
        value = {'type': 'appearance', 'transparency': 0, 'purchase_transparency': 80}
        self.assertEqual(overlay_worker._parse_packet(json.dumps(value)), value)
        for key in ('transparency', 'purchase_transparency'):
            for invalid in (None, True, -1, 81, 20.0, '20', []):
                with self.subTest(key=key, value=invalid), self.assertRaises(ValueError):
                    overlay_worker._parse_packet(json.dumps(dict(value, **{key: invalid})))
        with patch.object(overlay_worker, '_emit') as emit:
            inbox = overlay_worker._Inbox()
            notice = overlay_worker._parse_packet(self.packet())
            inbox.put(notice)
            inbox.put(value)
            inbox.put(dict(value, transparency=40))
            self.assertEqual(inbox.take(), notice)
            self.assertEqual(inbox.take()['transparency'], 40)
            self.assertIsNone(inbox.take())
            emit.assert_not_called()
            inbox.put(value)
            inbox.put({'type': 'clear'})
            self.assertEqual(inbox.take(), {'type': 'clear'})
            self.assertIsNone(inbox.take())

    def test_matchup_kind_is_preserved_and_unknown_kinds_still_fall_back(self):
        parsed = overlay_worker._parse_packet(self.packet(kind='matchup'))
        self.assertEqual(parsed['kind'], 'matchup')
        for value in ('unsupported', [], True, None):
            with self.subTest(kind=value):
                parsed = overlay_worker._parse_packet(self.packet(kind=value))
                self.assertEqual(parsed['kind'], 'info')

    def test_purchase_payload_is_compact_sanitized_and_has_no_paths(self):
        packet = self.packet(type='purchase', gold=1234, items=[purchase_item(name=' \x00Botas\u202e ')], monitor='active')
        parsed = overlay_worker._parse_packet(packet)
        self.assertEqual(parsed['type'], 'purchase')
        self.assertEqual(parsed['gold'], 1234)
        self.assertEqual(parsed['monitor'], 'active')
        self.assertEqual(parsed['items'][0]['name'], 'Botas')
        self.assertEqual(parsed['items'][0]['icon_ref'], 'item-1001-0123456789abcdef.png')
        for reference in ('../item-1001-0123456789abcdef.png', r'C:\item-1001-0123456789abcdef.png',
                          '/item-1001-0123456789abcdef.png', 'item-1002-0123456789abcdef.png',
                          'item-1001-0123456789ABCDEF.png', 'data:image/png;base64,123'):
            with self.subTest(reference=reference):
                parsed = overlay_worker._parse_packet(self.packet(type='purchase', gold=1, items=[purchase_item(icon_ref=reference)]))
                self.assertIsNone(parsed['items'][0]['icon_ref'])
        maximum = self.packet(type='purchase', gold=1000000, items=[purchase_item(name='😀' * 100)] * 3)
        normalized = overlay_worker._parse_packet(maximum)
        self.assertLess(len(json.dumps(normalized, ensure_ascii=False).encode('utf-8')), overlay_worker.MAX_LINE)

    def test_purchase_invalid_numbers_items_and_timestamps_fail_closed(self):
        for gold in (True, -1, 1000001, 1.0, '2', None, float('nan')):
            with self.subTest(gold=gold), self.assertRaises(ValueError):
                overlay_worker._parse_packet(self.packet(type='purchase', gold=gold, items=[purchase_item()]))
        for items in ([], None, {}, [purchase_item()] * (overlay_worker.MAX_PURCHASE_STEPS + 1), [None], [purchase_item(id=True)],
                      [purchase_item(cost=-1)], [purchase_item(missing_gold=301)],
                      [purchase_item(affordable=1)], [purchase_item(needs_slot='yes')]):
            with self.subTest(items=items), self.assertRaises(ValueError):
                overlay_worker._parse_packet(self.packet(type='purchase', gold=1, items=items))
        for timestamp in (True, None, float('inf'), float('nan')):
            with self.subTest(timestamp=timestamp), self.assertRaises(ValueError):
                overlay_worker._parse_packet(self.packet(type='purchase', gold=1, items=[purchase_item()], created_at=timestamp))
        blocked = overlay_worker._purchase_items([purchase_item(needs_slot=True), purchase_item(missing_gold=1)])
        self.assertTrue(blocked[0]['needs_slot'])
        self.assertFalse(blocked[0]['affordable'])
        self.assertFalse(blocked[1]['affordable'])

    def test_purchase_clear_cancels_only_purchase_and_barriers_survive_full_queue(self):
        with patch.object(overlay_worker, '_emit') as emit:
            inbox = overlay_worker._Inbox()
            notice = overlay_worker._parse_packet(self.packet(id='notice'))
            hud = overlay_worker._parse_packet(self.packet(type='purchase', id='hud', gold=1, items=[purchase_item()]))
            inbox.put(notice)
            inbox.put(hud)
            inbox.put({'type': 'purchase_clear', 'id': 'clear', 'created_at': 1000})
            self.assertEqual(inbox.take(), notice)
            self.assertEqual(inbox.take()['type'], 'purchase_clear')
            self.assertIsNone(inbox.take())
            self.assertEqual(emit.call_args.args[0], {'type': 'skipped', 'id': 'hud', 'reason': 'cancelled'})
            inbox.put({'type': 'clear'})
            for index in range(10):
                inbox.put(dict(notice, id=str(index)))
            self.assertLessEqual(len(inbox._packets), overlay_worker.MAX_QUEUE)
            self.assertEqual(inbox.take(), {'type': 'clear'})

    def test_purchase_updates_replace_only_older_purchase(self):
        with patch.object(overlay_worker, '_emit') as emit:
            inbox = overlay_worker._Inbox()
            notice = overlay_worker._parse_packet(self.packet())
            hud = overlay_worker._parse_packet(self.packet(type='purchase', id='hud', gold=1, items=[purchase_item()]))
            inbox.put(hud)
            inbox.put(notice)
            inbox.put(dict(hud, id='latest', gold=123))
            self.assertEqual(inbox.take(), notice)
            self.assertEqual(inbox.take()['gold'], 123)
            self.assertIsNone(inbox.take())
            self.assertEqual(emit.call_args.args[0], {'type': 'skipped', 'id': 'hud', 'reason': 'replaced'})

    def test_local_png_checks_crc_dimensions_compression_and_no_symlinks(self):
        raw = small_png()
        self.assertTrue(overlay_worker._png_valid(raw))
        for invalid in (b'not png', raw[:-1], raw + b'extra', raw[:40] + b'x' + raw[41:],
                        small_png(width=257), b'x' * (overlay_worker.MAX_ICON_BYTES + 1)):
            with self.subTest(size=len(invalid)):
                self.assertFalse(overlay_worker._png_valid(invalid))
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            path = base / purchase_item()['icon_ref']
            path.write_bytes(raw)
            self.assertEqual(overlay_worker._icon_path(base, purchase_item()), path)
            self.assertIsNone(overlay_worker._icon_path(None, purchase_item()))
            self.assertIsNone(overlay_worker._icon_path(Path('.'), purchase_item()))
            self.assertIsNone(overlay_worker._icon_path(base, purchase_item(id=1002)))
            with patch.object(Path, 'lstat', return_value=SimpleNamespace(st_mode=stat.S_IFLNK, st_file_attributes=0)):
                self.assertIsNone(overlay_worker._icon_path(base, purchase_item()))
            path.write_bytes(raw[:-1])
            self.assertIsNone(overlay_worker._icon_path(base, purchase_item()))

    def test_redirected_icon_ancestor_and_file_reparse_are_rejected_before_open(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory) / 'game-assets' / 'items'
            base.mkdir(parents=True)
            target = base / purchase_item()['icon_ref']
            target.write_bytes(small_png())
            original_lstat = Path.lstat
            # Simulate Windows reparse metadata without administrator/developer mode.
            for redirected in (base.parent.parent, base.parent, base, target):
                def redirected_lstat(path, *, follow_symlinks=False):
                    if path == redirected:
                        mode = stat.S_IFREG if path == target else stat.S_IFDIR
                        return SimpleNamespace(st_mode=mode, st_file_attributes=0x400, st_size=1)
                    return original_lstat(path)

                with self.subTest(redirected=str(redirected)), patch.object(Path, 'lstat', redirected_lstat), patch.object(Path, 'open') as opened:
                    self.assertIsNone(overlay_worker._icon_path(base, purchase_item()))
                    opened.assert_not_called()
            self.assertEqual(overlay_worker._icon_path(base, purchase_item()), target)

    def purchase_window(self):
        window = overlay_worker._WindowsOverlay.__new__(overlay_worker._WindowsOverlay)
        window.inbox, window.self_test = overlay_worker._Inbox(), False
        window._set_round_region = Mock()
        window._measure_notice = Mock(side_effect=lambda *_:(round(300*window.scale),round(50*window.scale),[]))
        window.hwnd, window.packet, window.deadline = 1, None, 0
        window.purchase_packet, window.purchase_deadline = None, 0
        window.user32 = SimpleNamespace(ShowWindow=Mock(), PostQuitMessage=Mock(),
                                        SetLayeredWindowAttributes=Mock(return_value=True),
                                        SystemParametersInfoW=Mock(return_value=False), SetTimer=Mock(return_value=1))
        window._position = Mock(side_effect=lambda packet, purchase=False: setattr(window, 'packet', packet))
        window._allowed_on_screen = Mock(return_value=True)
        window._focus_hidden = False
        return window

    def test_focus_loss_hides_overlay_and_focus_return_restores_valid_panel(self):
        window = self.purchase_window()
        packet = {'type': 'purchase', 'preview': False}
        window.packet = window.purchase_packet = packet
        window.purchase_deadline = 100
        window._allowed_on_screen.return_value = False
        with patch.object(overlay_worker.time, 'monotonic', return_value=10):
            window._poll()
            self.assertIs(window.packet, packet)
            self.assertTrue(window._focus_hidden)
            window.user32.ShowWindow.assert_called_with(window.hwnd, 0)
            window._allowed_on_screen.return_value = True
            window._position.side_effect = lambda item, purchase=False: (
                setattr(window, 'packet', item), setattr(window, '_focus_hidden', False))
            window._poll()
        window._position.assert_called_with(packet, purchase=True)
        self.assertFalse(window._focus_hidden)

    def test_foreground_must_belong_to_league_game_executable(self):
        window = self.purchase_window()
        del window._allowed_on_screen
        window._focus_window = None
        window._focus_is_game = False
        windows = [10, 10, 20, 30]
        window.user32.GetForegroundWindow = Mock(side_effect=windows)
        window.user32.GetWindowThreadProcessId = Mock(side_effect=lambda _hwnd, pid: (
            setattr(pid._obj, 'value', 123) or 1))
        names = iter([r'C:\Games\League of Legends.exe', r'C:\Games\LeagueClientUx.exe',
                      r'C:\Windows\explorer.exe'])
        window.kernel32 = SimpleNamespace(
            OpenProcess=Mock(return_value=7), CloseHandle=Mock(),
            QueryFullProcessImageNameW=Mock(side_effect=lambda _handle, _flags, buffer, _size: (
                setattr(buffer, 'value', next(names)) or 1)))
        self.assertTrue(window._game_is_foreground())
        self.assertTrue(window._game_is_foreground())
        self.assertFalse(window._game_is_foreground())
        self.assertFalse(window._game_is_foreground())
        self.assertEqual(window.kernel32.OpenProcess.call_count, 3)
        self.assertTrue(window._allowed_on_screen({'preview': True}))

    def test_purchase_lease_consumes_queue_age_and_returns_after_priority_alert(self):
        window = self.purchase_window()
        hud = {'type': 'purchase', 'id': 'hud', 'created_at': 1000, 'gold': 5, 'items': [purchase_item()]}
        with patch.object(overlay_worker.time, 'time', return_value=1001), patch.object(overlay_worker.time, 'monotonic', return_value=10):
            window._set_purchase(hud)
            self.assertEqual(window.purchase_deadline, 14)
            window._show({'type': 'notify', 'title': 'Objetivo', 'duration_seconds': 3})
            self.assertEqual(window.deadline, 13)
            refreshed = dict(hud, created_at=1001, gold=50)
            window._set_purchase(refreshed)
            self.assertEqual(window.packet['type'], 'notify')
        with patch.object(overlay_worker.time, 'monotonic', return_value=13.1):
            window._poll()
            self.assertEqual(window.packet['gold'], 50)
        with patch.object(overlay_worker.time, 'monotonic', return_value=15.1):
            window._poll()
            self.assertIsNone(window.packet)
            self.assertIsNone(window.purchase_packet)

    def test_purchase_clear_and_expiry_preserve_active_alert_but_full_clear_purges_all(self):
        for command in ('purchase_clear', 'clear', 'stop'):
            window = self.purchase_window()
            window.packet, window.deadline = {'type': 'notify'}, 100
            window.purchase_packet, window.purchase_deadline = {'type': 'purchase'}, 100
            window.inbox.put({'type': command, 'id': 'clear', 'created_at': 1000})
            with self.subTest(command=command), patch.object(overlay_worker.time, 'monotonic', return_value=10), patch.object(overlay_worker, '_emit'):
                window._poll()
                self.assertIsNone(window.purchase_packet)
                self.assertEqual(window.packet, {'type': 'notify'} if command == 'purchase_clear' else None)
        window = self.purchase_window()
        window.packet, window.deadline = {'type': 'notify'}, 100
        window.purchase_packet, window.purchase_deadline = {'type': 'purchase'}, 5
        with patch.object(overlay_worker.time, 'monotonic', return_value=10):
            window._poll()
            self.assertEqual(window.packet, {'type': 'notify'})
            self.assertIsNone(window.purchase_packet)

    def test_appearance_updates_active_channel_without_position_show_or_lease_extension(self):
        window = self.purchase_window()
        window.packet = {'type': 'notify', 'transparency': 20}
        window.deadline = 100
        window.purchase_packet = {'type': 'purchase', 'transparency': 20}
        window.purchase_deadline = 104
        packet = {'type': 'appearance', 'transparency': 40, 'purchase_transparency': 70}
        with patch.object(overlay_worker.time, 'monotonic', return_value=10), patch.object(overlay_worker, '_emit') as emit:
            window.inbox.put(packet)
            window._poll()
        window.user32.SetLayeredWindowAttributes.assert_called_once_with(1, 0, 153, 2)
        self.assertEqual(window.packet['transparency'], 40)
        self.assertEqual(window.purchase_packet['transparency'], 70)
        self.assertEqual((window.deadline, window.purchase_deadline), (100, 104))
        window._position.assert_not_called()
        window.user32.ShowWindow.assert_not_called()
        emit.assert_called_once_with({'type': 'appearance'})
        window.packet = window.purchase_packet
        window._set_appearance({'transparency': 60, 'purchase_transparency': 0})
        self.assertEqual(window.user32.SetLayeredWindowAttributes.call_args.args, (1, 0, 255, 2))
        window.packet = None
        window.user32.SetLayeredWindowAttributes.reset_mock()
        window._set_appearance(packet)
        window.user32.SetLayeredWindowAttributes.assert_not_called()

    def test_native_alpha_failure_has_no_success_ack_and_quits_safely(self):
        window = self.purchase_window()
        window.callback_failed = False
        window.packet, window.deadline = {'type': 'notify'}, 100
        window.inbox.put({'type': 'appearance', 'transparency': 40, 'purchase_transparency': 70})
        window.user32.SetLayeredWindowAttributes.return_value = False
        with patch.object(overlay_worker.time, 'monotonic', return_value=10), \
                patch.object(overlay_worker.ctypes, 'get_last_error', return_value=5, create=True), \
                patch.object(overlay_worker.ctypes, 'WinError', return_value=OSError('PRIVATE_PATH'), create=True), \
                patch.object(overlay_worker, '_emit') as emit:
            self.assertEqual(window._window_proc(1, 0x0113, overlay_worker.POLL_TIMER, 0), 0)
        self.assertTrue(window.callback_failed)
        window.user32.PostQuitMessage.assert_called_once_with(1)
        self.assertEqual(emit.call_args.args[0], {'type': 'error', 'message': 'Não foi possível atualizar a sobreposição.'})

    def test_purchase_position_is_bottom_left_and_never_activates_or_shows_in_self_test(self):
        class MonitorInfo(ctypes.Structure):
            _fields_ = [('cbSize', wintypes.DWORD), ('rcMonitor', wintypes.RECT), ('rcWork', wintypes.RECT)]

        def monitor_info(handle, pointer):
            pointer._obj.rcMonitor = wintypes.RECT(-1920, 0, 0, 1080)
            pointer._obj.rcWork = wintypes.RECT(-1920, 0, 0, 1040)
            return True

        window = self.purchase_window()
        window.hwnd, window.self_test, window.callback_failed = 1, True, False
        window.MONITORINFO, window._make_fonts = MonitorInfo, Mock()
        window.user32 = SimpleNamespace(MonitorFromWindow=Mock(return_value=2), GetForegroundWindow=Mock(return_value=7),
                                        GetMonitorInfoW=Mock(side_effect=monitor_info), GetDpiForWindow=Mock(return_value=96),
                                        SetWindowPos=Mock(return_value=True), SetLayeredWindowAttributes=Mock(return_value=True), InvalidateRect=Mock(), UpdateWindow=Mock())
        # Remove the instance stub to exercise the real layout method.
        del window._position
        window._position({'type': 'purchase', 'monitor': 'active'}, purchase=True)
        self.assertEqual(window.user32.MonitorFromWindow.call_args.args, (7, 2))
        final = window.user32.SetWindowPos.call_args.args
        self.assertEqual(final[2:6], (-1908, 1012, 168, 56))
        window._make_fonts.assert_called_once_with(1.0, purchase=True)
        for call in window.user32.SetWindowPos.call_args_list:
            self.assertTrue(call.args[-1] & 0x0010)
            self.assertFalse(call.args[-1] & 0x0040)

    def test_purchase_bounds_follow_selected_monitor_dpi_and_stay_in_work_area(self):
        class MonitorInfo(ctypes.Structure):
            _fields_ = [('cbSize', wintypes.DWORD), ('rcMonitor', wintypes.RECT), ('rcWork', wintypes.RECT)]

        cases = [((-1920, -1080, 0, 0), 96, (-1908, -68, 168, 56)),
                 ((100, 200, 2020, 1240), 144, (118, 1138, 252, 84)),
                 ((-2560, -1440, 0, 0), 192, (-2536, -136, 336, 112)),
                 ((-40, -30, 40, 30), 192, (-16, -6, 32, 12)),
                 ((-4, -3, 4, 3), 192, (3, -3, 1, 1))]
        for area, dpi, expected in cases:
            def monitor_info(handle, pointer):
                pointer._obj.rcMonitor = wintypes.RECT(*area)
                pointer._obj.rcWork = wintypes.RECT(area[0], area[1], area[2], area[3] - 40)
                return True

            window = self.purchase_window()
            window.self_test, window.callback_failed = True, False
            window.MONITORINFO, window._make_fonts = MonitorInfo, Mock()
            window.user32 = SimpleNamespace(MonitorFromWindow=Mock(return_value=2), GetForegroundWindow=Mock(return_value=7),
                                            GetMonitorInfoW=Mock(side_effect=monitor_info), GetDpiForWindow=Mock(return_value=dpi),
                                            SetWindowPos=Mock(return_value=True), SetLayeredWindowAttributes=Mock(return_value=True), InvalidateRect=Mock(), UpdateWindow=Mock())
            del window._position
            with self.subTest(area=area, dpi=dpi):
                window._position({'type': 'purchase', 'monitor': 'active'}, purchase=True)
                self.assertEqual(window.user32.SetWindowPos.call_args.args[2:6], expected)
                for call in window.user32.SetWindowPos.call_args_list:
                    left, top, width, height = call.args[2:6]
                    self.assertGreaterEqual(left, area[0]); self.assertGreaterEqual(top, area[1])
                    self.assertLessEqual(left + width, area[2]); self.assertLessEqual(top + height, area[3])
                    self.assertTrue(call.args[-1] & 0x0010)
                    self.assertFalse(call.args[-1] & 0x0040)

    def test_custom_layout_uses_normalized_bounds_of_the_current_monitor(self):
        class MonitorInfo(ctypes.Structure):
            _fields_ = [('cbSize', wintypes.DWORD), ('rcMonitor', wintypes.RECT), ('rcWork', wintypes.RECT)]

        window = self.purchase_window()
        window.self_test, window.callback_failed = True, False
        window.MONITORINFO, window._make_fonts = MonitorInfo, Mock()
        def monitor_info(handle, pointer):
            pointer._obj.rcMonitor = wintypes.RECT(100, 50, 1100, 850)
            pointer._obj.rcWork = wintypes.RECT(100, 50, 1100, 810)
            return True
        window.user32 = SimpleNamespace(MonitorFromWindow=Mock(return_value=2), GetForegroundWindow=Mock(return_value=7),
            GetMonitorInfoW=Mock(side_effect=monitor_info), GetDpiForWindow=Mock(return_value=144),
            SetWindowPos=Mock(return_value=True), SetLayeredWindowAttributes=Mock(return_value=True),
            InvalidateRect=Mock(), UpdateWindow=Mock())
        del window._position
        layout = {'x': .2, 'y': .25, 'w': .3, 'h': .2, 'visible': True}
        window._position({'type': 'notify', 'monitor': 'primary', 'transparency': 20, 'layout': layout})
        self.assertEqual(window.user32.SetWindowPos.call_args.args[2:6], (300, 250, 450, 75))
        self.assertEqual(window.user32.SetLayeredWindowAttributes.call_args.args, (1, 0, 204, 2))

        window.self_test = False
        window._notice_started, window._notice_duration, window.deadline = 10, 3, 13
        edge = {**layout, 'x': .7, 'y': .92, 'h': .08}
        with patch.object(overlay_worker.time, 'monotonic', return_value=10):
            window._position({'type': 'notify', 'monitor': 'primary', 'transparency': 20, 'layout': edge})
        self.assertEqual(window._notice_anchor, (650, 775, 450, 75))
        self.assertEqual(window.user32.SetWindowPos.call_args.args[2:6], window._notice_anchor)
        self.assertEqual(window.user32.SetLayeredWindowAttributes.call_args.args, (1, 0, 0, 2))
        window.user32.SetWindowPos.reset_mock()
        with patch.object(overlay_worker.time, 'monotonic', return_value=10.08):
            window._animate_notice()
        window.user32.SetWindowPos.assert_not_called()
        self.assertGreater(window.user32.SetLayeredWindowAttributes.call_args.args[2], 0)
        self.assertLess(window.user32.SetLayeredWindowAttributes.call_args.args[2], 204)

        with patch.object(overlay_worker.time, 'monotonic', return_value=10):
            window._position({'type': 'notify', 'monitor': 'primary', 'layout': {**layout, 'y': .03}})
        self.assertEqual(window._notice_anchor, (300, 74, 450, 75))
        self.assertEqual(window.user32.SetWindowPos.call_args.args[2:6], (300, -1, 450, 75))

    def test_purchase_fonts_are_smaller_and_alert_fonts_remain_original(self):
        window = overlay_worker._WindowsOverlay.__new__(overlay_worker._WindowsOverlay)
        window.fonts = []
        window.gdi32 = SimpleNamespace(DeleteObject=Mock(), CreateFontW=Mock(return_value=1))
        for scale in (1, 1.25, 2):
            with self.subTest(scale=scale):
                window.gdi32.CreateFontW.reset_mock()
                window._make_fonts(scale, purchase=True)
                calls = window.gdi32.CreateFontW.call_args_list
                self.assertEqual([call.args[0] for call in calls], [-round(size * scale) for size in (10, 12, 11)])
                self.assertEqual([call.args[4] for call in calls], [700, 600, 400])
                window.gdi32.CreateFontW.reset_mock()
                window._make_fonts(scale)
                self.assertEqual([call.args[0] for call in window.gdi32.CreateFontW.call_args_list],
                                 [-round(size * scale) for size in (10, 13, 11)])

    def test_compact_purchase_paints_only_icons_arrows_and_prices(self):
        items = overlay_worker._purchase_items([
            {'item_id': 1036, 'cost': 0, 'owned': True, 'affordable': True},
            {'item_id': 1028, 'cost': 400, 'owned': False, 'affordable': True},
            {'item_id': 3044, 'cost': 1050, 'owned': False, 'affordable': False},
        ], 700)
        for scale in (1, 1.25, 1.5, 2):
            window = overlay_worker._WindowsOverlay.__new__(overlay_worker._WindowsOverlay)
            window.scale, window.fonts = scale, [1, 2, 3]
            window.packet = {'type': 'purchase', 'gold': 700, 'items': items}
            window._fill, window._text, window._draw_icon = Mock(), Mock(), Mock(return_value=True)
            window.gdi32 = SimpleNamespace(SetBkMode=Mock())
            rect = wintypes.RECT(0, 0, round(168 * scale), round(56 * scale))
            with self.subTest(scale=scale):
                window._paint_purchase(1, rect)
                text = window._text.call_args_list
                self.assertEqual([call.args[1] for call in text],
                                 ['✓', '0 g', '›', '400 g', '›', '1.050 g'])
                self.assertEqual([text[index].args[4] for index in (0, 3, 5)], ['53D9AC', 'F5B301', 'A8B1BD'])
                for call in text:
                    bounds = call.args[2]
                    self.assertGreaterEqual(bounds.left, 0); self.assertGreaterEqual(bounds.top, 0)
                    self.assertLessEqual(bounds.right, rect.right); self.assertLessEqual(bounds.bottom, rect.bottom)
                self.assertEqual(window._draw_icon.call_count, 3)

    def test_window_deadline_uses_duration_and_self_test_stays_hidden(self):
        class MonitorInfo(ctypes.Structure):
            _fields_ = [('cbSize', wintypes.DWORD), ('rcMonitor', wintypes.RECT), ('rcWork', wintypes.RECT)]

        def monitor_info(handle, pointer):
            pointer._obj.rcMonitor = wintypes.RECT(0, 0, 1920, 1080)
            pointer._obj.rcWork = wintypes.RECT(0, 0, 1920, 1040)
            return True

        window = overlay_worker._WindowsOverlay.__new__(overlay_worker._WindowsOverlay)
        window.hwnd, window.self_test, window.callback_failed = 1, True, False
        window.MONITORINFO = MonitorInfo
        window._set_round_region = Mock()
        window._measure_notice = Mock(side_effect=lambda *_:(round(300*window.scale),round(50*window.scale),[]))
        window._make_fonts = Mock()
        window.user32 = SimpleNamespace(
            MonitorFromWindow=Mock(return_value=1), GetMonitorInfoW=Mock(side_effect=monitor_info),
            GetDpiForWindow=Mock(return_value=96), SetWindowPos=Mock(return_value=True),
            SetLayeredWindowAttributes=Mock(return_value=True), InvalidateRect=Mock(), UpdateWindow=Mock(),
            SystemParametersInfoW=Mock(return_value=False),
        )
        for duration in (None, 2, 3, 8):
            with self.subTest(duration=duration), patch.object(overlay_worker.time, 'monotonic', return_value=1000):
                packet = {'title': 'Objetivo', 'body': 'Prepare o ritmo.', 'kind': 'test'}
                if duration is not None:
                    packet['duration_seconds'] = duration
                window._show(packet)
                self.assertEqual(window.deadline, 1000 + (6 if duration is None else duration))
        # Every position change keeps NOACTIVATE and omits SHOWWINDOW in self-test.
        for call in window.user32.SetWindowPos.call_args_list:
            flags = call.args[-1]
            self.assertTrue(flags & 0x0010)
            self.assertFalse(flags & 0x0040)

    def test_clear_and_stop_cancel_queued_notices_before_any_can_be_taken(self):
        for command in ('clear', 'stop'):
            with self.subTest(command=command), patch.object(overlay_worker, '_emit') as emit:
                inbox = overlay_worker._Inbox()
                for identifier in ('1', '2'):
                    inbox.put(overlay_worker._parse_packet(self.packet(id=identifier)))
                inbox.put({'type': command})
                self.assertEqual(inbox.take(), {'type': command})
                self.assertIsNone(inbox.take())
                self.assertEqual([call.args[0] for call in emit.call_args_list], [
                    {'type': 'skipped', 'id': '1', 'reason': 'cancelled'},
                    {'type': 'skipped', 'id': '2', 'reason': 'cancelled'},
                ])
                new_notice = overlay_worker._parse_packet(self.packet(id='3'))
                inbox.put(new_notice)
                self.assertEqual(inbox.take(), new_notice if command == 'clear' else None)

    def test_native_callback_quits_even_when_reporting_its_error_fails(self):
        for error in (BrokenPipeError('pipe closed'), UnicodeError('invalid output')):
            with self.subTest(error=type(error).__name__):
                window = overlay_worker._WindowsOverlay.__new__(overlay_worker._WindowsOverlay)
                window.callback_failed = False
                window.user32 = SimpleNamespace(PostQuitMessage=Mock())
                window._poll = Mock(side_effect=ValueError('timer failed'))
                with patch.object(overlay_worker, '_emit', side_effect=error):
                    result = window._window_proc(1, 0x0113, overlay_worker.POLL_TIMER, 0)
                self.assertEqual(result, 0)
                self.assertTrue(window.callback_failed)
                window.user32.PostQuitMessage.assert_called_once_with(1)


class OverlayTests(unittest.TestCase):
    def test_temporary_purchase_preview_expires_without_clearing_real_hud(self):
        service, process, _ = self.start_service()
        layout = {'x': .65, 'y': .72, 'w': .2, 'h': .2, 'visible': True}
        with patch.object(overlay.threading, 'Timer') as timer:
            self.assertTrue(service.preview_purchase(layout, 'secondary'))
            expire = timer.call_args.args[1]
            self.assertEqual(timer.call_args.args[0], 6)
            first = process.wait_commands(1)[0]
            self.assertEqual(first['layout'], layout)
            self.assertTrue(first['preview'])
            self.assertTrue(service.show_purchase(900, [purchase_item()]))
            expire()
            self.assertIsNone(service._purchase_clear)
            self.assertTrue(service.preview_purchase(layout, 'secondary'))
            timer.call_args.args[1]()
            self.wait_for(lambda: any(command['type'] == 'purchase_clear' for command in process.commands))

    def wait_for(self, predicate, timeout=2):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(0.005)
        self.fail('overlay state did not settle in time')

    def start_service(self, **kwargs):
        process = FakeProcess(**kwargs)
        fake_os = SimpleNamespace(name='nt', environ=dict(os.environ))
        os_patch = patch.object(notifications, 'os', fake_os)
        popen_patch = patch.object(notifications.subprocess, 'Popen', return_value=process)
        os_patch.start()
        popen = popen_patch.start()
        self.addCleanup(os_patch.stop)
        self.addCleanup(popen_patch.stop)
        service = overlay.WindowsOverlay()
        self.addCleanup(service.close)
        self.wait_for(lambda: service._process is process)
        if kwargs.get('ready', True):
            self.wait_for(lambda: service.status()['available'])
        return service, process, popen

    def test_disabled_and_non_windows_never_spawn(self):
        with patch.object(notifications.subprocess, 'Popen') as popen:
            disabled = overlay.WindowsOverlay(enabled=False)
            self.assertFalse(disabled.status()['enabled'])
            self.assertFalse(disabled.status()['available'])
            self.assertFalse(disabled.notify('Vida', 'Aviso'))
            disabled.clear()
            disabled.close()
            with patch.object(notifications, 'os', SimpleNamespace(name='posix')):
                unsupported = overlay.WindowsOverlay()
            self.assertFalse(unsupported.status()['available'])
            self.assertFalse(unsupported.notify('Vida', 'Aviso'))
            unsupported.close()
            popen.assert_not_called()

    def test_persistent_python_worker_receives_text_only_as_json(self):
        service, process, popen = self.start_service()
        self.assertTrue(service.wait_until_ready(timeout=0.1))
        self.assertEqual(service.status()['backend'], 'overlay')
        self.assertTrue(service.status()['silent'])
        copied_status = service.status()
        copied_status['available'] = False
        self.assertTrue(service.status()['available'])
        text = 'Teste: $(whoami); <toast> & "aspas" `comando`'
        for count in range(1, 3):
            self.assertTrue(service.notify('Sobreposição', text, 'test'))
            packet = process.wait_commands(count)[-1]
            self.assertEqual(packet['body'], text)
            self.wait_for(lambda: service.status()['sent'] == count)
        popen.assert_called_once()
        argv = popen.call_args.args[0]
        self.assertIn(str(ROOT / 'overlay_worker.py'), argv)
        self.assertNotIn(text, ' '.join(argv))
        self.assertNotIn('powershell', ' '.join(argv).lower())
        self.assertNotIn('shell', popen.call_args.kwargs)
        service.close()
        service.close()
        self.assertEqual(len([command for command in process.commands if command['type'] == 'stop']), 1)
        self.assertFalse(service.notify('Vida', 'Após encerrar'))

    def test_monitor_defaults_to_primary_and_changes_without_restarting_worker(self):
        service, process, popen = self.start_service()
        self.assertEqual(service.status()['monitor'], 'primary')
        self.assertTrue(service.notify('Primeiro', 'Monitor principal'))
        self.assertEqual(process.wait_commands(1)[0]['monitor'], 'primary')
        self.wait_for(lambda: service.status()['sent'] == 1)
        service.set_monitor('active')
        self.assertEqual(service.status()['monitor'], 'active')
        self.assertTrue(service.notify('Segundo', 'Monitor da janela ativa'))
        self.assertEqual(process.wait_commands(2)[1]['monitor'], 'active')
        service.set_monitor('secondary')
        self.assertTrue(service.notify('Terceiro', 'Monitor secundário'))
        self.assertEqual(process.wait_commands(3)[2]['monitor'], 'secondary')
        for invalid in ('unlisted', None, True, []):
            with self.subTest(monitor=invalid), self.assertRaises(ValueError):
                service.set_monitor(invalid)
        self.assertEqual(service.status()['monitor'], 'secondary')
        popen.assert_called_once()

    def test_duration_changes_to_three_seconds_without_restarting_worker(self):
        service, process, popen = self.start_service()
        self.assertEqual(service.status()['duration_seconds'], 6)
        self.assertTrue(service.notify('Primeiro', 'Duração padrão'))
        self.assertEqual(process.wait_commands(1)[0]['duration_seconds'], 6)
        self.wait_for(lambda: service.status()['sent'] == 1)
        service.set_duration(3)
        self.assertEqual(service.status()['duration_seconds'], 3)
        self.assertTrue(service.notify('Objetivo', 'Aviso breve', 'objectives'))
        packet = process.wait_commands(2)[1]
        self.assertEqual(packet['duration_seconds'], 3)
        self.assertEqual(packet['monitor'], 'primary')
        self.wait_for(lambda: service.status()['sent'] == 2)
        for invalid in (None, True, False, 1, 9, 3.0, '3', []):
            with self.subTest(duration=invalid), self.assertRaises(ValueError):
                service.set_duration(invalid)
        self.assertEqual(service.status()['duration_seconds'], 3)
        for boundary in (2, 8):
            service.set_duration(boundary)
            self.assertEqual(service.status()['duration_seconds'], boundary)
        popen.assert_called_once()

    def test_transparency_defaults_packets_and_unchanged_values_need_no_control(self):
        service, process, popen = self.start_service(acknowledge=False)
        status = service.status()
        self.assertEqual((status['transparency'], status['purchase_transparency']), (20, 20))
        service.set_transparency(20, 20)
        self.assertIsNone(service._appearance_pending)
        self.assertTrue(service.notify('Aviso', 'Transparência padrão'))
        first = process.wait_commands(1)[0]
        self.assertEqual(first['transparency'], 20)
        process.emit({'type': 'sent', 'id': first['id']})
        self.wait_for(lambda: service._inflight is None)
        self.assertTrue(service.show_purchase(123, [purchase_item()]))
        self.assertEqual(process.wait_commands(2)[1]['transparency'], 20)
        popen.assert_called_once()

    def test_transparency_control_coalesces_and_updates_pending_channels_without_releasing_ack(self):
        service, process, popen = self.start_service(acknowledge=False)
        service.notify('Em voo', 'Aviso já enviado')
        first = process.wait_commands(1)[0]
        service.notify('Pendente', 'Próximo aviso')
        service.show_purchase(500, [purchase_item()])
        with service._condition:
            service.set_transparency(30, 50)
            service.set_transparency(40, 80)
            self.assertEqual(service._pending['transparency'], 40)
            self.assertEqual(service._purchase_pending['transparency'], 80)
        control = process.wait_commands(2)[1]
        self.assertEqual(control, {'type': 'appearance', 'transparency': 40, 'purchase_transparency': 80})
        process.emit({'type': 'appearance'})
        self.assertEqual(service._inflight, first['id'])
        self.assertEqual(service.status()['sent'], 0)
        self.assertEqual((service.status()['transparency'], service.status()['purchase_transparency']), (40, 80))
        process.emit({'type': 'sent', 'id': first['id']})
        pending = process.wait_commands(3)[2]
        self.assertEqual((pending['type'], pending['transparency']), ('notify', 40))
        process.emit({'type': 'sent', 'id': pending['id']})
        hud = process.wait_commands(4)[3]
        self.assertEqual((hud['type'], hud['transparency']), ('purchase', 80))
        popen.assert_called_once()

    def test_invalid_transparency_is_atomic_and_disabled_overlay_never_starts(self):
        disabled = overlay.WindowsOverlay(enabled=False)
        self.addCleanup(disabled.close)
        disabled.set_transparency(0, 80)
        for invalid in (None, True, False, -1, 81, 20.0, '20', []):
            for values in ((invalid, 20), (20, invalid)):
                with self.subTest(values=values), self.assertRaises(ValueError):
                    disabled.set_transparency(*values)
                self.assertEqual((disabled.transparency, disabled.purchase_transparency), (0, 80))
        self.assertIsNone(disabled._appearance_pending)
        self.assertIsNone(disabled._process)

    def test_pending_queue_keeps_only_latest_alert(self):
        service, process, _ = self.start_service(acknowledge=False)
        self.assertTrue(service.notify('Primeiro', 'Em envio'))
        first = process.wait_commands(1)[0]
        self.assertTrue(service.notify('Antigo', 'Pendente antigo'))
        self.assertTrue(service.notify('Recente', 'Pendente recente'))
        process.emit({'type': 'sent', 'id': first['id']})
        commands = process.wait_commands(2)
        self.assertEqual([command['title'] for command in commands], ['Primeiro', 'Recente'])

    def test_expired_pending_alert_is_discarded_without_blocking_new_alert(self):
        service, process, _ = self.start_service(acknowledge=False)
        service.notify('Primeiro', 'Em envio')
        first = process.wait_commands(1)[0]
        service.notify('Expirado', 'Pendente antigo')
        with service._lock:
            service._pending['created_at'] -= notifications.MAX_PENDING_AGE + 1
        process.emit({'type': 'sent', 'id': first['id']})
        self.wait_for(lambda: service._pending is None)
        self.assertEqual(len(process.commands), 1)
        self.assertTrue(service.notify('Novo', 'Aviso atual'))
        commands = process.wait_commands(2)
        self.assertEqual(commands[-1]['title'], 'Novo')

    def test_clear_drops_pending_and_late_ack_does_not_release_new_alert(self):
        service, process, _ = self.start_service(acknowledge=False)
        service.notify('Primeiro', 'Em envio')
        first = process.wait_commands(1)[0]
        service.notify('Pendente', 'Deve ser cancelado')
        service.clear()
        self.assertEqual(process.wait_commands(2)[1], {'type': 'clear'})
        process.emit({'type': 'sent', 'id': first['id']})
        self.wait_for(lambda: service._inflight is None)
        self.assertTrue(service.notify('Novo', 'Após retomar'))
        latest = process.wait_commands(3)[2]
        service._handle_packet({'type': 'cleared'})
        with service._lock:
            self.assertEqual(service._inflight, latest['id'])
            self.assertIsNone(service._pending)
        self.assertEqual([command.get('title') for command in process.commands], ['Primeiro', None, 'Novo'])

    def test_purchase_updates_are_ram_only_and_preserve_latest_alert_priority(self):
        service, process, _ = self.start_service(acknowledge=False)
        service.notify('Primeiro', 'Em envio')
        first = process.wait_commands(1)[0]
        with patch.object(overlay_worker, '_icon_path', side_effect=AssertionError('I/O from caller')):
            self.assertTrue(service.show_purchase(100, [purchase_item()]))
            self.assertTrue(service.show_purchase(200, [purchase_item()], monitor='active'))
        self.assertTrue(service.notify('Prioridade', 'Objetivo atual', 'objectives'))
        process.emit({'type': 'sent', 'id': first['id']})
        priority = process.wait_commands(2)[-1]
        self.assertEqual(priority['type'], 'notify')
        self.assertEqual(priority['title'], 'Prioridade')
        process.emit({'type': 'sent', 'id': priority['id']})
        hud = process.wait_commands(3)[-1]
        self.assertEqual(hud['type'], 'purchase')
        self.assertEqual(hud['gold'], 200)
        self.assertEqual(hud['monitor'], 'active')
        self.assertNotIn('duration_seconds', hud)
        process.emit({'type': 'sent', 'id': hud['id']})

    def test_purchase_clear_is_bounded_and_does_not_cancel_alert_or_release_wrong_ack(self):
        service, process, _ = self.start_service(acknowledge=False)
        service.notify('Primeiro', 'Em envio')
        first = process.wait_commands(1)[0]
        service.notify('Aviso pendente', 'Deve permanecer')
        service.show_purchase(100, [purchase_item()])
        self.assertTrue(service.clear_purchase())
        clear = process.wait_commands(2)[-1]
        self.assertEqual(clear['type'], 'purchase_clear')
        service._handle_packet({'type': 'cleared', 'id': clear['id']})
        with service._lock:
            self.assertEqual(service._inflight, first['id'])
            self.assertIsNone(service._purchase_pending)
            self.assertEqual(service._pending['title'], 'Aviso pendente')
        process.emit({'type': 'sent', 'id': first['id']})
        pending = process.wait_commands(3)[-1]
        self.assertEqual(pending['title'], 'Aviso pendente')
        service._handle_packet({'type': 'cleared', 'id': clear['id']})
        self.assertEqual(service._inflight, pending['id'])
        service.clear()
        self.assertEqual(process.wait_commands(4)[-1], {'type': 'clear'})
        self.assertIsNone(service._purchase_pending)

    def test_expired_purchase_is_dropped_and_invalid_or_disabled_data_never_enqueues(self):
        service, process, _ = self.start_service(acknowledge=False)
        service.notify('Primeiro', 'Em envio')
        first = process.wait_commands(1)[0]
        service.show_purchase(100, [purchase_item()])
        with service._lock:
            service._purchase_pending['created_at'] -= notifications.MAX_PENDING_AGE + 1
        process.emit({'type': 'sent', 'id': first['id']})
        self.wait_for(lambda: service._purchase_pending is None)
        self.assertEqual(len(process.commands), 1)
        for gold, items, monitor in ((True, [purchase_item()], None), (1, [], None),
                                     (1, [purchase_item()], 'unknown')):
            self.assertFalse(service.show_purchase(gold, items, monitor))
        disabled = overlay.WindowsOverlay(enabled=False)
        self.addCleanup(disabled.close)
        self.assertFalse(disabled.show_purchase(100, [purchase_item()]))
        self.assertFalse(disabled.clear_purchase())

    def test_item_directory_is_fixed_worker_argument_and_not_a_packet_field(self):
        disabled = overlay.WindowsOverlay(enabled=False, item_icon_dir=ROOT / 'cached-items')
        self.addCleanup(disabled.close)
        argv, _ = disabled._worker_spec()
        self.assertEqual(argv[-2:], ['--item-icon-dir', str(ROOT / 'cached-items')])
        service, process, _ = self.start_service()
        self.assertTrue(service.show_purchase(123, [purchase_item()]))
        packet = process.wait_commands(1)[0]
        self.assertNotIn('item_icon_dir', packet)
        self.assertEqual(packet['items'][0]['icon_ref'], 'item-1001-0123456789abcdef.png')


@unittest.skipUnless(os.name == 'nt', 'O autoteste oculto exige Windows.')
class NativeOverlayTests(unittest.TestCase):
    def python_executable(self):
        python = ROOT / 'runtime' / 'python.exe'
        if not python.is_file():
            python = Path(sys.executable)
        return python

    def test_hidden_window_uses_pass_through_styles_without_taking_foreground(self):
        result = subprocess.run(
            [str(self.python_executable()), '-u', str(ROOT / 'overlay_worker.py'), '--self-test'],
            cwd=ROOT,
            capture_output=True,
            encoding='utf-8',
            errors='replace',
            timeout=15,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        packets = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
        self.assertEqual(len(packets), 1, result.stdout)
        packet = packets[0]
        self.assertEqual(packet['type'], 'self_test')
        self.assertTrue(packet['available'])
        self.assertTrue(packet['passed'])
        for style in ('noactivate', 'transparent', 'toolwindow', 'topmost', 'layered'):
            self.assertTrue(packet['styles'][style], style)
        self.assertEqual(packet['hit_test'], -1)
        self.assertEqual(packet['mouse_activate'], 3)
        self.assertTrue(packet['window_hidden'])
        self.assertTrue(packet['foreground_not_overlay'])
        # Rafael can change applications while this hidden check runs.
        self.assertIsInstance(packet['foreground_unchanged'], bool)
        self.assertTrue(packet['silent'])
        self.assertTrue(packet['timer_fired'])
        self.assertEqual(packet['monitor'], 'primary')
        self.assertTrue(packet['monitor_is_primary'])
        self.assertTrue(packet['alert_layout_hidden'])
        self.assertTrue(packet['purchase_layout_hidden'])
        layout = packet['purchase_layout']
        self.assertTrue(layout['passed'])
        self.assertEqual(layout['logical_size'], [168, 56])
        self.assertEqual(layout['bounds'], layout['expected_bounds'])
        self.assertEqual(layout['font_heights'], layout['expected_font_heights'])
        self.assertLessEqual(layout['last_row_bottom'], layout['client_height'])
        self.assertEqual(layout['icon_size'], round(28 * layout['scale']))
        self.assertEqual(packet['alert_font_heights'], [-round(size * packet['alert_scale']) for size in (10, 13, 11)])
        left, top, width, height = layout['bounds']
        work_left, work_top, work_right, work_bottom = layout['monitor_area']
        self.assertGreaterEqual(left, work_left); self.assertGreaterEqual(top, work_top)
        self.assertLessEqual(left + width, work_right); self.assertLessEqual(top + height, work_bottom)

    def test_gdiplus_loads_validated_png_without_making_a_window_visible(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / purchase_item()['icon_ref']
            path.write_bytes(small_png())
            window = overlay_worker._WindowsOverlay(overlay_worker._Inbox(), self_test=True, item_icon_dir=directory)
            try:
                window.create()
                self.assertIsNotNone(window.gdiplus)
                bitmap = window._bitmap(purchase_item())
                self.assertTrue(bitmap)
                self.assertIs(window._bitmap(purchase_item()), bitmap)
                window.user32.GetDC.restype, window.user32.GetDC.argtypes = wintypes.HDC, (wintypes.HWND,)
                window.user32.ReleaseDC.restype, window.user32.ReleaseDC.argtypes = ctypes.c_int, (wintypes.HWND, wintypes.HDC)
                hdc = window.user32.GetDC(window.hwnd)
                try:
                    self.assertTrue(window._draw_icon(hdc, purchase_item(), 0, 0, 36))
                finally:
                    window.user32.ReleaseDC(window.hwnd, hdc)
                self.assertFalse(window.user32.IsWindowVisible(window.hwnd))
                self.assertNotEqual(window.user32.GetForegroundWindow(), window.hwnd)
                for index in range(overlay_worker.MAX_BITMAPS + 2):
                    item_id = 2000 + index
                    reference = f'item-{item_id}-0123456789abcdef.png'
                    (Path(directory) / reference).write_bytes(small_png())
                    self.assertTrue(window._bitmap(purchase_item(id=item_id, icon_ref=reference)))
                self.assertLessEqual(len(window.bitmaps), overlay_worker.MAX_BITMAPS)
                self.assertIsNone(window._bitmap(purchase_item(icon_ref='missing.png')))
            finally:
                window.close()
            self.assertFalse(window.bitmaps)
            self.assertIsNone(window.gdiplus)
            # A loaded image never prevents temporary-cache cleanup after close.
            path.unlink()

    def test_hidden_native_alpha_updates_both_channels_without_renewing_leases(self):
        window = overlay_worker._WindowsOverlay(overlay_worker._Inbox(), self_test=True)
        try:
            window.create()
            def alpha():
                key, value, flags = wintypes.DWORD(), wintypes.BYTE(), wintypes.DWORD()
                self.assertTrue(window.user32.GetLayeredWindowAttributes(
                    window.hwnd, ctypes.byref(key), ctypes.byref(value), ctypes.byref(flags)))
                self.assertEqual(flags.value, 2)
                return value.value
            window._show({'type': 'notify', 'title': 'Teste oculto', 'body': 'Sem exibição.',
                          'kind': 'test', 'transparency': 0})
            self.assertEqual(alpha(), 255)
            alert_deadline = window.deadline
            window._set_purchase({'type': 'purchase', 'id': 'hidden', 'created_at': time.time(),
                                  'gold': 100, 'items': [purchase_item()], 'transparency': 80})
            purchase_deadline = window.purchase_deadline
            self.assertEqual(alpha(), 255, 'A pending HUD must not change an active notice.')
            window._set_appearance({'transparency': 20, 'purchase_transparency': 60})
            self.assertEqual(alpha(), 204)
            self.assertEqual((window.deadline, window.purchase_deadline), (alert_deadline, purchase_deadline))
            window.deadline = 0
            window._resume_purchase()
            self.assertEqual(alpha(), 102)
            self.assertEqual(window.purchase_deadline, purchase_deadline)
            window._set_appearance({'transparency': 80, 'purchase_transparency': 0})
            self.assertEqual(alpha(), 255)
            self.assertEqual(window.purchase_deadline, purchase_deadline)
            window._hide()
            window._set_appearance({'transparency': 40, 'purchase_transparency': 80})
            self.assertFalse(window.user32.IsWindowVisible(window.hwnd))
            self.assertNotEqual(window.user32.GetForegroundWindow(), window.hwnd)
            self.assertEqual(window.user32.SendMessageW(window.hwnd, 0x0084, 0, 0), -1)
            self.assertEqual(window.user32.SendMessageW(window.hwnd, 0x0021, 0, 0), 3)
        finally:
            window.close()

    def test_first_expired_command_is_processed_without_another_line(self):
        process = subprocess.Popen(
            [str(self.python_executable()), '-u', str(ROOT / 'overlay_worker.py')],
            cwd=ROOT,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            encoding='utf-8',
            errors='replace',
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        output = queue.Queue()

        def read_output():
            for line in process.stdout:
                output.put(line)
            output.put(None)

        reader = threading.Thread(target=read_output, daemon=True)
        reader.start()

        def close_process():
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=3)
            reader.join(timeout=1)
            for stream in (process.stdin, process.stdout, process.stderr):
                stream.close()

        self.addCleanup(close_process)

        def read_packet():
            try:
                line = output.get(timeout=5)
            except queue.Empty:
                self.fail('overlay worker did not answer the first command')
            self.assertIsNotNone(line, 'overlay worker ended before replying')
            return json.loads(line)

        ready = read_packet()
        self.assertEqual(ready['type'], 'ready')
        self.assertTrue(ready['available'])
        expired = {
            'type': 'notify', 'id': '1', 'title': 'Aviso expirado',
            'body': 'Este aviso antigo nunca deve aparecer.',
            'kind': 'test', 'created_at': time.time() - 60,
        }
        process.stdin.write(json.dumps(expired) + '\n')
        process.stdin.flush()
        # Do not send a second line or EOF until the first response arrives.
        skipped = read_packet()
        self.assertEqual(skipped, {'type': 'skipped', 'id': '1', 'reason': 'expired'})
        process.stdin.write('{"type":"clear"}\n')
        process.stdin.flush()
        self.assertEqual(read_packet(), {'type': 'cleared'})
        process.stdin.write('{"type":"stop"}\n')
        process.stdin.flush()
        self.assertEqual(read_packet(), {'type': 'stopped'})
        self.assertEqual(process.wait(timeout=5), 0)


if __name__ == '__main__':
    unittest.main()
