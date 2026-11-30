import copy
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from unittest.mock import MagicMock

from history_store import HistoryStore
from local_scoreboard import lcu_game_details
from match_details import extract_scoreboard, extract_team_objectives, identity_key
from tests.test_match_details_d08562 import payload, PROFILE
from tests.test_aram_details_d08569 import game, LOCAL, CATALOG


class HistoryObjectivesTests(unittest.TestCase):
    def test_riot_objectives_are_optional_allowlisted_and_immutable(self):
        data = payload()
        data['info']['teams'][0]['objectives'] = {
            key: {'kills': value, 'private': 'not-copied'}
            for key, value in [('dragon', 3), ('baron', 1), ('riftHerald', 0), ('tower', 8), ('horde', 6)]}
        data['info']['teams'][0]['objectives']['champion'] = {'kills': 40}
        data['info']['teams'][1]['objectives'] = {'dragon': {'kills': 1}, 'tower': {'kills': 2}}
        before = copy.deepcopy(data)
        board = extract_scoreboard(data, PROFILE['puuid'], 'BR1_1')
        self.assertEqual(board['team_objectives'], {
            '100': {'dragon': 3, 'baron': 1, 'riftHerald': 0, 'tower': 8, 'horde': 6},
            '200': {'dragon': 1, 'tower': 2}})
        self.assertEqual(data, before)
        self.assertNotIn('private', json.dumps(board))
        self.assertNotIn(PROFILE['puuid'], json.dumps(board))

    def test_absent_objectives_preserve_old_scoreboard_shape(self):
        data = payload()
        board = extract_scoreboard(data, PROFILE['puuid'], 'BR1_1')
        self.assertEqual(set(board), {'participants', 'unassigned_participants'})
        data['info'].pop('teams')
        without_teams = extract_scoreboard(data, PROFILE['puuid'], 'BR1_1')
        self.assertNotIn('team_objectives', without_teams)
        self.assertEqual(len(without_teams['participants']), 10)

    def test_invalid_counters_never_become_zero(self):
        for value in [None, -1, True, False, 1.5, '2', 10001, {}, [], {'kills': True}]:
            with self.subTest(value=value):
                self.assertEqual(extract_team_objectives([{'teamId': 100, 'objectives': {'dragon': value}}]), {})
        self.assertEqual(extract_team_objectives([{'teamId': 100, 'objectives': {'dragon': {'kills': 0}}}]), {'100': {'dragon': 0}})

    def test_partial_and_duplicate_team_data(self):
        self.assertEqual(extract_team_objectives([
            {'teamId': 100, 'objectives': {'dragon': {'kills': 2}}},
            {'teamId': 100, 'objectives': {'dragon': {'kills': 4}}},
            {'teamId': 200, 'objectives': {'baron': {'kills': 1}}},
            {'teamId': 300, 'objectives': {'tower': {'kills': 10}}}, None]), {'200': {'baron': 1}})
        for value in [None, {}, 'teams', 2]:
            self.assertEqual(extract_team_objectives(value), {})

    def test_lcu_objective_payload_reaches_same_extractor(self):
        data = game()
        data['teams'] = [{'teamId': 100, 'objectives': {'dragon': {'kills': 2}, 'baron': {'kills': 0}}},
                         {'teamId': 200, 'objectives': {'riftHerald': {'kills': 1}, 'tower': {'kills': 3}}}]
        before = copy.deepcopy(data)
        board = lcu_game_details(data, LOCAL, 'BR1_1', 'BR1', CATALOG)['scoreboard']
        self.assertEqual(board['team_objectives'], {'100': {'dragon': 2, 'baron': 0}, '200': {'riftHerald': 1, 'tower': 3}})
        self.assertEqual(board['source'], 'lcu')
        self.assertEqual(data, before)

    def test_lcu_legacy_counters_and_old_games(self):
        data = game()
        self.assertNotIn('team_objectives', lcu_game_details(data, LOCAL, 'BR1_1', 'BR1', CATALOG)['scoreboard'])
        data['teams'] = [{'teamId': 100, 'dragonKills': 2, 'baronKills': 1, 'riftHeraldKills': 0, 'towerKills': 8, 'hordeKills': 6}]
        self.assertEqual(lcu_game_details(data, LOCAL, 'BR1_1', 'BR1', CATALOG)['scoreboard']['team_objectives'],
                         {'100': {'dragon': 2, 'baron': 1, 'riftHerald': 0, 'tower': 8, 'horde': 6}})

    def test_old_and_enriched_cache_roundtrip_without_schema_change(self):
        with tempfile.TemporaryDirectory() as folder:
            store = HistoryStore(folder, MagicMock())
            for mid in ['BR1_1', 'BR1_2']:
                store.add_official(PROFILE['id'], mid, {'match_id': mid, 'created_at': '2026-11-24'})
            with closing(sqlite3.connect(store.path)) as con:
                schema = con.execute("SELECT name,sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY name").fetchall()
            old = {'scoreboard': extract_scoreboard(payload(), PROFILE['puuid'], 'BR1_1')}
            data = payload('BR1_2')
            data['info']['teams'][0]['objectives'] = {'dragon': {'kills': 2}}
            new = {'scoreboard': extract_scoreboard(data, PROFILE['puuid'], 'BR1_2')}
            key = identity_key(PROFILE)
            store.add_official_details(PROFILE['id'], 'BR1_1', key, old)
            store.add_official_details(PROFILE['id'], 'BR1_2', key, new)
            result = store.official_details(PROFILE['id'], key, ['BR1_1', 'BR1_2'])
            self.assertEqual(result['BR1_1'], old)
            self.assertEqual(result['BR1_2'], new)
            with closing(sqlite3.connect(store.path)) as con:
                self.assertEqual(con.execute("SELECT name,sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY name").fetchall(), schema)


if __name__ == '__main__':
    unittest.main()
