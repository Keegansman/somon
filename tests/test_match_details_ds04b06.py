import tempfile
import threading
import time
import unittest
from unittest.mock import MagicMock, patch

from history_store import HistoryStore
from match_details import MatchDetails, extract_details, identity_key
from riot_api import RiotAPIError
from item_assets import ItemAssets
from tests.test_item_assets import png
from server import CoachApp

PUUID = 'p' * 40
PROFILE = {'id': 'synthetic', 'region': 'BR1', 'puuid': PUUID}

def fixture(match_id='BR1_1'):
    return {'metadata': {'matchId': match_id}, 'info': {'participants': [
        {'puuid': 'q' * 40, 'item0': 999},
        {'puuid': PUUID, 'item0': 1001, 'item1': 0, 'item2': 2003, 'item6': 3340,
         'totalDamageDealtToChampions': 12345, 'goldEarned': 8000,
         'totalMinionsKilled': 97, 'neutralMinionsKilled': 12, 'visionScore': 17}]}}

class MatchDetailsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = HistoryStore(self.tmp.name, MagicMock())
        self.store.add_official(PROFILE['id'], 'BR1_1', {'profile_id':PROFILE['id'], 'match_id':'BR1_1', 'created_at':'2026-01-01'})
        self.api = MagicMock()
        self.api.status.return_value = {'configured':True}
        self.api.match.return_value = fixture()
        self.current = True
        self.service = MatchDetails(self.store, self.api, lambda p:self.current,
            lambda p,m,k,d:self.store.add_official_details(p['id'],m,k,d), threading.Event())

    def tearDown(self):
        for _ in range(100):
            if not self.service.running: break
            time.sleep(.01)
        self.tmp.cleanup()

    def wait(self):
        for _ in range(200):
            if not self.service.running: return
            time.sleep(.01)
        self.fail('Worker não terminou')

    def test_extract_and_missing(self):
        data = extract_details(fixture(), PUUID, 'BR1_1')
        self.assertEqual(data['item_slots'], [1001,0,2003,None,None,None])
        self.assertEqual(data['trinket'], 3340)
        self.assertEqual((data['damage'],data['gold'],data['lane_cs'],data['jungle_cs'],data['vision']), (12345,8000,97,12,17))
        with self.assertRaises(ValueError): extract_details(fixture(), 'z'*40, 'BR1_1')
        with self.assertRaises(ValueError): extract_details(fixture(), PUUID, 'BR1_2')

    def test_cache_and_profile_separation(self):
        original = self.store.official_matches(PROFILE['id'])
        self.service.start(PROFILE,['BR1_1']); self.wait()
        self.assertEqual(self.service.status(PROFILE,['BR1_1'])['details']['BR1_1']['trinket'],3340)
        self.assertEqual(self.store.official_matches(PROFILE['id']), original)
        self.service.start(PROFILE,['BR1_1']); self.assertEqual(self.api.match.call_count,1)
        self.assertEqual(self.store.official_details(PROFILE['id'],identity_key({**PROFILE,'puuid':'z'*40}),['BR1_1']),{})
        with self.assertRaises(ValueError): self.service.start(PROFILE,['BR1_999'])

    def test_failure_and_credentials(self):
        for category in ('invalid_key','forbidden','rate_limit'):
            with self.subTest(category=category):
                self.service.errors.clear(); self.service.retry.clear()
                self.api.match.side_effect = RiotAPIError(category, 'synthetic', 600)
                self.service.start(PROFILE,['BR1_1']); self.wait()
                self.assertEqual(self.service.status(PROFILE,['BR1_1'])['error'], category)
                self.service.credentials_updated()
                self.assertEqual(bool(self.service.retry), category == 'rate_limit')

    def test_late_response_is_discarded(self):
        entered, release = threading.Event(), threading.Event()
        def delayed(*args):
            entered.set(); release.wait(2); return fixture()
        self.api.match.side_effect = delayed
        self.service.start(PROFILE,['BR1_1']); self.assertTrue(entered.wait(1))
        self.current = False; release.set(); self.wait()
        self.assertEqual(self.service.status(PROFILE,['BR1_1'])['details'],{})

    def test_official_item_cache_and_patch_fallback(self):
        assets = ItemAssets(self.tmp.name)
        urls = []
        def fetch(url, timeout):
            urls.append(url)
            response = MagicMock()
            response.__enter__.return_value.read.return_value = (b'["15.1.1", "14.2.1"]' if url.endswith('versions.json') else png())
            return response
        with patch('item_assets.urllib.request.urlopen', side_effect=fetch):
            self.assertEqual(assets.official_icon(1001, '14.2')[0], png())
            self.assertIn('/14.2.1/img/item/1001.png', urls[-1])
            self.assertEqual(assets.official_icon(1001, '14.2')[0], png())
            self.assertEqual(len(urls), 2)
            assets.official_icon(1002, '13.1')
            self.assertIn('/15.1.1/img/item/1002.png', urls[-1])
        with self.assertRaises(ValueError): assets.official_icon(0, 'current')

class IntegrationTests(unittest.TestCase):
    def test_selected_profile_and_existing_history(self):
        with tempfile.TemporaryDirectory() as directory:
            app = CoachApp(directory, no_voice=True, no_notifications=True, no_overlay=True)
            try:
                profile = app.player_profiles.account_action('create', {'riot_id':'Test#BR1','region':'BR1'}, PUUID)['profiles'][0]
                match_id = 'BR1_1'
                app.history_store.add_official(profile['id'], match_id, {'profile_id':profile['id'],'match_id':match_id,'created_at':'2026-01-01'})
                app.match_details.api = MagicMock()
                app.match_details.api.status.return_value = {'configured':True}
                app.match_details.api.match.return_value = fixture()
                app.start_details({'profile_id':profile['id'],'match_ids':[match_id]})
                for _ in range(200):
                    if not app.match_details.running: break
                    time.sleep(.01)
                status = app.detail_status([match_id])
                self.assertEqual(status['profile_id'],profile['id'])
                self.assertEqual(status['details'][match_id]['item_slots'][0],1001)
                with self.assertRaises(ValueError): app.detail_status(['BR1_2'])
                with self.assertRaises(ValueError): app.start_details({'profile_id':'other','match_ids':[match_id]})
            finally:
                app.close()

if __name__ == '__main__': unittest.main()
