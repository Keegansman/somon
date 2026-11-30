"""Última build escolhida por modo/campeão/função, sem cliente ou rede.

O arquivo contém somente nomes públicos de campeões e IDs de itens. Leituras
do guia usam a cópia em memória; apenas uma escolha explícita chama ``save``.
"""
from __future__ import annotations

import copy
import os
from pathlib import Path
import secrets
import threading
import time
import unicodedata


FILE_NAME = 'purchase-plans.json'
VERSION = 2
MAX_ENTRIES = 1000
ROLES = frozenset({'TOP', 'JUNGLE', 'MID', 'ADC', 'SUPPORT'})
MODES = frozenset({'RIFT', 'ARAM'})
_PLAN_FIELDS = {'champion_id', 'champion_name', 'role', 'build'}
_ITEM_LIMITS = {'core_ids': 6, 'starter_ids': 12, 'boots_ids': 6}


def _positive(value, maximum):
    return type(value) is int and 0 < value <= maximum


def _name(value):
    if (not isinstance(value, str) or not 1 <= len(value) <= 48
            or any(unicodedata.category(char).startswith('C') for char in value)
            or '<' in value or '>' in value):
        raise ValueError('O nome do campeão da build salva é inválido.')
    value = ' '.join(value.split())
    if not _name_key(value):
        raise ValueError('O nome do campeão da build salva é inválido.')
    return value


def champion_key(value):
    """Identidade por nome público; aliases explícitos sem traduzir outros nomes."""
    if (not isinstance(value, str) or len(value) > 48 or '<' in value or '>' in value
            or any(unicodedata.category(char).startswith('C') for char in value)):
        return ''
    key = ''.join(char for char in unicodedata.normalize('NFKD', value)
                  if char.isalnum()).casefold()
    if key in {'nunu', 'nunuewillump', 'nunuandwillump', 'nunuwillump'}:
        return 'nunuwillump'
    return key


_name_key = champion_key


def _context(role, mode):
    return (isinstance(role, str) and isinstance(mode, str) and mode in MODES
            and (role in ROLES if mode == 'RIFT' else role == 'ARAM'))


def _plan(value, *, serialized=False, version=VERSION):
    fields = _PLAN_FIELDS if version == 1 else _PLAN_FIELDS | {'mode'}
    if not isinstance(value, dict) or (serialized and set(value) != fields):
        raise ValueError('A build salva tem formato inválido.')
    identifier, role = value.get('champion_id'), value.get('role')
    mode = value.get('mode', 'RIFT')
    if not _positive(identifier, 10_000) or not _context(role, mode):
        raise ValueError('Escolha modo, campeão e função válidos para salvar a build.')
    name = _name(value.get('champion_name'))
    build = value.get('build')
    if not isinstance(build, dict) or (serialized and set(build) != set(_ITEM_LIMITS)):
        raise ValueError('Os itens da build salva têm formato inválido.')
    clean = {}
    for field, limit in _ITEM_LIMITS.items():
        values = build.get(field, [])
        if (not isinstance(values, list) or len(values) > limit
                or (field == 'core_ids' and not values)
                or any(not _positive(item, 2_147_483_647) for item in values)):
            raise ValueError('Os itens da build salva são inválidos.')
        clean[field] = list(values)
    if len(set(clean['core_ids'])) != len(clean['core_ids']):
        raise ValueError('A sequência de itens principais não pode ter repetições.')
    return {'mode': mode, 'champion_id': identifier, 'champion_name': name, 'role': role, 'build': clean}


def _public_plan(value):
    """Rift callers retain their pre-mode API shape; ARAM is always explicit."""
    if value is None:
        return None
    result = copy.deepcopy(value)
    if result['mode'] == 'RIFT':
        result.pop('mode')
    return result


def _document(value):
    if (not isinstance(value, dict) or set(value) != {'version', 'entries'}
            or type(value.get('version')) is not int or value['version'] not in (1, VERSION)
            or not isinstance(value.get('entries'), list) or len(value['entries']) > MAX_ENTRIES):
        raise ValueError('O arquivo de builds salvas tem formato ou versão inválidos.')
    result = {}
    for entry in value['entries']:
        plan = _plan(entry, serialized=True, version=value['version'])
        key = (plan['mode'], plan['champion_id'], plan['role'])
        if key in result:
            raise ValueError('O arquivo repete uma escolha de campeão e função.')
        result[key] = plan
    return result, value['version'] == 1


class SavedPurchasePlans:
    """Cópia limitada em RAM; gravação atômica delegada ao LocalStore existente."""

    def __init__(self, store):
        self.store = store
        self._lock = threading.Lock()
        self._entries = {}
        self._blocked = False
        self._needs_migration = False
        try:
            raw = store.read(FILE_NAME, {'version': VERSION, 'entries': []})
        except (OSError, ValueError, RecursionError):
            self._blocked = True
            store.warning = 'As builds salvas não puderam ser lidas. O arquivo anterior foi preservado.'
            return
        try:
            self._entries, self._needs_migration = _document(raw)
        except (ValueError, RecursionError):
            self._preserve_invalid()

    def _preserve_invalid(self):
        """Não descartar JSON legível com esquema inválido antes de nova escolha."""
        try:
            path = Path(self.store.directory) / FILE_NAME
            if path.exists():
                backup = path.with_name(path.name + '.invalid-' + str(time.time_ns()) + '-' + secrets.token_hex(4))
                os.replace(path, backup)
                if not backup.exists():
                    raise OSError('recovery copy missing')
            self.store.warning = ('As builds salvas tinham formato inválido. '
                                  'O arquivo anterior foi preservado para recuperação.')
        except (OSError, TypeError, AttributeError):
            self._blocked = True
            self.store.warning = ('As builds salvas não puderam ser recuperadas. '
                                  'O arquivo anterior foi preservado e não será substituído.')

    def save(self, plan):
        """Guardar uma escolha explícita; falha de disco não troca a cópia em RAM."""
        clean = _plan(plan)
        key = (clean['mode'], clean['champion_id'], clean['role'])
        with self._lock:
            if self._blocked:
                return False
            if self._entries.get(key) == clean and not self._needs_migration:
                return True
            if key not in self._entries and len(self._entries) >= MAX_ENTRIES:
                raise ValueError('O limite de builds salvas foi atingido.')
            candidate = {**self._entries, key: clean}
            document = {'version': VERSION, 'entries': [candidate[key] for key in sorted(candidate)]}
            try:
                saved = self.store.write(FILE_NAME, document)
            except (OSError, ValueError):
                self.store.warning = 'Não foi possível salvar a build no computador. A escolha anterior foi preservada.'
                return False
            if saved is not True:
                self.store.warning = 'Não foi possível salvar a build no computador. A escolha anterior foi preservada.'
                return False
            self._entries = candidate
            self._needs_migration = False
            return True

    def get(self, champion_id, role, mode='RIFT'):
        if not _positive(champion_id, 10_000) or not _context(role, mode):
            return None
        with self._lock:
            return _public_plan(self._entries.get((mode, champion_id, role)))

    def find(self, champion_name, role, mode='RIFT'):
        """Nome normalizado só resolve quando há um único ID para aquela função."""
        name = _name_key(champion_name)
        if not name or not _context(role, mode):
            return None
        with self._lock:
            found = [plan for plan in self._entries.values()
                     if plan['mode'] == mode and plan['role'] == role
                     and _name_key(plan['champion_name']) == name]
            if len(found) != 1:
                return None
            return _public_plan(found[0])

    def entries(self):
        with self._lock:
            return [_public_plan(self._entries[key]) for key in sorted(self._entries)]


# Catálogo de runas/linhas conferido no Data Dragon 16.23.1. Fragmentos
# continuam sujeitos à validação do cliente antes de qualquer envio ao LoL.
_RUNE_ROWS = {
    8100: ((8112,8128,9923),(8126,8139,8143),(8137,8140,8141),(8135,8105,8106)),
    8300: ((8351,8360,8369),(8306,8304,8321),(8313,8352,8345),(8347,8410,8316)),
    8000: ((8005,8008,8021,8010),(9101,9111,8009),(9104,9105,9103),(8014,8017,8299)),
    8400: ((8437,8439,8465),(8446,8463,8401),(8429,8444,8473),(8451,8453,8242)),
    8200: ((8214,8229,8230,8992),(8224,8226,8275),(8210,8234,8233),(8237,8232,8236)),
}
_SHARDS = ((5008,5005,5007),(5008,5010,5002,5003,5001),(5011,5001,5002,5003,5013))


def custom_build(value, champions):
    """Normaliza uma build recebida; nunca aceita identidade de campeão ambígua."""
    if not isinstance(value, dict):
        raise ValueError('Cada build deve ser um objeto JSON.')
    identifier, name = value.get('champion_id'), value.get('champion_name')
    matches = [c for c in champions if isinstance(c, dict) and
               (c.get('id') == identifier if identifier is not None else champion_key(c.get('name')) == champion_key(name) and bool(champion_key(name)))]
    if len(matches) != 1 or type(matches[0].get('id')) is not int:
        raise ValueError('Campeão não encontrado ou ambíguo no catálogo.')
    if name and champion_key(name) != champion_key(matches[0].get('name')):
        raise ValueError('O nome e o ID do campeão não correspondem.')
    clean = _plan({**value, 'champion_id': matches[0]['id'], 'champion_name': matches[0]['name']})
    title, summary = value.get('name'), value.get('summary', '')
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= 80 or any(unicodedata.category(c).startswith('C') for c in title):
        raise ValueError('Informe um nome de build de até 80 caracteres.')
    if not isinstance(summary, str) or len(summary) > 240 or any(unicodedata.category(c).startswith('C') for c in summary):
        raise ValueError('Resumo inválido; use até 240 caracteres em uma linha.')
    runes = value.get('runes')
    if runes is not None:
        if not isinstance(runes, dict) or set(runes) != {'primaryStyleId','subStyleId','selectedPerkIds'}:
            raise ValueError('Página de runas inválida.')
        main, sub, ids = runes['primaryStyleId'], runes['subStyleId'], runes['selectedPerkIds']
        if (type(main) is not int or type(sub) is not int or main not in _RUNE_ROWS or sub not in _RUNE_ROWS or main == sub
                or not isinstance(ids, list) or len(ids) != 9 or any(type(i) is not int for i in ids)
                or any(ids[i] not in _RUNE_ROWS[main][i] for i in range(4))
                or not any(ids[4] in a and ids[5] in b for n,a in enumerate(_RUNE_ROWS[sub][1:]) for m,b in enumerate(_RUNE_ROWS[sub][1:]) if n != m)
                or any(ids[i+6] not in _SHARDS[i] for i in range(3))):
            raise ValueError('Runas inválidas ou fora das linhas permitidas.')
        runes = copy.deepcopy(runes)
    return {**clean, 'name': title.strip(), 'summary': summary.strip(), 'runes': runes}


class CustomBuildsStore:
    """Lista de importações com escrita atômica e atualização de lote única."""
    FILE = 'custom-builds.json'
    def __init__(self, store):
        self.store, self._lock, self._blocked = store, threading.RLock(), False
        self._entries = {}
        try:
            path = Path(store.directory) / self.FILE
            if path.exists():
                import json
                data = json.loads(path.read_text(encoding='utf-8'))
                if not isinstance(data, dict) or data.get('version') != 1 or not isinstance(data.get('entries'), list) or len(data['entries']) > 200:
                    raise ValueError()
                for row in data['entries']:
                    if not isinstance(row, dict) or not isinstance(row.get('id'), str) or not __import__('re').fullmatch(r'imported-[0-9a-f]{32}', row['id']) or row['id'] in self._entries:
                        raise ValueError()
                    # Revalida os dados sem depender de rede ao reiniciar.
                    clean = custom_build(row, [{'id': row.get('champion_id'), 'name': row.get('champion_name')}])
                    self._entries[row['id']] = {**clean, 'id': row['id'], 'source': 'imported'}
        except (OSError, ValueError, TypeError, RecursionError):
            self._blocked = True

    def list(self):
        with self._lock:
            if self._blocked: raise ValueError('Builds importadas indisponíveis; arquivo preservado.')
            return copy.deepcopy(list(self._entries.values()))

    def get(self, identifier):
        return next((row for row in self.list() if row['id'] == identifier), None)

    def upsert(self, values):
        if not isinstance(values, list) or not 1 <= len(values) <= 50:
            raise ValueError('Importe entre 1 e 50 builds por vez.')
        with self._lock:
            if self._blocked: raise ValueError('Builds importadas indisponíveis; arquivo preservado.')
            rows = []
            for value in values:
                key = value.get('id') or 'imported-' + secrets.token_hex(16)
                if not isinstance(key, str) or not __import__('re').fullmatch(r'imported-[0-9a-f]{32}', key) or (value.get('id') and key not in self._entries):
                    raise ValueError('ID de build importada inválido.')
                rows.append({**value, 'id': key, 'source': 'imported'})
            candidate = {**self._entries, **{row['id']:row for row in rows}}
            if len(candidate) > 200: raise ValueError('Limite de 200 builds importadas atingido.')
            if not self.store.write(self.FILE, {'version':1, 'entries':list(candidate.values())}):
                raise OSError('Não foi possível salvar as builds importadas.')
            self._entries = candidate
            return copy.deepcopy(rows)

    def delete(self, identifier):
        with self._lock:
            if self._blocked or identifier not in self._entries: raise ValueError('Build importada não encontrada.')
            candidate = {k:v for k,v in self._entries.items() if k != identifier}
            if not self.store.write(self.FILE, {'version':1, 'entries':list(candidate.values())}): raise OSError('Não foi possível excluir a build.')
            self._entries = candidate
