import copy
import unittest
from unittest.mock import Mock

from observed_matches import ObservedMatches, normalize


CHAMPION = {'id': 103, 'key': 'Ahri', 'name': 'Ahri'}
PLAYER = {'game_name': 'Test', 'tagline': 'BR1'}
GAME = {'id': 'match_1', 'created_at': '2026-10-30T07:17:31+09:00',
        'game_map': 'SUMMONERS_RIFT', 'game_type': 'SOLORANKED'}
PARTICIPANT = {'is_target': True, 'champion_id': 103, 'position': 'MID',
               'items': [3118, 1056], 'items_names': ['Item', 'Anel'],
               'rune': {'primary_rune_id': 8112}, 'stats': {'result': 'LOSE'}}


def detail(participant=PARTICIPANT):
    return {'data': {'game_detail': {**GAME, 'teams': [{'participants': [copy.deepcopy(participant)]}, {'participants': []}]}}}


class ObservedTests(unittest.TestCase):
    def test_normalize_keeps_slot_order_and_partial_runes(self):
        row = normalize(detail(), GAME, PLAYER, CHAMPION, 'MID')
        self.assertEqual(row['kind'], 'observed_inventory')
        self.assertEqual(row['item_ids'], [3118, 1056])
        self.assertEqual(row['runes'], {'primary_rune_id': 8112})
        self.assertEqual(row['participant'], PLAYER)
        self.assertNotIn('patch', row)
        config = row['configuration']
        self.assertEqual(config['association'], 'same_match_participant')
        self.assertEqual(config['items']['sequence_kind'], 'final_inventory')
        self.assertEqual(config['items']['ids'], [3118, 1056])
        self.assertEqual(config['runes'], {'completeness': 'partial', 'observed': {'primary_rune_id': 8112}})
        self.assertEqual(config['evidence']['participant'], PLAYER)
        self.assertEqual(config['evidence']['match_id'], GAME['id'])
        self.assertNotIn('skill_order', config)
        self.assertNotIn('summoner_spells', config)

    def test_different_matches_have_distinct_identifiers_in_same_context(self):
        first = normalize(detail(), GAME, PLAYER, CHAMPION, 'MID')['configuration']
        second_game = {**GAME, 'id': 'match_2'}
        second_detail = detail()
        second_detail['data']['game_detail']['id'] = 'match_2'
        second = normalize(second_detail, second_game, PLAYER, CHAMPION, 'MID')['configuration']
        self.assertNotEqual(first['id'], second['id'])
        self.assertEqual(first['context']['champion'], second['context']['champion'])
        self.assertEqual(first['context']['role'], second['context']['role'])

    def test_missing_runes_remain_absent_from_configuration(self):
        participant = {**PARTICIPANT, 'rune': None}
        row = normalize(detail(participant), GAME, PLAYER, CHAMPION, 'MID')
        self.assertNotIn('runes', row['configuration'])

    def test_rejects_wrong_target_context_and_incomplete_items(self):
        for change in ({'is_target': False}, {'champion_id': 1}, {'position': 'TOP'}, {'items_names': []}):
            with self.subTest(change=change):
                self.assertIsNone(normalize(detail({**PARTICIPANT, **change}), GAME, PLAYER, CHAMPION, 'MID'))
        altered = detail()
        altered['data']['game_detail']['game_type'] = 'FLEXRANKED'
        self.assertIsNone(normalize(altered, GAME, PLAYER, CHAMPION, 'MID'))

    def test_bounded_queries_deduplicate_and_cache(self):
        source = Mock()
        leader = {'region': 'BR', 'champion': '103', 'leaderboard': [{'summoner': PLAYER}, {'summoner': PLAYER}]}
        game = {**GAME, 'participants': [{'champion_id': 103, 'position': 'MID'}]}
        history = {'data': {'game_history': [game, game]}}
        source._call_tool.side_effect = [leader, history, detail(), history]
        service = ObservedMatches(source, clock=lambda: 100)
        first = service.fetch(CHAMPION, 'MID')
        self.assertEqual(len(first['matches']), 1)
        self.assertFalse(first['cached'])
        self.assertTrue(service.fetch(CHAMPION, 'MID')['cached'])
        self.assertEqual(source._call_tool.call_count, 4)

    def test_empty_and_source_failure(self):
        source = Mock()
        source._call_tool.return_value = {'region': 'BR', 'champion': '103', 'leaderboard': []}
        service = ObservedMatches(source, clock=lambda: 100)
        self.assertEqual(service.fetch(CHAMPION, 'MID')['matches'], [])
        source._call_tool.side_effect = OSError('offline')
        with self.assertRaises(ValueError):
            ObservedMatches(source).fetch(CHAMPION, 'MID')

    def test_expired_cache_falls_back_only_for_bounded_time(self):
        now = [100]
        source = Mock()
        source._call_tool.return_value = {'region': 'BR', 'champion': '103', 'leaderboard': []}
        service = ObservedMatches(source, clock=lambda: now[0])
        service.fetch(CHAMPION, 'MID')
        source._call_tool.side_effect = OSError('offline')
        now[0] = 701
        self.assertTrue(service.fetch(CHAMPION, 'MID')['stale'])
        now[0] = 3701
        with self.assertRaises(ValueError):
            service.fetch(CHAMPION, 'MID')

    def test_history_filters_other_champion_role_and_queue(self):
        source = Mock()
        player_entry = {'summoner': PLAYER}
        wrong_role = {**GAME, 'participants': [{'champion_id': 103, 'position': 'TOP'}]}
        wrong_champion = {**GAME, 'participants': [{'champion_id': 1, 'position': 'MID'}]}
        wrong_queue = {**GAME, 'game_type': 'FLEXRANKED', 'participants': [{'champion_id': 103, 'position': 'MID'}]}
        source._call_tool.side_effect = [
            {'region': 'BR', 'champion': '103', 'leaderboard': [player_entry]},
            {'data': {'game_history': [wrong_role, wrong_champion, wrong_queue]}},
        ]
        self.assertEqual(ObservedMatches(source).fetch(CHAMPION, 'MID')['matches'], [])
        self.assertEqual(source._call_tool.call_count, 2)
