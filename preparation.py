"""Explicit build previews and client imports, separate from live coaching."""
from __future__ import annotations

from collections import Counter
import copy
from datetime import datetime, timedelta, timezone
import json
import math
import os
from pathlib import Path
import secrets
import threading
import time
from typing import NotRequired, TypedDict

from build_source import BuildSourceError
from build_sanitizer import clean_preview
from build_cache import BuildCache
from aram_build_cache import AramBuildCache
from league_client import LeagueClient, LeagueClientError
from game_assets import GameAssets
from rune_recommendations import NativeRuneCache
from observed_matches import ObservedMatches, configuration_id


ROLES = {'TOP', 'JUNGLE', 'MID', 'ADC', 'SUPPORT'}
PREVIEW_SECONDS = 600


class ObservedInventory(TypedDict):
    """A match's final slots, never an ordered shopping recommendation."""
    kind: str
    item_ids: list[int]
    item_names: NotRequired[list[str]]
    match_id: NotRequired[str]
    participant: NotRequired[dict]
    champion: NotRequired[dict]
    role: NotRequired[str]
    queue: NotRequired[str]
    mode: NotRequired[str]
    played_at: NotRequired[str]
    runes: NotRequired[dict]
    source: NotRequired[str]
    result: NotRequired[str]
    patch: NotRequired[str]
    configuration: NotRequired[dict]


RECOMMENDED_BUILD = 'recommended_build'
OBSERVED_INVENTORY = 'observed_inventory'
_RECOMMENDATION_FIELDS = frozenset({
    'kind', 'core_ids', 'core_names', 'starter_ids', 'starter_names',
    'boots_ids', 'boots_names', 'sample_games', 'wins', 'pick_rate',
    'published_win_rate',
})


def _legacy_recommendation(build, preview):
    """Identify only the pre-existing OP.GG cache schema and its context."""
    if not isinstance(build, dict) or 'kind' in build or not set(build) <= _RECOMMENDATION_FIELDS:
        return False
    champion = preview.get('champion')
    if not isinstance(champion, dict) or not isinstance(champion.get('key'), str):
        return False
    key = champion['key'].lower()
    role, mode = preview.get('role'), preview.get('mode', 'RIFT')
    if mode == 'ARAM':
        expected = f'https://op.gg/lol/modes/aram/{key}/build'
        filters = {'game_mode': 'aram', 'locale': 'pt_BR'}
        valid_role = role == 'ARAM'
    else:
        expected = f'https://op.gg/lol/champions/{key}/build/{str(role).lower()}'
        filters = {'game_mode': 'ranked', 'tier': 'emerald_plus', 'locale': 'pt_BR'}
        valid_role = mode == 'RIFT' and role in ROLES
    return (valid_role and preview.get('source') == 'OP.GG'
            and preview.get('source_url') == expected and preview.get('requested_filters') == filters
            and isinstance(build.get('core_ids'), list) and bool(build['core_ids'])
            and {'sample_games', 'wins', 'pick_rate'} <= set(build))


def _classify_builds(preview):
    for build in preview.get('item_builds', []):
        if _legacy_recommendation(build, preview):
            build['kind'] = RECOMMENDED_BUILD


def _is_recommendation(build):
    return (isinstance(build, dict) and build.get('kind') == RECOMMENDED_BUILD
            and set(build) <= _RECOMMENDATION_FIELDS)


def _configuration_views(preview):
    """Expose item recommendations independently of unlinked rune pages."""
    rows = []
    for index, build in enumerate(preview.get('item_builds') or []):
        if not _is_recommendation(build):
            continue
        champion = preview.get('champion')
        context = {'champion': copy.deepcopy(champion), 'role': preview.get('role'),
                   'mode': preview.get('mode', 'RIFT'), 'source': preview.get('source'),
                   'source_url': preview.get('source_url'),
                   'requested_filters': copy.deepcopy(preview.get('requested_filters'))}
        items = {'sequence_kind': 'source_recommendation',
                 'core_ids': copy.deepcopy(build.get('core_ids')),
                 'starter_ids': copy.deepcopy(build.get('starter_ids', [])),
                 'boots_ids': copy.deepcopy(build.get('boots_ids', []))}
        row = {'id': configuration_id('recommended_build', context, index, items),
               'kind': RECOMMENDED_BUILD, 'association': 'independent', 'context': context,
               'items': items, 'evidence': {'method': 'source_item_recommendation',
                                            'build_index': index, 'runes_linked': False,
                                            'starter_and_boots_linked': False},
               'statistics': {'scope': 'core_items', **{key: build[key] for key in
                              ('sample_games', 'wins', 'pick_rate', 'published_win_rate') if key in build}}}
        if preview.get('patch') is not None:
            row['patch'] = preview['patch']
        rows.append(row)
    return rows


class PreparationError(ValueError):
    pass


class Preparation:
    def __init__(self, directory, client=None, source=None, clock=None, recommendations=None):
        self.directory = Path(directory)
        self.client = client if client is not None else LeagueClient(backup=self._backup, before_write=self._before_write)
        self.source = source if source is not None else BuildCache(self.directory)
        self.aram_source = AramBuildCache(self.directory)
        self.rules_provider = None
        self.observed_matches = ObservedMatches()
        self.assets = GameAssets(self.directory, client=self.client)
        self.recommendations = (recommendations if recommendations is not None else
                                NativeRuneCache(self.directory, client=self.client,
                                                catalog_provider=self.source.catalog))
        self.clock = clock if clock is not None else time.monotonic
        self.lock = threading.RLock()
        self.query_lock = threading.Lock()
        self.apply_lock = threading.Lock()
        self.previews = {}
        self.cached_context = None
        self.context_time = -float('inf')
        self.active_deadline = None
        self.active_guard = None

    def _before_write(self):
        with self.lock:
            deadline, guard = self.active_deadline, self.active_guard
        if deadline is None or self.clock() >= deadline:
            raise PreparationError('A prévia expirou. Busque sugestões novamente antes de enviar.')
        if callable(guard) and guard() is not True:
            raise PreparationError('O estado do Coach mudou. Atualize a prévia antes de enviar ao cliente.')
        return True

    def start(self):
        if isinstance(self.source, BuildCache):
            self.source.start()
        self.recommendations.start()
        self.aram_source.start()

    def close(self):
        self.recommendations.close()
        if isinstance(self.source, BuildCache):
            self.source.close()
        self.aram_source.close()

    def cache_status(self, mode='RIFT'):
        if mode == 'ARAM':
            return {**self.aram_source.status(), 'mode': 'ARAM'}
        if mode != 'RIFT':
            raise PreparationError('Escolha Summoner’s Rift ou ARAM.')
        if isinstance(self.source, BuildCache):
            result = self.source.status()
            result['native_recommendations'] = self.recommendations.status()
            return result
        return {'state': 'ready', 'catalog_count': 0, 'ready_count': 0, 'total': 0,
                'completed': 0, 'failed': 0, 'pending': 0, 'updated_at': None,
                'message': 'Fonte de consulta isolada.'}

    def refresh_cache(self, champion_id=None, role=None, mode='RIFT'):
        if mode == 'ARAM':
            if ((champion_id is None) != (role is None)
                    or (champion_id is not None and role != 'ARAM')):
                raise PreparationError('Escolha campeão e modo ARAM para atualizar.')
            try:
                return self.aram_source.request(champion_id, force=True)
            except BuildSourceError as exc:
                raise PreparationError(str(exc)) from exc
        if mode != 'RIFT':
            raise PreparationError('Escolha Summoner’s Rift ou ARAM.')
        if (champion_id is None) != (role is None):
            raise PreparationError('Escolha o campeão e a função juntos para atualizar.')
        if champion_id is not None and (type(champion_id) is not int or not 1 <= champion_id <= 1_000_000
                                        or not isinstance(role, str) or role not in ROLES):
            raise PreparationError('Escolha um campeão e uma função válidos para atualizar.')
        if not isinstance(self.source, BuildCache):
            raise PreparationError('O cache local não está disponível nesta fonte.')
        try:
            return self.source.request(champion_id, role, force=True)
        except BuildSourceError as exc:
            raise PreparationError(str(exc)) from exc

    def _backup(self, kind, original):
        if kind not in {'runes', 'itemsets'} or not isinstance(original, (dict, list)):
            raise PreparationError('Não foi possível preparar a cópia das configurações do cliente.')
        folder = self.directory / 'client-backups'
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
        path = folder / (kind + '-' + stamp + '-' + secrets.token_hex(4) + '.json')
        temporary = path.with_suffix('.tmp')
        try:
            with temporary.open('x', encoding='utf-8', newline='\n') as out:
                json.dump(original, out, ensure_ascii=False, allow_nan=False, indent=2)
                out.flush()
                os.fsync(out.fileno())
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
        return True

    def context(self, force=False):
        with self.lock:
            if not force and self.cached_context is not None and self.clock() - self.context_time < 1:
                return copy.deepcopy(self.cached_context)
        try:
            context = self.client.context()
        except LeagueClientError as exc:
            context = {'available': False, 'phase': '', 'champion_id': 0, 'role': 'AUTO',
                       'can_apply': False, 'game_version': '', 'mode': None, 'message': str(exc)}
        with self.lock:
            self.cached_context = copy.deepcopy(context)
            self.context_time = self.clock()
            return copy.deepcopy(context)

    def rune_editor(self):
        return self.assets.rune_editor()

    def rune_icon(self, kind, icon_id):
        try:
            return self.assets.icon(kind, icon_id)
        except LeagueClientError as exc:
            raise PreparationError(str(exc)) from exc

    def catalog(self):
        if not self.query_lock.acquire(blocking=False):
            raise PreparationError('Uma consulta está em andamento. Aguarde e tente novamente.')
        try:
            rows = copy.deepcopy(self.source.catalog())
            for row in rows:
                native = self.recommendations.roles(row['id'])
                row['role_availability'] = self._role_availability(row, native)
                row['available_roles'] = sorted(set(row.get('available_roles', []))
                                                | {x['role'] for x in native if x.get('declared') is True or x['status'] == 'available'})
                row['cached_roles'] = sorted(set(row.get('cached_roles', []))
                                             | {x['role'] for x in native if x['status'] == 'available'})
            return rows
        except BuildSourceError as exc:
            raise PreparationError(str(exc)) from exc
        finally:
            self.query_lock.release()

    @staticmethod
    def _role_availability(row, native):
        indexed = {value['role']: value for value in native}
        result = []
        for role in ('TOP', 'JUNGLE', 'MID', 'ADC', 'SUPPORT'):
            value = indexed.get(role, {})
            cached = role in row.get('cached_roles', []) or value.get('status') == 'available'
            declared = role in row.get('available_roles', []) or value.get('declared') is True
            state = 'available' if cached else 'pending' if declared or value.get('status') == 'pending' else 'unknown'
            result.append({'role': role, 'state': state, 'cached': cached, 'declared': declared,
                           'source': 'OP.GG / Cliente do LoL', 'client_state': value.get('status', 'unknown'),
                           'stale': value.get('stale', False), 'updated_at': value.get('updated_at')})
        return result

    def role_availability(self, champion_id):
        if type(champion_id) is not int or not 1 <= champion_id <= 1_000_000:
            raise PreparationError('Escolha um campeão válido para consultar as funções.')
        try:
            rows = self.source.catalog()
        except BuildSourceError:
            rows = []
        row = next((value for value in rows if value.get('id') == champion_id), {})
        return self._role_availability(row, self.recommendations.roles(champion_id))

    @staticmethod
    def _combined_runes(data):
        originals = copy.deepcopy(data.get('rune_pages') or [])
        for row in originals:
            row.setdefault('source', data.get('source', 'OP.GG'))
            row.setdefault('source_kind', 'opgg')
            row.setdefault('source_url', data.get('source_url'))
            row.setdefault('retrieved_at', data.get('retrieved_at'))
            row.setdefault('requested_filters', copy.deepcopy(data.get('requested_filters')))
        result, seen = [], set()
        for row in originals:
            signature = (row.get('primary_style_id'), row.get('sub_style_id'),
                         tuple(row.get('selected_perk_ids') or []))
            if signature in seen:
                continue
            seen.add(signature)
            result.append(row)
            if len(result) == 10:
                break
        return result

    def _current_build(self, data, mode):
        if self.rules_provider is None:
            return copy.deepcopy(data)
        clean = clean_preview(data, mode, rules=self.rules_provider())
        if not (clean['rune_pages'] or clean['item_builds']):
            raise PreparationError('Sem recomendações válidas para o catálogo atual.')
        return clean

    def search(self, champion_id, role, mode='RIFT'):
        if mode == 'ARAM':
            if type(champion_id) is not int or not 1 <= champion_id <= 10_000 or role != 'ARAM':
                raise PreparationError('Escolha um campeão e modo ARAM válidos.')
            try:
                data = self.aram_source.fetch(champion_id, 'ARAM')
            except BuildSourceError as exc:
                raise PreparationError(str(exc)) from exc
            if (data.get('mode') != 'ARAM' or data.get('role') != 'ARAM'
                    or data.get('champion', {}).get('id') != champion_id):
                raise PreparationError('A fonte não confirmou uma build própria de ARAM.')
            data = self._current_build(data, mode)
            preview = copy.deepcopy(data)
            _classify_builds(preview)
            preview['configurations'] = _configuration_views(preview)
            # ARAM pages come only from its own source, never lane recommendations.
            preview['rune_pages'] = self._combined_runes(data)
            preview['recommendation_coverage'] = {
                'provided': len(preview['rune_pages']), 'target': 3,
                'message': ('Três combinações distintas disponíveis para ARAM.' if len(preview['rune_pages']) >= 3 else
                            'A fonte ainda não forneceu três combinações distintas para ARAM.')}
            notice = data.get('variant_notice')
            preview['variant_note'] = (notice if isinstance(notice, str) and len(notice) <= 400 else
                                       'Dados de ARAM; a fonte não separa estatísticas de ARAM: Caos nesta consulta.')
            preview['id'] = secrets.token_urlsafe(24)
            preview['expires_at'] = (datetime.now(timezone.utc) + timedelta(seconds=PREVIEW_SECONDS)).isoformat(timespec='seconds')
            with self.lock:
                now = self.clock()
                self.previews = {key: value for key, value in self.previews.items() if value['deadline'] > now}
                while len(self.previews) >= 8:
                    del self.previews[next(iter(self.previews))]
                self.previews[preview['id']] = {'data': preview, 'deadline': now + PREVIEW_SECONDS,
                                                'applied': set(), 'uncertain': set()}
            return copy.deepcopy(preview)
        if mode != 'RIFT':
            raise PreparationError('Escolha Summoner’s Rift ou ARAM.')
        if type(champion_id) is not int or not 1 <= champion_id <= 1_000_000 or not isinstance(role, str) or role not in ROLES:
            raise PreparationError('Escolha um campeão e uma função para consultar a OP.GG.')
        if not self.query_lock.acquire(blocking=False):
            raise PreparationError('Uma consulta está em andamento. Aguarde e tente novamente.')
        try:
            data = self.source.fetch(champion_id, role)
            if (not isinstance(data, dict) or not isinstance(data.get('champion'), dict)
                    or data['champion'].get('id') != champion_id or data.get('role') != role):
                raise PreparationError('A fonte não confirmou esse campeão e função. Consulte novamente.')
            data = self._current_build(data, mode)
            preview = copy.deepcopy(data)
            _classify_builds(preview)
            preview['configurations'] = _configuration_views(preview)
            preview['rune_pages'] = self._combined_runes(data)
            preview['role_availability'] = self.role_availability(champion_id)
            preview['recommendation_coverage'] = {'provided': len(preview['rune_pages']), 'target': 3,
                'message': ('Três combinações distintas disponíveis.' if len(preview['rune_pages']) >= 3 else
                            'As fontes integradas ainda não forneceram três combinações para esta função.')}
            preview['id'] = secrets.token_urlsafe(24)
            preview['expires_at'] = (datetime.now(timezone.utc) + timedelta(seconds=PREVIEW_SECONDS)).isoformat(timespec='seconds')
            with self.lock:
                now = self.clock()
                self.previews = {key: value for key, value in self.previews.items() if value['deadline'] > now}
                while len(self.previews) >= 8:
                    del self.previews[next(iter(self.previews))]
                self.previews[preview['id']] = {'data': preview, 'deadline': now + PREVIEW_SECONDS, 'applied': set(), 'uncertain': set()}
            return copy.deepcopy(preview)
        except BuildSourceError as exc:
            raise PreparationError(str(exc)) from exc
        finally:
            self.query_lock.release()

    def observed(self, champion_id, role):
        if type(champion_id) is not int or role not in ROLES:
            raise PreparationError('Escolha um campeão e uma função para consultar partidas.')
        champion = next((row for row in self.catalog() if row.get('id') == champion_id), None)
        if not champion:
            raise PreparationError('Campeão não encontrado no catálogo.')
        return self.observed_matches.fetch(champion, role)

    def warm_aram_build(self, champion_name, champion_id=None):
        """Only schedules the bounded ARAM worker; no HTTP or disk on this path."""
        try:
            if champion_id is not None:
                return self.aram_source.request(champion_id)
            return self.aram_source.request_name(champion_name)
        except BuildSourceError as exc:
            raise PreparationError(str(exc)) from exc

    def automatic_build(self, champion_name, role, champion_id=None, mode='RIFT'):
        """Choose only from already cached statistics, without previews or writes."""
        if mode not in {'RIFT', 'ARAM'}:
            return None
        source = self.aram_source if mode == 'ARAM' else self.source
        if mode == 'RIFT' and not isinstance(source, BuildCache):
            return None
        if mode == 'ARAM' and role != 'ARAM':
            return None
        data = source.cached_build(champion_name, role, champion_id)
        if data is None:
            return None
        try:
            data = self._current_build(data, mode)
        except PreparationError:
            return None
        _classify_builds(data)
        champion = data['champion']
        if (not isinstance(champion.get('name'), str) or not champion['name'].strip()
                or len(champion['name']) > 48):
            return None
        candidates = []
        for index, build in enumerate(data.get('item_builds') or []):
            if not _is_recommendation(build):
                continue
            clean = {}
            for field, limit in (('core_ids', 6), ('starter_ids', 12), ('boots_ids', 6)):
                values = build.get(field, [])
                if (not isinstance(values, list) or len(values) > limit
                        or (field == 'core_ids' and not values)
                        or any(type(value) is not int or not 1 <= value <= 2_147_483_647 for value in values)):
                    break
                clean[field] = list(values)
            if len(clean) != 3 or len(set(clean['core_ids'])) != len(clean['core_ids']):
                continue
            rate, games = build.get('pick_rate'), build.get('sample_games')
            if type(rate) not in (int, float) or not math.isfinite(rate) or not 0 <= rate <= 1:
                rate = None
            if type(games) is not int or not 1 <= games <= 100_000_000:
                games = None
            if rate is not None or games is not None:
                candidates.append((rate, games, -index, clean))
        with_rates = [row for row in candidates if row[0] is not None]
        if with_rates:
            chosen = max(with_rates, key=lambda row: (row[0], row[1] or 0, row[2]))
            metric = 'pick_rate'
        elif candidates:
            chosen = max(candidates, key=lambda row: (row[1], row[2]))
            metric = 'sample_games'
        else:
            return None
        cache = data['cache']
        result = {'champion_id': champion['id'], 'champion_name': champion['name'],
                'role': role, 'build': copy.deepcopy(chosen[3]),
                'automatic': {'source': 'OP.GG', 'pick_rate': chosen[0],
                              'sample_games': chosen[1], 'rank_metric': metric,
                              'cached_at': cache['cached_at'], 'stale': cache['stale']}}
        if mode == 'ARAM':
            result['mode'] = 'ARAM'
        return result

    @staticmethod
    def _blocks(build):
        if not _is_recommendation(build):
            raise PreparationError('Inventários observados ou sugestões não identificadas não podem ser enviados como build.')
        blocks = []
        for key, title in (('starter_ids', 'Itens iniciais'), ('boots_ids', 'Botas'), ('core_ids', 'Itens principais')):
            ids = build.get(key, [])
            if not isinstance(ids, list) or len(ids) > 20 or any(type(value) is not int or not 1 <= value <= 1_000_000 for value in ids):
                raise PreparationError('A fonte não forneceu uma build válida para enviar.')
            if ids:
                counts = Counter(ids)
                if any(count > 10 for count in counts.values()):
                    raise PreparationError('A quantidade de itens da sugestão é inválida.')
                blocks.append({'type': title, 'items': [{'id': str(item_id), 'count': count} for item_id, count in counts.items()]})
        if not blocks:
            raise PreparationError('Esta sugestão não contém itens para enviar.')
        return blocks

    def build_plan(self, preview_id, index):
        if (not isinstance(preview_id, str) or not 20 <= len(preview_id) <= 80
                or type(index) is not int or index < 0):
            raise PreparationError('Escolha uma sugestão válida para acompanhar na partida.')
        with self.lock:
            record = self.previews.get(preview_id)
            if record is None or self.clock() >= record['deadline']:
                raise PreparationError('A prévia expirou. Busque sugestões novamente.')
            preview = record['data']
            choices = preview.get('item_builds')
            if not isinstance(choices, list) or index >= len(choices) or not isinstance(choices[index], dict):
                raise PreparationError('Esta build não está disponível. Consulte novamente.')
            self._blocks(choices[index])
            result = {'champion_id': preview['champion']['id'],
                                  'champion_name': preview['champion']['name'],
                                  'role': preview['role'], 'build': choices[index]}
            if preview.get('mode') == 'ARAM':
                result['mode'] = 'ARAM'
            return copy.deepcopy(result)

    def apply(self, preview_id, kind, index, guard=None, rune_page=None, target_page_id=None):
        if (not isinstance(preview_id, str) or not 20 <= len(preview_id) <= 80
                or not isinstance(kind, str) or kind not in {'runes', 'build'} or type(index) is not int or index < 0):
            raise PreparationError('Escolha uma sugestão válida antes de enviar ao LoL.')
        if kind == 'runes':
            if type(target_page_id) is not int or not 1 <= target_page_id <= 2_147_483_647:
                raise PreparationError('Escolha a página existente que receberá suas runas.')
            if rune_page is not None and (not isinstance(rune_page, dict)
                    or set(rune_page) != {'primaryStyleId', 'subStyleId', 'selectedPerkIds'}
                    or type(rune_page.get('primaryStyleId')) is not int
                    or type(rune_page.get('subStyleId')) is not int
                    or not 1 <= rune_page['primaryStyleId'] <= 2_147_483_647
                    or not 1 <= rune_page['subStyleId'] <= 2_147_483_647
                    or rune_page['primaryStyleId'] == rune_page['subStyleId']
                    or not isinstance(rune_page.get('selectedPerkIds'), list)
                    or len(rune_page['selectedPerkIds']) != 9
                    or any(type(value) is not int or not 1 <= value <= 2_147_483_647
                           for value in rune_page['selectedPerkIds'])):
                raise PreparationError('Escolha duas árvores válidas e nove runas/fragmentos.')
        elif rune_page is not None or target_page_id is not None:
            raise PreparationError('O envio de uma build não aceita opções de runas.')
        if not self.apply_lock.acquire(blocking=False):
            raise PreparationError('Um envio ao cliente está em andamento. Aguarde a resposta.')
        try:
            with self.lock:
                record = self.previews.get(preview_id)
                if record is None or self.clock() >= record['deadline']:
                    raise PreparationError('A prévia expirou. Busque sugestões novamente antes de enviar.')
                preview = copy.deepcopy(record['data'])
                mode = preview.get('mode', 'RIFT')
                if mode not in {'RIFT', 'ARAM'}:
                    raise PreparationError('O modo desta prévia não foi confirmado. Consulte novamente.')
                if mode == 'ARAM' and kind != 'runes':
                    raise PreparationError('No ARAM, use a build no guia de compras. O envio de itens ao cliente não está disponível neste modo.')
                key = (kind, index)
                if kind == 'runes':
                    key += (target_page_id, None if rune_page is None else
                            (rune_page['primaryStyleId'], rune_page['subStyleId'], tuple(rune_page['selectedPerkIds'])))
                if key in record['applied']:
                    return {'ok': True, 'message': 'Esta configuração já foi enviada ao cliente.'}
                if key in record['uncertain']:
                    raise PreparationError('O envio anterior não pôde ser confirmado. Confira as páginas no LoL antes de consultar e tentar novamente.')
                self.active_deadline = record['deadline']
                self.active_guard = guard
            choices = preview.get('rune_pages' if kind == 'runes' else 'item_builds', [])
            if not isinstance(choices, list) or index >= len(choices) or not isinstance(choices[index], dict):
                raise PreparationError('Esta sugestão não está disponível. Consulte novamente.')
            if kind == 'build' and not _is_recommendation(choices[index]):
                raise PreparationError('Inventários observados ou sugestões não identificadas não podem ser enviados como build.')
            champion_id, role = preview['champion']['id'], preview['role']
            context = self.context(force=True)
            if (context.get('mode', 'RIFT') != mode
                    or (mode == 'ARAM' and role != 'ARAM')):
                raise PreparationError('O modo no cliente não corresponde à prévia. Use a seleção atual do LoL e consulte novamente.')
            if (not context.get('can_apply') or context.get('phase') != 'ChampSelect'
                    or context.get('champion_id') != champion_id
                    or (mode == 'RIFT' and context.get('role') not in {'AUTO', role})):
                raise PreparationError('O campeão ou a função no cliente mudou. Use a seleção atual do LoL e consulte novamente.')
            choice = choices[index]
            if kind == 'runes':
                page = {'primaryStyleId': choice.get('primary_style_id'),
                        'subStyleId': choice.get('sub_style_id'),
                        'selectedPerkIds': copy.deepcopy(choice.get('selected_perk_ids'))}
                if rune_page is not None:
                    page = copy.deepcopy(rune_page)
                if mode == 'ARAM':
                    operation = lambda: self.client.apply_runes(page, champion_id, role, target_page_id, mode='ARAM')
                else:
                    operation = lambda: self.client.apply_runes(page, champion_id, role, target_page_id)
            else:
                blocks = self._blocks(choice)
                operation = lambda: self.client.apply_build(blocks, champion_id, role)
            self._before_write()
            # A lost response must not make a second click repeat a write.
            with self.lock:
                record['uncertain'].add(key)
            result = operation()
            if not isinstance(result, dict) or result.get('ok') is not True:
                raise PreparationError('O cliente não confirmou o envio. Confira no LoL antes de tentar novamente.')
            with self.lock:
                if kind == 'runes':
                    # Only the latest successful configuration remains on a destination.
                    # Older previews must not suppress A -> B -> A on the same page.
                    for previous in self.previews.values():
                        previous['applied'] = {saved for saved in previous['applied']
                                               if not (saved[0] == 'runes' and len(saved) >= 3
                                                       and saved[2] == target_page_id)}
                record['applied'].add(key)
                record['uncertain'].discard(key)
                self.context_time = -float('inf')
            return {'ok': True, 'message': result.get('message', 'Sugestão enviada ao cliente do LoL.')}
        except LeagueClientError as exc:
            raise PreparationError(str(exc)) from exc
        finally:
            with self.lock:
                self.active_deadline = None
                self.active_guard = None
            self.apply_lock.release()
