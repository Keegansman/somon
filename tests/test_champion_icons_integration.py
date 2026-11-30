"""Champion portraits stay public, read-only and separate from match history.

Application instances use temporary data. HTTP tests bind only an ephemeral
loopback port and replace the portrait service; they never fetch Riot assets.
"""
import copy
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import MagicMock, call, patch

from champion_assets import ChampionAssetsError
from server import CoachApp, LocalHTTPServer


def catalog():
    return {'available': True, 'state': 'ready', 'version': '16.21.1',
            'updated_at': '2026-10-26T18:00:00+00:00', 'ready': 1, 'total': 1,
            'message': 'Retratos disponíveis no cache local.',
            'champions': [{'id': 103, 'name': 'Ahri', 'key': 'Ahri',
                           'icon': '/assets/game/champion/103.png'}]}


class ChampionIconsAppIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.app = CoachApp(self.tmp.name, no_voice=True, no_notifications=True,
                            no_overlay=True)
        self.addCleanup(self.app.close)
        self.service = self.app.champion_assets = MagicMock()
        self.value = catalog()
        self.service.status.side_effect = lambda: self.value

    def test_state_reads_only_the_in_memory_status_and_returns_a_deep_copy(self):
        with patch.object(Path, 'open', side_effect=AssertionError('Disk access in state')):
            state = self.app.state()
        self.assertEqual(state['champion_icons'], self.value)
        self.assertEqual(self.service.mock_calls, [call.status(), call.card_cache_status()])
        state['champion_icons']['champions'][0]['name'] = 'Changed only in response'
        self.assertEqual(self.value['champions'][0]['name'], 'Ahri')
        self.service.icon.assert_not_called()
        self.service.request.assert_not_called()
        self.service.start.assert_not_called()

    def test_public_asset_state_does_not_enter_export_history_or_settings(self):
        settings, history = copy.deepcopy(self.app.settings), copy.deepcopy(self.app.history)
        self.assertEqual(self.app.state()['champion_icons']['ready'], 1)
        exported = self.app.export()
        self.assertNotIn('champion_icons', exported)
        self.assertNotIn('champion_assets', exported)
        self.assertNotIn('/assets/game/champion/', json.dumps(exported))
        self.assertEqual(self.app.settings, settings)
        self.assertEqual(self.app.history, history)
        self.assertFalse((Path(self.tmp.name) / 'history.json').exists())

    def test_static_portraits_remain_available_in_demo_pause_and_disconnection(self):
        for mode, paused, connection in [('demo', False, 'demo'), ('live', True, 'connected'),
                                         ('live', False, 'disconnected')]:
            with self.subTest(mode=mode, paused=paused, connection=connection):
                self.app.settings.update(mode=mode, paused=paused)
                self.app.connection = connection
                self.assertEqual(self.app.state()['champion_icons'], self.value)
        self.service.clear.assert_not_called()
        self.assertEqual(self.app.history, [])

    def test_worker_lifecycle_is_separate_from_the_game_poll(self):
        with patch.object(self.app.patch_catalog, 'start'), patch.object(self.app.preparation, 'start'), \
                patch.object(self.app.item_assets, 'start'), \
                patch.object(self.app.player_profiles, 'start'), \
                patch.object(self.app.friend_highlights, 'start'), \
                patch.object(self.app.queue_status, 'start'), \
                patch.object(self.app.purchase_guide, 'start'), \
                patch.object(self.app.lcu_history, 'start'), \
                patch('server.threading.Thread') as game_thread:
            self.app.start()
        self.service.start.assert_called_once_with()
        self.service.icon.assert_not_called()
        self.service.request.assert_not_called()
        game_thread.return_value.start.assert_called_once_with()
        self.app.close()
        self.service.close.assert_called_once_with()


class ChampionIconsHttpIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = CoachApp(self.tmp.name, no_voice=True, no_notifications=True,
                            no_overlay=True)
        self.service = self.app.champion_assets = MagicMock()
        self.service.status.return_value = catalog()
        self.service.icon.return_value = (b'validated-png-from-cache', 'image/png')
        self.server = LocalHTTPServer(('127.0.0.1', 0), self.app)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.app.close()
        self.thread.join(2)
        self.tmp.cleanup()

    def request(self, path, method='GET', *, token=False, extra=None):
        headers = {'Host': self.server.expected_host}
        if token:
            headers['X-Setup-Token'] = self.server.token
        body = None
        if method == 'POST':
            headers['Content-Type'] = 'application/json'
            body = b'{}'
        headers.update(extra or {})
        connection = http.client.HTTPConnection('127.0.0.1', self.server.server_port,
                                                 timeout=3)
        try:
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            raw = response.read()
            return response.status, dict(response.getheaders()), raw
        finally:
            connection.close()

    def test_exact_numeric_png_is_a_public_local_image_with_csp(self):
        settings, history = copy.deepcopy(self.app.settings), copy.deepcopy(self.app.history)
        status, headers, body = self.request('/assets/game/champion/103.png')
        self.assertEqual((status, body), (200, b'validated-png-from-cache'))
        self.assertEqual(headers['Content-Type'], 'image/png')
        self.assertIn("img-src 'self' data:", headers['Content-Security-Policy'])
        self.assertEqual(headers['X-Content-Type-Options'], 'nosniff')
        self.service.icon.assert_called_once_with(103)
        self.service.request.assert_not_called()
        self.assertEqual(self.app.settings, settings)
        self.assertEqual(self.app.history, history)

    def test_host_and_origin_guards_apply_before_cache_access(self):
        for headers in ({'Host': 'attacker.example'}, {'Origin': 'https://attacker.example'},
                        {'Origin': 'null'}):
            with self.subTest(headers=headers):
                status, _, _ = self.request('/assets/game/champion/103.png', extra=headers)
                self.assertEqual(status, 403)
        self.service.icon.assert_not_called()

    def test_unknown_asset_paths_never_reach_the_service(self):
        for path in ('/assets/game/champion/0.png', '/assets/game/champion/-1.png',
                     '/assets/game/champion/True.png', '/assets/game/champion/1.5.png',
                     '/assets/game/champion/10000000.png', '/assets/game/champion/103.svg',
                     '/assets/game/champion/../private.png', '/assets/game/champion/%2e%2e.png',
                     '/assets/game/champion/https://example.com/a.png',
                     '/assets/game/champion/103.png/private', '/assets/game/portrait/103.png',
                     '/champion-assets/catalog.json', '/champion-assets/103.png'):
            with self.subTest(path=path):
                self.assertEqual(self.request(path)[0], 404)
        self.service.icon.assert_not_called()

    def test_unavailable_portrait_is_a_generic_404_without_raw_error_details(self):
        for error in (ChampionAssetsError('PRIVATE_CREDENTIAL_AND_PATH'),
                      OSError('PRIVATE_CREDENTIAL_AND_PATH')):
            with self.subTest(error=type(error).__name__):
                self.service.icon.side_effect = error
                status, headers, raw = self.request('/assets/game/champion/103.png')
                self.assertEqual(status, 404)
                self.assertNotIn(b'PRIVATE_CREDENTIAL_AND_PATH', raw)
                self.assertEqual(json.loads(raw)['error'], 'Ícone indisponível.')
                self.assertIn('Content-Security-Policy', headers)

    def test_asset_route_has_no_post_write_operation(self):
        self.assertEqual(self.request('/assets/game/champion/103.png', 'POST')[0], 401)
        self.assertEqual(self.request('/assets/game/champion/103.png', 'POST', token=True)[0], 404)
        self.service.icon.assert_not_called()
        self.assertEqual(self.app.history, [])

    def test_cache_folder_and_module_cannot_be_downloaded(self):
        for path in ('/champion_assets.py', '/game-assets/champions/catalog.json',
                     '/assets/game/champion/catalog.json', '/assets/game/champion/manifest.json'):
            with self.subTest(path=path):
                self.assertEqual(self.request(path)[0], 404)
        self.service.icon.assert_not_called()


if __name__ == '__main__':
    unittest.main()
