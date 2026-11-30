import tempfile
import unittest
from unittest.mock import MagicMock

from dashboard_history import _explore
from history_store import HistoryStore
from tests.test_dashboard_evolution_ds04b12a import row


class EvolutionInteractionTests(unittest.TestCase):
    def test_chart_summaries_and_moving_window(self):
        rows = [{**row(i, result='win' if i % 2 else 'loss'), 'champion': 'Ahri',
                 'duration': 1200, 'role': 'MIDDLE', 'patch': '16.1'} for i in range(210)]
        data = _explore(rows, 'a', 'all', 'all')
        self.assertEqual(len(data['charts']), 200)
        last = data['charts'][-1]
        self.assertEqual(last['match_id'], 'BR1_209')
        self.assertEqual((last['kills'], last['deaths'], last['assists']), (4, 2, 6))
        self.assertEqual((last['duration'], last['role']), (1200, 'MIDDLE'))
        self.assertEqual(last['window_wins'], 3)
        self.assertEqual(last['moving'], 60)

    def test_missing_fields_and_local_profile_isolation(self):
        data = _explore([{**row(1), 'kills': None, 'duration': -1, 'role': 'UNKNOWN'}, row(2, profile='b')], 'a', 'all', 'all')
        self.assertEqual(len(data['charts']), 1)
        self.assertIsNone(data['charts'][0]['kills'])
        self.assertIsNone(data['charts'][0]['duration'])
        self.assertIsNone(data['charts'][0]['role'])

    def test_old_match_lookup_is_profile_scoped(self):
        with tempfile.TemporaryDirectory() as directory:
            store = HistoryStore(directory, MagicMock())
            for i in range(501):
                store.add_official('a', f'BR1_{i}', row(i))
            self.assertNotIn('BR1_0', [r['match_id'] for r in store.official_matches('a')])
            self.assertTrue(store.official_contains('a', 'BR1_0'))
            self.assertFalse(store.official_contains('b', 'BR1_0'))


if __name__ == '__main__':
    unittest.main()
