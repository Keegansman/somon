import base64
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from profile_icons import ProfileIconCache
from riot_api import RiotAPIError
from tests.test_item_assets import png

class API:
    def __init__(self): self.calls=[]; self.enabled=True; self.fail=False
    def status(self): return {'configured':self.enabled}
    def account_by_riot_id(self, name, region): return {'puuid':'p'*40}
    def summoner_by_puuid(self, puuid, platform):
        self.calls.append((puuid,platform))
        if self.fail: raise OSError('offline')
        return {'profile_icon_id':123, 'summoner_level':200}

class ProfileIconTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.api=API(); self.urls=[]
        self.data=png(4,4); self.now=2000000
        def fetch(url,limit):
            self.urls.append(url)
            return b'["16.21.1"]' if url.endswith('versions.json') else self.data
        self.cache=ProfileIconCache(self.temp.name,self.api,lambda *_:True,fetch,lambda:self.now)
        self.a={'id':'a','puuid':'p'*40,'region':'BR1','riot_id':'A#BR1'}
        self.b={'id':'b','puuid':'q'*40,'region':'BR1','riot_id':'B#BR1'}
    def tearDown(self): self.cache.close(); self.temp.cleanup()
    def wait(self):
        for _ in range(100):
            with self.cache.lock:
                if not self.cache.running: return
            time.sleep(.01)
        self.fail('worker não terminou')
    def test_download_cache_and_platform_isolation(self):
        self.cache.get(self.a); self.wait(); a=self.cache.get(self.a)
        self.assertEqual(a['state'],'ready'); self.assertEqual(a['summoner_level'],200)
        self.assertEqual(base64.b64decode(a['image'].split(',')[1]),self.data)
        self.assertTrue(self.urls[-1].endswith('/cdn/16.21.1/img/profileicon/123.png'))
        self.assertEqual(len(self.api.calls),1)
        self.api.enabled=False
        self.assertEqual(self.cache.get(self.a)['image'],a['image'])
        self.assertEqual(self.cache.get(self.b)['state'],'unavailable')
        self.assertNotIn('p'*40, ''.join(p.name for p in self.cache.directory.iterdir()))
    def test_offline_preserves_cache_and_missing_has_fallback(self):
        self.cache.get(self.a); self.wait(); image=self.cache.get(self.a)['image']
        self.now+=90000; self.api.fail=True
        self.cache.get(self.a); self.wait()
        self.assertEqual(self.cache.get(self.a)['image'],image)
        self.cache.get(self.b); self.wait()
        self.assertEqual(self.cache.get(self.b)['state'],'unavailable')
        self.assertEqual(self.cache.get(self.b)['diagnostic'],'image_or_network')
    def test_official_sized_png_and_oversized_rejected(self):
        self.data=png(300,300)
        self.cache.get(self.a); self.wait()
        self.assertEqual(self.cache.get(self.a)['state'],'ready')
        self.data=png(513,513)
        self.cache.get(self.b); self.wait()
        self.assertEqual(self.cache.get(self.b)['state'],'unavailable')

    def test_new_key_retries_auth_failure_without_clearing_rate_limit(self):
        def denied(*_): raise RiotAPIError('forbidden', 'failure')
        self.api.summoner_by_puuid=denied
        self.cache.get(self.a); self.wait()
        self.assertEqual(self.cache.get(self.a)['diagnostic'],'forbidden')
        self.cache.diagnostics['b']='rate_limit'; self.cache.retry['b']=self.now+300
        self.cache.credentials_updated()
        self.assertNotIn('a', self.cache.retry)
        self.assertEqual(self.cache.retry['b'],self.now+300)
        self.api.summoner_by_puuid=lambda *_:{'profile_icon_id':123,'summoner_level':None}
        self.cache.get(self.a); self.wait()
        self.assertEqual(self.cache.get(self.a)['state'],'ready')

    def test_new_key_during_pending_auth_failure_does_not_reinstate_backoff(self):
        started=threading.Event(); release=threading.Event()
        def denied(*_):
            started.set(); release.wait(3); raise RiotAPIError('invalid_key','failure')
        self.api.summoner_by_puuid=denied
        self.cache.get(self.a); self.assertTrue(started.wait(2))
        self.cache.credentials_updated(); release.set(); self.wait()
        self.assertNotIn('a',self.cache.retry)

    def test_diagnostics_are_safe_and_do_not_start_download(self):
        status=self.cache.diagnostic_status(self.a)
        self.assertTrue(status['profile_selected'])
        self.assertTrue(status['puuid_valid'])
        self.assertFalse(status['cache_valid'])
        self.assertNotIn('p'*40, str(status))
        self.assertNotIn('A#BR1', str(status))
        self.assertEqual(self.api.calls,[])
        self.cache.get(self.a); self.wait()
        self.assertTrue(self.cache.diagnostic_status(self.a)['cache_valid'])

    def test_corrupt_image_and_invalid_identifier(self):
        self.data=b'not png'; self.cache.get(self.a); self.wait()
        self.assertEqual(self.cache.get(self.a)['state'],'unavailable')
        self.assertIsNone(self.cache._key('invalid','BR1'))
        self.assertIsNone(self.cache._key('p'*40,'bad'))
    def test_application_exposes_only_selected_icon_without_puuid(self):
        from unittest.mock import patch
        from server import CoachApp
        with tempfile.TemporaryDirectory() as directory, patch.dict('os.environ', {'RIOT_API_KEY': ''}):
            app=CoachApp(directory, no_voice=True, no_notifications=True, no_overlay=True)
            try:
                app.player_profiles.account_action('create', {'riot_id':'A#BR1','region':'BR1'}, 'p'*40)
                app.player_profiles.account_action('create', {'riot_id':'B#BR1','region':'BR1'}, 'q'*40)
                with patch.object(app.profile_icons, 'get', return_value={'state':'ready','image':'data:image/png;base64,dGVzdA=='}):
                    result=app.account_status()
                selected=next(row for row in result['profiles'] if row['id']==result['selected_id'])
                other=next(row for row in result['profiles'] if row['id']!=result['selected_id'])
                self.assertIn('profile_icon',selected)
                self.assertNotIn('profile_icon',other)
                self.assertNotIn('puuid', selected)
                self.assertNotIn('p'*40, str(result))
            finally: app.close()

    def test_rate_limit_survives_credential_change(self):
        from riot_api import RiotAPI
        api=RiotAPI(key='old',clock=lambda:100)
        api._cooldown_until=130
        api.set_key('new')
        self.assertFalse(api.status()['available'])
        self.assertEqual(api.status()['retry_after_seconds'],30)

    def test_cached_300px_icon_is_delivered_by_authenticated_endpoint(self):
        import http.client
        from unittest.mock import patch
        from server import CoachApp, LocalHTTPServer
        with tempfile.TemporaryDirectory() as directory, patch.dict('os.environ', {'RIOT_API_KEY': ''}):
            app=CoachApp(directory, no_voice=True, no_notifications=True, no_overlay=True)
            profile=app.player_profiles.account_action('create', {'riot_id':'A#BR1','region':'BR1'}, 'p'*40)['profiles'][0]
            icon=png(300,300); key=app.profile_icons._key('p'*40,'BR1')
            app.profile_icons._write(key,{'profile_icon_id':123,'summoner_level':None,'updated':time.time(),'image':base64.b64encode(icon).decode('ascii')})
            httpd=LocalHTTPServer(('127.0.0.1',0),app)
            thread=threading.Thread(target=httpd.serve_forever,daemon=True);thread.start()
            try:
                conn=http.client.HTTPConnection('127.0.0.1',httpd.server_port)
                conn.request('GET','/api/riot-profiles',headers={'Host':httpd.expected_host,'X-Setup-Token':httpd.token})
                response=conn.getresponse(); self.assertEqual(response.status,200)
                result=json.loads(response.read()); conn.close()
                selected=next(row for row in result['profiles'] if row['id']==profile['id'])
                self.assertEqual(base64.b64decode(selected['profile_icon']['image'].split(',')[1]),icon)
                self.assertNotIn('puuid',selected)
            finally:
                httpd.shutdown();httpd.server_close();app.close();thread.join(2)

    def test_duplicate_and_delayed_workers_remain_account_bound(self):
        started=threading.Event(); release=threading.Event()
        def delayed(puuid,region):
            if puuid=='p'*40: started.set(); release.wait(3)
            return {'profile_icon_id':123 if puuid=='p'*40 else 456,'summoner_level':None}
        self.api.summoner_by_puuid=delayed
        self.cache.get(self.a); self.assertTrue(started.wait(2)); self.cache.get(self.a)
        self.cache.get(self.b)
        for _ in range(100):
            if self.cache.get(self.b).get('profile_icon_id')==456: break
            time.sleep(.01)
        self.assertEqual(self.cache.get(self.b).get('profile_icon_id'),456)
        release.set(); self.wait()
        self.assertEqual(self.cache.get(self.a).get('profile_icon_id'),123)
        self.assertEqual(self.cache.get(self.b).get('profile_icon_id'),456)

if __name__=='__main__': unittest.main()
