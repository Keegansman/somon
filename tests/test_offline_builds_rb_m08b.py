import time
import unittest
from unittest.mock import patch
from offline_builds import load_current, find_builds, draft_status, read_package


class OfflineBuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.package = load_current()

    def test_local_coverage_and_metadata(self):
        self.assertIsNotNone(self.package)
        self.assertEqual(len(self.package['champions']), 173)
        self.assertEqual(len(self.package['builds']), 280)
        self.assertIsNone(self.package['patch'])
        self.assertEqual(self.package['source_trend_version'], '16.21')
        self.assertEqual(draft_status(self.package)['counters'], [])

    def test_builds_independent_and_patch_not_invented(self):
        result = find_builds(self.package, 1, 'MID', 'RIFT', '16.21.1')
        self.assertEqual(result['patch_status'], 'não confirmado')
        self.assertGreater(len(result['data']['rune_pages']), 0)
        self.assertGreater(len(result['data']['item_builds']), 0)
        self.assertEqual(result['data']['source'], 'OP.GG')
        self.assertIsNone(find_builds(self.package, 1, 'MID', 'ARAM'))
        self.assertIsNone(find_builds(self.package, 1, 'JUNGLE', 'RIFT'))
        result['data']['rune_pages'].clear()
        self.assertTrue(find_builds(self.package, 1, 'MID', 'RIFT')['data']['rune_pages'])

    def test_missing_package_and_no_network(self):
        with patch('socket.socket', side_effect=AssertionError('rede não permitida')):
            self.assertIsNotNone(load_current())
            self.assertFalse(draft_status(None)['available'])
        with self.assertRaises((OSError, ValueError)):
            read_package('arquivo-inexistente.json')

    def test_current_and_old_version_are_distinguished(self):
        row = find_builds(self.package, 1, 'MID', 'RIFT')
        data = row['data']; data['patch'] = '16.20'
        replacement = {'builds': {(1, 'MID'): {'data': data, 'cached_at': row['cached_at']}}}
        self.assertEqual(find_builds(replacement, 1, 'MID', 'RIFT', '16.21.1')['patch_status'], 'desatualizado')
        self.assertEqual(find_builds(replacement, 1, 'MID', 'RIFT', '16.20.1')['patch_status'], 'atual')

    def test_only_revealed_opponent_and_confirmed_patch_match(self):
        row = {'champion_id': 1, 'opponent_id': 2, 'role': 'MID', 'mode': 'RIFT',
               'result': 'favorable', 'sample_games': 500, 'win_rate': 53.0,
               'source': 'Fonte de teste', 'source_url': 'https://example.test/', 'patch': '16.21'}
        fixture = {'patch': None, 'source_trend_version': '16.21', 'matchups': [row]}
        self.assertEqual(draft_status(fixture, [2])['counters'], [])
        self.assertEqual(draft_status(fixture, [3], '16.21')['counters'], [])
        self.assertEqual(draft_status(fixture, [2], '16.20')['counters'], [])
        self.assertEqual(draft_status(fixture, [2], '16.21.1')['counters'], [])
        self.assertEqual(draft_status(fixture, [2], '16.21.1', {'Fonte de teste'})['counters'][0]['role'], 'MID')
        self.assertEqual(draft_status(fixture, [2], '16.21.1', {'Outra fonte'})['counters'], [])
        self.assertEqual(draft_status(fixture, [2], '16.20', {'Fonte de teste'})['counters'], [])
        self.assertEqual(draft_status(fixture, [3], '16.21.1', {'Fonte de teste'})['counters'], [])
        self.assertEqual(draft_status(fixture, [2], '16.21x', {'Fonte de teste'})['counters'], [])
        row['patch'] = None
        self.assertEqual(draft_status(fixture, [2], '16.21', {'Fonte de teste'})['counters'], [])

    def test_weak_counter_orientation_uses_explicit_opponent_rate(self):
        row = {'champion_id': 1, 'opponent_id': 2, 'role': 'TOP', 'mode': 'RIFT',
               'result': 'unfavorable', 'sample_games': 100, 'wins': 41, 'win_rate': 41,
               'counter_win_rate': 59, 'source': 'Fonte de teste', 'source_url': 'https://example.test/', 'patch': '16.21'}
        fixture = {'patch': None, 'source_trend_version': None, 'matchups': [row]}
        found = draft_status(fixture, [1], '16.21', {'Fonte de teste'})['counters']
        self.assertEqual((found[0]['champion_id'], found[0]['opponent_id'], found[0]['win_rate']), (2, 1, 59))
        self.assertNotIn('wins', found[0])
        del row['counter_win_rate']
        self.assertEqual(draft_status(fixture, [1], '16.21', {'Fonte de teste'})['counters'], [])


if __name__ == '__main__': unittest.main()
