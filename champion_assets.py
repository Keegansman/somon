"""Bounded public champion portraits from Riot Data Dragon, cached for offline use.

Status and priority requests are RAM-only. Local image readers can use disk
without waiting for network workers.
"""
from __future__ import annotations

from collections import OrderedDict, deque
import copy
from datetime import datetime, timezone
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import ssl
import stat
import tempfile
import threading
import time
from typing import NamedTuple

from item_assets import _is_link, _item_png_valid
from league_client import MAX_ICON, _label, _positive


SOURCE = 'https://developer.riotgames.com/docs/lol#data-dragon'
HOST = 'ddragon.leagueoflegends.com'
CATALOG_AGE = 24 * 60 * 60
MIN_REQUEST_INTERVAL = .20
ICON_WAIT = 4.5
MAX_QUEUE = 32
MAX_CATALOG = 2_000_000
MAX_MEMORY_ICONS = 16_000_000
MAX_DISK_ICONS = 64_000_000
MAX_CHAMPIONS = 1000
_VERSION = re.compile(r'[1-9][0-9]{0,3}\.[0-9]{1,3}\.[0-9]{1,3}\Z')
_KEY = re.compile(r'[A-Za-z0-9]{1,60}\Z')
_IMAGE = re.compile(r'[A-Za-z0-9]{1,60}\.png\Z')
_CACHE_NAME = re.compile(r'champion-([1-9][0-9]{0,6})-[0-9a-f]{16}\.png\Z')
_PUBLIC_DATA = re.compile(r'/cdn/[1-9][0-9]{0,3}\.[0-9]{1,3}\.[0-9]{1,3}/data/pt_BR/(?:item|summoner|runesReforged)\.json\Z')
_PORTRAIT_PATH = re.compile(r'/cdn/img/champion/loading/[A-Za-z0-9]{1,60}_0\.jpg\Z')
_CARD_SKIN = re.compile(r'/cdn/img/champion/(splash|loading)/[A-Za-z0-9]{1,60}_[0-9]{1,5}\.jpg\Z')
_CARD_SKILL = re.compile(r'/cdn/[1-9][0-9]{0,3}\.[0-9]{1,3}\.[0-9]{1,3}/img/(?:passive|spell)/[A-Za-z0-9_]{1,100}\.png\Z')
_CARD_ITEM = re.compile(r'/cdn/[1-9][0-9]{0,3}\.[0-9]{1,3}\.[0-9]{1,3}/img/item/[1-9][0-9]{0,6}\.png\Z')
_CARD_RUNE = re.compile(r'/cdn/img/perk-images/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.png\Z')
_CARD_CACHE_NAME = re.compile(r'card-[0-9a-f]{24}\.(?:png|jpg)\Z')
_PATH = re.compile(r'/cdn/[1-9][0-9]{0,3}\.[0-9]{1,3}\.[0-9]{1,3}/(?:data/pt_BR/champion(?:/[A-Za-z0-9]{1,60})?\.json|img/champion/[A-Za-z0-9]{1,60}\.png)\Z')


class ChampionAssetsError(Exception):
    """Public error without response bodies, credentials or private file paths."""


class CardAsset(NamedTuple):
    path: str
    format: str
    rune: tuple | None = None


def _rows(value):
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_CHAMPIONS:
        raise ChampionAssetsError('Catálogo de campeões inválido.')
    result, ids, keys = [], set(), set()
    for row in value:
        if (not isinstance(row, dict) or set(row) != {'id', 'key', 'name', 'image'}
                or not _positive(row.get('id'), 9999999) or row['id'] in ids
                or not isinstance(row.get('key'), str) or not _KEY.fullmatch(row['key'])
                or row['key'] in keys or row.get('image') != row['key'] + '.png'
                or not isinstance(row.get('name'), str) or not row['name'].strip()
                or len(row['name']) > 100):
            raise ChampionAssetsError('Catálogo de campeões inválido.')
        ids.add(row['id'])
        keys.add(row['key'])
        result.append({'id': row['id'], 'key': row['key'],
                       'name': _label(row['name'], row['key'], 100), 'image': row['image']})
    return sorted(result, key=lambda row: row['id'])


def _catalog(raw):
    value = json.loads(raw)
    data = value.get('data') if isinstance(value, dict) else None
    if not isinstance(data, dict) or not 1 <= len(data) <= MAX_CHAMPIONS:
        raise ChampionAssetsError('Catálogo de campeões inválido.')
    rows = []
    for key, row in data.items():
        if (not isinstance(row, dict) or row.get('id') != key
                or not isinstance(row.get('key'), str)
                or not re.fullmatch(r'[1-9][0-9]{0,6}', row['key'])
                or not isinstance(row.get('image'), dict)):
            raise ChampionAssetsError('Catálogo de campeões inválido.')
        rows.append({'id': int(row['key']), 'key': key, 'name': row.get('name'),
                     'image': row['image'].get('full')})
    return _rows(rows)


def _fallback_rows(values, rows, version):
    if not isinstance(values, list) or len(values) > MAX_CHAMPIONS:
        raise ChampionAssetsError('Referências do cache de campeões inválidas.')
    current = {row['id']: row for row in rows}
    result = {}
    for value in values:
        row = current.get(value.get('id')) if isinstance(value, dict) else None
        if (row is None or set(value) != {'id', 'key', 'image', 'version'}
                or type(value['id']) is not int or value['id'] in result
                or value['key'] != row['key'] or value['image'] != row['image']
                or not isinstance(value['version'], str) or not _VERSION.fullmatch(value['version'])
                or value['version'] == version):
            raise ChampionAssetsError('Referências do cache de campeões inválidas.')
        result[value['id']] = dict(value)
    return result


def _icon_name(champion_id, version, image):
    digest = hashlib.sha256((version + '/' + image).encode('ascii')).hexdigest()[:16]
    return 'champion-' + str(champion_id) + '-' + digest + '.png'


class ChampionAssets:
    def __init__(self, directory, fetcher=None, clock=None):
        self.directory = Path(directory).absolute() / 'game-assets' / 'champions'
        self._fetcher = fetcher or self._download
        self._clock = clock or time.time
        self._condition = threading.Condition(threading.RLock())
        self._portrait_lock = threading.Lock()
        self._square_transfers = tuple(threading.Lock() for _ in range(32))
        self._portrait_retry = {}
        self._card_version = None
        self._card_thread = None
        self._card_rune_fallback = None
        self._card_specs, self._card_routes, self._card_aliases = {}, {}, {}
        self._card_decks, self._card_core = {}, ()
        self._card_focus, self._card_visible = (), OrderedDict()
        self._card_selected_art = ()
        self._card_ready, self._card_failed = set(), {}
        self._card_recent = deque(maxlen=64)
        self._card_generation = 0
        self._mastery_crest_lock = threading.Lock()
        self._mastery_crest_retry = {}
        self._stop = threading.Event()
        self._thread = None
        self._initialized = self._busy = self._refreshing = False
        self._rows, self._version, self._updated_at = {}, '', None
        self._icons = OrderedDict()
        self._disk_ready, self._cache_names = set(), {}
        self._icon_versions, self._fallbacks = {}, {}
        self._queue, self._pending, self._background = deque(), set(), deque()
        self._errors, self._retries = {}, {}
        self._next_catalog, self._catalog_retry = 0, 0
        self._catalog_failures = 0
        self._source_error = self._write_error = False
        self._latest_official_version = None
        self._version_checked = None
        self._version_attempted = None
        self._version_check_error = False
        self._last_request = 0

    @staticmethod
    def _download(path, limit):
        if (path != '/api/versions.json' and not _PATH.fullmatch(path) and not _PUBLIC_DATA.fullmatch(path) and not _CARD_SKIN.fullmatch(path)
                and not _CARD_SKILL.fullmatch(path) and not _CARD_ITEM.fullmatch(path) and not _CARD_RUNE.fullmatch(path)):
            raise ChampionAssetsError('Recurso de campeão não permitido.')
        connection = http.client.HTTPSConnection(HOST, context=ssl.create_default_context(), timeout=4)
        try:
            connection.request('GET', path, headers={'Accept': 'application/octet-stream'})
            response = connection.getresponse()
            if response.status != 200:
                raise ChampionAssetsError('Fonte de ícones indisponível agora.')
            length = response.getheader('Content-Length')
            if length is not None and (not length.isascii() or not length.isdigit() or int(length) > limit):
                raise ChampionAssetsError('Resposta de ícone inválida.')
            raw = response.read(limit + 1)
            if len(raw) > limit:
                raise ChampionAssetsError('Resposta de ícone inválida.')
            return raw
        except (OSError, ValueError, http.client.HTTPException):
            raise ChampionAssetsError('Fonte de ícones indisponível agora.') from None
        finally:
            connection.close()

    def refresh_catalog(self):
        """Wake the bounded icon worker after a complete metadata patch activation."""
        with self._condition:
            self._patch_refresh_requested = True
            self._next_catalog = self._catalog_retry = 0
            self._condition.notify_all()

    def start(self):
        with self._condition:
            if self._thread is not None or self._stop.is_set():
                return
            self._thread = threading.Thread(target=self._worker, name='champion-icons', daemon=True)
            self._thread.start()
        self.start_card_cache()

    def close(self):
        self._stop.set()
        with self._condition:
            self._condition.notify_all()
            workers = (self._thread, self._card_thread)
        for worker in workers:
            if worker is not None and worker is not threading.current_thread():
                worker.join(timeout=2.5)

    def request(self, ids):
        if not isinstance(ids, (list, tuple, set, frozenset)):
            return
        with self._condition:
            if self._stop.is_set():
                return
            for index, champion_id in enumerate(ids):
                if index >= MAX_QUEUE or len(self._pending) >= MAX_QUEUE:
                    break
                if (not _positive(champion_id, 9999999) or champion_id in self._pending
                        or champion_id in self._icons and self._icon_versions.get(champion_id) == self._version
                        or self._clock() < self._retries.get(champion_id, (0, 0))[0]):
                    continue
                self._errors.pop(champion_id, None)
                self._queue.append(champion_id)
                self._pending.add(champion_id)
            self._condition.notify_all()

    def status(self):
        with self._condition:
            ready = len(self._disk_ready | set(self._icons))
            stale = sum(self._icon_versions.get(champion_id) != self._version
                        for champion_id in self._disk_ready | set(self._icons))
            total = len(self._rows)
            state = ('starting' if not self._initialized else 'offline' if self._source_error
                     else 'partial' if self._errors or stale
                     else 'updating' if self._refreshing or ready < total else 'ready' if total else 'waiting')
            message = ('Preparando os ícones dos campeões.' if state == 'starting' else
                       'Fonte indisponível agora; usando os ícones já salvos.' if state == 'offline' else
                       'Alguns ícones ainda não estão disponíveis; os já salvos continuam no cache.' if state == 'partial' else
                       'Salvando os ícones dos campeões em segundo plano.' if state == 'updating' else
                       'Ícones dos campeões disponíveis neste computador.' if state == 'ready' else
                       'Aguardando o catálogo de campeões.')
            if self._write_error:
                message += ' Algumas imagens estão só na memória; não foi possível salvar o cache agora.'
            if stale:
                message += ' Usando ' + str(stale) + ' cópias anteriores enquanto os ícones atuais são preparados.'
            return {'available': bool(total), 'version': self._version or None,
                    'updated_at': self._updated_at, 'state': state, 'ready': ready, 'total': total,
                    'latest_official_version': self._latest_official_version,
                    'version_checked_at': datetime.fromtimestamp(self._version_checked, timezone.utc).isoformat(timespec='seconds') if self._version_checked is not None else None,
                    'version_attempted_at': datetime.fromtimestamp(self._version_attempted, timezone.utc).isoformat(timespec='seconds') if self._version_attempted is not None else None,
                    'version_check_error': self._version_check_error,
                    'version_check_pending': self._refreshing,
                    'new_version_available': bool(self._latest_official_version and self._version and tuple(map(int, self._latest_official_version.split('.'))) > tuple(map(int, self._version.split('.')))),
                    'message': message, 'stale_icons': stale, 'champions': [
                        {'id': row['id'], 'name': row['name'], 'key': row['key'],
                         'icon': '/assets/game/champion/' + str(row['id']) + '.png'}
                        for row in self._rows.values()]}

    def icon(self, champion_id):
        if not _positive(champion_id, 9999999):
            raise ChampionAssetsError('Ícone de campeão inválido.')
        self.request([champion_id])
        deadline = time.monotonic() + ICON_WAIT
        with self._condition:
            while not self._stop.is_set():
                if champion_id in self._icons:
                    self._icons.move_to_end(champion_id)
                    return self._icons[champion_id], 'image/png'
                if champion_id in self._errors or self._rows and champion_id not in self._rows:
                    raise ChampionAssetsError('Ícone de campeão indisponível no cache agora.')
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                self._condition.wait(remaining)
        raise ChampionAssetsError('O ícone de campeão ainda está sendo preparado.')

    def cached_icon(self, champion_id):
        """Imagem já armazenada, sem enfileirar downloads ou consultas."""
        if not _positive(champion_id, 9999999): raise ChampionAssetsError('Campeão inválido.')
        with self._condition:
            raw = self._icons.get(champion_id)
            row, version = self._rows.get(champion_id), self._version
            name = self._cache_names.get(champion_id)
            if not name and row and version: name = _icon_name(champion_id, version, row['image'])
        if raw: return raw, 'image/png'
        raw = self._read(name, MAX_ICON) if name and _CACHE_NAME.fullmatch(name) else None
        if raw and _item_png_valid(raw): return raw, 'image/png'
        raise ChampionAssetsError('Ícone local indisponível.')

    @staticmethod
    def _portrait_valid(raw, *, splash=False):
        if not isinstance(raw, bytes) or not 16 <= len(raw) <= 1_000_000 or not raw.startswith(b'\xff\xd8') or not raw.endswith(b'\xff\xd9'):
            return False
        pos = 2
        while pos + 4 <= len(raw):
            if raw[pos] != 255: return False
            marker = raw[pos + 1]; pos += 2
            if marker in (0xd8, 0xd9): continue
            if marker == 0xda: return False
            length = int.from_bytes(raw[pos:pos+2], 'big')
            if length < 2 or pos + length > len(raw): return False
            if marker in (0xc0, 0xc1, 0xc2):
                if length < 8: return False
                height, width = int.from_bytes(raw[pos+3:pos+5], 'big'), int.from_bytes(raw[pos+5:pos+7], 'big')
                return 0 < height < width <= 2048 if splash else 0 < width < height <= 2048
            pos += length
        return False

    def mastery_crest(self, level):
        """On-demand official game crest mirrored by CommunityDragon; preserve original PNG."""
        if type(level) is not int or level not in range(1,11):
            raise ChampionAssetsError('Brasão de maestria inválido.')
        name=f'mastery-crest-2506-{level}.png'
        with self._mastery_crest_lock:
            raw=self._read(name,1_000_000)
            if raw and _item_png_valid(raw,max_dimension=1024):return raw,'image/png'
            if self._stop.is_set() or self._clock()<self._mastery_crest_retry.get(level,0):
                raise ChampionAssetsError('Brasão indisponível.')
            connection=http.client.HTTPSConnection('raw.communitydragon.org',timeout=4,context=ssl.create_default_context())
            try:
                path=f'/latest/plugins/rcp-fe-lol-shared-components/global/default/mastery-{level}.png'
                connection.request('GET',path,headers={'Accept':'image/png'})
                response=connection.getresponse()
                if response.status!=200:raise ChampionAssetsError('Brasão indisponível.')
                raw=response.read(1_000_001)
                if not _item_png_valid(raw,max_dimension=1024):raise ChampionAssetsError('Brasão inválido.')
                self._persist(name,raw)
                return raw,'image/png'
            except (OSError,ValueError,http.client.HTTPException,ChampionAssetsError):
                self._mastery_crest_retry[level]=self._clock()+300
                raise ChampionAssetsError('Brasão indisponível.') from None
            finally:connection.close()

    def portrait(self, champion_id):
        if not _positive(champion_id, 9999999): raise ChampionAssetsError('Campeão inválido.')
        with self._condition:
            row = self._rows.get(champion_id)
            key = row.get('key') if row else None
        if not isinstance(key, str) or not _KEY.fullmatch(key): raise ChampionAssetsError('Campeão indisponível.')
        name = 'portrait-' + str(champion_id) + '-' + hashlib.sha256(key.encode('ascii')).hexdigest()[:12] + '.jpg'
        with self._portrait_lock:
            raw = self._read(name, 1_000_000)
            if raw and self._portrait_valid(raw): return raw, 'image/jpeg'
            if self._stop.is_set() or self._clock() < self._portrait_retry.get(champion_id, 0):
                raise ChampionAssetsError('Retrato indisponível.')
            try:
                raw = self._fetcher('/cdn/img/champion/loading/' + key + '_0.jpg', 1_000_000)
                if not self._portrait_valid(raw): raise ChampionAssetsError('Retrato inválido.')
                if self._safe_directory(create=True):
                    existing = []
                    for file in self.directory.glob('portrait-*.jpg'):
                        try:
                            info = file.lstat()
                            if not _is_link(info) and stat.S_ISREG(info.st_mode): existing.append((info.st_mtime, file))
                        except OSError: pass
                    if len(existing) < 64: self._persist(name, raw)
                return raw, 'image/jpeg'
            except (OSError, ValueError, ChampionAssetsError):
                self._portrait_retry[champion_id] = self._clock() + 300
                raise ChampionAssetsError('Retrato indisponível.') from None

    def configure_card_cache(self, catalog, package, rune_fallback=None):
        """Register the versioned P15 allowlist before the application workers start."""
        version = catalog.get('asset_version')
        if not package or not isinstance(version, str) or not _VERSION.fullmatch(version):
            return
        self._card_version = version
        self._card_rune_fallback = rune_fallback
        core = {}

        def register(route, path, format='png', *, name=None, rune=None, essential=True):
            suffix = 'png' if format == 'png' else 'jpg'
            if name is None:
                source = version + path if rune else path
                name = f"card-{hashlib.sha256(source.encode('ascii')).hexdigest()[:24]}.{suffix}"
            self._card_specs.setdefault(name, CardAsset(path, format, rune))
            self._card_routes[route] = name
            self._card_aliases.setdefault(name, []).append(route)
            if essential:
                core[name] = None
            return name

        rune_ids = {}
        item_ids = (set(package.get('item_names', {})) | set(catalog.get('evolution_item_ids', []))
                    | set(catalog.get('purchase_item_names', {})))
        by_champion = {}
        for build in package['builds']:
            by_champion.setdefault(build['champion_id'], []).append(build)
            rune_ids.update((str(id_), 'perk') for id_ in build['runes'])
            rune_ids.update((str(build[key]), 'style') for key in ('primary', 'secondary'))
        for id_, path in catalog['rune_assets'].items():
            kind = rune_ids.get(id_)
            if not kind or not path.startswith('/lol-game-data/assets/v1/'):
                continue
            source = path.replace('/lol-game-data/assets/v1/', '/cdn/img/', 1)
            if _CARD_RUNE.fullmatch(source):
                register(f'{kind}/{id_}', source, rune=(kind, int(id_), path))

        for cid, card in catalog['champions'].items():
            if not re.fullmatch(r'[1-9][0-9]{0,6}', cid):
                continue
            base = _PORTRAIT_PATH.fullmatch(card.get('skins', {}).get('0', {}).get('loading', ''))
            if not base:
                continue
            key = base[0].rsplit('/', 1)[1].removesuffix('_0.jpg')
            portrait = register(f'portrait/{cid}', f'/cdn/{version}/img/champion/{key}.png',
                                name=_icon_name(int(cid), version, key + '.png'))
            deck = [portrait]
            for slot, ability in card.get('skills', {}).items():
                if slot in 'PQWER' and _CARD_SKILL.fullmatch(ability['asset']):
                    deck.append(register(f'{cid}/skill/{slot}', ability['asset']))
            items = set()
            for build in by_champion.get(int(cid), []):
                if build['id'] not in card['variants']:
                    continue
                for kind, ids in (('style', [build['primary'], build['secondary']]), ('perk', build['runes'])):
                    deck.extend(self._card_routes[key] for id_ in ids
                                if (key := f'{kind}/{id_}') in self._card_routes)
                items.update(id_ for group in build['items'].values() for id_ in group)
                items.update(build.get('purchase_order', ()))
                variant = card['variants'][build['id']]
                items.update(variant.get('purchase', {}).get('asset_ids', []))
                combinations = variant.get('combinations', [])
                for slots in [variant['initial'], *(row['slots'] for row in combinations)]:
                    items.update(id_ for id_ in slots if id_ is not None)
                for evolutions in [variant.get('base_evolutions', []), *(row.get('evolutions', []) for row in combinations)]:
                    items.update(row['final_item_id'] for row in evolutions)
            for id_ in sorted(items):
                if str(id_) not in item_ids and id_ not in item_ids:
                    continue
                route = f'item/{id_}'
                name = self._card_routes.get(route)
                deck.append(name or register(route, f'/cdn/{version}/img/item/{id_}.png'))
            self._card_decks[int(cid)] = tuple(dict.fromkeys(deck))
            for number, skin in card.get('skins', {}).items():
                for kind in ('loading', 'splash'):
                    path = skin.get(kind, '')
                    match = _CARD_SKIN.fullmatch(path)
                    if not match or match[1] != kind:
                        continue
                    name = None
                    if number == '0' and kind == 'loading':
                        name = 'portrait-' + cid + '-' + hashlib.sha256(key.encode('ascii')).hexdigest()[:12] + '.jpg'
                    register(f'{cid}/skin/{number}/{kind}', path, kind, name=name, essential=False)
        self._card_core = tuple(core)

    def start_card_cache(self):
        with self._condition:
            if not self._card_core or self._card_thread is not None or self._stop.is_set():
                return
            self._card_thread = threading.Thread(target=self._card_worker, name='champion-card-cache', daemon=True)
            self._card_thread.start()

    def prioritize_card(self, champion_id):
        with self._condition:
            self._card_focus = self._card_decks.get(champion_id, ())
            self._condition.notify_all()

    def card_cache_status(self):
        with self._condition:
            total = len(self._card_core)
            ready = sum(name in self._card_ready for name in self._card_core)
            failed = sum(name in self._card_failed for name in self._card_core)
            return {'version': self._card_version, 'total': total, 'ready': ready, 'failed': failed,
                    'recent': list(self._card_recent)}

    @staticmethod
    def _valid_card_asset(spec, raw):
        if spec.format == 'png':
            return _item_png_valid(raw, max_dimension=512 if spec.rune else 256)
        return ChampionAssets._portrait_valid(raw, splash=spec.format == 'splash')

    def cached_card_image(self, route, version=None):
        """Read a prepared image, or queue a missing one without waiting for the source."""
        if version is not None and version != self._card_version:
            raise ChampionAssetsError('Versão da ficha indisponível.')
        name = self._card_routes.get(route)
        if name is None:
            raise ChampionAssetsError('Arte da ficha indisponível.')
        spec = self._card_specs[name]
        raw = self._read(name, MAX_ICON if spec.format == 'png' else 1_000_000)
        if self._valid_card_asset(spec, raw):
            return raw, 'image/png' if spec.format == 'png' else 'image/jpeg'
        with self._condition:
            self._card_ready.discard(name)
            if not self._stop.is_set():
                self._card_visible.setdefault(name, None)
                if route.endswith('/splash'):
                    self._card_selected_art = (name,)
                if len(self._card_visible) > 64:
                    self._card_visible.popitem(last=False)
                self._condition.notify_all()
        raise ChampionAssetsError('Arte local em preparação.')

    def _prepare_card_asset(self, name):
        square = _CACHE_NAME.fullmatch(name)
        if square:
            with self._square_transfers[int(square[1]) % len(self._square_transfers)]:
                return self._save_card_asset(name)
        if name.startswith('portrait-'):
            with self._portrait_lock:
                return self._save_card_asset(name)
        return self._save_card_asset(name)

    def _save_card_asset(self, name):
        spec = self._card_specs[name]
        limit = MAX_ICON if spec.format == 'png' else 1_000_000
        raw = self._read(name, limit)
        if self._valid_card_asset(spec, raw):
            return True
        if self._stop.wait(MIN_REQUEST_INTERVAL):
            return False
        rune = self._card_rune_fallback if spec.rune else None
        try:
            raw = (rune(*spec.rune) if rune else None) or self._fetcher(spec.path, limit)
        except (ChampionAssetsError, OSError, ValueError):
            raw = rune(*spec.rune, client=True) if rune else None
        if not self._valid_card_asset(spec, raw) or not self._persist(name, raw):
            return False
        if spec.format != 'png' and _CARD_CACHE_NAME.fullmatch(name):
            self._prune_card_cache()
        return True

    def _card_worker(self):
        self._prune_card_cache()
        # Validate earlier on-disk copies without issuing any network request on restart.
        for name in self._card_core:
            if self._stop.is_set():
                return
            spec = self._card_specs[name]
            if self._valid_card_asset(spec, self._read(name, MAX_ICON)):
                with self._condition:
                    self._card_ready.add(name)
        while not self._stop.is_set():
            with self._condition:
                now = self._clock()
                name = next((name for name in (*self._card_selected_art, *self._card_focus, *self._card_visible, *self._card_core)
                             if name not in self._card_ready and self._card_failed.get(name, 0) <= now), None)
                if name is None:
                    self._condition.wait(1)
                    continue
            ready = self._prepare_card_asset(name)
            with self._condition:
                if ready:
                    self._card_ready.add(name)
                    self._card_failed.pop(name, None)
                    self._card_visible.pop(name, None)
                    self._card_generation += 1
                    self._card_recent.extend((route, self._card_generation) for route in self._card_aliases[name])
                else:
                    self._card_failed[name] = self._clock() + 300

    def _prune_card_cache(self):
        if not self._safe_directory():
            return
        try:
            art = []
            for path in self.directory.iterdir():
                if not _CARD_CACHE_NAME.fullmatch(path.name):
                    continue
                info = path.lstat()
                if _is_link(info) or not stat.S_ISREG(info.st_mode):
                    continue
                if path.name not in self._card_specs:
                    path.unlink(missing_ok=True)
                elif path.suffix == '.jpg':
                    art.append((info.st_mtime, info.st_size, path))
            remaining, count = sum(row[1] for row in art), len(art)
            for _, size, path in sorted(art):
                if remaining <= MAX_DISK_ICONS and count <= 128:
                    break
                path.unlink(missing_ok=True)
                with self._condition:
                    self._card_ready.discard(path.name)
                remaining, count = remaining - size, count - 1
        except OSError:
            pass

    def _safe_directory(self, create=False):
        for path in reversed((self.directory, *self.directory.parents)):
            try:
                info = path.lstat()
            except FileNotFoundError:
                if not create:
                    return False
                try:
                    path.mkdir()
                    info = path.lstat()
                except OSError:
                    return False
            except OSError:
                return False
            if _is_link(info) or not stat.S_ISDIR(info.st_mode):
                return False
        return True

    def _read(self, name, limit):
        if not self._safe_directory():
            return None
        target = self.directory / name
        try:
            info = target.lstat()
            if _is_link(info) or not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= limit:
                return None
            flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
            with os.fdopen(os.open(target, flags), 'rb') as stream:
                opened = os.fstat(stream.fileno())
                if not stat.S_ISREG(opened.st_mode) or (info.st_dev, info.st_ino) != (opened.st_dev, opened.st_ino):
                    return None
                raw = stream.read(limit + 1)
            return raw if len(raw) <= limit else None
        except OSError:
            return None

    def _persist(self, name, raw):
        if self._stop.is_set() or not self._safe_directory(create=True):
            return False
        target, temporary = self.directory / name, None
        try:
            try:
                info = target.lstat()
                if _is_link(info) or not stat.S_ISREG(info.st_mode):
                    return False
            except FileNotFoundError:
                pass
            descriptor, filename = tempfile.mkstemp(prefix=name + '.', suffix='.tmp', dir=self.directory)
            temporary = Path(filename)
            with os.fdopen(descriptor, 'wb') as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            if self._stop.is_set() or not self._safe_directory():
                return False
            os.replace(temporary, target)
            return True
        except OSError:
            return False
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    pass

    def _adopt(self, version, rows, updated, fallbacks=None):
        with self._condition:
            if self._stop.is_set():
                return
            changed = version != self._version or rows != list(self._rows.values())
            compatible = {row['id'] for row in rows if row['id'] in self._rows
                          and self._rows[row['id']]['key'] == row['key']
                          and self._rows[row['id']]['image'] == row['image']}
            self._version, self._rows = version, {row['id']: row for row in rows}
            self._fallbacks = dict(fallbacks or {})
            self._updated_at = datetime.fromtimestamp(updated, timezone.utc).isoformat(timespec='seconds')
            self._next_catalog = updated + CATALOG_AGE
            if changed:
                self._icons = OrderedDict((key, value) for key, value in self._icons.items() if key in compatible)
                self._disk_ready.intersection_update(compatible)
                self._cache_names = {key: value for key, value in self._cache_names.items() if key in compatible}
                self._icon_versions = {key: value for key, value in self._icon_versions.items() if key in compatible}
                self._errors.clear()
                self._retries.clear()
            self._background = deque(row['id'] for row in rows if row['id'] not in self._disk_ready
                                     or self._icon_versions.get(row['id']) != version)
            self._condition.notify_all()

    def _initialize(self):
        try:
            raw = self._read('catalog.json', MAX_CATALOG)
            value = json.loads(raw) if raw else None
            if (isinstance(value, dict) and type(value.get('schema')) is int and value['schema'] in (1, 2)
                    and set(value) == ({'schema', 'version', 'updated', 'champions'}
                                       | ({'fallbacks'} if value['schema'] == 2 else set()))
                    and isinstance(value['version'], str) and _VERSION.fullmatch(value['version'])
                    and type(value['updated']) in (int, float) and 0 <= value['updated'] <= self._clock() + 300):
                rows = _rows(value['champions'])
                fallbacks = _fallback_rows(value.get('fallbacks', []), rows, value['version'])
                self._adopt(value['version'], rows, value['updated'], fallbacks)
                self._latest_official_version = value['version']
                self._version_checked = value['updated']
        except (OSError, ValueError, TypeError, RecursionError, ChampionAssetsError, OverflowError):
            pass
        try:
            raw = self._read('version-status.json', 4096)
            saved = json.loads(raw) if raw else None
            if (isinstance(saved, dict) and set(saved) == {'schema', 'latest', 'checked', 'attempted', 'error'}
                    and saved['schema'] == 1 and type(saved['schema']) is int
                    and (saved['latest'] is None or isinstance(saved['latest'], str) and _VERSION.fullmatch(saved['latest']))
                    and all(value is None or type(value) in (int, float) and 0 <= value <= self._clock() + 300 for value in (saved['checked'], saved['attempted']))
                    and type(saved['error']) is bool):
                self._latest_official_version, self._version_checked = saved['latest'], saved['checked']
                self._version_attempted, self._version_check_error = saved['attempted'], saved['error']
        except (OSError, ValueError, TypeError, RecursionError, OverflowError):
            pass
        with self._condition:
            self._initialized = True
        self._prune()

    def _pace(self):
        delay = max(0, MIN_REQUEST_INTERVAL - (time.monotonic() - self._last_request))
        if self._stop.wait(delay):
            raise ChampionAssetsError('Preparação de ícones encerrada.')
        self._last_request = time.monotonic()

    def _fetch(self, path, limit):
        self._pace()
        raw = self._fetcher(path, limit)
        if self._stop.is_set() or not isinstance(raw, bytes) or len(raw) > limit:
            raise ChampionAssetsError('Resposta de ícone inválida.')
        return raw

    def _refresh(self):
        with self._condition:
            self._refreshing = True
            self._version_attempted = self._clock()
        try:
            versions = json.loads(self._fetch('/api/versions.json', 100000))
            if (not isinstance(versions, list) or not 1 <= len(versions) <= 2000
                    or not isinstance(versions[0], str) or not _VERSION.fullmatch(versions[0])):
                raise ChampionAssetsError('Versão dos ícones inválida.')
            version = versions[0]
            with self._condition:
                self._latest_official_version = version
                self._version_checked = self._clock()
            rows = (list(self._rows.values()) if version == self._version and self._rows else
                    _catalog(self._fetch('/cdn/' + version + '/data/pt_BR/champion.json', MAX_CATALOG)))
            fallbacks = {}
            for row in rows:
                champion_id, old = row['id'], self._rows.get(row['id'])
                if old is None or old['key'] != row['key'] or old['image'] != row['image']:
                    continue
                if version == self._version:
                    if champion_id in self._fallbacks and self._icon_versions.get(champion_id) != version:
                        fallbacks[champion_id] = dict(self._fallbacks[champion_id])
                else:
                    previous = self._fallbacks.get(champion_id)
                    actual = self._icon_versions.get(champion_id) if champion_id in self._disk_ready else None
                    prior_version = actual or (previous['version'] if previous else self._version)
                    fallbacks[champion_id] = {'id': champion_id, 'key': row['key'],
                                               'image': row['image'], 'version': prior_version}
            updated = self._clock()
            manifest = {'schema': 2, 'version': version, 'updated': updated, 'champions': rows,
                        'fallbacks': list(fallbacks.values())}
            saved = self._persist('catalog.json', json.dumps(manifest, ensure_ascii=False, allow_nan=False).encode('utf-8'))
            self._adopt(version, rows, updated, fallbacks)
            with self._condition:
                self._source_error = False
                self._version_check_error = False
                self._catalog_retry = self._catalog_failures = 0
                self._write_error = not saved
        except (OSError, ValueError, TypeError, RecursionError, ChampionAssetsError):
            with self._condition:
                self._source_error = True
                self._version_check_error = True
                self._catalog_failures = min(5, self._catalog_failures + 1)
                self._catalog_retry = self._clock() + min(300, 30 * 2 ** (self._catalog_failures - 1))
        finally:
            with self._condition:
                version_status = {'schema': 1, 'latest': self._latest_official_version, 'checked': self._version_checked,
                                  'attempted': self._version_attempted, 'error': self._version_check_error}
            saved_status = self._persist('version-status.json', json.dumps(version_status, allow_nan=False).encode('utf-8'))
            with self._condition:
                if not saved_status and not self._stop.is_set():
                    self._write_error = True
                self._refreshing = False
                self._condition.notify_all()

    def _prepare(self, champion_id):
        with self._square_transfers[champion_id % len(self._square_transfers)]:
            self._prepare_square(champion_id)

    def _prepare_square(self, champion_id):
        row = self._rows.get(champion_id)
        if row is None:
            raise ChampionAssetsError('Campeão não disponível no catálogo.')
        version = self._version
        name = _icon_name(champion_id, version, row['image'])
        raw = self._read(name, MAX_ICON)
        persisted = raw is not None and _item_png_valid(raw)
        if not persisted:
            previous = self._fallbacks.get(champion_id)
            if previous and champion_id not in self._icons:
                old_name = _icon_name(champion_id, previous['version'], previous['image'])
                old_raw = self._read(old_name, MAX_ICON)
                if old_raw is not None and _item_png_valid(old_raw):
                    self._remember(champion_id, old_raw, previous['version'], old_name, True)
            raw = self._fetch('/cdn/' + version + '/img/champion/' + row['image'], MAX_ICON)
            if not _item_png_valid(raw):
                raise ChampionAssetsError('Ícone de campeão inválido.')
            persisted = self._persist(name, raw)
        if self._stop.is_set() or version != self._version:
            return
        self._remember(champion_id, raw, version, name, persisted)
        with self._condition:
            if persisted:
                self._fallbacks.pop(champion_id, None)
            self._errors.pop(champion_id, None)
            self._retries.pop(champion_id, None)
        self._prune()

    def _remember(self, champion_id, raw, version, name, persisted):
        with self._condition:
            if self._stop.is_set():
                return
            self._icons[champion_id] = raw
            self._icon_versions[champion_id] = version
            self._icons.move_to_end(champion_id)
            while sum(len(value) for value in self._icons.values()) > MAX_MEMORY_ICONS:
                self._icons.popitem(last=False)
            self._cache_names[champion_id] = name
            if persisted:
                self._disk_ready.add(champion_id)
            else:
                self._disk_ready.discard(champion_id)
                self._write_error = True
            self._condition.notify_all()

    def _prune(self):
        if not self._safe_directory():
            return
        try:
            files = []
            for path in self.directory.iterdir():
                if not _CACHE_NAME.fullmatch(path.name):
                    continue
                info = path.lstat()
                if not _is_link(info) and stat.S_ISREG(info.st_mode):
                    files.append((info.st_mtime, info.st_size, path))
            total = sum(size for _, size, _ in files)
            for _, size, path in sorted(files):
                if total <= MAX_DISK_ICONS:
                    break
                try:
                    path.unlink()
                except OSError:
                    continue
                total -= size
                with self._condition:
                    for champion_id, name in list(self._cache_names.items()):
                        if name == path.name:
                            self._disk_ready.discard(champion_id)
        except OSError:
            pass

    def step(self):
        """One worker unit, exposed for deterministic tests without a thread."""
        with self._condition:
            if self._stop.is_set() or self._busy:
                return False
            self._busy = True
        worked = False
        try:
            if not self._initialized:
                self._initialize()
            with self._condition:
                if getattr(self, '_patch_refresh_requested', False):
                    self._next_catalog = self._catalog_retry = 0
                    self._patch_refresh_requested = False
            if self._clock() >= max(self._next_catalog, self._catalog_retry):
                self._refresh()
                worked = True
            with self._condition:
                if self._stop.is_set() or not self._rows:
                    return worked
                champion_id = None
                while self._queue or self._background:
                    candidate = self._queue.popleft() if self._queue else self._background.popleft()
                    if self._clock() >= self._retries.get(candidate, (0, 0))[0]:
                        champion_id = candidate
                        break
                    self._pending.discard(candidate)
                if champion_id is None:
                    champion_id = next((key for key, retry in self._retries.items() if self._clock() >= retry[0]), None)
                if champion_id is None:
                    return worked
            try:
                self._prepare(champion_id)
            except (OSError, ValueError, TypeError, RecursionError, ChampionAssetsError):
                with self._condition:
                    if not self._stop.is_set():
                        failures = min(5, self._retries.get(champion_id, (0, 0))[1] + 1)
                        self._retries[champion_id] = (self._clock() + min(300, 30 * 2 ** (failures - 1)), failures)
                        self._errors[champion_id] = 'Ícone de campeão indisponível agora.'
                        while len(self._errors) > MAX_CHAMPIONS:
                            oldest = next(iter(self._errors))
                            self._errors.pop(oldest, None)
                            self._retries.pop(oldest, None)
            finally:
                with self._condition:
                    self._pending.discard(champion_id)
                    self._condition.notify_all()
            return True
        finally:
            with self._condition:
                self._busy = False

    def _worker(self):
        while not self._stop.is_set():
            if not self.step():
                with self._condition:
                    if not self._stop.is_set():
                        self._condition.wait(.5)
