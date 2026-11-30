import copy
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest

from server import CoachApp, DEFAULT_SETTINGS, LocalHTTPServer


class SC08IsolatedUpgradeTests(unittest.TestCase):
    def test_previous_json_profile_migrates_and_survives_server_restart_and_shutdown(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            settings = copy.deepcopy(DEFAULT_SETTINGS)
            settings.update({'mode': 'live', 'role': 'SUPPORT'})
            settings['modules']['health'] = False
            (root / 'settings.json').write_text(json.dumps(settings), encoding='utf-8')
            history = [
                {'id': f'legacy-{i}', 'created_at': f'2026-10-{(i % 27) + 1:02d}T12:00:00+00:00',
                 'mode': 'live', 'game_mode': 'RIFT', 'champion': 'Lux', 'role': 'SUPPORT',
                 'completed': i != 54, 'result': 'win' if i != 54 else 'unknown',
                 'kills': None if i % 2 else i, 'deaths': 0, 'assists': None, 'cs_per_min': None}
                for i in range(55)
            ]
            (root / 'history.json').write_text(json.dumps(history), encoding='utf-8')
            original_history = (root / 'history.json').read_bytes()
            original_settings = (root / 'settings.json').read_bytes()

            app = CoachApp(root, no_voice=True, no_notifications=True, no_overlay=True)
            server = LocalHTTPServer(('127.0.0.1', 0), app)
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            conn = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=3)
            conn.request('GET', '/api/session', headers={'Host': server.expected_host, 'X-Setup-Token': server.token})
            response = conn.getresponse()
            self.assertEqual(response.status, 200)
            self.assertEqual(json.loads(response.read())['app']['name'], 'Setup Coach')
            conn.close()
            server.shutdown(); server.server_close(); worker.join(3)
            self.assertFalse(worker.is_alive())
            self.assertEqual(len(app.history), 55)
            self.assertEqual(app.settings['mode'], 'live')
            self.assertEqual(app.settings['role'], 'SUPPORT')
            self.assertFalse(app.settings['modules']['health'])
            app.close()

            self.assertEqual((root / 'history.json').read_bytes(), original_history)
            self.assertEqual((root / 'settings.json').read_bytes(), original_settings)
            self.assertTrue((root / 'history.sqlite3').is_file())
            self.assertEqual(len(list(root.glob('history.json.pre-sqlite-*.bak'))), 1)
            reopened = CoachApp(root, no_voice=True, no_notifications=True, no_overlay=True)
            try:
                self.assertEqual(len(reopened.history), 55)
                self.assertEqual(reopened.settings['mode'], 'live')
                self.assertEqual(reopened.settings['role'], 'SUPPORT')
                self.assertFalse(reopened.settings['modules']['health'])
                self.assertEqual(len({row['id'] for row in reopened.history}), 55)
            finally:
                reopened.close()


if __name__ == '__main__':
    unittest.main()
