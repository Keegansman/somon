"""Preview regressions: no visible windows, network or personal data."""
import copy
import json
import unittest
from unittest.mock import patch

import overlay
import overlay_worker
import test_overlay as overlay_tests
import test_server as server_tests


class PreviewServiceTests(unittest.TestCase):
    def service(self):
        service = overlay.WindowsOverlay(enabled=False)
        service._enabled = True
        service._status['available'] = True
        self.addCleanup(service.close)
        return service

    def test_real_preview_protocol_has_three_states_and_desktop_permission(self):
        service = self.service()
        receipt = service.begin_preview()
        layout = dict(service._layout('purchase'))
        with patch.object(overlay.threading, 'Timer'):
            self.assertTrue(service.preview_purchase(layout, 'secondary', transparency=65))
        packet = overlay_worker._parse_packet(json.dumps(service._purchase_pending))
        self.assertTrue(packet['preview'])
        self.assertEqual(packet['monitor'], 'secondary')
        self.assertEqual(packet['transparency'], 65)
        self.assertEqual(len(packet['items']), 3)
        self.assertTrue(packet['items'][0]['owned'])
        self.assertTrue(packet['items'][1]['affordable'])
        self.assertFalse(packet['items'][2]['affordable'])
        service._handle_packet({'type': 'sent', 'id': packet['id']})
        self.assertTrue(service.wait_for_preview(receipt, timeout=0))

    def test_both_receipts_required_and_errors_are_not_silent(self):
        service = self.service()
        receipt = service.begin_preview()
        self.assertTrue(service.notify('Teste', 'Dragão em ~45s', preview=True))
        first = service._pending['id']
        with patch.object(overlay.threading, 'Timer'):
            service.preview_purchase(service._layout('purchase'), 'primary')
        service._handle_packet({'type': 'sent', 'id': first})
        self.assertFalse(service.wait_for_preview(receipt, timeout=0))
        self.assertIn('prazo', service.status()['last_error'])
        service._handle_packet({'type': 'error', 'id': service._purchase_pending['id'], 'message': 'Falha GDI de prova'})
        self.assertFalse(service.wait_for_preview(receipt, timeout=0))
        self.assertEqual(service.status()['last_error'], 'Falha GDI de prova')

    def test_skipped_and_receipt_memory_are_bounded(self):
        service = self.service()
        for index in range(30):
            service._track_preview(str(index))
        self.assertEqual(len(service._preview_receipts), 8)
        service._handle_packet({'type': 'skipped', 'id': '29'})
        self.assertFalse(service.wait_for_preview(28, timeout=0))
        self.assertIn('cancelada', service.status()['last_error'])

    def test_normal_notice_still_requires_game_focus(self):
        service = self.service()
        service.notify('Teste', 'Aviso', preview=True, transparency=40)
        window = overlay_tests.OverlayWorkerProtocolTests().purchase_window()
        window._game_is_foreground = lambda: False
        allowed = overlay_worker._WindowsOverlay._allowed_on_screen
        self.assertTrue(allowed(window, service._pending))
        self.assertFalse(allowed(window, {'type': 'notify'}))
        self.assertEqual(service._pending['transparency'], 40)
        self.assertEqual(service.transparency, 20)


class NativePriorityTests(unittest.TestCase):
    def window(self):
        window = overlay_tests.OverlayWorkerProtocolTests().purchase_window()
        window.unified_packet = {'type': 'unified'}
        window.unified_deadline = 100
        return window

    def test_preview_overrides_unified_then_resumes_after_notice(self):
        window = self.window()
        packet = {'type': 'purchase', 'preview': True, 'created_at': 10}
        with patch.object(overlay_worker.time, 'time', return_value=10), patch.object(overlay_worker.time, 'monotonic', return_value=10):
            window._set_purchase(packet)
            window._position.assert_called_with(packet, purchase=True)
            window._position.reset_mock()
            window._resume_purchase()
            window._position.assert_called_once_with(packet, purchase=True)
            window.purchase_deadline = 9
            window._resume_purchase()
            window._position.assert_called_with(window.unified_packet)

    def test_normal_purchase_preserves_unified_priority(self):
        window = self.window()
        with patch.object(overlay_worker.time, 'time', return_value=10), patch.object(overlay_worker.time, 'monotonic', return_value=10):
            window._set_purchase({'type': 'purchase', 'created_at': 10})
        window._position.assert_not_called()

    def test_incoming_unified_cannot_replace_visible_preview(self):
        window = self.window()
        with patch.object(overlay_worker.time, 'time', return_value=10), patch.object(overlay_worker.time, 'monotonic', return_value=10), patch.object(overlay_worker, '_emit'):
            window._set_purchase({'type': 'purchase', 'preview': True, 'created_at': 10})
            window._position.reset_mock()
            window.inbox.put({'type': 'unified', 'id': 'u', 'created_at': 10})
            window._poll()
            window._position.assert_not_called()
            self.assertEqual(window.packet['type'], 'purchase')

    def test_expired_preview_resumes_existing_unified_panel(self):
        window = self.window()
        with patch.object(overlay_worker.time, 'time', return_value=10), patch.object(overlay_worker.time, 'monotonic', return_value=10):
            window._set_purchase({'type': 'purchase', 'preview': True, 'created_at': 10})
        with patch.object(overlay_worker.time, 'monotonic', return_value=16):
            window._poll()
        self.assertIsNone(window.purchase_packet)
        window._position.assert_called_with(window.unified_packet)


class ServerPreviewTests(unittest.TestCase):
    def setUp(self):
        self.fixture = server_tests.NotificationIntegrationTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.app = self.fixture.open_app()
        self.service = self.fixture.fake_overlay()
        self.factory = patch('server.WindowsOverlay', return_value=self.service)
        self.factory.start()
        self.addCleanup(self.factory.stop)

    def test_test_button_sends_both_previews_using_saved_layouts(self):
        before = copy.deepcopy(self.app.settings)
        result = self.app.action('test_overlay')
        self.assertTrue(result['ok'])
        self.assertTrue(self.service.notify.call_args.kwargs['preview'])
        self.assertEqual(self.service.notify.call_args.kwargs['duration_seconds'], 6)
        self.assertEqual(self.service.notify.call_args.kwargs['layout'], before['overlay_layouts']['RIFT']['alerts'])
        self.service.preview_purchase.assert_called_once_with(before['overlay_layouts']['RIFT']['purchase'], before['overlay_monitor'], after_seconds=6)
        self.service.wait_for_preview.assert_called_once()
        self.assertEqual(self.app.settings, before)

    def test_studio_uses_unsaved_appearance_and_returns_worker_error(self):
        before = copy.deepcopy(self.app.settings)
        data = dict(before['overlay_layouts']['RIFT'], monitor='secondary', transparency=30, purchase_transparency=60)
        self.service.wait_for_preview.return_value = False
        self.service.status.return_value['last_error'] = 'Falha nativa de prova'
        result = self.app.preview_overlay(data)
        self.assertFalse(result['ok'])
        self.assertEqual(result['last_error'], 'Falha nativa de prova')
        self.assertEqual(result['message'], result['last_error'])
        self.assertEqual(self.service.notify.call_args.kwargs['transparency'], 30)
        self.assertEqual(self.service.preview_purchase.call_args.kwargs['transparency'], 60)
        self.assertEqual(self.app.settings, before)
        for value in (-1, 81, True, '20'):
            with self.assertRaises(ValueError):
                self.app.preview_overlay(dict(data, transparency=value))


if __name__ == '__main__':
    unittest.main()
