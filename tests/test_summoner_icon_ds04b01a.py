import unittest
from urllib.error import HTTPError
from riot_api import RiotAPI, RiotAPIError
from tests.test_riot_api import Response

class ProfileIconSummonerTests(unittest.TestCase):
    def test_platform_puuid_and_fields(self):
        calls=[]
        def opener(request,timeout):
            calls.append(request.full_url)
            return Response({'puuid':'p'*40,'profileIconId':123,'summonerLevel':400})
        result=RiotAPI(key='synthetic',opener=opener).summoner_by_puuid('p'*40,'BR1')
        self.assertEqual(result,{'profile_icon_id':123,'summoner_level':400})
        self.assertEqual(calls[0], 'https://br1.api.riotgames.com/lol/summoner/v4/summoners/by-puuid/'+'p'*40)
    def test_rejects_wrong_identity_invalid_icon_and_route(self):
        for value in ({'puuid':'q'*40,'profileIconId':1}, {'profileIconId':True}, {'profileIconId':-1}, {}):
            with self.subTest(value=value):
                with self.assertRaises(RiotAPIError): RiotAPI(key='x',opener=lambda *_a, **_k: Response(value)).summoner_by_puuid('p'*40,'BR1')
        with self.assertRaises(RiotAPIError): RiotAPI(key='x').summoner_by_puuid('p'*40,'bad')
    def test_unavailable_and_optional_level(self):
        def offline(req,timeout): raise HTTPError(req.full_url,403,'forbidden',{},None)
        with self.assertRaises(RiotAPIError) as error: RiotAPI(key='x',opener=offline).summoner_by_puuid('p'*40,'BR1')
        self.assertEqual(error.exception.category,'forbidden')
        result=RiotAPI(key='x',opener=lambda *_a, **_k: Response({'profileIconId':1})).summoner_by_puuid('p'*40,'BR1')
        self.assertIsNone(result['summoner_level'])

if __name__=='__main__': unittest.main()
