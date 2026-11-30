import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from league_client import LeagueClientError
from rune_recommendations import (MAX_ENTRIES, MAX_FILE_BYTES, NativeRuneCache, POSITIONS,
                                  SOURCE_URL, normalize_pages)


def recommendation(champion=238, role='MID', variant=0):
    ids = [8369, 8321, 8313, 8347 + variant, 8017, 9105, 5008, 5008, 5001]
    return {'isDefaultPosition': True, 'isRecommendationOverride': False,
            'keystone': {'id': ids[0]}, 'position': POSITIONS[role],
            'primaryPerkStyleId': 8300, 'secondaryPerkStyleId': 8000,
            'primaryRecommendationAttribute': 'kUtility', 'secondaryRecommendationAttribute': 'kGold',
            'recommendationChampionId': champion,
            'privateIdentity': 'DO_NOT_PERSIST', 'summonerSpellIds': [4, 14],
            'perks': [{'id': value, 'name': '<b>Runa ' + str(value) + '</b>',
                       'styleId': 8300 if index < 4 else 8000 if index < 6 else 8400,
                       'slotType': 'kKeyStone' if index == 0 else 'kMixedRegularSplashable' if index < 6 else 'kStatMod',
                       'privateIdentity': 'DO_NOT_PERSIST'}
                      for index, value in enumerate(ids)]}


class FakeClient:
    def __init__(self):
        self.calls = []
        self.positions = {'238': {'recommendedPositions': ['MIDDLE', 'JUNGLE']},
                          '1': {'recommendedPositions': ['MIDDLE']},
                          '999': {'recommendedPositions': ['TOP']}}
        self.pages = {}
        self.fail = False
        self.block = None
        self.entered = threading.Event()

    def _request(self, method, path):
        self.calls.append((method, path))
        self.entered.set()
        if self.block:
            self.block.wait(3)
        if self.fail:
            raise LeagueClientError('DO_NOT_PERSIST secret client failure')
        if path.endswith('recommended-champion-positions'):
            return copy.deepcopy(self.positions)
        parts = path.split('/')
        champion = int(parts[5])
        reverse = {value: key for key, value in POSITIONS.items()}
        role = reverse[parts[7]]
        return copy.deepcopy(self.pages.get((champion, role), [recommendation(champion, role, index) for index in range(3)]))


class NativeRuneCacheTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.client = FakeClient()
        self.now = [datetime(2026, 10, 23, 15, tzinfo=timezone.utc).timestamp()]
        self.catalog = [{'id': 238, 'key': 'Zed', 'name': 'Zed'}, {'id': 1, 'key': 'Annie', 'name': 'Annie'}]
        self.cache = NativeRuneCache(self.temp.name, client=self.client,
                                     catalog_provider=lambda: copy.deepcopy(self.catalog),
                                     interval=.001, wall_clock=lambda: self.now[0])
        self.addCleanup(self.cache.close)

    def seed(self, key=(238, 'MID')):
        self.cache._sync_catalog()
        self.cache._fetch('positions')
        self.cache._fetch(key)

    def restarted(self):
        result = NativeRuneCache(self.temp.name, client=self.client,
                                 catalog_provider=lambda: copy.deepcopy(self.catalog),
                                 wall_clock=lambda: self.now[0])
        self.addCleanup(result.close)
        return result

    def wait_for(self, condition, timeout=3):
        limit = time.monotonic() + timeout
        while not condition() and time.monotonic() < limit:
            time.sleep(.01)
        self.assertTrue(condition(), 'worker did not reach expected state')

    def test_normalizes_three_real_alternatives_without_inventing_statistics(self):
        self.seed()
        pages = self.cache.get(238, 'MID')
        self.assertEqual(len(pages), 3)
        self.assertEqual([page['source_rank'] for page in pages], [1, 2, 3])
        for page in pages:
            self.assertEqual(page['source'], 'Cliente do LoL')
            self.assertEqual(page['source_kind'], 'riot_client')
            self.assertEqual(page['source_url'], SOURCE_URL)
            self.assertEqual((page['champion_id'], page['requested_role'], page['map_id']), (238, 'MID', 11))
            self.assertEqual(page['names'][0], 'Runa 8369')
            self.assertEqual(page['source_attributes'], {'primary': 'kUtility', 'secondary': 'kGold'})
            self.assertTrue(all(page[name] is None for name in ('sample_games', 'wins', 'pick_rate')))
            self.assertFalse(page['cache']['stale'])
        self.assertNotIn('DO_NOT_PERSIST', json.dumps(pages))

    def test_constructor_and_read_methods_never_touch_transport_or_catalog(self):
        calls = []
        cache = NativeRuneCache(self.temp.name, client=self.client, catalog_provider=lambda: calls.append(True))
        self.addCleanup(cache.close)
        self.assertEqual(cache.get(238, 'MID'), [])
        self.assertEqual(len(cache.roles(238)), 5)
        self.assertEqual(cache.status()['state'], 'starting')
        cache.request(238, 'MID')
        self.assertEqual(self.client.calls, [])
        self.assertEqual(calls, [])
        self.assertFalse(cache.directory.exists())

    def test_memory_reads_stay_fast_while_worker_transport_is_blocked(self):
        self.seed()
        self.now[0] += 86400
        self.client.block = threading.Event()
        self.client.entered.clear()
        self.cache.request(238, 'MID')
        self.cache.start()
        self.assertTrue(self.client.entered.wait(1))
        started = time.monotonic()
        pages = self.cache.get(238, 'MID')
        self.cache.roles(238)
        self.cache.status()
        self.assertLess(time.monotonic() - started, .1)
        self.assertTrue(pages[0]['cache']['stale'])
        self.assertTrue(pages[0]['cache']['refreshing'])
        self.client.block.set()

    def test_worker_fetches_only_catalogued_published_roles_and_uses_get_only(self):
        self.cache.start()
        self.wait_for(lambda: self.cache.status()['state'] == 'ready')
        self.assertEqual(self.cache.status()['completed'], 3)
        self.assertEqual(self.cache.status()['state'], 'ready')
        paths = [path for _, path in self.client.calls]
        self.assertEqual(len(paths), 4)
        self.assertTrue(all(method == 'GET' for method, _ in self.client.calls))
        self.assertFalse(any('/999/' in path for path in paths))
        self.assertTrue(any('/238/position/JUNGLE/map/11' in path for path in paths))

    def test_manual_undeclared_role_is_prioritized_and_does_not_infer_support(self):
        self.cache.request(238, 'SUPPORT')
        self.cache.start()
        self.wait_for(lambda: len(self.cache.get(238, 'SUPPORT')) == 3)
        self.assertIn('/238/position/UTILITY/map/11', self.client.calls[0][1])
        self.wait_for(lambda: self.cache.status()['completed'] == 4)
        support = next(item for item in self.cache.roles(238) if item['role'] == 'SUPPORT')
        self.assertEqual(support['status'], 'available')
        self.assertFalse(support['declared'])

    def test_wrong_role_fallback_is_unavailable_for_only_this_source(self):
        self.client.pages[(238, 'TOP')] = [recommendation(238, 'MID')]
        self.seed((238, 'TOP'))
        self.assertEqual(self.cache.get(238, 'TOP'), [])
        role = next(item for item in self.cache.roles(238) if item['role'] == 'TOP')
        self.assertEqual((role['status'], role['reason']), ('unavailable', 'role_fallback'))
        self.assertEqual(role['source'], 'Cliente do LoL')
        self.assertFalse(role['declared'])
        self.assertEqual(self.restarted().get(238, 'TOP'), [])

    def test_mixed_valid_roles_keep_requested_alternatives_and_original_source_rank(self):
        for champion, role, returned, ranks in [(7, 'SUPPORT', ['MID', 'SUPPORT', 'SUPPORT'], [2, 3]),
                                               (30, 'ADC', ['ADC', 'JUNGLE', 'ADC'], [1, 3])]:
            self.client.pages[(champion, role)] = [recommendation(champion, actual, index) for index, actual in enumerate(returned)]
            self.cache._fetch((champion, role))
            pages = self.cache.get(champion, role)
            with self.subTest(champion=champion, role=role):
                self.assertEqual(len(pages), 2)
                self.assertEqual([page['source_rank'] for page in pages], ranks)
                self.assertTrue(all(page['champion_id'] == champion and page['requested_role'] == role for page in pages))
                self.assertEqual(len({tuple(page['selected_perk_ids']) for page in pages}), 2)
                self.assertTrue(all(page['wins'] is None for page in pages))
                cached = self.restarted().get(champion, role)
                self.assertEqual([page['source_rank'] for page in cached], ranks)

    def test_all_valid_other_roles_produce_source_scoped_fallback_without_pages(self):
        self.client.pages[(238, 'TOP')] = [recommendation(238, 'MID'), recommendation(238, 'JUNGLE', 1)]
        self.cache._fetch((238, 'TOP'))
        self.assertEqual(self.cache.get(238, 'TOP'), [])
        self.assertEqual(self.cache.roles(238)[0]['reason'], 'role_fallback')

    def test_invalid_other_role_page_rejects_entire_update_and_preserves_previous_cache(self):
        self.seed()
        expected = self.cache.get(238, 'MID')
        path = self.cache.directory / 'entries' / '238-MID.json'
        before = path.read_bytes()
        for change in [lambda page: page.update(recommendationChampionId=1),
                       lambda page: page.update(isRecommendationOverride=True),
                       lambda page: page.update(position='ROAM'),
                       lambda page: page.update(secondaryRecommendationAttribute='<b>kGold</b>'),
                       lambda page: page['perks'][4].update(styleId=8300),
                       lambda page: page['perks'].pop()]:
            other = recommendation(238, 'JUNGLE', 1)
            change(other)
            self.client.pages[(238, 'MID')] = [recommendation(238, 'MID'), other, recommendation(238, 'MID', 2)]
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.cache._fetch((238, 'MID'))
            self.assertEqual(self.cache.get(238, 'MID'), expected)
            self.assertEqual(path.read_bytes(), before)

    def test_other_role_does_not_take_requested_signature_and_duplicate_still_validates(self):
        raw = [recommendation(238, 'JUNGLE'), recommendation(238, 'MID'), recommendation(238, 'MID')]
        pages = normalize_pages(raw, 238, 'MID', '2026-10-23T15:00:00+00:00')
        self.assertEqual(len(pages), 1)
        self.assertEqual(pages[0]['source_rank'], 2)
        raw[-1]['primaryRecommendationAttribute'] = '<invalid>'
        with self.assertRaises(ValueError):
            normalize_pages(raw, 238, 'MID', '2026-10-23T15:00:00+00:00')

    def test_empty_response_has_explicit_source_scoped_absence_and_is_cached(self):
        self.client.pages[(238, 'MID')] = []
        self.seed()
        role = next(item for item in self.cache.roles(238) if item['role'] == 'MID')
        self.assertEqual((role['status'], role['reason']), ('unavailable', 'not_provided'))
        self.assertEqual(self.cache.get(238, 'MID'), [])
        self.assertEqual(self.restarted().roles(238)[2]['status'], 'unavailable')

    def test_absence_from_manifest_does_not_claim_unavailable(self):
        self.seed()
        top = next(item for item in self.cache.roles(238) if item['role'] == 'TOP')
        self.assertEqual(top['status'], 'unknown')
        self.assertFalse(top['declared'])
        self.assertIsNone(top['reason'])

    def test_fallback_with_wrong_champion_or_override_is_rejected(self):
        for change in [lambda page: page.update(recommendationChampionId=1),
                       lambda page: page.update(isRecommendationOverride=True),
                       lambda page: page['perks'][0].update(styleId=8000)]:
            page = recommendation(238, 'MID')
            change(page)
            self.client.pages[(238, 'TOP')] = [page]
            with self.subTest(page=page), self.assertRaises(ValueError):
                self.cache._fetch((238, 'TOP'))
            self.assertEqual(self.cache.get(238, 'TOP'), [])
            self.assertEqual(self.cache.roles(238)[0]['status'], 'unknown')

    def test_cache_survives_restart_and_reads_offline_without_identity_or_raw_fields(self):
        self.seed()
        expected = self.cache.get(238, 'MID')
        self.client.fail = True
        self.client.calls.clear()
        restarted = self.restarted()
        self.assertEqual(restarted.get(238, 'MID'), expected)
        self.assertEqual(self.client.calls, [])
        for path in self.cache.directory.rglob('*.json'):
            saved = path.read_text(encoding='utf-8')
            self.assertNotIn('DO_NOT_PERSIST', saved)
            self.assertNotIn('summonerSpellIds', saved)
            self.assertNotIn('iconPath', saved)
            self.assertNotIn('longDesc', saved)
            self.assertNotIn('cache', json.loads(saved))

    def test_successful_daily_cache_is_not_refetched_on_restart_or_repeat_request(self):
        self.seed()
        self.cache._fetch((238, 'JUNGLE'))
        self.cache._fetch((1, 'MID'))
        self.client.calls.clear()
        restarted = self.restarted()
        restarted.request(238, 'MID')
        restarted.start()
        self.wait_for(lambda: restarted.status()['total'] == 3)
        self.assertIsNone(restarted._select())
        self.assertEqual(self.client.calls, [])

    def test_restart_next_day_updates_cached_manual_role_and_absence_without_scanning_unknown_roles(self):
        self.client.pages[(238, 'TOP')] = [recommendation(238, 'MID')]
        self.seed((238, 'TOP'))
        self.assertEqual(self.cache.roles(238)[0]['reason'], 'role_fallback')
        self.now[0] += 86400
        self.client.pages[(238, 'TOP')] = [recommendation(238, 'TOP')]
        self.client.calls.clear()
        restarted = self.restarted()
        restarted._interval = .001
        restarted.start()
        self.wait_for(lambda: restarted.status()['completed'] == 4)
        self.assertEqual(len(restarted.get(238, 'TOP')), 1)
        self.assertFalse(restarted.get(238, 'TOP')[0]['cache']['stale'])
        paths = [path for _, path in self.client.calls]
        self.assertEqual(sum('/238/position/TOP/map/11' in path for path in paths), 1)
        self.assertFalse(any('/238/position/UTILITY/' in path or '/238/position/BOTTOM/' in path for path in paths))

    def test_restart_filters_cached_manual_role_against_current_catalog(self):
        self.seed((238, 'TOP'))
        self.now[0] += 86400
        self.catalog[:] = [champion for champion in self.catalog if champion['id'] != 238]
        self.client.calls.clear()
        restarted = self.restarted()
        restarted.start()
        self.wait_for(lambda: restarted.status()['completed'] == 1)
        self.assertFalse(any('/238/' in path for _, path in self.client.calls))
        self.assertNotIn((238, 'TOP'), restarted._manual)

    def test_local_day_rollover_marks_old_data_stale_and_refreshes_once(self):
        self.seed()
        self.now[0] += 86400
        self.assertTrue(self.cache.get(238, 'MID')[0]['cache']['stale'])
        self.client.calls.clear()
        self.cache.start()
        self.wait_for(lambda: self.cache.status()['state'] == 'ready')
        self.assertFalse(self.cache.get(238, 'MID')[0]['cache']['stale'])
        self.assertEqual(sum(path.endswith('recommended-champion-positions') for _, path in self.client.calls), 1)

    def test_transport_failure_keeps_old_public_pages_and_error_is_sanitized(self):
        self.seed()
        expected = self.cache.get(238, 'MID')[0]['selected_perk_ids']
        self.client.fail = True
        self.now[0] += 86400
        self.cache.start()
        self.wait_for(lambda: self.cache.status()['state'] == 'offline')
        self.assertEqual(self.cache.get(238, 'MID')[0]['selected_perk_ids'], expected)
        self.assertTrue(self.cache.get(238, 'MID')[0]['cache']['stale'])
        self.assertNotIn('secret', json.dumps(self.cache.status()))

    def test_manifest_retry_has_backoff_and_repeat_requests_cannot_bypass_it(self):
        self.client.fail = True
        self.cache.start()
        self.wait_for(lambda: self.cache.status()['state'] == 'offline')
        count = len(self.client.calls)
        self.assertGreater(self.cache._retry_manifest, time.monotonic())
        for _ in range(20):
            self.cache.status()
        time.sleep(.03)
        self.assertEqual(len(self.client.calls), count)

    def test_atomic_write_failure_preserves_prior_disk_file_and_new_memory_pages(self):
        self.seed()
        path = self.cache.directory / 'entries' / '238-MID.json'
        before = path.read_bytes()
        self.client.pages[(238, 'MID')] = [recommendation(238, 'MID', 2)]
        with patch('rune_recommendations.os.replace', side_effect=OSError('disk unavailable')):
            self.cache._fetch((238, 'MID'))
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(len(self.cache.get(238, 'MID')), 1)
        self.assertEqual(list(path.parent.glob('*.tmp')), [])
        self.assertIn('memória', self.cache.status()['message'])

    def test_total_disk_limit_keeps_prior_file_and_does_not_disable_memory_reads(self):
        self.seed()
        path = self.cache.directory / 'entries' / '238-MID.json'
        before = path.read_bytes()
        self.client.pages[(238, 'MID')] = [recommendation(238, 'MID', 1)]
        with patch('rune_recommendations.MAX_TOTAL_BYTES', 1):
            self.cache._fetch((238, 'MID'))
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(len(self.cache.get(238, 'MID')), 1)
        self.assertIn('memória', self.cache.status()['message'])

    def test_bad_recommendations_retry_three_times_then_wait_for_next_day(self):
        self.cache._clock = lambda: time.monotonic() * 1000
        self.client.pages[(238, 'TOP')] = [recommendation(1, 'TOP')]
        self.cache.request(238, 'TOP')
        self.cache.start()
        self.wait_for(lambda: (238, 'TOP') in self.cache._failed)
        target = '/238/position/TOP/map/11'
        self.assertEqual(sum(target in path for _, path in self.client.calls), 3)
        for _ in range(20):
            self.cache.request(238, 'TOP')
        self.assertNotIn((238, 'TOP'), self.cache._priority)
        self.assertEqual(self.cache.get(238, 'TOP'), [])
        self.client.pages[(238, 'TOP')] = [recommendation(238, 'TOP')]
        self.now[0] += 86400
        self.cache.request(238, 'TOP')
        self.wait_for(lambda: bool(self.cache.get(238, 'TOP')))
        self.assertEqual(sum(target in path for _, path in self.client.calls), 4)

    def test_explicit_refresh_rearms_failed_pair_after_client_recovers_same_day(self):
        self.cache._clock = lambda: time.monotonic() * 1000
        self.client.fail = True
        self.cache.request(238, 'TOP')
        self.cache.start()
        self.wait_for(lambda: (238, 'TOP') in self.cache._failed)
        target = '/238/position/TOP/map/11'
        self.assertEqual(sum(target in path for _, path in self.client.calls), 3)
        before = self.cache._next_start
        self.client.fail = False
        self.cache.request(238, 'TOP', force=True)
        self.assertNotIn((238, 'TOP'), self.cache._failed)
        self.assertEqual(self.cache._next_start, before)
        self.wait_for(lambda: bool(self.cache.get(238, 'TOP')))
        self.assertEqual(sum(target in path for _, path in self.client.calls), 4)

    def test_explicit_refresh_preserves_backoff_and_active_round_attempt_budget(self):
        key = 238, 'TOP'
        self.cache._failed[key] = 'failed'
        self.cache._attempts[key] = 3
        self.cache._next_start = time.monotonic() + 30
        before = self.cache._next_start
        self.cache.request(*key)
        self.assertIn(key, self.cache._failed)
        self.assertEqual(self.cache._attempts[key], 3)
        self.cache.request(*key, force=True)
        self.assertNotIn(key, self.cache._failed)
        self.assertNotIn(key, self.cache._attempts)
        self.assertEqual(self.cache._next_start, before)
        self.cache._attempts[key] = 1
        for _ in range(20):
            self.cache.request(*key, force=True)
        self.assertEqual(self.cache._attempts[key], 1)
        self.assertEqual(list(self.cache._priority).count(key), 1)
        self.cache.start()
        time.sleep(.03)
        self.assertEqual(self.client.calls, [])
        self.assertEqual(self.cache._next_start, before)
        with self.assertRaises(ValueError):
            self.cache.request(*key, force=1)

    def test_manifest_rejects_unknown_duplicate_or_malformed_roles(self):
        for value in [{'238': {'recommendedPositions': ['MID']}},
                      {'238': {'recommendedPositions': ['MIDDLE', 'MIDDLE']}},
                      {'238': {'recommendedPositions': ['MIDDLE'], 'privateIdentity': 'SECRET'}},
                      {'000238': {'recommendedPositions': ['MIDDLE']}},
                      {'238': {'recommendedPositions': 'MIDDLE'}},
                      {'1000001': {'recommendedPositions': ['MIDDLE']}}]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.cache._normalize_positions(value)

    def test_invalid_oversized_extra_private_or_future_disk_entries_are_not_loaded(self):
        self.seed()
        path = self.cache.directory / 'entries' / '238-MID.json'
        original = json.loads(path.read_text(encoding='utf-8'))
        variants = ['{', 'x' * (MAX_FILE_BYTES + 1), json.dumps(dict(original, privateIdentity='SECRET')),
                    json.dumps(dict(original, retrieved_at='2099-01-01T00:00:00+00:00'))]
        wrong_source = copy.deepcopy(original)
        wrong_source['pages'][0]['source_url'] = 'https://evil.example/'
        variants.append(json.dumps(wrong_source))
        for raw in variants:
            with self.subTest(raw=raw[:50]):
                path.write_text(raw, encoding='utf-8')
                self.assertEqual(self.restarted().get(238, 'MID'), [])

    def test_read_returns_copies_and_invalid_requests_never_touch_transport(self):
        self.seed()
        pages = self.cache.get(238, 'MID')
        pages[0]['names'][0] = 'changed'
        self.assertNotEqual(self.cache.get(238, 'MID')[0]['names'][0], 'changed')
        calls = len(self.client.calls)
        for champion, role in [(True, 'MID'), (0, 'MID'), (1_000_001, 'MID'), (238, '../MID'), ('238', 'MID'), (238, [])]:
            with self.subTest(champion=champion, role=role):
                for method in (self.cache.request, self.cache.get):
                    with self.assertRaises(ValueError):
                        method(champion, role)
        self.assertEqual(len(self.client.calls), calls)

    def test_invalid_dto_targets_slots_ids_shards_and_attributes_are_rejected(self):
        changes = [lambda page: page.update(recommendationChampionId=True),
                   lambda page: page.update(recommendationChampionId=1),
                   lambda page: page.update(position='ROAM'),
                   lambda page: page.update(isRecommendationOverride=True),
                   lambda page: page.update(isRecommendationOverride=0),
                   lambda page: page.update(mapId=12),
                   lambda page: page.update(primaryPerkStyleId=8000),
                   lambda page: page.update(primaryRecommendationAttribute='<b>kGold</b>'),
                   lambda page: page['perks'][0].update(id=True),
                   lambda page: page['perks'][1].update(styleId=8000),
                   lambda page: page['perks'][6].update(slotType='kKeyStone'),
                   lambda page: page['perks'][1].update(id=8369),
                   lambda page: page['perks'][0].update(name='x' * 2049)]
        for change in changes:
            value = recommendation()
            change(value)
            with self.subTest(change=change), self.assertRaises(ValueError):
                normalize_pages([value], 238, 'MID', '2026-10-23T15:00:00+00:00')

    def test_duplicate_pages_are_deduplicated_and_more_than_three_is_rejected(self):
        value = recommendation()
        pages = normalize_pages([value, copy.deepcopy(value)], 238, 'MID', '2026-10-23T15:00:00+00:00')
        self.assertEqual(len(pages), 1)
        with self.assertRaises(ValueError):
            normalize_pages([value] * 4, 238, 'MID', '2026-10-23T15:00:00+00:00')

    def test_start_is_idempotent_close_wakes_worker_and_has_no_client_mutation(self):
        self.cache.start()
        thread = self.cache._thread
        self.cache.start()
        self.assertIs(self.cache._thread, thread)
        self.wait_for(lambda: self.cache.status()['completed'] == 3)
        self.cache.close()
        self.assertFalse(thread.is_alive())
        self.assertTrue(all(method == 'GET' for method, _ in self.client.calls))

    def test_empty_catalog_waits_without_client_probe_or_network(self):
        self.catalog.clear()
        self.cache.start()
        time.sleep(.05)
        self.assertEqual(self.client.calls, [])
        self.assertEqual(self.cache.status()['state'], 'starting')


if __name__ == '__main__':
    unittest.main()
