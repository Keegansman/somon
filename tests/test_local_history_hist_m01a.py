"""Fixtures sintéticas; nunca toca contas ou histórico do usuário."""
import copy
import threading
import unittest
from datetime import datetime, timezone
from league_client import LeagueClient, LeagueClientError, _history_path_allowed
from local_history import parse_page, season_for, filter_history
from lcu_history_sync import LcuHistorySync

PUUID='a'*30
PROFILE='profile-test'

def game(gid):
    return {'gameId':gid,'gameCreation':1760000000000,'gameDuration':1800,'queueId':420,
            'participantIdentities':[{'participantId':1,'player':{'puuid':PUUID}}],
            'participants':[{'participantId':1,'championId':1,'stats':{'win':True,'kills':3,'deaths':2,'assists':5}}]}

def page(games): return {'games':{'games':games}}


class LocalHistoryTests(unittest.TestCase):
    def test_pages_are_bounded_and_exact(self):
        base='/lol-match-history/v1/products/lol/'+PUUID+'/matches?begIndex='
        self.assertTrue(_history_path_allowed(base+'20&endIndex=39'))
        for part in ('20&endIndex=40','-1&endIndex=19','0&endIndex=100','10001&endIndex=10020'):
            self.assertFalse(_history_path_allowed(base+part))
        c=LeagueClient(); calls=[]; c._request=lambda method,path: calls.append(path)
        c.match_history_page(PUUID,20); self.assertTrue(calls[0].endswith('begIndex=20&endIndex=39'))
        with self.assertRaises(LeagueClientError): c.match_history_page(PUUID,True)
        c._request=lambda method,path: {'region':'BR','locale':'pt_BR'}
        self.assertEqual(c.current_region(),'BR1')
        c._request=lambda method,path: {'locale':'pt_BR'}
        self.assertIsNone(c.current_region())

    def test_own_identity_duplicates_and_invalid_rows(self):
        rows=parse_page(page([game(11),game(11),game(12)]),PUUID,PROFILE,'BR1',[{'id':1,'name':'Annie'}])
        self.assertEqual([r['match_id'] for r in rows],['BR1_11','BR1_12'])
        self.assertEqual(rows[0]['champion'],'Annie')
        self.assertEqual(parse_page(page([game(11)]),'z'*30,PROFILE,'BR1',[]),[])
        self.assertNotIn(PUUID,repr(rows))
        bad=game(13); bad['participants'][0]['stats']['kills']=None
        self.assertIsNone(parse_page(page([bad]),PUUID,PROFILE,'BR1',[])[0]['kills'])

    def test_seasons_require_region_and_unknown_boundaries(self):
        self.assertEqual(season_for('2026-08-05T15:00:00+00:00','BR1'),'2026.3')
        self.assertIsNone(season_for('2026-07-29T15:00:00+00:00','BR1'))
        self.assertIsNone(season_for('2026-08-05T15:00:00+00:00','EUW1'))
        self.assertIsNone(season_for('2028-08-05T15:00:00+00:00','BR1'))

    def test_filters_and_metrics_use_actual_rows(self):
        rows=parse_page(page([game(i) for i in range(1,21)]),PUUID,PROFILE,'BR1',[{'id':1,'name':'Annie'}])
        rows[0]['result']='loss'; rows[1]['kills']=None
        result=filter_history(rows,'BR1','20',year='2025',mode='RIFT',champion='Annie')
        self.assertEqual((result['count'],result['wins'],result['losses']),(20,19,1))
        self.assertEqual(result['kda_matches'],19)
        self.assertEqual(filter_history(rows,'BR1','all',champion='Outro')['count'],0)
        self.assertEqual(filter_history(rows,'BR1','100',season='unknown')['count'],0)

    def test_worker_paginates_deduplicates_and_pauses(self):
        class Client:
            phase='Lobby'; account={'puuid':PUUID}; starts=[]
            def player_phase(self): return self.phase
            def current_account(self): return self.account
            def current_region(self): return 'BR1'
            def match_history_page(self,puuid,start): self.starts.append(start); return page([game(i+start+1) for i in range(20)])
        client=Client(); stored={}
        def commit(profile,rows):
            before=len(stored)
            for row in rows: stored.setdefault((profile['id'],row['match_id']),row)
            return len(stored)-before
        worker=LcuHistorySync(client,lambda a,r:{'id':PROFILE,'puuid':PUUID},commit,lambda:[{'id':1,'name':'Annie'}],lambda:True,threading.Event())
        self.assertTrue(worker.step()); self.assertTrue(worker.step()); self.assertEqual(client.starts,[0,20]); self.assertEqual(len(stored),40)
        worker.cursor=0; self.assertTrue(worker.step()); self.assertEqual(len(stored),40)
        client.phase='ChampSelect'; self.assertFalse(worker.step()); self.assertEqual(len(client.starts),3)
        client.phase='InProgress'; self.assertFalse(worker.step()); self.assertEqual(len(stored),40)

    def test_worker_rejects_account_change_and_offline(self):
        class Client:
            n=0
            def player_phase(self): return 'Lobby'
            def current_account(self):
                self.n+=1
                return {'puuid':PUUID if self.n<3 else 'z'*30}
            def current_region(self): return 'BR1'
            def match_history_page(self,puuid,start): return page([game(1)])
        stored=[]; client=Client()
        worker=LcuHistorySync(client,lambda a,r:{'id':PROFILE,'puuid':PUUID},lambda p,r:stored.extend(r),lambda:[],lambda:True,threading.Event())
        self.assertFalse(worker.step()); self.assertEqual(stored,[])
        client.player_phase=lambda: (_ for _ in ()).throw(OSError('offline'))
        self.assertFalse(worker.step()); self.assertEqual(stored,[])

    def test_connected_account_profile_isolated_and_reused(self):
        from server import CoachApp
        from player_profiles import PlayerProfiles
        class MemoryStore:
            def __init__(self): self.files={}
            def read(self, name, default): return copy.deepcopy(self.files.get(name, default))
            def write(self, name, value): self.files[name]=copy.deepcopy(value); return True
        app=CoachApp.__new__(CoachApp); app.lock=threading.RLock(); app.player_profiles=PlayerProfiles(store=MemoryStore())
        first={'puuid':PUUID,'gameName':'TesteUm','tagLine':'BR1'}
        second={'puuid':'b'*30,'gameName':'TesteDois','tagLine':'BR1'}
        a=app._lcu_resolve_profile(first,'BR1'); b=app._lcu_resolve_profile(second,'BR1')
        self.assertNotEqual(a['id'],b['id']); self.assertEqual(app.player_profiles.accounts()['selected_id'],b['id'])
        again=app._lcu_resolve_profile(first,'BR1'); self.assertEqual(again['id'],a['id'])
        self.assertEqual(len(app.player_profiles.accounts()['profiles']),2)
        self.assertEqual(app.player_profiles.accounts()['selected_id'],a['id'])

    def test_existing_canonical_name_is_linked_without_duplicate(self):
        from server import CoachApp
        from player_profiles import PlayerProfiles
        class MemoryStore:
            def __init__(self): self.files={}
            def read(self,name,default): return copy.deepcopy(self.files.get(name,default))
            def write(self,name,value): self.files[name]=copy.deepcopy(value); return True
        app=CoachApp.__new__(CoachApp); app.lock=threading.RLock(); app.player_profiles=PlayerProfiles(store=MemoryStore())
        app.player_profiles.account_action('create',{'riot_id':'TesteUm#BR1','region':'BR1'})
        found=app._lcu_resolve_profile({'puuid':PUUID,'gameName':'TesteUm ','tagLine':' BR1'},'BR1')
        self.assertEqual(found['id'],app.player_profiles.accounts()['profiles'][0]['id'])
        self.assertEqual(found['puuid'],PUUID)
        self.assertEqual(len(app.player_profiles.accounts()['profiles']),1)

    def test_sqlite_dedup_is_separated_by_profile(self):
        import sqlite3
        from history_store import HistoryStore
        uri='file:hist_m01a_fixture?mode=memory&cache=shared'
        anchor=sqlite3.connect(uri, uri=True)
        self.addCleanup(anchor.close)
        store=HistoryStore.__new__(HistoryStore)
        store._connect=lambda: sqlite3.connect(uri, uri=True)
        summary={'created_at':'2026-08-05T15:00:00+00:00','game_mode':'RIFT','profile_id':'a','match_id':'BR1_123'}
        self.assertTrue(store.add_official('a','BR1_123',summary))
        self.assertFalse(store.add_official('a','BR1_123',summary))
        other={**summary,'profile_id':'b'}
        self.assertTrue(store.add_official('b','BR1_123',other))
        self.assertEqual(len(store.official_matches('a',all_rows=True)),1)
        self.assertEqual(store.official_matches('b',all_rows=True)[0]['profile_id'],'b')

    def test_worker_to_selected_profile_history_end_to_end_in_memory(self):
        import sqlite3
        from server import CoachApp
        from player_profiles import PlayerProfiles
        from history_store import HistoryStore
        class MemoryStore:
            def __init__(self): self.files={}
            def read(self,name,default): return copy.deepcopy(self.files.get(name,default))
            def write(self,name,value): self.files[name]=copy.deepcopy(value); return True
        class Client:
            def player_phase(self): return 'Lobby'
            def current_account(self): return {'puuid':PUUID,'gameName':'TesteUm','tagLine':'BR1'}
            def current_region(self): return 'BR1'
            def match_history_page(self, puuid, start): return page([game(1),game(2)])
        uri='file:hist_m01a_integration?mode=memory&cache=shared'; anchor=sqlite3.connect(uri,uri=True)
        self.addCleanup(anchor.close)
        app=CoachApp.__new__(CoachApp);app.lock=threading.RLock();app.stop_event=threading.Event()
        app.settings={'mode':'live','paused':False};app._official_sync={'running':False,'message':'Sincronização não iniciada.'}
        app.player_profiles=PlayerProfiles(store=MemoryStore())
        app.history_store=HistoryStore.__new__(HistoryStore);app.history_store._connect=lambda:sqlite3.connect(uri,uri=True)
        app.history_store.cached_teammates=lambda *args:{}  # This fixture exercises summaries only.
        app.lcu_history=LcuHistorySync(Client(),app._lcu_resolve_profile,app._lcu_commit,lambda:[{'id':1,'name':'Annie'}],lambda:True,app.stop_event)
        self.assertTrue(app.lcu_history.step());self.assertTrue(app.lcu_history.step())
        state=app.official_status()
        self.assertEqual(len(state['matches']),2)
        self.assertEqual(state['matches'][0]['source'],'lcu')
        self.assertTrue(all(row['profile_id']==state['profile_id'] for row in state['matches']))
        self.assertNotIn(PUUID,repr(state))

if __name__=='__main__': unittest.main()
