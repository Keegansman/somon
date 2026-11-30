import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from build_cache import BuildCache, MAX_ATTEMPTS, MAX_ENTRY_BYTES
from build_source import BuildSourceError


class FakeClock:
    def __init__(self):
        self.now = 10.0
        self.wall = datetime(2026, 10, 23, 12, tzinfo=timezone.utc).timestamp()

    def advance(self, seconds):
        self.now += seconds
        self.wall += seconds


def preview(champion, role, wall):
    return {'source': 'OP.GG',
            'source_url': f"https://op.gg/lol/champions/{champion['key'].lower()}/build/{role.lower()}",
            'champion': copy.deepcopy(champion), 'role': role,
            'requested_filters': {'game_mode': 'ranked', 'tier': 'emerald_plus', 'locale': 'pt_BR'},
            'patch': None, 'source_trend_version': '16.21',
            'retrieved_at': datetime.fromtimestamp(wall, timezone.utc).isoformat(),
            'rune_pages': [{'primary_style_id': 8000, 'sub_style_id': 8200,
                            'selected_perk_ids': [8005, 9111, 9104, 8014, 8226, 8237, 5008, 5008, 5001],
                            'names': ['Runa ' + str(index) for index in range(9)],
                            'sample_games': 100, 'wins': 55, 'pick_rate': 0.4}],
            'item_builds': [{'core_ids': [3006, 3031], 'core_names': ['Botas', 'Item'],
                             'starter_ids': [1055, 2003, 2003], 'starter_names': ['Inicial', 'Poção', 'Poção'],
                             'boots_ids': [1001], 'boots_names': ['Botas'],
                             'sample_games': 80, 'wins': 42, 'pick_rate': 0.3}]}


class FakeSource:
    def __init__(self, clock):
        self.clock = clock
        self.champions = [{'id': 238, 'key': 'Zed', 'name': 'Zed'}, {'id': 1, 'key': 'Annie', 'name': 'Annie'}]
        self.pairs = [{'champion_id': 238, 'role': 'MID'}, {'champion_id': 1, 'role': 'TOP'}]
        self.calls = []
        self.errors = {}
        self.entered = threading.Event()
        self.release = threading.Event()
        self.block = None

    def _call(self, task):
        self.calls.append((task, self.clock.now))
        if self.block == task:
            self.entered.set()
            if not self.release.wait(timeout=3):
                raise TimeoutError('synthetic timeout')
        error = self.errors.get(task)
        if error is not None:
            raise error

    def catalog(self):
        self._call('catalog')
        return copy.deepcopy(self.champions)

    def availability(self):
        self._call('availability')
        return copy.deepcopy(self.pairs)

    def fetch(self, champion_id, role):
        self._call((champion_id, role))
        champion = next(row for row in self.champions if row['id'] == champion_id)
        return preview(champion, role, self.clock.wall)


class BuildCacheTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.clock = FakeClock()
        self.source = FakeSource(self.clock)
        self.cache = self.make_cache()

    def make_cache(self):
        return BuildCache(self.temp.name, source=self.source, clock=lambda: self.clock.now,
                          wall_clock=lambda: self.clock.wall)

    def step(self, cache=None):
        """Executa um turno determinístico do worker, sem rede nem espera real."""
        cache = cache or self.cache
        with cache._lock:
            task = cache._next_task()
            cache._current = task
        if task is None:
            return None
        try:
            cache._perform(task)
        except Exception as error:
            cache._record_failure(task, error)
        finally:
            with cache._lock:
                cache._current = None
                cache._next_start = self.clock.now + cache._interval
            cache._persist_progress()
        return task

    def drain(self, cache=None, limit=30):
        cache = cache or self.cache
        for _ in range(limit):
            task = self.step(cache)
            self.clock.advance(2)
            if task is None:
                return
        self.fail('A fila sintética não terminou dentro do limite.')

    def test_constructor_catalog_fetch_and_request_never_call_source(self):
        self.assertIsNone(self.cache._thread)
        with self.assertRaisesRegex(BuildSourceError, 'catálogo local'):
            self.cache.catalog()
        with self.assertRaisesRegex(BuildSourceError, 'cache local'):
            self.cache.fetch(238, 'MID')
        self.cache.request(238, 'MID')
        self.cache.status()
        self.assertEqual(self.source.calls, [])

    def test_cached_build_reads_only_ram_and_returns_an_independent_snapshot(self):
        self.drain()
        before_calls = copy.deepcopy(self.source.calls)
        generation, wake = self.cache._generation, self.cache._wake.is_set()
        with patch.object(self.cache, 'request', side_effect=AssertionError('queued work')), \
                patch.object(self.cache, '_roll_day', side_effect=AssertionError('mutated day')), \
                patch.object(self.cache, '_read', side_effect=AssertionError('disk read')), \
                patch.object(self.cache, '_atomic', side_effect=AssertionError('disk write')):
            value = self.cache.cached_build('Zed', 'MID')
        self.assertEqual(value['champion']['id'], 238)
        self.assertFalse(value['cache']['stale'])
        value['item_builds'][0]['core_ids'].clear()
        self.assertTrue(self.cache.cached_build('Zed', 'MID')['item_builds'][0]['core_ids'])
        self.assertEqual(self.source.calls, before_calls)
        self.assertEqual((self.cache._generation, self.cache._wake.is_set()), (generation, wake))

    def test_cached_build_never_falls_back_to_another_role_or_invalid_id(self):
        self.drain()
        for name, role, identifier in [('Zed', 'TOP', None), ('Zed', 'AUTO', None),
                                        ('Unknown', 'MID', None), ('Zed', 'MID', True),
                                        ('Zed', 'MID', 0), ('Zed', 'MID', '238')]:
            with self.subTest(name=name, role=role, identifier=identifier):
                self.assertIsNone(self.cache.cached_build(name, role, identifier))
        self.assertEqual(self.cache.cached_build('Nome não usado', 'MID', 238)['champion']['id'], 238)

    def test_cached_build_matches_public_aliases_and_rejects_ambiguous_names(self):
        self.drain()
        nunu = {'id': 20, 'key': 'Nunu', 'name': 'Nunu e Willump'}
        self.cache._catalog.append(nunu)
        self.cache._entries[(20, 'JUNGLE')] = self.cache._wrap(preview(nunu, 'JUNGLE', self.clock.wall))
        self.assertEqual(self.cache.cached_build('Nunu & Willump', 'JUNGLE')['champion']['id'], 20)
        self.cache._catalog[1]['name'] = 'Zed'
        self.assertIsNone(self.cache.cached_build('Zed', 'MID'))
        self.assertEqual(self.cache.cached_build('Zed', 'MID', 238)['champion']['id'], 238)

    def test_cached_build_reports_age_without_rolling_or_scheduling_the_new_day(self):
        self.drain()
        day, generation = self.cache._day, self.cache._generation
        self.clock.advance(86_400)
        value = self.cache.cached_build('Zed', 'MID')
        self.assertTrue(value['cache']['stale'])
        self.assertGreaterEqual(value['cache']['age_seconds'], 86_400)
        self.assertEqual((self.cache._day, self.cache._generation), (day, generation))

    def test_cached_build_rejects_an_inconsistent_target_or_timestamp(self):
        self.drain()
        original = copy.deepcopy(self.cache._entries[(238, 'MID')])
        for changes in ({'role': 'TOP'}, {'champion': {'id': 1}}, {'source': 'Unknown'}):
            with self.subTest(changes=changes):
                self.cache._entries[(238, 'MID')] = copy.deepcopy(original)
                self.cache._entries[(238, 'MID')]['data'].update(changes)
                self.assertIsNone(self.cache.cached_build('Zed', 'MID'))
        self.cache._entries[(238, 'MID')] = original
        self.cache._entries[(238, 'MID')]['cached_at'] = 'invalid'
        self.assertIsNone(self.cache.cached_build('Zed', 'MID'))

    def test_startup_zed_priority_then_manifest_and_only_published_pairs(self):
        self.drain()
        self.assertEqual([task for task, _ in self.source.calls], ['catalog', (238, 'MID'), 'availability', (1, 'TOP')])
        status = self.cache.status()
        self.assertEqual((status['state'], status['total'], status['completed'], status['pending']), ('ready', 2, 2, 0))
        self.assertEqual(status['ready_count'], 2)
        for before, after in zip(self.source.calls, self.source.calls[1:]):
            self.assertGreaterEqual(after[1] - before[1], 2)

    def test_status_has_fixed_public_shape_and_no_identity(self):
        status = self.cache.status()
        self.assertEqual(set(status), {'state', 'catalog_count', 'ready_count', 'total', 'completed',
                                       'failed', 'pending', 'updated_at', 'message'})
        for key in ('catalog_count', 'ready_count', 'total', 'completed', 'failed', 'pending'):
            self.assertIs(type(status[key]), int)
        self.assertIsNone(status['updated_at'])

    def test_manual_offmeta_does_not_scan_all_roles_for_champions_absent_from_manifest(self):
        self.source.champions.append({'id': 103, 'key': 'Ahri', 'name': 'Ahri'})
        self.step()
        self.cache.request(1, 'MID')
        self.clock.advance(2)
        self.drain()
        fetched = {task for task, _ in self.source.calls if isinstance(task, tuple)}
        self.assertEqual(fetched, {(238, 'MID'), (1, 'TOP'), (1, 'MID')})
        self.assertNotIn((238, 'SUPPORT'), fetched)
        self.assertNotIn((1, 'JUNGLE'), fetched)

    def test_unfinished_round_resumes_after_restart_without_redownloading_success(self):
        self.step()
        self.clock.advance(2)
        self.step()
        self.source.calls.clear()
        restarted = self.make_cache()
        self.assertEqual(restarted.fetch(238, 'MID')['champion']['id'], 238)
        self.drain(restarted)
        self.assertEqual([task for task, _ in self.source.calls], ['availability', (1, 'TOP')])

    def test_completed_round_survives_restart_and_reads_return_copies(self):
        self.drain()
        self.source.calls.clear()
        restarted = self.make_cache()
        self.assertEqual(restarted.status()['state'], 'ready')
        value = restarted.fetch(238, 'MID')
        value['rune_pages'][0]['selected_perk_ids'][0] = 1
        catalog = restarted.catalog()
        catalog[0]['name'] = 'modified'
        self.assertEqual(restarted.fetch(238, 'MID')['rune_pages'][0]['selected_perk_ids'][0], 8005)
        self.assertEqual(restarted.catalog()[0]['name'], 'Zed')
        self.assertIsNone(self.step(restarted))
        self.assertEqual(self.source.calls, [])

    def test_daily_rollover_returns_last_success_honestly_without_waiting_for_network(self):
        self.drain()
        previous = self.cache.fetch(238, 'MID')
        self.clock.advance(86400)
        count = len(self.source.calls)
        value = self.cache.fetch(238, 'MID')
        self.assertTrue(value['cache']['stale'])
        self.assertTrue(value['cache']['refreshing'])
        self.assertGreaterEqual(value['cache']['age_seconds'], 86400)
        self.assertEqual(value['retrieved_at'], previous['retrieved_at'])
        self.assertIsNone(value['patch'])
        self.assertEqual(value['source_trend_version'], '16.21')
        self.assertEqual(len(self.source.calls), count)
        self.assertEqual(self.cache.status()['completed'], 0)
        self.drain()
        self.assertFalse(self.cache.fetch(238, 'MID')['cache']['stale'])

    def test_force_refreshes_selected_pair_while_normal_request_does_not_repeat_today(self):
        self.drain()
        self.source.calls.clear()
        self.cache.request(238, 'MID')
        self.assertIsNone(self.step())
        self.cache.request(238, 'MID', force=True)
        self.assertEqual(self.step(), ('build', (238, 'MID')))
        self.assertEqual([task for task, _ in self.source.calls], [(238, 'MID')])

    def test_permanent_failure_preserves_stale_success_and_never_marks_success(self):
        self.drain()
        previous = self.cache.fetch(238, 'MID')
        self.clock.advance(86400)
        self.source.errors[(238, 'MID')] = BuildSourceError('PRIVATE_TOKEN account=private')
        self.step()
        self.clock.advance(2)
        self.step()
        value = self.cache.fetch(238, 'MID')
        self.assertTrue(value['cache']['stale'])
        self.assertFalse(value['cache']['refreshing'])
        self.assertIsNotNone(value['cache']['last_error'])
        self.assertEqual(value['retrieved_at'], previous['retrieved_at'])
        self.assertNotIn((238, 'MID'), self.cache._done)
        self.assertNotIn('PRIVATE', json.dumps(value))
        self.assertNotIn('PRIVATE', (Path(self.temp.name) / 'build-cache/progress.json').read_text(encoding='utf-8'))

    def test_transient_retries_are_bounded_and_terminal_failure_not_requeued_by_polling(self):
        self.source.champions = self.source.champions[:1]
        self.source.pairs = self.source.pairs[:1]
        self.source.errors[(238, 'MID')] = BuildSourceError('temporary', transient=True)
        self.step()
        self.clock.advance(2)
        self.step()
        self.clock.advance(2)
        self.step()
        for _ in range(MAX_ATTEMPTS - 1):
            self.clock.advance(30)
            self.step()
        attempts = [task for task, _ in self.source.calls if task == (238, 'MID')]
        self.assertEqual(len(attempts), MAX_ATTEMPTS)
        for _ in range(5):
            with self.assertRaises(BuildSourceError):
                self.cache.fetch(238, 'MID')
            self.clock.advance(100)
            self.assertIsNone(self.step())

    def test_retry_after_pauses_entire_source_and_survives_restart_or_force(self):
        self.source.errors[(238, 'MID')] = BuildSourceError('rate limited', transient=True, retry_after=60)
        self.step()
        self.clock.advance(2)
        self.step()
        count = len(self.source.calls)
        self.cache.request(1, 'MID', force=True)
        self.clock.advance(59)
        self.assertIsNone(self.step())
        restarted = self.make_cache()
        self.assertIsNone(self.step(restarted))
        self.assertEqual(len(self.source.calls), count)
        self.clock.advance(1)
        self.assertIsNotNone(self.step(restarted))

    def test_manifest_failure_does_not_trigger_blind_scan_but_manual_pair_can_continue(self):
        self.source.errors['availability'] = BuildSourceError('temporary', transient=True, retry_after=60)
        self.step()
        self.clock.advance(2)
        self.step()
        self.clock.advance(2)
        self.step()
        self.assertEqual(self.cache.status()['total'], 1)
        self.cache.request(1, 'MID')
        self.clock.advance(60)
        self.step()
        self.assertIn(((1, 'MID'), self.clock.now), self.source.calls)
        self.assertNotIn((1, 'JUNGLE'), [task for task, _ in self.source.calls])

    def test_empty_manifest_is_not_treated_as_permission_for_all_roles(self):
        self.source.pairs = []
        self.drain()
        self.assertEqual(self.cache.status()['total'], 1)
        self.assertEqual([task for task, _ in self.source.calls if isinstance(task, tuple)], [(238, 'MID')])

    def test_malformed_entry_is_quarantined_without_losing_valid_other_entry(self):
        self.drain()
        folder = Path(self.temp.name) / 'build-cache/entries'
        broken = folder / '1-TOP.json'
        original = b'{"private_account":"PRIVATE"}'
        broken.write_bytes(original)
        restarted = self.make_cache()
        self.assertEqual(restarted.fetch(238, 'MID')['champion']['id'], 238)
        with self.assertRaises(BuildSourceError):
            restarted.fetch(1, 'TOP')
        copies = list(folder.glob('1-TOP.json.invalid-*.bak'))
        self.assertEqual(len(copies), 1)
        self.assertEqual(copies[0].read_bytes(), original)
        self.assertFalse(broken.exists())

    def test_wrong_target_url_identity_boolean_runes_and_nan_are_not_importable(self):
        self.step()
        mutations = [lambda value: value.update(role='TOP'),
                     lambda value: value.update(source_url='https://evil.invalid/'),
                     lambda value: value['champion'].update(riot_id='PRIVATE'),
                     lambda value: value['rune_pages'][0]['selected_perk_ids'].__setitem__(0, True),
                     lambda value: value['item_builds'][0].update(pick_rate=float('nan'))]
        folder = Path(self.temp.name) / 'build-cache/entries'
        folder.mkdir(exist_ok=True)
        for index, mutate in enumerate(mutations):
            value = preview(self.source.champions[0], 'MID', self.clock.wall)
            mutate(value)
            (folder / '238-MID.json').write_text(json.dumps(self.cache._wrap(value)), encoding='utf-8')
            restarted = self.make_cache()
            with self.assertRaises(BuildSourceError):
                restarted.fetch(238, 'MID')
            self.assertEqual(len(list(folder.glob('238-MID.json.invalid-*.bak'))), index + 1)

    def test_oversized_file_is_rejected_before_json_parsing(self):
        folder = Path(self.temp.name) / 'build-cache/entries'
        folder.mkdir(parents=True)
        (folder / '238-MID.json').write_bytes(b'x' * (MAX_ENTRY_BYTES + 1))
        with patch('build_cache.json.loads') as parse:
            restarted = self.make_cache()
        parse.assert_not_called()
        self.assertEqual(restarted.status()['ready_count'], 0)
        self.assertEqual(len(list(folder.glob('*.invalid-*.bak'))), 1)

    def test_atomic_replace_failure_keeps_previous_disk_and_ram_success(self):
        self.drain()
        path = Path(self.temp.name) / 'build-cache/entries/238-MID.json'
        before = path.read_bytes()
        previous = self.cache.fetch(238, 'MID')['retrieved_at']
        self.clock.advance(20)
        self.cache.request(238, 'MID', force=True)
        with patch('build_cache.os.replace', side_effect=OSError('PRIVATE_TOKEN')):
            self.step()
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(self.cache.fetch(238, 'MID')['retrieved_at'], previous)
        self.assertEqual(list(path.parent.glob('*.tmp')), [])

    def test_repeated_idle_turns_do_not_rewrite_progress(self):
        self.drain()
        with patch.object(self.cache, '_atomic', wraps=self.cache._atomic) as write:
            for _ in range(4):
                self.cache._persist_progress()
        write.assert_not_called()

    def test_real_worker_reads_stay_fast_while_provider_is_blocked(self):
        self.drain()
        restarted = self.make_cache()
        self.source.block = (238, 'MID')
        restarted.request(238, 'MID', force=True)
        restarted.start()
        try:
            self.assertTrue(self.source.entered.wait(timeout=1))
            started = time.monotonic()
            value = restarted.fetch(238, 'MID')
            catalog = restarted.catalog()
            status = restarted.status()
            self.assertLess(time.monotonic() - started, 0.1)
            self.assertTrue(value['cache']['refreshing'])
            self.assertEqual(len(catalog), 2)
            self.assertIn(status['state'], ('updating', 'partial'))
        finally:
            restarted._stop.set()
            self.source.release.set()
            restarted.close()
        self.assertFalse(restarted._thread.is_alive())

    def test_invalid_requests_do_not_contact_source_or_persist_identity(self):
        for champion, role in [(True, 'MID'), (238, []), (238, 'AUTO'), ('238', 'MID'), (10001, 'MID')]:
            with self.assertRaises(BuildSourceError):
                self.cache.fetch(champion, role)
        with self.assertRaises(BuildSourceError):
            self.cache.request(force='yes')
        self.assertEqual(self.source.calls, [])

    def test_catalog_roles_merge_published_and_cached_without_network_or_assuming_all_roles(self):
        self.drain()
        self.source.calls.clear()
        catalog = self.cache.catalog()
        self.assertEqual(catalog[0]['available_roles'], ['MID'])
        self.assertEqual(catalog[0]['cached_roles'], ['MID'])
        self.assertEqual(catalog[1]['available_roles'], ['TOP'])
        self.assertEqual(catalog[1]['cached_roles'], ['TOP'])
        catalog[0]['available_roles'].append('SUPPORT')
        self.assertEqual(self.cache.catalog()[0]['available_roles'], ['MID'])
        self.assertEqual(self.source.calls, [])

    def test_summary_additional_role_is_queued_and_survives_restart_with_old_entries(self):
        original = self.source.fetch
        def fetch(identifier, role):
            value = original(identifier, role)
            if identifier == 238:
                value['available_roles'] = ['MID', 'JUNGLE']
            return value
        self.source.fetch = fetch
        self.drain()
        fetched = {task for task, _ in self.source.calls if isinstance(task, tuple)}
        self.assertEqual(fetched, {(238, 'MID'), (238, 'JUNGLE'), (1, 'TOP')})
        self.assertNotIn((238, 'TOP'), fetched)
        restarted = self.make_cache()
        self.assertEqual(restarted.catalog()[0]['available_roles'], ['JUNGLE', 'MID'])
        self.assertEqual(restarted.catalog()[0]['cached_roles'], ['JUNGLE', 'MID'])
        self.assertEqual(restarted.fetch(238, 'MID')['available_roles'], ['MID', 'JUNGLE'])
        self.assertEqual(restarted.fetch(1, 'TOP')['available_roles'], [])
        self.assertEqual(list((Path(self.temp.name) / 'build-cache/entries').glob('*.invalid-*')), [])

    def test_invalid_role_metadata_is_quarantined_not_queued(self):
        self.drain()
        folder = Path(self.temp.name) / 'build-cache/entries'
        for index, roles in enumerate((['AUTO'], ['MID', 'MID'], [True], 'MID', ['MID'] * 6)):
            value = preview(self.source.champions[0], 'MID', self.clock.wall)
            value['available_roles'] = roles
            (folder / '238-MID.json').write_text(json.dumps(self.cache._wrap(value)), encoding='utf-8')
            restarted = self.make_cache()
            self.assertEqual(restarted.catalog()[0]['cached_roles'], [])
            with self.assertRaises(BuildSourceError):
                restarted.fetch(238, 'MID')
            self.assertEqual(len(list(folder.glob('238-MID.json.invalid-*.bak'))), index + 1)


if __name__ == '__main__':
    unittest.main()
