import threading
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from engine import DEFAULT_SETTINGS
from server import CoachApp, ProcessMetrics, validate_settings
from lcu_history_sync import LcuHistorySync
from test_local_history_hist_m01a import game, page, PUUID, PROFILE

class CompleteTests(unittest.TestCase):
    def test_defaults_validation_and_metrics(self):
        self.assertEqual(DEFAULT_SETTINGS['performance_mode'], 'complete')
        for mode in ('complete', 'normal', 'game'):
            self.assertEqual(validate_settings(DEFAULT_SETTINGS, {'performance_mode': mode})['performance_mode'], mode)
        self.assertEqual(validate_settings(DEFAULT_SETTINGS, {'performance_mode': 'normal'})['performance_mode'], 'normal')
        metrics=ProcessMetrics(); metrics._record('complete', 5, 100)
        self.assertEqual(metrics._comparison()['complete']['samples'], 1)

    def test_ollama_requires_consent_and_single_task_and_only_releases_complete(self):
        app=CoachApp.__new__(CoachApp); app.lock=threading.RLock(); app.analysis_lock=threading.Lock()
        app.settings={'mode':'live','performance_mode':'complete'}; app.connection='connected'; app.current_complete=False
        app.history=[{'id':'one','mode':'live','champion':'Ahri'}]; app.demo_summary=None
        with patch('ollama_client.analyze', return_value={'text':'fixture'}) as analyze:
            with self.assertRaises(ValueError): app.analyze('one','test',False)
            self.assertEqual(app.analyze('one','test',True), {'text':'fixture'})
            app.analysis_lock.acquire()
            try:
                with self.assertRaises(ValueError): app.analyze('one','test',True)
            finally: app.analysis_lock.release()
            for mode in ('normal','game'):
                app.settings['performance_mode']=mode
                with self.assertRaises(ValueError): app.analyze('one','test',True)
            self.assertEqual(analyze.call_count,1)
            app.connection='disconnected'
            app.analyze('one','test',True)
            self.assertEqual(analyze.call_count,2)

    def test_history_complete_only_allows_inprogress_and_rechecks_before_commit(self):
        class Client:
            phase='InProgress'; callback=lambda self:None
            def player_phase(self): return self.phase
            def current_account(self): return {'puuid':PUUID}
            def current_region(self): return 'BR1'
            def match_history_page(self,puuid,start): self.callback(); return page([game(1)])
        client=Client(); selected={'complete':True}; commits=[]
        worker=LcuHistorySync(client,lambda a,r:{'id':PROFILE}, lambda p,r:commits.append(r) or len(r),
              lambda:[],lambda:True,threading.Event(),allow_in_game=lambda:selected['complete'])
        self.assertTrue(worker.step()); self.assertEqual(len(commits),1)
        selected['complete']=False; self.assertFalse(worker.step()); self.assertEqual(len(commits),1)
        selected['complete']=True; client.phase='ChampSelect'; self.assertFalse(worker.step())
        client.phase='InProgress'; client.callback=lambda:selected.update(complete=False)
        self.assertFalse(worker.step()); self.assertEqual(len(commits),1)
        client.player_phase=lambda: (_ for _ in ()).throw(OSError('offline'))
        self.assertFalse(worker.step()); self.assertEqual(worker.status()['state'],'waiting')

if __name__=='__main__': unittest.main()
