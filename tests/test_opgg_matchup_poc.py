import copy
import json
import unittest
from offline_builds import load_current, validate_package, find_matchups, draft_status
from tools.opgg_matchup_poc import normalize


def sample():
    return {'champion': 'Exemplo', 'position': 'TOP', 'data': {'summary': {'id': 1},
            'strong_counters': [{'champion_id': 2, 'champion_name': 'Oponente', 'play': 100, 'win': 55,
                                 'my_win_rate': 0.55, 'counter_win_rate': 0.45, 'win_rate': 0.55}],
            'weak_counters': [], 'trends': {'win': {'version': '16.22'}}}}


def convert(value):
    return normalize(json.dumps(value), 1, 'Exemplo', 'TOP',
                     'https://op.gg/lol/champions/annie/build/top', '2026-11-05T00:00:00+00:00')


class MatchupProofTests(unittest.TestCase):
    def test_semantics_and_unknown_patch(self):
        row = convert(sample())[0]
        self.assertEqual((row['champion_id'], row['opponent_id'], row['result']), (1, 2, 'favorable'))
        self.assertEqual((row['sample_games'], row['wins'], row['win_rate'], row['counter_win_rate']), (100, 55, 55, 45))
        self.assertIsNone(row['patch']); self.assertEqual(row['source_trend_version'], '16.22')
        package = {'matchups': [row], 'patch': None, 'source_trend_version': '16.22'}
        self.assertEqual(find_matchups(package, 1, 'TOP', 'RIFT', '16.22')[0]['patch_status'], 'não confirmado')
        self.assertEqual(draft_status(package, [2], '16.22')['counters'], [])

    def test_missing_and_duplicate_rejected(self):
        for field in ('play', 'win', 'my_win_rate', 'counter_win_rate'):
            data = sample(); del data['data']['strong_counters'][0][field]
            with self.subTest(field=field), self.assertRaises(ValueError): convert(data)
        data = sample(); data['data']['weak_counters'] = copy.deepcopy(data['data']['strong_counters'])
        with self.assertRaises(ValueError): convert(data)
        data = sample(); data['data']['strong_counters'] = []
        self.assertEqual(convert(data), [])

    def test_package_duplicate_rejected_and_source_not_mutated(self):
        package = load_current()
        fixture = {'schema': 1, 'champions': package['champions'], 'builds': [], 'matchups': convert(sample())}
        validate_package(fixture)
        fixture['matchups'].append(copy.deepcopy(fixture['matchups'][0]))
        with self.assertRaises(ValueError): validate_package(fixture)
        self.assertEqual(package['matchups'], [])


if __name__ == '__main__': unittest.main()
