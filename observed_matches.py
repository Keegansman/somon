"""Bounded, explicitly requested OP.GG match inventories; memory cache only."""
import copy
from datetime import datetime
import hashlib
import json
import re
import threading
import time
from typing import Literal, NotRequired, TypedDict

from build_source import BuildSource, BuildSourceError

CLASSES = {
    'LolListChampionLeaderboard': {'region', 'champion', 'leaderboard'},
    'Leaderboard': {'rank', 'summoner'}, 'Summoner': {'game_name', 'tagline'},
    'LolListSummonerMatches': {'data'}, 'LolGetSummonerGameDetail': {'data'},
    'Data': {'game_history', 'game_detail'},
    'GameHistory': {'id', 'created_at', 'game_map', 'game_type', 'participants'},
    'GameDetail': {'id', 'created_at', 'game_map', 'game_type', 'teams', 'focus_error'},
    'Team': {'participants'},
    'Participant': {'is_target', 'champion_id', 'champion_name', 'team_key', 'position',
                    'items', 'items_names', 'rune', 'stats'},
    'Rune': {'primary_page_id', 'primary_rune_id', 'secondary_page_id'},
    'Stats': {'result', 'total_damage_taken', 'total_damage_dealt_to_champions',
              'vision_wards_bought_in_game', 'ward_place', 'kill', 'death', 'assist',
              'largest_multi_kill', 'largest_killing_spree', 'minion_kill',
              'neutral_minion_kill', 'gold_earned', 'op_score', 'op_score_rank',
              'largest_multi_kill_string'},
}
LEADER_FIELDS = ['region', 'champion', 'leaderboard[].summoner.{game_name,tagline}']
HISTORY_FIELDS = ['data.game_history[].{id,created_at,game_map,game_type}',
                  'data.game_history[].participants[].{champion_id,position}']
DETAIL_FIELDS = ['data.game_detail.{id,created_at,game_map,game_type}',
                 'data.game_detail.teams[].participants[].{champion_id,champion_name,is_target,items[],items_names[],position}',
                 'data.game_detail.teams[].participants[].rune.{primary_page_id,primary_rune_id,secondary_page_id}',
                 'data.game_detail.teams[].participants[].stats.result']


class ConfigurationRunes(TypedDict, total=False):
    completeness: Literal['partial', 'complete']
    observed: dict
    primary: dict
    secondary: dict
    shards: list[int]


class LinkedConfiguration(TypedDict):
    """Description only; never grants permission to write to the client."""
    id: str
    kind: Literal['recommended_build', 'observed_inventory', 'personal_configuration']
    association: Literal['source_verified', 'same_match_participant', 'independent', 'user_selected']
    context: dict
    items: dict
    evidence: dict
    runes: NotRequired[ConfigurationRunes]
    summoner_spells: NotRequired[list[int]]
    skill_order: NotRequired[list]
    statistics: NotRequired[dict]
    patch: NotRequired[str]


def configuration_id(*parts):
    payload = json.dumps(parts, ensure_ascii=True, separators=(',', ':'), sort_keys=True)
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()


def observed_configuration(row):
    """Called only after match and unique participant have been verified."""
    player = row['participant']
    context = {key: copy.deepcopy(row[key]) for key in
               ('champion', 'role', 'queue', 'mode', 'source', 'played_at', 'result') if key in row}
    result = {
        'id': configuration_id('observed_inventory', row['source'], row['match_id'],
                               player['game_name'].casefold(), player['tagline'].casefold()),
        'kind': 'observed_inventory', 'association': 'same_match_participant',
        'context': context,
        'items': {'ids': row['item_ids'][:], 'names': row['item_names'][:],
                  'sequence_kind': 'final_inventory'},
        'evidence': {'method': 'opgg_match_detail_unique_target', 'match_id': row['match_id'],
                     'participant': copy.deepcopy(player)},
    }
    if row.get('runes'):
        result['runes'] = {'completeness': 'partial', 'observed': copy.deepcopy(row['runes'])}
    return result


def _text(value, limit=100):
    return isinstance(value, str) and 0 < len(value) <= limit and value.isprintable()


def _match_context(game, champion_id, role):
    return (isinstance(game, dict) and game.get('game_map') == 'SUMMONERS_RIFT'
            and game.get('game_type') == 'SOLORANKED'
            and _text(game.get('id'), 160) and re.fullmatch(r'[A-Za-z0-9_=%-]+', game['id'])
            and _text(game.get('created_at'), 50))


def normalize(detail, candidate, player, champion, role):
    data = detail.get('data') if isinstance(detail, dict) else None
    game = data.get('game_detail', {}) if isinstance(data, dict) else {}
    if not _match_context(game, champion['id'], role) or game.get('focus_error') or game.get('id') != candidate.get('id') or game.get('created_at') != candidate.get('created_at'):
        return None
    try:
        if datetime.fromisoformat(game['created_at'].replace('Z', '+00:00')).utcoffset() is None:
            return None
        teams = game.get('teams')
        if not isinstance(teams, list) or len(teams) != 2:
            return None
        participants = [p for team in teams if isinstance(team, dict) and isinstance(team.get('participants'), list) for p in team['participants'] if isinstance(p, dict) and p.get('is_target') is True]
        if len(participants) != 1:
            return None
        p = participants[0]
        if p.get('champion_id') != champion['id'] or p.get('position') != role:
            return None
        ids, names = p.get('items'), p.get('items_names')
        if (not isinstance(ids, list) or not 1 <= len(ids) <= 7 or
                any(type(x) is not int or not 1 <= x <= 1000000 for x in ids) or
                not isinstance(names, list) or len(ids) != len(names) or not all(_text(x) for x in names)):
            return None
        result = p.get('stats', {}).get('result') if isinstance(p.get('stats'), dict) else None
        if result not in ('WIN', 'LOSE', 'UNKNOWN', None):
            return None
        rune = p.get('rune')
        runes = {k: v for k, v in rune.items() if k in CLASSES['Rune'] and type(v) is int and 1 <= v <= 1000000} if isinstance(rune, dict) else {}
        row = {'kind': 'observed_inventory', 'item_ids': ids[:], 'item_names': names[:],
               'match_id': game['id'], 'participant': {'game_name': player['game_name'], 'tagline': player['tagline']},
               'champion': copy.deepcopy(champion), 'role': role, 'queue': 'SOLORANKED', 'mode': 'RIFT',
               'played_at': game['created_at'], 'runes': runes, 'source': 'OP.GG MCP', 'result': result}
        row['configuration'] = observed_configuration(row)
        return row
    except (ValueError, TypeError, OverflowError):
        return None


class ObservedMatches:
    def __init__(self, source=None, clock=None):
        self.source = source or BuildSource()
        self.clock = clock or time.monotonic
        self.cache = {}
        self.lock = threading.Lock()
        self.next_query = 0
        self.last_call = 0

    def _call(self, name, args):
        delay = 1.0 - (time.monotonic() - self.last_call)
        if delay > 0:
            time.sleep(delay)
        self.last_call = time.monotonic()
        return self.source._call_tool(name, args, allowed_classes=CLASSES)

    def fetch(self, champion, role):
        if (not isinstance(champion, dict) or type(champion.get('id')) is not int or
                not _text(champion.get('key'), 60) or not _text(champion.get('name'), 80) or
                role not in {'TOP', 'JUNGLE', 'MID', 'ADC', 'SUPPORT'}):
            raise ValueError('Escolha um campeão e uma função válidos.')
        key = (champion['id'], role)
        if not self.lock.acquire(blocking=False):
            raise ValueError('Uma consulta de partidas já está em andamento.')
        try:
            now = self.clock()
            cached = self.cache.get(key)
            if cached and now - cached[0] < 600:
                return {'matches': copy.deepcopy(cached[1]), 'cached': True}
            if now < self.next_query:
                raise ValueError('Aguarde um pouco antes de consultar outras partidas.')
            self.next_query = now + 30
            try:
                rows = self._fetch(champion, role)
            except (BuildSourceError, OSError, ValueError, TypeError, KeyError, AttributeError):
                if cached and now - cached[0] < 3600:
                    return {'matches': copy.deepcopy(cached[1]), 'cached': True, 'stale': True}
                raise ValueError('Não foi possível consultar partidas na OP.GG agora.') from None
            if len(self.cache) >= 32:
                self.cache.pop(next(iter(self.cache)))
            self.cache[key] = (self.clock(), copy.deepcopy(rows))
            return {'matches': rows, 'cached': False}
        finally:
            self.lock.release()

    def _fetch(self, champion, role):
        ranking = self._call('lol_list_champion_leaderboard', {'region': 'BR', 'champion': champion['key'].upper(), 'desired_output_fields': LEADER_FIELDS})
        if ranking.get('region') != 'BR' or str(ranking.get('champion')) != str(champion['id']):
            raise ValueError('ranking')
        players = ranking.get('leaderboard')
        if not isinstance(players, list):
            raise ValueError('ranking')
        result, seen = [], set()
        for entry in players[:2]:
            player = entry.get('summoner', {}) if isinstance(entry, dict) else {}
            if not isinstance(player, dict) or not _text(player.get('game_name'), 80) or not _text(player.get('tagline'), 30):
                continue
            history = self._call('lol_list_summoner_matches', {'region': 'BR', 'game_name': player['game_name'], 'tag_line': player['tagline'], 'limit': 5, 'lang': 'pt_BR', 'desired_output_fields': HISTORY_FIELDS})
            games = history.get('data', {}).get('game_history', [])
            if not isinstance(games, list):
                continue
            for game in games[:5]:
                if not _match_context(game, champion['id'], role):
                    continue
                participants = game.get('participants')
                if not isinstance(participants, list) or len(participants) != 1 or not isinstance(participants[0], dict) or participants[0].get('champion_id') != champion['id'] or participants[0].get('position') != role:
                    continue
                identity = (game['id'], player['game_name'].casefold(), player['tagline'].casefold())
                if identity in seen:
                    continue
                seen.add(identity)
                detail = self._call('lol_get_summoner_game_detail', {'region': 'BR', 'game_id': game['id'], 'created_at': game['created_at'], 'focus_riot_id': player['game_name'] + '#' + player['tagline'], 'lang': 'pt_BR', 'desired_output_fields': DETAIL_FIELDS})
                row = normalize(detail, game, player, champion, role)
                if row:
                    result.append(row)
                if len(seen) >= 2:
                    return result
        return result
