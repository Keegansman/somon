import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from item_assets import ItemAssets
from server import CoachApp, Handler
from match_details import extract_scoreboard
from tests.test_match_details_d08562 import payload, PROFILE


class DashboardAssetTests(unittest.TestCase):
    def test_names_ptbr_and_restart_without_network(self):
        with tempfile.TemporaryDirectory() as folder:
            assets = ItemAssets(folder, client=object())
            calls = []
            def fetch(url, **kwargs):
                calls.append(url)
                data = ['16.23.1'] if url.endswith('versions.json') else {'data': {
                    '3111': {'name': 'Passos de Mercúrio'},
                    '2052': {'name': 'Nome PT-BR de prova 2052'},
                    '220013': {'name': 'Nome PT-BR de prova 220013'},
                    'invalid': {'name': 'rejeitado'}, '123': {'name': ''}}}
                return io.BytesIO(json.dumps(data).encode())
            with patch('item_assets.urllib.request.urlopen', side_effect=fetch):
                first = assets.official_names()
                self.assertEqual(first['locale'], 'pt_BR')
                self.assertEqual(first['names']['3111'], 'Passos de Mercúrio')
                self.assertIn('2052', first['names'])
                self.assertIn('220013', first['names'])
                self.assertNotIn('invalid', first['names'])
                self.assertNotIn('123', first['names'])
                self.assertEqual(assets.official_names(), first)
                self.assertEqual(len(calls), 2)
                self.assertIn('/data/pt_BR/item.json', calls[1])
            self.assertTrue((assets.directory / 'item-names-pt_BR.json').exists())
            with patch('item_assets.urllib.request.urlopen', side_effect=AssertionError('no network')):
                self.assertEqual(ItemAssets(folder, client=object()).official_names(), first)

    def test_failure_backoff_and_invalid_payload(self):
        with tempfile.TemporaryDirectory() as folder:
            assets = ItemAssets(folder, client=object())
            with patch('item_assets.urllib.request.urlopen', side_effect=OSError('offline')) as mocked:
                self.assertEqual(assets.official_names()['names'], {})
                self.assertEqual(assets.official_names()['names'], {})
                self.assertEqual(mocked.call_count, 1)
            assets._name_retry = 0
            with patch('item_assets.urllib.request.urlopen', return_value=io.BytesIO(b'{}')):
                self.assertEqual(assets.official_names()['names'], {})

    def test_endpoint_reuses_catalog_without_account_or_app_start(self):
        app = SimpleNamespace(complete_builds={'item_names': {'3111': 'Editorial', '1001': 'Botas'}},
            item_assets=SimpleNamespace(official_names=lambda: {'version': '16.23.1', 'names': {'3111': 'Passos de Mercúrio', '2052': 'Nome de prova'}}))
        result = CoachApp.dashboard_item_names(app)
        self.assertEqual(result['locale'], 'pt_BR')
        self.assertEqual(result['item_names']['3111'], 'Passos de Mercúrio')
        self.assertEqual(result['item_names']['1001'], 'Botas')
        self.assertLess(len(json.dumps(result)), 1000)
        self.assertNotIn('builds', result)
        replies = []
        request = SimpleNamespace(path='/api/preparation/catalog?view=item-names',
            _authorized=lambda api: True, _write=lambda code, data: replies.append((code, data)),
            server=SimpleNamespace(app=SimpleNamespace(dashboard_item_names=lambda: result)))
        Handler.do_GET(request)
        self.assertEqual(replies, [(200, result)])


    def test_aram_caos_ten_players_and_identity(self):
        data = payload(queue=2400)
        for i, player in enumerate(data['info']['participants']):
            player.update(championName='Ahri', championId=103,
                riotIdGameName='Nome de prova ' + str(i), riotIdTagline='TEST')
        board = extract_scoreboard(data, PROFILE['puuid'], 'BR1_1')
        self.assertEqual(len(board['participants']), 10)
        self.assertEqual(sum(p['team'] == 100 for p in board['participants']), 5)
        self.assertEqual(sum(p['team'] == 200 for p in board['participants']), 5)
        self.assertEqual(board['participants'][0]['name'], 'Nome de prova 0#TEST')
        self.assertTrue(all(p['champion_id'] == 103 for p in board['participants']))


if __name__ == '__main__':
    unittest.main()
