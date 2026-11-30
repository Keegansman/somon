import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from server import CoachApp

class DashboardHistoryContractTests(unittest.TestCase):
    def test_selected_profile_cached_history_and_missing_table(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict('os.environ', {'RIOT_API_KEY': ''}):
            app=CoachApp(directory,no_voice=True,no_notifications=True,no_overlay=True)
            try:
                first=app.player_profiles.account_action('create',{'riot_id':'Alpha#BR1','region':'BR1'},'a'*40)['profiles'][0]
                second=app.player_profiles.account_action('create',{'riot_id':'Beta#BR1','region':'BR1'},'b'*40)['profiles'][1]
                self.assertEqual(app.official_status()['matches'],[])
                summary={'match_id':'BR1_1','profile_id':first['id'],'champion':'Ahri','created_at':'2026-10-30T12:00:00+00:00'}
                app.history_store.add_official(first['id'],'BR1_1',summary)
                app.history_store.add_official(second['id'],'BR1_2',{'match_id':'BR1_2','profile_id':second['id'],'created_at':'2026-10-30T13:00:00+00:00'})
                status=app.official_status();self.assertTrue(status['history_available']);self.assertEqual(status['matches'],[{**summary,'season':'2026.3'}])
                app.player_profiles.account_action('select',{'id':second['id']})
                self.assertEqual(app.official_status()['matches'][0]['match_id'],'BR1_2')
                with patch.object(app.history_store,'official_matches',side_effect=sqlite3.OperationalError('database is locked')):
                    status=app.official_status();self.assertFalse(status['history_available']);self.assertEqual(status['matches'],[])
            finally: app.close()

if __name__=='__main__':unittest.main()
