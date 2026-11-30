import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from engine import Engine
from purchase_guide import PurchaseGuide
from server import CoachApp
from test_engine import raw
from test_purchase_guide import FakeClient, item


class CoachLiveTests(unittest.TestCase):
    def test_abilities_and_samples_use_only_current_own_reading(self):
        engine = Engine()
        first = raw(100)
        first['activePlayer']['abilities'] = {'Q': {'displayName': 'Orbe', 'abilityLevel': 2},
                                             'W': {'displayName': 'Fogo', 'abilityLevel': True},
                                             'R': {'id': 'hidden'}}
        initial = engine.update(first, now=0)['snapshot']
        self.assertEqual(initial['player']['abilities'], [{'slot': 'Q', 'name': 'Orbe', 'level': 2},
                                                          {'slot': 'W', 'name': 'Fogo', 'level': None}])
        second = raw(110, gold=700)
        second['allPlayers'][0]['scores'].update(kills=4, creepScore=90)
        second['activePlayer']['level'] = 9
        updated = engine.update(second, now=20)['snapshot']
        self.assertEqual(updated['player']['abilities'], [])
        a, b = updated['samples'][-2:]
        self.assertEqual((a['level'], b['level'], a['kills'], b['kills'], a['cs'], b['cs']), (8, 9, 3, 4, 80, 90))
        self.assertNotIn('OpponentSecret', repr(updated['samples']))
        missing = raw(120)
        missing['activePlayer'].pop('level')
        missing['allPlayers'][0]['scores'].pop('kills')
        sample = engine.update(missing, now=40)['snapshot']['samples'][-1]
        self.assertIsNone(sample['level'])
        self.assertIsNone(sample['kills'])

    def test_catalog_descriptions_are_local_and_skip_unresolved_tokens(self):
        client = FakeClient([item(1, 100, description='<b>Poder</b><br>Mais &amp; mais'),
                             item(2, 100, description='Dano @Unknown@'), item(3, 100)])
        guide = PurchaseGuide(client)
        self.assertTrue(guide.load_catalog())
        client.calls.clear()
        self.assertEqual(guide.descriptions([1, 1, 2, 3, None, {}, True]),
                         [{'id': 1, 'name': 'Item 1', 'description': 'Poder Mais & mais'}])
        self.assertEqual(client.calls, [])

    def test_offline_reference_requires_fresh_match_champion_and_own_role(self):
        guide = SimpleNamespace(descriptions=Mock(return_value=[{'id': 1, 'description': 'Texto'}]))
        app = SimpleNamespace(purchase_guide=guide,
            snapshot={'map_number': 11, 'game_mode': 'CLASSIC', 'player': {'champion': 'Ahri', 'role': 'MID',
                       'items_available': True, 'items': [{'id': 1}]}},
            offline_builds={'champions': [{'id': 103, 'name': 'Ahri', 'key': 'Ahri'}],
                'builds': {(103, 'MID'): {'cached_at': 'ontem', 'data': {'source': 'Fonte', 'patch': None,
                  'item_builds': [{'core_names': ['Item A'], 'sample_games': 25}]}}}})
        self.assertEqual(CoachApp._coach_reference(app, False)['alternatives'], [])
        guide.descriptions.assert_not_called()
        result = CoachApp._coach_reference(app, True)
        self.assertEqual(result['alternatives'], [{'items': ['Item A'], 'sample_games': 25}])
        self.assertIsNone(result['patch'])
        app.snapshot['player']['role'] = None
        self.assertEqual(CoachApp._coach_reference(app, True)['alternatives'], [])
        app.snapshot['player']['items_available'] = False
        CoachApp._coach_reference(app, True)
        guide.descriptions.assert_called_with([])


if __name__ == '__main__':
    unittest.main()
