"""Portable distribution tests never use actual preferences or account data."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('portable_builder', ROOT / 'packaging/build_portable.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class PortableAuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name) / 'payload'
        for name in builder.REQUIRED:
            path = self.folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'public fixture')
        (self.folder / 'INICIAR.bat').write_bytes(b'@echo off\r\n')
        (self.folder / 'runtime/python314._pth').write_bytes(b'python314.zip\r\n..\r\n.\r\n')

    def test_clean_folder_zip_and_crlf(self):
        hashes = builder.audit_folder(self.folder)
        archive = Path(self.temp.name) / 'clean.zip'
        with zipfile.ZipFile(archive, 'w') as output:
            for name in hashes:
                output.write(self.folder / name, 'SetupCoach-Local/' + name)
        self.assertTrue(builder.audit_zip(archive, hashes)['zip_matches_folder'])

    def test_private_files_cache_and_secrets_are_refused(self):
        for name in ['settings.json', 'history.sqlite3', 'history.json', '.backups/x',
                     '.dev-data/x', 'tests/x.py', 'planejamento/x.md', '__pycache__/x.pyc', 'error.log',
                     'active-session.json', 'nested/settings.json']:
            with self.subTest(name=name), self.assertRaises(ValueError):
                builder.inspect_file(name, b'fixture')
        for secret in [b'RGAPI-' + b'x' * 32, b'#token=' + b'x' * 43,
                       b'{"token":"' + b'x' * 43 + b'"}']:
            with self.assertRaises(ValueError): builder.inspect_file('innocent.txt', secret)

    def test_missing_static_or_bad_batch_or_runtime_path_are_refused(self):
        path = self.folder / 'web/assets/dashboard-sidebar.jpg'
        path.unlink()
        with self.assertRaises(ValueError): builder.audit_folder(self.folder)
        path.write_bytes(b'image')
        (self.folder / 'INICIAR.bat').write_bytes(b'@echo off\n')
        with self.assertRaises(ValueError): builder.audit_folder(self.folder)
        (self.folder / 'INICIAR.bat').write_bytes(b'@echo off\r\n')
        (self.folder / 'runtime/python314._pth').write_bytes(b'python314.zip\r\n')
        with self.assertRaises(ValueError): builder.audit_folder(self.folder)

    def test_zip_traversal_and_modified_content_are_refused(self):
        hashes = builder.audit_folder(self.folder)
        archive = Path(self.temp.name) / 'bad.zip'
        with zipfile.ZipFile(archive, 'w') as output:
            output.writestr('SetupCoach-Local/../settings.json', '{}')
        with self.assertRaises(ValueError): builder.audit_zip(archive, hashes)
        with zipfile.ZipFile(archive, 'w') as output:
            for name in hashes:
                output.writestr('SetupCoach-Local/' + name, b'modified')
        with self.assertRaises(ValueError): builder.audit_zip(archive, hashes)

    def test_manifest_tampering_is_refused(self):
        (self.folder / 'MANIFEST_SHA256.txt').write_text('0' * 64 + '  server.py\n')
        with self.assertRaises(ValueError): builder.audit_folder(self.folder)

    def test_allowlist_covers_current_production_without_qa_or_old_builds(self):
        names = builder.production_files()
        self.assertTrue({'patch_catalog.py', 'lcu_history_sync.py', 'build_packages.py',
                         'local_scoreboard.py', 'draft_advisor.py', 'items_hub.py', 'aram_hub.py',
                         'patch_notes.py', 'web/assets/dashboard-sidebar.jpg', 'web/icon.svg',
                         'web/icon.ico'}.issubset(names))
        self.assertTrue(all('/' not in name for name in names if name.endswith('.py')))
        pointer = (ROOT / 'offline-data/current.txt').read_text(encoding='utf-8').strip()
        self.assertIn('offline-data/' + pointer, names)
        editorial = json.loads((ROOT / 'offline-data/build-patches/current.json').read_bytes())['file']
        self.assertEqual([name for name in names if name.startswith('offline-data/build-patches/builds-')],
                         ['offline-data/build-patches/' + editorial])
        for name in names:
            self.assertTrue((ROOT / name).is_file(), name)
            builder.inspect_file(name, (ROOT / name).read_bytes())

    def test_existing_output_is_never_deleted_or_overwritten(self):
        root = Path(self.temp.name) / 'existing'
        output = root / 'dist/SetupCoach-Local'
        output.mkdir(parents=True)
        sentinel = output / 'sentinel.txt'; sentinel.write_bytes(b'keep')
        with self.assertRaises(ValueError): builder.build(root)
        self.assertEqual(sentinel.read_bytes(), b'keep')


@unittest.skipUnless(os.environ.get('SETUPCOACH_PORTABLE_STAGE'), 'Set SETUPCOACH_PORTABLE_STAGE for actual portable smoke')
class PortableRuntimeTests(unittest.TestCase):
    def test_zip_extracted_into_path_with_spaces(self):
        folder = Path(os.environ['SETUPCOACH_PORTABLE_STAGE'])
        archive = folder.with_suffix('.zip')
        hashes = builder.audit_folder(folder)
        builder.audit_zip(archive, hashes)
        with tempfile.TemporaryDirectory(prefix='setup coach extracted ') as directory:
            with zipfile.ZipFile(archive) as bundle:
                bundle.extractall(directory)
            extracted = Path(directory) / 'SetupCoach-Local'
            self.assertEqual(builder.audit_folder(extracted), hashes)
            self.assertTrue(builder.smoke(extracted)['temporary_data_removed'])
        self.assertFalse(Path(directory).exists())

    def test_real_distribution_audit_and_first_access(self):
        folder = Path(os.environ['SETUPCOACH_PORTABLE_STAGE'])
        hashes = builder.audit_folder(folder)
        self.assertTrue(builder.audit_zip(folder.with_suffix('.zip'), hashes)['zip_matches_folder'])
        smoke = builder.smoke(folder)
        self.assertTrue(smoke['initial_directory_empty'])
        self.assertEqual(smoke['initial_mode'], 'live')
        self.assertEqual(smoke['version'], '1.0.0')
        self.assertIn(smoke['accounts_at_first_read'], (0, 1))
        if smoke['accounts_at_first_read']:
            self.assertTrue(smoke['lcu_autodetected'])
        self.assertTrue(smoke['temporary_data_removed'])
        self.assertEqual(smoke['process_exit'], 0)
        self.assertEqual(smoke['editorial_builds'], 820)
        self.assertTrue(builder.audit_zip(folder.with_suffix('.zip'), builder.audit_folder(folder))['zip_matches_folder'])


if __name__ == '__main__': unittest.main()
