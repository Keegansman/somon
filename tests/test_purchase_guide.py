"""Receitas e ouro próprios, sem rede, compras ou dados pessoais reais."""

import copy
import threading
import time
import unittest

from engine import Engine
from purchase_guide import PurchaseGuide, PurchaseGuideError


def item(item_id, price, total=None, recipe=None, **extra):
    return {'id': item_id, 'name': 'Item ' + str(item_id), 'from': recipe or [],
            'price': price, 'priceTotal': price if total is None else total,
            'inStore': True, 'displayInItemSets': True, 'maxStacks': 1,
            'specialRecipe': 0, 'categories': [], **extra}


def catalog():
    return [item(100, 350), item(101, 400), item(200, 250, 1000, [100, 101]),
            item(300, 300, 2000, [200, 100, 100]),
            item(400, 500, 2500, [300]),
            item(401, 0, 0, specialRecipe=300, inStore=False),
            item(500, 50, maxStacks=5, categories=['Consumable']),
            item(600, 300), item(700, 450),
            item(800, 0, inStore=False),
            *[item(900 + offset, 100) for offset in range(6)]]


class FakeClient:
    def __init__(self, items=None):
        self.items = catalog() if items is None else items
        self.calls = []
        self.read = threading.Event()

    def _request(self, method, path):
        self.calls.append((method, path))
        self.read.set()
        return copy.deepcopy(self.items)


def own(item_id, slot=0, count=1):
    return {'id': item_id, 'name': 'Ignorar nome recebido', 'slot': slot, 'count': count}


def snapshot(gold=1000, items=None, **player):
    return {'map_number': 11, 'game_mode': 'CLASSIC',
            'player': {'champion': 'Zed', 'gold': gold, 'items': [] if items is None else items,
                       'items_available': True, **player}}


class PurchaseGuideTests(unittest.TestCase):
    def setUp(self):
        self.client = FakeClient()
        self.guide = PurchaseGuide(self.client)
        self.assertTrue(self.guide.load_catalog())
        self.guide.set_build(238, 'MID', {'core_ids': [300], 'starter_ids': [700], 'boots_ids': [600]}, 'Zed')

    def test_clear_build_discards_previous_champion_but_keeps_catalog_without_io(self):
        self.client.calls.clear()
        self.guide.clear_build()
        cleared = self.guide.status(snapshot())
        self.assertFalse(cleared['available'])
        self.assertEqual(cleared['champion'], '')
        self.assertEqual(cleared['catalog_status'], 'ready')
        self.guide.set_build(31, 'JUNGLE', {'core_ids': [300]}, "Cho'Gath")
        self.assertTrue(self.guide.status(snapshot(champion="Cho'Gath"))['available'])
        self.assertEqual(self.client.calls, [])

    def test_observed_price_is_independent_of_recipe_and_purchase_restrictions(self):
        without_recipe = item(110, 300)
        del without_recipe['from']
        self.client.items = [without_recipe, item(111, 120, specialRecipe=110, inStore=False),
                             item(112, 50, total=0), item(113, 70, priceTotal=True), item(114, 70, priceTotal=None)]
        self.assertTrue(self.guide.load_catalog())
        self.assertEqual(self.guide.observed_prices({110, 111, 112, 113, 114, 999}), {110: 300, 111: 120, 112: 0})
        for item_id in (110, 111):
            with self.subTest(item_id=item_id):
                self.guide.set_build(238, 'MID', {'core_ids': [item_id]}, 'Zed')
                self.assertFalse(self.guide.status(snapshot())['available'])

    def test_public_nunu_aliases_match_saved_localized_name_without_a_player_id(self):
        self.guide.set_build(20, 'JUNGLE', {'core_ids': [300]}, 'Nunu e Willump')
        self.client.calls.clear()
        for name in ('Nunu & Willump', 'Nunu and Willump', 'Nunu'):
            with self.subTest(name=name):
                self.assertTrue(self.guide.status(snapshot(champion=name))['available'])
        self.assertFalse(self.guide.status(snapshot(champion='Warwick'))['available'])
        self.assertEqual(self.client.calls, [])

    def test_viego_borrowed_inventory_is_not_used_for_prices_or_completion(self):
        self.guide.set_build(234, 'JUNGLE', {'core_ids': [300]}, 'Viego')
        self.client.calls.clear()
        borrowed = self.guide.status(snapshot(champion='Viego', borrowed_form=True, items=[own(300)]))
        self.assertFalse(borrowed['available'])
        self.assertIsNone(borrowed['target'])
        self.assertEqual(borrowed['affordable'], [])
        self.assertEqual(borrowed['completed_core_ids'], [])
        self.assertIn('possessão', borrowed['message'])
        returned = self.guide.status(snapshot(champion='Viego', borrowed_form=False))
        self.assertTrue(returned['available'])
        self.assertEqual(returned['target']['id'], 300)
        self.assertEqual(self.client.calls, [])

    def test_status_and_selection_never_call_client(self):
        self.client.calls.clear()
        for gold in (0, 350, 1000, 2000):
            status = self.guide.status(snapshot(gold))
            self.assertTrue(status['available'])
        self.guide.set_build(238, 'MID', {'core_ids': [300]}, 'Zed')
        self.assertEqual(self.client.calls, [])

    def test_upcoming_components_explain_gold_missing_without_claiming_affordability(self):
        result = self.guide.status(snapshot(200))
        self.assertEqual(result['affordable'], [])
        self.assertEqual([(item['id'], item['cost'], item['missing_gold']) for item in result['upcoming']],
                         [(100, 350, 150), (101, 400, 200), (200, 1000, 800)])
        self.assertTrue(all(item['missing_gold'] > 0 for item in result['upcoming']))

    def test_upcoming_and_affordable_remain_separate_independent_choices(self):
        result = self.guide.status(snapshot(350))
        self.assertEqual([item['id'] for item in result['affordable']], [100])
        self.assertEqual(result['upcoming'][0]['id'], 101)
        self.assertEqual(result['upcoming'][0]['missing_gold'], 50)
        self.assertEqual(len({item['id'] for item in result['upcoming']}), len(result['upcoming']))

    def test_upcoming_respects_full_inventory_and_completed_plan(self):
        result = self.guide.status(snapshot(0, [own(900 + index, index) for index in range(6)]))
        self.assertTrue(result['inventory_full'])
        self.assertEqual(result['upcoming'], [])
        result = self.guide.status(snapshot(0, [own(300)]))
        self.assertTrue(result['complete'])
        self.assertEqual(result['upcoming'], [])

    def test_upcoming_uses_owned_nested_component_discount(self):
        result = self.guide.status(snapshot(0, [own(200)]))
        upcoming = {item['id']: item for item in result['upcoming']}
        self.assertEqual(result['target']['remaining_cost'], 1000)
        self.assertEqual(upcoming[300]['cost'], 1000)
        self.assertEqual(upcoming[300]['missing_gold'], 1000)

    def test_start_worker_only_reads_catalog_and_stops(self):
        client = FakeClient()
        guide = PurchaseGuide(client)
        guide.start()
        self.assertTrue(client.read.wait(1))
        guide.close()
        self.assertEqual(client.calls, [('GET', '/lol-game-data/assets/v1/items.json')])
        self.assertFalse(guide._thread.is_alive())

    def test_requires_explicit_build_and_available_catalog(self):
        guide = PurchaseGuide(self.client)
        self.assertFalse(guide.status(snapshot())['available'])
        guide.set_build(238, 'MID', {'core_ids': [300]}, 'Zed')
        self.assertIn('catálogo', guide.status(snapshot())['message'])

    def test_owned_nested_and_duplicate_components_count_once(self):
        result = self.guide.status(snapshot(600, [own(100, 0), own(100, 1)]))
        self.assertEqual(result['target']['total_cost'], 2000)
        self.assertEqual(result['target']['remaining_cost'], 1300)
        self.assertEqual(result['target']['owned_value'], 700)
        self.assertEqual(result['missing_gold'], 700)
        # Uma opção de melhoria pode usar uma espada; não reserva a espada
        # também para outra opção independente da lista.
        options = {option['id']: option for option in self.guide.status(snapshot(700, [own(100)]))['affordable']}
        self.assertEqual(options[200]['cost'], 650)
        self.assertEqual(options[200]['consumes'], [{'id': 100, 'count': 1}])

    def test_nested_item_and_extra_component_discount(self):
        result = self.guide.status(snapshot(650, [own(200, 0), own(100, 1)]))
        self.assertEqual(result['target']['remaining_cost'], 650)
        self.assertEqual(result['target']['owned_value'], 1350)
        self.assertTrue(result['target']['affordable'])
        self.assertEqual(result['affordable'][0]['id'], 300)

    def test_completed_core_moves_to_next_without_recommending_again(self):
        self.guide.set_build(238, 'MID', {'core_ids': [300, 200]}, 'Zed')
        result = self.guide.status(snapshot(1000, [own(300)]))
        self.assertEqual(result['completed_core_ids'], [300, 200])
        self.assertTrue(result['complete'])
        self.assertIsNone(result['target'])
        self.assertEqual(result['affordable'], [])

    def test_next_upgrade_can_use_already_completed_core(self):
        self.guide.set_build(238, 'MID', {'core_ids': [300, 400]}, 'Zed')
        result = self.guide.status(snapshot(500, [own(300)]))
        self.assertEqual(result['completed_core_ids'], [300])
        self.assertEqual(result['target']['id'], 400)
        self.assertEqual(result['target']['remaining_cost'], 500)
        self.assertTrue(result['target']['affordable'])
        complete = self.guide.status(snapshot(0, [own(400)]))
        self.assertTrue(complete['complete'])
        self.assertEqual(complete['completed_core_ids'], [300, 400])

    def test_transformation_proves_owned_target_without_suggesting_purchase(self):
        result = self.guide.status(snapshot(0, [own(401)]))
        self.assertTrue(result['complete'])
        self.assertEqual(result['completed_core_ids'], [300])
        self.assertEqual(result['affordable'], [])

    def test_unrelated_consumables_and_trinket_do_not_discount_or_occupy_trinket_slot(self):
        result = self.guide.status(snapshot(2000, [own(500, 0, 5), own(800, 6)]))
        self.assertTrue(result['target']['affordable'])
        self.assertEqual(result['target']['owned_value'], 0)
        self.assertEqual(result['target']['remaining_cost'], 2000)

    def test_full_inventory_blocks_buying_new_component(self):
        result = self.guide.status(snapshot(9999, [own(900 + slot, slot) for slot in range(6)]))
        self.assertTrue(result['inventory_full'])
        self.assertTrue(result['available'])
        self.assertFalse(result['target']['affordable'])
        self.assertEqual(result['affordable'], [])
        self.assertIn('Inventário cheio', result['message'])

    def test_full_inventory_can_combine_owned_components(self):
        inventory = [own(200, 0), own(100, 1), *[own(900 + slot, slot) for slot in range(2, 6)]]
        result = self.guide.status(snapshot(650, inventory))
        self.assertTrue(result['inventory_full'])
        self.assertTrue(result['target']['affordable'])
        self.assertEqual([option['id'] for option in result['affordable']], [300])

    def test_missing_negative_nonfinite_and_boolean_gold_are_unavailable(self):
        for gold in (None, -1, float('nan'), float('inf'), True):
            with self.subTest(gold=gold):
                self.assertFalse(self.guide.status(snapshot(gold))['available'])
        self.assertFalse(self.guide.status(snapshot(2000, gold_exact=None))['available'])

    def test_zero_gold_is_valid_and_precise_current_gold_does_not_round_up(self):
        result = self.guide.status(snapshot(0))
        self.assertTrue(result['available'])
        self.assertEqual(result['gold'], 0)
        self.assertEqual(result['missing_gold'], 2000)
        self.assertEqual(result['affordable'], [])
        almost = self.guide.status(snapshot(2000, gold_exact=1999.9))
        self.assertEqual(almost['gold'], 1999)
        self.assertFalse(almost['target']['affordable'])
        self.assertEqual(almost['missing_gold'], 1)

    def test_stale_pause_demo_and_completed_never_suggest(self):
        for flags in ({'fresh': False}, {'paused': True}, {'mode': 'demo'}, {'completed': True}):
            with self.subTest(flags=flags):
                result = self.guide.status(snapshot(9999), **flags)
                self.assertFalse(result['available'])
                self.assertEqual(result['affordable'], [])
                self.assertIsNone(result['target'])

    def test_wrong_map_or_champion_clears_suggestions(self):
        wrong_map = snapshot()
        wrong_map['map_number'] = 12
        self.assertFalse(self.guide.status(wrong_map)['available'])
        self.assertFalse(self.guide.status(snapshot(champion='Ahri'))['available'])
        self.assertFalse(self.guide.status(snapshot(champion='Zed', champion_id=103))['available'])
        self.assertTrue(self.guide.status(snapshot(champion='Outro nome localizado', champion_id=238))['available'])

    def test_missing_or_partial_inventory_never_looks_empty(self):
        missing = snapshot()
        del missing['player']['items']
        self.assertFalse(self.guide.status(missing)['available'])
        self.assertFalse(self.guide.status(snapshot(items_available=False))['available'])
        for inventory in ([own(100, 0), own(101, 0)], [own(100, count=None)], [own(100, slot=7)],
                          [own(100, count=2)], [own(123456)], [{'id': True, 'slot': 0, 'count': 1}]):
            with self.subTest(inventory=inventory):
                self.assertFalse(self.guide.status(snapshot(items=inventory))['available'])

    def test_recipe_cycle_missing_component_or_special_item_is_unavailable(self):
        broken = [item(300, 1, 2, [301]), item(301, 1, 2, [300])]
        for items in (broken, [item(300, 100, 200, [999])],
                      [item(300, 2000, specialRecipe=100)],
                      [item(300, 2000, requiredChampion='Zed')],
                      [item(300, 2000, categories=['Consumable'])],
                      [item(300, 100, 200)]):
            with self.subTest(items=items):
                self.client.items = items
                self.assertTrue(self.guide.load_catalog())
                self.assertFalse(self.guide.status(snapshot())['available'])

    def test_invalid_price_and_unpurchasable_recipe_never_invent_costs(self):
        for broken in (item(300, True), item(300, -1), item(300, 100.5),
                       item(300, 2000, inStore=False), item(300, 2000, displayInItemSets=False)):
            with self.subTest(item=broken):
                self.client.items = [broken]
                self.assertTrue(self.guide.load_catalog())
                self.assertFalse(self.guide.status(snapshot())['available'])

    def test_categories_are_optional_without_imposing_boots_or_starters(self):
        result = self.guide.status(snapshot(500))
        self.assertEqual(result['categories'], {'starter_ids': [700], 'boots_ids': [600]})
        self.assertNotIn(600, [option['id'] for option in result['affordable']])
        self.assertNotIn(700, [option['id'] for option in result['affordable']])
        self.assertLessEqual(len(result['affordable']), 3)

    def test_selection_validates_duplicates_roles_and_ids_without_network(self):
        self.client.calls.clear()
        for values in ((True, 'MID', {'core_ids': [300]}, 'Zed'),
                       (238, 'AUTO', {'core_ids': [300]}, 'Zed'),
                       (238, 'MID', {'core_ids': [300, 300]}, 'Zed'),
                       (238, 'MID', {'core_ids': []}, 'Zed'),
                       (238, 'MID', {'core_ids': [False]}, 'Zed'),
                       (238, 'MID', {'core_ids': [300]}, '')):
            with self.subTest(values=values), self.assertRaises(PurchaseGuideError):
                self.guide.set_build(*values)
        self.assertEqual(self.client.calls, [])

    def test_plan_snapshot_and_results_are_not_mutated(self):
        chosen = {'core_ids': [300], 'starter_ids': [700]}
        self.guide.set_build(238, 'MID', chosen, 'Zed')
        chosen['core_ids'][0] = 500
        source = snapshot(700, [own(100)])
        original = copy.deepcopy(source)
        result = self.guide.status(source)
        self.assertEqual(source, original)
        self.assertEqual(result['target']['id'], 300)
        result['categories']['starter_ids'].append(500)
        self.assertEqual(self.guide.status(source)['categories']['starter_ids'], [700])

    def test_catalog_reload_failure_preserves_old_catalog_without_blocking_status(self):
        self.client.items = None
        self.assertFalse(self.guide.load_catalog())
        before = time.monotonic()
        result = self.guide.status(snapshot(2000))
        self.assertTrue(result['available'])
        self.assertLess(time.monotonic() - before, .1)

    def test_catalog_duplicate_ids_fail_closed(self):
        guide = PurchaseGuide(FakeClient([item(300, 100), item(300, 200)]))
        self.assertFalse(guide.load_catalog())
        guide.set_build(238, 'MID', {'core_ids': [300]}, 'Zed')
        self.assertFalse(guide.status(snapshot())['available'])


class OwnInventorySnapshotTests(unittest.TestCase):
    @staticmethod
    def raw(gold=349.9, items=None):
        return {'activePlayer': {'riotId': 'Own#TEST', 'currentGold': gold},
                'allPlayers': [{'riotId': 'Own#TEST', 'championName': 'Zed', 'team': 'ORDER',
                                'items': [] if items is None else items}],
                'gameData': {'gameTime': 100, 'gameMode': 'CLASSIC', 'mapNumber': 11}}

    def test_engine_exposes_only_sanitized_current_inventory_and_precise_own_gold(self):
        result = Engine().update(self.raw(items=[{'itemID': 100, 'displayName': 'Espada\x00', 'count': 1, 'slot': 0}]))
        player = result['snapshot']['player']
        self.assertEqual(player['gold_exact'], 349.9)
        self.assertEqual(player['items'], [{'id': 100, 'name': 'Espada', 'count': 1, 'slot': 0}])
        self.assertTrue(player['items_available'])

    def test_engine_omitted_inventory_and_gold_do_not_reuse_previous_reading(self):
        engine = Engine()
        engine.update(self.raw(items=[{'itemID': 100, 'displayName': 'Espada', 'count': 1, 'slot': 0}]))
        source = self.raw()
        del source['allPlayers'][0]['items']
        del source['activePlayer']['currentGold']
        source['gameData']['gameTime'] = 101
        player = engine.update(source)['snapshot']['player']
        self.assertEqual(player['items'], [])
        self.assertFalse(player['items_available'])
        self.assertIsNone(player['gold_exact'])

    def test_engine_marks_corrupt_inventory_as_incomplete(self):
        for items in ([None], [{'itemID': 100, 'count': 1.5, 'slot': 0}],
                      [{'itemID': 100, 'count': 1, 'slot': 0}, {'itemID': 101, 'count': 1, 'slot': 0}]):
            with self.subTest(items=items):
                self.assertFalse(Engine().update(self.raw(items=items))['snapshot']['player']['items_available'])


if __name__ == '__main__':
    unittest.main()
