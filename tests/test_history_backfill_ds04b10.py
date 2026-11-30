import json
import sqlite3
import tempfile
import threading
import time
import unittest
from contextlib import closing
from unittest.mock import MagicMock

from dashboard_history import DashboardHistory
from history_backfill import HistoryBackfill
from history_store import HistoryStore
from riot_api import RiotAPI, RiotAPIError
from tests.test_riot_api import Response
from server import CoachApp

PROFILE={'id':'a','region':'BR1','puuid':'p'*40}

class MemoryStore:
    def __init__(self): self.rows={};self.states={}
    def backfill_status(self,*token): return dict(self.states[token]) if token in self.states else None
    def save_backfill(self,*args): self.states[args[:2]]=dict(args[2])
    def official_known_ids(self,profile,ids): return set(ids)&set(self.rows)
    def add_official(self,profile,match_id,summary):
        if match_id in self.rows: return False
        self.rows[match_id]=summary;return True

class BackfillTests(unittest.TestCase):
    def setUp(self):
        self.store=MemoryStore();self.ids=[f'BR1_{n}' for n in range(700,0,-1)]
        self.api=MagicMock();self.api.status.return_value={'configured':True}
        self.api.match_ids.side_effect=lambda puuid,region,start,count,cancel,end_time:self.ids[start:start+count]
        self.api.match.side_effect=lambda match_id,region,cancel:{'id':match_id}
        self.active=True
        self.worker=HistoryBackfill(self.store,self.api,lambda p:self.active,lambda data,puid,pid:data,lambda:False,threading.Event(),0)
    def wait(self):
        for _ in range(500):
            if not self.worker.running:return
            time.sleep(.01)
        self.fail('recuperação não terminou')
    def test_more_than_500_and_no_duplicates(self):
        self.worker.start(PROFILE);self.wait()
        self.assertEqual(len(self.store.rows),700)
        self.assertEqual(self.worker.status(PROFILE)['state'],'complete')
        self.assertEqual(self.api.match.call_count,700)
        self.worker.start(PROFILE);self.assertEqual(self.api.match.call_count,700)
    def test_resume_after_failure_with_new_matches(self):
        calls=[0]
        def detail(match_id,region,cancel):
            calls[0]+=1
            if calls[0]==125: raise RiotAPIError('offline','synthetic')
            return {'id':match_id}
        self.api.match.side_effect=detail
        self.worker.start(PROFILE);self.wait()
        self.assertEqual(self.worker.status(PROFILE)['state'],'interrupted')
        self.ids[:0]=[f'BR1_{n}' for n in range(850,700,-1)]
        self.api.match.side_effect=lambda match_id,region,cancel:{'id':match_id}
        self.worker=HistoryBackfill(self.store,self.api,lambda p:self.active,lambda data,puid,pid:data,lambda:False,threading.Event(),0)
        self.worker.start(PROFILE);self.wait()
        self.assertEqual(len(self.store.rows),700)
        self.assertTrue(all(f'BR1_{n}' in self.store.rows for n in range(1,701)))
        self.assertEqual(self.worker.status(PROFILE)['state'],'complete')
    def test_rate_limit_and_pause(self):
        self.api.match.side_effect=RiotAPIError('rate_limit','synthetic',120)
        self.worker.start(PROFILE);self.wait()
        status=self.worker.status(PROFILE);self.assertEqual(status['error'],'rate_limit')
        self.assertGreater(status['retry_until'],time.time()+100)
        with self.assertRaises(ValueError):self.worker.start(PROFILE)
    def test_authentication_errors_preserve_cache(self):
        for category in ('invalid_key','forbidden'):
            self.store.states.clear();self.api.match.side_effect=RiotAPIError(category,'synthetic')
            self.worker.start(PROFILE);self.wait()
            self.assertEqual(self.worker.status(PROFILE)['error'],category)
    def test_pause_and_resume_without_duplicate_downloads(self):
        entered=threading.Event();release=threading.Event();calls=[0]
        def delayed(match_id,region,cancel):
            calls[0]+=1
            if calls[0]==5: entered.set();release.wait(2)
            return {'id':match_id}
        self.api.match.side_effect=delayed;self.worker.start(PROFILE);self.assertTrue(entered.wait(1))
        self.worker.pause(PROFILE);release.set();self.wait()
        self.assertEqual(self.worker.status(PROFILE)['state'],'paused')
        self.api.match.side_effect=lambda match_id,region,cancel:{'id':match_id}
        self.worker.start(PROFILE);self.wait()
        self.assertEqual(len(self.store.rows),700);self.assertEqual(self.worker.status(PROFILE)['state'],'complete')
    def test_profile_change_discards_inflight(self):
        entered=threading.Event();release=threading.Event()
        def delay(*args):entered.set();release.wait(2);return {'id':'BR1_700'}
        self.api.match.side_effect=delay;self.worker.start(PROFILE);self.assertTrue(entered.wait(1))
        self.active=False;release.set();self.wait()
        self.assertEqual(self.store.rows,{})

class AggregatesTests(unittest.TestCase):
    def test_all_local_records_and_profile_isolation(self):
        with tempfile.TemporaryDirectory() as directory:
            store=HistoryStore(directory,MagicMock());store._initialize_official()
            rows=[]
            for n in range(620):
                row={'profile_id':'a','match_id':f'BR1_{n}','created_at':'2026-01-01T12:00:00Z','queue_id':420 if n<600 else 450,'completed':True,'result':'win' if n%2 else 'loss','champion':'Ahri','role':'MIDDLE','kills':4,'deaths':2,'assists':6}
                rows.append(('a',row['match_id'],'RIFT',row['created_at'],json.dumps(row)))
            with closing(sqlite3.connect(store.path)) as con:
                con.executemany('INSERT INTO official_matches VALUES(?,?,?,?,?)',rows);con.commit()
            stats=DashboardHistory(store).get('a')
            self.assertEqual(stats['stored_count'],620);self.assertEqual(stats['groups']['all']['count'],620)
            self.assertEqual(stats['groups']['all']['wins'],310);self.assertEqual(stats['groups']['all']['kda'],5)
            self.assertEqual(stats['groups']['solo']['count'],600);self.assertEqual(stats['roles']['MIDDLE'],600)
            self.assertEqual(stats['groups']['all']['queueCounts'],{'Ranqueada Solo/Duo':600,'ARAM':20})
            self.assertEqual(stats['groups']['all']['favorites'][0]['count'],620)
            self.assertEqual(stats['groups']['all']['best'][0]['winRate'],50)
            self.assertLessEqual(len(stats['groups']['all']['sample']),20)
            self.assertEqual(DashboardHistory(store).get('b')['stored_count'],0)

class IntegrationTests(unittest.TestCase):
    def test_match_v5_time_boundary_and_existing_contract(self):
        urls=[]
        def opener(request,timeout):urls.append(request.full_url);return Response([])
        api=RiotAPI(key='synthetic',opener=opener)
        api.match_ids('p'*40,'BR1',start=100,count=100,end_time=1700000000)
        self.assertIn('start=100&count=100&endTime=1700000000',urls[0])
        with self.assertRaises(RiotAPIError):api.match_ids('p'*40,'BR1',end_time=-1)

    def test_explicit_start_and_dashboard_contract(self):
        with tempfile.TemporaryDirectory() as directory:
            app=CoachApp(directory,no_voice=True,no_notifications=True,no_overlay=True)
            try:
                profile=app.player_profiles.account_action('create',{'riot_id':'Teste#BR1','region':'BR1'},'p'*40)['profiles'][0]
                self.assertEqual(app.backfill_status()['state'],'idle')
                self.assertIsNone(app.history_backfill.running)
                fake=MagicMock();fake.status.return_value={'configured':True};fake.match_ids.return_value=[]
                app.history_backfill.api=fake
                app.backfill_action({'profile_id':profile['id'],'action':'start'})
                for _ in range(100):
                    if not app.history_backfill.running:break
                    time.sleep(.01)
                self.assertEqual(app.backfill_status()['state'],'complete')
                self.assertEqual(app.dashboard_history_status()['stored_count'],0)
                with self.assertRaises(ValueError):app.backfill_action({'profile_id':'other','action':'start'})
            finally:app.close()

if __name__=='__main__':unittest.main()
