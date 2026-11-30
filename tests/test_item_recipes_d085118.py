import copy
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from aram_builds_catalog import ITEM_DETAILS as ARAM_ITEM_DETAILS, editorial as aram_main_editorial
from build_packages import _load_item_details, item_recipe, load_package
from item_assets import ItemAssets
from server import CoachApp, Handler


VERSION = '16.22.1'


def document(version=VERSION):
    # Isolated Data Dragon-shaped proof data; never installed as production recipes.
    return {'type': 'item', 'version': version, 'data': {
        '1001': {'name': 'Botas', 'gold': {'total': 300}, 'tags': ['Boots']},
        '1036': {'name': 'Espada Longa', 'gold': {'total': 350}, 'tags': ['Damage']},
        '3071': {'name': 'Cutelo Negro', 'gold': {'total': 3000}, 'from': ['1036', '1036'],
                 'PRIVATE': 'NOT_PERSISTED'},
    }}


class ItemRecipesTests(unittest.TestCase):
    def test_normalization_preserves_duplicates_and_rejects_unknown_bool_self_or_large_recipes(self):
        names = {'1001': 'Botas', '3071': 'Cutelo'}
        self.assertEqual(item_recipe(['1001', 1001], 3071, names), [1001, 1001])
        self.assertEqual(item_recipe([], 3071, names), [])
        for value in (None, '1001', [True], [0], [-1], ['bad'], [999], [3071], [1001] * 9):
            with self.subTest(value=value):
                self.assertIsNone(item_recipe(value, 3071, names))

    def test_local_projection_keeps_optional_from_without_losing_legacy_prices(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'item-details-26.22.json'
            names = {'1001': 'Botas', '3071': 'Cutelo'}
            row = {'id': 3071, 'cost': 3000, 'boots': False, 'attributes': 'Vida', 'from': ['1001', 1001]}
            data = {'schema': 1, 'patch': '26.22', 'items': [row]}
            path.write_text(json.dumps(data), encoding='utf-8')
            self.assertEqual(_load_item_details(Path(folder), '26.22', names)[3071]['from'], [1001, 1001])
            data['items'][0]['from'] = [True]
            path.write_text(json.dumps(data), encoding='utf-8')
            result = _load_item_details(Path(folder), '26.22', names)[3071]
            self.assertEqual(result['cost'], 3000)
            self.assertNotIn('from', result)

    def test_ddragon_extraction_uses_real_fields_and_does_not_make_up_invalid_recipes(self):
        raw = document()['data']
        raw['3000'] = {'name': 'Inválido', 'gold': {'total': True}}
        raw['3001'] = {'name': 'Sem receita válida', 'gold': {'total': 1200}, 'from': ['999999']}
        data = ItemAssets._clean_item_details(raw)
        self.assertEqual(data['details'][3071]['from'], [1036, 1036])
        self.assertEqual(data['details'][1001]['from'], [])
        self.assertTrue(data['details'][1001]['boots'])
        self.assertNotIn(3000, data['details'])
        self.assertNotIn('from', data['details'][3001])

    def test_pinned_https_download_once_cache_restart_and_public_only_persistence(self):
        with tempfile.TemporaryDirectory() as folder:
            service = ItemAssets(folder, client=object())
            with patch('item_assets.urllib.request.urlopen', return_value=io.BytesIO(json.dumps(document()).encode())) as network:
                first = service.official_details(VERSION)
                self.assertEqual(service.official_details(VERSION), first)
                network.assert_called_once_with(
                    'https://ddragon.leagueoflegends.com/cdn/16.22.1/data/pt_BR/item.json', timeout=5)
            saved = service.directory / f'item-details-pt_BR-{VERSION}.json'
            self.assertTrue(saved.is_file())
            self.assertNotIn('PRIVATE', saved.read_text(encoding='utf-8'))
            with patch('item_assets.urllib.request.urlopen', side_effect=AssertionError('No network on restart')):
                recovered = ItemAssets(folder, client=object()).official_details(VERSION)
            self.assertEqual(recovered, first)

    def test_offline_backoff_wrong_version_and_invalid_version_never_request_other_patch(self):
        with tempfile.TemporaryDirectory() as folder:
            service = ItemAssets(folder, client=object())
            with patch('item_assets.urllib.request.urlopen', side_effect=OSError('offline')) as network:
                self.assertEqual(service.official_details(VERSION), {})
                self.assertEqual(service.official_details(VERSION), {})
                self.assertEqual(service.official_details('../../current'), {})
                self.assertEqual(network.call_count, 1)
            service._details_retry.clear()
            with patch('item_assets.urllib.request.urlopen', return_value=io.BytesIO(json.dumps(document('16.23.1')).encode())):
                self.assertEqual(service.official_details(VERSION), {})
            self.assertFalse((service.directory / f'item-details-pt_BR-{VERSION}.json').exists())

    def test_preparation_endpoint_exposes_integer_recipes_component_prices_and_names_without_mutating_package(self):
        package = load_package(Path('offline-data/build-patches'), include_item_names=True)
        package['builds'] = [next(row for row in package['builds'] if row['id'] == 'leesin_jungle_principal')]
        package['item_names'].pop('1036', None)
        package['item_details'].pop(1036, None)
        original = copy.deepcopy(package)
        active_version = '16.23.1'
        active_items = ItemAssets._clean_item_details(document(active_version)['data'])
        assets = SimpleNamespace(official_details=Mock(side_effect=AssertionError('Active patch is local')))
        app = object.__new__(CoachApp)
        app.complete_builds = package
        app.champion_cards = {'asset_version': VERSION}
        app.item_assets = assets
        app.patch_catalog = SimpleNamespace(catalog=Mock(return_value={
            'version': active_version, 'items': active_items,
        }))
        app.editorial_build_revision = 'unchanged'
        app.offline_builds = {}
        app.preparation = SimpleNamespace(assets=SimpleNamespace(cached_rune_labels=lambda: ({}, {})))
        handler = object.__new__(Handler)
        handler.server = SimpleNamespace(app=app)
        handler.path = '/api/preparation/catalog?view=editorial'
        handler._authorized = Mock(return_value=True)
        handler._write = Mock()
        handler.do_GET()
        status, response = handler._write.call_args.args
        self.assertEqual(status, 200)
        data = json.loads(json.dumps(response))['editorial']
        self.assertEqual(data['item_details']['3071']['from'], [1036, 1036])
        self.assertEqual(data['item_details']['1036']['cost'], 350)
        self.assertEqual(data['item_names']['1036'], 'Espada Longa')
        self.assertEqual(data['item_component_names'], {})
        self.assertEqual(data['catalog_patch'], active_version)
        self.assertEqual(data['revision'], 'unchanged')
        self.assertEqual(package, original)
        assets.official_details.assert_not_called()

    def test_complete_local_recipe_metadata_never_triggers_network_lookup(self):
        package = load_package(Path('offline-data/build-patches'), include_item_names=True)
        package['builds'] = [next(row for row in package['builds'] if row['id'] == 'leesin_jungle_principal')]
        builds = aram_main_editorial() + package['builds']
        details = copy.deepcopy({**ARAM_ITEM_DETAILS, **package['item_details']})
        targets = {item for build in builds for group, items in build['items'].items()
                   if group != 'starter' for item in items}
        for item in targets:
            details.setdefault(item, {'cost': 0, 'boots': False, 'attributes': ''}).setdefault('from', [])
        components = {item for detail in details.values() for item in detail.get('from', [])}
        for item in components:
            details.setdefault(item, {'cost': 0, 'boots': False, 'attributes': ''})
        package['item_details'] = details
        app = object.__new__(CoachApp)
        app.complete_builds = package
        app.champion_cards = {'asset_version': VERSION}
        app.item_assets = SimpleNamespace(official_details=Mock(side_effect=AssertionError('Local metadata is complete')))
        app.editorial_build_revision = 'fixture'
        app.offline_builds = {}
        app.preparation = SimpleNamespace(assets=SimpleNamespace(cached_rune_labels=lambda: ({}, {})))
        result = CoachApp.preparation_editorial_catalog(app)
        self.assertEqual(result['editorial']['item_details'][3071]['from'], [])
        app.item_assets.official_details.assert_not_called()


if __name__ == '__main__':
    unittest.main()
