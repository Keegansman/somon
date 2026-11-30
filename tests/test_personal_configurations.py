import copy
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import MagicMock

from server import CoachApp, LocalHTTPServer, LocalStore
from personal_configurations import PersonalConfigurations
from preparation import Preparation, PreparationError


def catalogs():
    def slot(kind, *ids): return {'type': kind, 'perks': list(ids)}
    return {'styles': [
        {'id': 8000, 'allowed_sub_styles': [8100], 'slots': [slot('kKeyStone', 1), slot('kMixedRegularSplashable', 2), slot('kMixedRegularSplashable', 3), slot('kMixedRegularSplashable', 4), slot('kStatMod', 7), slot('kStatMod', 8), slot('kStatMod', 9)]},
        {'id': 8100, 'allowed_sub_styles': [8000], 'slots': [slot('kKeyStone', 10), slot('kMixedRegularSplashable', 5, 11), slot('kMixedRegularSplashable', 6), slot('kMixedRegularSplashable', 12), slot('kStatMod', 7), slot('kStatMod', 8), slot('kStatMod', 9)]}], 'perks': []}


def request():
    return {'id': None, 'name': 'Minha build', 'champion_id': 103, 'role': 'MID', 'mode': 'RIFT',
            'runes': {'primaryStyleId': 8000, 'subStyleId': 8100, 'selectedPerkIds': [1, 2, 3, 4, 5, 6, 7, 8, 9]},
            'items': {'starter_ids': [100], 'boots_ids': [101], 'core_ids': [102], 'situational_ids': [103]}}


class PersonalTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = LocalStore(self.tmp.name)
        self.prep = MagicMock()
        self.prep.catalog.return_value = [{'id': 103, 'key': 'Ahri', 'name': 'Ahri'}]
        self.prep.assets.catalog.return_value = catalogs()
        self.prep.client._request.return_value = [{'id': i, 'name': str(i), 'inStore': True, 'displayInItemSets': True} for i in range(100, 104)]
        self.service = PersonalConfigurations(self.store, self.prep)

    def test_create_reload_edit_delete_and_keep_other_entry(self):
        a = self.service.save(request())
        b = self.service.save({**request(), 'name': 'Outra'})
        loaded = PersonalConfigurations(self.store, self.prep)
        self.assertEqual(len(loaded.list()), 2)
        self.assertEqual(loaded.list()[0]['runes'], request()['runes'])
        self.assertEqual(loaded.list()[0]['items'], request()['items'])
        self.assertEqual(a['kind'], 'personal_configuration')
        self.assertEqual(a['association'], 'user_selected')
        loaded.save({**request(), 'id': a['id'], 'name': 'Renomeada'})
        loaded.delete(b['id'])
        self.assertEqual([r['name'] for r in PersonalConfigurations(self.store, self.prep).list()], ['Renomeada'])
        self.prep.client.apply_build.assert_not_called()
        self.prep.client.apply_runes.assert_not_called()
        with self.assertRaises(PreparationError):
            Preparation._blocks(a)

    def test_invalid_runes_shards_or_items_never_write(self):
        cases = []
        for pos, invalid in [(0, 99), (5, 11), (6, 99)]:
            value = request(); value['runes']['selectedPerkIds'][pos] = invalid; cases.append(value)
        value = request(); value['items']['core_ids'] = [999]; cases.append(value)
        for value in cases:
            with self.subTest(value=value), self.assertRaises(ValueError): self.service.save(value)
        self.assertFalse((Path(self.tmp.name) / 'personal-configurations.json').exists())

    def test_invalid_file_is_not_overwritten(self):
        path = Path(self.tmp.name) / 'personal-configurations.json'
        path.write_text('{broken', encoding='utf-8')
        service = PersonalConfigurations(self.store, self.prep)
        with self.assertRaises(ValueError): service.save(request())
        self.assertEqual(path.read_text(encoding='utf-8'), '{broken')

    def test_failed_write_keeps_previous_configuration(self):
        original = self.service.save(request())
        before = (Path(self.tmp.name) / 'personal-configurations.json').read_bytes()
        self.store.write = MagicMock(return_value=False)
        with self.assertRaises(ValueError):
            self.service.save({**request(), 'id': original['id'], 'name': 'Alterada'})
        self.assertEqual(self.service.list()[0]['name'], original['name'])
        self.assertEqual((Path(self.tmp.name) / 'personal-configurations.json').read_bytes(), before)

    def test_local_endpoints_require_token_and_keep_personal_data_separate(self):
        app = CoachApp(self.tmp.name, no_voice=True, no_notifications=True, no_overlay=True)
        app.preparation.catalog = MagicMock(return_value=self.prep.catalog.return_value)
        app.preparation.assets.catalog = MagicMock(return_value=catalogs())
        app.preparation.client._request = MagicMock(return_value=self.prep.client._request.return_value)
        server = LocalHTTPServer(('127.0.0.1', 0), app)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        def post(path, body, authorized=True):
            headers = {'Host': server.expected_host, 'Content-Type': 'application/json'}
            if authorized: headers['X-Setup-Token'] = server.token
            connection = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=4)
            try:
                connection.request('POST', path, json.dumps(body), headers)
                response = connection.getresponse()
                return response.status, json.loads(response.read())
            finally:
                connection.close()
        try:
            self.assertEqual(post('/api/preparation/personal/list', {}, False)[0], 401)
            status, response = post('/api/preparation/personal/save', request())
            self.assertEqual(status, 200)
            self.assertEqual(post('/api/preparation/personal/list', {})[1]['configurations'][0]['id'], response['configuration']['id'])
            self.assertEqual(post('/api/preparation/personal/delete', {'id': response['configuration']['id']})[0], 200)
            self.assertEqual(post('/api/preparation/personal/list', {})[1]['configurations'], [])
        finally:
            server.shutdown()
            server.server_close()
            app.close()
            thread.join(2)
