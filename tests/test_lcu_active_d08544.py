"""D08.5.44: active LCU account uses normalized identity and one atomic activation."""
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from server import CoachApp

class ActiveLcuAccountTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.app=CoachApp(self.tmp.name,no_voice=True,no_notifications=True,no_overlay=True)
        self.profiles=self.app.player_profiles
    def tearDown(self):self.app.close();self.tmp.cleanup()
    def create(self,name,puuid=None):
        before={p['id'] for p in self.profiles.accounts()['profiles']}
        data=self.profiles.account_action('create',{'riot_id':name,'region':'BR1'},puuid)
        return next(p for p in data['profiles'] if p['id'] not in before)
    def test_padded_lcu_creates_clean_active_main_without_repeated_writes(self):
        self.create('Other#TAG','o'*40)
        found=self.app._lcu_resolve_profile({'gameName':' Account Name ','tagLine':' TAG ','puuid':'l'*40},'BR1')
        self.assertEqual(found['riot_id'],'Account Name#TAG')
        data=self.profiles.accounts()
        self.assertEqual((data['selected_id'],data['main_id']),(found['id'],found['id']))
        with patch.object(self.app.store,'write',wraps=self.app.store.write) as write:
            for _ in range(10):self.assertEqual(self.app._lcu_resolve_profile({'gameName':'Account Name ','tagLine':'TAG','puuid':'l'*40},'BR1')['id'],found['id'])
            write.assert_not_called()
        self.assertEqual(len(self.profiles.accounts()['profiles']),2)
    def test_reuses_canonical_profile_preserving_official_puuid_and_history(self):
        saved=self.create('Account Name#TAG','p'*40)
        other=self.create('Other#TAG','o'*40)
        self.profiles.account_action('main',{'id':other['id']})
        self.app.history_store.add_official(saved['id'],'BR1_1',{'match_id':'BR1_1','profile_id':saved['id'],'official_schema':2})
        found=self.app._lcu_resolve_profile({'gameName':'Account Name ','tagLine':' TAG','puuid':'l'*40},'BR1')
        self.assertEqual((found['id'],found['puuid']),(saved['id'],'p'*40))
        self.assertEqual(self.profiles.accounts()['main_id'],saved['id'])
        self.assertEqual(len(self.app.history_store.official_matches(saved['id'])),1)
    def test_old_padded_in_memory_profile_is_normalized_without_new_id(self):
        saved=self.create('Account Name#TAG','p'*40)
        self.profiles._accounts['profiles'][0]['riot_id']='Account Name # TAG'
        found=self.app._lcu_resolve_profile({'riotIdGameName':'Account Name ','riotIdTagLine':' TAG ','puuid':'l'*40},'BR1')
        self.assertEqual((found['id'],found['riot_id'],found['puuid']),(saved['id'],'Account Name#TAG','p'*40))
        self.assertEqual(len(self.profiles.accounts()['profiles']),1)
    def test_bad_client_fields_do_not_change_selected_or_main(self):
        self.create('Other#TAG','o'*40);before=self.profiles.accounts()
        for payload,region in [({'gameName':32,'tagLine':'TAG','puuid':'p'*40},'BR1'),
                ({'gameName':' ','tagLine':'TAG','puuid':'p'*40},'BR1'),
                ({'gameName':'Valid','tagLine':'TAG','puuid':'p'*40},'INVALID'),
                ({'gameName':'Valid','tagLine':'TAG','puuid':'bad'},'BR1')]:
            self.assertIsNone(self.app._lcu_resolve_profile(payload,region))
            self.assertEqual(self.profiles.accounts(),before)
    def test_same_puuid_rename_keeps_profile_id(self):
        saved=self.create('Previous#TAG','p'*40)
        found=self.app._lcu_resolve_profile({'gameName':'Renamed ','tagLine':' NEW ','puuid':'p'*40},'BR1')
        self.assertEqual(found['id'],saved['id'])
        self.assertEqual(found['riot_id'],'Renamed#NEW')
        self.assertEqual(len(self.profiles.accounts()['profiles']),1)
    def test_official_resolution_receives_clean_name_and_refreshes_global_puuid(self):
        found=self.app._lcu_resolve_profile({'gameName':'Account Name ','tagLine':' TAG ','puuid':'l'*40},'BR1')
        self.app.riot_api=MagicMock()
        self.app.riot_api.account_by_riot_id.return_value={'puuid':'g'*40}
        refreshed,updated=self.app._refresh_official_profile(found)
        self.app.riot_api.account_by_riot_id.assert_called_once_with('Account Name#TAG','BR1',self.app.stop_event)
        self.assertTrue(updated)
        self.assertEqual((refreshed['id'],refreshed['puuid']),(found['id'],'g'*40))
        self.app.riot_api.match_ids.assert_not_called()

    def test_activate_failure_does_not_partially_change_memory(self):
        a=self.create('First#TAG');b=self.create('Second#TAG');before=self.profiles.accounts()
        with patch.object(self.app.store,'write',return_value=False):
            with self.assertRaises(OSError):self.profiles.account_action('activate',{'id':b['id']})
        self.assertEqual(self.profiles.accounts(),before)
        with self.assertRaises(ValueError):self.profiles.account_action('activate',{'id':'invalid'})

if __name__=='__main__':unittest.main()
