"""Canonical identity refresh against simulated Account-V1; temporary profiles only."""
import copy
import unittest

from riot_api import RiotAPIError
from tests import test_official_sync as sync_fixture

PUUID = sync_fixture.PUUID


class OfficialIdentityTests(unittest.TestCase):
    setUp = sync_fixture.OfficialSyncTests.setUp
    tearDown = sync_fixture.OfficialSyncTests.tearDown
    sync = sync_fixture.OfficialSyncTests.sync

    def legacy(self, value='L'*40):
        result = self.app.player_profiles.account_action('edit', {'id':self.profile['id'],
            'riot_id':self.profile['riot_id'], 'region':self.profile['region']}, value)
        self.profile = next(p for p in result['profiles'] if p['id'] == self.profile['id'])

    def test_always_refreshes_before_matches_and_keeps_profile_history(self):
        self.app.history_store.add_official(self.profile['id'], 'BR1_99', {'profile_id':self.profile['id'], 'match_id':'BR1_99', 'kills':999})
        for old in ('L'*40, 'invalid'):
            with self.subTest(old_format=len(old)):
                self.legacy(old)
                self.sync()
                self.assertEqual(self.app._details_profile()['puuid'], PUUID)
                self.assertEqual(self.app._details_profile()['id'], self.profile['id'])
                self.assertTrue(all(call.args[0] == PUUID for call in self.api.match_ids.call_args_list))
                rows = self.app.history_store.official_matches(self.profile['id'], all_rows=True)
                self.assertEqual(len(rows), 3)
                self.assertEqual(next(r for r in rows if r['match_id'] == 'BR1_99')['kills'], 999)
        self.assertEqual(self.api.account_by_riot_id.call_count, 2)
        names = [call[0] for call in self.api.mock_calls]
        self.assertLess(names.index('account_by_riot_id'), names.index('match_ids'))

    def test_key_test_updates_identity_without_syncing_or_exposing_puuid(self):
        import json
        self.legacy()
        result = self.app.test_riot_key({'profile_id':self.profile['id']})
        self.assertTrue(result['ok']);self.assertTrue(result['puuid_updated'])
        self.assertEqual(self.app._details_profile()['puuid'], PUUID)
        self.api.match_ids.assert_not_called();self.api.match.assert_not_called()
        self.assertNotIn(PUUID, json.dumps(result))
        self.assertEqual(self.app.history_store.official_matches(self.profile['id']), [])

    def test_changed_account_during_lookup_never_updates_old_profile(self):
        self.legacy()
        other = self.app.player_profiles.account_action('create', {'riot_id':'Other#BR1', 'region':'BR1'}, 'q'*40)['profiles'][1]
        def changed(*args):
            self.app.player_profiles.account_action('select', {'id':other['id']})
            return {'puuid':PUUID}
        self.api.account_by_riot_id.side_effect = changed
        result = self.app.test_riot_key({'profile_id':self.profile['id']})
        self.assertFalse(result['ok']);self.assertEqual(result['diagnostic']['category'], 'cancelled')
        original = next(p for p in self.app.player_profiles.accounts()['profiles'] if p['id'] == self.profile['id'])
        self.assertEqual(original['puuid'], 'L'*40)
        self.api.match_ids.assert_not_called()

    def test_decrypt_failure_refreshes_once_and_retries_with_new_official_id(self):
        self.legacy()
        self.api.account_by_riot_id.side_effect = [{'puuid':'a'*40}, {'puuid':PUUID}]
        def page(puuid, region, start, count, cancel):
            if puuid == 'a'*40: raise RiotAPIError('http_error', 'Bad Request - Exception decrypting', http_status=400,
                url='https://americas.api.riotgames.com/lol/match/v5/matches/by-puuid/{puuid}/ids')
            return ['BR1_1'] if start == 0 else []
        self.api.match_ids.side_effect = page
        self.sync()
        self.assertEqual(self.api.account_by_riot_id.call_count, 2)
        self.assertEqual(self.app._details_profile()['puuid'], PUUID)
        self.assertEqual(len(self.app.history_store.official_matches(self.profile['id'])), 1)

    def test_persistent_decrypt_error_is_not_an_infinite_refresh(self):
        self.legacy()
        self.api.match_ids.side_effect = RiotAPIError('http_error', 'Exception decrypting', http_status=400,
            url='https://americas.api.riotgames.com/lol/match/v5/matches/by-puuid/{puuid}/ids')
        self.sync()
        self.assertEqual(self.api.account_by_riot_id.call_count, 2)
        self.assertEqual(self.api.match_ids.call_count, 2)
        self.assertEqual(self.app.official_status()['sync']['diagnostic']['http_status'], 400)

    def test_lookup_failure_preserves_legacy_profile_and_does_not_call_match_v5(self):
        self.legacy()
        before = copy.deepcopy(self.app.player_profiles.accounts())
        self.api.account_by_riot_id.side_effect = RiotAPIError('forbidden', 'Forbidden', http_status=403,
            url='https://americas.api.riotgames.com/riot/account/v1/accounts/by-riot-id/{gameName}/{tagLine}')
        self.sync()
        self.assertEqual(self.app.player_profiles.accounts(), before)
        self.api.match_ids.assert_not_called()


if __name__ == '__main__': unittest.main()
