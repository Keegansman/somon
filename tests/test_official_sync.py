"""Official sync uses synthetic Riot responses and temporary local storage."""
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch

from riot_api import RiotAPIError
from server import CoachApp

PUUID = 'p' * 40


def match(match_id, queue=420, puuid=PUUID):
    return {'metadata': {'matchId': match_id}, 'info': {'queueId': queue, 'gameStartTimestamp': 1700000000000,
            'gameDuration': 1200, 'gameVersion': '14.1', 'participants': [
                {'puuid': puuid, 'championName': 'Lux', 'teamPosition': 'MIDDLE', 'kills': 5,
                 'deaths': 2, 'assists': 8, 'totalMinionsKilled': 100, 'neutralMinionsKilled': 10, 'win': True}]}}


class OfficialSyncTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = CoachApp(self.tmp.name, no_voice=True, no_notifications=True, no_overlay=True)
        self.profile = self.app.player_profiles.account_action('create', {'riot_id': 'Teste#BR1', 'region': 'BR1'}, PUUID)['profiles'][0]
        self.api = MagicMock()
        self.api.status.return_value = {'configured': True}
        self.api.account_by_riot_id.return_value = {'puuid':PUUID, 'riot_id':'Teste#BR1'}
        self.api.match_ids.side_effect = lambda puuid, region, start, count, cancel: ['BR1_1', 'BR1_2'] if start == 0 else []
        self.api.match.side_effect = lambda match_id, region, cancel: match(match_id, 450 if match_id == 'BR1_2' else 420)
        self.app.riot_api = self.api

    def tearDown(self):
        self.app.close(); self.tmp.cleanup()

    def sync(self):
        self.app.start_official_sync({'profile_id': self.profile['id']})
        for _ in range(1000):
            if not self.app.official_status()['sync']['running']: return
            time.sleep(.01)
        self.fail('Sincronização não terminou')

    def test_initial_repeat_incremental_and_restart(self):
        self.sync()
        rows = self.app.history_store.official_matches(self.profile['id'])
        self.assertEqual({row['game_mode'] for row in rows}, {'RIFT', 'ARAM'})
        self.assertTrue(all(row['profile_id'] == self.profile['id'] and row['source'] == 'riot_api' for row in rows))
        self.assertEqual(self.app.history, [])
        self.sync()
        self.assertEqual(self.api.match.call_count, 2)
        self.api.match_ids.side_effect = lambda puuid, region, start, count, cancel: ['BR1_3', 'BR1_2', 'BR1_1'] if start == 0 else []
        self.sync()
        self.assertEqual(len(self.app.history_store.official_matches(self.profile['id'])), 3)
        self.assertEqual(self.app.history_store.official_sync_status(self.profile['id'])['imported_count'], 3)
        other = self.app.player_profiles.account_action('create', {'riot_id': 'Outro#BR1', 'region': 'BR1'}, 'q'*40)['profiles'][1]
        self.assertEqual(self.app.history_store.official_matches(other['id']), [])
        self.app.player_profiles.account_action('select', {'id': other['id']})
        self.assertEqual(self.app.official_status()['matches'], [])
        self.app.player_profiles.account_action('select', {'id': self.profile['id']})
        self.assertEqual(len(self.app.official_status()['matches']), 3)

    def test_offline_and_partial_retry(self):
        self.api.match.side_effect = [match('BR1_1'), RiotAPIError('offline', 'offline')]
        self.sync()
        self.assertEqual(len(self.app.history_store.official_matches(self.profile['id'])), 1)
        self.assertEqual(self.app.history_store.official_sync_status(self.profile['id'])['last_error'], 'offline')
        self.api.match.side_effect = lambda match_id, region, cancel: match(match_id)
        self.sync()
        self.assertEqual(len(self.app.history_store.official_matches(self.profile['id'])), 2)

    def test_forbidden_explained_without_secret_and_survives_restart(self):
        self.api.match_ids.side_effect = RiotAPIError('forbidden', 'synthetic-secret')
        self.sync()
        status = self.app.official_status()
        self.assertIn('403', status['sync']['message'])
        self.assertIn('chave pode ter expirado', status['sync']['message'])
        self.assertNotIn('synthetic-secret', str(status))
        self.assertEqual(status['stored']['last_error'], 'forbidden')
        self.app._official_sync['message'] = 'Sincronização não iniciada.'
        self.assertIn('403', self.app.official_status()['sync']['message'])

    def test_missing_key_and_wrong_profile_do_not_start(self):
        self.api.status.return_value = {'configured': False}
        with self.assertRaises(ValueError): self.app.start_official_sync({'profile_id': self.profile['id']})
        self.api.status.return_value = {'configured': True}
        with self.assertRaises(ValueError): self.app.start_official_sync({'profile_id': 'wrong'})
        self.assertEqual(self.app.history_store.official_matches(self.profile['id']), [])

    def test_missing_participant_and_unknown_mode(self):
        with self.assertRaises(ValueError): self.app._official_summary(match('BR1_1', puuid='x'*40), PUUID, self.profile['id'])
        row = self.app._official_summary(match('BR1_1', queue=1700), PUUID, self.profile['id'])
        self.assertEqual(row['game_mode'], 'OTHER')

    def test_deep_pagination_over_100_and_inventory_persisted_without_refetch(self):
        ids = [f'BR1_{i}' for i in range(1, 126)]
        self.api.match_ids.side_effect = lambda puuid, region, start, count, cancel: ids[start:start + count]
        def detailed(mid, region, cancel):
            payload = match(mid)
            player = payload['info']['participants'][0]
            player.update(championId=99, teamPosition='', individualPosition='MIDDLE',
                          **{f'item{i}': value for i, value in enumerate([1001, 3020, 3089, 0, 0, 0, 3340])})
            return payload
        self.api.match.side_effect = detailed
        self.sync()
        rows = self.app.history_store.official_matches(self.profile['id'], all_rows=True)
        self.assertEqual(len(rows), 125)
        self.assertTrue(all(r['items'] == [1001, 3020, 3089, 0, 0, 0, 3340] and r['role'] == 'MIDDLE' for r in rows))
        self.assertEqual(rows[0]['item_slots'], rows[0]['items'][:6])
        self.assertEqual(rows[0]['trinket'], 3340)
        self.assertEqual(rows[0]['champion_id'], 99)
        self.assertEqual(self.api.match_ids.call_args.kwargs['start'], 140)
        self.sync()
        self.assertEqual(self.api.match.call_count, 125)

    def test_repeated_page_stops_and_legacy_gaps_fill_without_replacing_result(self):
        self.app.history_store.add_official(self.profile['id'], 'BR1_1', {
            'match_id':'BR1_1', 'profile_id':self.profile['id'], 'role':None, 'kills':999, 'result':'loss', 'official_schema':1})
        self.api.match_ids.side_effect = lambda *args, **kwargs: ['BR1_1', 'BR1_2', 'BR1_1']
        self.sync()
        self.assertEqual(self.api.match_ids.call_count, 4)
        self.assertEqual(self.app.official_sync_progress()['sync']['state'], 'interrupted')
        rows = {r['match_id']:r for r in self.app.history_store.official_matches(self.profile['id'])}
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows['BR1_1']['kills'], 999)
        self.assertEqual(rows['BR1_1']['result'], 'loss')
        self.assertEqual(rows['BR1_1']['role'], 'MIDDLE')
        self.assertEqual(rows['BR1_1']['official_schema'], 2)

    def test_rate_limit_wait_is_cancellable_and_retries_are_bounded(self):
        operation = MagicMock(side_effect=[RiotAPIError('rate_limit', 'limit', 2), 42])
        with patch.object(self.app._official_sync_cancel, 'wait', return_value=False) as wait:
            self.assertEqual(self.app._official_call(self.profile, operation), 42)
            wait.assert_called_once_with(2)
        operation = MagicMock(side_effect=RiotAPIError('rate_limit', 'limit', 1))
        with patch.object(self.app._official_sync_cancel, 'wait', return_value=False):
            with self.assertRaises(RiotAPIError): self.app._official_call(self.profile, operation)
        self.assertEqual(operation.call_count, 4)

    def test_account_switch_after_response_does_not_commit(self):
        other = self.app.player_profiles.account_action('create', {'riot_id':'Outro#BR1','region':'BR1'}, 'q'*40)['profiles'][1]
        def changed(mid, region, cancel):
            self.app.player_profiles.account_action('select', {'id':other['id']})
            return match(mid)
        self.api.match.side_effect = changed
        self.sync()
        self.assertEqual(self.app.history_store.official_matches(self.profile['id']), [])
        self.assertEqual(self.app.history_store.official_sync_status(self.profile['id'])['last_error'], 'cancelled')

    def test_stop_event_prevents_any_history_request(self):
        self.app.stop_event.set()
        self.app._run_official_sync(dict(self.profile))
        self.api.match_ids.assert_not_called()
        self.api.match.assert_not_called()
        self.assertEqual(self.app.history_store.official_sync_status(self.profile['id'])['last_error'], 'cancelled')

    def test_creation_multiyear_over_lcu_window_progress_and_restart_cache(self):
        from datetime import datetime, timezone
        from history_store import HistoryStore
        ids = [f'BR1_{i}' for i in range(1, 206)]
        self.api.match_ids.side_effect = lambda puuid, region, start, count, cancel: ids[start:start + count]
        def created(mid, region, cancel):
            payload = match(mid)
            index = int(mid.split('_')[1])
            year = 2026 if index <= 70 else 2025 if index <= 140 else 2024
            payload['info']['gameCreation'] = int(datetime(year, 8, 14, tzinfo=timezone.utc).timestamp() * 1000)
            if index == 1: payload['info'].pop('gameStartTimestamp')
            return payload
        self.api.match.side_effect = created
        self.sync()
        rows = self.app.history_store.official_matches(self.profile['id'], all_rows=True)
        self.assertEqual(len(rows), 205)
        self.assertEqual({r['created_at'][:4] for r in rows}, {'2026', '2025', '2024'})
        self.assertTrue(all(r['date_source'] == 'gameCreation' for r in rows))
        progress = self.app.official_status()['sync']
        self.assertEqual(progress['examined'], 205)
        self.assertEqual(progress['stored_count'], 205)
        self.assertEqual(progress['current_year'], 2024)
        self.assertEqual(progress['state'], 'complete')
        self.assertEqual(progress['message'], 'Sincronização concluída: 205 partidas armazenadas localmente.')
        reloaded = HistoryStore(self.tmp.name, self.app.store)
        before = self.api.match.call_count
        self.assertEqual(reloaded.official_matches(self.profile['id'], all_rows=True), rows)
        self.assertEqual(self.api.match.call_count, before)
        self.sync()
        self.assertEqual(self.api.match.call_count, 205)
        self.assertEqual(self.app.official_status()['sync']['examined'], 205)
        self.assertEqual(self.app.official_status()['sync']['processed'], 0)

    def test_creation_upgrades_legacy_date_and_index_atomically(self):
        import json, sqlite3
        from contextlib import closing
        from datetime import datetime, timezone
        old = {'match_id':'BR1_1', 'profile_id':self.profile['id'], 'source':'riot_api',
               'created_at':'2026-01-01T00:00:00+00:00', 'official_schema':2, 'kills':999}
        self.app.history_store.add_official(self.profile['id'], 'BR1_1', old)
        timestamp = int(datetime(2024, 11, 20, tzinfo=timezone.utc).timestamp() * 1000)
        payload = match('BR1_1');payload['info']['gameCreation'] = timestamp
        summary = self.app._official_summary(payload, PUUID, self.profile['id'])
        store = self.app.history_store
        connect = store._connect
        class FailedCommit:
            def __init__(self): self.connection = connect()
            def execute(self, *args): return self.connection.execute(*args)
            def commit(self): raise sqlite3.OperationalError('fixture failure')
            def close(self): self.connection.close()
        with patch.object(store, '_connect', side_effect=FailedCommit):
            with self.assertRaises(sqlite3.OperationalError):
                store.merge_local_details(self.profile['id'], 'BR1_1', summary)
        self.assertEqual(store.official_matches(self.profile['id']), [old])
        self.assertTrue(store.merge_local_details(self.profile['id'], 'BR1_1', summary))
        self.assertFalse(store.merge_local_details(self.profile['id'], 'BR1_1', summary))
        with closing(sqlite3.connect(store.path)) as connection:
            date, raw = connection.execute('SELECT created_at,payload FROM official_matches WHERE match_id=?', ('BR1_1',)).fetchone()
        self.assertEqual(date, '2024-11-20T00:00:00+00:00')
        self.assertEqual(json.loads(raw)['created_at'], date)
        self.assertEqual(json.loads(raw)['kills'], 999)


if __name__ == '__main__': unittest.main()
