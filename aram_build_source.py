"""Builds genuínas de ARAM pelo MCP público da OP.GG, sem dados de conta.

O parâmetro position é obrigatório no protocolo da fonte; ARAM devolve NONE.
Esse retorno é conferido antes de normalizar. Não reutilizamos dados ranked.
"""
from __future__ import annotations

import copy
from datetime import datetime, timezone
import re
import time
from build_sanitizer import clean_preview

from build_source import (BuildSource, BuildSourceError, BUILD_TTL, MAX_CACHED_BUILDS,
                          _object, _integer, _name, _ids, _names, _stats, _invalid,
                          _CLASSES, _ITEM_FIELDS, _RUNE_FIELDS)


MODE = 'ARAM'
_FIELDS = [
    'champion', 'position', 'data.summary.id',
    'data.core_items.{ids[],ids_names[],pick_rate,play,win}',
    'data.starter_items.{ids[],ids_names[],pick_rate,play,win}',
    'data.boots.{ids[],ids_names[],pick_rate,play,win}',
    'data.runes.{id,pick_rate,play,primary_page_id,primary_page_name,primary_rune_ids[],primary_rune_names[],secondary_page_id,secondary_page_name,secondary_rune_ids[],secondary_rune_names[],stat_mod_ids[],stat_mod_names[],win}',
    'data.trends.win.{created_at,version}',
]


class AramBuildSource(BuildSource):
    """Mesmo transporte TLS restrito; consulta separada com game_mode=aram."""

    def fetch(self, champion_id, role=MODE):
        if type(champion_id) is not int or not 1 <= champion_id <= 10_000:
            raise BuildSourceError('Escolha um campeão disponível no catálogo de ARAM.')
        if role != MODE:
            raise BuildSourceError('Esta fonte fornece somente builds de ARAM.')
        with self._lock:
            key = (champion_id, MODE)
            cached = self._build_cache.get(key)
            if cached and time.monotonic() - cached[0] < BUILD_TTL:
                return copy.deepcopy(cached[1])
            champion = next((row for row in self.catalog() if row['id'] == champion_id), None)
            if champion is None:
                raise BuildSourceError('Escolha um campeão disponível no catálogo de ARAM.')
            root = self._call_tool('lol_get_champion_analysis', {
                'game_mode': 'aram', 'champion': str(champion_id),
                # Required syntactically; the ARAM response must confirm NONE.
                'position': 'mid', 'lang': 'pt_BR', 'desired_output_fields': list(_FIELDS),
            })
            result = clean_preview(self._normalize_aram(root, champion), mode=MODE, rules=self.rules_provider())
            if not (result['rune_pages'] or result['item_builds']):
                raise BuildSourceError('A fonte não apresentou recomendações válidas de ARAM.')
            if len(self._build_cache) >= MAX_CACHED_BUILDS:
                del self._build_cache[min(self._build_cache, key=lambda item: self._build_cache[item][0])]
            self._build_cache[key] = (time.monotonic(), result)
            return copy.deepcopy(result)

    @staticmethod
    def _normalize_aram(root, champion):
        root = _object(root, _CLASSES['LolGetChampionAnalysis'])
        data = _object(root.get('data'), {'summary', 'core_items', 'starter_items', 'boots', 'runes', 'trends', 'counters_meta'})
        summary = _object(data.get('summary'), {'id'})
        _name(root.get('champion'), 80)
        if (type(summary.get('id')) is not int or summary['id'] != champion['id']
                or root.get('position') != 'NONE'):
            raise BuildSourceError('A fonte não confirmou uma build de ARAM para este campeão.')
        metadata = data.get('counters_meta')
        if metadata is not None:
            metadata = _object(metadata, {'message'})
            if set(metadata) != {'message'}:
                raise _invalid()
            if metadata['message'] is not None:
                _name(metadata['message'], 400)
        retrieved_at = datetime.now(timezone.utc).isoformat()
        source_url = f"https://op.gg/lol/modes/aram/{champion['key'].lower()}/build"
        pages, builds = [], []
        runes = data.get('runes')
        if runes is not None:
            runes = _object(runes, _RUNE_FIELDS)
            primary, secondary, shards = (_ids(runes.get(field), size, size) for field, size in
                                          (('primary_rune_ids', 4), ('secondary_rune_ids', 2), ('stat_mod_ids', 3)))
            primary_style, secondary_style = _integer(runes.get('primary_page_id')), _integer(runes.get('secondary_page_id'))
            pages.append({
                'primary_style_id': primary_style, 'sub_style_id': secondary_style,
                'selected_perk_ids': primary + secondary + shards,
                'names': (_names(runes.get('primary_rune_names'), 4)
                          + _names(runes.get('secondary_rune_names'), 2)
                          + _names(runes.get('stat_mod_names'), 3, numeric=True)),
                **_stats(runes), 'source': 'OP.GG', 'source_kind': 'opgg',
                'source_url': source_url, 'retrieved_at': retrieved_at,
                'requested_filters': {'game_mode': 'aram', 'locale': 'pt_BR'},
            })
        core = data.get('core_items')
        if core is not None:
            core = _object(core, _ITEM_FIELDS)
            build = {'core_ids': _ids(core.get('ids'), maximum=6), **_stats(core)}
            build['core_names'] = _names(core.get('ids_names'), len(build['core_ids']))
            for prefix, field in (('starter', 'starter_items'), ('boots', 'boots')):
                part = data.get(field)
                if part is None:
                    build[prefix + '_ids'], build[prefix + '_names'] = [], []
                else:
                    part = _object(part, _ITEM_FIELDS)
                    _stats(part)
                    build[prefix + '_ids'] = _ids(part.get('ids'))
                    build[prefix + '_names'] = _names(part.get('ids_names'), len(build[prefix + '_ids']))
            builds.append(build)
        if not pages and not builds:
            raise BuildSourceError('A OP.GG ainda não forneceu runas ou itens de ARAM para este campeão.')
        trend_version = None
        trends = data.get('trends')
        if trends is not None:
            trends = _object(trends, {'win'})
            trend = trends.get('win')
            if trend is not None:
                trend = _object(trend, _CLASSES['Win'])
                version = trend.get('version')
                if isinstance(version, str) and re.fullmatch(r'[0-9]{1,3}\.[0-9]{1,3}(?:\.[0-9]{1,3})?', version):
                    trend_version = version
        return {
            'source': 'OP.GG',
            'source_url': source_url,
            'champion': copy.deepcopy(champion), 'role': MODE, 'mode': MODE,
            'available_roles': [MODE],
            'requested_filters': {'game_mode': 'aram', 'locale': 'pt_BR'},
            'patch': None, 'source_trend_version': trend_version,
            'retrieved_at': retrieved_at,
            'variant_notice': 'Dados de ARAM; a fonte não separa estatísticas de KIWI/ARAM: Mayhem nesta consulta.',
            'rune_pages': pages, 'item_builds': builds,
        }
