import copy
import hashlib
import os
from pathlib import Path
import struct
import stat
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import zlib

from item_assets import ItemAssets, ITEMS_PATH, MAX_QUEUE, _item_png_valid
from league_client import LeagueClientError, MAX_ICON, _item_icon_paths


PATH = '/lol-game-data/assets/ASSETS/Items/Icons2D/1001_Class_T1_BootsofSpeed.png'


def png(width=1, height=1, decoded=None, depth=8, color=6):
    def chunk(kind, value):
        return struct.pack('!I', len(value)) + kind + value + struct.pack('!I', zlib.crc32(kind + value))
    image = decoded if decoded is not None else (b'\0' + b'\0\0\0\xff' * width) * height
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('!IIBBBBB', width, height, depth, color, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(image)) + chunk(b'IEND', b''))


class FakeClient:
    def __init__(self):
        self.items = [{'id': item, 'iconPath': PATH.replace('1001_', str(item) + '_'), 'private': 'PRIVATE'}
                      for item in (1001, 1036, 1055)]
        self.raw, self.calls, self.assets = png(), [], []
        self.offline = False
        self.thread_ids = []

    def _request(self, method, path):
        self.calls.append((method, path))
        self.thread_ids.append(threading.get_ident())
        if self.offline:
            raise LeagueClientError('PRIVATE_TOKEN')
        return copy.deepcopy(self.items)

    def _asset_request(self, path):
        self.assets.append(path)
        self.thread_ids.append(threading.get_ident())
        if self.offline:
            raise LeagueClientError('PRIVATE_TOKEN')
        return self.raw


class ItemPathAndPngTests(unittest.TestCase):
    def test_catalog_accepts_only_numeric_ids_and_exact_item_tree(self):
        self.assertEqual(_item_icon_paths([{'id': 1001, 'iconPath': PATH}]), {1001: PATH})
        dotted = PATH.replace('BootsofSpeed', 'BootsofSpeed.project_jade')
        self.assertEqual(_item_icon_paths([{'id': 1001, 'iconPath': dotted}]), {1001: dotted})
        for item_id in (True, False, 0, -1, 2**31, '1001', None):
            self.assertEqual(_item_icon_paths([{'id': item_id, 'iconPath': PATH}]), {})
        for path in (PATH + '?x', PATH + '#x', 'https://example.com' + PATH,
                     PATH.replace('Items/', 'Items/../'), PATH.replace('Items/', 'Characters/'),
                     PATH.replace('1001_', '%31_'), PATH.replace('1001_', '..'),
                     PATH.replace('.png', '.svg'), PATH.replace('Items/', 'Items\\'),
                     '/lol-game-data/assets/v1/items.json', PATH.replace('/Items/', '/Items2/')):
            with self.subTest(path=path):
                self.assertEqual(_item_icon_paths([{'id': 1001, 'iconPath': path}]), {})

    def test_duplicate_oversized_empty_or_nonlist_catalog_cannot_authorize(self):
        value = {'id': 1001, 'iconPath': PATH}
        for values in (None, {}, [], [value] * 4001, [value, value], [value, dict(value, iconPath=PATH + 'x')]):
            self.assertEqual(_item_icon_paths(values), {})

    def test_complete_png_crc_dimensions_and_scanlines_are_validated(self):
        self.assertTrue(_item_png_valid(png()))
        self.assertTrue(_item_png_valid(png(256, 256)))
        corrupt = bytearray(png())
        corrupt[-5] ^= 1
        for raw in (b'<svg/>', png(257, 1), png(1, 257), png() + b'after IEND', png()[:-12],
                    bytes(corrupt), b'x' * (MAX_ICON + 1), png(decoded=b'\x05\0\0\0\xff'),
                    png(decoded=b'\0' * 100_000), png(depth=7), png(color=3)):
            with self.subTest(size=len(raw)):
                self.assertFalse(_item_png_valid(raw))


class ItemAssetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.client = FakeClient()
        self.service = ItemAssets(self.temp.name, client=self.client)
        self.addCleanup(self.service.close)

    def start(self):
        with patch('item_assets.MIN_REQUEST_INTERVAL', 0):
            self.service.start()
            return self.service.icon(1001)

    def test_constructor_request_and_file_ref_do_no_disk_or_client_io(self):
        with patch.object(Path, 'open', side_effect=AssertionError('disk')), \
                patch.object(Path, 'lstat', side_effect=AssertionError('disk')), \
                patch.object(Path, 'mkdir', side_effect=AssertionError('disk')):
            service = ItemAssets(self.temp.name, client=self.client)
            service.request([1001, 1036])
            self.assertIsNone(service.file_ref(1001))
            self.assertIsNone(service.file_ref('../private'))
        self.assertEqual(self.client.calls, [])
        self.assertEqual(self.client.assets, [])
        self.assertEqual(service.directory, Path(self.temp.name) / 'game-assets' / 'items')

    def test_queue_is_bounded_positive_deduplicated_and_accepts_only_plain_collections(self):
        for invalid in (None, '1001', {'id': 1001}, iter([1001])):
            self.service.request(invalid)
        self.service.request([True, False, 0, -1, '1001', None, 2**31, 1001, 1001])
        self.assertEqual(list(self.service._queue), [1001])
        for _ in range(3):
            self.service.request(list(range(1, 200)))
        self.assertEqual(len(self.service._queue), MAX_QUEUE)
        self.assertEqual(len(self.service._pending), MAX_QUEUE)

    def test_worker_reads_only_public_catalog_and_commits_hash_basename(self):
        caller = threading.get_ident()
        self.assertEqual(self.start(), (png(), 'image/png'))
        name = 'item-1001-' + hashlib.sha256(PATH.encode('ascii')).hexdigest()[:16] + '.png'
        self.assertEqual(self.service.file_ref(1001), name)
        self.assertEqual((self.service.directory / name).read_bytes(), png())
        self.assertEqual(self.client.calls, [('GET', ITEMS_PATH)])
        self.assertEqual(self.client.assets, [PATH])
        self.assertNotIn(caller, self.client.thread_ids)
        self.assertNotIn('PRIVATE', repr(list(self.service.directory.iterdir())))
        self.assertEqual(list(self.service.directory.glob('*.tmp')), [])

    def test_repeated_request_and_icon_use_ram_without_more_network(self):
        self.start()
        for _ in range(5):
            self.service.request([1001])
            self.assertEqual(self.service.icon(1001), (png(), 'image/png'))
        self.assertEqual(self.client.calls, [('GET', ITEMS_PATH)])
        self.assertEqual(self.client.assets, [PATH])

    def test_disk_image_reused_only_after_current_catalog_loaded(self):
        self.start()
        self.service.close()
        restarted = ItemAssets(self.temp.name, client=self.client)
        self.addCleanup(restarted.close)
        self.assertIsNone(restarted.file_ref(1001))
        with patch('item_assets.MIN_REQUEST_INTERVAL', 0):
            restarted.start()
            self.assertEqual(restarted.icon(1001), (png(), 'image/png'))
        self.assertEqual(len(self.client.calls), 2)
        self.assertEqual(len(self.client.assets), 1)

    def test_offline_restart_does_not_authorize_old_disk_files(self):
        self.start()
        self.service.close()
        self.client.offline = True
        restarted = ItemAssets(self.temp.name, client=self.client)
        self.addCleanup(restarted.close)
        with patch('item_assets.MIN_REQUEST_INTERVAL', 0):
            restarted.start()
            with self.assertRaises(LeagueClientError) as caught:
                restarted.icon(1001)
        self.assertNotIn('PRIVATE', str(caught.exception))
        self.assertIsNone(restarted.file_ref(1001))
        self.assertEqual(len(self.client.assets), 1)

    def test_invalid_and_unknown_item_never_download_or_expose_private_errors(self):
        for item_id in (True, 0, -1, '1001', '../private', 2**31):
            with self.assertRaises(LeagueClientError):
                self.service.icon(item_id)
        with patch('item_assets.MIN_REQUEST_INTERVAL', 0):
            self.service.start()
            with self.assertRaisesRegex(LeagueClientError, 'catálogo local'):
                self.service.icon(9999)
        self.assertEqual(self.client.assets, [])
        calls = len(self.client.calls)
        for _ in range(5):
            self.service.request([9999])
        self.assertEqual(len(self.client.calls), calls)
        self.assertEqual(len(self.service._queue), 0)

    def test_bad_png_is_never_committed_and_retries_are_throttled(self):
        self.client.raw = png(257)
        with patch('item_assets.MIN_REQUEST_INTERVAL', 0):
            self.service.start()
            with self.assertRaises(LeagueClientError):
                self.service.icon(1001)
        self.assertIsNone(self.service.file_ref(1001))
        self.assertFalse(self.service.directory.exists())
        for _ in range(100):
            self.service.request([1001])
        self.assertEqual(self.client.assets, [PATH])
        self.assertEqual(len(self.service._queue), 0)

    def test_catalog_failure_backoff_applies_to_all_queued_ids(self):
        self.client.offline = True
        with patch('item_assets.MIN_REQUEST_INTERVAL', 0):
            self.service.request([1001, 1036])
            self.service.start()
            for item_id in (1001, 1036):
                with self.assertRaises(LeagueClientError) as caught:
                    self.service.icon(item_id)
                self.assertNotIn('PRIVATE', str(caught.exception))
        self.assertEqual(self.client.calls, [('GET', ITEMS_PATH)])
        self.assertEqual(self.client.assets, [])
        self.assertGreater(self.service._catalog_retry, time.monotonic())

    def test_expired_catalog_failure_drops_old_refs_and_images(self):
        self.start()
        self.service._catalog_updated = -10_000
        self.assertIsNone(self.service.file_ref(1001))
        self.client.offline = True
        with self.assertRaises(LeagueClientError):
            self.service._load_catalog()
        self.assertEqual(self.service._refs, {})
        self.assertEqual(self.service._icons, {})

    def test_download_pacing_waits_and_can_be_cancelled(self):
        self.service._last_request = 9.9
        with patch('item_assets.time.monotonic', side_effect=[10.0, 10.1]), \
                patch.object(self.service._stop, 'wait', return_value=False) as wait:
            self.service._pace()
        self.assertAlmostEqual(wait.call_args.args[0], 0.1)
        self.assertEqual(self.service._last_request, 10.1)
        self.service._stop.set()
        with self.assertRaises(LeagueClientError):
            self.service._pace()

    def test_concurrent_gets_share_one_catalog_and_one_download(self):
        results = []
        with patch('item_assets.MIN_REQUEST_INTERVAL', 0):
            self.service.start()
            threads = [threading.Thread(target=lambda: results.append(self.service.icon(1001))) for _ in range(8)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=2)
        self.assertEqual(results, [(png(), 'image/png')] * 8)
        self.assertEqual(self.client.calls, [('GET', ITEMS_PATH)])
        self.assertEqual(self.client.assets, [PATH])

    def test_reparse_points_and_symlink_mode_are_rejected_without_opening(self):
        for info in (SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=0x400),
                     SimpleNamespace(st_mode=stat.S_IFLNK, st_file_attributes=0)):
            with patch.object(Path, 'lstat', return_value=info), patch('item_assets.os.open') as opened:
                self.assertFalse(self.service._safe_directory())
                self.assertFalse(self.service._persist('item-1001-0123456789abcdef.png', png()))
                self.assertIsNone(self.service._read_cache('item-1001-0123456789abcdef.png'))
                opened.assert_not_called()

    def test_failed_atomic_write_keeps_valid_memory_image_without_ref_or_partial_file(self):
        with patch('item_assets.os.replace', side_effect=OSError('PRIVATE_PATH')):
            self.start()
        self.assertEqual(self.service.icon(1001), (png(), 'image/png'))
        self.assertIsNone(self.service.file_ref(1001))
        self.assertEqual(list(self.service.directory.iterdir()), [])
        self.assertEqual(self.client.assets, [PATH])

    def test_corrupt_oversized_cached_file_is_replaced_by_valid_download(self):
        name = 'item-1001-' + hashlib.sha256(PATH.encode('ascii')).hexdigest()[:16] + '.png'
        self.service.directory.mkdir(parents=True)
        for raw in (b'not png', b'x' * (MAX_ICON + 1)):
            (self.service.directory / name).write_bytes(raw)
            self.service._prepare(1001)
            self.assertEqual((self.service.directory / name).read_bytes(), png())
        self.assertEqual(len(self.client.assets), 2)

    def test_catalog_path_change_drops_old_ref_and_uses_new_hash(self):
        self.start()
        old_name = self.service.file_ref(1001)
        self.client.items[0]['iconPath'] = PATH.replace('BootsofSpeed', 'NewBoots')
        self.service._catalog_updated = -10_000
        self.service._prepare(1001)
        self.assertNotEqual(self.service.file_ref(1001), old_name)
        self.assertEqual(self.client.assets, [PATH, self.client.items[0]['iconPath']])

    def test_catalog_removal_clears_memory_and_ref(self):
        self.start()
        self.client.items = self.client.items[1:]
        self.service._catalog_updated = -10_000
        with self.assertRaises(LeagueClientError):
            self.service._prepare(1001)
        self.assertIsNone(self.service.file_ref(1001))
        self.assertNotIn(1001, self.service._icons)

    def test_memory_disk_count_and_byte_limits_are_enforced(self):
        self.service.directory.mkdir(parents=True)
        for i in range(5):
            (self.service.directory / ('item-' + str(i + 1) + '-0123456789abcdef.png')).write_bytes(png())
        unrelated = self.service.directory / 'personal.txt'
        unrelated.write_bytes(b'keep')
        with patch('item_assets.MAX_DISK_COUNT', 2), patch('item_assets.MAX_DISK_ICONS', len(png()) * 2):
            self.service._prune()
        self.assertEqual(len(list(self.service.directory.glob('*.png'))), 2)
        self.assertEqual(unrelated.read_bytes(), b'keep')
        with patch('item_assets.MIN_REQUEST_INTERVAL', 0), patch('item_assets.MAX_MEMORY_COUNT', 1):
            self.service._prepare(1001)
            self.service._prepare(1036)
        self.assertEqual(list(self.service._icons), [1036])
        with patch('item_assets.MAX_MEMORY_ICONS', len(png()) - 1):
            self.service._prepare(1055)
        self.assertEqual(self.service._icons, {})

    def test_single_worker_start_and_close_are_idempotent(self):
        self.service.start()
        worker = self.service._thread
        self.service.start()
        self.assertIs(self.service._thread, worker)
        self.service.close()
        self.service.close()
        self.assertFalse(worker.is_alive())

    def test_prune_skips_locked_png_and_links_while_removing_other_candidates(self):
        self.service.directory.mkdir(parents=True)
        files = []
        for index in range(6):
            path = self.service.directory / ('item-' + str(index + 1) + '-0123456789abcdef.png')
            path.write_bytes(png())
            os.utime(path, (1000 + index, 1000 + index))
            files.append(path)
        locked, linked = files[0], files[-1]
        self.service._refs = {1: locked.name, 2: files[1].name}
        original_unlink, original_lstat = Path.unlink, Path.lstat

        def unlink(path, *args, **kwargs):
            if path == locked:
                raise PermissionError('Image held by GDI+')
            return original_unlink(path, *args, **kwargs)

        def lstat(path, *args, **kwargs):
            if path == linked:
                return SimpleNamespace(st_mode=stat.S_IFLNK, st_file_attributes=0)
            return original_lstat(path, *args, **kwargs)

        with patch.object(Path, 'unlink', new=unlink), patch.object(Path, 'lstat', new=lstat), \
                patch('item_assets.MAX_DISK_COUNT', 2), patch('item_assets.MAX_DISK_ICONS', len(png()) * 2):
            self.service._prune()
        self.assertEqual(set(self.service.directory.iterdir()), {locked, files[-2], linked})
        self.assertEqual(self.service._refs, {1: locked.name})

    def test_shutdown_wakes_waiting_get_and_bounds_pending_requests(self):
        self.service.request([1001])
        errors = []
        def waiting():
            try:
                self.service.icon(1001)
            except LeagueClientError as exc:
                errors.append(str(exc))
        waiting_thread = threading.Thread(target=waiting)
        waiting_thread.start()
        self.service.close()
        waiting_thread.join(timeout=1)
        self.assertFalse(waiting_thread.is_alive())
        self.assertEqual(len(errors), 1)

    def test_symlink_cache_file_and_parent_directory_are_not_followed(self):
        external = Path(self.temp.name) / 'external.png'
        external.write_bytes(png())
        self.service.directory.mkdir(parents=True)
        name = 'item-1001-' + hashlib.sha256(PATH.encode('ascii')).hexdigest()[:16] + '.png'
        link = self.service.directory / name
        try:
            link.symlink_to(external)
        except (OSError, NotImplementedError):
            self.skipTest('Symlinks require Windows developer mode or privilege.')
        self.assertIsNone(self.service._read_cache(name))
        self.assertFalse(self.service._persist(name, png()))
        self.assertTrue(link.is_symlink())
        link.unlink()
        self.service.directory.rmdir()
        outside = Path(self.temp.name) / 'outside'
        outside.mkdir()
        self.service.directory.symlink_to(outside, target_is_directory=True)
        self.assertFalse(self.service._persist(name, png()))
        self.assertEqual(list(outside.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
