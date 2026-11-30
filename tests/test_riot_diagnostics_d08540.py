"""Only mocked Riot responses and temporary storage; never start a server."""
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock
from urllib.error import HTTPError, URLError

from riot_api import RiotAPI, RiotAPIError
from server import CoachApp, Handler
from tests.test_riot_api import Response

PUUID = 'p' * 40
KEY = 'RGAPI-fixture-only-do-not-use'


class RiotDiagnosticTransportTests(unittest.TestCase):
    def test_exact_http_code_body_and_redacted_endpoint(self):
        for code in (400, 401, 403, 404, 429, 500, 503):
            with self.subTest(code=code):
                def fail(request, timeout):
                    body = {'status':{'message':f'Invalid parameter fixture; token={KEY}; identity {PUUID}', 'status_code':999}}
                    raise HTTPError(request.full_url, code, 'private', {'Retry-After':'12'}, io.BytesIO(json.dumps(body).encode()))
                api = RiotAPI(key=KEY, opener=fail)
                with self.assertRaises(RiotAPIError) as caught: api.match_ids(PUUID, 'BR1')
                detail = caught.exception.diagnostic()
                self.assertEqual(detail['http_status'], code)
                self.assertEqual(caught.exception.code, code)
                self.assertIn('Invalid parameter fixture', detail['message'])
                self.assertIn('https://americas.api.riotgames.com/lol/match/v5/matches/by-puuid/{puuid}/ids', detail['url'])
                self.assertNotIn(KEY, json.dumps(detail))
                self.assertNotIn(PUUID, json.dumps(detail))
                if code == 429: self.assertEqual(detail['retry_after_seconds'], 12)

    def test_connection_error_has_no_fabricated_http_code(self):
        def fail(request, timeout): raise URLError('[WinError 11001] DNS fixture')
        with self.assertRaises(RiotAPIError) as caught:
            RiotAPI(key=KEY, opener=fail).account_by_riot_id('Fixture#BR1', 'BR1')
        detail = caught.exception.diagnostic()
        self.assertIsNone(detail['http_status'])
        self.assertIn('11001', detail['message'])
        self.assertIn('{gameName}/{tagLine}', detail['url'])
        self.assertNotIn('Fixture', detail['url'])

    def test_non_json_error_does_not_dump_html_or_headers(self):
        def fail(request, timeout):
            raise HTTPError(request.full_url, 403, 'private', {}, io.BytesIO(f'<html>{KEY}</html>'.encode()))
        with self.assertRaises(RiotAPIError) as caught: RiotAPI(key=KEY, opener=fail).match_ids(PUUID, 'BR1')
        self.assertEqual(caught.exception.http_status, 403)
        self.assertNotIn('<html>', str(caught.exception))
        self.assertNotIn(KEY, str(caught.exception))

    def test_account_identifiers_are_redacted_even_if_server_changes_casing(self):
        def fail(request, timeout):
            raise HTTPError(request.full_url, 404, 'private', {},
                            io.BytesIO(json.dumps({'status':{'message':'Account fixture#br1 unavailable'}}).encode()))
        with self.assertRaises(RiotAPIError) as caught:
            RiotAPI(key=KEY, opener=fail).account_by_riot_id('Fixture#BR1', 'BR1')
        self.assertNotIn('fixture#br1', json.dumps(caught.exception.diagnostic()).lower())


class RiotDiagnosticAppTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = CoachApp(self.tmp.name, no_voice=True, no_notifications=True, no_overlay=True)
        self.profile = self.app.player_profiles.account_action('create', {'riot_id':'Fixture#BR1','region':'BR1'}, PUUID)['profiles'][0]

    def tearDown(self):
        self.app.close(); self.tmp.cleanup()

    def test_explicit_test_success_does_not_return_puuid_or_change_profile_or_history(self):
        opener = Mock(return_value=Response({'puuid':PUUID,'gameName':'Fixture','tagLine':'BR1'}))
        self.app.riot_api = RiotAPI(key=KEY, opener=opener)
        before = self.app.player_profiles.accounts()
        result = self.app.test_riot_key({'profile_id':self.profile['id']})
        self.assertTrue(result['ok']);self.assertTrue(result['confirmed'])
        self.assertNotIn(PUUID, json.dumps(result));self.assertNotIn(KEY, json.dumps(result))
        self.assertEqual(self.app.player_profiles.accounts(), before)
        self.assertEqual(self.app.history_store.official_matches(self.profile['id']), [])
        opener.assert_called_once()

    def test_failure_persists_sanitized_diagnostic_and_sync_exposes_it(self):
        def fail(request, timeout):
            body = {'status':{'message':f'Bad request fixture: {KEY} {PUUID}'}}
            raise HTTPError(request.full_url, 400, 'private', {}, io.BytesIO(json.dumps(body).encode()))
        self.app.riot_api = RiotAPI(key=KEY, opener=fail)
        result = self.app.test_riot_key({'profile_id':self.profile['id']})
        self.assertFalse(result['ok'])
        self.assertEqual(result['diagnostic']['http_status'], 400)
        self.assertIn('Falha na Riot API: 400', result['message'])
        self.app._run_official_sync(dict(self.profile))
        status = self.app.official_status()['sync']
        self.assertEqual(status['diagnostic']['http_status'], 400)
        self.assertIn('Bad request', status['message'])
        log = json.loads((Path(self.tmp.name) / 'riot-api-diagnostic.json').read_text(encoding='utf-8'))
        self.assertEqual(log['operation'], 'history-sync')
        self.assertEqual(log['http_status'], 400)
        for content in (json.dumps(log), json.dumps(status)):
            self.assertNotIn(PUUID, content);self.assertNotIn(KEY, content)

    def test_no_selection_busy_and_account_switch_do_not_apply_results(self):
        api = Mock();self.app.riot_api = api
        with self.assertRaises(ValueError): self.app.test_riot_key({'profile_id':'other'})
        api.account_by_riot_id.assert_not_called()
        self.app._official_sync['running'] = True
        self.assertFalse(self.app.test_riot_key({})['ok'])
        api.account_by_riot_id.assert_not_called()
        self.app._official_sync['running'] = False
        other = self.app.player_profiles.account_action('create', {'riot_id':'Other#BR1','region':'BR1'}, 'q'*40)['profiles'][1]
        def changed(*args):
            self.app.player_profiles.account_action('select', {'id':other['id']})
            return {'puuid':PUUID}
        api.account_by_riot_id.side_effect = changed
        result = self.app.test_riot_key({})
        self.assertFalse(result['ok']);self.assertEqual(result['diagnostic']['category'], 'cancelled')

    def test_authenticated_post_route_uses_only_selected_profile(self):
        handler = Handler.__new__(Handler)
        handler.server = SimpleNamespace(app=self.app, expected_host='127.0.0.1:7777', token='fixture-token')
        handler.path = '/api/riot/key-test';handler._write = Mock()
        body = json.dumps({'profile_id':self.profile['id']}).encode()
        headers = {'Host':handler.server.expected_host,'Content-Length':str(len(body)),'Content-Type':'application/json'}
        handler.headers=headers;handler.rfile=io.BytesIO(body)
        handler.do_POST();self.assertEqual(handler._write.call_args.args[0],401)
        self.app.riot_api = Mock()
        self.app.riot_api.account_by_riot_id.return_value = {'puuid':PUUID}
        handler.headers={**headers,'X-Setup-Token':'fixture-token'};handler.rfile=io.BytesIO(body)
        handler.do_POST()
        self.assertEqual(handler._write.call_args.args[0],200)
        self.assertTrue(handler._write.call_args.args[1]['ok'])
        handler.path='/api/riot/key'
        key_body=json.dumps({'key':'fixture-not-for-saving'}).encode()
        handler.headers={**headers,'Content-Length':str(len(key_body)),'X-Setup-Token':'fixture-token'}
        handler.rfile=io.BytesIO(key_body);self.app._riot_key_testing=True
        handler.do_POST()
        self.assertEqual(handler._write.call_args.args[0],400)
        self.assertIn('Aguarde',handler._write.call_args.args[1]['error'])


if __name__ == '__main__': unittest.main()
