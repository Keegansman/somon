"""Explicit, bounded import of earlier local JSON/SQLite histories."""
import copy
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import time


def _digest(path):
    digest = hashlib.sha256()
    with path.open('rb') as source:
        for chunk in iter(lambda: source.read(65536), b''): digest.update(chunk)
    return digest.hexdigest()


def _row_digest(row):
    return hashlib.sha256(json.dumps(row, sort_keys=True, ensure_ascii=False, separators=(',', ':'),
                                     allow_nan=False).encode('utf-8')).hexdigest()


class LegacyImport:
    def __init__(self, directory, history_store, sources=None):
        self.directory = Path(directory)
        self.history_store = history_store
        parent = self.directory.parent
        self.sources = sources if sources is not None else {
            name + '-' + kind: parent / folder / ('history.json' if kind == 'json' else 'history.sqlite3')
            for name, folder in [('rc1', 'SetupCoach-RC1'), ('stable', 'SetupCoach-0.22.0')]
            for kind in ('json', 'sqlite')}

    def available_sources(self):
        return [{'id': name, 'format': path.suffix.lstrip('.'), 'bytes': path.stat().st_size}
                for name, path in self.sources.items() if path.is_file() and not path.is_symlink()]

    def _read(self, source_id):
        path = self.sources.get(source_id)
        if path is None or not path.is_file() or path.is_symlink() or path.stat().st_size > 15_000_000:
            raise ValueError('Origem antiga não disponível ou acima do limite.')
        digest = _digest(path)
        if path.suffix == '.json':
            try: rows = json.loads(path.read_text(encoding='utf-8'))
            except (OSError, ValueError, UnicodeError): raise ValueError('JSON antigo inválido.') from None
        elif path.suffix == '.sqlite3':
            if path.with_name(path.name + '-wal').exists():
                raise ValueError('Origem SQLite ainda ativa; feche a instalação antiga antes da prévia.')
            try:
                with closing(sqlite3.connect(path.as_uri() + '?mode=ro&immutable=1', uri=True, timeout=2)) as con:
                    con.execute('PRAGMA query_only=ON')
                    payloads = con.execute('SELECT payload FROM history LIMIT 10001').fetchall()
                rows = [json.loads(item[0]) for item in payloads]
            except (sqlite3.Error, ValueError, TypeError): raise ValueError('SQLite antigo inválido ou incompatível.') from None
        else: raise ValueError('Formato antigo incompatível.')
        if not isinstance(rows, list) or len(rows) > 10000 or any(not isinstance(row, dict) or not isinstance(row.get('id'), str) or not row['id'] for row in rows):
            raise ValueError('Registros antigos inválidos ou acima do limite.')
        if _digest(path) != digest: raise ValueError('A origem mudou durante a leitura. Tente novamente.')
        return path, digest, rows

    def preview(self, source_id, current):
        path, digest, rows = self._read(source_id)
        existing = {row['id']: row for row in current if isinstance(row, dict) and isinstance(row.get('id'), str)}
        seen = {}
        new = duplicate = conflict = ambiguous = 0
        for row in rows:
            row_hash = _row_digest(row)
            if row['id'] in seen:
                if seen[row['id']] == row_hash: duplicate += 1
                else: conflict += 1
                continue
            seen[row['id']] = row_hash
            if row.get('game_mode') == 'demo' or row.get('source') == 'demo':
                conflict += 1; continue
            old = existing.get(row['id'])
            if old is None:
                new += 1
                if not isinstance(row.get('puuid'), str): ambiguous += 1
            elif old.get('import_original_hash') == _row_digest(row) or _row_digest(old) == _row_digest(row):
                duplicate += 1
            else: conflict += 1
        return {'source_id': source_id, 'format': path.suffix.lstrip('.'), 'source_sha256': digest,
                'total': len(rows), 'new': new, 'duplicates': duplicate, 'conflicts': conflict,
                'ambiguous': ambiguous}

    def import_rows(self, source_id, expected_digest, current, link_profile_id=None, profile_puuid=None):
        path, digest, rows = self._read(source_id)
        if digest != expected_digest: raise ValueError('A origem mudou desde a prévia; refaça a conferência.')
        plan = self.preview(source_id, current)
        if plan['source_sha256'] != digest: raise ValueError('A origem mudou durante a prévia.')
        existing = {row['id']: row for row in current if isinstance(row, dict) and isinstance(row.get('id'), str)}
        additions = []
        seen = set()
        conflicts = 0
        for row in rows:
            identifier = row['id']
            if identifier in seen: continue
            seen.add(identifier)
            if row.get('game_mode') == 'demo' or row.get('source') == 'demo': continue
            old = existing.get(identifier)
            if old is not None:
                if old.get('import_original_hash') != _row_digest(row) and _row_digest(old) != _row_digest(row): conflicts += 1
                continue
            if link_profile_id and isinstance(row.get('puuid'), str) and row['puuid'] != profile_puuid:
                conflicts += 1; continue
            saved = copy.deepcopy(row)
            saved['source'] = 'imported'
            saved['import_original_hash'] = _row_digest(row)
            saved['profile_id'] = link_profile_id
            additions.append(saved)
            existing[identifier] = saved
        if not additions:
            return {**plan, 'imported': 0, 'conflicts': max(plan['conflicts'], conflicts), 'backup': None}
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '-' + str(time.time_ns())
        backup = self.directory / 'import-backups' / stamp
        backup.mkdir(parents=True, exist_ok=False)
        targets = [self.directory / 'history.sqlite3', self.directory / 'history.json']
        existed = {}
        for target in targets:
            existed[target.name] = target.is_file()
            if target.is_file():
                shutil.copy2(target, backup / target.name)
                if _digest(target) != _digest(backup / target.name): raise OSError('Falha na verificação do backup de destino.')
        updated = additions + list(current)
        try:
            if not self.history_store.save(updated): raise OSError('Falha ao gravar histórico.')
            saved_json = json.loads((self.directory / 'history.json').read_text(encoding='utf-8'))
            if not isinstance(saved_json, list) or {x['id'] for x in additions} - {x.get('id') for x in saved_json if isinstance(x, dict)}:
                raise OSError('Cópia JSON de compatibilidade incompleta.')
            if _digest(path) != digest: raise OSError('Origem mudou durante a importação.')
            report = {**plan, 'imported': len(additions), 'conflicts': max(plan['conflicts'], conflicts),
                      'created_at': datetime.now(timezone.utc).isoformat()}
            with (backup / 'import-report.json').open('w', encoding='utf-8') as output:
                json.dump(report, output, ensure_ascii=False, indent=2)
                output.flush(); os.fsync(output.fileno())
        except (OSError, ValueError, sqlite3.Error):
            for target in targets:
                if existed[target.name]: shutil.copy2(backup / target.name, target)
                else: target.unlink(missing_ok=True)
            raise
        return {**report, 'backup': str(backup)}
