import copy
import json
import unittest
from pathlib import Path

from build_cache import _build
from aram_build_cache import _data
from tests.test_build_cache import preview
from tests.test_aram_build_source import data


class PublishedBuildRateTests(unittest.TestCase):
    def test_legacy_rift_and_aram_remain_valid(self):
        old = preview({'id': 238, 'key': 'Zed', 'name': 'Zed'}, 'MID', 1792756800)
        self.assertEqual(_build(old, (238, 'MID'))['item_builds'][0]['wins'], 42)
        self.assertEqual(_data(data(), 8)['item_builds'][0]['wins'], 501)

    def test_published_rate_without_fabricated_wins(self):
        samples = json.loads(Path('tests/fixtures/opgg_rb02c_samples.json').read_text(encoding='utf8'))['samples']
        base = preview({'id': 238, 'key': 'Zed', 'name': 'Zed'}, 'MID', 1792756800)
        for sample in samples:
            candidate = copy.deepcopy(base)
            row = candidate['item_builds'][0]
            row.update(core_ids=sample['item_ids'], core_names=['Item'] * len(sample['item_ids']),
                       sample_games=sample['games'], wins=None, pick_rate=sample['pick_rate'],
                       published_win_rate=sample['published_win_rate'])
            saved = _build(candidate, (238, 'MID'))['item_builds'][0]
            self.assertIsNone(saved['wins'])
            self.assertEqual(saved['published_win_rate'], sample['published_win_rate'])
        aram = data()
        aram['item_builds'][0].update(wins=None, sample_games=None, published_win_rate=.4984)
        self.assertIsNone(_data(aram, 8)['item_builds'][0]['wins'])
        self.assertIsNone(_data(aram, 8)['item_builds'][0]['sample_games'])

    def test_invalid_rates_and_legacy_missing_wins_are_rejected(self):
        base = preview({'id': 238, 'key': 'Zed', 'name': 'Zed'}, 'MID', 1792756800)
        for invalid in (-.1, 1.1, True, float('nan')):
            candidate = copy.deepcopy(base)
            candidate['item_builds'][0].update(wins=None, published_win_rate=invalid)
            with self.assertRaises(ValueError): _build(candidate, (238, 'MID'))
            aram = data(); aram['item_builds'][0].update(wins=None, published_win_rate=invalid)
            with self.assertRaises(ValueError): _data(aram, 8)
        base['item_builds'][0]['wins'] = None
        with self.assertRaises(ValueError): _build(base, (238, 'MID'))


if __name__ == '__main__':
    unittest.main()
