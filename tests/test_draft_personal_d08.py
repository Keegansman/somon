import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from server import CoachApp


class DraftPersonalProfileTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.app = CoachApp(directory.name, no_voice=True, no_notifications=True, no_overlay=True)
        self.addCleanup(self.app.close)
        self.app.champion_assets.status = Mock(return_value={'champions': [
            {'id': 58, 'name': 'Renekton', 'key': 'Renekton'},
            {'id': 24, 'name': 'Jax', 'key': 'Jax'},
            {'id': 78, 'name': 'Poppy', 'key': 'Poppy'},
        ]})
        self.first = self.account('Primeira', 'a')
        self.second = self.account('Segunda', 'b')

    def account(self, name, char):
        result = self.app.player_profiles.account_action(
            'create', {'riot_id': f'{name}#BR1', 'region': 'BR1'}, char * 40 if char else None)
        return result['profiles'][-1]

    def select(self, profile):
        self.app.player_profiles.account_action('select', {'id': profile['id']})

    def match(self, profile, identifier, day, **fields):
        match_id = f'BR1_{identifier}'
        date = f'2026-10-{day:02d}T18:00:00Z' if day else None
        summary = {'profile_id': profile['id'], 'match_id': match_id, 'champion': 'Renekton',
                   'created_at': date, 'completed': True, 'result': 'win', 'queue_id': 420,
                   'source': 'riot_api', 'kills': 6, 'deaths': 2, 'assists': 4, 'role': 'TOP'}
        self.app.history_store.add_official(profile['id'], match_id, {**summary, **fields})

    def mastery(self, profile, level, *, complete=False):
        cache = self.app.mastery_cache
        key = cache.key(profile['puuid'], profile['region'])
        cache.write(key, {'updated': time.time(), 'complete': complete, 'entries': [
            {'champion_id': 58, 'level': level, 'points': 12345},
        ]})

    def test_partial_history_keeps_dates_queues_source_and_only_ten_recent(self):
        for day in range(2, 14):
            self.match(self.first, day, day)
        self.match(self.first, 20, 20, result='loss', source='lcu', queue_id=450, role=None, kills=None)
        self.match(self.first, 21, 21, completed=False)
        self.match(self.first, 22, None)
        self.match(self.first, 23, 1, champion_id=24)
        self.match(self.second, 30, 30)
        self.mastery(self.first, 11)
        before = self.app.history_store.path.read_bytes()
        with patch.object(self.app.mastery_cache, 'get', side_effect=AssertionError('Consulta externa')):
            result = self.app.mastery_history(58, personal=True)
        self.assertEqual(result['profile_id'], self.first['id'])
        self.assertEqual(result['champion_id'], 58)
        self.assertEqual(result['mastery']['level'], 11)
        self.assertFalse(result['mastery_complete'])
        self.assertNotIn(self.first['puuid'], str(result))
        data = result['history']
        self.assertEqual((data['stored_count'], data['matched_count'], data['count']), (16, 15, 13))
        self.assertEqual((data['wins'], data['losses'], data['kda_count']), (12, 1, 12))
        self.assertEqual(data['average_kda'], [6, 2, 4])
        self.assertEqual(data['queues'], [{'queue_id': 420, 'count': 12}, {'queue_id': 450, 'count': 1}])
        self.assertEqual(data['sources'], {'riot_api': 12, 'lcu': 1})
        self.assertEqual(data['role'], 'TOP')
        self.assertEqual((data['oldest'][:10], data['latest'][:10], data['last_known'][:10]),
                         ('2026-10-02', '2026-10-20', '2026-10-21'))
        self.assertEqual((data['coverage_oldest'][:10], data['coverage_latest'][:10]), ('2026-10-01', '2026-10-21'))
        self.assertEqual(len(data['recent']), 10)
        self.assertEqual([row['created_at'][8:10] for row in data['recent']],
                         ['20', '13', '12', '11', '10', '09', '08', '07', '06', '05'])
        self.assertEqual(self.app.history_store.path.read_bytes(), before)

    def test_selected_accounts_keep_history_and_mastery_separate(self):
        self.match(self.first, 1, 1)
        self.mastery(self.first, 11)
        self.select(self.second)
        result = self.app.mastery_history(58, personal=True)
        self.assertEqual(result['history']['stored_count'], 0)
        self.assertIsNone(result['mastery'])
        self.match(self.second, 2, 2, result='loss')
        self.mastery(self.second, 4, complete=True)
        result = self.app.mastery_history(58, personal=True)
        self.assertEqual((result['history']['count'], result['history']['wins'], result['mastery']['level']), (1, 0, 4))
        no_champion = self.app.mastery_history(78, personal=True)
        self.assertEqual((no_champion['history']['stored_count'], no_champion['history']['matched_count']), (1, 0))
        self.assertTrue(no_champion['mastery_complete'])
        self.assertIsNone(no_champion['mastery'])
        unconfirmed = self.account('Terceira', None)
        self.select(unconfirmed)
        self.assertEqual(self.app.mastery_history(58, personal=True)['reason'], 'unconfirmed_account')

    def test_switch_during_local_read_discards_response(self):
        original = self.app.dashboard_history.champion

        def switch(*args, **kwargs):
            result = original(*args, **kwargs)
            self.select(self.second)
            return result

        with patch.object(self.app.dashboard_history, 'champion', side_effect=switch):
            result = self.app.mastery_history(58, personal=True)
        self.assertIsNone(result['profile_id'])
        self.assertFalse(result['available'])
        self.assertNotIn('history', result)
