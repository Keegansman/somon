"""Resumos de scouting e consultas temporárias de perfis por Riot ID."""
import math
from collections import Counter
from concurrent.futures import Future, ThreadPoolExecutor, TimeoutError as FutureTimeout
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
import re
from statistics import mean
import threading
import time

from local_history import canonical_game_mode, parse_page
from local_scoreboard import lcu_game_details
from match_details import DetailsExtractionError, extract_scoreboard
from riot_api import PLATFORM_ROUTE, RiotAPIError
from somon_score import match_queue, queue_matches, score_scoreboard

ROLES = {'TOP', 'JUNGLE', 'MID', 'ADC', 'SUPPORT'}
TIERS = {'IRON':'Ferro', 'BRONZE':'Bronze', 'SILVER':'Prata', 'GOLD':'Ouro',
         'PLATINUM':'Platina', 'EMERALD':'Esmeralda', 'DIAMOND':'Diamante',
         'MASTER':'Mestre', 'GRANDMASTER':'Grão-Mestre', 'CHALLENGER':'Desafiante'}


def count(value, maximum=1000000):
    return type(value) is int and 0 <= value <= maximum


def label(value, maximum=80):
    if not isinstance(value, str):
        return ''
    return ''.join(c for c in value if c.isprintable() and c not in '<>')[:maximum].strip()


def ratio(wins, losses, source=None):
    if not count(wins) or not count(losses) or not wins + losses:
        return None
    result = {'wins':wins, 'losses':losses, 'count':wins+losses, 'rate':round(100*wins/(wins+losses),2)}
    if source:
        result['source'] = source
    return result


def summarize(ranked, recent, puuid, champion_id, profile=None):
    overall = rank = None
    if isinstance(ranked, dict):
        queue_map, queues = ranked.get('queueMap'), ranked.get('queues')
        unranked = False
        for queue, source in (('RANKED_SOLO_5x5','solo'), ('RANKED_FLEX_SR','flex')):
            row = queue_map.get(queue) if isinstance(queue_map,dict) else None
            if not isinstance(row,dict) and isinstance(queues,list):
                found = [r for r in queues if isinstance(r,dict) and r.get('queueType') == queue]
                row = found[0] if len(found) == 1 else None
            if not isinstance(row,dict) or row.get('queueType',queue) != queue:
                continue
            tier, division = row.get('tier'), row.get('division')
            unranked |= tier in ('NONE','UNRANKED')
            if not isinstance(tier,str) or tier not in TIERS:
                continue
            division = division if division in ('I','II','III','IV') and tier not in ('MASTER','GRANDMASTER','CHALLENGER') else ''
            rank = {'tier':tier, 'division':division, 'label':(TIERS[tier]+' '+division).strip(), 'queue':source}
            overall = ratio(row.get('wins'),row.get('losses'),source)
            break
        if rank is None and unranked:
            rank = {'tier':'UNRANKED','division':'','label':'Sem ranque','queue':None}
    games = recent.get('games') if isinstance(recent,dict) else None
    games = games.get('games') if isinstance(games,dict) else games
    results, champion_results, kdas, seen = [], [], [], set()
    for game in games[:20] if isinstance(games,list) else []:
        if not isinstance(game,dict):
            continue
        gid = game.get('gameId')
        identities, players = game.get('participantIdentities'), game.get('participants')
        duration = game.get('gameDuration')
        if (not count(gid,2**64-1) or gid == 0 or gid in seen or not isinstance(identities,list)
                or not isinstance(players,list) or len(identities)>100 or len(players)>100
                or type(duration) in (int,float) and duration < 300):
            continue
        own = [r for r in identities if isinstance(r,dict) and isinstance(r.get('player'),dict)
               and r['player'].get('puuid') == puuid and type(r.get('participantId')) is int]
        if len(own) != 1:
            continue
        found = [r for r in players if isinstance(r,dict) and r.get('participantId') == own[0]['participantId']]
        if len(found) != 1:
            continue
        stats = found[0].get('stats')
        if (not isinstance(stats,dict) or type(stats.get('win')) is not bool
                or stats.get('gameEndedInEarlySurrender') is True):
            continue
        seen.add(gid)
        results.append(stats['win'])
        if champion_id and found[0].get('championId') == champion_id:
            champion_results.append(stats['win'])
        if all(count(stats.get(k),1000) for k in ('kills','deaths','assists')):
            kdas.append(tuple(stats[k] for k in ('kills','deaths','assists')))
    if overall is None:
        overall = ratio(sum(results),len(results)-sum(results),'recent')
    champion = ratio(sum(champion_results),len(champion_results)-sum(champion_results))
    kda = None
    if kdas:
        kills,deaths,assists = map(sum,zip(*kdas))
        kda = {'rate':round((kills+assists)/max(1,deaths),2),'count':len(kdas),
               'kills':round(kills/len(kdas),1),'deaths':round(deaths/len(kdas),1),'assists':round(assists/len(kdas),1)}
    level = profile.get('summonerLevel') if isinstance(profile,dict) and profile.get('puuid') == puuid else None
    result = {'overall':overall,'champion':champion,'rank':rank,'kda':kda,
              'level':level if count(level,10000) and level>0 else None}
    return result if any(v is not None for v in result.values()) else None


MULTI_SEARCH_REGIONS = frozenset(PLATFORM_ROUTE)
_LOBBY_SUFFIX = re.compile(r'\s+(?:entrou (?:no saguão|na sala)|joined the lobby)[.!]?$', re.I)


def _multi_search_ids(query):
    if not isinstance(query, str) or len(query) > 4000:
        raise ValueError('Cole até 4.000 caracteres do saguão.')
    players = {}
    for line in re.split(r'[,\r\n]+', query):
        line = _LOBBY_SUFFIX.sub('', line.strip())
        name, _, tag = (part.strip() for part in line.partition('#'))
        if (not 1 <= len(name) <= 48 or label(name, 48) != name
                or not re.fullmatch(r'[^\W_]{1,16}', tag)):
            continue
        riot_id = f'{name}#{tag}'
        players.setdefault(riot_id.casefold(), riot_id)
        if len(players) == 5:
            break
    if not players:
        raise ValueError('Informe Nome#TAG ou cole o chat do saguão.')
    return players.values()


def _official_recent(api, puuid, region, cancel):
    games = []
    for match_id in api.match_ids(puuid, region, count=4, cancel=cancel):
        try:
            data = api.match(match_id, region, cancel)
        except RiotAPIError:
            break
        info = data['info']
        players = info.get('participants')
        if not isinstance(players, list):
            continue
        own = next((row for row in players if isinstance(row, dict) and row.get('puuid') == puuid), None)
        if not own:
            continue
        games.append({
            'gameId': info.get('gameId'), 'gameDuration': info.get('gameDuration'),
            'participantIdentities': [{'participantId': 1, 'player': {'puuid': puuid}}],
            'participants': [{'participantId': 1, 'championId': own.get('championId'),
                              'timeline': {'position': own.get('teamPosition')}, 'stats': own}],
        })
    return {'games': games}


def _multi_search_stats(ranked, recent, puuid, names):
    stats = summarize(ranked, recent, puuid, None) or {}
    rank = stats.get('rank')
    queues = ranked.get('queueMap', {}) if isinstance(ranked, dict) else {}
    if rank and rank['queue']:
        queue = 'RANKED_SOLO_5x5' if rank['queue'] == 'solo' else 'RANKED_FLEX_SR'
        row = queues.get(queue) if isinstance(queues, dict) else None
        if not isinstance(row, dict) and isinstance(ranked.get('queues'), list):
            row = next((r for r in ranked['queues'] if isinstance(r, dict) and r.get('queueType') == queue), None)
        if isinstance(row, dict):
            lp = row.get('leaguePoints')
            rank['lp'] = lp if count(lp) else None
    champions, roles = Counter(), Counter()
    games = recent.get('games') if isinstance(recent, dict) else None
    games = games.get('games') if isinstance(games, dict) else games
    seen = set()
    for game in games[:20] if isinstance(games, list) else []:
        if not isinstance(game, dict) or not count(game.get('gameId'), 2**64 - 1) or game['gameId'] in seen:
            continue
        duration = game.get('gameDuration')
        if type(duration) in (int, float) and duration < 300:
            continue
        identities, participants = game.get('participantIdentities'), game.get('participants')
        if not isinstance(identities, list) or not isinstance(participants, list):
            continue
        ids = {r['participantId'] for r in identities if isinstance(r, dict)
               and isinstance(r.get('player'), dict) and r['player'].get('puuid') == puuid
               and type(r.get('participantId')) is int}
        own = next((row for row in participants if isinstance(row, dict)
                    and type(row.get('participantId')) is int and row['participantId'] in ids), None)
        if not own:
            continue
        match_stats = own.get('stats')
        if not isinstance(match_stats, dict) or type(match_stats.get('win')) is not bool or match_stats.get('gameEndedInEarlySurrender') is True:
            continue
        seen.add(game['gameId'])
        champion = own.get('championId')
        if type(champion) is int and champion in names:
            champions[champion] += 1
        timeline = own.get('timeline') or {}
        if not isinstance(timeline, dict):
            continue
        position = timeline.get('position') or timeline.get('lane')
        if position == 'BOTTOM' and not timeline.get('position'):
            position = {'DUO_CARRY': 'ADC', 'DUO_SUPPORT': 'SUPPORT'}.get(timeline.get('role'))
        role = {'TOP': 'Top', 'JUNGLE': 'Selva', 'MIDDLE': 'Meio', 'MID': 'Meio',
                'BOTTOM': 'Atirador', 'ADC': 'Atirador', 'UTILITY': 'Suporte', 'SUPPORT': 'Suporte'}.get(position) if isinstance(position, str) else None
        if role:
            roles[role] += 1
    kda = stats.get('kda')
    return {'rank': rank, 'overall': stats.get('overall'), 'kda': kda,
            'main_role': roles.most_common(1)[0][0] if roles else None,
            'top_champions': [{'id': cid, 'name': names[cid], 'games': games} for cid, games in champions.most_common(3)],
            'tags': _recent_tags(kda)}


def _recent_tags(kda):
    tags = []
    if not kda or kda['count'] < 4:
        tags.append({'tone': 'yellow', 'label': 'Amostra recente curta'})
    else:
        if kda['rate'] >= 3:
            tags.append({'tone': 'green', 'label': 'KDA recente ≥ 3'})
        if kda['deaths'] >= 8:
            tags.append({'tone': 'red', 'label': 'Média recente de 8+ mortes'})
    return tags


_PROFILE_ROLES = {'TOP': 'TOP', 'JUNGLE': 'JUNGLE', 'MIDDLE': 'MID', 'MID': 'MID',
                  'BOTTOM': 'ADC', 'ADC': 'ADC', 'UTILITY': 'SUPPORT', 'SUPPORT': 'SUPPORT'}
_PROFILE_ROLE_ORDER = ('TOP', 'JUNGLE', 'MID', 'ADC', 'SUPPORT')
_PROFILE_RANKS = {'solo': 'RANKED_SOLO_5x5', 'flex': 'RANKED_FLEX_SR'}


def _optional_profile_read(fetch, *args):
    from league_client import LeagueClientError

    try:
        return fetch(*args)
    except (LeagueClientError, RiotAPIError, OSError):
        return None


def _profile_rank(row, *, local=False):
    tier = row.get('tier')
    if not isinstance(tier, str) or tier not in TIERS:
        return None
    division = row.get('division')
    division = division if division in ('I', 'II', 'III', 'IV') and tier not in ('MASTER', 'GRANDMASTER', 'CHALLENGER') else ''
    wins, losses, points = row.get('wins'), row.get('losses'), row.get('lp', row.get('leaguePoints'))
    if local and losses == 0 and count(wins) and wins > 0:
        losses = None  # The client can return a placeholder zero for another player's losses.
    record = ratio(wins, losses)
    return {'tier': tier, 'division': division, 'label': (TIERS[tier] + ' ' + division).strip(),
            'lp': points if count(points) else None, 'wins': wins if count(wins) else None,
            'losses': losses if count(losses) else None, 'win_rate': record['rate'] if record else None}


def _profile_lcu_ranks(ranked):
    if not isinstance(ranked, dict):
        return {}
    mapping, rows = ranked.get('queueMap'), ranked.get('queues')
    by_queue = {row['queueType']: row for row in rows if isinstance(row, dict)
                and row.get('queueType') in _PROFILE_RANKS.values()} if isinstance(rows, list) else {}
    result = {}
    for queue in _PROFILE_RANKS.values():
        variants = [by_queue.get(queue), mapping.get(queue) if isinstance(mapping, dict) else None]
        for row in variants:
            rank = _profile_rank(row, local=True) if isinstance(row, dict) else None
            earlier = result.get(queue, {})
            if rank and sum(rank[key] is not None for key in ('wins', 'losses')) >= sum(
                    earlier.get(key) is not None for key in ('wins', 'losses')):
                result[queue] = rank
    return result


def _profile_cs(lane, jungle):
    return lane + jungle if count(lane) and count(jungle) else None


def _profile_lcu_matches(recent, puuid, region, names):
    if not isinstance(recent, dict):
        return {}
    games = recent.get('games')
    games = games.get('games') if isinstance(games, dict) else games
    if not isinstance(games, list):
        return {}
    games = [game for game in games[:20] if isinstance(game, dict) and game.get('platformId', region) == region]
    catalog = [{'id': key, 'name': name} for key, name in names.items()]
    result = {}
    for game in games:
        rows = parse_page({'games': {'games': [game]}}, puuid, 'scouting', region, catalog)
        if not rows:
            continue
        row = rows[0]
        match_id = row['match_id']
        if match_id in result:
            continue
        identities = game['participantIdentities']
        participant_id = next(identity['participantId'] for identity in identities if isinstance(identity, dict)
                              and isinstance(identity.get('player'), dict) and identity['player'].get('puuid') == puuid)
        own = next(player for player in game['participants'] if isinstance(player, dict)
                   and player.get('participantId') == participant_id)
        stats = own['stats']
        if (row['duration'] is not None and row['duration'] < 300) or stats.get('gameEndedInEarlySurrender') is True:
            continue
        timeline = own.get('timeline') or {}
        lane = (timeline.get('position') or timeline.get('lane')) if isinstance(timeline, dict) else None
        if lane == 'BOTTOM' and not timeline.get('position'):
            lane = {'DUO_CARRY': 'ADC', 'DUO_SUPPORT': 'SUPPORT'}.get(timeline.get('role'))
        row['role'] = _PROFILE_ROLES.get(lane) if row['game_mode'] == 'RIFT' and isinstance(lane, str) else None
        row['cs'] = _profile_cs(stats.get('totalMinionsKilled', stats.get('minionsKilled')), row['jungle_cs'])
        row['spells'] = [own.get(key) if count(own.get(key), 9_999_999) else None for key in ('spell1Id', 'spell2Id')]
        row['rune'] = stats['perk0'] if count(stats.get('perk0'), 9_999_999) else None
        row['patch'] = label(game.get('gameVersion'), 32) or None
        try:
            row['scoreboard'] = lcu_game_details(game, puuid, match_id, region, catalog)['scoreboard']
        except DetailsExtractionError:
            pass
        result[match_id] = {key: value for key, value in row.items() if key not in ('id', 'profile_id')}
    return result


def _profile_cloud_match(data, match_id, puuid, region, names):
    if not isinstance(data, dict) or not match_id.startswith(region + '_'):
        return None
    info = data['info']
    players = info.get('participants')
    own = [p for p in players if isinstance(p, dict) and p.get('puuid') == puuid] if isinstance(players, list) else []
    if len(own) != 1:
        return None
    player = own[0]
    duration = info.get('gameDuration')
    if type(duration) is int and duration > 86400:
        duration //= 1000
    if not count(duration, 86400) or duration < 300 or type(player.get('win')) is not bool or player.get('gameEndedInEarlySurrender') is True:
        return None
    stamp = info.get('gameCreation') or info.get('gameStartTimestamp')
    if not count(stamp, 9_999_999_999_999) or not stamp:
        return None
    created = datetime.fromtimestamp(stamp / 1000, timezone.utc).isoformat()
    queue = info.get('queueId')
    mode = canonical_game_mode(queue, info.get('gameMode'))
    role = player.get('teamPosition') or player.get('individualPosition')
    champion = player.get('championId')

    def number(field):
        value = player.get(field)
        return value if count(value, 9_999_999) else None

    row = {'match_id': match_id, 'created_at': created, 'queue_id': queue if count(queue) else None,
           'duration': duration, 'game_mode': mode, 'result': 'win' if player['win'] else 'loss',
           'champion_id': number('championId'), 'champion': names.get(champion) if type(champion) is int else None,
           'kills': number('kills'), 'deaths': number('deaths'), 'assists': number('assists'),
           'item_slots': [number(f'item{i}') for i in range(6)], 'trinket': number('item6'),
           'cs': _profile_cs(number('totalMinionsKilled'), number('neutralMinionsKilled')),
           'damage': number('totalDamageDealtToChampions'), 'gold': number('goldEarned'), 'vision': number('visionScore'),
           'spells': [number('summoner1Id'), number('summoner2Id')],
           'role': _PROFILE_ROLES.get(role) if mode == 'RIFT' and isinstance(role, str) else None,
           'patch': label(info.get('gameVersion'), 32) or None}
    row['champion'] = row['champion'] or label(player.get('championName'))
    challenges = player.get('challenges')
    kp = challenges.get('killParticipation') if isinstance(challenges, dict) else None
    if type(kp) in (float, int) and 0 <= kp <= 1:
        row['kp_pct'] = kp * 100
    perks = player.get('perks')
    styles = perks.get('styles') if isinstance(perks, dict) else None
    if isinstance(styles, list):
        for style in styles:
            if not isinstance(style, dict) or style.get('description') != 'primaryStyle':
                continue
            selections = style.get('selections')
            rune = selections[0].get('perk') if isinstance(selections, list) and selections and isinstance(selections[0], dict) else None
            if count(rune, 9_999_999):
                row['rune'] = rune
            break
    try:
        row['scoreboard'] = extract_scoreboard(data, puuid, match_id)
    except DetailsExtractionError:
        pass
    return row


def _profile_match_metrics(row):
    board = row.get('scoreboard', {})
    players = board.get('participants', [])
    ratings = score_scoreboard(board, row['duration'], game_mode=row.get('game_mode'), queue_id=row.get('queue_id'))
    for player, rating in zip(players, ratings):
        player.update(rating)
    own = next((player for player in players if player.get('selected')), {})
    if 'somon_score' in own:
        row.update({key: own[key] for key in ('somon_score', 'rank', 'badge')})
    if count(own.get('damage'), 100_000_000):
        row['damage'] = own['damage']
    cs = _profile_cs(own.get('lane_cs'), own.get('jungle_cs'))
    if cs is not None:
        row['cs'] = cs
    allies = [player for player in players if player.get('team') == own.get('team')]
    if len(allies) == 5 and all(count(player.get('kills')) for player in allies) and count(own.get('assists')):
        kills = sum(player['kills'] for player in allies)
        takedowns = own['kills'] + own['assists']
        if 0 < kills and takedowns <= kills:
            row['team_kills'] = kills
            row['kp_pct'] = takedowns * 100 / kills
    if row.get('cs') is not None and row['duration']:
        row['cs_per_min'] = row['cs'] * 60 / row['duration']


def _profile_summary(matches):
    def kda(rows):
        observed = [tuple(row[key] for key in ('kills', 'deaths', 'assists')) for row in rows
                    if all(count(row.get(key), 1000) for key in ('kills', 'deaths', 'assists'))]
        if not observed:
            return None
        kills, deaths, assists = map(sum, zip(*observed))
        size = len(observed)
        return {'count': size, 'kills': round(kills / size, 1), 'deaths': round(deaths / size, 1),
                'assists': round(assists / size, 1), 'rate': round((kills + assists) / max(1, deaths), 2)}

    def result(rows):
        wins = sum(row['result'] == 'win' for row in rows)
        record = ratio(wins, len(rows) - wins)
        return {'games': len(rows), 'wins': wins, 'losses': len(rows) - wins,
                'win_rate': record['rate'] if record else None, 'avg_kda': kda(rows)}

    recent = result(matches)
    champions, roles = {}, Counter()
    for row in matches:
        if row.get('champion_id') and row.get('champion'):
            champions.setdefault(row['champion_id'], []).append(row)
        if row.get('role') in _PROFILE_ROLE_ORDER:
            roles[row['role']] += 1
    top = sorted(champions.items(), key=lambda item: -len(item[1]))[:5]
    role_sample = sum(roles.values())
    distribution = [{'role': role, 'games': roles[role],
                     'percent': round(100 * roles[role] / role_sample, 1) if role_sample else None}
                    for role in _PROFILE_ROLE_ORDER]
    durations = [row['duration'] for row in matches if count(row.get('duration'), 86400) and row['duration'] > 0]

    def average(key, digits):
        values = [row[key] for row in matches if row.get(key) is not None]
        return round(mean(values), digits) if values else None

    return {**recent, 'top_champions': [{'id': cid, 'name': games[0]['champion'], **result(games)} for cid, games in top],
            'main_role': roles.most_common(1)[0][0] if roles else None, 'tags': _recent_tags(recent['avg_kda']),
            'role_sample': role_sample, 'role_distribution': distribution,
            'avg_duration_seconds': round(mean(durations)) if durations else None,
            'avg_cs_per_min': average('cs_per_min', 1), 'avg_kp_pct': average('kp_pct', 1),
            'avg_damage': average('damage', 0), 'avg_somon_score': average('somon_score', 1)}


def _profile_teammates(matches, riot_id):
    teammates = {}
    for row in matches:
        players = row.get('scoreboard', {}).get('participants', [])
        own = next((player for player in players if player.get('selected')), None)
        if own is None:
            continue
        seen = {riot_id.casefold()}
        for player in players:
            if player.get('selected') or player.get('team') != own['team']:
                continue
            name = label(player.get('name'), 65)
            game_name, _, tag = name.partition('#')
            game_name, tag = game_name.strip(), tag.strip()
            if not 1 <= len(game_name) <= 48 or not re.fullmatch(r'[^\W_]{1,16}', tag):
                continue
            name = f'{game_name}#{tag}'
            key = name.casefold()
            if key in seen:
                continue
            seen.add(key)
            record = teammates.setdefault(key, {'riot_id': name, 'games': 0, 'wins': 0, 'losses': 0})
            record['games'] += 1
            record['wins' if row['result'] == 'win' else 'losses'] += 1
    return sorted((row for row in teammates.values() if row['games'] >= 2), key=lambda row: -row['games'])[:5]


@dataclass
class _ProfileWindow:
    puuid: str | None = None
    end_time: int = field(default_factory=lambda: int(time.time()) + 1)
    ids: list = field(default_factory=list)
    read: set = field(default_factory=set)
    exhausted: bool = False
    mastery: Future | None = None


def _profile_sample(result, count, window):
    if result['state'] != 'ready':
        return result
    profile = result['profile']
    recent = profile['matches'][:count]
    by_queue = {}
    for queue in ('all', 'solo', 'flex', 'normal', 'aram'):
        rows = [row for row in recent if queue_matches(match_queue(row.get('queue_id'), row.get('game_mode')), queue)]
        by_queue[queue] = {**_profile_summary(rows), 'teammates': _profile_teammates(rows, profile['riot_id'])}
    mastery = window.mastery
    pending = mastery is not None and not mastery.done()
    rows = mastery.result() if mastery and not pending and not mastery.cancelled() else []
    return {'state': 'ready', 'profile': {**profile, 'matches': recent, 'sample_count': count,
            'summary': _profile_summary(recent), 'summary_by_queue': by_queue,
            'teammates': _profile_teammates(recent, profile['riot_id']),
            'masteries': rows, 'masteries_pending': pending}}


class SummonerProfileCache:
    """Transient lookups for explicitly searched Riot IDs, with no history store."""
    def __init__(self, client, api, names, avatar, cancel):
        self.client, self.api, self.names, self.avatar, self.cancel = client, api, names, avatar, cancel
        self.lock = threading.Lock()
        self.cloud_lock = threading.Lock()
        self.next_cloud_request = 0
        self.cache, self.jobs = {}, {}
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix='summoner-profile')
        self.mastery_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix='summoner-mastery')
        self.mastery_slots = threading.BoundedSemaphore(4)

    def get(self, riot_id, region, refresh=False, count=20):
        if type(count) is not int or count not in (20, 40, 60):
            raise ValueError('Escolha uma amostra de 20, 40 ou 60 partidas.')
        if region not in MULTI_SEARCH_REGIONS or not isinstance(riot_id, str) or riot_id.count('#') != 1:
            raise ValueError('Informe Nome#TAG e uma região válida.')
        name, tag = (part.strip() for part in riot_id.split('#'))
        if not name or label(name, 48) != name or not re.fullmatch(r'[^\W_]{1,16}', tag):
            raise ValueError('Informe um Riot ID válido no formato Nome#TAG.')
        riot_id = f'{name}#{tag}'
        key = region, riot_id.casefold()
        with self.lock:
            now = time.monotonic()
            self.cache = {cached_key: entry for cached_key, entry in self.cache.items() if entry[0] > now}
            cached = self.cache.get(key)
            running = self.jobs.get(key)
            if not refresh and cached and count <= cached[1] and not (running and running[0] <= count):
                return _profile_sample(cached[2], count, cached[3])
            if running:
                target, job = running
                if target < count:
                    return {'state': 'loading'}
            else:
                if len(self.jobs) >= 4 or self.cancel.is_set():
                    return {'state': 'error', 'error': 'Há consultas em andamento. Tente atualizar daqui a pouco.'}
                previous = cached if not refresh and cached and cached[2]['state'] == 'ready' else None
                job = self.pool.submit(self._load, key, riot_id, region, count, previous)
                self.jobs[key] = count, job
        try:
            result, window = job.result(timeout=0.5)
            return _profile_sample(result, count, window)
        except FutureTimeout:
            return {'state': 'loading'}

    def _load(self, key, riot_id, region, count, previous):
        result = {'state': 'error', 'error': 'O perfil está indisponível no momento.'}
        window = _ProfileWindow()
        try:
            if previous:
                old_window = previous[3]
                window = replace(old_window, ids=old_window.ids.copy(), read=old_window.read.copy())
                result = self._expand(previous[2], window, count)
            else:
                result = self._collect(riot_id, region, count, window)
            return result, window
        except (KeyError, TypeError, ValueError, OSError, OverflowError):
            if previous:
                result = {'state': 'ready', 'profile': {**previous[2]['profile'], 'partial': True}}
                window = previous[3]
            return result, window
        finally:
            with self.lock:
                if key not in self.cache and len(self.cache) >= 48:
                    self.cache.pop(next(iter(self.cache)))
                now = time.monotonic()
                expiry = max(previous[0], now + 25) if previous else now + (300 if result['state'] == 'ready' else 20)
                self.cache[key] = (expiry, count, result, window)
                self.jobs.pop(key, None)

    def _collect(self, riot_id, region, limit, window):
        local = info = None
        if not self.cancel.is_set() and _optional_profile_read(self.client.current_region) == region:
            local = _optional_profile_read(self.client.lookup_summoner, riot_id)
        puuid = local.get('puuid') if isinstance(local, dict) else None
        if not isinstance(puuid, str) or not re.fullmatch(r'[A-Za-z0-9_-]{20,128}', puuid):
            local, puuid = None, None
        if local:
            name = local.get('gameName') or local.get('riotIdGameName')
            tag = local.get('tagLine') or local.get('riotIdTagLine')
            if isinstance(name, str) and isinstance(tag, str) and f'{name}#{tag}'.casefold() != riot_id.casefold():
                local, puuid = None, None
        icon_id = local.get('profileIconId') if local else None
        level = local.get('summonerLevel') if local else None
        matches, ranks = {}, {}
        rank_known = history_known = False
        if local:
            with ThreadPoolExecutor(max_workers=2) as pool:
                local_rank = pool.submit(_optional_profile_read, self.client.ranked_stats, puuid)
                local_history = pool.submit(_optional_profile_read, self.client.recent_matches, puuid)
                rank_data, history_data = local_rank.result(), local_history.result()
            ranks = _profile_lcu_ranks(rank_data)
            rank_known = isinstance(rank_data, dict) and (isinstance(rank_data.get('queueMap'), dict) or
                                                          isinstance(rank_data.get('queues'), list))
            history_known = isinstance(history_data, dict) and isinstance(history_data.get('games'), (dict, list))
            matches = _profile_lcu_matches(history_data, puuid, region, self.names)
        local_puuid = puuid
        partial = False
        need_history = len(matches) < limit or any('scoreboard' not in row for row in matches.values())
        need_info = not count(icon_id, 9_999_999) or not count(level) or not level
        need_rank = len(ranks) < len(_PROFILE_RANKS) or any(rank['win_rate'] is None for rank in ranks.values())
        configured = self.api.status()['configured'] and not self.cancel.is_set()
        if configured and (need_info or need_rank or need_history):
            try:
                cloud = self.api.account_by_riot_id(riot_id, region, self.cancel)
            except RiotAPIError as error:
                if not puuid:
                    message = 'Invocador não encontrado. Confira o Riot ID e a região.' if error.http_status == 404 else 'A Riot não pôde consultar este invocador agora. Tente atualizar.'
                    return {'state': 'error', 'error': message}
                partial = True
            else:
                # Both sources resolve the requested Riot ID independently. Use each source's PUUID in its own API.
                puuid = window.puuid = cloud['puuid']
                with ThreadPoolExecutor(max_workers=2) as pool:
                    pending_info = pool.submit(_optional_profile_read, self.api.summoner_by_puuid, puuid, region, self.cancel) if need_info else None
                    pending_rank = pool.submit(_optional_profile_read, self.api.league_entries, puuid, region, self.cancel) if need_rank else None
                    info = pending_info.result() if pending_info else None
                    official_ranks = pending_rank.result() if pending_rank else None
                if info:
                    icon_id, level = info.get('profile_icon_id'), info.get('summoner_level') or level
                if official_ranks is not None:
                    for queue, row in official_ranks.items():
                        rank = _profile_rank(row)
                        if rank:
                            ranks[queue] = rank
                    rank_known = True
                window.mastery = self._start_mastery(riot_id, region, window.puuid)
                if need_history:
                    known, partial = self._cloud_history(window, region, limit, matches)
                    history_known |= known
                partial |= bool(need_info and not local and info is None)
        elif configured and puuid:
            window.mastery = self._start_mastery(riot_id, region)
        if not puuid:
            return {'state': 'error', 'error': 'Abra o cliente do LoL na região escolhida ou confira a conexão Riot em Configurações.'}
        if not local and info is None and not matches and not any(ranks.values()):
            return {'state': 'error', 'error': 'O perfil não pôde ser confirmado nessa região. Confira a região ou tente atualizar.'}
        recent = sorted(matches.values(), key=lambda row: row['created_at'], reverse=True)
        if local_puuid and not self.cancel.is_set():
            self._local_scoreboards(recent[:20], local_puuid, region)
        for row in recent:
            _profile_match_metrics(row)
        icon_id = icon_id if count(icon_id, 9_999_999) else None
        levels = level if count(level) and level else None
        return {'state': 'ready', 'profile': {
            'riot_id': riot_id, 'region': region, 'puuid': puuid, 'profile_icon_id': icon_id,
            'summoner_level': levels, 'profile_icon': self.avatar(icon_id) if icon_id is not None and not self.cancel.is_set() else None,
            'ranks': {role: ranks.get(queue) for role, queue in _PROFILE_RANKS.items()}, 'rank_available': rank_known,
            'matches': recent, 'partial': partial or not rank_known or not history_known or
                (limit > 20 and len(recent) < limit and not window.exhausted),
        }}

    def _expand(self, result, window, limit):
        profile = result['profile']
        matches = {row['match_id']: row for row in profile['matches']}
        cached_ids = set(matches)
        if self.api.status()['configured'] and not window.puuid and not self.cancel.is_set():
            account = _optional_profile_read(self.api.account_by_riot_id, profile['riot_id'], profile['region'], self.cancel)
            if account:
                window.puuid = account['puuid']
        incomplete = not window.puuid
        if window.puuid:
            _, incomplete = self._cloud_history(window, profile['region'], limit, matches, reuse_existing=True)
        recent = sorted(matches.values(), key=lambda row: row['created_at'], reverse=True)
        for row in recent:
            if row['match_id'] not in cached_ids:
                _profile_match_metrics(row)
        return {'state': 'ready', 'profile': {**profile, 'matches': recent, 'puuid': window.puuid or profile['puuid'],
                'partial': profile['partial'] or incomplete}}

    def _start_mastery(self, riot_id, region, puuid=None):
        if self.cancel.is_set() or not self.mastery_slots.acquire(blocking=False):
            return None
        try:
            job = self.mastery_pool.submit(self._mastery, riot_id, region, puuid)
        except RuntimeError:
            self.mastery_slots.release()
            return None
        job.add_done_callback(lambda _: self.mastery_slots.release())
        return job

    def _mastery(self, riot_id, region, puuid):
        try:
            if not puuid:
                account = self.api.account_by_riot_id(riot_id, region, self.cancel)
                puuid = account['puuid']
            entries = self.api.champion_mastery(puuid, region, self.cancel, all_champions=True)
            return [{'champion_id': row['champion_id'], 'champion_name': self.names.get(row['champion_id']) or
                     f"Campeão {row['champion_id']}", 'level': row['level'], 'points': row['points']}
                    for row in entries[:5]]
        except (RiotAPIError, OSError, KeyError, TypeError, ValueError):
            return []

    def _riot_history_read(self, fetch, *args, **kwargs):
        for attempt in range(2):
            with self.cloud_lock:
                if self.cancel.wait(max(0, self.next_cloud_request - time.monotonic())):
                    raise RiotAPIError('cancelled', 'Consulta cancelada.')
                self.next_cloud_request = time.monotonic() + 0.125
            try:
                return fetch(*args, **kwargs)
            except RiotAPIError as error:
                delay = error.retry_after or 0
                if error.category != 'rate_limit' or attempt or not 0 < delay <= 3 or self.cancel.wait(delay + 0.05):
                    raise

    def _cloud_history(self, window, region, limit, matches, *, reuse_existing=False):
        incomplete = False
        remaining = limit - len(window.ids)
        if remaining > 0 and not window.exhausted:
            try:
                ids = self._riot_history_read(self.api.match_ids, window.puuid, region, len(window.ids), remaining,
                                              self.cancel, end_time=window.end_time)
            except (RiotAPIError, OSError):
                incomplete = True
            else:
                window.ids.extend(ids)
                window.exhausted = len(ids) < remaining
        missing = list(dict.fromkeys(mid for mid in window.ids[:limit] if mid.startswith(region + '_')
                      and mid not in window.read and not (mid in matches and
                      (reuse_existing or 'scoreboard' in matches[mid]))))

        def load(match_id):
            try:
                data = self._riot_history_read(self.api.match, match_id, region, self.cancel)
            except RiotAPIError as error:
                return match_id, None, error.http_status == 404
            except OSError:
                return match_id, None, False
            return match_id, _profile_cloud_match(data, match_id, window.puuid, region, self.names), True

        if missing:
            with ThreadPoolExecutor(max_workers=4) as pool:
                for start in range(0, len(missing), 8):
                    replies = list(pool.map(load, missing[start:start + 8]))
                    for match_id, row, finished in replies:
                        if finished:
                            window.read.add(match_id)
                        if row:
                            matches[match_id] = row
                    incomplete |= any(not finished for _, _, finished in replies)
                    if not any(finished for _, _, finished in replies):
                        break
        return bool(window.ids) or window.exhausted, incomplete

    def _local_scoreboards(self, recent, puuid, region):
        pending = [row for row in recent if 'scoreboard' not in row]
        if not pending:
            return
        catalog = [{'id': key, 'name': value} for key, value in self.names.items()]

        def load(row):
            if self.cancel.is_set():
                return
            match_id = row['match_id']
            game = _optional_profile_read(self.client.match_history_game, int(match_id.split('_')[1]))
            try:
                row['scoreboard'] = lcu_game_details(game, puuid, match_id, region, catalog)['scoreboard']
            except DetailsExtractionError:
                pass

        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(load, pending))

    def close(self):
        self.pool.shutdown(wait=False, cancel_futures=True)
        self.mastery_pool.shutdown(wait=False, cancel_futures=True)


def multi_search(query, region, client, api, names, cancel=None):
    from league_client import LeagueClientError

    if not isinstance(region, str) or region not in MULTI_SEARCH_REGIONS:
        raise ValueError('Escolha uma região válida.')
    players = _multi_search_ids(query)
    try:
        client_region = client.current_region()
    except (LeagueClientError, OSError):
        client_region = None
    configured = api.status()['configured']
    if client_region != region and not configured:
        raise ValueError('Abra o cliente do LoL na região escolhida ou configure a chave Riot API em Configurações.')

    def optional(fetch, *args, **kwargs):
        try:
            return fetch(*args, **kwargs)
        except (LeagueClientError, RiotAPIError, OSError):
            return None

    def search(riot_id):
        result = {'riot_id': riot_id, 'region': region, 'found': False}
        if client_region == region:
            profile = optional(client.lookup_summoner, riot_id)
            puuid = profile.get('puuid') if isinstance(profile, dict) else None
            if isinstance(puuid, str) and re.fullmatch(r'[A-Za-z0-9_-]{20,128}', puuid):
                ranked = optional(client.ranked_stats, puuid)
                recent = optional(client.recent_matches, puuid)
                return {**result, 'found': True, **_multi_search_stats(ranked, recent, puuid, names)}
        if configured:
            try:
                puuid = api.account_by_riot_id(riot_id, region, cancel)['puuid']
            except RiotAPIError as exc:
                error = 'Invocador não encontrado.' if exc.http_status == 404 else 'Não foi possível consultar a Riot API agora.'
                return {**result, 'error': error}
            entries = optional(api.league_entries, puuid, region, cancel) or {}
            ranked = {'queueMap': {queue: {**row, 'leaguePoints': row['lp']} for queue, row in entries.items()}}
            recent = optional(_official_recent, api, puuid, region, cancel)
            return {**result, 'found': True, **_multi_search_stats(ranked, recent, puuid, names)}
        return {**result, 'error': 'O cliente não confirmou esse Riot ID.'}

    with ThreadPoolExecutor(max_workers=3) as pool:
        return list(pool.map(search, players))


def public_stats(value):
    """Whitelist mesmo depois do resumo: o polling nunca retransmite respostas LCU."""
    if not isinstance(value,dict):
        return None
    result = {}
    for key in ('overall','champion'):
        row = value.get(key)
        clean = ratio(row.get('wins'),row.get('losses')) if isinstance(row,dict) else None
        if clean and key == 'overall' and row.get('source') in ('solo','flex','recent'):
            clean['source'] = row['source']
        result[key] = clean
    rank = value.get('rank')
    result['rank'] = None
    if isinstance(rank,dict) and isinstance(rank.get('tier'),str) and rank['tier'] in {*TIERS,'UNRANKED'}:
        tier = rank['tier']
        division = rank.get('division') if rank.get('division') in ('I','II','III','IV') and tier not in ('MASTER','GRANDMASTER','CHALLENGER') else ''
        result['rank'] = {'tier':tier,'division':division,'label':(TIERS.get(tier,'Sem ranque')+' '+division).strip(),
                          'queue':rank.get('queue') if rank.get('queue') in ('solo','flex') else None}
    kda = value.get('kda')
    result['kda'] = None
    if isinstance(kda,dict) and count(kda.get('count'),20) and kda['count']>0 and all(
            type(kda.get(k)) in (int,float) and math.isfinite(kda[k]) and 0<=kda[k]<=20000 for k in ('rate','kills','deaths','assists')):
        result['kda'] = {k:kda[k] for k in ('rate','count','kills','deaths','assists')}
    level = value.get('level')
    result['level'] = level if count(level,10000) and level>0 else None
    return result if any(v is not None for v in result.values()) else None


def public_slot(slot, *, allies=False, scouting=False):
    if not isinstance(slot,dict):
        slot = {}
    cid = slot.get('champion_id')
    result = {'champion_id':cid if type(cid) is int and 0<cid<=100000 else 0,'self':slot.get('self') is True and (allies or scouting)}
    if isinstance(slot.get('role'),str) and slot['role'] in ROLES:
        result['role'] = slot['role']
    if type(slot.get('confirmed')) is bool:
        result['confirmed'] = slot['confirmed']
    if slot.get('identity_visible') is True and (allies or scouting):
        result['identity_visible'] = True
        name = label(slot.get('riot_id'))
        if name:
            result['riot_id'] = name
        field = 'stats' if scouting else 'ally_stats'
        stats = public_stats(slot.get(field))
        if stats:
            result[field] = stats
        level = slot.get('level')
        if scouting and count(level,10000) and level>0:
            result['level'] = level
    return result
