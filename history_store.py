"""Transactional local SQLite history with idempotent JSON bootstrap."""
from __future__ import annotations

import copy
from contextlib import closing
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import sqlite3
import time


class HistoryStore:
    def __init__(self, directory, legacy_store):
        self.directory = Path(directory)
        self.path = self.directory / 'history.sqlite3'
        self.legacy = legacy_store
        self.warning = ''
        self.available = True

    def _connect(self, *, readonly=False):
        location = self.path.resolve().as_uri() + '?mode=ro' if readonly else self.path
        connection = sqlite3.connect(location, timeout=2.0, uri=readonly)
        try:
            connection.execute('PRAGMA foreign_keys=ON')
            connection.execute('PRAGMA synchronous=FULL')
            return connection
        except BaseException:
            connection.close()
            raise

    def _initialize(self):
        con = self._connect()
        try:
            con.execute('CREATE TABLE IF NOT EXISTS history (id TEXT PRIMARY KEY, created_at TEXT, game_mode TEXT, champion TEXT, role TEXT, completed INTEGER, result TEXT, payload TEXT NOT NULL)')
            con.execute('CREATE INDEX IF NOT EXISTS history_date_idx ON history(created_at)')
            con.execute('CREATE INDEX IF NOT EXISTS history_mode_idx ON history(game_mode)')
            con.execute('CREATE INDEX IF NOT EXISTS history_champion_idx ON history(champion)')
            con.execute('PRAGMA user_version=1')
            con.commit()
        finally:
            con.close()

    def _insert_many(self, con, rows):
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get('id'), str):
                continue
            con.execute('INSERT INTO history VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET created_at=excluded.created_at,game_mode=excluded.game_mode,champion=excluded.champion,role=excluded.role,completed=excluded.completed,result=excluded.result,payload=excluded.payload',
                (row['id'], row.get('created_at'), row.get('game_mode'), row.get('champion'), row.get('role'),
                 int(row.get('completed') is True), row.get('result'), json.dumps(row, ensure_ascii=False, allow_nan=False)))

    def load(self):
        if self.path.exists():
            try:
                self._initialize()
                with closing(self._connect()) as con:
                    return [json.loads(row[0]) for row in con.execute('SELECT payload FROM history ORDER BY created_at DESC, rowid DESC')]
            except (sqlite3.Error, OSError, ValueError, TypeError):
                self.warning = 'Banco do histórico indisponível; cópia JSON preservada e usada somente para leitura.'
                self.available = False
                rows = self.legacy.read('history.json', [])
                return [copy.deepcopy(row) for row in rows if isinstance(row, dict) and isinstance(row.get('id'), str)] if isinstance(rows, list) else []
        legacy_path = self.directory / 'history.json'
        rows = self.legacy.read('history.json', [])
        rows = [row for row in rows if isinstance(row, dict) and isinstance(row.get('id'), str)] if isinstance(rows, list) else []
        if not legacy_path.exists():
            try: self._initialize()
            except sqlite3.Error:
                self.available = False; self.warning = 'Banco do histórico indisponível; registros novos ficam apenas nesta sessão.'
            return rows
        backup = legacy_path.with_name('history.json.pre-sqlite-' + str(time.time_ns()) + '.bak')
        try:
            shutil.copy2(legacy_path, backup)
            if backup.stat().st_size != legacy_path.stat().st_size:
                raise OSError('legacy backup verification failed')
            temporary = self.directory / 'history.sqlite3.migrating'
            temporary.unlink(missing_ok=True)
            con = sqlite3.connect(temporary, timeout=2.0)
            try:
                con.execute('CREATE TABLE history (id TEXT PRIMARY KEY, created_at TEXT, game_mode TEXT, champion TEXT, role TEXT, completed INTEGER, result TEXT, payload TEXT NOT NULL)')
                con.execute('CREATE INDEX history_date_idx ON history(created_at)')
                con.execute('CREATE INDEX history_mode_idx ON history(game_mode)')
                con.execute('CREATE INDEX history_champion_idx ON history(champion)')
                self._insert_many(con, rows); con.execute('PRAGMA user_version=1'); con.commit()
                count=con.execute('SELECT COUNT(*) FROM history').fetchone()[0]
                if count != len({row['id'] for row in rows}): raise sqlite3.DatabaseError('migration count mismatch')
            finally: con.close()
            os.replace(temporary, self.path)
            self._initialize()
            return self.load()
        except (sqlite3.Error, OSError, ValueError, TypeError):
            self.available=False; self.warning='Migração do histórico não concluída; JSON original e backup foram preservados.'
            return rows

    def save(self, rows):
        if not self.available:
            return self.legacy.write('history.json', rows)
        try:
            self._initialize()
            with closing(self._connect()) as con:
                con.execute('BEGIN IMMEDIATE')
                self._insert_many(con, rows)
                con.commit()
            if not self.legacy.write('history.json', rows):
                self.warning = 'Banco salvo; cópia JSON de compatibilidade desatualizada.'
            return True
        except (sqlite3.Error, OSError, ValueError, TypeError):
            self.warning='Não foi possível salvar o banco do histórico; a cópia JSON permanece disponível.'
            return False

    def clear(self):
        if not self.available: return False
        try:
            with closing(self._connect()) as con:
                con.execute('BEGIN IMMEDIATE'); con.execute('DELETE FROM history'); con.commit()
            return True
        except sqlite3.Error:
            self.warning='Não foi possível limpar o banco do histórico.'; return False

    def official_matches(self, profile_id, strict=False, all_rows=False):
        if not isinstance(profile_id, str) or not profile_id: return []
        try:
            with closing(self._connect()) as con:
                return [json.loads(row[0]) for row in con.execute(
                    'SELECT payload FROM official_matches WHERE profile_id=? ORDER BY created_at DESC' + ('' if all_rows else ' LIMIT 500'), (profile_id,))]
        except sqlite3.OperationalError as exc:
            if strict and 'no such table: official_matches' not in str(exc).lower():
                raise
            return []

    def official_contains(self, profile_id, match_id):
        with closing(self._connect()) as con:
            return con.execute('SELECT 1 FROM official_matches WHERE profile_id=? AND match_id=?', (profile_id, match_id)).fetchone() is not None

    def official_match(self, profile_id, match_id):
        with closing(self._connect(readonly=True)) as con:
            row = con.execute('SELECT payload FROM official_matches WHERE profile_id=? AND match_id=?', (profile_id, match_id)).fetchone()
        return json.loads(row[0]) if row else None

    def _initialize_official(self):
        with closing(self._connect()) as con:
            con.execute('CREATE TABLE IF NOT EXISTS official_matches (profile_id TEXT NOT NULL, match_id TEXT NOT NULL, game_mode TEXT, created_at TEXT, payload TEXT NOT NULL, PRIMARY KEY(profile_id, match_id))')
            con.execute('CREATE INDEX IF NOT EXISTS official_profile_date_idx ON official_matches(profile_id, created_at)')
            con.execute('CREATE TABLE IF NOT EXISTS official_sync (profile_id TEXT PRIMARY KEY, last_attempt TEXT, last_success TEXT, last_error TEXT, imported_count INTEGER NOT NULL DEFAULT 0)')
            con.execute('CREATE TABLE IF NOT EXISTS official_match_details (profile_id TEXT NOT NULL, match_id TEXT NOT NULL, identity_key TEXT NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(profile_id, match_id, identity_key))')
            con.execute('CREATE TABLE IF NOT EXISTS official_backfill (profile_id TEXT NOT NULL, identity_key TEXT NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(profile_id, identity_key))')
            con.commit()

    def add_official(self, profile_id, match_id, summary):
        if not isinstance(profile_id, str) or not isinstance(match_id, str) or not isinstance(summary, dict):
            raise ValueError('Partida oficial inválida.')
        self._initialize_official()
        with closing(self._connect()) as con:
            con.execute('BEGIN IMMEDIATE')
            existing = con.execute('SELECT payload FROM official_matches WHERE profile_id=? AND match_id=?', (profile_id, match_id)).fetchone()
            if existing is not None:
                con.commit()
                return False
            con.execute('INSERT INTO official_matches VALUES(?,?,?,?,?)',
                        (profile_id, match_id, summary.get('game_mode'), summary.get('created_at'),
                         json.dumps(summary, ensure_ascii=False, allow_nan=False)))
            con.commit()
            return True

    def merge_local_details(self, profile_id, match_id, summary):
        """Completa apenas lacunas, sem substituir valores já salvos."""
        fields = ('champion_id', 'item_slots', 'trinket', 'damage', 'gold', 'lane_cs', 'jungle_cs', 'vision', 'role', 'items', 'official_schema')
        if not isinstance(summary, dict) or summary.get('profile_id') != profile_id or summary.get('match_id') != match_id:
            raise ValueError('Detalhes locais inválidos.')
        with closing(self._connect()) as con:
            con.execute('BEGIN IMMEDIATE')
            row = con.execute('SELECT payload FROM official_matches WHERE profile_id=? AND match_id=?', (profile_id, match_id)).fetchone()
            if row is None:
                con.commit(); return False
            current = json.loads(row[0]); changed = False
            source, timestamp = summary.get('date_source'), summary.get('date_timestamp')
            if (summary.get('source') == 'riot_api' and source in ('gameCreation', 'gameStartTimestamp')
                    and type(timestamp) is int and timestamp > 0
                    and (source != 'gameCreation' or summary.get('game_creation') == timestamp)
                    and current.get('date_source') != 'gameCreation'):
                try: expected_date = datetime.fromtimestamp(timestamp / 1000, timezone.utc).isoformat()
                except (ValueError, OSError, OverflowError): expected_date = None
                if expected_date and summary.get('created_at') == expected_date:
                    for key, value in {'created_at':expected_date, 'date_source':source, 'date_timestamp':timestamp,
                                       'game_creation':timestamp if source == 'gameCreation' else None}.items():
                        if current.get(key) != value: current[key] = value; changed = True
            for field in fields:
                value = summary.get(field)
                if field in ('item_slots', 'items'):
                    valid = isinstance(value, list) and len(value) == (6 if field == 'item_slots' else 7) and all(x is None or type(x) is int and 0 <= x <= 9999999 for x in value) and any(x is not None for x in value)
                elif field == 'role':
                    valid = isinstance(value, str) and value in {'TOP', 'JUNGLE', 'MIDDLE', 'BOTTOM', 'UTILITY'}
                elif field == 'official_schema':
                    valid = value == 2 and type(value) is int
                else:
                    maximum = 9999999 if field in ('champion_id', 'trinket') else 100000000
                    valid = type(value) is int and 0 <= value <= maximum and (field != 'champion_id' or value > 0)
                if field in ('item_slots', 'items') and valid and isinstance(current.get(field), list) and len(current[field]) == len(value):
                    merged = [new if old is None and new is not None else old for old, new in zip(current[field], value)]
                    if merged != current[field]: current[field] = merged; changed = True
                    continue
                if valid and (current.get(field) is None or field == 'official_schema' and current.get(field) != 2 or field == 'role' and current.get(field) not in
                              {'TOP', 'JUNGLE', 'MIDDLE', 'BOTTOM', 'UTILITY', 'MID', 'ADC', 'SUPPORT', 'ARAM'}):
                    current[field] = value; changed = True
            if changed:
                con.execute('UPDATE official_matches SET created_at=?,payload=? WHERE profile_id=? AND match_id=?',
                            (current.get('created_at'), json.dumps(current, ensure_ascii=False, allow_nan=False), profile_id, match_id))
            con.commit()
            return changed

    def official_details(self, profile_id, identity_key, match_ids):
        if not profile_id or not identity_key or not match_ids: return {}
        ids = list(dict.fromkeys(match_ids))[:7]
        try:
            with closing(self._connect()) as con:
                placeholders = ','.join('?' for _ in ids)
                rows = con.execute('SELECT match_id,payload FROM official_match_details WHERE profile_id=? AND identity_key=? AND match_id IN (' + placeholders + ')', (profile_id, identity_key, *ids))
                return {match_id:json.loads(payload) for match_id,payload in rows}
        except sqlite3.OperationalError as exc:
            if 'no such table: official_match_details' in str(exc).lower(): return {}
            raise

    def recent_participant_names(self, profile_id, identity_key, region):
        """Read names from at most 100 saved scoreboards for this identity."""
        if not profile_id or not identity_key or not self.path.is_file():
            return
        with closing(self._connect(readonly=True)) as con:
            rows = con.execute(
                'SELECT d.payload FROM official_matches m JOIN official_match_details d '
                'ON d.profile_id=m.profile_id AND d.match_id=m.match_id '
                'WHERE m.profile_id=? AND d.identity_key=? AND m.match_id GLOB ? '
                'ORDER BY m.created_at DESC LIMIT 100',
                (profile_id, identity_key, region + '_[0-9]*'))
            for (payload,) in rows:
                try:
                    data = json.loads(payload)
                except (ValueError, TypeError):
                    continue
                board = data.get('scoreboard') if isinstance(data, dict) else None
                players = board.get('participants') if isinstance(board, dict) else None
                if not isinstance(players, list) or len(players) > 10:
                    continue
                for player in players:
                    if isinstance(player, dict) and player.get('selected') is not True and isinstance(player.get('name'), str):
                        yield player['name']

    def cached_teammates(self, profile_id, identity_key):
        """Read a minimal same-team summary; never migrate/write or query Riot."""
        if not profile_id or not identity_key or not self.path.is_file(): return {}
        result = {}
        try:
            with closing(self._connect(readonly=True)) as con:
                rows = con.execute('SELECT d.match_id,d.payload FROM official_match_details d JOIN official_matches m ON m.profile_id=d.profile_id AND m.match_id=d.match_id WHERE d.profile_id=? AND d.identity_key=?', (profile_id, identity_key))
                for match_id, payload in rows:
                    try: data = json.loads(payload)
                    except (ValueError, TypeError): continue
                    board = data.get('scoreboard') if isinstance(data, dict) else None
                    players = board.get('participants') if isinstance(board, dict) else None
                    if not isinstance(players, list) or len(players)>10: continue
                    selected = [p for p in players if isinstance(p, dict) and p.get('selected') is True]
                    if len(selected)!=1 or selected[0].get('team') not in (100,200): continue
                    names = {p['name'].strip()[:80] for p in players if isinstance(p,dict) and p.get('selected') is not True and p.get('team')==selected[0]['team'] and isinstance(p.get('name'),str) and p['name'].strip()}
                    result[match_id] = sorted(names)
        except sqlite3.OperationalError as exc:
            if 'no such table' not in str(exc).lower(): raise
        return result

    def add_official_details(self, profile_id, match_id, identity_key, details):
        if not all(isinstance(x,str) and x for x in (profile_id,match_id,identity_key)) or not isinstance(details,dict):
            raise ValueError('Detalhes inválidos.')
        self._initialize_official()
        with closing(self._connect()) as con:
            con.execute('BEGIN IMMEDIATE')
            exists = con.execute('SELECT 1 FROM official_matches WHERE profile_id=? AND match_id=?',(profile_id,match_id)).fetchone()
            if not exists: raise ValueError('Partida não pertence ao perfil.')
            existing = con.execute('SELECT payload FROM official_match_details WHERE profile_id=? AND match_id=? AND identity_key=?', (profile_id,match_id,identity_key)).fetchone()
            if existing and 'scoreboard' in details:
                merged = json.loads(existing[0])
                merged['scoreboard'] = details['scoreboard']
                con.execute('UPDATE official_match_details SET payload=? WHERE profile_id=? AND match_id=? AND identity_key=?',
                            (json.dumps(merged,ensure_ascii=False,allow_nan=False),profile_id,match_id,identity_key))
            else:
                con.execute('INSERT OR IGNORE INTO official_match_details VALUES(?,?,?,?)',
                            (profile_id,match_id,identity_key,json.dumps(details,ensure_ascii=False,allow_nan=False)))
            changed = con.execute('SELECT changes()').fetchone()[0] > 0
            con.commit()
            return changed

    def official_sync_status(self, profile_id):
        try:
            with closing(self._connect()) as con:
                row = con.execute('SELECT last_attempt,last_success,last_error,imported_count FROM official_sync WHERE profile_id=?', (profile_id,)).fetchone()
        except sqlite3.OperationalError:
            row = None
        return dict(zip(('last_attempt', 'last_success', 'last_error', 'imported_count'), row)) if row else {
            'last_attempt': None, 'last_success': None, 'last_error': None, 'imported_count': 0}

    def official_known_ids(self, profile_id, match_ids):
        if not match_ids: return set()
        if len(match_ids) > 100: raise ValueError('Página excede o limite local.')
        with closing(self._connect()) as con:
            try:
                query = ','.join('?' for _ in match_ids)
                return {row[0] for row in con.execute('SELECT match_id FROM official_matches WHERE profile_id=? AND match_id IN ('+query+')',(profile_id,*match_ids))}
            except sqlite3.OperationalError as exc:
                if 'no such table: official_matches' in str(exc).lower(): return set()
                raise

    def official_coverage(self, profile_id):
        try:
            with closing(self._connect()) as con:
                count,oldest,latest=con.execute('SELECT COUNT(*),MIN(created_at),MAX(created_at) FROM official_matches WHERE profile_id=?',(profile_id,)).fetchone()
                return {'stored_count':count,'oldest':oldest,'latest':latest}
        except sqlite3.OperationalError as exc:
            if 'no such table: official_matches' in str(exc).lower(): return {'stored_count':0,'oldest':None,'latest':None}
            raise

    def backfill_status(self, profile_id, identity_key):
        try:
            with closing(self._connect()) as con:
                row=con.execute('SELECT payload FROM official_backfill WHERE profile_id=? AND identity_key=?',(profile_id,identity_key)).fetchone()
                return json.loads(row[0]) if row else None
        except sqlite3.OperationalError as exc:
            if 'no such table: official_backfill' in str(exc).lower(): return None
            raise

    def save_backfill(self, profile_id, identity_key, status):
        self._initialize_official()
        with closing(self._connect()) as con:
            con.execute('INSERT INTO official_backfill VALUES(?,?,?) ON CONFLICT(profile_id,identity_key) DO UPDATE SET payload=excluded.payload',
                        (profile_id,identity_key,json.dumps(status,ensure_ascii=False,allow_nan=False)))
            con.commit()

    def set_official_sync_status(self, profile_id, attempt, success, error, count):
        self._initialize_official()
        with closing(self._connect()) as con:
            con.execute('INSERT INTO official_sync VALUES(?,?,?,?,?) ON CONFLICT(profile_id) DO UPDATE SET last_attempt=excluded.last_attempt,last_success=COALESCE(excluded.last_success,official_sync.last_success),last_error=excluded.last_error,imported_count=official_sync.imported_count+excluded.imported_count',
                        (profile_id, attempt, success, error, count))
            con.commit()
