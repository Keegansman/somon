"""Pacote local de builds: sem rede, sem combinar runas e itens independentes."""
from __future__ import annotations
import json
import copy
import math
from pathlib import Path
import re
from build_cache import _build, _catalog
from build_sanitizer import clean_preview

MAX_PACKAGE = 8 * 1024 * 1024
PACKAGE_DIR = Path(__file__).resolve().parent / 'offline-data'


def read_package(path):
    path = Path(path)
    if path.stat().st_size > MAX_PACKAGE:
        raise ValueError('Pacote local excede o limite.')
    return validate_package(json.loads(path.read_text(encoding='utf-8')))


def validate_package(obj):
    if not isinstance(obj, dict) or obj.get('schema') != 1 or not isinstance(obj.get('builds'), list):
        raise ValueError('Formato de pacote local inválido.')
    catalog = _catalog(obj.get('champions'))
    ids = {row['id'] for row in catalog}
    if len(ids) != len(catalog) or len(obj['builds']) > 1500:
        raise ValueError('Catálogo ou builds inválidos.')
    entries = {}
    for row in obj['builds']:
        data = row['data']; key = (data['champion']['id'], data['role'])
        if key in entries or key[0] not in ids or not isinstance(row.get('cached_at'), str):
            raise ValueError('Entrada de build inválida.')
        entries[key] = {'data': _build(data, key), 'cached_at': row['cached_at']}
    matchups = obj.get('matchups')
    if not isinstance(matchups, list) or len(matchups) > 10000:
        raise ValueError('Confrontos inválidos.')
    seen = set()
    for matchup in matchups:
        required = {'champion_id', 'opponent_id', 'role', 'mode', 'result', 'sample_games', 'win_rate', 'source', 'source_url', 'patch'}
        optional = {'source_trend_version', 'wins', 'counter_win_rate', 'tier', 'retrieved_at'}
        if (not isinstance(matchup, dict) or not required.issubset(matchup) or not set(matchup).issubset(required | optional)
                or type(matchup['champion_id']) is not int or matchup['champion_id'] not in ids
                or type(matchup['opponent_id']) is not int or matchup['opponent_id'] not in ids
                or matchup['champion_id'] == matchup['opponent_id'] or matchup['mode'] != 'RIFT'
                or matchup['role'] not in ('TOP', 'JUNGLE', 'MID', 'ADC', 'SUPPORT')
                or matchup['result'] not in ('favorable', 'unfavorable')
                or type(matchup['sample_games']) is not int or matchup['sample_games'] <= 0
                or type(matchup['win_rate']) not in (int, float) or not math.isfinite(matchup['win_rate']) or not 0 <= matchup['win_rate'] <= 100
                or not isinstance(matchup['source'], str) or not 1 <= len(matchup['source']) <= 80
                or not isinstance(matchup['source_url'], str) or not matchup['source_url'].startswith('https://') or len(matchup['source_url']) > 500
                or (matchup['patch'] is not None and (not isinstance(matchup['patch'], str) or not re.fullmatch(r'\d{1,3}\.\d{1,3}(?:\.\d{1,3})?', matchup['patch'])))
                or ('source_trend_version' in matchup and (not isinstance(matchup['source_trend_version'], str) or not re.fullmatch(r'\d{1,3}\.\d{1,3}(?:\.\d{1,3})?', matchup['source_trend_version'])))
                or ('wins' in matchup and (type(matchup['wins']) is not int or not 0 <= matchup['wins'] <= matchup['sample_games']))
                or ('counter_win_rate' in matchup and (type(matchup['counter_win_rate']) not in (int, float) or not math.isfinite(matchup['counter_win_rate']) or not 0 <= matchup['counter_win_rate'] <= 100))
                or ('tier' in matchup and matchup['tier'] != 'emerald_plus')
                or ('retrieved_at' in matchup and (not isinstance(matchup['retrieved_at'], str) or len(matchup['retrieved_at']) > 40))):
            raise ValueError('Confronto inválido.')
        key = (matchup['champion_id'], matchup['opponent_id'], matchup['role'], matchup['mode'], matchup['patch'])
        if key in seen: raise ValueError('Confronto duplicado.')
        seen.add(key)
    return {'champions': catalog, 'builds': entries, 'matchups': matchups,
            'version': obj.get('version'), 'patch': obj.get('patch'), 'source_trend_version': obj.get('source_trend_version')}


def load_current(directory=PACKAGE_DIR):
    try:
        directory = Path(directory)
        name = (directory / 'current.txt').read_text(encoding='utf-8').strip()
        if not re.fullmatch(r'[a-zA-Z0-9_.-]{1,100}\.json', name) or '..' in name:
            raise ValueError('Nome inválido.')
        return read_package(directory / name)
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        return None


def draft_status(package, opponents=(), current_patch=None, authorized_sources=()):
    if not package:
        return {'available': False, 'message': 'Base local indisponível.', 'counters': []}
    # Dados sem patch atual confirmado não são tratados como atuais.
    patch_valid = isinstance(current_patch, str) and re.fullmatch(r'\d{1,3}\.\d{1,3}(?:\.\d{1,6}){0,2}', current_patch)
    matches, seen = [], set()
    candidates = package['matchups'] if patch_valid and authorized_sources and opponents else ()
    for m in candidates:
        if not (patch_valid and m['patch'] and m['source'] in authorized_sources
                and m['patch'].split('.')[:2] == current_patch.split('.')[:2]):
            continue
        if m['result'] == 'favorable' and m['opponent_id'] in opponents:
            row = copy.deepcopy(m)
        elif m['result'] == 'unfavorable' and m['champion_id'] in opponents and 'counter_win_rate' in m:
            # A taxa do counter vem explicitamente da fonte; vitórias do campeão
            # consultado não pertencem ao counter e não devem ser reaproveitadas.
            row = copy.deepcopy(m)
            row['champion_id'], row['opponent_id'] = m['opponent_id'], m['champion_id']
            row['win_rate'] = m['counter_win_rate']
            row.pop('wins', None)
            row['result'] = 'favorable'
        else:
            continue
        key = (row['champion_id'], row['opponent_id'], row['role'], row['mode'])
        if key not in seen:
            seen.add(key)
            matches.append(row)
    return {'available': True, 'patch': package['patch'],
            'source_trend_version': package['source_trend_version'], 'counters': matches[:20],
            'message': 'Sem dados comprovados e atuais de confrontos na base local.' if not matches else 'Confrontos disponíveis na base local.'}


def find_builds(package, champion_id, role, mode, current_patch=None, rules=None):
    """Retorna séries separadas, preservando fonte e patch desconhecido."""
    if not package or type(champion_id) is not int or mode != 'RIFT':
        return None
    row = package['builds'].get((champion_id, role))
    if row is None:
        return None
    data = row['data']
    patch = data.get('patch')
    status = ('não confirmado' if not patch or not current_patch else
              'atual' if patch.split('.')[:2] == current_patch.split('.')[:2] else 'desatualizado')
    clean = clean_preview(data, rules=rules)
    if not (clean['rune_pages'] or clean['item_builds']):
        return None
    return {'mode': 'RIFT', 'patch_status': status, 'cached_at': row['cached_at'], 'data': clean}


def find_matchups(package, champion_id, role, mode, current_patch=None):
    """Lê confrontos para auditoria; patch ausente nunca é tratado como atual."""
    if not package or type(champion_id) is not int or mode != 'RIFT': return []
    result = []
    for original in package['matchups']:
        if (original['champion_id'], original['role'], original['mode']) != (champion_id, role, mode): continue
        row = copy.deepcopy(original)
        patch = row['patch']
        row['patch_status'] = ('não confirmado' if not patch or not current_patch else
                               'atual' if patch.split('.')[:2] == current_patch.split('.')[:2] else 'desatualizado')
        result.append(row)
    return result
