"""Cache diário local. Somente o worker consulta a fonte; o painel lê a RAM."""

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
import threading
import time
import uuid

from build_source import BuildSource, BuildSourceError, BuildSourcePaused
from purchase_plans import champion_key


VERSION = 1
ROLES = ('TOP', 'JUNGLE', 'MID', 'ADC', 'SUPPORT')
MAX_ENTRIES = 1500
MAX_ENTRY_BYTES = 256 * 1024
MAX_TOTAL_BYTES = 32 * 1024 * 1024
MAX_ATTEMPTS = 3
_ENTRY_FILE = re.compile(r'([1-9][0-9]{0,4})-(TOP|JUNGLE|MID|ADC|SUPPORT)\.json\Z')
_SAFE_ERROR = 'Não foi possível atualizar estas sugestões agora.'
_FILTERS = {'game_mode': 'ranked', 'tier': 'emerald_plus', 'locale': 'pt_BR'}
_META_INTERVALS = {'24h': 24 * 3600, '48h': 48 * 3600}
_META_RETRY = 30 * 60
_META_STATE = 'meta-sync-state.json'
_TIER_FILE = 'rift-tier-list.json'
_BUILD_CHANGE_WINDOW = 7 * 24 * 60 * 60
_BUILD_CHANGE_FIELDS = ('build_changed_at', 'build_change_summary')


def _integer(value, minimum=1, maximum=1_000_000):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError('invalid_integer')
    return value


def _text(value, maximum=160):
    if (not isinstance(value, str) or not value.strip() or len(value) > maximum
            or not all(char.isprintable() for char in value)):
        raise ValueError('invalid_text')
    return value


def _fields(value, fields):
    if not isinstance(value, dict) or set(value) != set(fields):
        raise ValueError('invalid_fields')
    return value


def _key(champion_id, role):
    _integer(champion_id, maximum=10_000)
    if not isinstance(role, str) or role not in ROLES:
        raise ValueError('invalid_role')
    return champion_id, role


def _pair(value):
    _fields(value, ('champion_id', 'role'))
    return _key(value['champion_id'], value['role'])


def _pair_data(key):
    return {'champion_id': key[0], 'role': key[1]}


def _iso(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat()


def _timestamp(value):
    if not isinstance(value, str) or len(value) > 40:
        raise ValueError('invalid_timestamp')
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None:
        raise ValueError('missing_timezone')
    result = parsed.timestamp()
    if not math.isfinite(result) or result < 0:
        raise ValueError('invalid_timestamp')
    return result


def _meta_patch(value):
    if isinstance(value, str) and re.fullmatch(r'[0-9]{1,3}\.[0-9]{1,3}(?:\.[0-9]{1,6}){0,2}', value):
        return '.'.join(value.split('.')[:2])
    return None


def _tier_list(value):
    _fields(value, ('patch', 'retrieved_at', 'source', 'region', 'rank', 'rows'))
    _timestamp(value['retrieved_at'])
    if (not _meta_patch(value['patch']) or _meta_patch(value['patch']) != value['patch']
            or (value['source'], value['region'], value['rank']) != ('OP.GG', 'global', 'emerald_plus')):
        raise ValueError('invalid_tier_metadata')
    rows = value['rows']
    if not isinstance(rows, list) or not 5 <= len(rows) <= MAX_ENTRIES:
        raise ValueError('invalid_tier_rows')
    pairs = set()
    for row in rows:
        _fields(row, ('champion_id', 'role', 'source_tier', 'rank', 'win_rate', 'pick_rate', 'ban_rate', 'counters'))
        pair = _key(row['champion_id'], row['role'])
        _integer(row['source_tier'], minimum=0, maximum=5)
        _integer(row['rank'], maximum=300)
        if pair in pairs or any(type(row[name]) not in (int, float) or not 0 <= row[name] <= 100
                                for name in ('win_rate', 'pick_rate', 'ban_rate')):
            raise ValueError('invalid_tier_row')
        pairs.add(pair)
        counters = row['counters']
        if not isinstance(counters, list) or len(counters) > 3:
            raise ValueError('invalid_tier_counters')
        for counter in counters:
            _fields(counter, ('champion_id', 'games', 'wins'))
            _integer(counter['champion_id'], maximum=10_000)
            games = _integer(counter['games'], maximum=100_000_000)
            _integer(counter['wins'], minimum=0, maximum=games)
    if {role for _, role in pairs} != set(ROLES):
        raise ValueError('missing_tier_roles')
    return value


class RiftMetaSchedule:
    """Wall-clock policy and persisted result for the existing Rift worker."""
    def __init__(self, saved, first_check):
        saved = saved if isinstance(saved, dict) else {}
        self.first_check = first_check
        self.mode = '24h'
        self.patch = self.round_patch = None
        self.started = self.requested = self.paused = False
        self.record = {
            'last_sync_at': self._date(saved.get('last_sync_at')),
            'last_sync_patch': _meta_patch(saved.get('last_sync_patch')),
            'last_attempt_at': self._date(saved.get('last_attempt_at')),
            'last_attempt_patch': _meta_patch(saved.get('last_attempt_patch')),
            'last_result': saved.get('last_result') if saved.get('last_result') in ('ok', 'partial', 'error') else None,
            'last_summary': self._summary(saved.get('last_summary')),
            'retry_at': self._date(saved.get('retry_at')),
        }

    @staticmethod
    def _date(value):
        try:
            return _iso(_timestamp(value))
        except (ValueError, OSError, OverflowError):
            return None

    @staticmethod
    def _summary(value):
        counts = ('total', 'updated', 'cached', 'unavailable')
        if (not isinstance(value, dict) or type(value.get('tier_updated')) is not bool
                or any(type(value.get(key)) is not int or not 0 <= value[key] <= MAX_ENTRIES for key in counts)
                or value['updated'] + value['cached'] + value['unavailable'] != value['total']):
            return None
        error = value.get('error')
        return {**{key: value[key] for key in counts}, 'tier_updated': value['tier_updated'],
                'error': error[:240] if isinstance(error, str) else ''}

    def next_due(self):
        previous = self.record['last_sync_patch']
        last_sync = self.record['last_sync_at']
        interval = _META_INTERVALS.get(self.mode)
        if self.patch and previous and self.patch != previous:
            due = self.first_check
        elif interval:
            due = _timestamp(last_sync) + interval if last_sync else self.first_check
        else:
            due = None
        if self.record['retry_at'] and self.record['last_attempt_patch'] == self.patch:
            retry = _timestamp(self.record['retry_at'])
            if self.record['last_result'] == 'partial':
                return retry
            if due is not None:
                due = max(due, retry)
        return due

    def should_start(self, now):
        due = self.next_due()
        return not self.paused and not self.started and (
            self.requested or (due is not None and now >= max(self.first_check, due)))

    def begin(self):
        self.started, self.requested = True, False
        self.round_patch = self.patch

    def finish(self, now, result, synced_patch=None, retry_at=None, summary=None):
        self.started = False
        retry_at = retry_at or (now + _META_RETRY if result == 'error' else None)
        self.record.update(last_attempt_at=_iso(now), last_attempt_patch=self.round_patch, last_result=result, last_summary=summary,
                           retry_at=_iso(retry_at) if retry_at else None)
        if synced_patch:
            self.record.update(last_sync_at=_iso(now), last_sync_patch=synced_patch)

    def document(self):
        due = self.next_due()
        return {**self.record, 'next_due_at': _iso(due) if due is not None else None}

    def status(self):
        status = self.document()
        result = status['last_result']
        state = ('paused' if self.paused else 'updating' if self.started or self.requested
                 else result if result in ('error', 'partial') else 'ready' if status['last_sync_at'] else 'waiting')
        error = {'error': 'Não foi possível atualizar o meta do Rift agora. O cache local continua disponível.',
                 'partial': 'Parte do meta foi atualizada. As sugestões anteriores continuam disponíveis.'}.get(result)
        visible = {key: status[key] for key in ('last_sync_at', 'last_sync_patch', 'last_result', 'last_summary', 'next_due_at')}
        return {**visible, 'mode': self.mode, 'current_patch': self.patch,
                'state': state, 'paused_in_match': self.paused, 'last_error': error}


def _catalog(value):
    if not isinstance(value, list) or not 1 <= len(value) <= 300:
        raise ValueError('invalid_catalog')
    seen_ids, seen_keys = set(), set()
    for champion in value:
        _fields(champion, ('id', 'key', 'name'))
        identifier = _integer(champion['id'], maximum=10_000)
        key = champion['key']
        if not isinstance(key, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,59}', key):
            raise ValueError('invalid_champion_key')
        _text(champion['name'], 80)
        if identifier in seen_ids or key.lower() in seen_keys:
            raise ValueError('duplicate_champion')
        seen_ids.add(identifier)
        seen_keys.add(key.lower())
    return copy.deepcopy(value)


def _stats(value, allow_published=False):
    games = value['sample_games']
    if games is None and allow_published:
        pass
    else:
        games = _integer(games, maximum=100_000_000)
    wins = value['wins']
    if wins is None and allow_published:
        pass
    elif games is None:
        raise ValueError('wins_without_sample')
    else:
        _integer(wins, minimum=0, maximum=games)
    if allow_published and 'published_win_rate' in value:
        published = value['published_win_rate']
        if published is not None and (type(published) not in (int, float) or not math.isfinite(published) or not 0 <= published <= 1):
            raise ValueError('invalid_win_rate')
    rate = value['pick_rate']
    if rate is not None and (type(rate) not in (int, float) or not math.isfinite(rate) or not 0 <= rate <= 1):
        raise ValueError('invalid_rate')


def _ids_names(value, prefix, minimum, maximum):
    ids, names = value[prefix + '_ids'], value[prefix + '_names']
    if (not isinstance(ids, list) or not minimum <= len(ids) <= maximum
            or not isinstance(names, list) or len(names) != len(ids)):
        raise ValueError('invalid_items')
    for item in ids:
        _integer(item)
    for name in names:
        _text(name)


def _roles(value):
    if (not isinstance(value, list) or len(value) > len(ROLES)
            or any(not isinstance(role, str) or role not in ROLES for role in value)
            or len(set(value)) != len(value)):
        raise ValueError('invalid_available_roles')
    return value


def _build(value, key):
    fields = {'source', 'source_url', 'champion', 'role', 'requested_filters', 'patch',
              'source_trend_version', 'retrieved_at', 'rune_pages', 'item_builds'}
    if isinstance(value, dict) and 'available_roles' in value:
        fields.add('available_roles')
    if isinstance(value, dict) and any(field in value for field in _BUILD_CHANGE_FIELDS):
        fields.update(_BUILD_CHANGE_FIELDS)
    _fields(value, fields)
    if 'build_changed_at' in value:
        _timestamp(value['build_changed_at'])
        _text(value['build_change_summary'])
    _roles(value.get('available_roles', []))
    champion = _catalog([value['champion']])[0]
    if (champion['id'] != key[0] or value['role'] != key[1] or value['source'] != 'OP.GG'
            or value['requested_filters'] != _FILTERS
            or value['source_url'] != f"https://op.gg/lol/champions/{champion['key'].lower()}/build/{key[1].lower()}"):
        raise ValueError('wrong_build_target')
    for version in (value['patch'], value['source_trend_version']):
        if version is not None and (not isinstance(version, str) or not re.fullmatch(r'[0-9]{1,3}\.[0-9]{1,3}(?:\.[0-9]{1,3})?', version)):
            raise ValueError('invalid_patch')
    _timestamp(value['retrieved_at'])
    pages, builds = value['rune_pages'], value['item_builds']
    if (not isinstance(pages, list) or not isinstance(builds, list)
            or len(pages) > 10 or len(builds) > 10 or not (pages or builds)):
        raise ValueError('missing_suggestions')
    for page in pages:
        _fields(page, ('primary_style_id', 'sub_style_id', 'selected_perk_ids', 'names',
                       'sample_games', 'wins', 'pick_rate'))
        _integer(page['primary_style_id'])
        _integer(page['sub_style_id'])
        ids, names = page['selected_perk_ids'], page['names']
        if (page['primary_style_id'] == page['sub_style_id'] or not isinstance(ids, list)
                or len(ids) != 9 or not isinstance(names, list) or len(names) != 9):
            raise ValueError('invalid_runes')
        for identifier in ids:
            _integer(identifier)
        if len(set(ids[:6])) != 6:
            raise ValueError('duplicate_runes')
        for name in names:
            _text(name)
        _stats(page)
    for build in builds:
        fields = ('core_ids', 'core_names', 'starter_ids', 'starter_names', 'boots_ids',
                  'boots_names', 'sample_games', 'wins', 'pick_rate')
        _fields(build, fields + (('published_win_rate',) if isinstance(build, dict) and 'published_win_rate' in build else ()))
        _ids_names(build, 'core', 1, 6)
        _ids_names(build, 'starter', 0, 7)
        _ids_names(build, 'boots', 0, 7)
        _stats(build, allow_published='published_win_rate' in build)
    result = copy.deepcopy(value)
    result.setdefault('available_roles', [])
    return result


def _build_change(previous, current, stamp, detect):
    if not previous:
        return {}
    if detect:
        old_items, new_items = previous['item_builds'], current['item_builds']
        old_runes, new_runes = previous['rune_pages'], current['rune_pages']
        items_changed = (bool(old_items and new_items)
                         and sorted(old_items[0]['core_ids']) != sorted(new_items[0]['core_ids']))
        rune_changed = (bool(old_runes and new_runes)
                        and old_runes[0]['selected_perk_ids'][0] != new_runes[0]['selected_perk_ids'][0])
        summary = {
            (True, True): 'Itens principais e runa essencial atualizados pelo Auto-Sync.',
            (True, False): 'Itens principais atualizados pelo Auto-Sync.',
            (False, True): 'Runa essencial atualizada pelo Auto-Sync.',
        }.get((items_changed, rune_changed))
        if summary:
            return {'build_changed_at': stamp, 'build_change_summary': summary}
    return {field: previous[field] for field in _BUILD_CHANGE_FIELDS if field in previous}


class BuildCache:
    def __init__(self, directory, source=None, interval=2.0, clock=None, wall_clock=None):
        self.directory = Path(directory) / 'build-cache'
        self.source = source if source is not None else BuildSource(site_enabled=True)
        self._clock = clock or time.monotonic
        self._wall = wall_clock or time.time
        if type(interval) not in (int, float) or not math.isfinite(interval) or interval <= 0:
            raise ValueError('O intervalo do cache deve ser positivo.')
        self._interval = float(interval)
        self._lock = threading.RLock()
        self._disk_lock = threading.Lock()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread = None
        self._catalog = []
        self._catalog_at = None
        self._tier_meta = None
        self._meta = None
        self._availability = None
        self._availability_at = None
        self._entries = {}
        self._manual = set()
        self._done = set()
        self._failed = {}
        self._control_failed = {}
        self._planned = set()
        self._priority = deque()
        self._current = None
        self._next_start = 0.0
        self._breaker_until = 0.0
        self._breaker_wall = 0.0
        self._catalog_due = True
        self._availability_due = True
        self._persistence_error = False
        self._generation = 1
        self._saved_generation = 0
        self._day = self._local_day(self._wall())
        self._load()
        self._add_initial()
        self._rebuild_plan()

    @staticmethod
    def _local_day(seconds):
        return datetime.fromtimestamp(seconds).astimezone().date().isoformat()

    def _wrap(self, data, cached_at=None):
        return {'version': VERSION, 'cached_at': cached_at or _iso(self._wall()), 'data': data}

    def _unwrap(self, value):
        _fields(value, ('version', 'cached_at', 'data'))
        if type(value['version']) is not int or value['version'] != VERSION:
            raise ValueError('invalid_version')
        if _timestamp(value['cached_at']) > self._wall() + 300:
            raise ValueError('future_cache')
        return value['data'], value['cached_at']

    def _read(self, path, limit):
        try:
            if not path.is_file():
                return None
            if path.stat().st_size > limit:
                raise ValueError('oversized_cache')
            with path.open('rb') as stream:
                raw = stream.read(limit + 1)
            if len(raw) > limit:
                raise ValueError('oversized_cache')
            return json.loads(raw)
        except (OSError, ValueError, RecursionError, UnicodeError):
            self._quarantine(path)
            return None

    def _quarantine(self, path):
        self._persistence_error = True
        try:
            if path.exists():
                name = path.name + '.invalid-' + str(int(self._wall())) + '-' + uuid.uuid4().hex[:8] + '.bak'
                path.rename(path.with_name(name))
        except OSError:
            pass

    def _load_resource(self, filename, validator, limit):
        path = self.directory / filename
        wrapped = self._read(path, limit)
        if wrapped is None:
            return None
        try:
            value, stamp = self._unwrap(wrapped)
            return validator(value), stamp
        except (ValueError, TypeError, OverflowError, RecursionError):
            self._quarantine(path)
            return None

    def _validate_availability(self, value):
        if not isinstance(value, list) or not 1 <= len(value) <= MAX_ENTRIES:
            raise ValueError('invalid_availability')
        identifiers = {row['id'] for row in self._catalog}
        pairs = [_pair(row) for row in value]
        if len(set(pairs)) != len(pairs) or any(key[0] not in identifiers for key in pairs):
            raise ValueError('invalid_availability_target')
        return pairs

    def _failure(self, value):
        _fields(value, ('attempts', 'next_retry_at', 'terminal'))
        _integer(value['attempts'], maximum=MAX_ATTEMPTS)
        if type(value['terminal']) is not bool:
            raise ValueError('invalid_failure')
        return {'attempts': value['attempts'], 'next_retry_at': _timestamp(value['next_retry_at']),
                'terminal': value['terminal']}

    def _load(self):
        catalog = self._load_resource('catalog.json', _catalog, 128 * 1024)
        if catalog:
            self._catalog, self._catalog_at = catalog
        tiers = self._load_resource(_TIER_FILE, _tier_list, 512 * 1024)
        if tiers:
            self._tier_meta = tiers[0]
        availability = self._load_resource('availability.json', self._validate_availability, 128 * 1024)
        if availability:
            self._availability, self._availability_at = availability
        folder = self.directory / 'entries'
        try:
            paths = list(islice(folder.iterdir(), MAX_ENTRIES * 2)) if folder.is_dir() else []
        except OSError:
            paths = []
        total_bytes = 0
        for path in sorted(paths):
            match = _ENTRY_FILE.fullmatch(path.name)
            if not match or len(self._entries) >= MAX_ENTRIES:
                continue
            try:
                size = path.stat().st_size
                if size > MAX_ENTRY_BYTES:
                    self._quarantine(path)
                    continue
                if total_bytes + size > MAX_TOTAL_BYTES:
                    break
                total_bytes += size
            except OSError:
                continue
            key = (int(match.group(1)), match.group(2))
            loaded = self._load_resource('entries/' + path.name, lambda data: _build(data, key), MAX_ENTRY_BYTES)
            if loaded:
                data, stamp = loaded
                self._entries[key] = {'data': data, 'cached_at': stamp}
        path = self.directory / 'progress.json'
        progress = self._read(path, 512 * 1024)
        if progress is not None:
            try:
                _fields(progress, ('version', 'day', 'manual', 'completed', 'failed', 'control_failed',
                                   'catalog_completed', 'availability_completed', 'breaker_until'))
                if type(progress['version']) is not int or progress['version'] != VERSION:
                    raise ValueError('invalid_version')
                if not isinstance(progress['day'], str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', progress['day']):
                    raise ValueError('invalid_day')
                for field in ('manual', 'completed', 'failed'):
                    if not isinstance(progress[field], list) or len(progress[field]) > MAX_ENTRIES:
                        raise ValueError('invalid_progress')
                manual = {_pair(row) for row in progress['manual']}
                completed = {_pair(row) for row in progress['completed']}
                failures = {}
                for row in progress['failed']:
                    _fields(row, ('champion_id', 'role', 'failure'))
                    failures[_key(row['champion_id'], row['role'])] = self._failure(row['failure'])
                controls = progress['control_failed']
                if not isinstance(controls, dict) or not set(controls).issubset({'catalog', 'availability', 'tier'}):
                    raise ValueError('invalid_control_failure')
                controls = {name: self._failure(value) for name, value in controls.items()}
                if any(type(progress[name]) is not bool for name in ('catalog_completed', 'availability_completed')):
                    raise ValueError('invalid_progress_flags')
                breaker_wall = _timestamp(progress['breaker_until'])
                self._manual = manual
                if progress['day'] == self._day:
                    self._done = {key for key in completed if key in self._entries
                                  and self._local_day(_timestamp(self._entries[key]['cached_at'])) == self._day}
                    self._failed, self._control_failed = failures, controls
                    self._catalog_due = not (progress['catalog_completed'] and self._catalog_at
                                             and self._local_day(_timestamp(self._catalog_at)) == self._day)
                    self._availability_due = not (progress['availability_completed'] and self._availability_at
                                                  and self._local_day(_timestamp(self._availability_at)) == self._day)
                    remaining = min(24 * 60 * 60, max(0, breaker_wall - self._wall()))
                    self._breaker_wall = self._wall() + remaining
                    self._breaker_until = self._clock() + remaining
            except (ValueError, TypeError, OverflowError, RecursionError):
                self._quarantine(path)

    def _atomic(self, filename, value):
        encoded = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8')
        limit = MAX_ENTRY_BYTES if filename.startswith('entries/') else 512 * 1024
        if len(encoded) > limit:
            raise ValueError('oversized_cache_write')
        path = self.directory / filename
        with self._disk_lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
            try:
                with temporary.open('xb') as stream:
                    stream.write(encoded)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, path)
            finally:
                temporary.unlink(missing_ok=True)

    def _progress(self):
        def failure(value):
            return {**value, 'next_retry_at': _iso(value['next_retry_at'])}
        with self._lock:
            return {'version': VERSION, 'day': self._day,
                    'manual': [_pair_data(key) for key in sorted(self._manual)],
                    'completed': [_pair_data(key) for key in sorted(self._done)],
                    'failed': [{**_pair_data(key), 'failure': failure(value)} for key, value in sorted(self._failed.items())],
                    'control_failed': {name: failure(value) for name, value in self._control_failed.items()},
                    'catalog_completed': not self._catalog_due, 'availability_completed': not self._availability_due,
                    'breaker_until': _iso(max(0, self._breaker_wall))}

    def _persist_progress(self):
        with self._lock:
            if self._generation == self._saved_generation:
                return
            generation = self._generation
            progress = self._progress()
        try:
            self._atomic('progress.json', progress)
            with self._lock:
                self._saved_generation = max(self._saved_generation, generation)
        except (OSError, ValueError, OverflowError):
            with self._lock:
                self._persistence_error = True

    def enable_meta_sync(self, mode, current_patch, in_match, priorities):
        """Use one guarded worker for scheduled Rift refreshes and build requests."""
        self._meta_mode = mode
        self._meta_patch = current_patch
        self._meta_in_match = in_match
        self._meta_priorities = priorities
        self._meta = RiftMetaSchedule(self._read(self.directory / _META_STATE, 4096), self._wall() + 12)
        self._meta_saved = None
        self._meta_probe_after = 0
        self._meta_pairs = []
        self._meta_pending = set()
        self._meta_errors = {}
        self._tier_due = False
        self._priority.clear()
        self._done.clear()
        self._failed.clear()
        self._control_failed.clear()
        self._catalog_due, self._availability_due = not self._catalog, False
        self._rebuild_plan()
        if isinstance(self.source, BuildSource):
            self.source.request_guard = self._guard_meta_request
        self.meta_status()

    def _poll_meta_pause(self):
        if self._clock() >= self._meta_probe_after:
            paused = bool(self._meta_in_match())
            with self._lock:
                self._meta.paused = paused
                self._meta_probe_after = self._clock() + 1

    def _guard_meta_request(self):
        if self._stop.is_set():
            raise BuildSourcePaused()
        self._poll_meta_pause()
        if self._meta.paused:
            raise BuildSourcePaused()

    def _persist_meta(self):
        if self._meta is None:
            return
        with self._lock:
            document = self._meta.document()
            if document == self._meta_saved:
                return
        try:
            self._atomic(_META_STATE, document)
            with self._lock:
                self._meta_saved = document
        except (OSError, ValueError, OverflowError):
            with self._lock:
                self._persistence_error = True

    def meta_status(self):
        mode, patch = self._meta_mode(), _meta_patch(self._meta_patch())
        with self._lock:
            self._meta.mode = mode
            self._meta.patch = patch or (self._tier_meta['patch'] if self._tier_meta else None)
            return {**self._meta.status(), 'progress': self._meta_progress()}

    def _meta_progress(self):
        if not (self._meta.started or self._meta.requested):
            return None
        if not self._meta.started:
            stage = 'queued'
        elif self._catalog_due and not self._control_failed.get('catalog', {}).get('terminal'):
            stage = 'catalog'
        else:
            stage = 'tier' if self._tier_due else 'builds'
        pairs = set(self._meta_pairs) if stage == 'builds' else set()
        processed = sum(key in self._done or self._failed.get(key, {}).get('terminal', False) for key in pairs)
        control = self._control_failed.get(stage, {})
        retry = max(self._breaker_wall, control.get('next_retry_at', 0))
        return {'stage': stage, 'total': len(pairs), 'completed': processed,
                'retry_at': _iso(retry) if retry > self._wall() else None}

    def _finish_meta(self, result, *, error='', retry_at=None):
        pairs = set(self._meta_pairs)
        updated = pairs & self._done
        remaining = pairs - updated
        cached = len(remaining & self._entries.keys())
        summary = {'total': len(pairs), 'updated': len(updated), 'cached': cached,
                   'unavailable': len(remaining) - cached, 'tier_updated': bool(pairs), 'error': error}
        self._meta.finish(self._wall(), result, self._tier_meta['patch'] if pairs else None,
                          retry_at=retry_at, summary=summary)

    def request_meta_sync(self):
        paused = bool(self._meta_in_match())
        with self._lock:
            self._meta.paused = paused
            if paused:
                raise ValueError('A atualização de meta fica pausada durante a partida real.')
            if not self._meta.started:
                self._meta.requested = True
            self._wake.set()
        return self.meta_status()

    def tier_list(self, previous=None):
        with self._lock:
            if self._tier_meta and self._tier_meta['retrieved_at'] != previous:
                return copy.deepcopy(self._tier_meta)
            return None

    def recent_build_changes(self):
        with self._lock:
            now = self._wall()
            changes = []
            for (champion_id, role), entry in self._entries.items():
                data = entry['data']
                stamp = data.get('build_changed_at')
                if stamp and 0 <= now - _timestamp(stamp) <= _BUILD_CHANGE_WINDOW:
                    changes.append({'champion_id': champion_id, 'role': role,
                                    **{field: data[field] for field in _BUILD_CHANGE_FIELDS}})
            return changes

    def _add_initial(self):
        if self._meta is not None:
            return
        if any(champion['id'] == 238 for champion in self._catalog):
            if (238, 'MID') not in self._manual:
                self._generation += 1
            if len(self._manual) < MAX_ENTRIES or (238, 'MID') in self._manual:
                self._manual.add((238, 'MID'))
            self._prioritize((238, 'MID'))

    def _rebuild_plan(self):
        if self._meta is not None:
            self._planned = set(self._meta_pairs) | self._meta_pending
            return
        identifiers = {champion['id'] for champion in self._catalog}
        self._planned = {key for key in self._manual if key[0] in identifiers}
        if self._availability is not None and not self._availability_due:
            self._planned.update(key for key in self._availability if key[0] in identifiers)
        # Summary positions can name another supported lane absent from the
        # meta list. Only these published lanes extend the automatic queue.
        for key, entry in self._entries.items():
            if key[0] in identifiers:
                self._planned.update((key[0], role) for role in entry['data'].get('available_roles', []))

    def _roll_day(self):
        day = self._local_day(self._wall())
        if day != self._day:
            self._generation += 1
            self._day = day
            if self._meta is not None:
                return
            self._done.clear()
            self._failed.clear()
            self._control_failed.clear()
            self._catalog_due = self._availability_due = True
            self._add_initial()
            self._rebuild_plan()

    def _prioritize(self, key):
        try:
            self._priority.remove(key)
        except ValueError:
            pass
        self._priority.appendleft(key)

    def request(self, champion_id=None, role=None, force=False):
        if type(force) is not bool:
            raise BuildSourceError('Escolha uma atualização válida para o cache.')
        if self._meta is not None and champion_id is None and role is None and force:
            if role is not None:
                raise BuildSourceError('Escolha um campeão e uma função válidos.')
            try:
                self.request_meta_sync()
            except ValueError as exc:
                raise BuildSourceError(str(exc)) from None
            return self.status()
        with self._lock:
            self._roll_day()
            if champion_id is None:
                if role is not None:
                    raise BuildSourceError('Escolha um campeão e uma função válidos.')
                if force:
                    self._generation += 1
                    self._done.clear()
                    self._failed.clear()
                    self._control_failed.clear()
                    self._catalog_due = self._availability_due = True
            else:
                try:
                    key = _key(champion_id, role)
                except ValueError:
                    raise BuildSourceError('Escolha um campeão e uma função válidos.') from None
                if self._catalog and not any(row['id'] == champion_id for row in self._catalog):
                    raise BuildSourceError('Escolha um campeão disponível no catálogo local.')
                if len(self._manual) >= MAX_ENTRIES and key not in self._manual:
                    raise BuildSourceError('O limite de sugestões locais foi atingido.')
                if key not in self._manual or force:
                    self._generation += 1
                self._manual.add(key)
                if force:
                    self._done.discard(key)
                    self._failed.pop(key, None)
                if self._meta is None:
                    self._prioritize(key)
                elif force or (key not in self._entries and key not in self._failed):
                    self._meta_pending.add(key)
                    self._prioritize(key)
            self._rebuild_plan()
            self._wake.set()
            return self._status()

    def catalog(self):
        with self._lock:
            self._roll_day()
            if not self._catalog:
                self._catalog_due = True
                self._wake.set()
                raise BuildSourceError('Preparando o catálogo local. Aguarde a atualização em segundo plano.')
            result = copy.deepcopy(self._catalog)
            published = set(self._availability or [])
            if self._tier_meta:
                published.update((row['champion_id'], row['role']) for row in self._tier_meta['rows'])
            for key, entry in self._entries.items():
                published.add(key)
                published.update((key[0], role) for role in entry['data'].get('available_roles', []))
            for champion in result:
                identifier = champion['id']
                champion['available_roles'] = [role for role in ROLES if (identifier, role) in published]
                champion['cached_roles'] = [role for role in ROLES if (identifier, role) in self._entries]
            return result

    def cached_build(self, champion_name, role, champion_id=None):
        """Return a matching cached snapshot without scheduling work or doing I/O."""
        if not isinstance(role, str) or role not in ROLES:
            return None
        if champion_id is not None:
            try:
                _key(champion_id, role)
            except ValueError:
                return None
        with self._lock:
            if champion_id is None:
                name = champion_key(champion_name)
                if not name:
                    return None
                identifiers = {row['id'] for row in self._catalog
                               if name in {champion_key(row['key']), champion_key(row['name'])}}
                if len(identifiers) != 1:
                    return None
                champion_id = identifiers.pop()
            entry = self._entries.get((champion_id, role))
            if entry is None:
                return None
            data = entry.get('data')
            if (not isinstance(data, dict) or not isinstance(data.get('champion'), dict)
                    or data['champion'].get('id') != champion_id or data.get('role') != role
                    or data.get('source') != 'OP.GG'):
                return None
            try:
                stamp = _timestamp(entry.get('cached_at'))
                now = self._wall()
                if not math.isfinite(now) or stamp > now + 300:
                    return None
            except (ValueError, TypeError, OverflowError):
                return None
            value = copy.deepcopy(data)
            value['cache'] = {'cached_at': entry['cached_at'],
                              'stale': self._local_day(stamp) != self._local_day(now),
                              'age_seconds': max(0, int(now - stamp))}
            return value

    def fetch(self, champion_id, role):
        self.request(champion_id, role)
        key = (champion_id, role)
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                raise BuildSourceError('Preparando sugestões no cache local. Tente novamente em instantes.')
            value = copy.deepcopy(entry['data'])
            stamp = _timestamp(entry['cached_at'])
            failed = key in self._failed
            value['cache'] = {'stale': self._local_day(stamp) != self._day,
                              'refreshing': self._current == ('build', key) or
                              ((self._meta is None or key in self._planned)
                               and key not in self._done and not self._failed.get(key, {}).get('terminal', False)),
                              'cached_at': entry['cached_at'], 'age_seconds': max(0, int(self._wall() - stamp)),
                              'last_error': _SAFE_ERROR if failed else None}
            return value

    def start(self):
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                if self._meta is not None:
                    self._meta.first_check = self._wall() + 12
                self._stop.clear()
                self._thread = threading.Thread(target=self._run, name='build-cache', daemon=True)
                self._thread.start()
            self._wake.set()
            return self._status()

    def close(self):
        self._stop.set()
        self._wake.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2)
        self._persist_progress()

    def _status(self):
        total = len(self._planned)
        done = len(self._planned & self._done)
        terminal = sum(1 for key, value in self._failed.items() if key in self._planned and value['terminal'])
        failed = sum(1 for key in self._failed if key in self._planned)
        pending = max(0, total - done - terminal)
        errors = bool(failed or self._control_failed or self._persistence_error)
        if not self._catalog:
            state = 'offline' if errors else 'starting'
        elif pending or self._catalog_due or self._availability_due or self._current is not None:
            state = 'partial' if errors else 'updating'
        else:
            state = 'partial' if errors else 'ready'
        messages = {'starting': 'Preparando o cache local de sugestões.',
                    'updating': 'Atualizando sugestões em segundo plano.',
                    'ready': 'Sugestões disponíveis no cache local.',
                    'partial': 'Parte das sugestões está disponível; a atualização será retomada.',
                    'offline': 'Não foi possível atualizar agora; aguardando nova tentativa.'}
        stamps = [entry['cached_at'] for entry in self._entries.values()]
        if self._catalog_at:
            stamps.append(self._catalog_at)
        updated = max(stamps, key=_timestamp) if stamps else None
        return {'state': state, 'catalog_count': len(self._catalog), 'ready_count': len(self._entries),
                'total': total, 'completed': done + terminal, 'failed': failed, 'pending': pending,
                'updated_at': updated, 'message': messages[state]}

    def status(self):
        with self._lock:
            self._roll_day()
            return self._status()

    def _eligible(self, failure):
        return not failure or (not failure['terminal'] and self._wall() >= failure['next_retry_at'])

    def _next_task(self):
        self._roll_day()
        if self._meta is not None:
            return self._next_meta_task()
        now = self._clock()
        if now < max(self._next_start, self._breaker_until):
            return None
        if self._catalog_due and self._eligible(self._control_failed.get('catalog')):
            return 'catalog', None
        if not self._catalog:
            return None
        for _ in range(len(self._priority)):
            key = self._priority.popleft()
            if key in self._planned and key not in self._done and self._eligible(self._failed.get(key)):
                return 'build', key
        if self._availability_due and self._eligible(self._control_failed.get('availability')):
            return 'availability', None
        for key in sorted(self._planned):
            if key not in self._done and self._eligible(self._failed.get(key)):
                return 'build', key
        return None

    def _next_meta_task(self):
        meta = self._meta
        if meta.paused:
            return None
        can_query = self._clock() >= max(self._next_start, self._breaker_until)
        if meta.started and meta.patch and meta.round_patch and meta.patch != meta.round_patch:
            meta.started, meta.requested = False, True
        if meta.should_start(self._wall()):
            if not can_query:
                return None
            meta.begin()
            self._catalog_due = self._tier_due = True
            self._meta_reset_source = True
            self._meta_transport_failures = 0
            self._meta_pairs = []
            self._done.clear()
            self._failed.clear()
            self._control_failed.clear()
            self._meta_errors.clear()
            self._rebuild_plan()
        if self._catalog_due:
            failure = self._control_failed.get('catalog')
            if can_query and self._eligible(failure) and (meta.started or self._wall() >= meta.first_check):
                return 'catalog', None
            if not failure or not failure['terminal']:
                return None
            if not self._catalog and meta.started:
                self._finish_meta('error', error=self._meta_errors.get('catalog', _SAFE_ERROR))
            if not self._catalog:
                return None
        if meta.started and self._tier_due:
            failure = self._control_failed.get('tier')
            if can_query and self._eligible(failure):
                return 'tier', None
            if failure and failure['terminal']:
                self._finish_meta('error', error=self._meta_errors.get('tier', _SAFE_ERROR))
            else:
                return None
        pairs = list(dict.fromkeys([*self._priority, *self._meta_pairs])) if meta.started else list(self._priority)
        for key in pairs:
            if (can_query and key in self._planned and key not in self._done and self._eligible(self._failed.get(key))
                    and (meta.started or key in self._meta_pending)):
                return 'build', key
        if meta.started and all(key in self._done or self._failed.get(key, {}).get('terminal')
                                for key in self._meta_pairs):
            partial = bool(self._control_failed or set(self._meta_pairs) & self._failed.keys())
            error = (self._meta_errors.get('build') or self._meta_errors.get('catalog', '')) if partial else ''
            self._finish_meta('partial' if partial else 'ok', error=error)
        return None

    def _rank_meta_pairs(self, tier_list):
        favorites, most_played = self._meta_priorities()
        favorite_order = {champion: index for index, champion in enumerate(favorites)}
        played_order = {pair: index for index, pair in enumerate(most_played)}
        rows = tier_list['rows']
        return [(row['champion_id'], row['role']) for row in sorted(rows, key=lambda row: (
            favorite_order.get(row['champion_id'], len(favorite_order)),
            played_order.get((row['champion_id'], row['role']), len(played_order)), row['rank']))]

    def _perform(self, task):
        kind, key = task
        if self._meta is not None:
            self._guard_meta_request()
        if kind == 'catalog':
            if self._meta is not None and self._meta.started and self._meta_reset_source:
                if isinstance(self.source, BuildSource):
                    self.source.invalidate_rift_meta()
                self._meta_reset_source = False
            value = _catalog(self.source.catalog())
        elif kind == 'availability':
            value = self._validate_availability(self.source.availability())
        elif kind == 'tier':
            value = _tier_list(self.source.rift_tier_list(self._catalog, self._meta.round_patch))
            pairs = self._rank_meta_pairs(value)
        else:
            value = _build(self.source.fetch(*key), key)
            if self._meta is not None and self._meta.started:
                patch = _meta_patch(value['source_trend_version'])
                if patch and patch != self._tier_meta['patch']:
                    raise BuildSourceError('A fonte retornou builds e runas de outro patch.')
                if not (value['item_builds'] and value['rune_pages']):
                    raise BuildSourceError('A fonte não retornou builds e runas válidas para esta combinação.')
        if self._meta is not None:
            self._guard_meta_request()
        if self._stop.is_set():
            return
        stamp = _iso(self._wall())
        if kind == 'build':
            with self._lock:
                previous = self._entries.get(key, {}).get('data')
                detect = self._meta is not None and self._meta.started
                value.update(_build_change(previous, value, stamp, detect))
        data = [_pair_data(pair) for pair in value] if kind == 'availability' else value
        filename = (_TIER_FILE if kind == 'tier' else kind + '.json' if kind != 'build'
                    else f'entries/{key[0]}-{key[1]}.json')
        self._atomic(filename, self._wrap(data, stamp))
        with self._lock:
            if self._meta is not None and self._meta.started:
                self._meta_transport_failures = 0
            if kind == 'catalog':
                self._catalog, self._catalog_at, self._catalog_due = value, stamp, False
                self._control_failed.pop(kind, None)
                self._add_initial()
                self._rebuild_plan()
            elif kind == 'availability':
                self._availability, self._availability_at, self._availability_due = value, stamp, False
                self._control_failed.pop(kind, None)
                self._rebuild_plan()
            elif kind == 'tier':
                self._tier_meta, self._tier_due, self._meta_pairs = value, False, pairs
                self._meta.round_patch = value['patch']
                self._control_failed.pop(kind, None)
                self._rebuild_plan()
            else:
                self._entries[key] = {'data': value, 'cached_at': stamp}
                self._done.add(key)
                self._failed.pop(key, None)
                if self._meta is not None:
                    self._meta_pending.discard(key)
                    if key in self._priority:
                        self._priority.remove(key)
                self._rebuild_plan()
            self._generation += 1

    def _record_failure(self, task, error):
        kind, key = task
        with self._lock:
            records, target = (self._failed, key) if kind == 'build' else (self._control_failed, kind)
            attempts = min(MAX_ATTEMPTS, records.get(target, {}).get('attempts', 0) + 1)
            transient = bool(getattr(error, 'transient', not isinstance(error, (BuildSourceError, ValueError))))
            retry_after = getattr(error, 'retry_after', None)
            if type(retry_after) not in (int, float) or not math.isfinite(retry_after) or not 0 <= retry_after <= 86400:
                retry_after = None
            delay = retry_after if retry_after is not None else min(300, 5 * (2 ** (attempts - 1)))
            records[target] = {'attempts': attempts, 'next_retry_at': self._wall() + delay,
                               'terminal': not transient or attempts >= MAX_ATTEMPTS}
            self._generation += 1
            # Retry-After é uma pausa da fonte inteira; prioridade não a contorna.
            if retry_after is not None:
                self._breaker_until = max(self._breaker_until, self._clock() + delay)
                self._breaker_wall = max(self._breaker_wall, self._wall() + delay)
            if self._meta is not None and self._meta.started:
                reason = str(error)[:240] if isinstance(error, BuildSourceError) else (
                    'Falha de acesso à fonte ou ao cache local.' if isinstance(error, OSError) else
                    'Os dados recebidos não passaram na validação.' if isinstance(error, ValueError) else _SAFE_ERROR)
                if kind != 'build' or (key in self._meta_pairs and records[target]['terminal']):
                    self._meta_errors[kind] = reason
                if kind != 'build':
                    return
                self._meta_transport_failures = self._meta_transport_failures + 1 if transient else 0
                if self._meta_transport_failures >= MAX_ATTEMPTS:
                    now = self._wall()
                    self._finish_meta('partial', error=reason, retry_at=max(now + _META_RETRY, self._breaker_wall))
                    self._meta_pairs = [pair for pair in self._meta_pairs if pair in self._done or pair in self._failed]
                    self._rebuild_plan()

    def _run(self):
        try:
            while not self._stop.is_set():
                if self._meta is not None:
                    self.meta_status()
                    self._poll_meta_pause()
                with self._lock:
                    task = self._next_task()
                    self._current = task
                if task is None:
                    self._persist_progress()
                    self._persist_meta()
                    self._wake.wait(timeout=1)
                    self._wake.clear()
                    continue
                try:
                    self._perform(task)
                except BuildSourcePaused:
                    pass
                except Exception as exc:
                    if not self._stop.is_set():
                        self._record_failure(task, exc)
                finally:
                    with self._lock:
                        self._current = None
                        self._next_start = self._clock() + self._interval
                    self._persist_progress()
                    self._persist_meta()
        finally:
            with self._lock:
                self._current = None
            self._persist_progress()
            self._persist_meta()
