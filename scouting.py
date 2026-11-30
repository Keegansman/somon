"""Resumos públicos de scouting LCU; nenhum identificador privado sai no DTO."""
import math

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
