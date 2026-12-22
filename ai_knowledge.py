"""Validated, revisioned tactical data and compact SOMON AI request slices."""

import copy
from contextlib import closing
from hashlib import sha256
import http.client
import json
import os
from pathlib import Path
import re
import tempfile
import threading
import time
import unicodedata

from build_sanitizer import BuildRules


GITHUB_HOST = 'raw.githubusercontent.com'
GITHUB_PATH = '/Keegansman/somon/main/knowledge/'
CHAMPION_FILES = tuple(f'champions/{role}.json' for role in ('top', 'jungle', 'mid', 'adc', 'support'))
ITEMS, RUNES, RULES = 'items/items.json', 'runes/runes.json', 'meta/rules.json'
KNOWLEDGE_FILES = (*CHAMPION_FILES, ITEMS, RUNES, RULES, 'README.md')
MANIFEST_LIMIT = 8192
FILE_LIMIT = 512 * 1024
BUNDLE_LIMIT = 2 * 1024 * 1024
SLICE_LIMIT = 16 * 1024
MATCH_REVIEW_SLICE_LIMIT = 8 * 1024
ROLES = frozenset({'top', 'jungle', 'mid', 'middle', 'adc', 'bottom', 'support', 'utility', 'aram', 'unknown'})
TAGS = frozenset('crit burst healing tank cc poke shield dps stealth mobility armor mr anti_crit grievous stasis '
                 'tenacity anti_tank anti_shield spell_shield hybrid_defense utility'.split())
ITEM_STATS = frozenset('ad ap armor mr health haste lethality armor_penetration_pct magic_penetration '
                       'magic_penetration_pct tenacity_pct lifesteal_pct omnivamp_pct'.split())
PERCENT_STATS = frozenset(key for key in ITEM_STATS if key.endswith('_pct'))
# Frozen Heart and its mode variants need this fallback when the editorial text omits mana.
MANA_ITEM_IDS = frozenset({3003, 3004, 3027, 3040, 3042, 3070, 3110, 3119, 6657})


def compact_text(value, limit):
    if not isinstance(value, str):
        return ''
    value = ' '.join(''.join(char if char.isprintable() else ' ' for char in value).split())
    return value.encode('utf-16-le')[:limit * 2].decode('utf-16-le', errors='ignore').rstrip()


def _normalized(value):
    clean = ''.join(char for char in unicodedata.normalize('NFKD', value.casefold())
                    if not unicodedata.combining(char))
    return ' '.join(re.findall(r'[^\W_]+', clean))


def _get(path, limit):
    with closing(http.client.HTTPSConnection(GITHUB_HOST, timeout=4)) as connection:
        connection.request('GET', GITHUB_PATH + path, headers={'User-Agent': 'SOMON-Codice', 'Accept-Encoding': 'identity'})
        with connection.getresponse() as response:
            if response.status != 200:
                raise ValueError('Base tática indisponível no GitHub.')
            return response.read(limit + 1)


def _read(path, limit):
    with path.open('rb') as stream:
        return stream.read(limit + 1)


def _manifest(raw):
    if len(raw) > MANIFEST_LIMIT:
        raise ValueError('Manifesto grande demais.')
    data = json.loads(raw)
    if (not isinstance(data, dict) or type(data.get('schema')) is not int or data['schema'] != 1
            or type(data.get('revision')) is not int or not 1 <= data['revision'] <= 1_000_000
            or not isinstance(data.get('patch'), str) or not isinstance(data.get('files'), dict)
            or set(data['files']) != set(KNOWLEDGE_FILES)):
        raise ValueError('Manifesto inválido.')
    sizes = []
    for row in data['files'].values():
        if (not isinstance(row, dict) or type(row.get('size')) is not int or not 0 < row['size'] <= FILE_LIMIT
                or not isinstance(row.get('sha256'), str) or not re.fullmatch(r'[0-9a-f]{64}', row['sha256'])):
            raise ValueError('Arquivos inválidos no manifesto.')
        sizes.append(row['size'])
    if sum(sizes) > BUNDLE_LIMIT:
        raise ValueError('Base tática grande demais.')
    return data


def _rows(documents, files, max_id):
    result = {}
    for path in files:
        rows = documents[path]
        if not isinstance(rows, list) or not rows:
            raise ValueError('Arquivo tático inválido.')
        for row in rows:
            identifier = row.get('id') if isinstance(row, dict) else None
            if (type(identifier) is not int or not 0 < identifier <= max_id or identifier in result
                    or not compact_text(row.get('name'), 64)):
                raise ValueError('Entrada tática inválida.')
            result[identifier] = row
    return result


class _Knowledge:
    def __init__(self, manifest, files, origin):
        documents = {}
        for path, spec in manifest['files'].items():
            data = files[path]
            if len(data) != spec['size'] or sha256(data).hexdigest() != spec['sha256']:
                raise ValueError('SHA-256 ou tamanho divergente no Códice.')
            if path.endswith('.json'):
                documents[path] = json.loads(data)
        self.champions = _rows(documents, CHAMPION_FILES, 10000)
        self.items = _rows(documents, (ITEMS,), 1_000_000)
        self.runes = _rows(documents, (RUNES,), 1_000_000)
        rules = documents[RULES].get('rules') if isinstance(documents[RULES], dict) else None
        if not isinstance(rules, list) or not rules or any(not isinstance(r, dict) or not r.get('text') for r in rules):
            raise ValueError('Regras táticas inválidas.')
        self.rules = tuple(rules)
        self.manifest, self.origin = manifest, origin
        self.names = {}
        for identifier, row in self.champions.items():
            aliases = row.get('aliases')
            aliases = aliases if isinstance(aliases, list) else []
            for name in (row['name'], *aliases):
                if isinstance(name, str) and (alias := _normalized(name)):
                    self.names.setdefault(alias, identifier)
                    self.names.setdefault(alias.replace(' ', ''), identifier)
        self.pattern = re.compile(r'\b(?:' + '|'.join(map(re.escape, sorted(self.names, key=len, reverse=True))) + r')\b')

    def lookup(self, text):
        return list(dict.fromkeys(self.names[match.group()] for match in self.pattern.finditer(_normalized(text))))


def _fields(row, limits):
    return {key: value for key, length in limits.items() if (value := compact_text(row.get(key), length))}


def _tags(values, allowed=TAGS):
    return [tag for tag in values if isinstance(tag, str) and tag in allowed][:16] if isinstance(values, list) else []


def _champion_slice(row, *, detailed=True):
    entry = {'id': row['id'], **_fields(row, {'name': 32}), 'threats': _tags(row.get('threats'))}
    if row.get('damage_type') in ('ad', 'ap', 'mixed'):
        entry['damage_type'] = row['damage_type']
    if not detailed:
        return entry
    entry.update(_fields(row, {'damage_note': 240, 'playstyle': 64, 'how_to_beat': 240}))
    for key in ('counter_tags', 'avoid_tags'):
        entry[key] = _tags(row.get(key))
    entry['roles'] = _tags(row.get('roles'), ROLES)[:5]
    windows = row.get('power_windows')
    if isinstance(windows, dict):
        entry['power_windows'] = _fields(windows, {'early': 240, 'mid': 240, 'late': 240})
    return entry


def _item_slice(row, live, *, compact=False):
    summary_limit = 160 if compact else 240
    advice_limit = 100 if compact else 240
    entry = {'id': row['id'], **_fields(row, {'name': 64, 'summary': summary_limit,
                                             'buy_when': advice_limit, 'avoid_when': advice_limit})}
    entry.update(_fields(live, {'name': 64, 'summary': summary_limit}))
    entry['role_tags'] = _tags(row.get('role_tags'))
    if type(live.get('cost')) is int and 0 <= live['cost'] <= 20_000:
        entry['cost'] = live['cost']
    stats = live.get('stats')
    if isinstance(stats, dict):
        entry['stats'] = {key: value if key in PERCENT_STATS else int(value) for key, value in stats.items()
                          if key in ITEM_STATS and type(value) in (int, float)
                          and 0 <= value <= (100 if key in PERCENT_STATS else 1_000_000)}
    return entry


def _ids(values, limit):
    return list(dict.fromkeys(value for value in values if type(value) is int and value > 0))[:limit]


class KnowledgeIndex:
    def __init__(self, data_dir, *, bundled=None, catalog=None, fetch=_get):
        self.bundled = Path(bundled) if bundled is not None else Path(__file__).resolve().parent / 'knowledge'
        self.cache = Path(data_dir) / 'knowledge' / 'snapshot.json'
        self._catalog = catalog or dict
        self._fetch = fetch
        self._sync_lock = threading.Lock()
        self._next_sync = 0
        self._data = self._local()

    def _local(self):
        bundled = None
        try:
            manifest = _manifest(_read(self.bundled / 'manifest.json', MANIFEST_LIMIT))
            bundled = _Knowledge(manifest, {name: _read(self.bundled / name, spec['size'])
                                             for name, spec in manifest['files'].items()}, 'local')
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            pass
        try:
            raw = _read(self.cache, BUNDLE_LIMIT * 2)
            if len(raw) > BUNDLE_LIMIT * 2:
                raise ValueError('Cache tático grande demais.')
            saved = json.loads(raw)
            manifest = _manifest(saved['manifest'].encode('utf-8'))
            if bundled and manifest['revision'] <= bundled.manifest['revision']:
                return bundled
            return _Knowledge(manifest, {path: saved['files'][path].encode('utf-8') for path in KNOWLEDGE_FILES}, 'github')
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
            return bundled

    def status(self):
        data = self._data
        return {'revision': data.manifest['revision'], 'source': data.origin,
                'champions': len(data.champions), 'items': len(data.items), 'runes': len(data.runes),
                'rules': len(data.rules)} if data else {'revision': None, 'source': None, 'champions': 0,
                                                       'items': 0, 'runes': 0, 'rules': 0}

    def _write_cache(self, manifest, files):
        self.cache.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix='codice-', suffix='.tmp', dir=self.cache.parent)
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as out:
                json.dump({'manifest': manifest.decode('utf-8'),
                           'files': {path: raw.decode('utf-8') for path, raw in files.items()}}, out, ensure_ascii=False)
                out.flush()
                os.fsync(out.fileno())
            os.replace(name, self.cache)
        finally:
            Path(name).unlink(missing_ok=True)

    def sync(self, *, blocked=None, force=True):
        if not self._sync_lock.acquire(blocking=False):
            return 'busy'
        try:
            if not force and time.monotonic() < self._next_sync:
                return 'current'
            if blocked and blocked():
                return 'paused'
            self._next_sync = time.monotonic() + 86400
            raw = self._fetch('manifest.json', MANIFEST_LIMIT)
            manifest = _manifest(raw)
            if self._data and manifest['revision'] <= self._data.manifest['revision']:
                if manifest['revision'] == self._data.manifest['revision'] and manifest['files'] != self._data.manifest['files']:
                    return 'unavailable'
                return 'current'
            files = {}
            for path, spec in manifest['files'].items():
                if blocked and blocked():
                    self._next_sync = time.monotonic() + 60
                    return 'paused'
                files[path] = self._fetch(path, spec['size'])
            data = _Knowledge(manifest, files, 'github')
            self._write_cache(raw, files)
            self._data = data
            return 'updated'
        except (OSError, http.client.HTTPException, ValueError, TypeError, KeyError, RecursionError):
            return 'unavailable'
        finally:
            self._sync_lock.release()

    def schedule_sync(self, blocked):
        if time.monotonic() >= self._next_sync and not self._sync_lock.locked():
            threading.Thread(target=self.sync, kwargs={'blocked': blocked, 'force': False},
                             daemon=True, name='somon-knowledge-sync').start()

    def lookup_champions_in_text(self, text):
        data = self._data
        return [copy.deepcopy(data.champions[identifier]) for identifier in data.lookup(compact_text(text, 2000))] if data else []

    def is_completed_item(self, item_id):
        data = self._data
        # The Codex covers completed items and boots, including the basic boot (1001).
        return data is not None and item_id != 1001 and item_id in data.items

    def enemy_profile(self, champion_ids):
        data = self._data
        entries = []
        for identifier in champion_ids:
            row = data.champions.get(identifier, {}) if data else {}
            entries.append({'champion_id': identifier, 'champion': row.get('name'),
                            'damage_type': row.get('damage_type'), 'threats': _tags(row.get('threats'))})
        return entries

    def build_knowledge_slice(self, champion_id=None, enemy_ids=(), item_ids=(), *, candidate_ids=None,
                              rune_ids=(), text='', scenarios=(), mode='rift', candidate_limit=24,
                              match_review=False, rival_id=None, preferred_ids=(), variant_inventories=()):
        data = self._data
        if data is None:
            return {}
        enemies = _ids([identifier for identifier in [*enemy_ids, *data.lookup(compact_text(text, 2000))]
                        if identifier != champion_id], 11)
        seen = [data.champions.get(identifier, {}) for identifier in enemies]
        damage = {row.get('damage_type') for row in seen}
        counters = set().union(*(_tags(row.get('counter_tags')) for row in seen))
        avoided = set.intersection(*(set(_tags(row.get('avoid_tags'))) for row in seen)) if seen else set()
        if not damage and 'heavy_ad' in scenarios:
            damage = {'ad'}
        if not damage and 'heavy_ap' in scenarios:
            damage = {'ap'}
        if damage == {'ad'} and 'heavy_ap' not in scenarios:
            avoided.add('mr')
            counters.add('armor')
        elif damage == {'ap'} and 'heavy_ad' not in scenarios:
            avoided.update(('armor', 'anti_crit'))
            counters.add('mr')
        else:
            avoided.difference_update(('armor', 'mr', 'anti_crit'))
        scenario_counters = {'heavy_ad': ('armor', 'anti_crit'), 'heavy_ap': ('mr', 'spell_shield'),
                             'heavy_tanks': ('anti_tank',), 'heavy_healing': ('grievous',),
                             'behind': ('hybrid_defense', 'utility'), 'snowball': ('burst', 'dps')}
        for scenario in scenarios:
            counters.update(scenario_counters.get(scenario, ()))
        avoided.difference_update(counters)
        live = self._catalog() or {}
        extra = live.get('ai_items', {})
        resources = live.get('champion_resources', {})
        uses_mana = str(resources.get(str(champion_id), '')).casefold() == 'mana'
        champion_row = next((row for row in live.get('champions', ()) if row.get('id') == champion_id), {})
        policy = BuildRules('ARAM' if mode.lower().startswith('aram') else 'RIFT', champion_id,
                            champion_row.get('key'), live.get('build_rules'))
        inventory = _ids(item_ids, 7)
        inventories = [inventory, *(_ids(items, 6) for items in variant_inventories)]
        has_variants = len(inventories) > 1
        base_items = _ids((item for items in inventories for item in items), 55)
        preferred = set(_ids(preferred_ids, len(data.items)))
        pool = _ids(data.items if candidate_ids is None else candidate_ids, len(data.items))
        candidates = []
        for identifier in pool:
            if all(identifier in items for items in inventories) or identifier not in data.items or not policy.allowed(identifier):
                continue
            row, attrs = data.items[identifier], extra.get(str(identifier), {})
            tags = set(_tags(row.get('role_tags')))
            editorial_summary = compact_text(row.get('summary'), 240).split(';')[0]
            mana_item = (attrs.get('mana') or identifier in MANA_ITEM_IDS
                         or _normalized(row['name']) == 'coracao congelado'
                         or re.search(r'\bmana\s+\d|\b\d+\s+de\s+mana\b', editorial_summary, re.I))
            if (not uses_mana and mana_item) or (tags & avoided and not tags & counters):
                continue
            if not match_review and candidate_ids is None:
                # A suggested change must be possible without removing a boot for a non-boot.
                boots = bool(policy.item(identifier).get('boots'))
                def legal_change(items):
                    if identifier in items:
                        return False
                    return (len(items) < 6 and not policy.problems(identifier, items, inventory=True)
                            or any(bool(policy.item(old).get('boots')) == boots
                                   and not policy.problems(identifier, [item for item in items if item != old], inventory=True)
                                   for old in items))
                if not any(legal_change(items) for items in inventories):
                    continue
            elif policy.problems(identifier, inventory) and all(
                    policy.problems(identifier, [item for item in inventory if item != old]) for old in inventory):
                continue
            candidates.append((len(tags & counters), identifier in preferred, identifier))
        candidates.sort(key=lambda entry: (-entry[0], -entry[1]))
        limit = min(6 if match_review else 24, candidate_limit, (64 if has_variants else 30) - len(base_items))
        chosen = [identifier for _, _, identifier in candidates[:limit]]
        champion_ids = [champion_id, rival_id, *enemies] if match_review else [champion_id, *enemies]
        def item_record(identifier):
            row = data.items.get(identifier) or {'id': identifier, 'name': policy.item(identifier).get('name')}
            return _item_slice(row, extra.get(str(identifier), {}), compact=match_review or has_variants)

        result = {'champions': [_champion_slice(data.champions[cid], detailed=not match_review or cid in (champion_id, rival_id))
                                for cid in _ids(champion_ids, 12) if cid in data.champions],
                  'items': [item_record(id_) for id_ in dict.fromkeys(base_items + chosen)
                            if id_ in data.items or policy.item(id_).get('name')],
                  'runes': [{'id': row['id'], **_fields(row, {'name': 64, 'tree': 64, 'use_when': 240, 'avoid_when': 240}),
                             'when_tags': _tags(row.get('when_tags'))} for id_ in _ids(rune_ids, 8)
                            if (row := data.runes.get(id_))],
                  'candidate_item_ids': chosen}
        byte_limit = MATCH_REVIEW_SLICE_LIMIT if match_review else SLICE_LIMIT

        if has_variants:
            # Reserve space for every listed variant, memory and the request metadata.
            byte_limit = 14 * 1024
            def size():
                return len(json.dumps(result, ensure_ascii=False, separators=(',', ':')).encode('utf-8'))

            if size() > byte_limit:
                for entry in result['items']:
                    entry.pop('buy_when', None)
                    entry.pop('avoid_when', None)
                    if entry.get('summary'):
                        entry['summary'] = compact_text(entry['summary'], 100)
            if size() > byte_limit:
                for entry in result['items']:
                    if entry['id'] in base_items and entry['id'] not in chosen and entry.get('summary'):
                        entry['summary'] = compact_text(entry.get('summary'), 64)
            while chosen and size() > byte_limit:
                removed = chosen.pop()
                if removed not in base_items:
                    result['items'] = [entry for entry in result['items'] if entry['id'] != removed]
            if size() > byte_limit:
                for entry in result['items']:
                    entry.pop('summary', None)
                for entry in result['champions']:
                    entry.pop('power_windows', None)
            if size() > byte_limit:
                raise ValueError('O recorte de variantes excede o limite da consulta do Coach.')
            return result

        while len(json.dumps(result, ensure_ascii=False, separators=(',', ':')).encode('utf-8')) > byte_limit:
            if chosen:
                chosen.pop()
                result['items'].pop()
            else:
                entries = next(result[key] for key in ('runes', 'champions', 'items') if result[key])
                entries.pop()
        return result
