"""D08.5.43: normalization and startup reconciliation, synthetic identities only."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from player_profiles import PlayerProfiles, _identity
from server import CoachApp, LocalStore
from history_store import HistoryStore

class RiotIdentityNormalizationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=LocalStore(self.tmp.name)
        self.first='a'*32;self.second='b'*32;self.puuid='p'*40
    def tearDown(self): self.tmp.cleanup()
    def seed(self, rows):
        self.raw={'profiles':rows,'main_id':self.second,'selected_id':self.second,'auto_sync':False}
        self.store.write('riot-profiles.json',self.raw)
    def row(self,id,name,puuid=None,region='BR1'):
        return {'id':id,'riot_id':name,'region':region,'puuid':puuid}
    def test_normalization_form_lcu_and_compound_consistency(self):
        self.assertEqual(PlayerProfiles._validate_account('  Conta com espaço # TAG  ','BR1'),('Conta com espaço#TAG','BR1'))
        self.assertEqual(_identity({'riotIdGameName':' Conta com espaço ','riotIdTagLine':' TAG ','riotId':' Conta com espaço # TAG '}),('Conta com espaço','TAG'))
        self.assertEqual(_identity({'riotId':' Conta # TAG '},allow_compound=True),('Conta','TAG'))
        self.assertIsNone(_identity({'riotIdGameName':'Conta','riotIdTagLine':'TAG','riotId':'Outra#TAG'}))
        for value in ('Conta#  ',' #TAG','Conta\n#TAG','Conta#TAG#OTHER'):
            with self.assertRaises(ValueError): PlayerProfiles._validate_account(value,'BR1')
        p=PlayerProfiles(store=self.store)
        saved=p.account_action('create',{'riot_id':' Conta #TAG ','region':'BR1'},self.puuid)['profiles'][0]
        with self.assertRaises(ValueError):p.account_action('create',{'riot_id':'conta# tag','region':'BR1'})
        p.account_action('edit',{'id':saved['id'],'riot_id':'conta # tag','region':'BR1'})
        self.assertEqual(p.accounts()['profiles'][0]['puuid'],self.puuid)
    def test_startup_merges_history_preserves_puuid_main_and_reopen(self):
        self.seed([self.row(self.second,'Conta # TAG','l'*40),self.row(self.first,'Conta#TAG',self.puuid)])
        history=HistoryStore(self.tmp.name,self.store)
        for pid,mid,kills in [(self.first,'BR1_1',10),(self.second,'BR1_2',20),(self.second,'BR1_1',999)]:
            history.add_official(pid,mid,{'match_id':mid,'profile_id':pid,'kills':kills,'official_schema':2})
        app=CoachApp(self.tmp.name,no_voice=True,no_notifications=True,no_overlay=True)
        try:
            accounts=app.player_profiles.accounts()
            self.assertEqual(accounts['profiles'],[self.row(self.first,'Conta#TAG',self.puuid)])
            self.assertEqual((accounts['main_id'],accounts['selected_id']),(self.first,self.first))
            rows=app.history_store.official_matches(self.first,all_rows=True)
            self.assertEqual({r['match_id'] for r in rows},{'BR1_1','BR1_2'})
            self.assertEqual(next(r['kills'] for r in rows if r['match_id']=='BR1_1'),10)
            self.assertTrue(all(r['profile_id']==self.first for r in rows))
            self.assertEqual(len(app.history_store.official_matches(self.second)),2) # originals intact
            backups=list(Path(self.tmp.name).glob('riot-profiles.json.pre-normalization-*.bak'))
            self.assertEqual(len(backups),1)
            self.assertTrue(list(Path(self.tmp.name).glob('history.sqlite3.pre-riot-id-*.bak')))
            self.assertEqual(self.store.read(backups[0].name,{}),self.raw)
        finally: app.close()
        reopened=CoachApp(self.tmp.name,no_voice=True,no_notifications=True,no_overlay=True)
        try:
            self.assertEqual(len(reopened.history_store.official_matches(self.first)),2)
            self.assertEqual(len(list(Path(self.tmp.name).glob('riot-profiles.json.pre-normalization-*.bak'))),1)
            for _ in range(3):
                profile=reopened._lcu_resolve_profile({'gameName':' Conta ','tagLine':' TAG ','puuid':'l'*40},'BR1')
                self.assertEqual(profile['id'],self.first)
                self.assertEqual(profile['puuid'],self.puuid)
            self.assertEqual(len(reopened.player_profiles.accounts()['profiles']),1)
            self.assertEqual(reopened.player_profiles.accounts()['main_id'],self.first)
        finally: reopened.close()
    def test_same_puuid_alias_and_regions_without_shared_puuid(self):
        self.seed([self.row(self.first,'Old#TAG',self.puuid),self.row(self.second,'New#TAG',self.puuid)])
        p=PlayerProfiles(store=self.store);p.reconcile_accounts(lambda aliases:self.assertEqual(len(aliases),1))
        self.assertEqual(len(p.accounts()['profiles']),1)
        self.seed([self.row(self.first,'Conta #TAG',None),self.row(self.second,'Conta#TAG',None,'NA1')])
        self.assertEqual(len(PlayerProfiles(store=self.store).accounts()['profiles']),2)
    def test_transitive_name_and_puuid_duplicates_have_one_survivor(self):
        self.seed([self.row(self.first,'First#TAG',self.puuid),
                   self.row(self.second,'Second#TAG','q'*40),
                   self.row('c'*32,'First # TAG','q'*40)])
        p=PlayerProfiles(store=self.store)
        mapping=[];p.reconcile_accounts(lambda aliases:mapping.append(aliases))
        self.assertEqual(len(p.accounts()['profiles']),1)
        winner=p.accounts()['profiles'][0]['id']
        self.assertTrue(all(dest==winner for dest in mapping[0].values()))

    def test_failed_history_migration_preserves_original_registry(self):
        self.seed([self.row(self.first,'Conta#TAG',self.puuid),self.row(self.second,'Conta #TAG')])
        p=PlayerProfiles(store=self.store)
        with self.assertRaises(OSError):p.reconcile_accounts(lambda aliases:(_ for _ in ()).throw(OSError('fixture')))
        self.assertEqual(self.store.read('riot-profiles.json',{}),self.raw)
    def test_lcu_reuses_profile_without_puuid_and_does_not_change_main(self):
        app=CoachApp(self.tmp.name,no_voice=True,no_notifications=True,no_overlay=True)
        try:
            saved=app.player_profiles.account_action('create',{'riot_id':'Conta#TAG','region':'BR1'})['profiles'][0]
            app.player_profiles.account_action('create',{'riot_id':'Other#TAG','region':'BR1'})
            for _ in range(3):
                found=app._lcu_resolve_profile({'gameName':'Conta ','tagLine':' TAG','puuid':self.puuid},'BR1')
                self.assertEqual(found['id'],saved['id'])
            self.assertEqual(len(app.player_profiles.accounts()['profiles']),2)
            self.assertEqual(app.player_profiles.accounts()['main_id'],saved['id'])
        finally:app.close()

if __name__=='__main__':unittest.main()
