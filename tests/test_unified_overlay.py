import copy
import json
import time
import tempfile
import unittest
from unittest.mock import Mock, patch

import engine
import overlay_worker
import server
import overlay
from test_engine import raw, objective


def packet():
    return {'type': 'unified', 'id': '1', 'created_at': time.time(), 'monitor': 'secondary',
            'layout': {'x': .05, 'y': .05, 'w': .7, 'h': .6, 'visible': True},
            'data': {'state': 'partida ativa', 'fields': dict.fromkeys(
                ('health', 'level', 'kills', 'deaths', 'assists', 'cs', 'cs_per_min', 'gold', 'time')),
                'build': ['1001'], 'inventory': None, 'events': [{'time': 10, 'title': 'Abate'}]}}


class UnifiedOverlayTests(unittest.TestCase):
    def test_protocol_three_sections_and_missing_values(self):
        value = overlay_worker._parse_packet(json.dumps(packet()))
        self.assertIsNone(value['data']['fields']['health'])
        self.assertEqual(value['data']['build'], ['1001'])
        self.assertIsNone(value['data']['inventory'])
        self.assertEqual(value['data']['events'][0]['title'], 'Abate')

    def test_render_contains_three_sections_and_connection(self):
        from ctypes import wintypes
        window = overlay_worker._WindowsOverlay.__new__(overlay_worker._WindowsOverlay)
        window.packet = overlay_worker._parse_packet(json.dumps(packet()))
        window.scale, window.fonts = 1, [1, 2, 3]
        window.gdi32 = Mock()
        window._text = Mock()
        window._paint_unified(1, wintypes.RECT(0, 0, 900, 500))
        labels = [call.args[1] for call in window._text.call_args_list]
        self.assertTrue(any('PARTIDA ATIVA' in line for line in labels))
        for label in ('DESEMPENHO PESSOAL', 'BUILD ESCOLHIDA E INVENTÁRIO', 'EVENTOS RECENTES'):
            self.assertIn(label, labels)

    def test_invalid_data_rejected(self):
        for field, bad in [('health', float('nan')), ('gold', -1), ('level', True)]:
            value = packet()
            value['data']['fields'][field] = bad
            with self.subTest(field=field), self.assertRaises(ValueError):
                overlay_worker._parse_packet(json.dumps(value))
        value = packet()
        value['data']['events'] = [{'time': -1, 'title': 'x'}]
        with self.assertRaises(ValueError):
            overlay_worker._parse_packet(json.dumps(value))

    def test_default_and_validation(self):
        self.assertFalse(engine.DEFAULT_SETTINGS['unified_overlay_enabled'])
        old = copy.deepcopy(engine.DEFAULT_SETTINGS)
        self.assertTrue(server.validate_settings(old, {'unified_overlay_enabled': True})['unified_overlay_enabled'])
        with self.assertRaises(ValueError):
            server.validate_settings(old, {'unified_overlay_enabled': 1})
        updated = server.validate_settings(old, {'unified_overlay_enabled': True,
            'unified_overlay_layout': {'x': .1, 'y': .2, 'w': .6, 'h': .4, 'visible': True},
            'unified_overlay_transparency': 40})
        self.assertEqual(updated['overlay_layouts'], old['overlay_layouts'])
        self.assertEqual(updated['overlay_monitor'], old['overlay_monitor'])
        self.assertEqual(server.validate_settings(updated, {'unified_overlay_enabled': False})['unified_overlay_layout'], updated['unified_overlay_layout'])
        for bad in ({'x': .9, 'y': 0, 'w': .2, 'h': .2, 'visible': True}, {'x': 0}):
            with self.assertRaises(ValueError):
                server.validate_settings(old, {'unified_overlay_layout': bad})

    def test_appearance_is_independent_and_monitor_is_forwarded(self):
        service = overlay.WindowsOverlay(enabled=False)
        layout = {'x': .1, 'y': .2, 'w': .6, 'h': .4, 'visible': True}
        service.set_unified_appearance(layout, 37)
        service.set_monitor('secondary')
        self.assertEqual(service.unified_layout, layout)
        self.assertEqual(service.unified_transparency, 37)
        self.assertEqual(service.purchase_transparency, 20)
        self.assertEqual(service.monitor, 'secondary')
        service.close()

    def test_settings_persist_without_changing_legacy_layouts(self):
        with tempfile.TemporaryDirectory() as directory:
            store = server.LocalStore(directory)
            old = copy.deepcopy(engine.DEFAULT_SETTINGS)
            changed = server.validate_settings(old, {'unified_overlay_enabled': True,
                'unified_overlay_transparency': 42,
                'unified_overlay_layout': {'x': .2, 'y': .1, 'w': .5, 'h': .4, 'visible': True}})
            self.assertTrue(store.write('settings.json', changed))
            restored = server.validate_settings(copy.deepcopy(engine.DEFAULT_SETTINGS), store.read('settings.json', {}))
            self.assertEqual(restored['unified_overlay_layout'], changed['unified_overlay_layout'])
            self.assertEqual(restored['unified_overlay_transparency'], 42)
            self.assertEqual(restored['overlay_custom_layouts'], old['overlay_custom_layouts'])

    def test_unified_takes_priority_over_purchase_and_resumes_after_notice(self):
        window = overlay_worker._WindowsOverlay.__new__(overlay_worker._WindowsOverlay)
        window.unified_packet, window.unified_deadline = {'type': 'unified'}, 20
        window.purchase_packet, window.purchase_deadline = {'type': 'purchase'}, 20
        window._position = Mock()
        with patch.object(overlay_worker.time, 'monotonic', return_value=10):
            window._resume_purchase()
        window._position.assert_called_once_with(window.unified_packet)

    def test_missing_current_values_are_not_reused(self):
        app = server.CoachApp.__new__(server.CoachApp)
        app.settings = {'unified_overlay_enabled': True, 'mode': 'live'}
        app.stop_event = Mock(is_set=Mock(return_value=False))
        app.current_complete = False
        app.unified_overlay_last = -100
        app.engine = Mock()
        app.engine._extract.return_value = (60, {}, {'championStats': {}}, {}, [])
        app.engine._player_view.return_value = {'level': None, 'kills': None, 'deaths': None,
                                                'assists': None, 'cs': None, 'cs_per_min': None, 'items': []}
        app.snapshot = {'player': {'gold': 1234, 'health_pct': 80, 'items_available': False}, 'events': []}
        app.purchase_overlay_plan = None
        app.purchase_selection = {'saved': False}
        app.purchase_guide = Mock()
        from threading import Lock
        app.purchase_guide._lock = Lock()
        app._ensure_overlay = Mock()
        app._ensure_overlay.return_value.show_unified.return_value = True
        app._sync_unified_overlay({}, 10)
        payload = app._ensure_overlay.return_value.show_unified.call_args.args[0]
        self.assertIsNone(payload['fields']['gold'])
        self.assertIsNone(payload['fields']['health'])
        self.assertIsNone(payload['inventory'])
        self.assertEqual(payload['state'], 'partida ativa')
        app.settings['mode'] = 'demo'
        app._sync_unified_overlay({}, 12)
        self.assertEqual(app._ensure_overlay.return_value.show_unified.call_args.args[0]['state'], 'demonstração')

    def test_expired_panel_hides_values_and_marks_stale(self):
        window = overlay_worker._WindowsOverlay.__new__(overlay_worker._WindowsOverlay)
        window.self_test = False
        window.purchase_deadline = 0
        window.unified_packet = overlay_worker._parse_packet(json.dumps(packet()))
        window.unified_packet['data']['fields']['gold'] = 500
        window.unified_deadline = 5
        window.deadline = 0
        window.packet = None
        window._position = Mock()
        window.inbox = Mock(take=Mock(return_value=None))
        with patch.object(overlay_worker.time, 'monotonic', return_value=10):
            window._poll()
        self.assertEqual(window.unified_packet['data']['state'], 'dados desatualizados')
        self.assertIsNone(window.unified_packet['data']['fields']['gold'])
        self.assertEqual(window.unified_packet['data']['events'], [])

    def test_session_cancellation_resets_throttle_and_clears_overlay(self):
        app = server.CoachApp.__new__(server.CoachApp)
        app.engine, app.player_profiles, app.friend_highlights = Mock(), Mock(), Mock()
        app.speech, app.notifications, app.overlay = Mock(), Mock(), Mock()
        app.unified_overlay_last = 100
        app._cancel_outputs()
        app.overlay.clear.assert_called_once()
        self.assertEqual(app.unified_overlay_last, -float('inf'))

    def test_disconnected_and_finished_states_contain_no_old_data(self):
        app = server.CoachApp.__new__(server.CoachApp)
        app.settings = {'unified_overlay_enabled': True}
        app.unified_overlay_last = -100
        app._ensure_overlay = Mock()
        app._ensure_overlay.return_value.show_unified.return_value = True
        for now, status in ((0, 'desconectado'), (2, 'partida encerrada')):
            app._unified_state(status, now)
            data = app._ensure_overlay.return_value.show_unified.call_args.args[0]
            self.assertEqual(data['state'], status)
            self.assertTrue(all(value is None for value in data['fields'].values()))
            self.assertEqual(data['events'], [])

    def test_reconnection_new_match_and_demo_do_not_reuse_prior_values(self):
        app = server.CoachApp.__new__(server.CoachApp)
        app.settings = {'unified_overlay_enabled': True, 'mode': 'live'}
        app.stop_event = Mock(is_set=Mock(return_value=False))
        app.current_complete = False
        app.unified_overlay_last = -100
        app.engine = engine.Engine(copy.deepcopy(engine.DEFAULT_SETTINGS))
        app.purchase_overlay_plan = None
        app.purchase_selection = {'saved': False}
        from threading import Lock
        app.purchase_guide = Mock()
        app.purchase_guide._lock = Lock()
        app._ensure_overlay = Mock()
        app._ensure_overlay.return_value.show_unified.return_value = True
        initial = raw(at=100, gold=900, events=[objective(1, 90)])
        app.snapshot = app.engine.update(initial, now=10)['snapshot']
        app._sync_unified_overlay(initial, 10)
        self.assertEqual(app._ensure_overlay.return_value.show_unified.call_args.args[0]['fields']['gold'], 900)
        app.unified_overlay_last = -100
        app._unified_state('desconectado', 11)
        self.assertIsNone(app._ensure_overlay.return_value.show_unified.call_args.args[0]['fields']['gold'])
        resumed = raw(at=103, gold=450, events=[objective(1, 90)])
        app.snapshot = app.engine.update(resumed, now=13)['snapshot']
        app._sync_unified_overlay(resumed, 13)
        data = app._ensure_overlay.return_value.show_unified.call_args.args[0]
        self.assertEqual(data['fields']['gold'], 450)
        self.assertEqual(len(data['events']), 1)
        new = raw(at=3, gold=100, champion='Lux')
        result = app.engine.update(new, now=15)
        self.assertTrue(result['reset'])
        app.snapshot = result['snapshot']
        app.unified_overlay_last = -100
        app._sync_unified_overlay(new, 15)
        data = app._ensure_overlay.return_value.show_unified.call_args.args[0]
        self.assertEqual(data['fields']['gold'], 100)
        self.assertEqual(data['events'], [])
        app.settings['mode'] = 'demo'
        app._sync_unified_overlay(new, 17)
        self.assertEqual(app._ensure_overlay.return_value.show_unified.call_args.args[0]['state'], 'demonstração')


if __name__ == '__main__':
    unittest.main()
