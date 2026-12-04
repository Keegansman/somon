"""Riot API connector tests use only mocked HTTPS responses."""
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from urllib.error import HTTPError, URLError
from unittest.mock import patch

from riot_api import RiotAPI, RiotAPIError, load_saved_key, save_key


class Response:
    def __init__(self, value): self.data = io.BytesIO(json.dumps(value).encode())
    def __enter__(self): return self
    def __exit__(self, *_): pass
    def read(self, size): return self.data.read(size)


class RiotAPITests(unittest.TestCase):
    @unittest.skipUnless(os.name == 'nt', 'DPAPI requer Windows')
    def test_windows_protected_key_survives_restart_without_plaintext(self):
        from server import CoachApp
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {'RIOT_API_KEY': ''}):
            key = 'synthetic-key-for-test-only'
            save_key(directory, key)
            self.assertNotIn(key.encode(), (Path(directory) / 'riot-api-key.dat').read_bytes())
            self.assertEqual(load_saved_key(directory), key)
            app = CoachApp(directory, no_voice=True, no_notifications=True, no_overlay=True)
            try:
                self.assertTrue(app.riot_api.status()['configured'])
                self.assertNotIn(key, json.dumps(app.diagnostics()))
                self.assertFalse(app._official_sync['running'])
            finally:
                app.close()

    def test_offline_app_status_and_package_do_not_expose_key(self):
        from server import CoachApp
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {'RIOT_API_KEY': 'secret-test-only'}):
            app = CoachApp(directory, no_voice=True, no_notifications=True, no_overlay=True)
            try:
                self.assertTrue(app.riot_api.status()['configured'])
                self.assertNotIn('secret-test-only', json.dumps(app.diagnostics()))
            finally:
                app.close()
        from packaging.build_portable import production_files

        files = production_files()
        self.assertIn('riot_api.py', files)
        self.assertTrue({'riot-api-key.dat', '.env'}.isdisjoint(Path(name).name for name in files))

    def test_missing_key_and_status_do_not_expose_secret(self):
        api = RiotAPI(key='')
        self.assertEqual(api.status(), {'configured': False, 'available': False, 'retry_after_seconds': 0})
        with self.assertRaises(RiotAPIError) as found: api.account_by_riot_id('Nome#BR1', 'BR1')
        self.assertEqual(found.exception.category, 'missing_key')

    def test_account_routing_and_identity(self):
        seen = []
        def open_request(request, timeout):
            seen.append((request.full_url, request.get_header('X-riot-token'), timeout, request.get_header('User-agent')))
            return Response({'puuid': 'p' * 40, 'gameName': 'Nome', 'tagLine': 'BR1'})
        api = RiotAPI(key='secret-test-only', opener=open_request)
        self.assertEqual(api.account_by_riot_id('Nome#BR1', 'BR1')['puuid'], 'p' * 40)
        self.assertIn('americas.api.riotgames.com/riot/account/v1/accounts/by-riot-id/Nome/BR1', seen[0][0])
        self.assertEqual(seen[0][1], 'secret-test-only')
        self.assertNotIn('secret-test-only', str(api.status()))
        self.assertEqual(seen[0][2], 8)
        self.assertEqual(seen[0][3], 'SetupCoach/1.2.0')

    def test_cloudflare_1010_is_distinct_from_key_rejection(self):
        def blocked(request, timeout):
            raise HTTPError(request.full_url, 403, 'blocked', {}, io.BytesIO(b'error code: 1010'))
        with self.assertRaises(RiotAPIError) as found:
            RiotAPI(key='synthetic-key', opener=blocked).account_by_riot_id('Nome#BR1', 'BR1')
        self.assertEqual(found.exception.category, 'client_blocked')
        self.assertNotIn('synthetic-key', str(found.exception))

    def test_account_identity_ignores_outer_spaces_and_case_but_rejects_other_account(self):
        def opener(request, timeout):
            self.assertIn('/Nome/BR1', request.full_url)
            return Response({'puuid': 'p' * 40, 'gameName': 'nome', 'tagLine': 'br1'})
        api = RiotAPI(key='synthetic', opener=opener)
        self.assertEqual(api.account_by_riot_id(' Nome #BR1 ', 'BR1')['puuid'], 'p' * 40)
        api = RiotAPI(key='synthetic', opener=lambda *_ , **__: Response({'puuid': 'q' * 40, 'gameName': 'Outra', 'tagLine': 'BR1'}))
        with self.assertRaises(RiotAPIError) as found:
            api.account_by_riot_id('Nome#BR1', 'BR1')
        self.assertEqual(found.exception.category, 'conflict')

    def test_status_codes_and_rate_limit(self):
        for code, category in [(401, 'invalid_key'), (403, 'forbidden'), (404, 'not_found'), (503, 'unavailable')]:
            def fail(request, timeout): raise HTTPError(request.full_url, code, 'private', {}, None)
            with self.assertRaises(RiotAPIError) as found: RiotAPI(key='secret', opener=fail).account_by_riot_id('Nome#BR1', 'BR1')
            self.assertEqual(found.exception.category, category)
            self.assertNotIn('secret', str(found.exception))
        now = [100.0]
        calls = []
        def limited(request, timeout):
            calls.append(1)
            raise HTTPError(request.full_url, 429, 'private', {'Retry-After': '12'}, None)
        api = RiotAPI(key='secret', opener=limited, clock=lambda: now[0])
        with self.assertRaises(RiotAPIError) as found: api.account_by_riot_id('Nome#BR1', 'BR1')
        self.assertEqual(found.exception.retry_after, 12)
        self.assertEqual(api.status()['retry_after_seconds'], 12)
        with self.assertRaises(RiotAPIError): api.account_by_riot_id('Nome#BR1', 'BR1')
        self.assertEqual(len(calls), 1)

    def test_timeout_invalid_json_and_cancel(self):
        for failure in [TimeoutError(), URLError('offline')]:
            def fail(request, timeout): raise failure
            with self.assertRaises(RiotAPIError) as found: RiotAPI(key='secret', opener=fail).account_by_riot_id('Nome#BR1', 'BR1')
            self.assertEqual(found.exception.category, 'offline')
        class Bad(Response):
            def __init__(self): self.data = io.BytesIO(b'{broken')
        with self.assertRaises(RiotAPIError) as found: RiotAPI(key='secret', opener=lambda *_ , **__: Bad()).account_by_riot_id('Nome#BR1', 'BR1')
        self.assertEqual(found.exception.category, 'invalid_response')
        class Cancel:
            def is_set(self): return True
        with self.assertRaises(RiotAPIError) as found: RiotAPI(key='secret').account_by_riot_id('Nome#BR1', 'BR1', Cancel())
        self.assertEqual(found.exception.category, 'cancelled')

    def test_match_routing_validation_and_no_arbitrary_url(self):
        seen = []
        def open_request(request, timeout):
            seen.append(request.full_url)
            return Response(['BR1_123']) if '/ids?' in request.full_url else Response({'metadata': {'matchId': 'BR1_123'}, 'info': {}})
        api = RiotAPI(key='secret', opener=open_request)
        self.assertEqual(api.match_ids('p' * 40, 'BR1'), ['BR1_123'])
        self.assertEqual(api.match('BR1_123', 'BR1')['metadata']['matchId'], 'BR1_123')
        self.assertTrue(all(url.startswith('https://americas.api.riotgames.com/') for url in seen))
        with self.assertRaises(RiotAPIError): api.match('../../etc', 'BR1')

    def test_match_page_must_fit_requested_size(self):
        api = RiotAPI(key='fixture-only', opener=lambda *args, **kwargs: Response(['BR1_1', 'BR1_2']))
        with self.assertRaises(RiotAPIError) as found:
            api.match_ids('p' * 40, 'BR1', count=1)
        self.assertEqual(found.exception.category, 'invalid_response')

    def test_success_headers_stop_before_429_and_reset_by_clock(self):
        now = [10.0]
        calls = []
        def respond(request, timeout):
            calls.append(request.full_url)
            response = Response(['BR1_1'])
            response.headers = {'X-App-Rate-Limit':'2:1,100:120', 'X-App-Rate-Limit-Count':'2:1,2:120',
                                'X-Method-Rate-Limit':'10:10', 'X-Method-Rate-Limit-Count':'1:10'}
            return response
        api = RiotAPI(key='fixture-only', opener=respond, clock=lambda: now[0])
        api.match_ids('p'*40, 'BR1')
        with self.assertRaises(RiotAPIError) as found: api.match_ids('p'*40, 'BR1')
        self.assertEqual(found.exception.category, 'rate_limit')
        self.assertEqual(len(calls), 1, 'No HTTP request while the advertised window is exhausted')
        self.assertEqual(api.status()['retry_after_seconds'], 1)
        now[0] += 2
        self.assertEqual(api.match_ids('p'*40, 'BR1'), ['BR1_1'])
        self.assertEqual(len(calls), 2)

    def test_method_headers_do_not_block_other_method_and_invalid_headers_are_ignored(self):
        def respond(request, timeout):
            response = Response(['BR1_1'])
            response.headers = {'X-Method-Rate-Limit':'1:10', 'X-Method-Rate-Limit-Count':'1:10'}
            return response
        api = RiotAPI(key='fixture-only', opener=respond, clock=lambda: 10)
        api.match_ids('p'*40, 'BR1')
        with self.assertRaises(RiotAPIError): api.match_ids('q'*40, 'BR1')
        api._get('americas', '/lol/match/v5/matches/BR1_1')
        self.assertEqual(api._rate_pairs('invalid,-3:1,20:0'), {})

    def test_rate_bookkeeping_never_overwrites_token_on_next_request(self):
        tokens = []
        def respond(request, timeout):
            tokens.append(request.get_header('X-riot-token'))
            response = Response(['BR1_1'])
            response.headers = {'X-App-Rate-Limit':'20:1,100:120', 'X-App-Rate-Limit-Count':'1:1,1:120'}
            return response
        api = RiotAPI(key='fixture-only', opener=respond)
        for _ in range(3): api.match_ids('p'*40, 'BR1')
        self.assertEqual(tokens, ['fixture-only'] * 3)

    def test_proxy_fallback_without_local_key(self):
        seen = []
        def respond(request, timeout):
            seen.append((request.full_url, request.get_header('X-riot-token')))
            return Response({'puuid': 'p' * 40, 'gameName': 'Nome', 'tagLine': 'BR1'})
        with patch.dict(os.environ, {'RIOT_API_KEY': ''}):
            api = RiotAPI(opener=respond, proxy_url='https://proxy.example.workers.dev/')
            self.assertTrue(api.status()['configured'])
            self.assertEqual(api.account_by_riot_id('Nome#BR1', 'BR1')['puuid'], 'p' * 40)
            self.assertEqual(seen[0][0], 'https://proxy.example.workers.dev/americas/riot/account/v1/accounts/by-riot-id/Nome/BR1')
            self.assertIsNone(seen[0][1])


if __name__ == '__main__': unittest.main()
