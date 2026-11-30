"""Bounded public item PNG cache, filled by one local-client worker.

``request`` and ``file_ref`` use RAM only, including when the application lock
is held. Catalog reads, TLS requests and disk operations belong to the worker.
No identities, credentials or personal client resources are persisted here.
"""
from __future__ import annotations

from collections import OrderedDict, deque
import hashlib
import json
import urllib.request
import os
from pathlib import Path
import re
import stat
import tempfile
import threading
import time
import zlib

from league_client import LeagueClient, LeagueClientError, MAX_ICON, _item_icon_paths, _png_valid, _positive
from build_packages import item_recipe


ITEMS_PATH = '/lol-game-data/assets/v1/items.json'
MAX_QUEUE = 32
MAX_MEMORY_ICONS = 8_000_000
MAX_MEMORY_COUNT = 128
MAX_DISK_ICONS = 32_000_000
MAX_DISK_COUNT = 512
CATALOG_AGE = 3600
MIN_REQUEST_INTERVAL = 0.20
RETRY_DELAY = 30
ICON_WAIT = 4.5
_CACHE_NAME = re.compile(r'item-[1-9][0-9]{0,9}-[0-9a-f]{16}\.png\Z')


def _item_png_valid(raw, max_dimension=256):
    """Check CRCs, dimensions and bounded decoded scanlines before any decoder."""
    if (not _png_valid(raw) or not 0 < int.from_bytes(raw[16:20], 'big') <= max_dimension
            or not 0 < int.from_bytes(raw[20:24], 'big') <= max_dimension):
        return False
    width, height = int.from_bytes(raw[16:20], 'big'), int.from_bytes(raw[20:24], 'big')
    depth, color, compression, filtering, interlace = raw[24:29]
    allowed = {0: {1, 2, 4, 8, 16}, 2: {8, 16}, 3: {1, 2, 4, 8}, 4: {8, 16}, 6: {8, 16}}
    if depth not in allowed.get(color, set()) or compression or filtering or interlace not in (0, 1):
        return False
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color]
    passes = [(0, 0, 1, 1)] if not interlace else [
        (0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4),
        (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2)]
    rows = []
    for x, y, dx, dy in passes:
        w, h = max(0, (width - x + dx - 1) // dx), max(0, (height - y + dy - 1) // dy)
        if w and h:
            rows.extend([1 + (w * channels * depth + 7) // 8] * h)
    expected = sum(rows)
    position, compressed, headers, palette = 8, [], 0, False
    while position < len(raw):
        size = int.from_bytes(raw[position:position + 4], 'big')
        kind, value = raw[position + 4:position + 8], raw[position + 8:position + 8 + size]
        if kind == b'IHDR':
            headers += 1
        elif kind == b'IDAT':
            compressed.append(value)
        elif kind == b'PLTE':
            if not 3 <= size <= 768 or size % 3:
                return False
            palette = True
        elif kind != b'IEND' and kind[:1].isupper():
            return False
        position += size + 12
    if headers != 1 or (color == 3 and not palette):
        return False
    try:
        decoder = zlib.decompressobj()
        decoded = decoder.decompress(b''.join(compressed), expected + 1)
        if (len(decoded) != expected or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail):
            return False
        offset = 0
        for size in rows:
            if decoded[offset] > 4:
                return False
            offset += size
        return True
    except zlib.error:
        return False


def _is_link(info):
    return (stat.S_ISLNK(info.st_mode)
            or bool(getattr(info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400)))


class ItemAssets:
    def __init__(self, directory, client=None, public_catalog=None):
        self.public_catalog = public_catalog
        self.directory = Path(directory).absolute() / 'game-assets' / 'items'
        self.client = client if client is not None else LeagueClient()
        self._condition = threading.Condition(threading.RLock())
        self._stop = threading.Event()
        self._thread = None
        self._queue, self._pending = deque(), set()
        self._paths, self._refs = {}, {}
        self._icons, self._errors, self._retries = OrderedDict(), OrderedDict(), OrderedDict()
        self._catalog_updated = 0
        self._catalog_retry = 0
        self._catalog_failures = 0
        self._last_request = 0
        self._official_lock = threading.Lock()
        self._official_versions = []
        self._official_versions_at = 0
        self._official_failures = {}
        self._name_lock = threading.Lock()
        self._name_catalog = None
        self._name_retry = 0
        self._details_lock = threading.Lock()
        self._details_catalogs, self._details_retry = OrderedDict(), {}

    @classmethod
    def _clean_item_details(cls, data):
        names = cls._clean_item_names(data)
        names = {key: name for key, name in names.items()
                 if isinstance(data[key].get('gold'), dict)
                 and type(data[key]['gold'].get('total')) is int
                 and 0 <= data[key]['gold']['total'] <= 100000}
        details = {}
        for key in names:
            row = data[key]
            cost = row.get('gold', {}).get('total') if isinstance(row.get('gold'), dict) else None
            if type(cost) is not int or not 0 <= cost <= 100000:
                continue
            detail = {'cost': cost, 'boots': isinstance(row.get('tags'), list) and 'Boots' in row['tags'],
                      'attributes': ''}
            recipe = item_recipe(row.get('from', []), int(key), names)
            if recipe is not None:
                detail['from'] = recipe
            details[int(key)] = detail
        return {'names': names, 'details': details}

    def official_details(self, version):
        """Version-pinned public recipes. Reuse immutable disk cache, never query LCU.

        A cold cache needs one bounded HTTPS item.json request. Failed requests are
        throttled; callers keep their local metadata when offline.
        """
        if not isinstance(version, str) or not re.fullmatch(r'[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,4}', version):
            return {}
        limit = 8_000_000
        with self._details_lock:
            if version in self._details_catalogs:
                return self._details_catalogs[version]
            path = self.directory / f'item-details-pt_BR-{version}.json'
            document = None
            if self._safe_directory():
                try:
                    info = path.lstat()
                    if not _is_link(info) and stat.S_ISREG(info.st_mode) and info.st_size <= limit:
                        descriptor = os.open(path, os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0))
                        with os.fdopen(descriptor, 'rb') as stream:
                            opened = os.fstat(stream.fileno())
                            if not stat.S_ISREG(opened.st_mode) or (info.st_dev, info.st_ino) != (opened.st_dev, opened.st_ino):
                                raise ValueError('Cache inválido.')
                            candidate = json.loads(stream.read(limit + 1))
                        if (isinstance(candidate, dict) and candidate.get('version') == version
                                and candidate.get('type') == 'item' and candidate.get('locale') == 'pt_BR'):
                            document = candidate
                except (OSError, ValueError, TypeError, RecursionError):
                    pass
            try:
                catalog = self._clean_item_details(document.get('data')) if document else {}
                if not catalog.get('details'):
                    if time.monotonic() < self._details_retry.get(version, 0):
                        return {}
                    url = f'https://ddragon.leagueoflegends.com/cdn/{version}/data/pt_BR/item.json'
                    with urllib.request.urlopen(url, timeout=5) as response:
                        raw = response.read(limit + 1)
                    if len(raw) > limit:
                        raise ValueError('Catálogo excede limite.')
                    document = json.loads(raw)
                    if not isinstance(document, dict) or document.get('type') != 'item' or document.get('version') != version:
                        raise ValueError('Versão de itens incompatível.')
                    catalog = self._clean_item_details(document.get('data'))
                    if not catalog['details']:
                        raise ValueError('Receitas indisponíveis.')
                    # Persist only public metadata needed here, not the complete response.
                    public = {key: {'name': name, 'gold': {'total': catalog['details'][int(key)]['cost']},
                                    'tags': ['Boots'] if catalog['details'][int(key)]['boots'] else [],
                                    **({'from': catalog['details'][int(key)]['from']} if 'from' in catalog['details'][int(key)] else {'from': None})}
                              for key, name in catalog['names'].items() if int(key) in catalog['details']}
                    cached = {'type': 'item', 'version': version, 'locale': 'pt_BR', 'data': public}
                    self._persist(path.name, json.dumps(cached, ensure_ascii=False).encode('utf-8'))
                self._details_catalogs[version] = catalog
                while len(self._details_catalogs) > 3:
                    self._details_catalogs.popitem(last=False)
                self._details_retry.pop(version, None)
                return catalog
            except (OSError, ValueError, TypeError, AttributeError, RecursionError):
                self._details_retry[version] = time.monotonic() + 60
                return {}

    @staticmethod
    def _clean_item_names(data):
        if not isinstance(data, dict) or not 1 <= len(data) <= 10000:
            return {}
        return {key: row['name'].strip() for key, row in data.items()
                if isinstance(key, str) and re.fullmatch(r'[1-9][0-9]{0,6}', key)
                and isinstance(row, dict) and isinstance(row.get('name'), str)
                and 1 <= len(row['name'].strip()) <= 200 and row['name'].strip().isprintable()}

    def official_names(self):
        """Small PT-BR labels, preferring the atomic public metadata snapshot."""
        public = self.public_catalog() if self.public_catalog else {}
        if public:
            return {'locale': 'pt_BR', 'version': public['version'], 'names': public['items']['names'], 'updated': public['updated']}

        limit = 8_000_000
        with self._name_lock:
            path = self.directory / 'item-names-pt_BR.json'
            if self._name_catalog is None and self._safe_directory():
                try:
                    info = path.lstat()
                    if not _is_link(info) and stat.S_ISREG(info.st_mode) and info.st_size <= limit:
                        descriptor = os.open(path, os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0))
                        with os.fdopen(descriptor, 'rb') as stream:
                            opened = os.fstat(stream.fileno())
                            if not stat.S_ISREG(opened.st_mode) or (info.st_dev, info.st_ino) != (opened.st_dev, opened.st_ino):
                                raise ValueError('Cache inválido.')
                            cached = json.loads(stream.read(limit + 1))
                        names = self._clean_item_names({k: {'name': v} for k, v in cached.get('names', {}).items()})
                        if type(cached.get('updated')) in (int, float) and 0 <= cached['updated'] <= time.time() + 300 and cached.get('locale') == 'pt_BR' and re.fullmatch(r'[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,4}', str(cached.get('version', ''))) and names:
                            self._name_catalog = {**cached, 'names': names}
                except (OSError, ValueError, TypeError, AttributeError, RecursionError):
                    pass
            now = time.time()
            if self._name_catalog and 0 <= now - self._name_catalog.get('updated', 0) < 86400:
                return dict(self._name_catalog)
            if time.monotonic() < self._name_retry:
                return dict(self._name_catalog or {'locale': 'pt_BR', 'version': None, 'names': {}})
            try:
                if not self._official_versions or time.monotonic() - self._official_versions_at > 86400:
                    with urllib.request.urlopen('https://ddragon.leagueoflegends.com/api/versions.json', timeout=5) as response:
                        versions = json.loads(response.read(131073))
                    if not isinstance(versions, list):
                        raise ValueError('Catálogo inválido.')
                    self._official_versions = [v for v in versions[:1000] if isinstance(v, str) and re.fullmatch(r'[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,4}', v)]
                    self._official_versions_at = time.monotonic()
                version = self._official_versions[0]
                with urllib.request.urlopen(f'https://ddragon.leagueoflegends.com/cdn/{version}/data/pt_BR/item.json', timeout=5) as response:
                    raw = response.read(limit + 1)
                if len(raw) > limit:
                    raise ValueError('Catálogo excede limite.')
                names = self._clean_item_names(json.loads(raw).get('data'))
                if not names:
                    raise ValueError('Nomes indisponíveis.')
                self._name_catalog = {'locale': 'pt_BR', 'version': version, 'updated': now, 'names': names}
                self._persist('item-names-pt_BR.json', json.dumps(self._name_catalog, ensure_ascii=False).encode('utf-8'))
            except (OSError, ValueError, TypeError, AttributeError, IndexError, RecursionError):
                self._name_retry = time.monotonic() + 60
            return dict(self._name_catalog or {'locale': 'pt_BR', 'version': None, 'names': {}})

    def official_icon(self, item_id, patch, kind='item'):
        """Return a validated Data Dragon item, cached by patch and ID."""
        if type(item_id) is not int or not 0 < item_id <= 9999999 or not re.fullmatch(r'(?:[0-9]{1,3}\.[0-9]{1,3}(?:\.[0-9]{1,4})?|current)', patch):
            raise ValueError('Item inválido.')
        pinned = patch.count('.') == 2
        public = self.public_catalog() if self.public_catalog else {}
        spells = {int(key): row['key'] for key, row in public.get('spells', {}).items()} or {1:'SummonerBoost', 3:'SummonerExhaust', 4:'SummonerFlash', 6:'SummonerHaste', 7:'SummonerHeal', 11:'SummonerSmite', 12:'SummonerTeleport', 13:'SummonerMana', 14:'SummonerDot', 21:'SummonerBarrier', 32:'SummonerSnowball'}
        if kind not in ('item','spell') or (kind == 'spell' and item_id not in spells):
            raise ValueError('Asset inválido.')
        cache_patch = public.get('version', patch) if patch == 'current' else patch
        key = (kind, item_id, cache_patch)
        cache_key = 'ddragon:' + ('' if kind == 'item' else kind + ':') + cache_patch + ':' + str(item_id)
        name = 'item-%d-%s.png' % (item_id, hashlib.sha256(cache_key.encode()).hexdigest()[:16])
        with self._official_lock:
            raw = self._read_cache(name)
            if raw:
                return raw, 'image/png'
            now = time.monotonic()
            if now < self._official_failures.get(key, 0):
                raise OSError('Ícone indisponível.')
            try:
                if not pinned and not public and (not self._official_versions or now - self._official_versions_at > 86400):
                    with urllib.request.urlopen('https://ddragon.leagueoflegends.com/api/versions.json', timeout=5) as response:
                        versions = json.loads(response.read(131073))
                    if not isinstance(versions, list):
                        raise ValueError('Catálogo inválido.')
                    self._official_versions = [v for v in versions[:1000] if isinstance(v, str) and re.fullmatch(r'[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,4}', v)]
                    self._official_versions_at = now
                versions = [patch] if pinned else [public['version'], *self._official_versions] if public else self._official_versions
                if not versions:
                    raise ValueError('Catálogo vazio.')
                requested = next((v for v in versions if v.startswith(patch + '.')), None) if patch != 'current' else None
                for version in dict.fromkeys([requested, versions[0]]):
                    if not version:
                        continue
                    try:
                        asset_path = f'item/{item_id}.png' if kind == 'item' else f'spell/{spells[item_id]}.png'
                        url = f'https://ddragon.leagueoflegends.com/cdn/{version}/img/{asset_path}'
                        with urllib.request.urlopen(url, timeout=5) as response:
                            raw = response.read(MAX_ICON + 1)
                        if _item_png_valid(raw):
                            self._persist(name, raw)
                            self._prune()
                            return raw, 'image/png'
                    except (OSError, ValueError):
                        continue
            except (OSError, ValueError, TypeError):
                pass
            self._official_failures[key] = now + 300
            raise OSError('Ícone indisponível.')

    def start(self):
        with self._condition:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop.clear()
            self._thread = threading.Thread(target=self._worker, name='item-icons', daemon=True)
            self._thread.start()

    def close(self):
        self._stop.set()
        with self._condition:
            self._condition.notify_all()
            worker = self._thread
        if worker is not None and worker is not threading.current_thread():
            worker.join(timeout=2.5)

    def request(self, ids):
        """Enqueue at most 32 positive IDs without filesystem or client access."""
        if not isinstance(ids, (list, tuple, set, frozenset)):
            return
        now = time.monotonic()
        with self._condition:
            for index, item_id in enumerate(ids):
                if index >= MAX_QUEUE or len(self._pending) >= MAX_QUEUE:
                    break
                if not _positive(item_id) or item_id in self._pending:
                    continue
                current = self._icons.get(item_id)
                if current is not None and item_id in self._refs and now - self._catalog_updated < CATALOG_AGE:
                    continue
                retry = self._retries.get(item_id)
                if retry is not None and now < retry[0]:
                    continue
                self._errors.pop(item_id, None)
                self._pending.add(item_id)
                self._queue.append(item_id)
            self._condition.notify_all()

    def file_ref(self, item_id):
        """Return an already validated, committed basename; never touch disk."""
        if not _positive(item_id):
            return None
        with self._condition:
            return self._refs.get(item_id) if time.monotonic() - self._catalog_updated < CATALOG_AGE else None

    def icon(self, item_id):
        """Bounded localhost GET wait; all external work stays on the worker."""
        if not _positive(item_id):
            raise LeagueClientError('Ícone de item inválido.')
        self.request([item_id])
        deadline = time.monotonic() + ICON_WAIT
        with self._condition:
            while not self._stop.is_set():
                if item_id in self._icons and time.monotonic() - self._catalog_updated < CATALOG_AGE:
                    self._icons.move_to_end(item_id)
                    return self._icons[item_id], 'image/png'
                message = self._errors.get(item_id)
                if message:
                    raise LeagueClientError(message)
                remaining = deadline - time.monotonic()
                if remaining <= 0 or item_id not in self._pending:
                    break
                self._condition.wait(remaining)
        raise LeagueClientError('O ícone de item ainda está sendo preparado pelo cliente local.')

    def cached_icon(self, item_id, patch='current'):
        """Somente cache local: nunca consulta o cliente nem o Data Dragon."""
        if not _positive(item_id) or not re.fullmatch(r'(?:[0-9]{1,3}\.[0-9]{1,3}|current)', patch):
            raise LeagueClientError('Ícone inválido.')
        with self._condition:
            raw, name = self._icons.get(item_id), self._refs.get(item_id)
        if raw: return raw, 'image/png'
        names = [name] if isinstance(name, str) and _CACHE_NAME.fullmatch(name) else []
        for version in dict.fromkeys((patch, 'current')):
            key = 'ddragon:' + version + ':' + str(item_id)
            names.append('item-%d-%s.png' % (item_id, hashlib.sha256(key.encode()).hexdigest()[:16]))
        for cached in names:
            raw = self._read_cache(cached)
            if raw: return raw, 'image/png'
        raise LeagueClientError('Ícone local indisponível.')

    def _pace(self):
        delay = max(0, MIN_REQUEST_INTERVAL - (time.monotonic() - self._last_request))
        if self._stop.wait(delay):
            raise LeagueClientError('A preparação dos ícones foi encerrada.')
        self._last_request = time.monotonic()

    def _load_catalog(self):
        now = time.monotonic()
        if self._paths and now - self._catalog_updated < CATALOG_AGE:
            return
        if now < self._catalog_retry:
            raise LeagueClientError('Catálogo local de ícones indisponível; nova tentativa em breve.')
        try:
            self._pace()
            paths = _item_icon_paths(self.client._request('GET', ITEMS_PATH))
            if not paths:
                raise LeagueClientError('O catálogo local de ícones de itens está incompleto.')
        except (LeagueClientError, OSError, ValueError, TypeError, RecursionError):
            self._catalog_failures = min(self._catalog_failures + 1, 5)
            self._catalog_retry = time.monotonic() + min(300, RETRY_DELAY * 2 ** (self._catalog_failures - 1))
            with self._condition:
                self._paths.clear()
                self._icons.clear()
                self._refs.clear()
            # An expired catalog never authorizes icons after a failed refresh.
            raise LeagueClientError('O catálogo local de ícones de itens não está disponível agora.') from None
        with self._condition:
            changed = {key for key, value in self._paths.items() if paths.get(key) != value}
            for item_id in changed:
                self._icons.pop(item_id, None)
                self._refs.pop(item_id, None)
            self._paths = paths
            self._catalog_updated = time.monotonic()
            self._catalog_retry = self._catalog_failures = 0

    def _safe_directory(self, create=False):
        """Reject symlinks, junctions and reparse points in every ancestor."""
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

    def _read_cache(self, name):
        if not self._safe_directory():
            return None
        target = self.directory / name
        try:
            info = target.lstat()
            if _is_link(info) or not stat.S_ISREG(info.st_mode) or not 45 <= info.st_size <= MAX_ICON:
                return None
            descriptor = os.open(target, os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0))
            with os.fdopen(descriptor, 'rb') as stream:
                opened = os.fstat(stream.fileno())
                if not stat.S_ISREG(opened.st_mode) or (info.st_dev, info.st_ino) != (opened.st_dev, opened.st_ino):
                    return None
                raw = stream.read(MAX_ICON + 1)
            return raw if _item_png_valid(raw) else None
        except OSError:
            return None

    def _persist(self, name, raw):
        if not self._safe_directory(create=True):
            return False
        target, temporary = self.directory / name, None
        try:
            try:
                info = target.lstat()
                if _is_link(info) or not stat.S_ISREG(info.st_mode):
                    return False
            except FileNotFoundError:
                pass
            descriptor, temporary_name = tempfile.mkstemp(prefix=name + '.', suffix='.tmp', dir=self.directory)
            temporary = Path(temporary_name)
            with os.fdopen(descriptor, 'wb') as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            if not self._safe_directory():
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
            total, count = sum(size for _, size, _ in files), len(files)
            for _, size, path in sorted(files):
                if total <= MAX_DISK_ICONS and count <= MAX_DISK_COUNT:
                    break
                try:
                    path.unlink()
                except OSError:
                    # GDI+ may still hold this bitmap open on Windows. Keep
                    # looking for other removable files to satisfy the budget.
                    continue
                total, count = total - size, count - 1
                with self._condition:
                    self._refs = {key: value for key, value in self._refs.items() if value != path.name}
        except OSError:
            pass

    def _prepare(self, item_id):
        self._load_catalog()
        path = self._paths.get(item_id)
        if path is None:
            raise LeagueClientError('O item não possui ícone válido no catálogo atual do cliente.')
        name = 'item-' + str(item_id) + '-' + hashlib.sha256(path.encode('ascii')).hexdigest()[:16] + '.png'
        raw = self._read_cache(name)
        persisted = raw is not None
        if raw is None:
            self._pace()
            raw = self.client._asset_request(path)
            if not _item_png_valid(raw):
                raise LeagueClientError('O ícone de item recebido do cliente é inválido.')
            persisted = self._persist(name, raw)
        with self._condition:
            self._icons[item_id] = raw
            self._icons.move_to_end(item_id)
            while (len(self._icons) > MAX_MEMORY_COUNT
                   or sum(len(value) for value in self._icons.values()) > MAX_MEMORY_ICONS):
                self._icons.popitem(last=False)
            if persisted:
                self._refs[item_id] = name
            if persisted:
                self._retries.pop(item_id, None)
            else:
                # Retry a temporarily unavailable disk without hammering it on ticks.
                self._retries[item_id] = (time.monotonic() + RETRY_DELAY, 1)
            self._errors.pop(item_id, None)
        self._prune()

    def _worker(self):
        while not self._stop.is_set():
            with self._condition:
                while not self._queue and not self._stop.is_set():
                    self._condition.wait()
                if self._stop.is_set():
                    return
                item_id = self._queue.popleft()
            try:
                self._prepare(item_id)
            except (LeagueClientError, OSError, ValueError, TypeError, RecursionError):
                with self._condition:
                    failures = min(self._retries.get(item_id, (0, 0))[1] + 1, 5)
                    self._retries[item_id] = (time.monotonic() + min(300, RETRY_DELAY * 2 ** (failures - 1)), failures)
                    # Exceptions from transports/filesystems can contain private paths.
                    self._errors[item_id] = ('O ícone de item não está disponível no catálogo local agora.'
                                             if item_id not in self._paths else
                                             'Não foi possível preparar o ícone de item do cliente local.')
                    for collection in (self._retries, self._errors):
                        while len(collection) > MAX_MEMORY_COUNT:
                            collection.popitem(last=False)
            finally:
                with self._condition:
                    self._pending.discard(item_id)
                    self._condition.notify_all()
