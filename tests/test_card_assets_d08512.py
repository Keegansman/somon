from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from build_packages import load_package
from champion_assets import ChampionAssets, ChampionAssetsError
from situational_guidance import load_champion_cards
from tests.test_item_assets import png
from tools.activate_p15 import project_coverage


def jpeg(width=400, height=250):
    return (b'\xff\xd8\xff\xc0\x00\x0b\x08' + height.to_bytes(2, 'big')
            + width.to_bytes(2, 'big') + b'\x01\x01\x11\x00\xff\xd9')


class CardCacheTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = Path('offline-data/build-patches')
        cls.package = load_package(directory, include_item_names=True)
        cls.catalog = load_champion_cards(directory, cls.package)
        cls.png = png()

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = directory.name
        pacing = patch('champion_assets.MIN_REQUEST_INTERVAL', 0)
        pacing.start()
        self.addCleanup(pacing.stop)

    def make(self, fetcher, *, full=False, version=None, rune_fallback=None):
        catalog, package = self.catalog, self.package
        if not full:
            catalog = {**catalog, 'champions': {id_: catalog['champions'][id_] for id_ in ('89', '222')}}
            package = {**package, 'builds': [b for b in package['builds'] if b['champion_id'] in (89, 222)]}
        if version is not None:
            original = catalog['asset_version']
            catalog = deepcopy(catalog)
            catalog['asset_version'] = version
            for card in catalog['champions'].values():
                for ability in card['skills'].values():
                    ability['asset'] = ability['asset'].replace(f'/{original}/', f'/{version}/')
        assets = ChampionAssets(self.root, fetcher=fetcher)
        self.addCleanup(assets.close)
        assets.configure_card_cache(catalog, package, rune_fallback)
        return assets

    def wait_for(self, condition):
        until = time.monotonic() + 5
        while time.monotonic() < until and not condition():
            time.sleep(.01)
        self.assertTrue(condition())

    def test_manifest_has_exact_primary_coverage_and_skins_are_lazy(self):
        service = self.make(Mock(), full=True)
        counts = Counter(route.split('/')[1] if route.split('/')[0].isdigit() else route.split('/')[0]
                         for route in service._card_routes)
        self.assertEqual(counts, {'portrait': 173, 'item': 191, 'perk': 69, 'style': 5, 'skill': 865, 'skin': 4284})
        self.assertEqual(service.card_cache_status()['total'], 1303)
        self.assertFalse(any('/skin/' in route and name in service._card_core for route, name in service._card_routes.items()))

    def test_same_patch_delta_reuses_existing_cache_and_queues_new_icons(self):
        old = ChampionAssets(self.root, fetcher=Mock())
        self.addCleanup(old.close)
        # The generator's baseline uses numeric keys before serialization.
        old.configure_card_cache(json.loads(json.dumps(project_coverage())), self.package)
        old_key = old._card_routes['portrait/89']
        self.assertTrue(old._persist(old_key, self.png))
        newer = self.make(Mock(return_value=self.png), full=True)
        self.assertEqual(newer._card_routes['portrait/89'], old_key)
        self.assertEqual(newer.cached_card_image('portrait/89', '16.22.1'), (self.png, 'image/png'))
        new_routes = set(newer._card_routes) - set(old._card_routes)
        self.assertEqual(len(new_routes), 54)
        self.assertIn('item/3867', new_routes)
        with self.assertRaises(ChampionAssetsError):
            newer.cached_card_image('item/3867', '16.22.1')
        key = newer._card_routes['item/3867']
        self.assertIn(key, newer._card_visible)
        self.assertTrue(newer._prepare_card_asset(key))
        self.assertEqual(newer.cached_card_image('item/3867', '16.22.1'), (self.png, 'image/png'))
        newer._fetcher.assert_called_once()

    def test_cold_read_never_waits_for_download_and_two_cards_reopen_offline(self):
        fetch = Mock(side_effect=lambda path, limit: jpeg() if path.endswith('.jpg') else self.png)
        service = self.make(fetch)
        service.prioritize_card(89)
        for route in ('89/skill/W', 'item/3869', 'perk/5007', 'portrait/89', '89/skin/1/splash'):
            with self.assertRaises(ChampionAssetsError):
                service.cached_card_image(route, '16.22.1')
        fetch.assert_not_called()
        service.start_card_cache()
        self.wait_for(lambda: service.card_cache_status()['ready'] == service.card_cache_status()['total'])
        service.close()
        self.assertEqual(fetch.call_count, service.card_cache_status()['total'] + 1)
        self.assertEqual(len({call.args[0] for call in fetch.call_args_list}), fetch.call_count)
        self.assertEqual(fetch.call_args_list[0].args[0], '/cdn/img/champion/splash/Leona_1.jpg')
        offline = Mock(side_effect=OSError('Fixture sem rede'))
        reopened = self.make(offline)
        reopened.start_card_cache()
        self.wait_for(lambda: reopened.card_cache_status()['ready'] == reopened.card_cache_status()['total'])
        for route in ('portrait/89', '89/skill/W', 'item/3869', 'perk/5007', 'style/8400', 'portrait/222', '222/skill/Q'):
            self.assertEqual(reopened.cached_card_image(route, '16.22.1'), (self.png, 'image/png'))
        self.assertEqual(reopened.cached_card_image('89/skin/1/splash', '16.22.1'), (jpeg(), 'image/jpeg'))
        offline.assert_not_called()
        with self.assertRaises(ChampionAssetsError):
            reopened.cached_card_image('89/skin/2/splash', '15.22.1')
        with self.assertRaises(ChampionAssetsError):
            reopened.cached_card_image('89/skin/2/loading', '16.22.1')
        self.wait_for(lambda: offline.called)
        self.assertEqual(reopened.cached_card_image('89/skill/W')[0], self.png)

    def test_resume_after_interruption_and_replace_only_versioned_files(self):
        second = threading.Event()
        release = threading.Event()
        calls = []

        def interrupted(path, limit):
            calls.append(path)
            if len(calls) == 2:
                second.set()
                release.wait(5)
            return self.png

        service = self.make(interrupted)
        service.prioritize_card(89)
        service.start_card_cache()
        try:
            self.assertTrue(second.wait(5))
        finally:
            service._stop.set()
            release.set()
            service.close()
        self.assertEqual(service.card_cache_status()['ready'], 1)
        self.assertEqual(calls[0], '/cdn/16.22.1/img/champion/Leona.png')
        resumed = self.make(Mock(return_value=self.png))
        resumed.start_card_cache()
        self.wait_for(lambda: resumed.card_cache_status()['ready'] == resumed.card_cache_status()['total'])
        resumed.close()
        self.assertNotIn(calls[0], [call.args[0] for call in resumed._fetcher.call_args_list])
        newer = self.make(Mock(return_value=self.png), version='16.22.2')
        self.assertEqual(newer._card_routes['89/skin/1/splash'], resumed._card_routes['89/skin/1/splash'])
        for route in ('portrait/89', '89/skill/W', 'item/3869', 'perk/5007'):
            self.assertNotEqual(newer._card_routes[route], resumed._card_routes[route])
            with self.assertRaises(ChampionAssetsError):
                newer.cached_card_image(route, '16.22.2')

    def test_existing_portrait_and_exact_rune_disk_entries_are_reused(self):
        rune = Mock(return_value=self.png)
        service = self.make(Mock(), rune_fallback=rune)
        square = service._card_routes['portrait/89']
        self.assertTrue(square.startswith('champion-89-'))
        self.assertTrue(service._persist(square, self.png))
        self.assertTrue(service._prepare_card_asset(square))
        self.assertTrue(service._prepare_card_asset(service._card_routes['perk/5007']))
        rune.assert_called_once_with('perk', 5007, '/lol-game-data/assets/v1/perk-images/StatMods/StatModsCDRScalingIcon.png')
        service._fetcher.assert_not_called()
