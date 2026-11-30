import base64
import tempfile
import time
import unittest
from unittest.mock import MagicMock
from mastery_cache import MasteryCache
from profile_icons import ProfileIconCache
from riot_api import RiotAPI, RiotAPIError
from tests.test_item_assets import png
from tests.test_riot_api import Response

P='p'*40
PROFILE={'id':'a','puuid':P,'region':'BR1','riot_id':'Teste#BR1'}

class MasteryTests(unittest.TestCase):
    def test_api_routing_order_and_missing_fields(self):
        urls=[]
        def opener(request,timeout):
            urls.append(request.full_url)
            return Response([{'championId':1,'championLevel':5,'championPoints':50}, {'championId':2,'championLevel':9,'championPoints':900}])
        rows=RiotAPI(key='synthetic',opener=opener).champion_mastery(P,'BR1')
        self.assertIn('br1.api.riotgames.com/lol/champion-mastery/v4/champion-masteries/by-puuid/',urls[0])
        self.assertTrue(urls[0].endswith('/top?count=3'));self.assertEqual([r['champion_id'] for r in rows],[2,1]);self.assertIsNone(rows[0]['last_played'])
        with self.assertRaises(RiotAPIError):RiotAPI(key='synthetic',opener=opener).champion_mastery('invalid','BR1')
    def test_cache_offline_and_profile_isolation(self):
        with tempfile.TemporaryDirectory() as directory:
            api=MagicMock();api.status.return_value={'configured':True}
            api.champion_mastery.return_value=[{'champion_id':2,'level':8,'points':900,'last_played':None,'points_to_next':None,'tokens':None}]
            cache=MasteryCache(directory,api,lambda *_:False)
            cache.get(PROFILE)
            for _ in range(100):
                if not cache.running:break
                time.sleep(.01)
            self.assertEqual(cache.get(PROFILE)['entries'][0]['points'],900)
            api.status.return_value={'configured':False}
            self.assertEqual(cache.get(PROFILE)['state'],'cached')
            other={**PROFILE,'id':'b','puuid':'q'*40}
            self.assertEqual(cache.get(other)['entries'],[])
            cache.close()
    def test_rate_limit_and_empty_mastery(self):
        with tempfile.TemporaryDirectory() as directory:
            api=MagicMock();api.status.return_value={'configured':True}
            api.champion_mastery.side_effect=RiotAPIError('rate_limit','synthetic',900)
            cache=MasteryCache(directory,api,lambda *_:False)
            cache.get(PROFILE)
            for _ in range(100):
                if not cache.running:break
                time.sleep(.01)
            status=cache.get(PROFILE)
            self.assertEqual(status['error'],'rate_limit');self.assertGreaterEqual(status['retry_after_seconds'],890)
            cache.credentials_updated();self.assertGreaterEqual(cache.get(PROFILE)['retry_after_seconds'],890)
            api.champion_mastery.side_effect=None;api.champion_mastery.return_value=[]
            cache.retry.clear();cache.get(PROFILE)
            for _ in range(100):
                if not cache.running:break
                time.sleep(.01)
            self.assertEqual(cache.get(PROFILE)['entries'],[]);self.assertTrue(cache.get(PROFILE)['has_cache'])
            cache.close()
    def test_auth_errors_do_not_erase_cached_data(self):
        with tempfile.TemporaryDirectory() as directory:
            api=MagicMock();api.status.return_value={'configured':True}
            cache=MasteryCache(directory,api,lambda *_:False)
            key=cache.key(P,'BR1'); rows=[{'champion_id':1,'level':4,'points':42,'last_played':None,'points_to_next':None,'tokens':None}]
            cache.write(key,{'entries':rows,'updated':time.time()-30000})
            for category in ('invalid_key','forbidden'):
                api.champion_mastery.side_effect=RiotAPIError(category,'synthetic')
                cache.retry.clear();cache.get(PROFILE)
                for _ in range(100):
                    if not cache.running:break
                    time.sleep(.01)
                status=cache.get(PROFILE)
                self.assertEqual(status['error'],category);self.assertEqual(status['entries'],rows)
                cache.credentials_updated()
            cache.close()
    def test_level_survives_image_download_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            api=MagicMock();api.status.return_value={'configured':True};api.summoner_by_puuid.return_value={'profile_icon_id':123,'summoner_level':345}
            def failure(*args):raise OSError('offline')
            cache=ProfileIconCache(directory,api,lambda *_:False,fetch=failure)
            key=cache._key(P,'BR1');cache._write(key,{'profile_icon_id':123,'summoner_level':None,'updated':time.time()-90000,'image':base64.b64encode(png()).decode('ascii')})
            cache.get(PROFILE)
            for _ in range(100):
                if not cache.running:break
                time.sleep(.01)
            self.assertEqual(cache._read(key)['summoner_level'],345)
            self.assertEqual(cache._read(key)['profile_icon_id'],123)
            cache.close()

if __name__=='__main__':unittest.main()
