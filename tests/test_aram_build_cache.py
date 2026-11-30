"""Async ARAM cache using only temp directories and deterministic public fixtures."""
import copy
import json
from pathlib import Path
import stat
import tempfile
import threading
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from aram_build_cache import AramBuildCache, _data, _safe_path
from build_source import BuildSourceError
from test_aram_build_source import champion, data


class Clock:
    def __init__(self): self.mono, self.wall = 100., 1_792_886_400.
    def advance(self, seconds): self.mono += seconds; self.wall += seconds


class Source:
    def __init__(self):
        self.calls = []; self.failure = None; self.entered = threading.Event(); self.with_runes = False
    def catalog(self):
        self.calls.append(('catalog',)); self.entered.set()
        return [champion(), champion(2, 'Olaf', 'Olaf')]
    def fetch(self, identifier, role='ARAM'):
        self.calls.append((identifier, role))
        if self.failure is not None: raise self.failure
        return data(identifier, 'Vladimir' if identifier == 8 else 'Olaf', 'Vladimir' if identifier == 8 else 'Olaf', with_runes=self.with_runes)


class AramCacheTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.clock = Clock(); self.source = Source()
        self.cache = self.make()
    def tearDown(self): self.cache.close(); self.tmp.cleanup()
    def make(self):
        return AramBuildCache(self.tmp.name, self.source, clock=lambda: self.clock.mono,
                              wall_clock=lambda: self.clock.wall, interval=3)
    def load_vladimir(self):
        self.assertTrue(self.cache.step()); self.cache.request(8); self.clock.advance(3)
        self.assertTrue(self.cache.step()); return self.cache.cached_build('Vladimir')

    def test_rune_pages_roundtrip_in_version_two_without_losing_items(self):
        self.source.with_runes = True
        first = self.load_vladimir()
        self.assertTrue(first['cache']['runes_checked'])
        self.assertEqual(first['rune_pages'][0]['selected_perk_ids'][0], 8128)
        path = Path(self.tmp.name) / 'aram-build-cache/entries/8.json'
        self.assertEqual(json.loads(path.read_text(encoding='utf-8'))['version'], 2)
        other = self.make()
        try:
            result = other.cached_build('Vladimir')
            self.assertEqual(result['rune_pages'], first['rune_pages'])
            self.assertEqual(result['item_builds'], first['item_builds'])
            result['rune_pages'][0]['selected_perk_ids'].clear()
            self.assertEqual(len(other.cached_build('Vladimir')['rune_pages'][0]['selected_perk_ids']), 9)
        finally: other.close()

    def test_legacy_items_remain_available_but_queue_a_same_day_rune_refresh(self):
        first = self.load_vladimir()
        path = Path(self.tmp.name) / 'aram-build-cache/entries/8.json'
        old = json.loads(path.read_text(encoding='utf-8')); old['version'] = 1
        path.write_text(json.dumps(old),encoding='utf-8'); before = path.read_bytes()
        other = self.make()
        try:
            pending = other.cached_build('Vladimir')
            self.assertEqual(pending['item_builds'], first['item_builds'])
            self.assertEqual(pending['rune_pages'], [])
            self.assertFalse(pending['cache']['runes_checked'])
            self.assertTrue(pending['cache']['refreshing'])
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(list(path.parent.glob('8.json.invalid-*')), [])
            self.source.with_runes = True; other.request(8)
            self.assertTrue(other.step())
            refreshed = other.cached_build('Vladimir')
            self.assertTrue(refreshed['cache']['runes_checked'])
            self.assertTrue(refreshed['rune_pages'])
            self.assertEqual(refreshed['item_builds'], first['item_builds'])
            self.assertEqual(json.loads(path.read_text(encoding='utf-8'))['version'], 2)
        finally: other.close()

    def test_version_two_absence_is_checked_and_does_not_fake_or_repeat_a_page(self):
        result = self.load_vladimir()
        self.assertEqual(result['rune_pages'], []); self.assertTrue(result['cache']['runes_checked'])
        other = self.make()
        try:
            self.assertTrue(other.cached_build('Vladimir')['cache']['runes_checked'])
            self.assertNotIn(8, other._queued)
        finally: other.close()

    def test_legacy_schema_cannot_claim_to_contain_unrequested_runes(self):
        self.source.with_runes = True; self.load_vladimir()
        path = Path(self.tmp.name) / 'aram-build-cache/entries/8.json'
        old = json.loads(path.read_text(encoding='utf-8')); old['version'] = 1
        path.write_text(json.dumps(old),encoding='utf-8'); other = self.make()
        try:
            self.assertIsNone(other.cached_build('Vladimir'))
            self.assertTrue(list(path.parent.glob('8.json.invalid-*')))
        finally: other.close()

    def test_aram_rune_cache_rejects_foreign_provenance_invalid_layout_and_stats(self):
        for change in ('rift','native','url','style','boolean','perks','duplicate','names','sample','fields'):
            value = data(with_runes=True); page = value['rune_pages'][0]
            if change == 'rift': page['requested_filters']['game_mode'] = 'ranked'
            elif change == 'native': page['source_kind'] = 'riot_client'
            elif change == 'url': page['source_url'] = 'https://op.gg/lol/champions/vladimir/build/mid'
            elif change == 'style': page['sub_style_id'] = page['primary_style_id']
            elif change == 'boolean': page['primary_style_id'] = True
            elif change == 'perks': page['selected_perk_ids'].pop()
            elif change == 'duplicate': page['selected_perk_ids'][4] = page['selected_perk_ids'][0]
            elif change == 'names': page['names'].pop()
            elif change == 'sample': page['wins'] = page['sample_games'] + 1
            else: page['account'] = 'not allowed'
            with self.subTest(change=change), self.assertRaises(ValueError): _data(value, 8)

    def test_runeful_cache_retains_last_good_pages_and_builds_after_source_failure(self):
        self.source.with_runes = True; first = self.load_vladimir(); self.clock.advance(86400)
        self.cache.step(); self.cache.request(8); self.clock.advance(3)
        self.source.failure = BuildSourceError('Runas inválidas.', transient=False)
        self.cache.step(); result = self.cache.cached_build('Vladimir')
        self.assertEqual(result['rune_pages'], first['rune_pages'])
        self.assertEqual(result['item_builds'], first['item_builds'])
        self.assertTrue(result['cache']['runes_checked']); self.assertTrue(result['cache']['stale'])

    def test_rune_only_response_is_cached_without_fabricating_items(self):
        value = data(with_runes=True); value['item_builds'] = []
        self.assertEqual(_data(value,8)['item_builds'], [])
        value['rune_pages'] = []
        with self.assertRaises(ValueError): _data(value,8)

    def test_worker_fetches_aram_and_persists_separate_validated_mode(self):
        result = self.load_vladimir()
        self.assertEqual(result['mode'], 'ARAM'); self.assertEqual(result['role'], 'ARAM')
        self.assertEqual(self.source.calls, [('catalog',), (8, 'ARAM')])
        path = Path(self.tmp.name) / 'aram-build-cache/entries/8.json'
        wrapped = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(wrapped['mode'], 'ARAM')
        self.assertFalse((Path(self.tmp.name) / 'build-cache').exists())

    def test_lookup_is_only_ram_deepcopy_and_does_not_queue_or_refresh(self):
        self.load_vladimir(); before = (copy.deepcopy(self.source.calls), self.cache.status()['pending'])
        with patch.object(self.cache, '_read', side_effect=AssertionError('disk read')), \
                patch.object(self.cache, '_write', side_effect=AssertionError('disk write')):
            self.clock.advance(86400)
            result = self.cache.cached_build('Vladimir'); result['item_builds'].clear()
            self.assertTrue(self.cache.cached_build('Vladimir')['cache']['stale'])
            self.assertTrue(self.cache.cached_build('', 'ARAM', 8)['item_builds'])
        self.assertEqual(before, (self.source.calls, self.cache.status()['pending']))

    def test_restart_loads_offline_and_does_not_refresh_fresh_entry(self):
        self.load_vladimir(); calls = copy.deepcopy(self.source.calls)
        other = self.make()
        try:
            self.assertEqual(other.cached_build('Vladimir')['champion']['id'], 8)
            self.assertEqual(self.source.calls, calls)
            before = other.status()['pending']; other.request(8)
            self.assertEqual(other.status()['pending'], before)
        finally: other.close()

    def test_fetch_schedules_without_synchronous_network(self):
        with self.assertRaises(BuildSourceError): self.cache.fetch(8)
        self.assertEqual(self.source.calls, [])
        self.assertEqual(self.cache.status()['pending'], 1)
        self.cache.request(8)
        self.assertEqual(self.cache.status()['pending'], 1)

    def test_request_priority_precedes_background_champions(self):
        self.cache.step(); self.cache.request_name('Olaf'); self.clock.advance(3)
        self.cache.step(); self.assertEqual(self.source.calls[-1], (2, 'ARAM'))

    def test_invalid_role_id_or_unmatched_name_cannot_fall_back_to_ranked(self):
        self.load_vladimir()
        for identifier in (True, 0, '8', 10001, 99):
            with self.subTest(identifier=identifier), self.assertRaises(BuildSourceError): self.cache.request(identifier)
        with self.assertRaises(BuildSourceError): self.cache.fetch(8, 'MID')
        self.assertIsNone(self.cache.cached_build('Vladimir', 'MID'))
        self.assertIsNone(self.cache.cached_build('Olaf'))
        self.assertIsNone(self.cache.cached_build('', 'ARAM', True))

    def test_daily_refresh_is_started_by_worker_not_lookup(self):
        self.load_vladimir(); self.clock.advance(86400)
        self.assertTrue(self.cache.cached_build('Vladimir')['cache']['stale'])
        self.assertTrue(self.cache.step()); self.assertEqual(self.source.calls[-1], ('catalog',))
        self.cache.request(8); self.clock.advance(3); self.cache.step()
        self.assertFalse(self.cache.cached_build('Vladimir')['cache']['stale'])

    def test_transient_failure_retries_and_honors_retry_after_even_with_force(self):
        self.cache.step(); self.cache.request(8); self.clock.advance(3)
        self.source.failure = BuildSourceError('temporário', transient=True, retry_after=120)
        self.assertTrue(self.cache.step()); self.cache.request(8, force=True)
        count = len(self.source.calls); self.clock.advance(119)
        self.assertFalse(self.cache.step()); self.assertEqual(len(self.source.calls), count)
        self.source.failure = None; self.clock.advance(1)
        self.assertTrue(self.cache.step()); self.assertIsNotNone(self.cache.cached_build('Vladimir'))

    def test_retry_after_is_preserved_across_restart(self):
        self.cache.step(); self.cache.request(8); self.clock.advance(3)
        self.source.failure = BuildSourceError('temporário', transient=True, retry_after=120)
        self.cache.step(); other = self.make()
        try:
            self.source.failure = None; other.request(8, force=True)
            self.assertFalse(other.step()); self.clock.advance(120)
            self.assertTrue(other.step())
        finally: other.close()

    def test_last_valid_data_remains_available_after_refresh_failure(self):
        original = self.load_vladimir(); self.clock.advance(86400)
        self.cache.step(); self.cache.request(8); self.clock.advance(3)
        self.source.failure = BuildSourceError('temporário', transient=True)
        self.cache.step(); result = self.cache.cached_build('Vladimir')
        self.assertEqual(result['item_builds'], original['item_builds'])
        self.assertTrue(result['cache']['stale'])

    def test_terminal_failure_is_bounded_and_manual_force_does_not_ignore_delay(self):
        self.cache.step(); self.cache.request(8); self.clock.advance(3)
        self.source.failure = BuildSourceError('temporário', transient=True)
        for delay in (30, 60):
            self.cache.request(8); self.cache.step(); self.clock.advance(delay)
        self.cache.request(8); self.cache.step()
        self.assertTrue(self.cache._failures[8]['terminal'])
        failed_calls = sum(call == (8, 'ARAM') for call in self.source.calls)
        self.assertEqual(failed_calls, 3)
        self.cache.request(8, force=True); self.source.failure = None
        self.cache.step()  # Other background champions may proceed meanwhile.
        self.clock.advance(119); self.cache.step()
        self.assertEqual(sum(call == (8, 'ARAM') for call in self.source.calls), 3)
        self.clock.advance(3); self.assertTrue(self.cache.step())
        self.assertIsNotNone(self.cache.cached_build('Vladimir'))

    def test_ranked_or_unknown_schema_cache_is_quarantined_not_loaded(self):
        self.load_vladimir(); path = Path(self.tmp.name) / 'aram-build-cache/entries/8.json'
        wrapped = json.loads(path.read_text(encoding='utf-8')); wrapped['data']['mode'] = 'RIFT'
        path.write_text(json.dumps(wrapped), encoding='utf-8'); other = self.make()
        try:
            self.assertIsNone(other.cached_build('Vladimir'))
            self.assertTrue(list(path.parent.glob('8.json.invalid-*')))
        finally: other.close()

    def test_invalid_public_data_rejects_extra_fields_and_statistics(self):
        for change in ('mode', 'account', 'boolean', 'wins', 'url'):
            value = data()
            if change == 'mode': value['role'] = 'MID'
            elif change == 'account': value['puuid'] = 'not allowed'
            elif change == 'boolean': value['item_builds'][0]['core_ids'][0] = True
            elif change == 'wins': value['item_builds'][0]['wins'] = 1000
            else: value['source_url'] = 'https://example.com/'
            with self.subTest(change=change), self.assertRaises(ValueError): _data(value, 8)

    def test_atomic_failure_keeps_previous_file_and_reports_storage_problem(self):
        self.load_vladimir(); path = Path(self.tmp.name) / 'aram-build-cache/catalog.json'; before = path.read_bytes()
        with patch('aram_build_cache.os.replace', side_effect=OSError('locked')):
            self.assertFalse(self.cache._write('catalog.json', [champion(2, 'Olaf', 'Olaf')]))
        self.assertEqual(path.read_bytes(), before); self.assertTrue(self.cache._persistence_error)
        self.assertEqual(list(path.parent.glob('*.tmp-*')), [])

    def test_reparse_or_symlink_paths_are_not_followed_or_quarantined(self):
        self.load_vladimir(); path = Path(self.tmp.name) / 'aram-build-cache/catalog.json'; before = path.read_bytes()
        with patch('aram_build_cache._safe_path', return_value=False):
            self.assertFalse(self.cache._write('catalog.json', []))
            self.assertIsNone(self.cache._read(path, 100000)); self.cache._quarantine(path)
        self.assertEqual(path.read_bytes(), before)
        info = SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=0x400)
        with patch.object(Path, 'lstat', return_value=info): self.assertFalse(_safe_path(path))

    def test_start_is_idempotent_and_close_stops_single_worker(self):
        self.cache.start(); worker = self.cache._thread; self.cache.start()
        self.assertIs(worker, self.cache._thread); self.assertTrue(self.source.entered.wait(1))
        self.cache.close(); self.assertFalse(worker.is_alive())


if __name__ == '__main__': unittest.main()
