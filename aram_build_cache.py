"""Cache separado de builds ARAM; toda consulta de rede ocorre no worker."""
from __future__ import annotations

from collections import deque
import copy
from datetime import datetime, timezone
from itertools import islice
import json
import math
import os
from pathlib import Path
import re
import secrets
import stat
import threading
import time

from aram_build_source import AramBuildSource, MODE
from build_source import BuildSourceError
from purchase_plans import champion_key


VERSION = 2
MAX_ENTRIES = 300
MAX_ENTRY_BYTES = 48 * 1024
MAX_TOTAL_BYTES = 8 * 1024 * 1024
MAX_ATTEMPTS = 3
_ENTRY = re.compile(r'([1-9][0-9]{0,4})\.json\Z')


def _stamp(value):
    if not isinstance(value, str) or len(value) > 40:
        raise ValueError('timestamp')
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None:
        raise ValueError('timestamp_timezone')
    result = parsed.timestamp()
    if not math.isfinite(result) or result < 0:
        raise ValueError('timestamp')
    return result


def _iso(value):
    return datetime.fromtimestamp(value, timezone.utc).isoformat()


def _identifier(value):
    return type(value) is int and 1 <= value <= 10_000


def _safe_path(path):
    """Cache paths never cross symlinks or Windows reparse points."""
    try:
        for part in (path, *path.parents):
            if part.exists() or part.is_symlink():
                info = part.lstat()
                if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
                    return False
        return True
    except OSError:
        return False


def _catalog(value):
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_ENTRIES:
        raise ValueError('catalog')
    result, ids, keys = [], set(), set()
    for row in value:
        if (not isinstance(row, dict) or set(row) != {'id', 'key', 'name'}
                or not _identifier(row.get('id'))
                or not isinstance(row.get('key'), str)
                or not re.fullmatch(r'[A-Za-z][A-Za-z0-9]{0,59}', row['key'])
                or not isinstance(row.get('name'), str) or not 1 <= len(row['name']) <= 80
                or row['id'] in ids or row['key'].casefold() in keys):
            raise ValueError('catalog_row')
        ids.add(row['id']); keys.add(row['key'].casefold()); result.append(copy.deepcopy(row))
    return result


def _data(value, identifier):
    fields = {'source', 'source_url', 'champion', 'role', 'mode', 'available_roles',
              'requested_filters', 'patch', 'source_trend_version', 'retrieved_at',
              'variant_notice', 'rune_pages', 'item_builds'}
    if (not isinstance(value, dict) or set(value) != fields or value.get('source') != 'OP.GG'
            or value.get('mode') != MODE or value.get('role') != MODE
            or value.get('available_roles') != [MODE]
            or value.get('requested_filters') != {'game_mode': 'aram', 'locale': 'pt_BR'}
            or value.get('patch') is not None):
        raise ValueError('mode_or_schema')
    champion = _catalog([value['champion']])[0]
    if champion['id'] != identifier:
        raise ValueError('champion')
    if value['source_url'] != f"https://op.gg/lol/modes/aram/{champion['key'].lower()}/build":
        raise ValueError('source_url')
    _stamp(value['retrieved_at'])
    trend = value['source_trend_version']
    if trend is not None and (not isinstance(trend, str) or not re.fullmatch(r'[0-9]{1,3}\.[0-9]{1,3}(?:\.[0-9]{1,3})?', trend)):
        raise ValueError('trend')
    if not isinstance(value['variant_notice'], str) or len(value['variant_notice']) > 200:
        raise ValueError('notice')
    pages, builds = value['rune_pages'], value['item_builds']
    if not isinstance(builds, list) or not 0 <= len(builds) <= 8:
        raise ValueError('builds')
    if not isinstance(pages, list) or not 0 <= len(pages) <= 8 or (not pages and not builds):
        raise ValueError('runes')
    rune_fields = {'primary_style_id', 'sub_style_id', 'selected_perk_ids', 'names',
                   'sample_games', 'wins', 'pick_rate', 'source', 'source_kind',
                   'source_url', 'retrieved_at', 'requested_filters'}
    for page in pages:
        if (not isinstance(page, dict) or set(page) != rune_fields
                or page['source'] != 'OP.GG' or page['source_kind'] != 'opgg'
                or page['source_url'] != value['source_url']
                or page['requested_filters'] != {'game_mode': 'aram', 'locale': 'pt_BR'}):
            raise ValueError('rune_origin')
        _stamp(page['retrieved_at'])
        for key in ('primary_style_id', 'sub_style_id'):
            if type(page[key]) is not int or not 1 <= page[key] <= 2_147_483_647:
                raise ValueError('rune_style')
        perks, names = page['selected_perk_ids'], page['names']
        if (page['primary_style_id'] == page['sub_style_id']
                or not isinstance(perks, list) or len(perks) != 9
                or any(type(perk) is not int or not 1 <= perk <= 2_147_483_647 for perk in perks)
                or len(set(perks[:6])) != 6 or not isinstance(names, list) or len(names) != 9
                or any(not isinstance(name, str) or not 1 <= len(name) <= 80 for name in names)):
            raise ValueError('rune_page')
        _statistics(page)
    expected = {'core_ids', 'core_names', 'starter_ids', 'starter_names', 'boots_ids', 'boots_names',
                'sample_games', 'wins', 'pick_rate'}
    for build in builds:
        if not isinstance(build, dict) or set(build) not in (expected, expected | {'published_win_rate'}):
            raise ValueError('build')
        for prefix, limit in (('core', 6), ('starter', 12), ('boots', 6)):
            ids, names = build[prefix + '_ids'], build[prefix + '_names']
            if (not isinstance(ids, list) or len(ids) > limit or (prefix == 'core' and not ids)
                    or any(type(item) is not int or not 1 <= item <= 2_147_483_647 for item in ids)
                    or not isinstance(names, list) or len(names) != len(ids)
                    or any(not isinstance(name, str) or not 1 <= len(name) <= 80 for name in names)):
                raise ValueError('items')
        if len(set(build['core_ids'])) != len(build['core_ids']):
            raise ValueError('core_duplicates')
        _statistics(build, allow_published='published_win_rate' in build)
    return copy.deepcopy(value)


def _statistics(value, allow_published=False):
    games, wins, rate = value['sample_games'], value['wins'], value['pick_rate']
    valid_games = games is None and allow_published or type(games) is int and 1 <= games <= 100_000_000
    valid_wins = wins is None and allow_published or type(wins) is int and type(games) is int and 0 <= wins <= games
    published = value.get('published_win_rate') if allow_published else None
    if (not valid_games or not valid_wins or (published is not None and
            (type(published) not in (int, float) or not math.isfinite(published) or not 0 <= published <= 1)) or (rate is not None and
            (type(rate) not in (int, float) or not math.isfinite(rate) or not 0 <= rate <= 1))):
        raise ValueError('statistics')


class AramBuildCache:
    def __init__(self, directory, source=None, clock=None, wall_clock=None, interval=3.0):
        if type(interval) not in (int, float) or not math.isfinite(interval) or interval <= 0:
            raise ValueError('Intervalo de ARAM inválido.')
        self.directory = Path(directory) / 'aram-build-cache'
        self.source = source or AramBuildSource()
        self._clock, self._wall = clock or time.monotonic, wall_clock or time.time
        self._interval = float(interval)
        self._lock = threading.RLock()
        self._disk_lock = threading.Lock()
        self._stop, self._wake = threading.Event(), threading.Event()
        self._thread = None
        self._catalog, self._entries = [], {}
        self._catalog_at = None
        self._queue, self._queued = deque(), set()
        self._failures = {}
        self._current = None
        self._next_start = 0.0
        self._blocked_until = 0.0
        self._catalog_retry = 0.0
        self._catalog_attempts = 0
        self._persistence_error = False
        self._day = self._local_day(self._wall())
        self._load()
        self._catalog_due = self._catalog_at is None or self._local_day(_stamp(self._catalog_at)) != self._day
        self._queue_all()

    @staticmethod
    def _local_day(value):
        return datetime.fromtimestamp(value).astimezone().date().isoformat()

    def _quarantine(self, path):
        try:
            if not _safe_path(path):
                self._persistence_error = True
                return
            if path.exists():
                os.replace(path, path.with_name(path.name + '.invalid-' + str(time.time_ns())))
        except OSError:
            self._persistence_error = True

    def _read(self, path, limit):
        try:
            if not _safe_path(path):
                self._persistence_error = True
                return None
            if not path.exists():
                return None
            info = path.lstat()
            if (stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400
                    or not stat.S_ISREG(info.st_mode) or info.st_size > limit):
                raise ValueError('unsafe_cache')
            raw = path.read_bytes()
            if len(raw) > limit:
                raise ValueError('oversized_cache')
            value = json.loads(raw)
            if (not isinstance(value, dict) or set(value) != {'version', 'mode', 'cached_at', 'data'}
                    or type(value['version']) is not int or value['version'] not in (1, VERSION) or value['mode'] != MODE
                    or _stamp(value['cached_at']) > self._wall() + 300):
                raise ValueError('cache_wrapper')
            return value
        except (OSError, ValueError, RecursionError, UnicodeError):
            self._quarantine(path)
            return None

    def _load(self):
        value = self._read(self.directory / 'catalog.json', 128 * 1024)
        if value:
            try:
                self._catalog, self._catalog_at = _catalog(value['data']), value['cached_at']
            except ValueError:
                self._quarantine(self.directory / 'catalog.json')
        folder = self.directory / 'entries'
        try:
            paths = list(islice(folder.iterdir(), MAX_ENTRIES * 2)) if _safe_path(folder) and folder.is_dir() else []
        except OSError:
            paths = []
        total = 0
        for path in sorted(paths):
            match = _ENTRY.fullmatch(path.name)
            if not match or len(self._entries) >= MAX_ENTRIES:
                continue
            try:
                size = path.lstat().st_size
                if total + size > MAX_TOTAL_BYTES:
                    break
                total += size
            except OSError:
                continue
            value = self._read(path, MAX_ENTRY_BYTES)
            if value:
                try:
                    identifier = int(match[1])
                    if not _identifier(identifier):
                        raise ValueError('id')
                    if value['version'] == 1 and (not isinstance(value['data'], dict)
                                                  or value['data'].get('rune_pages') != []):
                        raise ValueError('legacy_runes_not_requested')
                    self._entries[identifier] = {'data': _data(value['data'], identifier),
                                                'cached_at': value['cached_at'],
                                                'runes_checked': value['version'] == VERSION}
                except ValueError:
                    self._quarantine(path)
        value = self._read(self.directory / 'progress.json', 96 * 1024)
        if value:
            try:
                data = value['data']
                if not isinstance(data, dict) or set(data) != {'day', 'failures', 'blocked_until'}:
                    raise ValueError('progress')
                if not isinstance(data['failures'], list) or len(data['failures']) > MAX_ENTRIES:
                    raise ValueError('failures')
                if data['day'] == self._day:
                    for row in data['failures']:
                        if (not isinstance(row, dict) or set(row) != {'champion_id', 'attempts', 'retry_at', 'terminal'}
                                or not _identifier(row['champion_id']) or type(row['attempts']) is not int
                                or not 1 <= row['attempts'] <= MAX_ATTEMPTS or type(row['terminal']) is not bool):
                            raise ValueError('failure')
                        self._failures[row['champion_id']] = {'attempts': row['attempts'], 'terminal': row['terminal'],
                            'next_at': self._clock() + max(0, _stamp(row['retry_at']) - self._wall())}
                self._blocked_until = self._clock() + max(0, _stamp(data['blocked_until']) - self._wall())
            except (ValueError, TypeError):
                self._failures = {}
                self._quarantine(self.directory / 'progress.json')

    def _write(self, name, data):
        path = self.directory / name
        temporary = path.with_name(path.name + '.tmp-' + secrets.token_hex(4))
        value = {'version': VERSION, 'mode': MODE, 'cached_at': _iso(self._wall()), 'data': data}
        try:
            with self._disk_lock:
                if not _safe_path(path):
                    raise OSError('unsafe cache path')
                path.parent.mkdir(parents=True, exist_ok=True)
                with temporary.open('w', encoding='utf-8', newline='\n') as out:
                    json.dump(value, out, ensure_ascii=False, allow_nan=False, indent=2)
                    out.flush(); os.fsync(out.fileno())
                os.replace(temporary, path)
            return True
        except (OSError, ValueError):
            with self._lock:
                self._persistence_error = True
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
            return False

    def _persist_progress(self):
        with self._lock:
            now, wall = self._clock(), self._wall()
            data = {'day': self._day, 'blocked_until': _iso(wall + max(0, self._blocked_until - now)),
                    'failures': [{'champion_id': identifier, 'attempts': row['attempts'],
                                  'terminal': row['terminal'],
                                  'retry_at': _iso(wall + max(0, row['next_at'] - now))}
                                 for identifier, row in sorted(self._failures.items())]}
        self._write('progress.json', data)

    def _queue_one(self, identifier, priority=False):
        if identifier == self._current or identifier in self._queued or len(self._queued) >= MAX_ENTRIES:
            if priority and identifier in self._queued:
                self._queue.remove(identifier); self._queue.appendleft(identifier)
            return
        self._queued.add(identifier)
        (self._queue.appendleft if priority else self._queue.append)(identifier)

    def _queue_all(self):
        for champion in self._catalog:
            identifier = champion['id']
            entry = self._entries.get(identifier)
            if (entry is None or not entry.get('runes_checked', False)
                    or self._local_day(_stamp(entry['cached_at'])) != self._day):
                self._queue_one(identifier)

    def request(self, champion_id=None, force=False):
        with self._lock:
            if champion_id is None:
                if not self._catalog:
                    self._catalog_due = True
                else:
                    self._queue_all()
            else:
                if not _identifier(champion_id):
                    raise BuildSourceError('Escolha um campeão válido para ARAM.')
                if self._catalog and not any(row['id'] == champion_id for row in self._catalog):
                    raise BuildSourceError('Campeão ausente do catálogo de ARAM.')
                failure = self._failures.get(champion_id)
                if force and failure:
                    failure.update(attempts=0, terminal=False)
                entry = self._entries.get(champion_id)
                stale = (entry is None or not entry.get('runes_checked', False)
                         or self._local_day(_stamp(entry['cached_at'])) != self._day)
                if force or stale:
                    self._queue_one(champion_id, priority=True)
            self._wake.set()
            return self._status()

    def request_name(self, champion_name, force=False):
        with self._lock:
            key = champion_key(champion_name)
            ids = {row['id'] for row in self._catalog if key and key in {champion_key(row['key']), champion_key(row['name'])}}
            if len(ids) == 1:
                return self.request(ids.pop(), force=force)
            if not self._catalog:
                self._catalog_due = True; self._wake.set()
            return self._status()

    def cached_build(self, champion_name, role=MODE, champion_id=None):
        if role != MODE or (champion_id is not None and not _identifier(champion_id)):
            return None
        with self._lock:
            if champion_id is None:
                key = champion_key(champion_name)
                ids = {row['id'] for row in self._catalog if key and key in {champion_key(row['key']), champion_key(row['name'])}}
                if len(ids) != 1:
                    return None
                champion_id = ids.pop()
            entry = self._entries.get(champion_id)
            if entry is None:
                return None
            value = copy.deepcopy(entry['data'])
            stamp, now = _stamp(entry['cached_at']), self._wall()
            value['cache'] = {'cached_at': entry['cached_at'], 'age_seconds': max(0, int(now - stamp)),
                              'stale': self._local_day(stamp) != self._local_day(now),
                              'runes_checked': entry.get('runes_checked', False),
                              'refreshing': champion_id == self._current or champion_id in self._queued}
            return value

    def fetch(self, champion_id, role=MODE):
        if role != MODE:
            raise BuildSourceError('Esta fonte fornece somente builds de ARAM.')
        self.request(champion_id)
        value = self.cached_build('', MODE, champion_id)
        if value is None:
            raise BuildSourceError('Preparando a build de ARAM no cache local. Tente novamente em instantes.')
        return value

    def catalog(self):
        with self._lock:
            return copy.deepcopy(self._catalog)

    def status(self):
        with self._lock:
            return self._status()

    def _status(self):
        pending = len(self._queued) + (1 if self._current is not None else 0)
        failed = len(self._failures)
        state = ('starting' if not self._catalog else 'updating' if pending or self._catalog_due else
                 'partial' if failed or self._persistence_error else 'ready')
        return {'mode': MODE, 'state': state, 'catalog_count': len(self._catalog),
                'ready_count': len(self._entries), 'total': len(self._catalog),
                'completed': max(0, len(self._catalog) - pending), 'pending': pending,
                'failed': failed, 'updated_at': max((row['cached_at'] for row in self._entries.values()), default=None),
                'message': ('Preparando builds próprias de ARAM no cache local.' if pending or not self._catalog else
                            'Builds de ARAM disponíveis; algumas consultas serão retomadas.' if failed or self._persistence_error else
                            'Builds próprias de ARAM disponíveis no cache local.')}

    def start(self):
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                self._stop.clear()
                self._thread = threading.Thread(target=self._run, daemon=True, name='aram-build-cache')
                self._thread.start()
            self._wake.set()
            return self._status()

    def close(self):
        self._stop.set(); self._wake.set()
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(timeout=2)

    def _run(self):
        while not self._stop.is_set():
            self.step()
            self._wake.wait(.5)
            self._wake.clear()

    def step(self):
        """One worker operation; deterministic entry point for isolated tests."""
        with self._lock:
            day = self._local_day(self._wall())
            if day != self._day:
                self._day = day; self._failures = {}; self._catalog_attempts = 0
                self._catalog_due = True; self._catalog_retry = 0; self._queue_all()
            now = self._clock()
            if self._stop.is_set() or now < max(self._next_start, self._blocked_until):
                return False
            is_catalog = self._catalog_due and now >= self._catalog_retry and self._catalog_attempts < MAX_ATTEMPTS
            identifier = None
            if not is_catalog:
                for _ in range(len(self._queue)):
                    candidate = self._queue.popleft()
                    failure = self._failures.get(candidate)
                    if failure and failure['terminal']:
                        self._queued.discard(candidate)
                        continue
                    if failure and now < failure['next_at']:
                        self._queue.append(candidate); continue
                    identifier = candidate; self._queued.discard(candidate); break
                if identifier is None:
                    return False
            self._current = 'catalog' if is_catalog else identifier
            self._next_start = now + self._interval
        try:
            data = _catalog(self.source.catalog()) if is_catalog else _data(self.source.fetch(identifier, MODE), identifier)
        except (BuildSourceError, ValueError, OSError, TypeError, RecursionError) as exc:
            with self._lock:
                attempts = self._catalog_attempts + 1 if is_catalog else self._failures.get(identifier, {}).get('attempts', 0) + 1
                delay = max(30 * 2 ** min(attempts - 1, 3), getattr(exc, 'retry_after', None) or 0)
                terminal = attempts >= MAX_ATTEMPTS or (isinstance(exc, BuildSourceError) and not exc.transient)
                if getattr(exc, 'retry_after', None):
                    self._blocked_until = max(self._blocked_until, self._clock() + delay)
                if is_catalog:
                    self._catalog_attempts = MAX_ATTEMPTS if terminal else attempts
                    self._catalog_retry = self._clock() + delay
                else:
                    self._failures[identifier] = {'attempts': attempts, 'next_at': self._clock() + delay, 'terminal': terminal}
                    self._current = None
                    if not terminal:
                        self._queue_one(identifier)
                self._current = None
            self._persist_progress()
            return True
        if self._stop.is_set():
            with self._lock:
                self._current = None
            return False
        stamp = _iso(self._wall())
        with self._lock:
            if is_catalog:
                self._catalog = data; self._catalog_at = stamp; self._catalog_due = False
                self._catalog_attempts = 0; self._catalog_retry = 0; self._queue_all()
            else:
                self._entries[identifier] = {'data': data, 'cached_at': stamp, 'runes_checked': True}
                self._failures.pop(identifier, None)
            self._current = None
        self._write('catalog.json' if is_catalog else f'entries/{identifier}.json', data)
        self._persist_progress()
        return True
