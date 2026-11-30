"""Dados e serviços simulados, sem acesso ao perfil real ou à rede."""
import copy
import sqlite3
import threading
import unittest
from unittest.mock import patch
from champion_assets import ChampionAssets, ChampionAssetsError
from item_assets import ItemAssets
from league_client import LeagueClientError
from history_store import HistoryStore
from local_history import parse_page
from lcu_history_sync import LcuHistorySync

PUUID='a'*30
def game(gid):
    return {'gameId':gid,'gameCreation':1760000000000,'gameDuration':1800,'queueId':420,
            'participantIdentities':[{'participantId':1,'player':{'puuid':PUUID}}],
            'participants':[{'participantId':1,'championId':1,'stats':{'win':True,'kills':3,'deaths':2,'assists':5,
                             'item0':1001,'item1':0,'item2':True,'goldEarned':12000,'visionScore':22}}]}
def page(rows): return {'games':{'games':rows}}

class HistoryVisualTests(unittest.TestCase):
    def test_only_valid_items_and_details_from_own_participant(self):
        row=parse_page(page([game(1)]),PUUID,'profile','BR1',[{'id':1,'name':'Annie'}])[0]
        self.assertEqual(row['item_slots'],[1001,0,None,None,None,None])
        self.assertEqual((row['gold'],row['vision']),(12000,22))
        self.assertIsNone(row['damage'])

    def test_merge_only_missing_fields_and_keeps_profiles_isolated(self):
        uri='file:history_visual_test?mode=memory&cache=shared'; anchor=sqlite3.connect(uri,uri=True)
        self.addCleanup(anchor.close)
        store=HistoryStore.__new__(HistoryStore);store._connect=lambda:sqlite3.connect(uri,uri=True)
        summary={'profile_id':'a','match_id':'BR1_1','created_at':'2026-01-01T00:00:00+00:00',
                 'item_slots':[1001,None,None,None,None,None],'gold':50}
        store.add_official('a','BR1_1',summary)
        update={'profile_id':'a','match_id':'BR1_1','item_slots':[2000,3000,None,None,None,None],'gold':999,'vision':10}
        self.assertTrue(store.merge_local_details('a','BR1_1',update))
        result=store.official_matches('a')[0]
        self.assertEqual(result['item_slots'],[1001,3000,None,None,None,None]);self.assertEqual(result['gold'],50)
        self.assertEqual(result['vision'],10);self.assertFalse(store.merge_local_details('a','BR1_1',update))
        self.assertFalse(store.merge_local_details('b','BR1_1',{**update,'profile_id':'b'}))

    def test_cached_icons_never_request_network_or_client(self):
        champions=ChampionAssets('.',fetcher=lambda *args: (_ for _ in ()).throw(AssertionError('rede')))
        items=ItemAssets('.',client=object())
        champions._read=lambda *args: None;items._read_cache=lambda *args: None
        with patch('urllib.request.urlopen',side_effect=AssertionError('rede')):
            with self.assertRaises(ChampionAssetsError): champions.cached_icon(1)
            with self.assertRaises(LeagueClientError): items.cached_icon(1001)
            self.assertFalse(champions._pending);self.assertFalse(items._pending)
            champions._icons[1]=b'fixture';items._icons[1001]=b'fixture'
            self.assertEqual(champions.cached_icon(1)[0],b'fixture')
            self.assertEqual(items.cached_icon(1001)[0],b'fixture')

    def test_history_icon_routes_are_cache_only(self):
        from server import Handler
        class Cached:
            def __init__(self): self.calls=[]
            def cached_icon(self,*args): self.calls.append(args); return b'fake-png','image/png'
        class App:
            champion_assets=Cached();item_assets=Cached()
        class Server: app=App()
        handler=Handler.__new__(Handler); handler.server=Server()
        handler._authorized=lambda api: True
        output=[]; handler._write=lambda *args: output.append(args)
        handler.path='/assets/game/history-champion/1.png';handler.do_GET()
        handler.path='/assets/game/history-item/16.21/1001.png';handler.do_GET()
        self.assertEqual(handler.server.app.champion_assets.calls,[(1,)])
        self.assertEqual(handler.server.app.item_assets.calls,[(1001,'16.21')])
        self.assertTrue(all(row[0]==200 for row in output))

    def test_progress_complete_pause_and_repeated_page(self):
        class Client:
            phase='Lobby'; repeat=False
            def player_phase(self): return self.phase
            def current_account(self): return {'puuid':PUUID}
            def current_region(self): return 'BR1'
            def match_history_page(self,puuid,start):
                if self.repeat: return page([game(i) for i in range(1,21)])
                return page([game(i) for i in range(1,21)]) if start==0 else page([game(21),game(22)])
        client=Client();saved={}
        def commit(profile,rows):
            before=len(saved)
            for row in rows:saved.setdefault(row['match_id'],row)
            return len(saved)-before
        worker=LcuHistorySync(client,lambda a,r:{'id':'a','puuid':PUUID},commit,lambda:[{'id':1,'name':'Annie'}],lambda:True,threading.Event())
        self.assertTrue(worker.step());self.assertEqual(worker.status()['state'],'syncing');self.assertFalse(worker.status()['complete'])
        self.assertTrue(worker.step());self.assertEqual(worker.status()['state'],'complete');self.assertTrue(worker.status()['complete']);self.assertEqual(len(saved),22)
        client.phase='ChampSelect';self.assertFalse(worker.step());self.assertEqual(worker.status()['state'],'paused')
        client.phase='Lobby';client.repeat=True;worker.step();worker.step()
        self.assertEqual(worker.status()['state'],'limited');self.assertFalse(worker.status()['complete']);self.assertEqual(len(saved),22)

if __name__=='__main__':unittest.main()
