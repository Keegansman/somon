import tempfile
import threading
import time
import unittest
from unittest.mock import MagicMock

from history_store import HistoryStore
from match_details import MatchDetails, extract_details, extract_scoreboard, identity_key
from riot_api import RiotAPIError

PUUID = 'p' * 40
PROFILE = {'id':'profile-a', 'puuid':PUUID, 'region':'BR1'}

def match():
    players = []
    for i in range(10):
        players.append({'puuid':PUUID if i == 2 else str(i)*40,'teamId':100 if i < 5 else 200,
            'riotIdGameName':f'Teste{i}', 'riotIdTagline':'BR1', 'championName':'Ahri', 'championId':103,
            'win':i < 5, 'kills':i, 'deaths':1, 'assists':2, 'item0':1001, 'item1':0, 'item6':3340,
            'summoner1Id':4, 'summoner2Id':12, 'totalDamageDealtToChampions':1000+i,
            'goldEarned':8000, 'totalMinionsKilled':100, 'neutralMinionsKilled':3, 'visionScore':9,
            'perks':{'styles':[{'description':'primaryStyle','selections':[{'perk':8005}]}]}})
    return {'metadata':{'matchId':'BR1_1'},'info':{'participants':players}}

class ScoreboardTests(unittest.TestCase):
    def test_ten_players_teams_identity_and_fields(self):
        board = extract_scoreboard(match(),PUUID,'BR1_1')['participants']
        self.assertEqual(len(board),10)
        self.assertEqual([sum(p['team']==team for p in board) for team in (100,200)],[5,5])
        self.assertEqual([p['name'] for p in board if p['selected']],['Teste2#BR1'])
        self.assertEqual(board[0]['item_slots'][:2],[1001,0])
        self.assertEqual((board[0]['trinket'],board[0]['spells'],board[0]['rune']),(3340,[4,12],8005))
        self.assertNotIn('puuid',str(board).lower())

    def test_incomplete_hidden_and_mismatch(self):
        data = match(); del data['info']['participants'][0]['riotIdTagline']
        del data['info']['participants'][0]['totalMinionsKilled']
        data['info']['participants'].pop()
        board = extract_scoreboard(data,PUUID,'BR1_1')['participants']
        self.assertEqual(len(board),9); self.assertIsNone(board[0]['name']); self.assertIsNone(board[0]['lane_cs'])
        with self.assertRaises(ValueError): extract_scoreboard(data,PUUID,'BR1_2')
        data['info']['participants'][2]['teamId'] = None
        with self.assertRaises(ValueError): extract_scoreboard(data,PUUID,'BR1_1')

    def test_upgrade_cache_offline_and_preserve_summary(self):
        with tempfile.TemporaryDirectory() as directory:
            store=HistoryStore(directory,MagicMock()); summary={'profile_id':'profile-a','match_id':'BR1_1','created_at':'2026-01-01'}
            store.add_official('profile-a','BR1_1',summary)
            key=identity_key(PROFILE); store.add_official_details('profile-a','BR1_1',key,extract_details(match(),PUUID,'BR1_1'))
            api=MagicMock(); api.status.return_value={'configured':True}; api.match.return_value=match()
            service=MatchDetails(store,api,lambda p:True,lambda p,m,k,d:store.add_official_details(p['id'],m,k,d),threading.Event())
            service.start(PROFILE,['BR1_1'],True)
            for _ in range(100):
                if not service.running: break
                time.sleep(.01)
            self.assertEqual(len(service.status(PROFILE,['BR1_1'])['details']['BR1_1']['scoreboard']['participants']),10)
            self.assertEqual(store.official_matches('profile-a'),[summary])
            api.status.return_value={'configured':False}; self.assertEqual(service.start(PROFILE,['BR1_1'],True)['state'],'ready')
            self.assertEqual(api.match.call_count,1)
            self.assertEqual(store.official_details('profile-b',key,['BR1_1']),{})

    def test_delayed_response_not_committed_after_switch(self):
        entered=threading.Event(); release=threading.Event(); active=[True]; committed=[]
        store=MagicMock(); store.official_matches.return_value=[{'match_id':'BR1_1'}]; store.official_details.return_value={}
        api=MagicMock(); api.status.return_value={'configured':True}
        def request(*args): entered.set(); release.wait(2); return match()
        api.match.side_effect=request
        service=MatchDetails(store,api,lambda p:active[0],lambda *args:committed.append(args),threading.Event())
        service.start(PROFILE,['BR1_1'],True); self.assertTrue(entered.wait(1)); active[0]=False; release.set()
        for _ in range(100):
            if not service.running: break
            time.sleep(.01)
        self.assertEqual(committed,[])

if __name__ == '__main__': unittest.main()
