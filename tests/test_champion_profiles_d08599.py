import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from server import Handler

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / 'web' / 'champion-profiles.json'
EXPECTED = {58, 64, 103, 202, 89, 24, 234, 238, 51, 432,
            41, 48, 121, 11, 161, 31, 86, 777, 54, 150, 28, 55, 201, 157}


class ChampionProfileTests(unittest.TestCase):
    def test_initial_batch_complete_short_and_qualitative(self):
        data = json.loads(CATALOG.read_text(encoding='utf-8'))
        self.assertEqual(data['schema'], 1)
        self.assertEqual(data['locale'], 'pt-BR')
        self.assertEqual(data['scope'], 'general-kit-editorial')
        self.assertTrue(EXPECTED <= set(map(int, data['champions'])))
        self.assertLess(CATALOG.stat().st_size, 192 * 1024)
        for champion_id, row in data['champions'].items():
            with self.subTest(champion_id=champion_id):
                self.assertEqual(str(int(champion_id)), champion_id)
                self.assertIn(row['phase'], ('early', 'mid', 'late'))
                for field in ('name', 'threat', 'window', 'strength', 'weakness', 'power_spike'):
                    self.assertIsInstance(row[field], str)
                    self.assertTrue(row[field].strip())
                    self.assertLessEqual(len(row[field]), 180)
                    self.assertTrue(row[field].isprintable())
                    self.assertNotIn('<', row[field])
                self.assertTrue(row['source_url'].startswith('https://www.leagueoflegends.com/pt-br/champions/'))
                self.assertFalse({'wins', 'games', 'win_rate', 'cooldown', 'puuid'} & row.keys())
        self.assertEqual(data['champions']['432']['aliases'], ['Bard'])

    def request(self, path, **headers):
        handler = Handler.__new__(Handler)
        handler.path = path
        handler.headers = {'Host': '127.0.0.1:7777', **headers}
        handler.server = SimpleNamespace(expected_host='127.0.0.1:7777',
            origin='http://127.0.0.1:7777', token='fixture', app=Mock())
        handler._write = Mock()
        handler.do_GET()
        return handler

    def test_explicit_static_path_reads_only_public_catalog(self):
        handler = self.request('/champion-profiles.json')
        self.assertEqual(handler._write.call_args.args,
            (200, CATALOG.read_bytes(), 'application/json; charset=utf-8'))
        self.assertEqual(handler.server.app.mock_calls, [])

    def test_no_directory_or_traversal_allowance(self):
        for path in ('/web/champion-profiles.json', '/data/champion_profiles.json',
                     '/champion-profiles.json/../server.py', '/../server.py',
                     '/%2e%2e/server.py', '/settings.json', '/history.sqlite3'):
            with self.subTest(path=path):
                self.assertEqual(self.request(path)._write.call_args.args[0], 404)

    def test_host_and_origin_checks_preserved(self):
        self.assertEqual(self.request('/champion-profiles.json', Host='attacker.invalid')._write.call_args.args[0], 403)
        self.assertEqual(self.request('/champion-profiles.json', Origin='https://attacker.invalid')._write.call_args.args[0], 403)


if __name__ == '__main__':
    unittest.main()
