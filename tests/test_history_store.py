import json
from pathlib import Path
import sqlite3
from contextlib import closing
import tempfile
import unittest
from unittest.mock import patch

from server import LocalStore
from history_store import HistoryStore


class HistoryStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name); self.local=LocalStore(self.root)

    def rows(self,count):
        return [{'id':f'match-{i}','created_at':f'2026-10-{(i%27)+1:02d}T12:00:00+00:00',
                 'game_mode':'ARAM' if i%2 else 'RIFT','champion':'Lux','role':'MID',
                 'completed':i%4!=0,'result':'win' if i%3 else 'unknown','kills':None if i%5==0 else i,
                 'deaths':0,'assists':None,'cs_per_min':None} for i in range(count)]

    def legacy(self,rows):
        (self.root/'history.json').write_text(json.dumps(rows),encoding='utf-8')

    def test_migration_empty_one_fifty_and_over_fifty_is_idempotent_and_backed_up(self):
        for count in (0,1,50,73):
            with self.subTest(count=count), tempfile.TemporaryDirectory() as folder:
                root=Path(folder); store=LocalStore(root); rows=self.rows(count)
                (root/'history.json').write_text(json.dumps(rows),encoding='utf-8')
                initial=(root/'history.json').read_bytes()
                history=HistoryStore(root,store)
                self.assertEqual(len(history.load()),count)
                backup=list(root.glob('history.json.pre-sqlite-*.bak'))
                self.assertEqual(len(backup),1); self.assertEqual(backup[0].read_bytes(),initial)
                self.assertEqual(len(HistoryStore(root,store).load()),count)
                with closing(sqlite3.connect(root/'history.sqlite3')) as con:
                    self.assertEqual(con.execute('select count(*) from history').fetchone()[0],count)
                self.assertEqual((root/'history.json').read_bytes(),initial)

    def test_duplicate_ids_in_legacy_are_not_duplicated_and_partial_fields_preserved(self):
        rows=self.rows(1); rows.append(dict(rows[0],kills=None,completed=False))
        self.legacy(rows); repo=HistoryStore(self.root,self.local); loaded=repo.load()
        self.assertEqual(len(loaded),1); self.assertIsNone(loaded[0]['kills'])

    def test_new_rows_unbounded_idempotent_and_ordered_for_dashboard_after_restart(self):
        repo=HistoryStore(self.root,self.local); repo.load(); rows=self.rows(81)
        self.assertTrue(repo.save(rows)); self.assertTrue(repo.save(rows))
        reopened=HistoryStore(self.root,self.local); loaded=reopened.load()
        self.assertEqual(len(loaded),81); self.assertEqual(loaded[0]['id'],'match-80')
        self.assertEqual(loaded[-1]['id'],'match-0')

    def test_write_failure_keeps_previous_committed_rows(self):
        repo=HistoryStore(self.root,self.local); repo.load(); rows=self.rows(1); repo.save(rows)
        with patch.object(repo,'_connect',side_effect=sqlite3.OperationalError('locked')):
            self.assertFalse(repo.save(self.rows(2)))
        self.assertEqual(len(HistoryStore(self.root,self.local).load()),1)

    def test_unavailable_or_corrupt_database_preserves_json_fallback(self):
        rows=self.rows(2); self.legacy(rows); repo=HistoryStore(self.root,self.local); repo.load()
        (self.root/'history.sqlite3').write_bytes(b'not a database')
        fallback=HistoryStore(self.root,self.local)
        self.assertEqual(fallback.load(),rows); self.assertFalse(fallback.available)
        self.assertTrue(fallback.warning)
        # Windows must release the corrupt DB promptly; preserve it for recovery.
        preserved=self.root/'history.sqlite3.preserved-corrupt'
        (self.root/'history.sqlite3').replace(preserved)
        self.assertEqual(preserved.read_bytes(),b'not a database')
        self.assertEqual((self.root/'history.json').exists(),True)
        self.assertFalse(list(self.root.glob('history.sqlite3-*shm')))
        self.assertFalse(list(self.root.glob('history.sqlite3-*wal')))

    def test_unavailable_database_writes_compatibility_json_without_losing_session_row(self):
        repo=HistoryStore(self.root,self.local); repo.available=False; rows=self.rows(1)
        self.assertTrue(repo.save(rows)); self.assertEqual(json.loads((self.root/'history.json').read_text()),rows)

    def test_clear_is_transactional(self):
        repo=HistoryStore(self.root,self.local); repo.load(); repo.save(self.rows(3))
        self.assertTrue(repo.clear()); self.assertEqual(HistoryStore(self.root,self.local).load(),[])


if __name__=='__main__': unittest.main()
