import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime,timedelta,timezone
from unittest.mock import MagicMock
from dashboard_history import _evolution,DashboardHistory
from history_store import HistoryStore
from server import CoachApp

def row(index,queue=420,result='win',profile='a'):
    return {'profile_id':profile,'match_id':f'BR1_{index}','created_at':(datetime(2026,1,1,tzinfo=timezone.utc)+timedelta(days=index)).isoformat(),
            'queue_id':queue,'completed':True,'result':result,'kills':4,'deaths':2,'assists':6}

class EvolutionTests(unittest.TestCase):
    def test_periods_comparison_and_kda(self):
        rows=[row(i,result='win' if i>=50 else 'loss') for i in range(100)]
        for period in (10,20,50):
            data=_evolution(reversed(rows),'a','all',period)
            self.assertEqual(data['current']['count'],period);self.assertEqual(data['current']['wins'],period)
            self.assertEqual(data['current']['kda'],5);self.assertEqual(data['previous']['count'],period)
            self.assertEqual(len(data['trend']),period)
        self.assertEqual(_evolution(rows,'a','all',50)['previous']['wins'],0)
    def test_dates_queues_and_incomplete(self):
        rows=[row(1,420,'win'),row(2,440,'loss'),row(3,450,'win'),row(4,430,'loss'),row(5,490,'win'),row(6,999,'win'),row(7,420,'win','b'),{**row(8),'created_at':'invalid'}]
        self.assertEqual(_evolution(rows,'a','solo',10)['current']['count'],1)
        self.assertEqual(_evolution(rows,'a','flex',10)['current']['count'],1)
        self.assertEqual(_evolution(rows,'a','aram',10)['current']['count'],1)
        self.assertEqual(_evolution(rows,'a','normal',10)['current']['count'],2)
        data=_evolution(rows,'a','all',10);self.assertEqual(data['undated_excluded'],1);self.assertIsNone(data['previous'])
        self.assertEqual([x['result'] for x in data['results']],['win','loss','win','loss','win','win'])
        missing=_evolution([{**row(1),'kills':None}],'a','all',10);self.assertFalse(missing['current']['kda_available'])
        zero=_evolution([{**row(1),'deaths':0}],'a','all',10);self.assertTrue(zero['current']['kda_available']);self.assertIsNone(zero['current']['kda'])
    def test_streak_and_empty(self):
        rows=[row(i,result=value) for i,value in enumerate(['win','win','win','loss','loss','win'])]
        data=_evolution(rows,'a','all',10);self.assertEqual(data['streak'],{'result':'win','count':1});self.assertEqual(data['longest'],{'result':'win','count':3})
        self.assertEqual(_evolution([],'a','all',10)['current']['count'],0)
    def test_cache_reloads_after_insert(self):
        with tempfile.TemporaryDirectory() as directory:
            store=HistoryStore(directory,MagicMock());store._initialize_official();service=DashboardHistory(store)
            self.assertEqual(service.evolution('a','all',10)['current']['count'],0)
            value=row(1)
            with closing(sqlite3.connect(store.path)) as con:
                con.execute('INSERT INTO official_matches VALUES(?,?,?,?,?)',('a',value['match_id'],'RIFT',value['created_at'],json.dumps(value)));con.commit()
            self.assertEqual(service.evolution('a','all',10)['current']['count'],1)
            with self.assertRaises(ValueError):service.evolution('a','all',99)
    def test_selected_profile_local_only(self):
        with tempfile.TemporaryDirectory() as directory:
            app=CoachApp(directory,no_voice=True,no_notifications=True,no_overlay=True)
            try:
                profile=app.player_profiles.account_action('create',{'riot_id':'Teste#BR1','region':'BR1'},'p'*40)['profiles'][0]
                value={**row(1),'profile_id':profile['id']}
                app.history_store.add_official(profile['id'],value['match_id'],value)
                result=app.dashboard_evolution_status('solo',10)
                self.assertEqual(result['profile_id'],profile['id']);self.assertEqual(result['current']['count'],1)
                self.assertFalse(app.history_backfill.running)
            finally:app.close()

if __name__=='__main__':unittest.main()
