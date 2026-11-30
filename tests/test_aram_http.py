"""ARAM routes stay private, mode-bound and separate from client writes."""
import copy
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from server import CoachApp, LocalHTTPServer


def aram_preview():
    return {'source': 'OP.GG', 'mode': 'ARAM', 'role': 'ARAM',
            'champion': {'id': 4, 'key': 'TwistedFate', 'name': 'Twisted Fate'},
            'source_url': 'https://op.gg/lol/modes/aram/twistedfate/build',
            'requested_filters': {'game_mode': 'aram', 'locale': 'pt_BR'},
            'rune_pages': [], 'item_builds': [{'core_ids': [6655, 3094, 3100],
                                             'starter_ids': [2031, 3802], 'boots_ids': [3020],
                                             'sample_games': 100, 'wins': 50, 'pick_rate': .5}]}


class AramHTTPTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = CoachApp(self.tmp.name, no_voice=True, no_notifications=True, no_overlay=True)
        self.app.settings['mode'] = 'live'
        self.server = LocalHTTPServer(('127.0.0.1', 0), self.app)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.app.close()
        self.thread.join(2)
        self.tmp.cleanup()

    def request(self, path, data=None, token=True, origin=None):
        headers = {'Host': self.server.expected_host}
        if token:
            headers['X-Setup-Token'] = self.server.token
        if origin:
            headers['Origin'] = origin
        if data is not None:
            headers['Content-Type'] = 'application/json'
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=4)
        try:
            conn.request('POST' if data is not None else 'GET', path,
                         body=json.dumps(data) if data is not None else None, headers=headers)
            response = conn.getresponse()
            return response.status, json.loads(response.read())
        finally:
            conn.close()

    def preview(self):
        with patch.object(self.app.preparation.aram_source, 'fetch', return_value=aram_preview()), \
                patch.object(self.app.preparation, 'context', return_value={}):
            status, response = self.request('/api/preparation/search',
                                           {'champion_id': 4, 'role': 'ARAM', 'mode': 'ARAM'})
        self.assertEqual(status, 200)
        return response

    def test_aram_catalog_and_polling_return_only_mode_specific_context(self):
        with patch.object(self.app.preparation, 'catalog', return_value=[aram_preview()['champion']]), \
                patch.object(self.app.preparation, 'context', return_value={'can_apply': True}):
            for path in ('/api/preparation/catalog?mode=ARAM', '/api/preparation?mode=ARAM'):
                status, response = self.request(path)
                self.assertEqual(status, 200)
                self.assertEqual(response['mode'], 'ARAM')
                self.assertEqual(response['cache']['mode'], 'ARAM')
                self.assertEqual(response['client']['mode'], 'ARAM')
                self.assertFalse(response['client']['can_apply'])
                self.assertFalse(response['client']['build_only'])
                self.assertFalse(response['client']['can_apply_build'])

    def test_aram_queries_require_token_origin_and_an_exact_mode(self):
        with patch.object(self.app.preparation, 'catalog') as catalog:
            self.assertEqual(self.request('/api/preparation/catalog?mode=ARAM', token=False)[0], 401)
            self.assertEqual(self.request('/api/preparation/catalog?mode=ARAM', origin='https://foreign.example')[0], 403)
            for query in ('mode=ARENA', 'mode=ARAM&mode=RIFT', 'mode=ARAM&url=http://foreign.example'):
                self.assertEqual(self.request('/api/preparation/catalog?' + query)[0], 400)
        catalog.assert_not_called()

    def test_aram_preview_has_its_own_items_and_no_classic_only_claim(self):
        with patch.object(self.app.preparation.source, 'fetch', side_effect=AssertionError('No Rift lookup')), \
                patch.object(self.app.preparation.client, '_request') as client:
            response = self.preview()
        self.assertEqual(response['preview']['mode'], 'ARAM')
        self.assertEqual(response['preview']['role'], 'ARAM')
        self.assertEqual(response['preview']['rune_pages'], [])
        self.assertIn('não separa', response['preview']['variant_note'])
        self.assertFalse(response['client']['can_apply'])
        client.assert_not_called()

    def test_manual_aram_plan_persists_without_overwriting_rift_or_writing_client(self):
        rift = {'champion_id': 4, 'champion_name': 'Twisted Fate', 'role': 'MID',
                'build': {'core_ids': [3084], 'starter_ids': [], 'boots_ids': []}}
        self.app.saved_purchase_plans.save(rift)
        preview = self.preview()['preview']
        with patch.object(self.app.purchase_guide, 'start'), \
                patch.object(self.app.preparation.client, 'apply_build') as write:
            status, result = self.request('/api/preparation/plan', {'preview_id': preview['id'], 'index': 0})
        self.assertEqual(status, 200)
        self.assertTrue(result['ok'])
        self.assertEqual(self.app.saved_purchase_plans.get(4, 'MID'), rift)
        saved = self.app.saved_purchase_plans.get(4, 'ARAM', mode='ARAM')
        self.assertEqual(saved['build']['core_ids'], [6655, 3094, 3100])
        self.assertEqual(saved['mode'], 'ARAM')
        self.assertEqual(json.loads((Path(self.tmp.name) / 'purchase-plans.json').read_text())['version'], 2)
        self.assertEqual(self.app.history, [])
        write.assert_not_called()

    def test_aram_preview_cannot_authorize_a_client_import(self):
        identifier = self.preview()['preview']['id']
        with patch.object(self.app.preparation, 'context', side_effect=AssertionError('No client lookup')), \
                patch.object(self.app.preparation.client, 'apply_build') as write:
            status, response = self.request('/api/preparation/apply',
                                            {'preview_id': identifier, 'index': 0, 'kind': 'build'})
        self.assertEqual(status, 400)
        self.assertFalse(response['ok'])
        self.assertIn('ARAM', response['error'])
        write.assert_not_called()

    def test_aram_runes_require_explicit_click_payload_and_matching_client_mode(self):
        data = aram_preview()
        data['rune_pages'] = [{'primary_style_id': 8100, 'sub_style_id': 8200,
                              'selected_perk_ids': [8128, 8139, 8140, 8135, 8210, 8236, 5007, 5008, 5001]}]
        context = {'available': True, 'phase': 'ChampSelect', 'champion_id': 4,
                   'role': 'ARAM', 'mode': 'ARAM', 'can_apply': True}
        with patch.object(self.app.preparation.aram_source, 'fetch', return_value=data), \
                patch.object(self.app.preparation, 'context', return_value=context), \
                patch.object(self.app.preparation.client, 'apply_runes', return_value={'ok': True}) as write:
            status, result = self.request('/api/preparation/search',
                                          {'champion_id': 4, 'role': 'ARAM', 'mode': 'ARAM'})
            self.assertEqual(status, 200)
            self.assertTrue(result['client']['can_apply_runes'])
            write.assert_not_called()
            payload = {'preview_id': result['preview']['id'], 'kind': 'runes', 'index': 0,
                       'target_page_id': 42}
            self.assertEqual(self.request('/api/preparation/apply', {**payload, 'mode': 'RIFT'})[0], 400)
            context['mode'] = 'RIFT'
            self.assertEqual(self.request('/api/preparation/apply', payload)[0], 400)
            write.assert_not_called()
            context['mode'] = 'ARAM'
            status, response = self.request('/api/preparation/apply', payload)
        self.assertEqual(status, 200)
        self.assertTrue(response['ok'])
        self.assertEqual(write.call_args.args[1:], (4, 'ARAM', 42))
        self.assertEqual(write.call_args.kwargs, {'mode': 'ARAM'})
        self.assertEqual(self.app.history, [])

    def test_mode_is_taken_from_preview_and_cannot_be_injected_into_the_plan(self):
        preview = self.preview()['preview']
        with patch.object(self.app.preparation.aram_source, 'fetch') as fetch:
            self.assertEqual(self.request('/api/preparation/search',
                                         {'champion_id': 4, 'role': 'MID', 'mode': 'ARAM'})[0], 400)
        fetch.assert_not_called()
        self.assertEqual(self.request('/api/preparation/plan',
                                     {'preview_id': preview['id'], 'index': 0, 'mode': 'RIFT'})[0], 400)
        self.assertIsNone(self.app.saved_purchase_plans.get(4, 'ARAM', mode='ARAM'))


if __name__ == '__main__':
    unittest.main()
