"""Offline patch checks: all responses are in-memory fixtures, storage is temporary."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from patch_catalog import PatchCatalog
from champion_assets import ChampionAssetsError
from item_assets import ItemAssets
import test_server as server_tests


def bundle(version):
    return {
        '/api/versions.json': [version],
        'champion': {'version': version, 'data': {'Ahri': {'id': 'Ahri', 'key': '103', 'name': 'Ahri', 'image': {'full': 'Ahri.png'}}}},
        'item': {'version': version, 'data': {'1001': {'name': 'Botas', 'gold': {'total': 300}, 'tags': ['Boots']}, '3006': {'name': 'Grevas do Berserker', 'gold': {'total': 1100}, 'tags': ['Boots'], 'from': ['1001']}}},
        'summoner': {'version': version, 'data': {'SummonerFlash': {'id': 'SummonerFlash', 'key': '4', 'name': 'Flash'}}},
        'runesReforged': [{'id': 8000, 'name': 'Precisão', 'icon': 'perk-images/Styles/7201_Precision.png', 'slots': [{'runes': [{'id': 8005, 'name': 'Pressione o Ataque', 'icon': 'perk-images/Styles/Precision/PressTheAttack/PressTheAttack.png', 'longDesc': 'Ataques fortalecidos.'}]}]}]}


class PatchCatalogTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.responses = bundle('16.22.1')
        self.responses['summoner']['data']['SummonerFlash_Jade'] = {'id': 'SummonerFlash_Jade', 'key': '74', 'name': 'Flash'}
        self.calls = []
        def download(path, limit):
            self.calls.append(path)
            key = path if path == '/api/versions.json' else path.rsplit('/', 1)[1][:-5]
            return json.dumps(self.responses[key]).encode()
        self.service = PatchCatalog(self.temp.name, '26.22', '16.22.1', download=download)

    def test_same_patch_and_complete_persisted_metadata(self):
        status = self.service.check_now()
        self.assertFalse(status['update_available']); self.assertFalse(status['editorial_outdated'])
        self.assertIsNone(status['patch_changed_from'])
        data = self.service.catalog()
        self.assertEqual(data['items']['details'][3006]['from'], [1001])
        self.assertEqual(data['items']['details'][3006]['cost'], 1100)
        self.assertEqual(data['spells'][4]['name'], 'Flash'); self.assertEqual(data['spells'][74]['key'], 'SummonerFlash_Jade'); self.assertIn(8005, data['runes'])
        self.calls.clear(); self.service.check_now()
        self.assertEqual(self.calls, ['/api/versions.json'])
        reloaded = PatchCatalog(self.temp.name, '26.22', '16.22.1')
        self.assertEqual(reloaded.status()['local_patch'], '16.22.1')
        self.assertEqual(ItemAssets(self.temp.name, public_catalog=reloaded.catalog).official_names()['names']['1001'], 'Botas')

    def test_new_patch_atomic_activation_and_honest_editorial_reference(self):
        self.service.check_now(); self.responses = bundle('16.23.1')
        self.responses['item']['data']['3006']['gold']['total'] = 1200
        status = self.service.check_now()
        self.assertEqual((status['patch_changed_from'], status['patch_changed_to']), ('16.22.1', '16.23.1'))
        self.assertTrue(status['editorial_outdated']); self.assertEqual(status['editorial_patch'], '26.22')
        self.assertFalse(status['update_available']); self.assertEqual(self.service.catalog()['items']['details'][3006]['cost'], 1200)
        self.assertEqual(PatchCatalog(self.temp.name).status()['patch_changed_to'], '16.23.1')

    def test_offline_and_partial_download_or_failed_replace_keep_old_snapshot(self):
        self.service.check_now(); saved = self.service.path.read_bytes()
        for failure in (OSError('secret'), ChampionAssetsError('secret')):
            with patch.object(self.service, 'download', side_effect=failure):
                self.assertTrue(self.service.check_now()['error'])
            self.assertEqual(self.service.path.read_bytes(), saved)
        self.responses = bundle('16.23.1'); self.responses['summoner']['version'] = '16.22.1'
        status = self.service.check_now(); self.assertTrue(status['update_available']); self.assertTrue(status['error'])
        self.assertEqual(self.service.path.read_bytes(), saved)
        self.responses = bundle('16.23.1')
        with patch('patch_catalog.os.replace', side_effect=OSError('denied')):
            self.assertTrue(self.service.check_now()['error'])
        self.assertEqual(self.service.path.read_bytes(), saved)
        self.assertEqual(self.service.status()['local_patch'], '16.22.1')

    def test_manual_update_auto_disabled_no_downgrade_and_minor_hotfix(self):
        self.service.check_now(); self.service.auto_update = False; self.responses = bundle('16.23.1')
        self.assertTrue(self.service.check_now()['update_available'])
        self.service.check_now(force_update=True); self.assertEqual(self.service.status()['local_patch'], '16.23.1')
        self.responses = bundle('16.22.1'); self.service.check_now(force_update=True)
        self.assertEqual(self.service.status()['local_patch'], '16.23.1')
        other = PatchCatalog(self.temp.name, '26.23', '16.23.1', download=self.service.download)
        self.responses = bundle('16.23.2'); self.assertFalse(other.check_now()['editorial_outdated'])

    def test_status_no_io_and_background_single_flight(self):
        with patch.object(self.service, 'download') as download:
            self.service.status(); download.assert_not_called()
        self.service._operation.acquire()
        try:
            self.service.check_now(); self.assertEqual(self.calls, [])
        finally: self.service._operation.release()
        with patch.object(self.service, 'check_now') as check:
            self.service.start(); self.service.close()
            self.assertLessEqual(check.call_count, 1)

    def test_latest_display_metadata_keeps_editorial_builds_and_roles(self):
        from server import CoachApp
        app = CoachApp(self.temp.name, no_voice=True, no_notifications=True, no_overlay=True)
        self.addCleanup(app.close)
        self.service.check_now(); app.patch_catalog = self.service
        app.item_assets.public_catalog = self.service.catalog
        original = copy.deepcopy(app.complete_builds)
        with patch.object(app.item_assets, 'official_details', side_effect=AssertionError('No cold old network')):
            result = app.preparation_editorial_catalog()['editorial']
        self.assertEqual(result['patch'], original['patch'])
        self.assertEqual(result['catalog_patch'], '16.22.1')
        self.assertEqual(result['item_details'][3006]['from'], [1001])
        self.assertEqual(result['spell_names']['4'], 'Flash')
        self.assertEqual(result['rune_names']['8005'], 'Pressione o Ataque')
        self.assertEqual(app.complete_builds, original)
        rows = app._public_champions([{'id': 103, 'name': 'old', 'available_roles': ['MID']}])
        self.assertEqual(rows[0]['name'], 'Ahri'); self.assertEqual(rows[0]['available_roles'], ['MID'])

    def test_cache_corruption_or_invalid_recipes_do_not_activate(self):
        self.service.check_now(); saved = self.service.path.read_bytes()
        self.responses = bundle('16.23.1'); self.responses['item']['data']['3006']['from'] = ['999999']
        self.assertTrue(self.service.check_now()['error'])
        self.assertEqual(self.service.path.read_bytes(), saved)
        self.service.path.write_text('{}', encoding='utf-8')
        self.assertFalse(PatchCatalog(self.temp.name).status()['catalog_ready'])

    def test_activation_callback_after_atomic_commit_and_stopped_worker_does_not_write(self):
        callback = Mock(); self.service.on_updated = callback
        self.service.check_now(); callback.assert_called_once()
        self.service.check_now(); callback.assert_called_once()
        self.service.close(); self.responses = bundle('16.23.1')
        self.service.check_now(); self.assertEqual(self.service.status()['local_patch'], '16.22.1')
        from champion_assets import ChampionAssets
        assets = ChampionAssets(self.temp.name, clock=lambda: 100)
        def initialize():
            assets._initialized = True
            assets._next_catalog = 10000
        assets.refresh_catalog()
        with patch.object(assets, '_initialize', side_effect=initialize), patch.object(assets, '_refresh') as refresh:
            assets.step(); refresh.assert_called_once()

    def test_public_transport_allowlist_tls_and_short_timeout(self):
        from champion_assets import ChampionAssets
        response = Mock(status=200)
        response.getheader.return_value = None
        response.read.return_value = b'{}'
        connection = Mock(); connection.getresponse.return_value = response
        for kind in ('item', 'summoner', 'runesReforged'):
            with patch('champion_assets.http.client.HTTPSConnection', return_value=connection) as https:
                ChampionAssets._download('/cdn/16.23.1/data/pt_BR/' + kind + '.json', 100)
                self.assertEqual(https.call_args.args[0], 'ddragon.leagueoflegends.com')
                self.assertEqual(https.call_args.kwargs['timeout'], 4)
                self.assertTrue(https.call_args.kwargs['context'].check_hostname)
        for path in ('https://invalid.example/item.json', '/cdn/16.23.1/data/pt_BR/../secret.json'):
            with self.assertRaises(ChampionAssetsError): ChampionAssets._download(path, 100)

    def test_authenticated_routes_and_validation(self):
        fixture = server_tests.ServerTests(); fixture.setUp()
        try:
            fixture.app.patch_catalog = self.service
            for endpoint in ['/api/patch/status', '/api/patch/check', '/api/patch/update']:
                method = 'GET' if endpoint.endswith('status') else 'POST'
                body = None if method == 'GET' else {}
                self.assertEqual(fixture.request(endpoint, method, body, token=False)[0], 401)
                self.assertEqual(fixture.request(endpoint, method, body, extra={'Origin': 'https://invalid.example'})[0], 403)
                self.assertEqual(fixture.request(endpoint, method, body)[0], 200)
            self.assertEqual(fixture.request('/api/patch/update', 'POST', {'url': 'https://invalid.example'})[0], 400)
        finally: fixture.tearDown()

if __name__ == '__main__': unittest.main()
