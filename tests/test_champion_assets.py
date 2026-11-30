"""Public icon cache tests use temporary directories and deterministic transport."""
import copy
import http.client
import json
import os
from pathlib import Path
import stat
import tempfile
import threading
import unittest
from unittest.mock import MagicMock, patch
from types import SimpleNamespace

import champion_assets as module
from champion_assets import ChampionAssets, ChampionAssetsError
from tests.test_item_assets import png


def catalog():
    return {'data': {key: {'id': key, 'key': str(champion_id), 'name': name,
                           'image': {'full': key + '.png'}, 'unused': 'DO_NOT_PERSIST'}
                     for champion_id, key, name in [(1, 'Annie', 'Annie'),
                                                     (54, 'Malphite', 'Malphite'),
                                                     (99, 'Lux', 'Lux')]}}


class Source:
    def __init__(self):
        self.version, self.value, self.calls = '16.21.1', catalog(), []
        self.offline, self.image, self.hook = False, png(), None

    def __call__(self, path, limit):
        self.calls.append(path)
        if self.hook:
            self.hook()
        if self.offline:
            raise OSError('PRIVATE_TOKEN_AND_PATH')
        if path == '/api/versions.json':
            return json.dumps([self.version]).encode()
        if path.endswith('/data/pt_BR/champion.json'):
            return json.dumps(self.value).encode()
        return self.image


class ChampionCacheTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.source, self.now = Source(), 2_000_000
        self.service = self.make()

    def make(self):
        service = ChampionAssets(self.tmp.name, fetcher=self.source, clock=lambda: self.now)
        service._pace = MagicMock()
        self.addCleanup(service.close)
        return service

    def warm(self, service=None):
        service = service or self.service
        for _ in range(4):
            service.step()

    def test_all_catalog_icons_are_prewarmed_without_any_http_request(self):
        self.warm()
        status = self.service.status()
        self.assertEqual((status['state'], status['ready'], status['total']), ('ready', 3, 3))
        self.assertEqual(status['version'], '16.21.1')
        self.assertEqual(len([path for path in self.source.calls if path.endswith('.png')]), 3)
        self.assertEqual(self.service.icon(54), (png(), 'image/png'))
        self.assertTrue(all(row['icon'] == '/assets/game/champion/' + str(row['id']) + '.png'
                            for row in status['champions']))

    def test_status_and_request_only_use_memory_and_status_is_a_copy(self):
        self.warm()
        with patch.object(self.service, '_read', side_effect=AssertionError('disk')), \
                patch.object(self.service, '_fetcher', side_effect=AssertionError('network')):
            value = self.service.status()
            self.service.request([1, 99])
            value['champions'][0]['name'] = 'CHANGED'
            self.assertEqual(self.service.status()['champions'][0]['name'], 'Annie')

    def test_public_catalog_only_is_persisted_and_preferences_are_untouched(self):
        marker = Path(self.tmp.name) / 'settings.json'
        marker.write_bytes(b'KEEP')
        self.warm()
        text = (self.service.directory / 'catalog.json').read_text(encoding='utf-8')
        self.assertNotIn('unused', text)
        self.assertNotIn('DO_NOT_PERSIST', text)
        self.assertEqual(marker.read_bytes(), b'KEEP')
        self.assertEqual(list(self.service.directory.glob('*.tmp')), [])

    def test_restart_uses_fresh_cache_with_no_network(self):
        self.warm()
        self.source.offline = True
        self.source.calls.clear()
        restarted = self.make()
        self.warm(restarted)
        self.assertEqual(restarted.icon(99), (png(), 'image/png'))
        self.assertEqual(restarted.status()['ready'], 3)
        self.assertEqual(self.source.calls, [])

    def test_legacy_v1_catalog_remains_usable_offline_without_rewriting(self):
        self.warm()
        path = self.service.directory / 'catalog.json'
        value = json.loads(path.read_text(encoding='utf-8'))
        value['schema'] = 1
        value.pop('fallbacks')
        path.write_text(json.dumps(value), encoding='utf-8')
        original = path.read_bytes()
        self.source.offline = True
        restarted = self.make()
        self.warm(restarted)
        self.assertEqual(restarted.icon(99), (png(), 'image/png'))
        self.assertEqual(path.read_bytes(), original)

    def test_expired_cache_survives_failed_refresh_and_restart(self):
        self.warm()
        original = (self.service.directory / 'catalog.json').read_bytes()
        self.now += module.CATALOG_AGE + 1
        self.source.offline = True
        restarted = self.make()
        self.warm(restarted)
        self.assertEqual(restarted.icon(54), (png(), 'image/png'))
        self.assertEqual(restarted.status()['state'], 'offline')
        self.assertEqual((self.service.directory / 'catalog.json').read_bytes(), original)
        self.assertNotIn('PRIVATE_TOKEN', restarted.status()['message'])

    def test_failed_refresh_does_not_discard_current_icons_or_catalog(self):
        self.warm()
        before = self.service.status()
        self.now += module.CATALOG_AGE + 1
        self.source.value = {'data': {'Bad': {'id': 'Bad', 'key': '../1'}}}
        self.source.version = '16.22.1'
        self.service.step()
        self.assertEqual(self.service.status()['champions'], before['champions'])
        self.assertEqual(self.service.icon(1), (png(), 'image/png'))
        self.assertEqual(self.service.status()['version'], '16.21.1')
        self.assertEqual(self.service.status()['latest_official_version'], '16.22.1')
        self.assertTrue(self.service.status()['new_version_available'])
        self.assertTrue(self.service.status()['version_check_error'])
        restarted = self.make()
        restarted._initialize()
        self.assertEqual(restarted.status()['latest_official_version'], '16.22.1')
        self.assertTrue(restarted.status()['new_version_available'])
        self.assertTrue(restarted.status()['version_check_error'])

    def test_version_status_restores_offline_and_limits_checks(self):
        self.warm()
        status = self.service.status()
        self.assertEqual(status['latest_official_version'], '16.21.1')
        self.assertIsNotNone(status['version_checked_at'])
        self.assertFalse(status['new_version_available'])
        self.source.calls.clear()
        restarted = self.make()
        self.warm(restarted)
        self.assertEqual(self.source.calls, [])
        self.assertEqual(restarted.status()['version_checked_at'], status['version_checked_at'])
        self.now += module.CATALOG_AGE + 1
        self.source.offline = True
        restarted.step()
        self.assertTrue(restarted.status()['version_check_error'])
        self.assertEqual(restarted.status()['latest_official_version'], '16.21.1')
        self.assertEqual(restarted.status()['version_checked_at'], status['version_checked_at'])

    def test_bad_version_metadata_keeps_legacy_catalog(self):
        self.warm()
        (self.service.directory / 'version-status.json').write_text('{"schema":1,"latest":"evil"}', encoding='utf-8')
        restarted = self.make()
        restarted._initialize()
        self.assertEqual(restarted.status()['version'], '16.21.1')
        self.assertEqual(restarted.status()['latest_official_version'], '16.21.1')

    def test_new_patch_gets_distinct_images_and_invalidates_old_memory(self):
        self.warm()
        old_names = set(path.name for path in self.service.directory.glob('champion-*.png'))
        self.now += module.CATALOG_AGE + 1
        self.source.version, self.source.image = '16.22.1', png(2, 1)
        self.warm()
        self.assertEqual(self.service.icon(1), (png(2, 1), 'image/png'))
        self.assertEqual(self.service.status()['version'], '16.22.1')
        names = {path.name for path in self.service.directory.glob('champion-*.png')}
        self.assertTrue(old_names < names)

    def test_on_demand_queue_has_priority_over_background_and_is_bounded(self):
        self.service.request([99, 99, True, -1])
        self.service.step()
        images = [path for path in self.source.calls if path.endswith('.png')]
        self.assertEqual(images, ['/cdn/16.21.1/img/champion/Lux.png'])
        self.service.request(list(range(1000, 2000)))
        self.assertLessEqual(len(self.service._pending), module.MAX_QUEUE)

    def test_invalid_or_unknown_ids_never_request_an_image(self):
        self.warm()
        calls = list(self.source.calls)
        for value in (True, -1, 0, None, '../1', 10_000_000):
            with self.subTest(value=value), self.assertRaises(ChampionAssetsError):
                self.service.icon(value)
        self.service.request([666])
        self.service.step()
        with self.assertRaises(ChampionAssetsError):
            self.service.icon(666)
        self.assertEqual(self.source.calls, calls)

    def test_corrupt_disk_png_is_replaced_only_by_valid_download(self):
        self.warm()
        path = next(self.service.directory.glob('champion-1-*.png'))
        path.write_bytes(b'broken')
        restarted = self.make()
        restarted.step()
        self.assertEqual(restarted.icon(1), (png(), 'image/png'))
        self.assertEqual(path.read_bytes(), png())

    def test_invalid_image_never_enters_memory_or_disk_and_retries_back_off(self):
        self.source.image = b'<svg>bad</svg>'
        self.service.step()
        count = len(self.source.calls)
        self.assertEqual(self.service.status()['ready'], 0)
        self.assertEqual(self.service.status()['state'], 'partial')
        self.assertEqual(list(self.service.directory.glob('*.png')), [])
        with self.assertRaises(ChampionAssetsError):
            self.service.icon(1)
        self.service.request([1])
        self.assertEqual(len(self.source.calls), count)
        self.assertGreater(self.service._retries[1][0], self.now)

    def test_disk_write_failure_keeps_valid_memory_image_and_old_manifest(self):
        with patch.object(self.service, '_persist', return_value=False):
            self.warm()
        self.assertEqual(self.service.icon(99), (png(), 'image/png'))
        self.assertIn('só na memória', self.service.status()['message'])
        self.assertFalse((self.service.directory / 'catalog.json').exists())

    def test_memory_and_disk_budgets_leave_unrelated_files(self):
        self.warm()
        unrelated = self.service.directory / 'do-not-delete.txt'
        unrelated.write_text('KEEP', encoding='utf-8')
        with patch.object(module, 'MAX_MEMORY_ICONS', len(png()) * 2), \
                patch.object(module, 'MAX_DISK_ICONS', len(png()) * 2):
            self.service._prepare(1)
        self.assertLessEqual(sum(len(raw) for raw in self.service._icons.values()), len(png()) * 2)
        self.assertLessEqual(sum(p.stat().st_size for p in self.service.directory.glob('*.png')), len(png()) * 2)
        self.assertEqual(unrelated.read_text(encoding='utf-8'), 'KEEP')

    def test_invalid_manifest_is_not_used_and_is_replaced_by_valid_source(self):
        self.service.directory.mkdir(parents=True)
        path = self.service.directory / 'catalog.json'
        path.write_text('{bad', encoding='utf-8')
        self.service.step()
        self.assertEqual(self.service.status()['total'], 3)
        self.assertEqual(json.loads(path.read_text(encoding='utf-8'))['schema'], 2)

    def test_partial_new_patch_keeps_previous_portrait_for_the_same_champion(self):
        self.warm()
        self.now += module.CATALOG_AGE + 1
        self.source.version, self.source.image = '16.22.1', b'not a PNG'
        self.warm()
        self.assertEqual(self.service.status()['version'], '16.22.1')
        self.assertEqual(self.service.icon(54), (png(), 'image/png'))
        self.assertEqual(self.service.status()['stale_icons'], 3)
        self.assertIn('anteriores', self.service.status()['message'])

    def test_partial_new_patch_restarts_offline_with_valid_previous_portraits(self):
        self.warm()
        self.now += module.CATALOG_AGE + 1
        self.source.version, self.source.image = '16.22.1', b'not a PNG'
        self.warm()
        self.source.offline = True
        restarted = self.make()
        self.warm(restarted)
        self.assertEqual(restarted.status()['version'], '16.22.1')
        self.assertEqual(restarted.icon(99), (png(), 'image/png'))
        self.assertEqual(restarted.status()['stale_icons'], 3)

    def test_successful_new_portrait_replaces_fallback_after_retry(self):
        self.warm()
        self.now += module.CATALOG_AGE + 1
        self.source.version, self.source.image = '16.22.1', b'not a PNG'
        self.warm()
        self.source.image = png(2, 1)
        self.now += 31
        self.warm()
        self.assertEqual(self.service.icon(1), (png(2, 1), 'image/png'))
        self.assertEqual(self.service.status()['stale_icons'], 0)

    def test_changed_canonical_identity_cannot_inherit_previous_portrait(self):
        self.warm()
        self.now += module.CATALOG_AGE + 1
        self.source.version, self.source.image = '16.22.1', b'not a PNG'
        row = self.source.value['data'].pop('Annie')
        row.update(id='Replacement', image={'full': 'Replacement.png'})
        self.source.value['data']['Replacement'] = row
        self.warm()
        with self.assertRaises(ChampionAssetsError):
            self.service.icon(1)
        self.assertEqual(self.service.status()['stale_icons'], 2)

    def test_reparse_directory_or_file_is_never_read_or_replaced(self):
        self.service.directory.mkdir(parents=True)
        target = self.service.directory / 'catalog.json'
        target.write_text('KEEP', encoding='utf-8')
        with patch.object(module, '_is_link', return_value=True):
            self.assertIsNone(self.service._read('catalog.json', 100))
            self.assertFalse(self.service._persist('catalog.json', b'REPLACE'))
        self.assertEqual(target.read_text(encoding='utf-8'), 'KEEP')

    def test_atomic_failure_preserves_committed_catalog(self):
        self.warm()
        path = self.service.directory / 'catalog.json'
        old = path.read_bytes()
        with patch.object(module.os, 'replace', side_effect=OSError('PRIVATE_PATH')):
            self.assertFalse(self.service._persist('catalog.json', b'NEW'))
        self.assertEqual(path.read_bytes(), old)
        self.assertEqual(list(self.service.directory.glob('*.tmp')), [])

    def test_close_during_network_discards_late_catalog_and_image(self):
        self.source.hook = self.service.close
        self.service.step()
        self.assertEqual(self.service.status()['total'], 0)
        self.assertFalse((self.service.directory / 'catalog.json').exists())
        self.assertEqual(self.service._icons, {})
        self.service.request([1])
        self.assertEqual(len(self.service._queue), 0)

    def test_worker_loads_and_downloads_outside_calling_thread(self):
        thread_ids = []
        original = self.source.__call__
        def record(path, limit):
            thread_ids.append(threading.get_ident())
            return original(path, limit)
        self.service._fetcher = record
        self.service.start()
        self.assertEqual(self.service.icon(1), (png(), 'image/png'))
        self.assertTrue(thread_ids)
        self.assertNotIn(threading.get_ident(), thread_ids)


class ChampionSourceValidationTests(unittest.TestCase):
    def test_catalog_binds_numeric_id_canonical_name_and_exact_png(self):
        parsed = module._catalog(json.dumps(catalog()).encode())
        self.assertEqual([row['id'] for row in parsed], [1, 54, 99])
        changes = [lambda v: v['data']['Annie'].update(key='0'),
                   lambda v: v['data']['Annie'].update(id='Lux'),
                   lambda v: v['data']['Annie']['image'].update(full='https://evil/Annie.png'),
                   lambda v: v['data']['Annie']['image'].update(full='../Annie.png'),
                   lambda v: v['data']['Annie']['image'].update(full='Lux.png'),
                   lambda v: v['data']['Lux'].update(key='1')]
        for change in changes:
            value = catalog()
            change(value)
            with self.subTest(change=change), self.assertRaises(ChampionAssetsError):
                module._catalog(json.dumps(value).encode())

    def test_default_transport_is_fixed_https_verified_and_does_not_follow_redirects(self):
        response, connection = MagicMock(), MagicMock()
        connection.getresponse.return_value = response
        response.status = 200
        response.getheader.return_value = '2'
        response.read.return_value = b'[]'
        with patch.object(module.ssl, 'create_default_context') as tls, \
                patch.object(module.http.client, 'HTTPSConnection', return_value=connection) as factory:
            self.assertEqual(ChampionAssets._download('/api/versions.json', 1000), b'[]')
            factory.assert_called_once_with('ddragon.leagueoflegends.com', context=tls.return_value, timeout=4)
            headers = connection.request.call_args.kwargs['headers']
            self.assertNotIn('Authorization', headers)
            response.status = 302
            with self.assertRaises(ChampionAssetsError):
                ChampionAssets._download('/api/versions.json', 1000)
        connection.close.assert_called()

    def test_transport_rejects_arbitrary_paths_and_oversized_responses(self):
        with patch.object(module.http.client, 'HTTPSConnection') as factory:
            for path in ('https://evil/', '/api/versions.json?token=SECRET',
                         '/cdn/16.21.1/img/champion/../private.png', '/cdn/latest/data/pt_BR/champion.json'):
                with self.subTest(path=path), self.assertRaises(ChampionAssetsError):
                    ChampionAssets._download(path, 100)
            factory.assert_not_called()
        connection = MagicMock()
        connection.getresponse.return_value.status = 200
        connection.getresponse.return_value.getheader.return_value = '99999'
        with patch.object(module.http.client, 'HTTPSConnection', return_value=connection), \
                self.assertRaises(ChampionAssetsError):
            ChampionAssets._download('/api/versions.json', 100)


if __name__ == '__main__':
    unittest.main()
