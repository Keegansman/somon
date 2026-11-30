import tempfile,threading,time,unittest
from urllib.error import HTTPError
from riot_api import RiotAPI,RiotAPIError
from ranked_cache import RankedCache
from tests.test_riot_api import Response

PUUID='p'*40
ENTRY={'queueType':'RANKED_SOLO_5x5','tier':'GOLD','rank':'II','leaguePoints':32,'wins':12,'losses':8}
FLEX={'queueType':'RANKED_FLEX_SR','tier':'SILVER','rank':'IV','leaguePoints':10,'wins':3,'losses':4}
class FakeAPI:
 def __init__(self): self.calls=0;self.enabled=True;self.error=None
 def status(self):return {'configured':self.enabled}
 def league_entries(self,puuid,platform):
  self.calls+=1
  if self.error:raise RiotAPIError(self.error,'teste',30)
  return {'RANKED_SOLO_5x5':{'tier':'GOLD','division':'II','lp':32,'wins':12,'losses':8}}
 def account_by_riot_id(self,*_):return {'puuid':PUUID}
class RankedTests(unittest.TestCase):
 def test_official_queues_and_validation(self):
  urls=[]
  def opener(request,timeout):urls.append(request.full_url);return Response([ENTRY,FLEX])
  api=RiotAPI(key='fake',opener=opener); rows=api.league_entries(PUUID,'BR1')
  self.assertEqual(rows['RANKED_SOLO_5x5']['tier'],'GOLD');self.assertEqual(rows['RANKED_FLEX_SR']['tier'],'SILVER')
  self.assertTrue(urls[0].startswith('https://br1.api.riotgames.com/lol/league/v4/entries/by-puuid/'))
  self.assertEqual(RiotAPI(key='fake',opener=lambda *_a,**_k:Response([])).league_entries(PUUID,'BR1'),{})
  for invalid in ([ENTRY,ENTRY],[{**ENTRY,'tier':'FAKE'}],[{**ENTRY,'puuid':'q'*40}]):
   with self.assertRaises(RiotAPIError):RiotAPI(key='fake',opener=lambda *_a,**_k:Response(invalid)).league_entries(PUUID,'BR1')
 def test_validated_official_series_is_retained(self):
  series={'wins':1,'losses':1,'target':3,'progress':'WLN'}
  rows=RiotAPI(key='fake',opener=lambda *_a,**_k:Response([{**ENTRY,'miniSeries':series}])).league_entries(PUUID,'BR1')
  self.assertEqual(rows['RANKED_SOLO_5x5']['series'],series)

 def test_api_errors_preserve_categories(self):
  for code,category in [(401,'invalid_key'),(403,'forbidden'),(429,'rate_limit'),(503,'unavailable')]:
   def bad(request,timeout):raise HTTPError(request.full_url,code,'bad',{},None)
   with self.subTest(code=code),self.assertRaises(RiotAPIError) as error:RiotAPI(key='fake',opener=bad).league_entries(PUUID,'BR1')
   self.assertEqual(error.exception.category,category)
 def test_long_riot_retry_is_not_shortened(self):
  def limited(request,timeout):raise HTTPError(request.full_url,429,'limited',{'Retry-After':'900'},None)
  api=RiotAPI(key='fake',opener=limited,clock=lambda:100)
  with self.assertRaises(RiotAPIError) as error:api.league_entries(PUUID,'BR1')
  self.assertEqual(error.exception.retry_after,900)
  self.assertEqual(api.status()['retry_after_seconds'],900)

 def test_private_cache_offline_and_profiles(self):
  with tempfile.TemporaryDirectory() as d:
   api=FakeAPI();cache=RankedCache(d,api,lambda *_:True); p={'id':'one','puuid':PUUID,'region':'BR1','riot_id':'A#BR1'}
   def wait():
    for _ in range(100):
     with cache.lock:
      if not cache.running:return
     time.sleep(.01)
    self.fail('worker')
   cache.get(p);wait(); item=cache.get(p);self.assertEqual(item['state'],'ready');self.assertEqual(item['entries']['RANKED_SOLO_5x5']['tier'],'GOLD');self.assertEqual(api.calls,1)
   api.enabled=False;self.assertEqual(cache.get(p)['state'],'cached');self.assertEqual(cache.get({**p,'id':'two','puuid':'q'*40})['state'],'error')
   self.assertNotIn(PUUID,str(list(cache.path.iterdir())))
   cache.close()
 def test_authenticated_endpoint_returns_only_selected_account(self):
  from types import SimpleNamespace
  from unittest.mock import Mock,patch
  from server import CoachApp,Handler
  with tempfile.TemporaryDirectory() as d, patch.dict('os.environ',{'RIOT_API_KEY':''}):
   app=CoachApp(d,no_voice=True,no_notifications=True,no_overlay=True)
   first=app.player_profiles.account_action('create',{'riot_id':'A#BR1','region':'BR1'},PUUID)['profiles'][0]
   handler=Handler.__new__(Handler)
   server=SimpleNamespace(app=app,expected_host='127.0.0.1:7777',token='fixture-only')
   handler.server=server;handler.path='/api/riot/rank';handler._write=Mock()
   try:
    def get(headers):
     handler.headers=headers;handler._write.reset_mock();handler.do_GET()
     status,body=handler._write.call_args.args[:2];return status,body
    headers={'Host':server.expected_host};self.assertEqual(get(headers)[0],401)
    headers['X-Setup-Token']=server.token
    with patch.object(app.ranked_cache,'get',return_value={'state':'ready','entries':{},'has_cache':True}):
     status,body=get(headers)
    result=body;self.assertEqual(status,200);self.assertEqual(result['profile_id'],first['id']);self.assertNotIn(PUUID,str(body))
   finally:app.close()

 def test_cache_distinguishes_unranked_from_failure(self):
  with tempfile.TemporaryDirectory() as d:
   api=FakeAPI();cache=RankedCache(d,api,lambda *_:True);p={'id':'x','puuid':PUUID,'region':'BR1'}
   key=cache.key(PUUID,'BR1');cache.write(key,{'updated':time.time(),'entries':{}})
   self.assertTrue(cache.get(p)['has_cache']);self.assertEqual(cache.get(p)['entries'],{})
   api.enabled=False;self.assertEqual(cache.get(p)['state'],'cached');self.assertEqual(cache.get(p)['error'],'missing_key');cache.close()

 def test_delayed_results_are_keyed_to_the_account(self):
  with tempfile.TemporaryDirectory() as d:
   api=FakeAPI();start=threading.Event();release=threading.Event()
   def request(puuid,platform):
    if puuid==PUUID:start.set();release.wait(2)
    return {'RANKED_SOLO_5x5':{'tier':'GOLD' if puuid==PUUID else 'SILVER','division':'II','lp':1,'wins':1,'losses':1}}
   api.league_entries=request;cache=RankedCache(d,api,lambda *_:True)
   one={'id':'one','puuid':PUUID,'region':'BR1'};two={'id':'two','puuid':'q'*40,'region':'BR1'}
   cache.get(one);self.assertTrue(start.wait(2));cache.get(two)
   for _ in range(100):
    if cache.get(two)['has_cache']:break
    time.sleep(.01)
   self.assertEqual(cache.get(two)['entries']['RANKED_SOLO_5x5']['tier'],'SILVER')
   release.set()
   for _ in range(100):
    with cache.lock:
     if not cache.running:break
    time.sleep(.01)
   self.assertEqual(cache.get(one)['entries']['RANKED_SOLO_5x5']['tier'],'GOLD');self.assertEqual(cache.get(two)['entries']['RANKED_SOLO_5x5']['tier'],'SILVER');cache.close()
if __name__=='__main__':unittest.main()
