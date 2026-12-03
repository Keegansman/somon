"""Resumos públicos de scouting LCU; nenhum identificador privado sai no DTO."""
import math
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import re

from riot_api import PLATFORM_ROUTE, RiotAPIError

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
    tags = []
    kda = stats.get('kda')
    if not kda or kda['count'] < 4:
        tags.append({'tone': 'yellow', 'label': 'Amostra recente curta'})
    else:
        if kda['rate'] >= 3:
            tags.append({'tone': 'green', 'label': 'KDA recente ≥ 3'})
        if kda['deaths'] >= 8:
            tags.append({'tone': 'red', 'label': 'Média recente de 8+ mortes'})
    return {'rank': rank, 'overall': stats.get('overall'), 'kda': kda,
            'main_role': roles.most_common(1)[0][0] if roles else None,
            'top_champions': [{'id': cid, 'name': names[cid], 'games': games} for cid, games in champions.most_common(3)],
            'tags': tags}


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
