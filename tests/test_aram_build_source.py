"""ARAM response validation; all network responses are isolated test data."""
import copy
import unittest

from aram_build_source import AramBuildSource
from build_source import BuildSourceError


def champion(identifier=8, key='Vladimir', name='Vladimir'):
    return {'id': identifier, 'key': key, 'name': name}


def rune_response():
    return {'id': 8128, 'primary_page_id': 8100, 'primary_page_name': 'Dominação',
            'primary_rune_ids': [8128, 8139, 8140, 8135],
            'primary_rune_names': ['Colheita Sombria', 'Gosto de Sangue', 'Lembranças Aterrorizantes', 'Caçador de Tesouros'],
            'secondary_page_id': 8200, 'secondary_page_name': 'Feitiçaria',
            'secondary_rune_ids': [8210, 8236], 'secondary_rune_names': ['Transcendência', 'Tempestade Crescente'],
            'stat_mod_ids': [5007, 5008, 5001], 'stat_mod_names': [5007, 5008, 5001],
            'play': 4072, 'win': 1789, 'pick_rate': .33}


def response(identifier=8, *, with_runes=False):
    def part(ids, names):
        return {'ids': ids, 'ids_names': names, 'play': 990, 'win': 501, 'pick_rate': .11}
    value = {'champion': 'Vladimir', 'position': 'NONE', 'data': {
        'summary': {'id': identifier},
        'core_items': part([4633, 4629, 3065], ['Criafendas', 'Ímpeto Cósmico', 'Semblante Espiritual']),
        'starter_items': part([2003, 2003, 3147], ['Poção', 'Poção', 'Máscara']),
        'boots': part([3020], ['Sapatos do Feiticeiro']),
        'trends': {'win': {'version': '16.21', 'created_at': '2026-10-25T23:07:45+09:00'}},
        'counters_meta': {'message': 'Insufficient matchup sample.'},
    }}
    if with_runes:
        value['data']['runes'] = rune_response()
    return value


def data(identifier=8, key='Vladimir', name='Vladimir', *, with_runes=False):
    return AramBuildSource._normalize_aram(response(identifier, with_runes=with_runes), champion(identifier, key, name))


class FakeSource(AramBuildSource):
    def __init__(self):
        super().__init__()
        self.calls = []
        self.reply = response()

    def catalog(self):
        return [champion()]

    def _call_tool(self, name, arguments):
        self.calls.append((name, copy.deepcopy(arguments)))
        return copy.deepcopy(self.reply)


class AramSourceTests(unittest.TestCase):
    def test_genuine_aram_runes_keep_independent_statistics_and_provenance(self):
        source = FakeSource(); source.reply = response(with_runes=True)
        result = source.fetch(8); page = result['rune_pages'][0]
        self.assertTrue(any('data.runes.' in item for item in source.calls[0][1]['desired_output_fields']))
        self.assertEqual((page['primary_style_id'], page['sub_style_id']), (8100, 8200))
        self.assertEqual(page['selected_perk_ids'], [8128,8139,8140,8135,8210,8236,5007,5008,5001])
        self.assertEqual(page['names'][-3:], ['5007', '5008', '5001'])
        self.assertEqual((page['sample_games'], page['wins'], page['pick_rate']), (4072,1789,.33))
        self.assertEqual(result['item_builds'][0]['sample_games'], 990)
        self.assertEqual(page['source'], 'OP.GG'); self.assertEqual(page['source_kind'], 'opgg')
        self.assertEqual(page['source_url'], result['source_url'])
        self.assertEqual(page['requested_filters'], {'game_mode':'aram','locale':'pt_BR'})
        self.assertEqual(page['retrieved_at'], result['retrieved_at'])

    def test_runes_without_items_are_preserved_without_fabricating_a_build(self):
        source = FakeSource(); source.reply = response(with_runes=True)
        source.reply['data'].pop('core_items')
        result = source.fetch(8)
        self.assertEqual(len(result['rune_pages']), 1); self.assertEqual(result['item_builds'], [])

    def test_missing_or_null_runes_keep_items_without_a_fake_page(self):
        for null in (False, True):
            source = FakeSource()
            if null: source.reply['data']['runes'] = None
            result = source.fetch(8)
            self.assertEqual(result['rune_pages'], [])
            self.assertEqual(result['item_builds'][0]['core_ids'], [4633,4629,3065])

    def test_invalid_rune_layout_or_statistics_are_rejected(self):
        for change in ('same-style','duplicate','short-primary','short-secondary','short-shards','boolean','names','wins','fields'):
            source = FakeSource(); source.reply = response(with_runes=True); runes = source.reply['data']['runes']
            if change == 'same-style': runes['secondary_page_id'] = 8100
            elif change == 'duplicate': runes['secondary_rune_ids'][0] = 8128
            elif change == 'short-primary': runes['primary_rune_ids'].pop()
            elif change == 'short-secondary': runes['secondary_rune_ids'].pop()
            elif change == 'short-shards': runes['stat_mod_ids'].pop()
            elif change == 'boolean': runes['primary_page_id'] = True
            elif change == 'names': runes['primary_rune_names'] = []
            elif change == 'wins': runes['win'] = 4073
            else: runes['unexpected_profile'] = 'not allowed'
            with self.subTest(change=change), self.assertRaises(BuildSourceError): source.fetch(8)

    def test_repeated_stat_shards_are_allowed_and_cached_pages_are_copies(self):
        source = FakeSource(); source.reply = response(with_runes=True)
        source.reply['data']['runes']['stat_mod_ids'] = [5008,5008,5001]
        first = source.fetch(8); first['rune_pages'][0]['selected_perk_ids'].clear()
        second = source.fetch(8)
        self.assertEqual(second['rune_pages'][0]['selected_perk_ids'][-3:], [5008,5008,5001])
        self.assertEqual(len(source.calls), 1)

    def test_fetch_requests_aram_without_rank_tier_and_confirms_none_position(self):
        source = FakeSource()
        result = source.fetch(8)
        name, args = source.calls[0]
        self.assertEqual(name, 'lol_get_champion_analysis')
        self.assertEqual(args['game_mode'], 'aram')
        self.assertEqual(args['position'], 'mid')
        self.assertNotIn('tier', args)
        self.assertEqual(result['mode'], 'ARAM')
        self.assertEqual(result['role'], 'ARAM')
        self.assertEqual(result['requested_filters'], {'game_mode': 'aram', 'locale': 'pt_BR'})
        self.assertEqual(result['source_url'], 'https://op.gg/lol/modes/aram/vladimir/build')

    def test_ranked_lane_response_is_not_relabelled_as_aram(self):
        for position in ('MID', 'ARAM', None, 'NONE '):
            source = FakeSource(); source.reply['position'] = position
            with self.assertRaises(BuildSourceError):
                source.fetch(8)

    def test_response_must_confirm_exact_non_boolean_champion_id(self):
        for identifier in (True, 2, '8', None):
            source = FakeSource(); source.reply['data']['summary']['id'] = identifier
            with self.assertRaises(BuildSourceError):
                source.fetch(8)

    def test_input_rejects_other_modes_and_invalid_champions_without_request(self):
        source = FakeSource()
        for identifier, role in ((True, 'ARAM'), (0, 'ARAM'), ('8', 'ARAM'), (8, 'MID'), (9, 'ARAM')):
            with self.assertRaises(BuildSourceError):
                source.fetch(identifier, role)
        self.assertEqual(source.calls, [])

    def test_short_cache_returns_independent_copies(self):
        source = FakeSource(); first = source.fetch(8)
        first['item_builds'][0]['core_ids'].clear()
        second = source.fetch(8)
        self.assertEqual(second['item_builds'][0]['core_ids'], [4633, 4629, 3065])
        self.assertEqual(len(source.calls), 1)

    def test_starter_duplicates_are_retained_but_core_duplicates_rejected(self):
        source = FakeSource()
        self.assertEqual(source.fetch(8)['item_builds'][0]['starter_ids'], [2003, 2003, 3147])
        source = FakeSource(); source.reply['data']['core_items']['ids'] = [4633, 4633, 3065]
        with self.assertRaises(BuildSourceError):
            source.fetch(8)

    def test_missing_optional_blocks_and_trend_do_not_invent_data(self):
        source = FakeSource()
        for key in ('starter_items', 'boots', 'trends', 'counters_meta'):
            source.reply['data'].pop(key)
        result = source.fetch(8)
        self.assertEqual(result['item_builds'][0]['starter_ids'], [])
        self.assertEqual(result['item_builds'][0]['boots_ids'], [])
        self.assertIsNone(result['source_trend_version'])
        self.assertIsNone(result['patch'])
        self.assertEqual(result['rune_pages'], [])
        self.assertIn('KIWI', result['variant_notice'])

    def test_missing_core_and_invalid_counts_fail_closed(self):
        for change in ('missing', 'zero', 'wins', 'boolean', 'names'):
            source = FakeSource(); core = source.reply['data']['core_items']
            if change == 'missing': source.reply['data'].pop('core_items')
            elif change == 'zero': core['play'] = 0
            elif change == 'wins': core['win'] = 991
            elif change == 'boolean': core['ids'][0] = True
            else: core['ids_names'] = []
            with self.subTest(change=change), self.assertRaises(BuildSourceError):
                source.fetch(8)

    def test_unknown_fields_are_not_interpreted_or_persisted(self):
        for target in ('root', 'data', 'core', 'metadata'):
            source = FakeSource()
            row = source.reply if target == 'root' else source.reply['data']
            if target == 'core': row = row['core_items']
            elif target == 'metadata': row = row['counters_meta']
            row['unexpected_account_data'] = 'not allowed'
            with self.subTest(target=target), self.assertRaises(BuildSourceError):
                source.fetch(8)


if __name__ == '__main__':
    unittest.main()
