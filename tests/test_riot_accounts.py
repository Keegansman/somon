"""R2-01: local account registration with temporary storage only."""
import json
import http.client
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import MagicMock

from player_profiles import PlayerProfiles
from server import CoachApp, LocalStore, LocalHTTPServer
from league_client import LeagueClientError


class RiotAccountTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = LocalStore(self.tmp.name)
        self.profiles = PlayerProfiles(client=MagicMock(), store=self.store)

    def tearDown(self):
        self.tmp.cleanup()

    def test_create_multiple_select_main_and_reopen(self):
        first = self.profiles.account_action('create', {'riot_id': 'Primeiro#BR1', 'region': 'BR1'})['profiles'][0]
        second = self.profiles.account_action('create', {'riot_id': 'Segundo#NA1', 'region': 'NA1'})['profiles'][1]
        self.assertEqual(self.profiles.accounts()['main_id'], first['id'])
        self.profiles.account_action('main', {'id': second['id']})
        self.profiles.account_action('select', {'id': first['id']})
        reopened = PlayerProfiles(client=MagicMock(), store=self.store).accounts()
        self.assertEqual((reopened['main_id'], reopened['selected_id']), (second['id'], first['id']))
        self.assertIsNone(reopened['profiles'][0]['puuid'])
        self.assertFalse(reopened['auto_sync'])
        self.profiles.account_action('auto_sync', {'enabled': True})
        self.assertTrue(PlayerProfiles(client=MagicMock(), store=self.store).accounts()['auto_sync'])

    def test_edit_duplicate_and_remove_keep_history(self):
        self.store.write('history.json', [{'id': 'legacy-match'}])
        first = self.profiles.account_action('create', {'riot_id': 'Um#BR1', 'region': 'BR1'})['profiles'][0]
        second = self.profiles.account_action('create', {'riot_id': 'Dois#BR1', 'region': 'BR1'})['profiles'][1]
        with self.assertRaises(ValueError):
            self.profiles.account_action('edit', {'id': second['id'], 'riot_id': 'UM#BR1', 'region': 'BR1'})
        self.profiles.account_action('edit', {'id': second['id'], 'riot_id': 'Novo#BR1', 'region': 'BR1'})
        with self.assertRaises(ValueError):
            self.profiles.account_action('create', {'riot_id': 'novo#br1', 'region': 'BR1'})
        self.profiles.account_action('remove', {'id': first['id']})
        self.assertEqual(self.profiles.accounts()['main_id'], second['id'])
        self.assertEqual(self.store.read('history.json', []), [{'id': 'legacy-match'}])

    def test_invalid_or_incomplete_saved_file_falls_back_without_overwrite(self):
        path = Path(self.tmp.name) / 'riot-profiles.json'
        path.write_text(json.dumps({'profiles': [{'id': 'bad', 'riot_id': 'X#Y', 'region': 'BR1'}],
                                    'main_id': {}, 'selected_id': []}), encoding='utf-8')
        self.assertEqual(PlayerProfiles(store=self.store).accounts()['profiles'], [])
        path.write_text('{invalid', encoding='utf-8')
        self.assertEqual(PlayerProfiles(store=self.store).accounts()['selected_id'], None)
        self.assertTrue(list(Path(self.tmp.name).glob('riot-profiles.json.invalid-*')))

    def test_detection_requires_confirmation_and_no_guessing(self):
        app = CoachApp(self.tmp.name, no_voice=True, no_notifications=True, no_overlay=True)
        try:
            app.preparation.client.current_account = MagicMock(return_value={'gameName': 'Conta', 'tagLine': 'BR1', 'puuid': 'a' * 40})
            found = app.detect_account()
            self.assertEqual(found['riot_id'], 'Conta#BR1')
            self.assertEqual(app.account_status()['profiles'], [])
            with self.assertRaises(ValueError):
                app.account_action({'action': 'create', 'riot_id': 'Outra#BR1', 'region': 'BR1', 'confirmation_token': found['confirmation_token']})
            saved = app.account_action({'action': 'create', 'riot_id': 'Conta#BR1', 'region': 'BR1', 'confirmation_token': found['confirmation_token']})
            self.assertTrue(saved['profiles'][0]['has_puuid'])
            self.assertNotIn('puuid', saved['profiles'][0])
            app.preparation.client.current_account = MagicMock(return_value={'displayName': 'Incompleto'})
            self.assertFalse(app.detect_account()['ok'])
        finally:
            app.close()

    def test_http_auth_and_client_closed(self):
        app = CoachApp(self.tmp.name, no_voice=True, no_notifications=True, no_overlay=True)
        server = LocalHTTPServer(('127.0.0.1', 0), app)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            app.preparation.client.current_account = MagicMock(side_effect=LeagueClientError('closed'))
            connection = http.client.HTTPConnection('127.0.0.1', server.server_port)
            connection.request('GET', '/api/riot-profiles', headers={'Host': server.expected_host})
            self.assertEqual(connection.getresponse().status, 401)
            connection.close()
            connection = http.client.HTTPConnection('127.0.0.1', server.server_port)
            connection.request('POST', '/api/riot-profiles/detect', '{}',
                               {'Host': server.expected_host, 'X-Setup-Token': server.token, 'Content-Type': 'application/json'})
            response = connection.getresponse()
            self.assertEqual(response.status, 503)
            self.assertIn('Cliente LoL indisponível', response.read().decode('utf-8'))
            connection.close()
        finally:
            server.shutdown(); server.server_close(); app.close(); thread.join(2)

    def test_session_key_endpoint_requires_token_and_never_returns_key(self):
        app = CoachApp(self.tmp.name, no_voice=True, no_notifications=True, no_overlay=True)
        app.riot_api.set_key('')
        app.riot_api._proxy_url = ''
        server = LocalHTTPServer(('127.0.0.1', 0), app)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            body = '{"key":"synthetic-key"}'
            headers = {'Host': server.expected_host, 'Content-Type': 'application/json'}
            conn = http.client.HTTPConnection('127.0.0.1', server.server_port)
            conn.request('POST', '/api/riot/key', body, headers)
            self.assertEqual(conn.getresponse().status, 401)
            conn.close()
            self.assertFalse(app.riot_api.status()['configured'])
            headers['X-Setup-Token'] = server.token
            conn = http.client.HTTPConnection('127.0.0.1', server.server_port)
            conn.request('POST', '/api/riot/key', body, headers)
            response = conn.getresponse()
            self.assertEqual(response.status, 200)
            self.assertNotIn('synthetic-key', response.read().decode())
            conn.close()
            self.assertTrue(app.riot_api.status()['configured'])
            self.assertNotIn('synthetic-key', str(app.diagnostics()))
            self.assertFalse(app._official_sync['running'])
            for path in Path(self.tmp.name).rglob('*'):
                if path.is_file(): self.assertNotIn(b'synthetic-key', path.read_bytes())
            with self.assertRaises(ValueError): app.riot_api.set_key('bad\nkey')
            self.assertTrue(app.riot_api.status()['configured'])
        finally:
            server.shutdown(); server.server_close(); app.close(); thread.join(2)
