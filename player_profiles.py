"""Perfis públicos da partida em RAM e cadastro local de contas Riot.

observe/status não consultam o cliente. O servidor deve chamar observe somente
para leituras reais, aceitas, ativas e despausadas e clear nas demais situações.
"""

from __future__ import annotations

from collections import Counter
import copy
from datetime import datetime, timezone
from itertools import combinations
import math
import re
import threading
import time
import unicodedata
import uuid

from league_client import LeagueClient, _role
from local_history import RANKED_QUEUE_CATEGORIES, RANKED_QUEUE_TYPES, RIFT_QUEUE_IDS
from purchase_plans import champion_key
from scouting import _profile_cs, _recent_tags, _scouting_rank_tags


QUEUE = RANKED_QUEUE_TYPES['solo']
FLEX = RANKED_QUEUE_TYPES['flex']
V5 = RANKED_QUEUE_TYPES['v5']
RIFT_QUEUES = {*RIFT_QUEUE_IDS, 700}
_RANKED_CATEGORY = {queue: category for category, queue in RANKED_QUEUE_TYPES.items()}
ARAM_QUEUES = {450, 2400}
RECENT_LIMIT = 20
MIN_TAG_GAMES = 5
MIN_PREMADE_GAMES = 2
MAX_PLAYERS = 10
MAX_ATTEMPTS = 3
MIN_SPACING = .4
STALE_SECONDS = 10
BACKOFF = (5, 15)
_PUUID = re.compile(r'[A-Za-z0-9_-]{20,128}\Z')
_TIERS = {'IRON', 'BRONZE', 'SILVER', 'GOLD', 'PLATINUM', 'EMERALD',
          'DIAMOND', 'MASTER', 'GRANDMASTER', 'CHALLENGER', 'NONE', 'UNRANKED'}
_HIDDEN = ('anonym', 'hidden', 'streamer', 'obfuscat')
_PENDING = 'Consulta local em preparação.'
_FAILURE = 'Cliente não forneceu esses dados agora.'
_IDENTITY = 'Riot ID público completo e único indisponível nesta leitura.'


def _count(value, maximum=1_000_000):
    return type(value) is int and 0 <= value <= maximum


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _label(value):
    if not isinstance(value, str) or len(value) > 128:
        return ''
    return ' '.join(re.sub(r'<[^>]*>', '', ''.join(
        char for char in value if not unicodedata.category(char).startswith('C'))).split())[:48]


def _hidden(player):
    if player.get('nameVisibilityType') == 'HIDDEN':
        return True
    for key, value in player.items():
        if not isinstance(key, str) or not any(flag in key.casefold() for flag in _HIDDEN):
            continue
        if value is False or type(value) in (int, float) and math.isfinite(value) and value == 0:
            continue
        # Flags malformadas também não confirmam uma identidade pública.
        return True
    return False


def _identity(player, *, allow_compound=False):
    """No fallback de nome legado, PUUID, campeão ou identidades de outra API."""
    if not isinstance(player, dict) or _hidden(player):
        return None
    name, tag = player.get('riotIdGameName'), player.get('riotIdTagLine')
    if isinstance(name, str): name = name.strip()
    if isinstance(tag, str): tag = tag.strip()
    if allow_compound and (name in (None, '') or tag in (None, '')):
        compound = player.get('riotId')
        if isinstance(compound, str) and compound.count('#') == 1:
            compound_name, compound_tag = (part.strip() for part in compound.split('#'))
            if name in (None, '', compound_name) and tag in (None, '', compound_tag):
                name, tag = compound_name, compound_tag
    if (not isinstance(name, str) or not isinstance(tag, str) or not 1 <= len(name) <= 48
            or not 1 <= len(tag) <= 16 or name != name.strip() or tag != tag.strip()
            or any(not char.isprintable() or char == '#' for char in name + tag)):
        return None
    generic = ''.join(char for char in unicodedata.normalize('NFKD', name.casefold())
                      if not unicodedata.combining(char))
    generic = re.sub(r'[\s_-]', '', generic)
    if re.fullmatch(r'(?:player|summoner|invocador|jogador|anonimo|anonymous|anonym)(?:\d*)', generic):
        return None
    riot_id = name + '#' + tag
    if 'riotId' in player:
        compound = player['riotId']
        if not isinstance(compound, str) or compound.count('#') != 1 or '#'.join(part.strip() for part in compound.split('#')) != riot_id:
            return None
    return name, tag


def own_display_identity(active, player):
    """The caller has already identified one unique local player in this reading."""
    if not isinstance(active, dict) or _hidden(active):
        return None
    identity = _identity(player)
    if identity:
        return identity
    candidate = _identity(player, allow_compound=True)
    return candidate if candidate and candidate == _identity(active, allow_compound=True) else None


def _ranked_unavailable(reason, queue=QUEUE):
    return dict(available=False, queue=queue, tier=None, division=None, lp=None,
                wins=None, losses=None, win_rate=None, record_complete=False, reason=reason)


def _recent_unavailable(reason):
    return dict(available=False, queue=None, games=None, wins=None, win_rate=None,
                kills=None, deaths=None, assists=None, kda=None, kda_label=None,
                champion_games=None, champion_win_rate=None, reason=reason)


def parse_ranked(value, *, preferred_queue=QUEUE, own=True):
    """Prefere a fila pedida e conserva o elo quando falta o placar."""
    if not isinstance(value, dict):
        return _ranked_unavailable('Resposta de classificação inválida.', preferred_queue)
    queue_map, queues = value.get('queueMap'), value.get('queues')
    fallback = None
    preferred_order = {V5: (V5,), FLEX: (FLEX, QUEUE), QUEUE: (QUEUE, FLEX)}
    for queue in preferred_order.get(preferred_queue, preferred_order[QUEUE]):
        entry = queue_map.get(queue) if isinstance(queue_map, dict) else None
        if entry is None and isinstance(queues, list) and len(queues) <= 100:
            matches = [item for item in queues if isinstance(item, dict) and item.get('queueType') == queue]
            entry = matches[0] if len(matches) == 1 else None
        if not isinstance(entry, dict) or entry.get('queueType', queue) != queue:
            continue
        tier, division, lp = entry.get('tier'), entry.get('division'), entry.get('leaguePoints')
        if not isinstance(tier, str) or tier not in _TIERS:
            continue
        unranked = tier in ('NONE', 'UNRANKED')
        division = division if tier not in ('MASTER', 'GRANDMASTER', 'CHALLENGER') and division in ('I','II','III','IV') else None
        wins, losses = entry.get('wins'), entry.get('losses')
        record = _count(wins) and _count(losses) and (own or losses > 0)
        result = dict(available=True, queue=queue, tier='UNRANKED' if unranked else tier,
                      division=None if unranked else division, lp=lp if _count(lp, 10_000) else None,
                      wins=wins if record else None, losses=losses if record else None,
                      win_rate=round(100 * wins / (wins + losses), 1) if record and wins + losses else None,
                      record_complete=record, reason='' if record else 'Placar da temporada incompleto.')
        if not unranked:
            return result
        if fallback is None:
            fallback = result
    message = 'Cliente não informou a classificação da Ranqueada V5.' if preferred_queue == V5 else 'Cliente não informou a classificação Solo/Duo ou Flex.'
    return fallback or _ranked_unavailable(message, preferred_queue)


def _match_role(participant):
    position = _role(participant.get('teamPosition') or participant.get('individualPosition'))
    if position != 'AUTO':
        return position
    timeline = participant.get('timeline')
    if not isinstance(timeline, dict):
        return None
    lane, role = timeline.get('lane'), timeline.get('role')
    if lane == 'BOTTOM':
        return {'DUO_CARRY': 'ADC', 'DUO_SUPPORT': 'SUPPORT'}.get(role) if isinstance(role, str) else None
    position = _role(lane)
    return position if position != 'AUTO' else None


def _match(value, puuid):
    if (not isinstance(value, dict) or type(value.get('queueId')) is not int
            or not _number(value.get('gameDuration')) or not 300 <= value['gameDuration'] <= 86_400
            or not _count(value.get('gameId'), 2**63 - 1) or not value['gameId']
            or not _count(value.get('gameCreation'), 2**63 - 1)):
        return None
    queue = value['queueId']
    mode = ('ARAM' if queue in ARAM_QUEUES or value.get('gameMode') in ('ARAM', 'KIWI') else
            'RIFT' if queue in RIFT_QUEUES or (value.get('mapId') == 11 and value.get('gameMode') == 'CLASSIC'
                                              and value.get('gameType') == 'MATCHED_GAME') else None)
    if mode is None or value.get('gameType') == 'CUSTOM_GAME':
        return None
    identities, participants = value.get('participantIdentities'), value.get('participants')
    if (not isinstance(identities, list) or not isinstance(participants, list)
            or not 1 <= len(identities) <= 100 or not 1 <= len(participants) <= 100):
        return None
    own = [entry for entry in identities if isinstance(entry, dict)
           and isinstance(entry.get('player'), dict) and entry['player'].get('puuid') == puuid]
    if len(own) != 1 or not _count(own[0].get('participantId'), 100):
        return None
    participant_id = own[0]['participantId']
    targets = [entry for entry in participants if isinstance(entry, dict)
               and type(entry.get('participantId')) is int and entry['participantId'] == participant_id]
    if len(targets) != 1:
        return None
    participant, stats = targets[0], targets[0].get('stats')
    if (not isinstance(stats, dict) or type(stats.get('win')) is not bool
            or stats.get('gameEndedInEarlySurrender') is True
            or any(not _count(stats.get(key), 10_000) for key in ('kills', 'deaths', 'assists'))):
        return None
    champion = participant.get('championId')
    team = participant.get('teamId')
    teammate_ids = {entry['participantId'] for entry in participants if isinstance(entry, dict)
                    and type(entry.get('participantId')) is int and entry['participantId'] != participant_id
                    and team in (100, 200) and entry.get('teamId') == team}
    teammates = {identity['player']['puuid'] for identity in identities if isinstance(identity, dict)
                 and type(identity.get('participantId')) is int and identity['participantId'] in teammate_ids
                 and isinstance(identity.get('player'), dict) and isinstance(identity['player'].get('puuid'), str)
                 and _PUUID.fullmatch(identity['player']['puuid'])}
    def metric(key):
        raw = stats.get(key)
        return raw if _count(raw, 100_000_000) else None
    lane_cs = metric('totalMinionsKilled')
    if lane_cs is None:
        lane_cs = metric('minionsKilled')
    return dict(game_id=value['gameId'], created=value['gameCreation'], win=stats['win'],
                kills=stats['kills'], deaths=stats['deaths'], assists=stats['assists'],
                champion=champion if _count(champion) and champion > 0 else None,
                queue=queue, mode=mode, seconds=value['gameDuration'],
                role=_match_role(participant) if mode == 'RIFT' else None,
                cs=_profile_cs(lane_cs, metric('neutralMinionsKilled')),
                gold=metric('goldEarned'), damage=metric('totalDamageDealtToChampions'),
                wards=metric('wardsPlaced') if mode == 'RIFT' else None,
                vision=metric('visionScore') if mode == 'RIFT' else None, teammates=teammates)


def _recent_games(value, puuid):
    """Normaliza a última página, conferindo a equipe e o participante exato."""
    games = value.get('games') if isinstance(value, dict) else None
    games = games.get('games') if isinstance(games, dict) else None
    if not isinstance(games, list) or len(games) > RECENT_LIMIT:
        return []
    valid, seen = [], set()
    # Ordenar antes de deduplicar conserva a versão mais recente do mesmo jogo.
    parsed = [item for game in games if (item := _match(game, puuid)) is not None]
    for item in sorted(parsed, key=lambda game: (game['created'], game['game_id']), reverse=True):
        if item['game_id'] not in seen:
            seen.add(item['game_id'])
            valid.append(item)
    return valid


def _per_minute(games, field):
    known = [game for game in games if game[field] is not None]
    return round(60 * sum(game[field] for game in known) / sum(game['seconds'] for game in known), 2) if known else None


def _recent_summary(valid, champion_id, now, names=None):
    if not valid:
        return _recent_unavailable('Nenhuma partida completa de Rift ou ARAM na leitura recente.')
    total, wins = len(valid), sum(game['win'] for game in valid)
    kills, deaths, assists = (sum(game[key] for game in valid) for key in ('kills', 'deaths', 'assists'))
    champion_known = _count(champion_id) and champion_id > 0 and any(game['champion'] is not None for game in valid)
    champion_games = [game for game in valid if game['champion'] == champion_id] if champion_known else None
    top = Counter(game['champion'] for game in valid if game['champion'] is not None).most_common(5)
    roles = Counter(game['role'] for game in valid if game['role'])
    most_played = roles.most_common(2)
    main = most_played[0][0] if most_played and most_played[0][1] >= 3 and (
        len(most_played) == 1 or most_played[0][1] > most_played[1][1]) else None
    dated = [game['created'] / 1000 for game in valid]
    dates_known = all(0 < stamp <= now for stamp in dated)
    activity = sum(now - 43_200 <= stamp for stamp in dated) if dates_known else None
    kda = round((kills + assists) / max(1, deaths), 2)
    champion_kda = (round(sum(g['kills'] + g['assists'] for g in champion_games) /
                          max(1, sum(g['deaths'] for g in champion_games)), 2) if champion_games else None)
    champion_wr = round(100 * sum(g['win'] for g in champion_games) / len(champion_games), 1) if champion_games else None
    gold_pm, dpm, wards_pm, vision_pm = (_per_minute(valid, field) for field in ('gold','damage','wards','vision'))
    tags = []
    def tag(code, tone, cid=None):
        tags.append({'code':code, 'tone':tone, **({'champion_id':cid} if cid else {})})
    if len(valid) >= 3 and dates_known and all(g['win'] == valid[0]['win'] for g in valid[:3]):
        tag('hot' if valid[0]['win'] else 'cold', 'good' if valid[0]['win'] else 'bad')
    if activity == 0:
        tag('waking', 'caution')
    if total >= MIN_TAG_GAMES:
        if top and top[0][1] >= 4 and top[0][1] / total >= .6:
            tag('otp', 'good', top[0][0])
        if sum(g['queue'] in RANKED_QUEUE_CATEGORIES for g in valid) / total <= .2:
            tag('casual', 'caution')
        if kda >= 3:
            tag('kda', 'good')
        if deaths / total >= 8:
            tag('deaths', 'bad')
        damage_sample = [g for g in valid if g['damage'] is not None]
        if len(damage_sample) >= MIN_TAG_GAMES and sum(
                g['damage'] >= g['seconds'] / 60 * (1100 if g['mode'] == 'ARAM' else 800)
                for g in damage_sample) * 2 >= len(damage_sample):
            tag('damage', 'good')
        vision_count = sum(g['vision'] is not None for g in valid)
        wards_count = sum(g['wards'] is not None for g in valid)
        if vision_count >= MIN_TAG_GAMES or wards_count >= MIN_TAG_GAMES:
            reading, high, low = (vision_pm, 1.3, .45) if vision_count >= MIN_TAG_GAMES else (wards_pm, .6, .2)
            if reading >= high:
                tag('vision_high', 'good')
            elif reading < low:
                tag('vision_low', 'bad')
        if champion_games and len(champion_games) >= MIN_TAG_GAMES and champion_wr <= 35:
            tag('champion_low', 'bad', champion_id)
    return dict(available=True, queue=None, games=total, wins=wins,
                win_rate=round(wins / total * 100, 1), kills=round(kills / total, 2),
                deaths=round(deaths / total, 2), assists=round(assists / total, 2),
                kda=kda if deaths else None,
                kda_label='Sem mortes na amostra' if deaths == 0 else None,
                champion_games=len(champion_games) if champion_games is not None else None,
                champion_win_rate=champion_wr, champion_kda=champion_kda, main_role=main,
                games_12h=activity, top_champions=[{'champion_id':cid, 'games':games} for cid, games in top],
                gold_per_min=gold_pm, damage_per_min=dpm, wards_per_min=wards_pm, tags=tags,
                profile_tags=_recent_tags(valid, names), reason='')


def parse_recent(value, puuid, champion_id=None):
    return _recent_summary(_recent_games(value, puuid), champion_id, time.time())


def infer_premades(players, samples):
    """Reúne jogadores do mesmo time atual com partidas anteriores em comum."""
    result = {}
    for team in ('ally', 'enemy'):
        indices = [index for index, player in enumerate(players) if player['team'] == team and index in samples]
        pairs = {}
        for first, second in combinations(indices, 2):
            own, first_games = samples[first]
            other, second_games = samples[second]
            if own == other:
                continue
            games = {g['game_id'] for g in first_games if other in g['teammates']}
            games.update(g['game_id'] for g in second_games if own in g['teammates'])
            if len(games) >= MIN_PREMADE_GAMES:
                pairs[first, second] = len(games)
        groups = [{index} for index in indices]
        for first, second in sorted(pairs, key=lambda pair: (-pairs[pair], pair)):
            left = next(group for group in groups if first in group)
            right = next(group for group in groups if second in group)
            if left is not right and all(tuple(sorted((a, b))) in pairs for a in left for b in right):
                left.update(right)
                groups.remove(right)
        for number, group in enumerate(sorted((g for g in groups if len(g) > 1), key=min), 1):
            shared = min(pairs[tuple(sorted(pair))] for pair in combinations(group, 2))
            for index in group:
                result[index] = {'group':number, 'size':len(group), 'games':shared}
    return result


def _team_summaries(players):
    result = {}
    for side in ('ally', 'enemy'):
        recent = [player['recent'] for player in players if player['team'] == side and player['recent']['available']]
        summary = {}
        for field in ('win_rate', 'kda', 'gold_per_min', 'damage_per_min', 'wards_per_min'):
            values = [row[field] for row in recent if _number(row.get(field))]
            if values:
                summary[field] = {'value':round(sum(values) / len(values), 2), 'count':len(values)}
        result[side] = summary
    return result


def _roster(raw, *, allow_compound=False):
    if not isinstance(raw, dict):
        return None
    active, players = _identity(raw.get('activePlayer'), allow_compound=allow_compound), raw.get('allPlayers')
    if active is None or not isinstance(players, list) or not 1 <= len(players) <= MAX_PLAYERS:
        return None
    identities = [_identity(player, allow_compound=allow_compound) for player in players]
    own = [index for index, identity in enumerate(identities) if identity == active]
    if len(own) != 1:
        return None
    own_team = players[own[0]].get('team')
    if own_team not in ('ORDER', 'CHAOS'):
        return None
    counts = Counter(identity for identity in identities if identity is not None)
    rows = []
    for index, player in enumerate(players):
        if not isinstance(player, dict) or player.get('team') not in ('ORDER', 'CHAOS'):
            return None
        identity = identities[index]
        if identity is not None and counts[identity] != 1:
            identity = None
        champion_id = player.get('championId')
        rows.append((identity, 'ally' if player['team'] == own_team else 'enemy',
                     _label(player.get('championName')), index == own[0],
                     champion_id if _count(champion_id) and champion_id > 0 else None))
    return tuple(rows)


class _Cancelled(Exception):
    pass


class PlayerProfiles:
    def __init__(self, client=None, clock=time.monotonic, wall_clock=time.time, interval=MIN_SPACING, store=None, champions=()):
        self._client = client or LeagueClient()
        self._store = store
        self._accounts = self._load_accounts()
        self._champions = {key:row['id'] for row in champions for name in (row.get('name'), row.get('key'))
                           if (key := champion_key(name))}
        self._champion_names = {row['id']:row.get('name') for row in champions}
        self._clock, self._wall_clock = clock, wall_clock
        self._interval = max(MIN_SPACING, interval)
        self._condition = threading.Condition()
        self._thread = None
        self._stop = False
        self._generation = 0
        self._session = None
        self._roster = None
        self._players = []
        self._jobs = []
        self._samples = {}
        self._roles = []
        self._last_observed = None
        self._updated_at = None
        self._next_request = 0
        self._backoff_until = 0
        self._state = 'waiting'

    def _load_accounts(self):
        raw = self._store.read('riot-profiles.json', {}) if self._store else {}
        if not isinstance(raw, dict): raw = {}
        profiles, aliases, identity_keys = [], {}, {}
        rows = raw.get('profiles', []) if isinstance(raw.get('profiles'), list) else []
        # Prefer an already canonical spelling with an existing trusted identity.
        def preference(row):
            if not isinstance(row, dict): return (False, False, False)
            try: canonical, _ = self._validate_account(row.get('riot_id'), row.get('region'))
            except ValueError: return (False, False, False)
            valid = isinstance(row.get('puuid'), str) and bool(_PUUID.fullmatch(row['puuid']))
            return (valid and row.get('riot_id') == canonical, valid, row.get('id') == raw.get('selected_id'))
        for row in sorted(rows, key=preference, reverse=True):
            if not isinstance(row, dict): continue
            try:
                name, region = self._validate_account(row.get('riot_id'), row.get('region'))
            except ValueError:
                continue
            identifier = row.get('id')
            if not isinstance(identifier, str) or not re.fullmatch(r'[0-9a-f]{32}', identifier): continue
            puuid = row.get('puuid')
            valid_puuid = puuid if isinstance(puuid, str) and _PUUID.fullmatch(puuid) else None
            keys = [('id',identifier), ('name',name.casefold(),region)]
            if valid_puuid: keys.append(('puuid',valid_puuid))
            matches = {identity_keys[key] for key in keys if key in identity_keys}
            duplicate = next((p for p in profiles if p['id'] in matches), None)
            if duplicate:
                target = duplicate['id']
                # A bridge can join both a name duplicate and a PUUID duplicate.
                for previous in matches - {target}:
                    profiles[:] = [p for p in profiles if p['id'] != previous]
                    aliases[previous] = target
                    aliases.update({old:target for old, dest in aliases.items() if dest == previous})
                    identity_keys.update({key:target for key, dest in identity_keys.items() if dest == previous})
                if identifier != target: aliases[identifier] = target
            else:
                target = identifier
                profiles.append({'id': identifier, 'riot_id': name, 'region': region, 'puuid':valid_puuid})
            identity_keys.update({key:target for key in keys})
        ids = {p['id'] for p in profiles}
        # Preserve the ordering of unrelated accounts.
        positions = {row.get('id'):i for i,row in enumerate(rows) if isinstance(row,dict) and isinstance(row.get('id'),str)}
        profiles.sort(key=lambda p:positions.get(p['id'], len(rows)))
        saved_main = aliases.get(raw.get('main_id')) if isinstance(raw.get('main_id'),str) and raw.get('main_id') in aliases else raw.get('main_id')
        saved_selected = aliases.get(raw.get('selected_id')) if isinstance(raw.get('selected_id'),str) and raw.get('selected_id') in aliases else raw.get('selected_id')
        main = saved_main if isinstance(saved_main, str) and saved_main in ids else (profiles[0]['id'] if profiles else None)
        selected = saved_selected if isinstance(saved_selected, str) and saved_selected in ids else main
        result = {'profiles': profiles, 'main_id': main, 'selected_id': selected,
                  'auto_sync': raw.get('auto_sync') is True}
        self._account_migration = (raw, aliases, result) if aliases or any(
            isinstance(row,dict) and any(p['id'] == row.get('id') and p['riot_id'] != row.get('riot_id') for p in profiles) for row in rows) else None
        return result

    def reconcile_accounts(self, merge_history):
        """Commit normalization only after history is recoverable under surviving IDs."""
        if not self._store or not self._account_migration: return
        raw, aliases, result = self._account_migration
        backup = 'riot-profiles.json.pre-normalization-' + str(time.time_ns()) + '.bak'
        if not self._store.write(backup, raw): raise OSError('Não foi possível preservar o cadastro antes da normalização.')
        if aliases: merge_history(aliases)
        if not self._store.write('riot-profiles.json', result): raise OSError('Não foi possível salvar o cadastro normalizado.')
        self._account_migration = None

    @staticmethod
    def _validate_account(riot_id, region):
        if not isinstance(riot_id, str) or len(riot_id) > 128 or riot_id.count('#') != 1:
            raise ValueError('Informe o Riot ID no formato Nome#TAG.')
        if any(not c.isprintable() for c in riot_id): raise ValueError('Informe um Riot ID válido.')
        name, tag = (part.strip() for part in riot_id.split('#'))
        riot_id = f'{name}#{tag}'
        if not name or not tag or len(name) > 48 or len(tag) > 16 or any(not c.isprintable() or c in '\r\n' for c in riot_id):
            raise ValueError('Informe um Riot ID válido.')
        if not isinstance(region, str) or region not in {'BR1', 'NA1', 'EUW1', 'EUN1', 'LA1', 'LA2', 'KR', 'JP1', 'OC1', 'TR1', 'RU', 'PH2', 'SG2', 'TH2', 'TW2', 'VN2'}:
            raise ValueError('Escolha uma região válida.')
        return riot_id, region

    def accounts(self):
        return copy.deepcopy(self._accounts)

    def account_action(self, action, data, trusted_puuid=None):
        current = self._accounts
        updated = copy.deepcopy(current)
        profiles = updated['profiles']
        identifier = data.get('id')
        if action in {'create', 'edit'}:
            riot_id, region = self._validate_account(data.get('riot_id'), data.get('region'))
            if any(p['id'] != identifier and (p['riot_id'].casefold(), p['region']) == (riot_id.casefold(), region) for p in profiles):
                raise ValueError('Esta conta já está cadastrada nessa região.')
            if trusted_puuid and any(p['id'] != identifier and p['puuid'] == trusted_puuid for p in profiles):
                raise ValueError('Esta conta do cliente já está cadastrada.')
            if action == 'create':
                if identifier is not None: raise ValueError('Identificador não permitido ao criar perfil.')
                identifier = uuid.uuid4().hex
                profiles.append({'id': identifier, 'riot_id': riot_id, 'region': region, 'puuid': trusted_puuid})
                if not updated['main_id']: updated['main_id'] = identifier
                if not updated['selected_id']: updated['selected_id'] = identifier
            else:
                row = next((p for p in profiles if p['id'] == identifier), None)
                if row is None: raise ValueError('Perfil não encontrado.')
                changed_identity = row['riot_id'].casefold() != riot_id.casefold() or row['region'] != region
                row.update(riot_id=riot_id, region=region)
                if trusted_puuid: row['puuid'] = trusted_puuid
                elif changed_identity: row['puuid'] = None
        elif action == 'auto_sync':
            if type(data.get('enabled')) is not bool: raise ValueError('Escolha se a sincronização automática ficará ativa.')
            updated['auto_sync'] = data['enabled']
        elif action in {'select', 'main', 'remove', 'activate'}:
            if not isinstance(identifier, str) or not any(p['id'] == identifier for p in profiles): raise ValueError('Perfil não encontrado.')
            if action == 'activate':
                if updated['selected_id'] == identifier and updated['main_id'] == identifier: return self.accounts()
                updated['selected_id'] = updated['main_id'] = identifier
            elif action == 'select': updated['selected_id'] = identifier
            elif action == 'main': updated['main_id'] = identifier
            else:
                profiles[:] = [p for p in profiles if p['id'] != identifier]
                if updated['main_id'] == identifier: updated['main_id'] = profiles[0]['id'] if profiles else None
                if updated['selected_id'] == identifier: updated['selected_id'] = updated['main_id']
        else:
            raise ValueError('Ação de perfil inválida.')
        if self._store and not self._store.write('riot-profiles.json', updated):
            raise OSError('Não foi possível salvar os perfis.')
        self._accounts = updated
        return self.accounts()

    def start(self):
        with self._condition:
            if self._thread is None and not self._stop:
                self._thread = threading.Thread(target=self._run, name='player-profiles', daemon=True)
                self._thread.start()

    def close(self):
        with self._condition:
            self._stop = True
            self._clear_locked()
            self._condition.notify_all()
            thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2)

    def _clear_locked(self, state='waiting'):
        self._generation += 1
        self._session, self._roster = None, None
        self._players, self._jobs = [], []
        self._samples, self._roles = {}, []
        self._last_observed = self._updated_at = None
        self._state = state

    def clear(self):
        with self._condition:
            self._clear_locked()
            self._condition.notify_all()

    def observe(self, raw, snapshot, session_id, *, preferred_queue=QUEUE):
        roster = _roster(raw, allow_compound=True) if isinstance(snapshot, dict) and session_id else None
        with self._condition:
            if self._stop:
                return
            if roster is None:
                self._clear_locked('unavailable')
                self._condition.notify_all()
                return
            if self._roster != roster or self._session != session_id:
                self._clear_locked('loading')
                self._session, self._roster = session_id, roster
                for index, (identity, team, champion, own, champion_id) in enumerate(roster):
                    reason = _PENDING if identity else _IDENTITY
                    champion_id = champion_id or self._champions.get(champion_key(champion))
                    row = dict(team=team, champion=champion, champion_id=champion_id, self=own,
                               ranked=_ranked_unavailable(reason), recent=_recent_unavailable(reason))
                    self._players.append(row)
                    if identity is not None:
                        row['riot_id'] = '#'.join(identity)
                        self._jobs.append(dict(index=index, identity=identity, self=own, champion_id=champion_id,
                                               preferred_queue=preferred_queue,
                                               attempts=0, due=0, running=False, done=False,
                                               ranked_done=False, recent_done=False))
            self._roles = [_role(player.get('position')) if snapshot.get('map_number') == 11 else 'AUTO'
                           for player in raw['allPlayers']]
            self._last_observed = self._clock()
            self._condition.notify_all()

    def _fresh_locked(self):
        return self._last_observed is not None and 0 <= self._clock() - self._last_observed < STALE_SECONDS

    def _valid_locked(self, generation):
        if self._stop or generation != self._generation:
            return False
        if not self._fresh_locked():
            # Invalida no mesmo lock que detecta o vencimento. Uma observe
            # concorrente não pode reavivar um job já cancelado por stale.
            self._clear_locked('stale')
            self._condition.notify_all()
            return False
        return True

    def status(self, snapshot=None, allowed=True):
        with self._condition:
            if not allowed:
                self._clear_locked()
                self._condition.notify_all()
                return dict(available=False, state='waiting', message='Histórico disponível somente durante uma partida real ativa.',
                            updated_at=None, players=[])
            if self._last_observed is not None and not self._fresh_locked():
                self._clear_locked('stale')
                self._condition.notify_all()
            available = any(row['ranked']['available'] or row['recent']['available'] for row in self._players)
            pending = any(not job['done'] for job in self._jobs)
            state = self._state
            if self._players:
                complete = all(row['ranked']['available'] and row['recent']['available'] for row in self._players)
                state = 'loading' if pending else 'ready' if complete else 'partial' if available else 'unavailable'
            messages = {'waiting': 'Aguardando partida real ativa.', 'stale': 'Leitura da partida desatualizada; perfis descartados.',
                        'loading': 'Consultando perfis públicos no cliente local.', 'ready': 'Dados disponíveis no cliente local.',
                        'partial': 'Alguns dados não foram disponibilizados pelo cliente.',
                        'unavailable': 'Perfis públicos indisponíveis nesta leitura.'}
            players = copy.deepcopy(self._players)
            groups = infer_premades(players, self._samples)
            for index, player in enumerate(players):
                ranked, recent = player['ranked'], player['recent']
                if rank_tags := ranked.pop('profile_tags', []):
                    recent['profile_tags'] = rank_tags + recent.get('profile_tags', [])
                if _number(ranked['win_rate']) and ranked['losses']:
                    player['overall'] = {'rate':ranked['win_rate'], 'count':ranked['wins'] + ranked['losses'],
                                         'source':_RANKED_CATEGORY[ranked['queue']]}
                elif recent['available']:
                    player['overall'] = {'rate':recent['win_rate'], 'count':recent['games'], 'source':'recent'}
                if self._roles[index] != 'AUTO':
                    player['current_role'] = self._roles[index]
                    if recent.get('main_role') and player['current_role'] != recent['main_role']:
                        recent['tags'].append({'code':'autofill', 'tone':'caution'})
                if index in groups:
                    player['premade'] = groups[index]
            return dict(available=available, state=state, message=messages[state],
                        updated_at=self._updated_at, players=players, team_summary=_team_summaries(players))

    def _call(self, generation, callback, *args, **kwargs):
        with self._condition:
            while True:
                if not self._valid_locked(generation):
                    raise _Cancelled()
                delay = self._next_request - self._clock()
                if delay <= 0:
                    self._next_request = self._clock() + self._interval
                    break
                self._condition.wait(min(delay, .5))
        return callback(*args, **kwargs)

    def _phase(self, generation):
        if self._call(generation, self._client.player_phase) != 'InProgress':
            with self._condition:
                if generation == self._generation:
                    self._clear_locked()
            raise _Cancelled()

    def _fetch(self, generation, job, current):
        self._phase(generation)
        identity = job['identity']
        dto = self._call(generation, self._client.lookup_summoner, '#'.join(identity))
        if (not isinstance(dto, dict) or dto.get('gameName') != identity[0] or dto.get('tagLine') != identity[1]
                or not isinstance(dto.get('puuid'), str) or not _PUUID.fullmatch(dto['puuid']) or _hidden(dto)):
            reason = 'Conta pública não confirmada pelo cliente.'
            return _ranked_unavailable(reason), _recent_unavailable(reason), {}, None, False, True, True
        if not job['self'] and 'privacy' in dto and dto['privacy'] != 'PUBLIC':
            reason = 'Perfil público não autorizado pelo cliente.'
            return _ranked_unavailable(reason), _recent_unavailable(reason), {}, None, False, True, True
        puuid = dto['puuid']
        ranked, recent = current['ranked'], current['recent']
        source = getattr(self._client, 'scouting_inputs', None)
        cached = self._call(generation, source, puuid, wait=True) if callable(source) else None
        if callable(source) and cached is None:
            return ranked, recent, {}, None, True, job['ranked_done'], job['recent_done']
        level = dto.get('summonerLevel')
        if not _count(level, 10_000) and cached and isinstance(cached[2], dict) and cached[2].get('puuid') == puuid:
            level = cached[2].get('summonerLevel')
        fields = {'level':level} if _count(level, 10_000) and level > 0 else {}
        sample = None
        failed, ranked_done, recent_done = False, job['ranked_done'], job['recent_done']
        if not ranked_done:
            try:
                if cached is None:
                    self._phase(generation)
                value = cached[0] if cached else self._call(generation, self._client.ranked_stats, puuid)
                ranked = parse_ranked(value, preferred_queue=job['preferred_queue'], own=job['self'])
                ranked['profile_tags'] = _scouting_rank_tags(value)
                ranked_done = True
            except _Cancelled:
                raise
            except Exception:
                ranked, failed = _ranked_unavailable(_FAILURE), True
        if not recent_done:
            try:
                if cached is None:
                    self._phase(generation)
                value = cached[1] if cached else self._call(generation, self._client.recent_matches, puuid)
                games = _recent_games(value, puuid)
                recent = _recent_summary(games, job['champion_id'], self._wall_clock(), self._champion_names)
                sample = (puuid, games)
                recent_done = True
            except _Cancelled:
                raise
            except Exception:
                recent, failed = _recent_unavailable(_FAILURE), True
        return ranked, recent, fields, sample, failed, ranked_done, recent_done

    def _work_once(self):
        """Uma unidade do mesmo worker, também exercitada com relógios de prova."""
        with self._condition:
            if self._last_observed is not None and not self._fresh_locked():
                self._clear_locked('stale')
            if self._stop or not self._fresh_locked() or self._clock() < self._backoff_until:
                return False
            candidates = [job for job in self._jobs if not job['done'] and not job['running'] and job['due'] <= self._clock()]
            if not candidates:
                return False
            job = candidates[0]
            job['running'], job['attempts'] = True, job['attempts'] + 1
            generation = self._generation
            current = copy.deepcopy(self._players[job['index']])
        try:
            result = self._fetch(generation, job, current)
        except _Cancelled:
            return True
        except Exception:
            result = (current['ranked'] if job['ranked_done'] else _ranked_unavailable(_FAILURE),
                      current['recent'] if job['recent_done'] else _recent_unavailable(_FAILURE),
                      {}, None, True, job['ranked_done'], job['recent_done'])
        # Mesmo respostas de indisponibilidade só são publicadas após confirmar
        # a fase novamente. Erro ao confirmar conserva a fila limitada para retry.
        phase_failed = False
        try:
            self._phase(generation)
        except _Cancelled:
            return True
        except Exception:
            phase_failed = True
        with self._condition:
            if not self._valid_locked(generation):
                return True
            ranked, recent, fields, sample, failed, ranked_done, recent_done = result
            if not phase_failed:
                self._players[job['index']].update(ranked=ranked, recent=recent, **fields)
                if sample is not None:
                    self._samples[job['index']] = sample
                self._updated_at = datetime.fromtimestamp(self._wall_clock(), timezone.utc).isoformat(timespec='seconds')
            else:
                failed, ranked_done, recent_done = True, job['ranked_done'], job['recent_done']
            job.update(running=False, ranked_done=ranked_done, recent_done=recent_done)
            if failed:
                delay = BACKOFF[min(job['attempts'] - 1, len(BACKOFF) - 1)]
                self._backoff_until = self._clock() + delay
                job['due'] = self._backoff_until
            job['done'] = not failed or job['attempts'] >= MAX_ATTEMPTS
            self._condition.notify_all()
        return True

    def _run(self):
        while True:
            with self._condition:
                if self._stop:
                    return
            if not self._work_once():
                with self._condition:
                    if self._stop:
                        return
                    self._condition.wait(.5)
