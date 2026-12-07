"""Recomendações públicas do cliente: atualização diária; consultas do painel só em RAM."""

from __future__ import annotations

from collections import deque
import copy
from datetime import datetime, timezone
import html
from itertools import islice
import json
import math
import os
from pathlib import Path
import re
import threading
import time
import uuid

from league_client import LeagueClient, LeagueClientError
from build_sanitizer import valid_runes


VERSION = 1
ROLES = ('TOP', 'JUNGLE', 'MID', 'ADC', 'SUPPORT')
POSITIONS = dict(zip(ROLES, ('TOP', 'JUNGLE', 'MIDDLE', 'BOTTOM', 'UTILITY')))
SOURCE = 'Cliente do LoL'
SOURCE_URL = 'https://www.leagueoflegends.com/en-gb/news/game-updates/patch-13-4-notes/'
MAX_ENTRIES = 1500
MAX_FILE_BYTES = 48 * 1024
MAX_TOTAL_BYTES = 16 * 1024 * 1024
MAX_ATTEMPTS = 3
_FILE = re.compile(r'([1-9][0-9]{0,6})-(TOP|JUNGLE|MID|ADC|SUPPORT)\.json\Z')
_STYLES = {8000, 8100, 8200, 8300, 8400}
_SAFE_ERROR = 'Não foi possível atualizar as recomendações do cliente agora.'


def _integer(value):
    if type(value) is not int or not 1 <= value <= 1_000_000:
        raise ValueError('invalid_identifier')
    return value


def _key(champion_id, role):
    _integer(champion_id)
    if not isinstance(role, str) or role not in ROLES:
        raise ValueError('invalid_role')
    return champion_id, role


def _plain(value):
    if not isinstance(value, str) or len(value) > 2048:
        raise ValueError('invalid_name')
    value = ' '.join(html.unescape(re.sub(r'<[^>]*>', '', value)).split())
    if not value or len(value) > 160 or not all(char.isprintable() for char in value):
        raise ValueError('invalid_name')
    return value


def _attribute(value):
    if not isinstance(value, str) or not re.fullmatch(r'k[A-Za-z]{1,40}', value):
        raise ValueError('invalid_attribute')
    return value


def _iso(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat()


def _timestamp(value):
    if not isinstance(value, str) or len(value) > 40:
        raise ValueError('invalid_timestamp')
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None or not math.isfinite(parsed.timestamp()) or parsed.timestamp() < 0:
        raise ValueError('invalid_timestamp')
    return parsed.timestamp()


def _day(seconds):
    return datetime.fromtimestamp(seconds).astimezone().date().isoformat()


def normalize_pages(value, champion_id, role, retrieved_at, rules=None):
    """Valida todas as páginas e filtra fallbacks; a aplicação revalida o catálogo atual."""
    key = _key(champion_id, role)
    _timestamp(retrieved_at)
    if not isinstance(value, list) or len(value) > 3:
        raise ValueError('invalid_recommendations')
    result, seen = [], set()
    for rank, page in enumerate(value, 1):
        if (not isinstance(page, dict) or type(page.get('recommendationChampionId')) is not int
                or page['recommendationChampionId'] != key[0]
                or not isinstance(page.get('position'), str) or page['position'] not in POSITIONS.values()
                or page.get('isRecommendationOverride') is not False
                or type(page.get('isDefaultPosition')) is not bool
                or ('mapId' in page and (type(page['mapId']) is not int or page['mapId'] != 11))):
            raise ValueError('wrong_recommendation_target')
        primary, secondary = page.get('primaryPerkStyleId'), page.get('secondaryPerkStyleId')
        if (type(primary) is not int or type(secondary) is not int or primary not in _STYLES
                or secondary not in _STYLES or primary == secondary):
            raise ValueError('invalid_styles')
        perks = page.get('perks')
        if not isinstance(perks, list) or len(perks) != 9:
            raise ValueError('invalid_perks')
        ids, names = [], []
        for index, perk in enumerate(perks):
            if not isinstance(perk, dict):
                raise ValueError('invalid_perk')
            ids.append(_integer(perk.get('id')))
            names.append(_plain(perk.get('name')))
            if index < 6:
                expected_style = primary if index < 4 else secondary
                if type(perk.get('styleId')) is not int or perk['styleId'] != expected_style:
                    raise ValueError('wrong_perk_style')
                allowed = ('kKeyStone',) if index == 0 else ('kMixedRegularSplashable', 'kRegular', 'kSplashable')
                if perk.get('slotType') not in allowed:
                    raise ValueError('invalid_perk_slot')
            elif perk.get('slotType') != 'kStatMod':
                raise ValueError('invalid_shard')
        keystone = page.get('keystone')
        if (len(set(ids[:6])) != 6 or not isinstance(keystone, dict)
                or type(keystone.get('id')) is not int or keystone['id'] != ids[0]):
            raise ValueError('invalid_keystone')
        attributes = {'primary': _attribute(page.get('primaryRecommendationAttribute')),
                      'secondary': _attribute(page.get('secondaryRecommendationAttribute'))}
        if page['position'] != POSITIONS[role]:
            continue
        if not valid_runes(primary, secondary, ids, rules):
            continue
        signature = primary, secondary, tuple(ids)
        if signature in seen:
            continue
        seen.add(signature)
        result.append({'primary_style_id': primary, 'sub_style_id': secondary,
                       'selected_perk_ids': ids, 'names': names,
                       'sample_games': None, 'wins': None, 'pick_rate': None,
                       'source': SOURCE, 'source_url': SOURCE_URL, 'source_kind': 'riot_client',
                       'source_rank': rank, 'requested_role': role, 'champion_id': champion_id,
                       'map_id': 11, 'retrieved_at': retrieved_at,
                       'source_attributes': attributes})
    return result


def _saved_page(page, key, retrieved_at):
    fields = {'primary_style_id', 'sub_style_id', 'selected_perk_ids', 'names', 'sample_games',
              'wins', 'pick_rate', 'source', 'source_url', 'source_kind', 'source_rank',
              'requested_role', 'champion_id', 'map_id', 'retrieved_at', 'source_attributes'}
    if (not isinstance(page, dict) or set(page) != fields or page['source'] != SOURCE
            or page['source_url'] != SOURCE_URL or page['source_kind'] != 'riot_client'
            or page['requested_role'] != key[1] or type(page['champion_id']) is not int
            or page['champion_id'] != key[0] or type(page['map_id']) is not int or page['map_id'] != 11
            or page['retrieved_at'] != retrieved_at or any(page[name] is not None for name in ('sample_games', 'wins', 'pick_rate'))
            or type(page['source_rank']) is not int or not 1 <= page['source_rank'] <= 3):
        raise ValueError('invalid_saved_page')
    primary, secondary = page['primary_style_id'], page['sub_style_id']
    ids, names = page['selected_perk_ids'], page['names']
    if (type(primary) is not int or primary not in _STYLES or type(secondary) is not int
            or secondary not in _STYLES or primary == secondary or not isinstance(ids, list)
            or len(ids) != 9 or not isinstance(names, list) or len(names) != 9):
        raise ValueError('invalid_saved_runes')
    for identifier in ids:
        _integer(identifier)
    if len(set(ids[:6])) != 6 or any(_plain(name) != name for name in names):
        raise ValueError('invalid_saved_runes')
    attrs = page['source_attributes']
    if not isinstance(attrs, dict) or set(attrs) != {'primary', 'secondary'}:
        raise ValueError('invalid_saved_attributes')
    for value in attrs.values():
        _attribute(value)


class NativeRuneCache:
    def __init__(self, directory, client=None, catalog_provider=None, *, interval=.3, clock=None, wall_clock=None):
        self.directory = Path(directory) / 'rune-recommendations'
        self.client = client if client is not None else LeagueClient()
        self.catalog_provider = catalog_provider or (lambda: [])
        self.rules_provider = lambda: None
        if type(interval) not in (float, int) or not math.isfinite(interval) or interval <= 0:
            raise ValueError('O intervalo do cache deve ser positivo.')
        self._interval = float(interval)
        self._clock, self._wall = clock or time.monotonic, wall_clock or time.time
        self._lock, self._disk_lock = threading.RLock(), threading.Lock()
        self._stop, self._wake = threading.Event(), threading.Event()
        self._thread = None
        self._catalog, self._positions, self._entries = set(), {}, {}
        self._positions_at = None
        self._priority, self._manual, self._planned = deque(), set(), set()
        self._failed, self._attempts = {}, {}
        self._current = None
        self._day = _day(self._wall())
        self._next_start = self._retry_manifest = self._catalog_next = 0.
        self._manifest_attempts = 0
        self._manifest_error = self._persistence_error = False
        self._disk_sizes = {}
        self._load()
        # Entries also record combinations previously requested by the user,
        # including valid absences. Requeue those on later days after the
        # worker filters them against the current public champion catalog.
        self._manual.update(self._entries)

    def _read(self, path):
        if path.is_symlink() or path.stat().st_size > MAX_FILE_BYTES:
            raise ValueError('invalid_cache_size')
        with path.open('rb') as stream:
            raw = stream.read(MAX_FILE_BYTES + 1)
        if len(raw) > MAX_FILE_BYTES:
            raise ValueError('invalid_cache_size')
        return json.loads(raw.decode('utf-8'))

    def _load(self):
        try:
            path = self.directory / 'positions.json'
            self._disk_sizes['positions.json'] = path.stat().st_size
            data = self._read(path)
            if (not isinstance(data, dict) or set(data) != {'version', 'retrieved_at', 'positions'}
                    or type(data['version']) is not int or data['version'] != VERSION):
                raise ValueError('invalid_positions_cache')
            when = _timestamp(data['retrieved_at'])
            if when > self._wall() + 300:
                raise ValueError('future_cache')
            self._positions = self._normalize_positions(data['positions'])
            self._positions_at = data['retrieved_at']
        except (OSError, ValueError, TypeError, OverflowError, RecursionError):
            pass
        total = 0
        try:
            for path in islice((self.directory / 'entries').iterdir(), MAX_ENTRIES):
                match = _FILE.fullmatch(path.name)
                if not match:
                    continue
                try:
                    size = path.stat().st_size
                    total += size
                    self._disk_sizes[path.name] = size
                    if total > MAX_TOTAL_BYTES:
                        break
                    key = _key(int(match[1]), match[2])
                    value = self._read(path)
                    if not isinstance(value, dict) or set(value) != {'version', 'champion_id', 'role', 'retrieved_at', 'pages', 'unavailable_reason'}:
                        raise ValueError('invalid_entry_cache')
                    when = _timestamp(value['retrieved_at'])
                    if (type(value['version']) is not int or value['version'] != VERSION
                            or type(value['champion_id']) is not int or value['champion_id'] != key[0]
                            or value['role'] != key[1] or when > self._wall() + 300
                            or not isinstance(value['pages'], list) or len(value['pages']) > 3
                            or value['unavailable_reason'] not in (None, 'role_fallback', 'not_provided')
                            or bool(value['pages']) == (value['unavailable_reason'] is not None)):
                        raise ValueError('invalid_entry_cache')
                    for page in value['pages']:
                        _saved_page(page, key, value['retrieved_at'])
                    signatures = {tuple(page['selected_perk_ids']) for page in value['pages']}
                    if len(signatures) != len(value['pages']):
                        raise ValueError('duplicate_saved_page')
                    self._entries[key] = value
                except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
                    continue
        except OSError:
            pass

    @staticmethod
    def _normalize_positions(value):
        if not isinstance(value, dict) or len(value) > 400:
            raise ValueError('invalid_positions')
        positions = {}
        reverse = {value: key for key, value in POSITIONS.items()}
        for champion, item in value.items():
            if not isinstance(champion, str) or not re.fullmatch(r'[1-9][0-9]{0,6}', champion):
                raise ValueError('invalid_champion')
            identifier = _integer(int(champion))
            if not isinstance(item, dict) or set(item) != {'recommendedPositions'}:
                raise ValueError('invalid_positions')
            roles = item['recommendedPositions']
            if (not isinstance(roles, list) or len(roles) > 5 or any(not isinstance(role, str) or role not in reverse for role in roles)
                    or len(set(roles)) != len(roles)):
                raise ValueError('invalid_positions')
            positions[identifier] = [reverse[role] for role in roles]
        return positions

    def _persist(self, path, value):
        raw = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8')
        if len(raw) > MAX_FILE_BYTES:
            raise OSError('cache_entry_too_large')
        with self._disk_lock:
            current = sum(self._disk_sizes.values()) - self._disk_sizes.get(path.name, 0)
            if current + len(raw) > MAX_TOTAL_BYTES:
                raise OSError('cache_full')
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
            try:
                with temporary.open('wb') as stream:
                    stream.write(raw)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, path)
                self._disk_sizes[path.name] = len(raw)
            finally:
                temporary.unlink(missing_ok=True)

    def _fresh(self, retrieved_at):
        return retrieved_at is not None and _day(_timestamp(retrieved_at)) == self._day

    def _tick(self):
        day = _day(self._wall())
        if day != self._day:
            self._day = day
            self._failed.clear()
            self._attempts.clear()
            self._retry_manifest = self._manifest_attempts = 0

    def _sync_catalog(self):
        if self._clock() < self._catalog_next:
            return
        self._catalog_next = self._clock() + 2
        try:
            catalog = self.catalog_provider()
            if not isinstance(catalog, list) or not 1 <= len(catalog) <= 300:
                return
            identifiers = {_integer(champion['id']) for champion in catalog if isinstance(champion, dict)}
            if len(identifiers) != len(catalog):
                return
        except (ValueError, TypeError, KeyError, LeagueClientError):
            return
        with self._lock:
            self._catalog = identifiers
            self._manual.intersection_update({key for key in self._manual if key[0] in identifiers})
            self._planned = {(champion, role) for champion, roles in self._positions.items()
                             if champion in identifiers for role in roles} | self._manual
            self._priority = deque(key for key in self._priority if key[0] in identifiers)

    def start(self):
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name='CoachNativeRunes', daemon=True)
            self._thread.start()

    def close(self):
        self._stop.set()
        self._wake.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2)

    def request(self, champion_id, role, force=False):
        key = _key(champion_id, role)
        if type(force) is not bool:
            raise ValueError('invalid_force')
        with self._lock:
            self._tick()
            if force and key in self._failed:
                self._failed.pop(key, None)
                self._attempts.pop(key, None)
            if (key not in self._entries or not self._fresh(self._entries[key]['retrieved_at'])) and len(self._manual) < MAX_ENTRIES:
                self._manual.add(key)
                if self._catalog and champion_id in self._catalog:
                    self._planned.add(key)
                if key not in self._priority and key != self._current and key not in self._failed:
                    self._priority.append(key)
            result = self._status()
        self._wake.set()
        return result

    def get(self, champion_id, role):
        key = _key(champion_id, role)
        with self._lock:
            self._tick()
            entry = self._entries.get(key)
            if entry is None:
                return []
            rules = self.rules_provider()
            pages = [copy.deepcopy(page) for page in entry['pages'] if valid_runes(
                page['primary_style_id'], page['sub_style_id'], page['selected_perk_ids'], rules)]
            metadata = {'stale': not self._fresh(entry['retrieved_at']),
                        'refreshing': key in self._planned and not self._fresh(entry['retrieved_at']) and key not in self._failed,
                        'cached_at': entry['retrieved_at'],
                        'age_seconds': max(0, int(self._wall() - _timestamp(entry['retrieved_at'])))}
            for page in pages:
                page['cache'] = copy.deepcopy(metadata)
            return pages

    def roles(self, champion_id):
        _integer(champion_id)
        with self._lock:
            self._tick()
            result = []
            for role in ROLES:
                key = champion_id, role
                entry = self._entries.get(key)
                state = ('available' if entry['pages'] else 'unavailable') if entry else ('pending' if key in self._planned or key in self._manual else 'unknown')
                result.append({'role': role, 'status': state, 'source': SOURCE, 'source_kind': 'riot_client',
                               'declared': role in self._positions.get(champion_id, []) if self._positions_at else None,
                               'stale': not self._fresh(entry['retrieved_at'] if entry else self._positions_at),
                               'updated_at': entry['retrieved_at'] if entry else self._positions_at,
                               'reason': entry['unavailable_reason'] if entry else None})
            return result

    def _status(self):
        done = sum(1 for key in self._planned if key in self._entries and self._fresh(self._entries[key]['retrieved_at']))
        ready = sum(1 for key, entry in self._entries.items() if entry['pages'] and (not self._catalog or key[0] in self._catalog))
        pending = max(0, len(self._planned) - done - len(self._failed))
        if self._manifest_error and not self._current:
            state, message = 'offline', _SAFE_ERROR
        elif not self._positions_at:
            state, message = 'starting', 'Aguardando o cliente do LoL para preparar outras opções de runas.'
        elif pending or self._current or not self._fresh(self._positions_at):
            state, message = 'updating', 'Atualizando recomendações locais do cliente do LoL.'
        elif self._failed:
            state, message = 'partial', _SAFE_ERROR
        else:
            state, message = 'ready', 'Recomendações do cliente disponíveis no cache local.'
        if self._persistence_error:
            message = 'As recomendações estão em memória; não foi possível salvar todo o cache.'
        return {'state': state, 'total': len(self._planned), 'ready_count': ready, 'completed': done,
                'failed': len(self._failed), 'pending': pending, 'updated_at': self._positions_at,
                'message': message}

    def status(self):
        with self._lock:
            self._tick()
            return self._status()

    def _select(self):
        with self._lock:
            self._tick()
            if not self._catalog:
                return None
            while self._priority:
                key = self._priority.popleft()
                if key[0] in self._catalog and key not in self._failed and (key not in self._entries or not self._fresh(self._entries[key]['retrieved_at'])):
                    return key
            if not self._fresh(self._positions_at) and self._clock() >= self._retry_manifest:
                return 'positions'
            for key in sorted(self._planned):
                if key not in self._failed and (key not in self._entries or not self._fresh(self._entries[key]['retrieved_at'])):
                    return key
            return None

    def _fetch(self, job):
        retrieved_at = _iso(self._wall())
        if job == 'positions':
            raw = self.client._request('GET', '/lol-perks/v1/recommended-champion-positions')
            positions = self._normalize_positions(raw)
            with self._lock:
                positions = {champion: roles for champion, roles in positions.items() if champion in self._catalog}
                self._positions, self._positions_at = positions, retrieved_at
                self._planned = {(champion, role) for champion, roles in positions.items() for role in roles} | self._manual
                self._manifest_error = False
                self._manifest_attempts = 0
            data = {'version': VERSION, 'retrieved_at': retrieved_at,
                    'positions': {str(champion): {'recommendedPositions': [POSITIONS[role] for role in roles]}
                                  for champion, roles in positions.items()}}
            path = self.directory / 'positions.json'
        else:
            champion, role = job
            raw = self.client._request('GET', f'/lol-perks/v1/recommended-pages/champion/{champion}/position/{POSITIONS[role]}/map/11')
            # LCU may include the default role beside exact-role alternatives.
            # normalize_pages validates every DTO before discarding other roles.
            pages = normalize_pages(raw, champion, role, retrieved_at, self.rules_provider())
            reason = None if pages else 'role_fallback' if raw else 'not_provided'
            data = {'version': VERSION, 'champion_id': champion, 'role': role, 'retrieved_at': retrieved_at,
                    'pages': pages, 'unavailable_reason': reason}
            with self._lock:
                if len(self._entries) >= MAX_ENTRIES and job not in self._entries:
                    raise ValueError('cache_full')
                self._entries[job] = data
                self._attempts.pop(job, None)
            path = self.directory / 'entries' / f'{champion}-{role}.json'
        try:
            self._persist(path, data)
        except OSError:
            with self._lock:
                self._persistence_error = True

    def _run(self):
        while not self._stop.is_set():
            try:
                self._sync_catalog()
                if self._clock() < self._next_start:
                    self._wake.wait(min(.5, max(.01, self._next_start - self._clock())))
                    self._wake.clear()
                    continue
                job = self._select()
                if job is None:
                    self._wake.wait(.5)
                    self._wake.clear()
                    continue
                with self._lock:
                    self._current = job
                try:
                    self._fetch(job)
                except (LeagueClientError, ValueError, TypeError, KeyError, OSError, OverflowError):
                    with self._lock:
                        if job == 'positions':
                            self._manifest_attempts += 1
                            self._manifest_error = True
                            self._retry_manifest = self._clock() + (min(60, 5 * 2 ** min(self._manifest_attempts - 1, 4)))
                        else:
                            self._attempts[job] = self._attempts.get(job, 0) + 1
                            if self._attempts[job] >= MAX_ATTEMPTS:
                                self._failed[job] = _SAFE_ERROR
                            self._next_start = self._clock() + min(30, 2 ** self._attempts[job])
                finally:
                    with self._lock:
                        self._current = None
                    self._next_start = max(self._next_start, self._clock() + self._interval)
            except Exception:
                # A provider or corrupt public cache must not stop the application.
                with self._lock:
                    self._manifest_error = True
                self._stop.wait(2)
