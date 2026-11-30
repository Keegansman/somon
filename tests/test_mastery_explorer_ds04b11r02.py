import json
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from unittest.mock import MagicMock
from dashboard_history import DashboardHistory
from history_store import HistoryStore
from mastery_cache import MasteryCache
from riot_api import RiotAPI
from tests.test_riot_api import Response
from server import CoachApp

P='p'*40
PROFILE={'id':'a','puuid':P,'region':'BR1','riot_id':'Teste#BR1'}

class ExplorerTests(unittest.TestCase):
    def test_server_uses_selected_profile_and_official_catalog(self):
        with tempfile.TemporaryDirectory() as directory:
            app=CoachApp(directory,no_voice=True,no_notifications=True,no_overlay=True)
            try:
                profile=app.player_profiles.account_action('create',{'riot_id':'Teste#BR1','region':'BR1'},P)['profiles'][0]
                app.mastery_cache.get=MagicMock(return_value={'state':'ready','entries':[],'complete':True})
                status=app.mastery_status(full=True);self.assertEqual(status['profile_id'],profile['id'])
                self.assertTrue(app.mastery_cache.get.call_args.kwargs['full'])
                app.champion_assets.status=MagicMock(return_value={'champions':[{'id':1,'name':'Ahri','key':'Ahri'}]})
                app.history_store.add_official(profile['id'],'BR1_1',{'profile_id':profile['id'],'champion':'Ahri','completed':True,'result':'win','kills':4,'deaths':2,'assists':6})
                stats=app.mastery_history(1);self.assertEqual((stats['profile_id'],stats['count'],stats['wins'],stats['kda']),(profile['id'],1,1,5))
                self.assertFalse(app.mastery_history(99)['available'])
            finally:app.close()
    def test_all_endpoint_and_legacy_cache(self):
        urls=[]
        def opener(request,timeout):
            urls.append(request.full_url)
            return Response([{'championId':i+1,'championLevel':i,'championPoints':100*i} for i in range(180)])
        api=RiotAPI(key='synthetic',opener=opener)
        rows=api.champion_mastery(P,'BR1',all_champions=True)
        self.assertEqual(len(rows),180);self.assertNotIn('/top?',urls[0]);self.assertEqual(rows[0]['champion_id'],180)
        with tempfile.TemporaryDirectory() as directory:
            fake=MagicMock();fake.status.return_value={'configured':True};fake.champion_mastery.return_value=rows
            cache=MasteryCache(directory,fake,lambda *_:False);key=cache.key(P,'BR1')
            cache.write(key,{'entries':rows[:3],'updated':time.time()})
            fake.champion_mastery.side_effect=OSError('offline')
            cache.get(PROFILE,full=True)
            for _ in range(100):
                if not cache.running:break
                time.sleep(.01)
            result=cache.get(PROFILE,full=True);self.assertEqual(len(result['entries']),3);self.assertFalse(result['complete'])
            cache.retry.clear();fake.champion_mastery.side_effect=None;cache.get(PROFILE,full=True)
            for _ in range(100):
                if not cache.running:break
                time.sleep(.01)
            fake.status.return_value={'configured':False};result=cache.get(PROFILE,full=True)
            self.assertTrue(result['complete']);self.assertEqual(len(result['entries']),180);cache.close()
    def test_local_stats_all_rows_and_other_profile(self):
        with tempfile.TemporaryDirectory() as directory:
            store=HistoryStore(directory,MagicMock());store._initialize_official()
            rows=[]
            for i in range(620):
                data={'profile_id':'a','champion':'Kha\'Zix','completed':True,'result':'win' if i%2 else 'loss','kills':4,'deaths':2,'assists':6}
                rows.append(('a',f'BR1_{i}','RIFT','2026-01-01',json.dumps(data)))
            rows.append(('b','BR1_9999','RIFT','2026-01-01',json.dumps({**data,'profile_id':'b'})))
            with closing(sqlite3.connect(store.path)) as con:
                con.executemany('INSERT INTO official_matches VALUES(?,?,?,?,?)',rows);con.commit()
            stats=DashboardHistory(store).champion('a',"Kha'Zix")
            self.assertEqual((stats['count'],stats['wins'],stats['losses'],stats['kda']),(620,310,310,5))
            self.assertEqual(DashboardHistory(store).champion('b',"Kha'Zix")['count'],1)

if __name__=='__main__':unittest.main()
