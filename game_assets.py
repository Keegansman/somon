"""Public rune data and bounded PNGs from the installed, verified League client.

Personal rune pages are read only for the editor and never persisted here.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
import re
import threading
import time

from league_client import LeagueClient, LeagueClientError, _label, _positive, _PERK_ASSET_PATH, _png_valid, MAX_ICON


MAX_CATALOG = 600_000
CATALOG_AGE = 6 * 60 * 60
MAX_MEMORY_ICONS = 16_000_000
MAX_DISK_ICONS = 64_000_000
SLOT_TYPES = {'kKeyStone', 'kMixedRegularSplashable', 'kStatMod'}


class GameAssets:
    def __init__(self, directory, client=None, clock=None):
        self.directory = Path(directory) / 'game-assets'
        self.client = client if client is not None else LeagueClient()
        self.clock = clock if clock is not None else time.time
        self.lock = threading.RLock()
        self.fetch_lock = threading.Lock()
        self.icons = {}
        self.data = None
        self.raw = None
        self.paths = {}
        self.updated = 0
        self.retry_after = 0
        self._load()
        self._prune_icons()

    def _prune_icons(self):
        try:
            files = []
            for path in self.directory.glob('*.png'):
                # Only files created by this component, with fixed numeric IDs and path hashes.
                if re.fullmatch(r'(?:perk|style)-[1-9][0-9]{0,9}-[0-9a-f]{16}\.png', path.name) and not path.is_symlink():
                    stat = path.stat()
                    files.append((stat.st_mtime, stat.st_size, path))
            remaining = sum(size for _, size, _ in files)
            for _, size, path in sorted(files):
                if remaining <= MAX_DISK_ICONS:
                    break
                path.unlink()
                remaining -= size
        except OSError:
            pass

    @staticmethod
    def _catalog(styles, perks):
        if (not isinstance(styles, list) or not 1 <= len(styles) <= 20
                or not isinstance(perks, list) or not 9 <= len(perks) <= 1000):
            raise LeagueClientError('O catálogo de runas do cliente está incompleto.')
        result_styles, result_perks, raw_styles, raw_perks, paths = [], [], [], [], {}
        seen_perks = set()
        for perk in perks:
            if not isinstance(perk, dict) or not _positive(perk.get('id')) or perk['id'] in seen_perks:
                raise LeagueClientError('O catálogo de runas do cliente está incompleto.')
            perk_id, path = perk['id'], perk.get('iconPath')
            if not isinstance(path, str) or len(path) > 300 or not _PERK_ASSET_PATH.fullmatch(path):
                raise LeagueClientError('Um ícone de runa do catálogo é inválido.')
            seen_perks.add(perk_id)
            name = _label(perk.get('name'), 'Runa ' + str(perk_id), 100)
            description = _label(perk.get('shortDesc') or perk.get('longDesc'), '', 1600)
            result_perks.append({'id': perk_id, 'name': name, 'description': description,
                                 'icon': '/assets/game/perk/' + str(perk_id) + '.png'})
            raw_perks.append({'id': perk_id, 'name': name, 'shortDesc': description, 'iconPath': path})
            paths[('perk', perk_id)] = path
        seen_styles = set()
        for style in styles:
            if not isinstance(style, dict) or not _positive(style.get('id')) or style['id'] in seen_styles:
                raise LeagueClientError('O catálogo de árvores de runas está incompleto.')
            style_id, path = style['id'], style.get('iconPath')
            slots, allowed, default_perks = style.get('slots'), style.get('allowedSubStyles'), style.get('defaultPerks')
            default_sub = style.get('defaultSubStyle')
            if (not isinstance(path, str) or len(path) > 300 or not _PERK_ASSET_PATH.fullmatch(path)
                    or not isinstance(slots, list) or len(slots) != 7
                    or not isinstance(allowed, list) or not 1 <= len(allowed) <= 19
                    or not all(_positive(value) and value != style_id for value in allowed)
                    or len(set(allowed)) != len(allowed) or default_sub not in allowed
                    or not isinstance(default_perks, list) or len(default_perks) != 9
                    or not all(type(value) is int and value in seen_perks for value in default_perks)):
                raise LeagueClientError('O catálogo de árvores de runas está incompleto.')
            clean_slots = []
            for slot in slots:
                if (not isinstance(slot, dict) or slot.get('type') not in SLOT_TYPES
                        or not isinstance(slot.get('perks'), list) or not 1 <= len(slot['perks']) <= 20
                        or not all(type(value) is int and value in seen_perks for value in slot['perks'])
                        or len(set(slot['perks'])) != len(slot['perks'])):
                    raise LeagueClientError('As opções de runas do cliente estão incompletas.')
                clean_slots.append({'type': slot['type'], 'perks': list(slot['perks'])})
            if ([slot['type'] for slot in clean_slots] !=
                    ['kKeyStone', *['kMixedRegularSplashable'] * 3, *['kStatMod'] * 3]):
                raise LeagueClientError('As posições de runas do cliente estão incompletas.')
            name = _label(style.get('name'), 'Árvore ' + str(style_id), 100)
            result_styles.append({'id': style_id, 'name': name,
                                  'icon': '/assets/game/style/' + str(style_id) + '.png',
                                  'slots': clean_slots, 'allowed_sub_styles': list(allowed),
                                  'default_sub_style': default_sub, 'default_perks': list(default_perks)})
            raw_styles.append({'id': style_id, 'name': name, 'iconPath': path, 'slots': clean_slots,
                               'allowedSubStyles': list(allowed), 'defaultSubStyle': default_sub,
                               'defaultPerks': list(default_perks)})
            seen_styles.add(style_id)
            paths[('style', style_id)] = path
        if any(any(value not in seen_styles for value in style['allowed_sub_styles']) for style in result_styles):
            raise LeagueClientError('As árvores secundárias do cliente estão incompletas.')
        return ({'styles': result_styles, 'perks': result_perks},
                {'styles': raw_styles, 'perks': raw_perks}, paths)

    def _register(self):
        self.client._register_asset_paths(self.raw['styles'])
        self.client._register_asset_paths(self.raw['perks'])

    def _load(self):
        try:
            with (self.directory / 'runes.json').open('rb') as stream:
                raw = stream.read(MAX_CATALOG + 1)
            value = json.loads(raw) if len(raw) <= MAX_CATALOG else None
            if (not isinstance(value, dict) or set(value) != {'version', 'updated', 'styles', 'perks'}
                    or type(value['version']) is not int or value['version'] != 1
                    or type(value.get('updated')) not in {int, float}
                    or not 0 < value['updated'] <= self.clock() + 300):
                return
            self.data, self.raw, self.paths = self._catalog(value['styles'], value['perks'])
            self.updated = value['updated']
            self._register()
        except (OSError, ValueError, TypeError, RecursionError, LeagueClientError):
            return

    def _persist(self):
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.directory / 'runes.json'
        temporary = path.with_suffix('.tmp')
        value = {'version': 1, 'updated': self.updated, **self.raw}
        raw = json.dumps(value, ensure_ascii=False, allow_nan=False).encode('utf-8')
        if len(raw) > MAX_CATALOG:
            return
        try:
            with temporary.open('wb') as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)

    def catalog(self):
        with self.lock:
            if self.data is not None and (0 <= self.clock() - self.updated < CATALOG_AGE
                                          or self.clock() < self.retry_after):
                return copy.deepcopy(self.data)
        with self.fetch_lock:
            with self.lock:
                if self.data is not None and (0 <= self.clock() - self.updated < CATALOG_AGE
                                              or self.clock() < self.retry_after):
                    return copy.deepcopy(self.data)
            try:
                styles = self.client._request('GET', '/lol-perks/v1/styles')
                perks = self.client._request('GET', '/lol-perks/v1/perks')
                data, raw, paths = self._catalog(styles, perks)
            except LeagueClientError:
                with self.lock:
                    if self.data is not None:
                        self.retry_after = self.clock() + 30
                        return copy.deepcopy(self.data)
                raise
            with self.lock:
                old_paths = self.paths
                self.data, self.raw, self.paths, self.updated = data, raw, paths, self.clock()
                self.icons = {key: value for key, value in self.icons.items() if old_paths.get(key) == paths.get(key)}
                self._register()
                try:
                    self._persist()
                except OSError:
                    pass  # Public data remains usable when the disk cannot cache it.
                return copy.deepcopy(data)

    def rune_editor(self):
        try:
            data = self.catalog()
        except LeagueClientError as exc:
            return {'available': False, 'message': str(exc), 'styles': [], 'perks': [], 'pages': []}
        pages, message = [], 'Escolha a página existente que receberá suas runas.'
        try:
            raw_pages = self.client._request('GET', '/lol-perks/v1/pages')
            if not isinstance(raw_pages, list) or len(raw_pages) > 100:
                raise LeagueClientError('As páginas de runas não estão disponíveis agora.')
            seen = set()
            for page in raw_pages:
                if not isinstance(page, dict) or not _positive(page.get('id')) or page['id'] in seen:
                    continue
                seen.add(page['id'])
                pages.append({'id': page['id'], 'name': _label(page.get('name'), 'Página de runas', 100),
                              'current': page.get('current') is True,
                              'editable': LeagueClient._editable_page(page)})
        except LeagueClientError:
            message = 'Catálogo local disponível. Abra o cliente para escolher uma página e importar.'
        return {'available': True, 'message': message, **data, 'pages': pages}

    def cached_rune_labels(self):
        """Public rune labels and descriptions, without refreshing the client."""
        with self.lock:
            rows = [row for kind in ('styles', 'perks') for row in (self.data or {}).get(kind, [])]
            return ({row['id']: row['name'] for row in rows},
                    {row['id']: row['description'] for row in rows if row.get('description')})

    def card_rune_fallback(self, kind, icon_id, path, *, client=False):
        """Reuse only the cache entry for the exact P15 rune asset path."""
        if kind not in {'perk', 'style'} or not _positive(icon_id) or not _PERK_ASSET_PATH.fullmatch(path):
            return None
        digest = hashlib.sha256(path.encode('ascii')).hexdigest()[:16]
        cached = self.directory / f'{kind}-{icon_id}-{digest}.png'
        try:
            if not cached.is_symlink():
                with cached.open('rb') as stream:
                    raw = stream.read(MAX_ICON + 1)
                if _png_valid(raw):
                    return raw
        except OSError:
            pass
        if client:
            try:
                self.catalog()
                if self.paths.get((kind, icon_id)) == path:
                    raw, _ = self.icon(kind, icon_id)
                    return raw if self.paths.get((kind, icon_id)) == path else None
            except LeagueClientError:
                pass
        return None

    def icon(self, kind, icon_id):
        if not isinstance(kind, str) or kind not in {'style', 'perk'} or not _positive(icon_id):
            raise LeagueClientError('Ícone de runa inválido.')
        self.catalog()
        key = (kind, icon_id)
        with self.lock:
            path = self.paths.get(key)
            if path is None:
                raise LeagueClientError('Ícone de runa desconhecido.')
            if key in self.icons:
                return self.icons[key], 'image/png'
        # Include a digest of the allowed asset path so a patch cannot reuse an old image.
        digest = hashlib.sha256(path.encode('ascii')).hexdigest()[:16]
        cached = self.directory / (kind + '-' + str(icon_id) + '-' + digest + '.png')
        try:
            with cached.open('rb') as stream:
                raw = stream.read(MAX_ICON + 1)
            if not _png_valid(raw):
                raise ValueError('invalid_icon')
        except (OSError, ValueError):
            raw = self.client._asset_request(path)
            if not _png_valid(raw):
                raise LeagueClientError('O ícone do cliente é inválido.')
            try:
                self.directory.mkdir(parents=True, exist_ok=True)
                temporary = cached.with_suffix('.tmp')
                # Concurrent GETs may fetch twice; exclusive temp avoids conflicting writes.
                owned = False
                try:
                    with temporary.open('xb') as stream:
                        owned = True
                        stream.write(raw)
                        stream.flush()
                        os.fsync(stream.fileno())
                    os.replace(temporary, cached)
                except FileExistsError:
                    pass
                finally:
                    if owned:
                        temporary.unlink(missing_ok=True)
            except OSError:
                pass
        with self.lock:
            if self.paths.get(key) == path:
                self.icons[key] = raw
                while sum(len(value) for value in self.icons.values()) > MAX_MEMORY_ICONS:
                    del self.icons[next(iter(self.icons))]
        self._prune_icons()
        return raw, 'image/png'
