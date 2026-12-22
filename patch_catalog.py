"""Bounded, public Data Dragon metadata snapshots; editorial builds stay versioned separately."""
import copy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import threading

from champion_assets import ChampionAssets, ChampionAssetsError, _catalog, _rows
from build_sanitizer import bundled_rules, catalog_rules
from item_assets import ItemAssets
from items_hub import ai_item_metadata

VERSION = re.compile(r'[1-9][0-9]{0,3}\.[0-9]{1,3}\.[0-9]{1,3}\Z')


def version_key(value):
    return tuple(map(int, value.split('.'))) if isinstance(value, str) and VERSION.fullmatch(value) else ()


def _read(path):
    for parent in (path, *path.parents):
        if parent.exists():
            info = parent.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
                raise ValueError('Unsafe cache path')
    if path.stat().st_size > 16 * 1024 * 1024:
        raise ValueError('Oversized catalog')
    return json.loads(path.read_text(encoding='utf-8'))


class PatchCatalog:
    def __init__(self, directory, editorial_patch=None, editorial_reference_patch=None,
                 download=None, auto_update=True, on_updated=None):
        self.path = Path(directory) / 'game-assets' / 'catalog' / 'catalog.json'
        self.editorial_patch = editorial_patch
        self.editorial_reference_patch = editorial_reference_patch
        self.download = download or ChampionAssets._download
        self.auto_update = auto_update
        self.on_updated = on_updated
        self._lock = threading.RLock()
        self._operation = threading.Lock()
        self._wake, self._stop = threading.Event(), threading.Event()
        self._thread = None
        self._pending = None
        self._data = None
        self._local = self._latest = None
        self._from = self._to = self._checked = self._error = None
        self._updating = False
        try:
            data = _read(self.path)
            self._validate(data)
            self._data = data
            self._local = data['version']
            self._from, self._to = data.get('changed_from'), data.get('changed_to')
        except (OSError, ValueError, TypeError, KeyError, ChampionAssetsError):
            # Seed only from an actual official cache, never from an editorial label.
            for relative in ('champions/catalog.json', 'items/item-names-pt_BR.json'):
                try:
                    version = _read(Path(directory) / 'game-assets' / relative).get('version')
                    if version_key(version):
                        self._local = version
                        break
                except (OSError, ValueError, TypeError, AttributeError):
                    pass

    @staticmethod
    def _validate(data):
        if not isinstance(data, dict) or data.get('schema') != 1 or not version_key(data.get('version')):
            raise ValueError('Invalid catalog')
        for field in ('champions', 'items', 'spells', 'runes'):
            if not isinstance(data.get(field), (dict, list)) or not data[field]:
                raise ValueError('Incomplete catalog')
        if not data['items'].get('names') or not data['items'].get('details'):
            raise ValueError('Incomplete items')
        _rows(data['champions'])
        if not isinstance(data['items']['names'], dict) or not isinstance(data['items']['details'], dict):
            raise ValueError('Invalid items')
        for key, row in data['items']['details'].items():
            if (not str(key).isdigit() or not isinstance(row, dict)
                    or type(row.get('cost')) is not int or not 0 <= row['cost'] <= 100000
                    or str(key) not in data['items']['names']
                    or not isinstance(data['items']['names'][str(key)], str)
                    or not data['items']['names'][str(key)].strip()
                    or not isinstance(row.get('from'), list)
                    or any(type(id) is not int or id <= 0 for id in row['from'])):
                raise ValueError('Invalid item recipe')
        for field in ('spells', 'runes'):
            if not isinstance(data[field], dict):
                raise ValueError('Invalid metadata')
            for key, row in data[field].items():
                if not str(key).isdigit() or not isinstance(row, dict) or not isinstance(row.get('name'), str) or not row['name'].strip():
                    raise ValueError('Invalid metadata')

    def catalog(self):
        with self._lock:
            return copy.deepcopy(self._data) if self._data else {}

    def build_rules(self):
        with self._lock:
            rules = self._data.get('build_rules') if self._data else None
        return rules if (isinstance(rules, dict) and rules.get('items') and rules.get('styles')) else bundled_rules()

    def status(self):
        with self._lock:
            reference = version_key(self.editorial_reference_patch)
            target = max(version_key(self._latest), version_key(self._local))
            return {'local_patch': self._local, 'latest_patch': self._latest,
                    'update_available': bool(self._latest and version_key(self._latest) > version_key(self._local)),
                    'patch_changed_from': self._from, 'patch_changed_to': self._to,
                    'editorial_patch': self.editorial_patch,
                    'editorial_reference_patch': self.editorial_reference_patch,
                    'editorial_outdated': bool(reference and target and target[:2] > reference[:2]),
                    'updating': self._updating or self._pending is not None, 'last_checked_at': self._checked,
                    'error': self._error, 'auto_update': self.auto_update,
                    'catalog_ready': bool(self._data)}

    def request(self, operation='check'):
        if operation not in ('check', 'update'):
            raise ValueError('Invalid patch action')
        with self._lock:
            if not self._updating and self._pending != 'update':
                self._pending = operation
            self._wake.set()
        return self.status()

    def start(self):
        with self._lock:
            if self._thread is not None:
                return
            self._thread = threading.Thread(target=self._worker, name='patch-catalog', daemon=True)
            self._thread.start()

    def close(self):
        self._stop.set()
        self._wake.set()
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=0.2)

    def _worker(self):
        operation = 'check'
        while not self._stop.is_set():
            self.check_now(force_update=operation == 'update')
            self._wake.wait(6 * 3600)
            with self._lock:
                operation, self._pending = self._pending or 'check', None
                self._wake.clear()

    def check_now(self, force_update=False):
        if not self._operation.acquire(blocking=False):
            return self.status()
        with self._lock:
            self._updating, self._error = True, None
        try:
            versions = json.loads(self.download('/api/versions.json', 131072))
            if not isinstance(versions, list) or not versions or not version_key(versions[0]):
                raise ValueError('Invalid versions')
            latest = versions[0]
            with self._lock:
                self._latest = latest
                self._checked = datetime.now(timezone.utc).isoformat()
            if (self.auto_update or force_update) and (not self._data or not self._data.get('build_rules')
                                                     or 'champion_resources' not in self._data or 'ai_items' not in self._data
                                                     or version_key(latest) > version_key(self._local)):
                if version_key(latest) >= version_key(self._local):
                    self._update(latest)
        except (OSError, ValueError, TypeError, KeyError, AttributeError, ChampionAssetsError):
            with self._lock:
                self._error = 'Cat\u00e1logo indispon\u00edvel agora. Os dados locais foram preservados.'
                self._checked = datetime.now(timezone.utc).isoformat()
        finally:
            with self._lock:
                self._updating = False
            self._operation.release()
        return self.status()

    def _update(self, version):
        raw = {}
        for kind in ('champion', 'item', 'summoner', 'runesReforged'):
            if self._stop.is_set():
                return
            raw[kind] = json.loads(self.download(f'/cdn/{version}/data/pt_BR/{kind}.json', 8 * 1024 * 1024))
            if kind != 'runesReforged' and raw[kind].get('version') != version:
                raise ValueError('Version mismatch')
        champions = _catalog(json.dumps(raw['champion']).encode())
        items = ItemAssets._clean_item_details(raw['item']['data'])
        spells = {}
        for row in raw['summoner']['data'].values():
            id = int(row['key'])
            if id <= 0 or id in spells or not re.fullmatch(r'[A-Za-z0-9_]{1,100}', row['id']) or not row.get('name'):
                raise ValueError('Invalid spell')
            spells[id] = {'id': id, 'key': row['id'], 'name': row['name']}
        runes = {}
        for style in raw['runesReforged']:
            for row in [style] + [rune for slot in style['slots'] for rune in slot['runes']]:
                id = int(row['id'])
                if id <= 0 or id in runes or not row.get('name'):
                    raise ValueError('Invalid rune')
                runes[id] = {key: row[key] for key in ('id', 'name', 'icon', 'shortDesc', 'longDesc') if key in row}
        previous = self._local
        changed = previous and version_key(version) > version_key(previous)
        data = {'schema': 1, 'version': version, 'updated': self._checked,
                'changed_from': previous if changed else self._from,
                'changed_to': version if changed else self._to,
                'champions': champions, 'items': items, 'spells': spells, 'runes': runes}
        data['build_rules'] = catalog_rules(version, raw['item']['data'], raw['runesReforged'])
        data['champion_resources'] = {row['key']: row['partype'] for row in raw['champion']['data'].values()
                                      if isinstance(row.get('partype'), str)}
        data['ai_items'] = ai_item_metadata(raw['item']['data'])
        self._validate(data)
        # One replacement activates every category together; no partial catalog is exposed.
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for parent in (self.path.parent, *self.path.parent.parents):
            info = parent.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
                raise ValueError('Unsafe cache path')
        descriptor, name = tempfile.mkstemp(prefix='catalog-', suffix='.tmp', dir=self.path.parent)
        temporary = Path(name)
        try:
            with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
                json.dump(data, stream, ensure_ascii=False)
                stream.flush()
                os.fsync(stream.fileno())
            if self._stop.is_set():
                return
            os.replace(temporary, self.path)
            with self._lock:
                self._data, self._local = data, version
                self._from, self._to = data['changed_from'], data['changed_to']
        finally:
            temporary.unlink(missing_ok=True)
        if self.on_updated:
            self.on_updated()
