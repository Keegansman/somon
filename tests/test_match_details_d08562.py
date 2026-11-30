import tempfile
import threading
import time
import unittest
from unittest.mock import MagicMock

from history_store import HistoryStore
from match_details import MatchDetails, DetailsExtractionError, extract_details, extract_scoreboard, identity_key
from riot_api import RiotAPIError

PROFILE = {'id': 'fixture', 'region': 'BR1', 'puuid': 'p' * 40}


def payload(match_id='BR1_1', queue=2400):
    return {'metadata': {'matchId': match_id}, 'info': {'queueId': queue,
            'teams': [{'teamId': 100, 'win': True}, {'teamId': 200, 'win': False}],
            'participants': [{'puuid': PROFILE['puuid'] if i == 0 else str(i) * 40,
                              'teamId': 100 if i < 5 else 200} for i in range(10)]}}


class MatchDetailsRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.store = HistoryStore(self.folder.name, MagicMock())
        self.summary = {'match_id': 'BR1_1', 'profile_id': 'fixture', 'created_at': '2026-01-01T12:00:00Z'}
        self.store.add_official('fixture', 'BR1_1', self.summary)
        self.api = MagicMock()
        self.api.status.return_value = {'configured': True}
        self.api.match.return_value = payload()
        self.clock = [100.0]
        self.service = MatchDetails(self.store, self.api, lambda p: True,
                                    lambda p, m, k, d: self.store.add_official_details(p['id'], m, k, d),
                                    threading.Event(), clock=lambda: self.clock[0])

    def tearDown(self):
        self.wait()
        self.folder.cleanup()

    def wait(self):
        for _ in range(200):
            if not self.service.running:
                return
            time.sleep(.005)
        self.fail('Worker não terminou')

    def start(self, full=True):
        result = self.service.start(PROFILE, ['BR1_1'], full)
        self.wait()
        return result

    def status(self):
        return self.service.status(PROFILE, ['BR1_1'])

    def test_optional_fields_queue_2400_and_other_supported_queues(self):
        for queue in (2400, 450, 440, 420):
            with self.subTest(queue=queue):
                data = payload(queue=queue)
                local = data['info']['participants'][0]
                local.update({'summonerName': 'Nome legado', 'item0': 0, 'kills': 0})
                details = extract_details(data, PROFILE['puuid'], 'BR1_1')
                board = extract_scoreboard(data, PROFILE['puuid'], 'BR1_1')
                self.assertEqual(details['item_slots'], [0, None, None, None, None, None])
                self.assertEqual(len(board['participants']), 10)
                own = board['participants'][0]
                self.assertEqual(own['name'], 'Nome legado')
                self.assertIsNone(own['role'])
                self.assertIsNone(own['rune'])
                self.assertEqual(own['spells'], [None, None])
                self.assertTrue(own['win'])
                self.assertEqual(own['kills'], 0)
                self.assertIsNone(own['damage'])
                self.assertNotIn('puuid', own)
        self.start()
        self.assertEqual(self.status()['state'], 'ready')
        self.assertIn('scoreboard', self.status()['details']['BR1_1'])

    def test_all_rows_beyond_500_and_20(self):
        for i in range(2, 542):
            self.store.add_official('fixture', f'BR1_{i}', {**self.summary, 'match_id': f'BR1_{i}', 'created_at': '2026-11-20T12:00:00Z'})
        self.assertNotIn('BR1_1', {r['match_id'] for r in self.store.official_matches('fixture')})
        with unittest.mock.patch.object(self.store, 'official_matches', wraps=self.store.official_matches) as read:
            self.start()
            read.assert_called_once_with('fixture', strict=True, all_rows=True)
        self.assertEqual(self.api.match.call_count, 1)
        with self.assertRaises(ValueError):
            self.service.start(PROFILE, ['BR1_99999'], True)

    def test_manual_retry_bypasses_transient_300s_but_background_does_not(self):
        self.api.match.side_effect = RiotAPIError('offline', 'synthetic')
        self.start()
        self.assertEqual(self.status()['error'], 'offline')
        self.assertEqual(self.start(False)['state'], 'error')
        self.assertEqual(self.api.match.call_count, 1)
        self.api.match.side_effect = None
        self.start(True)
        self.assertEqual(self.api.match.call_count, 2)
        self.assertEqual(self.status()['state'], 'ready')
        self.assertEqual(self.status()['match_errors'], {})
        self.assertEqual(self.store.official_matches('fixture'), [self.summary])

    def test_real_rate_limit_deadline_is_respected_then_manual_retry_allowed(self):
        self.api.match.side_effect = RiotAPIError('rate_limit', 'synthetic', 7, http_status=429)
        self.start()
        self.assertEqual(self.status()['retry_after_seconds'], 7)
        self.assertEqual(self.start()['error'], 'rate_limit')
        self.clock[0] += 6
        self.assertEqual(self.start()['retry_after_seconds'], 1)
        self.assertEqual(self.api.match.call_count, 1)
        self.clock[0] += 1
        self.api.match.side_effect = None
        self.start()
        self.assertEqual(self.api.match.call_count, 2)
        self.assertEqual(self.status()['state'], 'ready')

    def test_extraction_error_is_explicit_and_recoverable(self):
        self.api.match.return_value = {'metadata': {'matchId': 'BR1_1'}, 'info': {}}
        self.start()
        status = self.status()
        self.assertEqual(status['state'], 'error')
        self.assertEqual(status['match_errors']['BR1_1']['category'], 'participants_unavailable')
        self.assertNotIn('BR1_1', status['details'])
        self.api.match.return_value = payload()
        self.start()
        self.assertEqual(self.status()['state'], 'ready')

    def test_not_found_and_unsupported_are_not_silent_ready(self):
        self.api.match.side_effect = RiotAPIError('not_found', 'synthetic', http_status=404)
        self.start()
        self.assertEqual(self.status()['match_errors']['BR1_1'], {'category': 'not_found', 'http_status': 404})
        self.api.match.side_effect = None
        data = payload()
        data['info']['participants'].append({'puuid': 'z' * 40, 'teamId': 100})
        self.api.match.return_value = data
        self.start()
        self.assertEqual(self.status()['error'], 'unsupported_mode')

    def test_identity_and_team_are_not_inferred(self):
        data = payload()
        data['info']['participants'][0].pop('teamId')
        with self.assertRaises(DetailsExtractionError) as failure:
            extract_scoreboard(data, PROFILE['puuid'], 'BR1_1')
        self.assertEqual(failure.exception.category, 'team_unavailable')
        data = payload()
        data['info']['participants'][1]['puuid'] = PROFILE['puuid']
        with self.assertRaises(DetailsExtractionError) as failure:
            extract_details(data, PROFILE['puuid'], 'BR1_1')
        self.assertEqual(failure.exception.category, 'player_ambiguous')

    def test_empty_old_scoreboard_is_replaced_without_rewriting_history(self):
        self.store.add_official_details('fixture', 'BR1_1', identity_key(PROFILE), {'scoreboard': {}})
        self.start()
        self.assertEqual(len(self.status()['details']['BR1_1']['scoreboard']['participants']), 10)
        self.assertEqual(self.store.official_matches('fixture'), [self.summary])


if __name__ == '__main__':
    unittest.main()
