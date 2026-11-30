"""Local personal rune/item configurations, separate from recommendations."""
import copy
import json
from pathlib import Path
import re
import secrets
import threading

FILE_NAME = 'personal-configurations.json'
ROLES = {'TOP', 'JUNGLE', 'MID', 'ADC', 'SUPPORT'}
ITEM_FIELDS = {'starter_ids': 12, 'boots_ids': 6, 'core_ids': 6, 'situational_ids': 12}


def _stored_valid(row):
    if not isinstance(row, dict) or not re.fullmatch(r'[0-9a-f]{32}', str(row.get('id', ''))):
        return False
    champion, runes, items = row.get('champion'), row.get('runes'), row.get('items')
    if (row.get('kind') != 'personal_configuration' or row.get('association') != 'user_selected'
            or not isinstance(row.get('name'), str) or not 1 <= len(row['name']) <= 80
            or not isinstance(champion, dict) or type(champion.get('id')) is not int
            or not isinstance(champion.get('name'), str) or not isinstance(row.get('role'), str)
            or not isinstance(row.get('mode'), str) or row['mode'] not in ('RIFT', 'ARAM')
            or (row['role'] not in ROLES if row['mode'] == 'RIFT' else row['role'] != 'ARAM')
            or not isinstance(runes, dict) or set(runes) != {'primaryStyleId', 'subStyleId', 'selectedPerkIds'}
            or type(runes.get('primaryStyleId')) is not int or type(runes.get('subStyleId')) is not int
            or not isinstance(runes.get('selectedPerkIds'), list) or len(runes['selectedPerkIds']) != 9
            or any(type(v) is not int or v <= 0 for v in runes['selectedPerkIds'])
            or not isinstance(items, dict) or set(items) != set(ITEM_FIELDS)):
        return False
    return all(isinstance(items[key], list) and len(items[key]) <= limit and
               (key != 'core_ids' or bool(items[key])) and
               all(type(v) is int and 0 < v <= 1000000 for v in items[key])
               for key, limit in ITEM_FIELDS.items())


def validate_runes(page, catalog):
    if not isinstance(page, dict) or set(page) != {'primaryStyleId', 'subStyleId', 'selectedPerkIds'}:
        raise ValueError('Escolha uma página completa de runas.')
    styles = {s['id']: s for s in catalog.get('styles', []) if isinstance(s, dict) and type(s.get('id')) is int}
    primary, secondary, ids = page['primaryStyleId'], page['subStyleId'], page['selectedPerkIds']
    if (type(primary) is not int or type(secondary) is not int or primary == secondary or
            not isinstance(ids, list) or len(ids) != 9 or any(type(i) is not int or i <= 0 for i in ids)):
        raise ValueError('Escolha duas árvores e nove runas válidas.')
    main, sub = styles.get(primary), styles.get(secondary)
    if not main or not sub or secondary not in main.get('allowed_sub_styles', []):
        raise ValueError('As árvores de runas são incompatíveis.')
    slots = main.get('slots', [])
    subslots = [s for s in sub.get('slots', []) if s.get('type') not in ('kKeyStone', 'kStatMod')]
    primary_slots = [s for s in slots if s.get('type') != 'kStatMod']
    shard_slots = [s for s in slots if s.get('type') == 'kStatMod']
    if (len(primary_slots) != 4 or len(shard_slots) != 3 or
            any(v not in s.get('perks', []) for v, s in zip(ids[:4], primary_slots)) or
            any(v not in s.get('perks', []) for v, s in zip(ids[6:], shard_slots))):
        raise ValueError('Runa ou fragmento fora da posição permitida.')
    a = [i for i, s in enumerate(subslots) if ids[4] in s.get('perks', [])]
    b = [i for i, s in enumerate(subslots) if ids[5] in s.get('perks', [])]
    if ids[4] == ids[5] or not any(x != y for x in a for y in b):
        raise ValueError('Escolha duas runas secundárias em linhas diferentes.')
    return copy.deepcopy(page)


class PersonalConfigurations:
    def __init__(self, store, preparation):
        self.store, self.preparation = store, preparation
        self.lock = threading.RLock()
        self.entries = {}
        self.blocked = False
        path = Path(store.directory) / FILE_NAME
        try:
            if path.exists():
                if path.stat().st_size > 2_000_000:
                    raise ValueError()
                data = json.loads(path.read_text(encoding='utf-8'))
                if not isinstance(data, dict) or data.get('version') != 1 or not isinstance(data.get('entries'), list) or len(data['entries']) > 200:
                    raise ValueError()
                for row in data['entries']:
                    if not _stored_valid(row) or row['id'] in self.entries:
                        raise ValueError()
                    self.entries[row['id']] = row
        except (OSError, ValueError, TypeError, RecursionError):
            self.blocked = True

    def catalog(self):
        from league_client import LeagueClientError, _label
        try:
            runes = self.preparation.assets.catalog()
            raw = self.preparation.client._request('GET', '/lol-game-data/assets/v1/items.json')
        except LeagueClientError as exc:
            raise ValueError('Abra o cliente do LoL para carregar os catálogos de itens e runas.') from exc
        if not isinstance(raw, list) or len(raw) > 10000:
            raise ValueError('O catálogo de itens está indisponível.')
        items = [{'id': row['id'], 'name': _label(row['name'], 'Item ' + str(row['id']), 100)} for row in raw if isinstance(row, dict)
                 and type(row.get('id')) is int and 0 < row['id'] <= 1000000
                 and isinstance(row.get('name'), str) and 0 < len(row['name']) <= 150
                 and row.get('inStore') is True and row.get('displayInItemSets') is True]
        if not items:
            raise ValueError('O catálogo de itens está indisponível.')
        return {'runes': runes, 'items': items}

    def list(self):
        with self.lock:
            if self.blocked:
                raise ValueError('Não foi possível ler as configurações pessoais; arquivo preservado.')
            return copy.deepcopy(list(self.entries.values()))

    def save(self, value):
        if self.blocked:
            raise ValueError('Arquivo pessoal indisponível; nenhuma alteração foi salva.')
        if not isinstance(value, dict) or set(value) != {'id', 'name', 'champion_id', 'role', 'mode', 'runes', 'items'}:
            raise ValueError('A configuração pessoal tem formato inválido.')
        name, identifier, role, mode = value['name'], value['champion_id'], value['role'], value['mode']
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80 or any(ord(c) < 32 for c in name):
            raise ValueError('Escolha um nome de até 80 caracteres.')
        if type(identifier) is not int or not isinstance(role, str) or not isinstance(mode, str) or mode not in ('RIFT', 'ARAM') or (role not in ROLES if mode == 'RIFT' else role != 'ARAM'):
            raise ValueError('Escolha campeão, modo e função válidos.')
        champion = next((c for c in self.preparation.catalog() if c.get('id') == identifier), None)
        if not champion:
            raise ValueError('Campeão não encontrado no catálogo.')
        catalogs = self.catalog()
        runes = validate_runes(value['runes'], catalogs['runes'])
        items = value['items']
        allowed = {row['id'] for row in catalogs['items']}
        if not isinstance(items, dict) or set(items) != set(ITEM_FIELDS):
            raise ValueError('Escolha itens válidos para cada grupo.')
        for field, limit in ITEM_FIELDS.items():
            values = items[field]
            if not isinstance(values, list) or len(values) > limit or (field == 'core_ids' and not values) or any(type(v) is not int or v not in allowed for v in values):
                raise ValueError('Há itens inválidos ou itens principais ausentes.')
        with self.lock:
            if self.blocked:
                raise ValueError('Arquivo pessoal indisponível; nenhuma alteração foi salva.')
            key = value['id']
            if key is None:
                if len(self.entries) >= 200:
                    raise ValueError('Limite de configurações pessoais atingido.')
                key = secrets.token_hex(16)
            elif not isinstance(key, str) or key not in self.entries:
                raise ValueError('Configuração pessoal não encontrada.')
            row = {'id': key, 'kind': 'personal_configuration', 'association': 'user_selected',
                   'source': 'Configuração pessoal', 'name': name.strip(), 'champion': copy.deepcopy(champion),
                   'role': role, 'mode': mode, 'runes': runes, 'items': copy.deepcopy(items),
                   'context': {'champion': copy.deepcopy(champion), 'role': role, 'mode': mode,
                               'source': 'Configuração pessoal'},
                   'evidence': {'method': 'user_selected', 'sequence_kind': 'user_selected'}}
            candidate = {**self.entries, key: row}
            self._commit(candidate)
            return copy.deepcopy(row)

    def delete(self, key):
        with self.lock:
            if self.blocked or not isinstance(key, str) or key not in self.entries:
                raise ValueError('Configuração pessoal não encontrada ou arquivo indisponível.')
            candidate = dict(self.entries)
            del candidate[key]
            self._commit(candidate)

    def _commit(self, candidate):
        if self.store.write(FILE_NAME, {'version': 1, 'entries': list(candidate.values())}) is not True:
            raise ValueError('Não foi possível salvar a configuração; os dados anteriores foram preservados.')
        self.entries = candidate
