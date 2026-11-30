"""D08.5.42: isolated API/SQLite fixtures, no network or application window."""
import time
import unittest
from unittest.mock import patch
from tests import test_official_sync as fixture


class PaginationProgressTests(unittest.TestCase):
    setUp = fixture.OfficialSyncTests.setUp
    tearDown = fixture.OfficialSyncTests.tearDown
    sync = fixture.OfficialSyncTests.sync

    def test_pages_20_cached_schema2_not_refetched_and_live_progress(self):
        pid = self.profile['id']
        old = {'match_id':'BR1_0', 'profile_id':pid, 'official_schema':2, 'kills':999}
        self.app.history_store.add_official(pid, 'BR1_0', old)
        ids = [f'BR1_{i}' for i in range(65)]
        self.api.match_ids.side_effect = lambda puuid, region, start, count, cancel: ids[start:start+count]
        snapshots = []
        def detail(mid, region, cancel):
            snapshots.append(self.app.official_sync_progress()['sync'])
            return fixture.match(mid)
        self.api.match.side_effect = detail
        with patch.object(self.app.lcu_history, 'status', side_effect=AssertionError('LCU must not be consulted')):
            self.app.start_official_sync({'profile_id':pid})
            for _ in range(1000):
                if not self.app.official_sync_progress()['sync']['running']: break
                time.sleep(.01)
            else: self.fail('Sync did not finish')
        self.assertEqual([c.kwargs['start'] for c in self.api.match_ids.call_args_list], [0,20,40,60,80])
        self.assertTrue(all(c.kwargs['count'] == 20 for c in self.api.match_ids.call_args_list))
        self.assertEqual(self.api.match.call_count,64)
        self.assertEqual({s['current_page'] for s in snapshots},{1,2,3,4})
        self.assertTrue(any(s['page_processed'] > 0 for s in snapshots))
        status=self.app.official_sync_progress()['sync']
        self.assertEqual((status['state'],status['processed'],status['examined'],status['stored_count']),('complete',64,65,65))
        self.assertEqual(next(r for r in self.app.history_store.official_matches(pid, all_rows=True) if r['match_id']=='BR1_0'),old)

    def test_single_repeated_page_continues_until_empty(self):
        self.api.match_ids.side_effect = [['BR1_1'], ['BR1_1'], ['BR1_2'], []]
        self.sync()
        self.assertEqual([c.kwargs['start'] for c in self.api.match_ids.call_args_list],[0,20,40,60])
        self.assertEqual(self.app.official_sync_progress()['sync']['state'],'complete')
        self.assertEqual(self.api.match.call_count,2)

    def test_cancel_pending_detail_discards_response_without_stopping_app(self):
        def cancel(mid,region,event):
            self.app.cancel_official_sync({'profile_id':self.profile['id']})
            self.assertTrue(event.is_set())
            return fixture.match(mid)
        self.api.match.side_effect=cancel
        self.sync()
        self.assertFalse(self.app.stop_event.is_set())
        self.assertEqual(self.app.official_sync_progress()['sync']['state'],'cancelled')
        self.assertEqual(self.app.history_store.official_matches(self.profile['id']),[])
        with self.assertRaises(ValueError): self.app.cancel_official_sync({'profile_id':'wrong'})
        self.api.match.side_effect=lambda mid,region,event:fixture.match(mid)
        self.sync()
        self.assertEqual(self.app.official_sync_progress()['sync']['state'],'complete')

    def test_progress_memory_only_and_selected_profile_isolation(self):
        with patch.object(self.app.history_store,'official_matches',side_effect=AssertionError('No SQL read')), patch.object(self.app.lcu_history,'status',side_effect=AssertionError('No LCU read')):
            result=self.app.official_sync_progress()
        self.assertEqual(result['profile_id'],self.profile['id'])
        self.api.match_ids.assert_not_called()
        other=self.app.player_profiles.account_action('create',{'riot_id':'Other#BR1','region':'BR1'},'q'*40)['profiles'][1]
        self.app._official_sync.update(profile_id=self.profile['id'],running=True,processed=99)
        self.app.player_profiles.account_action('select',{'id':other['id']})
        self.assertEqual(self.app.official_sync_progress()['sync'],{'running':False,'state':'idle'})
        self.app._official_sync['running']=False

if __name__ == '__main__': unittest.main()
