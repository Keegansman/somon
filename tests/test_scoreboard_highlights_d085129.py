import copy
import json
import unittest

from match_details import extract_scoreboard
from local_scoreboard import lcu_game_details
from tests.test_match_details_d08562 import payload, PROFILE
from tests.test_aram_details_d08569 import game, LOCAL, CATALOG


class ScoreboardHighlightsTests(unittest.TestCase):
    def test_optional_fields_keep_old_shape(self):
        board = extract_scoreboard(payload(), PROFILE['puuid'], 'BR1_1')
        for player in board['participants']:
            self.assertNotIn('first_blood', player)
            self.assertNotIn('multi_kill', player)

    def test_riot_metadata_and_input_unchanged(self):
        data = payload()
        for index, player in enumerate(data['info']['participants']):
            player['firstBloodKill'] = index == 0
            player['largestMultiKill'] = 2 + index % 4
        before = copy.deepcopy(data)
        board = extract_scoreboard(data, PROFILE['puuid'], 'BR1_1')
        self.assertTrue(board['participants'][0]['first_blood'])
        self.assertFalse(board['participants'][1]['first_blood'])
        self.assertEqual([p['multi_kill'] for p in board['participants']], [2 + i % 4 for i in range(10)])
        self.assertEqual(data, before)
        self.assertNotIn(PROFILE['puuid'], json.dumps(board))

    def test_invalid_optional_values_omitted(self):
        for value in [None, '3', True, False, -1, 0, 1, 6, 3.0, {}, []]:
            with self.subTest(value=value):
                data = payload()
                data['info']['participants'][0]['largestMultiKill'] = value
                data['info']['participants'][0]['firstBloodKill'] = 'true'
                player = extract_scoreboard(data, PROFILE['puuid'], 'BR1_1')['participants'][0]
                self.assertNotIn('multi_kill', player)
                self.assertNotIn('first_blood', player)

    def test_lcu_stats_reach_same_extractor(self):
        data = game()
        data['participants'][0]['stats'].update(firstBloodKill=True, largestMultiKill=4)
        board = lcu_game_details(data, LOCAL, 'BR1_1', 'BR1', CATALOG)['scoreboard']
        self.assertTrue(board['participants'][0]['first_blood'])
        self.assertEqual(board['participants'][0]['multi_kill'], 4)
        self.assertNotIn(LOCAL, json.dumps(board))


if __name__ == '__main__':
    unittest.main()
