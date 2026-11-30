"""First access uses temporary storage, fake LCU and the existing account flow."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from server import CoachApp
from league_client import LeagueClient, LeagueClientError
import test_server as server_tests


class WelcomeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.app=CoachApp(self.temp.name,no_voice=True,no_notifications=True,no_overlay=True)
    def tearDown(self):
        self.app.close();self.temp.cleanup()
    def client(self,region='BR1'):
        self.app.preparation.client.current_account=Mock(return_value={'gameName':' PAI DA ANNIE ','tagLine':' PAI ','puuid':'a'*40,'summonerId':123})
        self.app.preparation.client.current_region=Mock(return_value=region)

    def test_closed_is_quiet_and_does_not_create_account(self):
        self.app.preparation.client.current_account=Mock(side_effect=LeagueClientError('closed'))
        for _ in range(3):self.assertEqual(self.app.lcu_current_account(),{'ok':True,'connected':False})
        self.assertEqual(self.app.account_status()['profiles'],[])

    def test_detected_identity_is_trimmed_and_never_saved_by_get(self):
        self.client();found=self.app.lcu_current_account()
        self.assertTrue(found['connected']);self.assertEqual(found['game_name'],'PAI DA ANNIE');self.assertEqual(found['tag_line'],'PAI')
        self.assertEqual(found['region'],'BR1');self.assertEqual(found['summoner_id'],123)
        self.assertEqual(found['puuid'],'a'*40);self.assertTrue(found['confirmation_token'])
        self.assertEqual(self.app.account_status()['profiles'],[])

    def test_unknown_region_remains_unknown_and_incomplete_login_is_disconnected(self):
        self.client(None);self.assertIsNone(self.app.lcu_current_account()['region'])
        self.app.preparation.client.current_account.return_value={'displayName':'Não é Riot ID'}
        self.assertFalse(self.app.lcu_current_account()['connected'])

    def test_region_maps_are_normalized_without_language_guessing(self):
        client=LeagueClient()
        for raw,expected in [(' br ','BR1'),('NA','NA1'),('euw','EUW1'),('PH','PH2'),('unknown',None)]:
            with patch.object(client,'_request',return_value={'region':raw}):self.assertEqual(client.current_region(),expected)

    def test_fresh_launch_is_live_but_explicit_demo_and_existing_accounts_are_preserved(self):
        self.app.prepare_first_access();self.assertEqual(self.app.settings['mode'],'live')
        self.app.configure({'mode':'demo'});before=(Path(self.temp.name)/'settings.json').read_bytes()
        self.app.prepare_first_access();self.assertEqual(self.app.settings['mode'],'demo');self.assertEqual((Path(self.temp.name)/'settings.json').read_bytes(),before)

    def test_automatic_save_uses_trusted_puuid_and_starts_initial_sync(self):
        self.app.configure({'mode':'live'});self.client();found=self.app.lcu_current_account()
        with patch.object(self.app.lcu_history,'request_refresh') as wake,patch.object(self.app.riot_api,'status',return_value={'configured':True}),patch.object(self.app,'start_official_sync') as sync:
            result=self.app.welcome_account({'riot_id':found['riot_id'],'region':found['region'],'confirmation_token':found['confirmation_token']})
        self.assertEqual(result['selected_id'],result['main_id']);self.assertEqual(len(result['profiles']),1)
        self.assertTrue(result['profiles'][0]['has_puuid']);wake.assert_called_once();sync.assert_called_once_with({'profile_id':result['main_id']})

    def test_existing_main_is_never_replaced_even_by_stale_welcome_request(self):
        self.app.account_action({'action':'create','riot_id':'Existente#BR','region':'BR1'})
        before=copy.deepcopy(self.app.player_profiles.accounts());saved=(Path(self.temp.name)/'riot-profiles.json').read_bytes()
        result=self.app.welcome_account({'riot_id':'Outra#TAG','region':'NA1','puuid':'x'*40})
        self.assertTrue(result['already_configured']);self.assertEqual(self.app.player_profiles.accounts(),before)
        self.assertEqual((Path(self.temp.name)/'riot-profiles.json').read_bytes(),saved)

    def test_manual_create_is_atomic_and_demo_does_not_create_real_account(self):
        with self.assertRaises(ValueError):self.app.welcome_account({'riot_id':'Manual#TAG','region':'BR1'})
        self.app.configure({'mode':'live'})
        result=self.app.welcome_account({'riot_id':' Manual # TAG ','region':'BR1','puuid':'x'*40})
        self.assertEqual(result['profiles'][0]['riot_id'],'Manual#TAG');self.assertFalse(result['profiles'][0]['has_puuid'])
        stored=json.loads((Path(self.temp.name)/'riot-profiles.json').read_text(encoding='utf-8'))
        self.assertEqual(stored['main_id'],result['main_id'])

    def test_private_endpoints_require_token_origin_and_host(self):
        fixture=server_tests.ServerTests();fixture.setUp()
        try:
            fixture.app.preparation.client.current_account=Mock(side_effect=LeagueClientError('closed'))
            self.assertEqual(fixture.request('/api/lcu/current-account',token=False)[0],401)
            self.assertEqual(fixture.request('/api/lcu/current-account',extra={'Origin':'https://invalid.example'})[0],403)
            status,_,data=fixture.request('/api/lcu/current-account');self.assertEqual(status,200);self.assertFalse(data['connected'])
            self.assertEqual(fixture.request('/api/welcome/account','POST',{},token=False)[0],401)
        finally:fixture.tearDown()


if __name__=='__main__':unittest.main()
