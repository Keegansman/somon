"""R2-04 import tests use synthetic sibling directories only."""
import hashlib
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from history_store import HistoryStore
from legacy_import import LegacyImport
from server import CoachApp, LocalStore


class LegacyImportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.dest = self.root / 'SetupCoach'; self.dest.mkdir()
        self.old = self.root / 'SetupCoach-RC1'; self.old.mkdir()
        self.store = LocalStore(self.dest)
        self.history = HistoryStore(self.dest, self.store)
        self.history.load()
        self.importer = LegacyImport(self.dest, self.history)

    def tearDown(self): self.tmp.cleanup()

    def source(self, rows):
        path = self.old / 'history.json'
        path.write_text(json.dumps(rows), encoding='utf-8')
        return path

    @staticmethod
    def hash(path): return hashlib.sha256(path.read_bytes()).hexdigest()

    def test_empty_one_many_repeat_and_original_unchanged(self):
        source = self.source([])
        initial = self.hash(source)
        preview = self.importer.preview('rc1-json', [])
        self.assertEqual(preview['new'], 0)
        self.assertEqual(self.importer.import_rows('rc1-json', preview['source_sha256'], [])['imported'], 0)
        self.assertEqual(initial, self.hash(source))
        rows = [{'id': 'a', 'game_mode': 'RIFT', 'champion': 'Lux'},
                {'id': 'b', 'game_mode': 'ARAM', 'champion': 'Ashe'}]
        source = self.source(rows); initial = self.hash(source)
        preview = self.importer.preview('rc1-json', [])
        self.assertEqual((preview['new'], preview['ambiguous']), (2, 2))
        result = self.importer.import_rows('rc1-json', preview['source_sha256'], [])
        self.assertEqual(result['imported'], 2)
        self.assertTrue(Path(result['backup']).is_dir())
        imported = self.history.load()
        self.assertEqual({row['id'] for row in imported}, {'a', 'b'})
        self.assertTrue(all(row['profile_id'] is None for row in imported))
        self.assertEqual(self.importer.import_rows('rc1-json', preview['source_sha256'], imported)['imported'], 0)
        self.assertEqual(self.hash(source), initial)

    def test_sqlite_source_and_conflict(self):
        path = self.old / 'history.sqlite3'
        with closing(sqlite3.connect(path)) as con:
            con.execute('CREATE TABLE history (id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
            con.execute('INSERT INTO history VALUES (?,?)', ('x', json.dumps({'id': 'x', 'game_mode': 'RIFT'})))
            con.commit()
        initial = self.hash(path)
        current = [{'id': 'x', 'game_mode': 'ARAM'}]
        self.assertEqual(self.importer.preview('rc1-sqlite', current)['conflicts'], 1)
        preview = self.importer.preview('rc1-sqlite', [])
        self.assertEqual(self.importer.import_rows('rc1-sqlite', preview['source_sha256'], [])['imported'], 1)
        self.assertEqual(self.hash(path), initial)

    def test_changed_corrupt_and_rollback(self):
        source = self.source([{'id': 'x', 'game_mode': 'RIFT'}])
        preview = self.importer.preview('rc1-json', [])
        self.source([{'id': 'y', 'game_mode': 'RIFT'}])
        with self.assertRaises(ValueError): self.importer.import_rows('rc1-json', preview['source_sha256'], [])
        source.write_text('{broken', encoding='utf-8')
        with self.assertRaises(ValueError): self.importer.preview('rc1-json', [])
        self.source([{'id': 'z', 'game_mode': 'RIFT'}])
        preview = self.importer.preview('rc1-json', [])
        before = self.hash(self.history.path)
        with patch.object(self.history, 'save', return_value=False):
            with self.assertRaises(OSError): self.importer.import_rows('rc1-json', preview['source_sha256'], [])
        self.assertEqual(self.hash(self.history.path), before)
        self.assertEqual(self.history.load(), [])

    def test_explicit_link_and_mismatched_identity(self):
        self.source([{'id': 'a'}, {'id': 'b', 'puuid': 'other'}])
        preview = self.importer.preview('rc1-json', [])
        result = self.importer.import_rows('rc1-json', preview['source_sha256'], [], 'profile1', 'trusted')
        self.assertEqual((result['imported'], result['conflicts']), (1, 1))
        self.assertEqual(self.history.load()[0]['profile_id'], 'profile1')

    def test_server_requires_preview_digest_and_explicit_confirmation(self):
        self.source([{'id': 'one', 'game_mode': 'ARAM'}])
        app = CoachApp(self.dest, no_voice=True, no_notifications=True, no_overlay=True)
        try:
            preview = app.legacy_preview({'source_id': 'rc1-json'})
            with self.assertRaises(ValueError):
                app.legacy_import_confirmed({'source_id': 'rc1-json', 'source_sha256': preview['source_sha256']})
            self.assertEqual(app.history, [])
            report = app.legacy_import_confirmed({'source_id': 'rc1-json', 'source_sha256': preview['source_sha256'], 'confirm': True})
            self.assertEqual(report['imported'], 1)
            self.assertEqual(app.history[0]['profile_id'], None)
            self.assertTrue(report['backup_created'])
        finally: app.close()

    def test_package_includes_importer_but_not_user_history(self):
        script = (Path(__file__).resolve().parents[1] / 'packaging/build.ps1').read_text(encoding='utf-8')
        module_block = script.split('$modules = @(', 1)[1].split('foreach ($module', 1)[0]
        self.assertIn("'legacy_import'", module_block)
        self.assertIn("'riot_api'", module_block)
        self.assertNotIn('history.json', module_block)


if __name__ == '__main__': unittest.main()
