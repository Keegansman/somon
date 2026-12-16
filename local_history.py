"""Normalização conservadora e filtros do histórico local do cliente LoL."""
from collections import Counter
from datetime import datetime, timezone, timedelta

V5_QUEUE_ID = 710
RANKED_QUEUE_CATEGORIES = {420: 'solo', 440: 'flex', V5_QUEUE_ID: 'v5'}
RANKED_QUEUE_TYPES = {'solo': 'RANKED_SOLO_5x5', 'flex': 'RANKED_FLEX_SR', 'v5': 'RANKED_PREMADE_5x5'}
RANKED_SESSION_QUEUES = {
    420: ('ranked_solo_duo', 'Ranqueada Solo/Duo'),
    440: ('ranked_flex', 'Ranqueada Flex'),
    V5_QUEUE_ID: ('ranked_v5', 'Ranqueada V5'),
}
NORMAL_RIFT_QUEUE_IDS = (400, 430, 490)
RIFT_QUEUE_IDS = (*RANKED_QUEUE_CATEGORIES, *NORMAL_RIFT_QUEUE_IDS)
RIFT_QUEUE_CATEGORIES = (*RANKED_QUEUE_TYPES, 'normal')
QUEUE_FILTERS = ('all', *RIFT_QUEUE_CATEGORIES, 'aram', 'other')

# Datas oficiais de temporadas ranqueadas; os dias de transição ficam desconhecidos.
# Fontes: 25.S1.1, 25.09, 25.16, 26.1, 26.9 e 26.14, notas da Riot.
BR_SEASONS = (
    ('2025.1', '2025-01-10', '2025-04-29'),
    ('2025.2', '2025-05-01', '2025-08-26'),
    ('2025.3', '2025-08-28', '2026-01-08'),
    ('2026.1', '2026-01-09', '2026-04-28'),
    ('2026.2', '2026-04-30', '2026-07-28'),
    ('2026.3', '2026-07-30', '2026-11-06'),
)


def season_for(created_at, region):
    if region != 'BR1' or not isinstance(created_at, str): return None
    try:
        stamp = datetime.fromisoformat(created_at.replace('Z', '+00:00'))
        if stamp.tzinfo is None: return None
        day = stamp.astimezone(timezone(timedelta(hours=-3))).date().isoformat()
    except (ValueError, OverflowError): return None
    return next((name for name, start, end in BR_SEASONS if start <= day < end), None)


def canonical_game_mode(queue, mode=None):
    if queue in RIFT_QUEUE_IDS: return 'RIFT'
    if queue in (450,2400) or mode in ('ARAM','KIWI'): return 'ARAM'
    return 'RIFT' if mode=='RIFT' else 'OTHER'


def parse_page(payload, puuid, profile_id, region, catalog):
    games = payload.get('games') if isinstance(payload, dict) else None
    games = games.get('games') if isinstance(games, dict) else None
    if not isinstance(games, list) or len(games) > 20: raise ValueError('Página inválida.')
    names = {row['id']: row['name'] for row in catalog if isinstance(row, dict) and type(row.get('id')) is int and isinstance(row.get('name'), str)}
    rows, seen = [], set()
    for game in games:
        if not isinstance(game, dict): continue
        gid, created = game.get('gameId'), game.get('gameCreation')
        if type(gid) is not int or not 0 < gid < 2**63 or type(created) is not int or not 0 < created < 2**63: continue
        identities, participants = game.get('participantIdentities'), game.get('participants')
        if not isinstance(identities, list) or not isinstance(participants, list) or len(identities) > 100 or len(participants) > 100: continue
        own = [p for p in identities if isinstance(p, dict) and isinstance(p.get('player'), dict) and p['player'].get('puuid') == puuid]
        if len(own) != 1 or type(own[0].get('participantId')) is not int: continue
        matched = [p for p in participants if isinstance(p, dict) and type(p.get('participantId')) is int and p['participantId'] == own[0]['participantId']]
        if len(matched) != 1 or not isinstance(matched[0].get('stats'), dict): continue
        player = matched[0]; stats = player['stats']; win = stats.get('win')
        if type(win) is not bool: continue
        try: date = datetime.fromtimestamp(created / 1000, timezone.utc).isoformat()
        except (ValueError, OverflowError, OSError): continue
        match_id = region + '_' + str(gid)
        if match_id in seen: continue
        seen.add(match_id)
        queue = game.get('queueId'); queue = queue if type(queue) is int and queue >= 0 else None
        champion = player.get('championId'); champion = champion if type(champion) is int and champion > 0 else None
        duration = game.get('gameDuration'); duration = duration if type(duration) is int and 0 < duration <= 86400 else None
        def count(key):
            value = stats.get(key)
            return value if type(value) is int and 0 <= value <= 10000 else None
        def detail(key, maximum):
            value = stats.get(key)
            return value if type(value) is int and 0 <= value <= maximum else None
        slots = [detail('item'+str(i), 9999999) for i in range(6)]
        rows.append({'id':'lcu:'+profile_id+':'+match_id, 'profile_id':profile_id, 'match_id':match_id,
                     'source':'lcu', 'completeness':'available', 'game_mode':canonical_game_mode(queue,game.get('gameMode')),
                     'queue_id':queue,'created_at':date,'duration':duration,'champion':names.get(champion),
                     'champion_id':champion,'role':None,'kills':count('kills'),'deaths':count('deaths'),
                     'assists':count('assists'),'result':'win' if win else 'loss','completed':True,'patch':None,
                     'item_slots': slots if any(item is not None for item in slots) else None,
                     'trinket':detail('item6',9999999), 'damage':detail('totalDamageDealtToChampions',100000000),
                     'gold':detail('goldEarned',100000000), 'lane_cs':detail('totalMinionsKilled',100000000),
                     'jungle_cs':detail('neutralMinionsKilled',100000000), 'vision':detail('visionScore',100000000)})
    return rows


def filter_history(rows, region, limit='20', year='', season='', mode='all', champion=''):
    if limit not in ('20', '100', 'all') or mode not in ('all', 'RIFT', 'ARAM', 'OTHER'): raise ValueError('Filtro inválido.')
    selected = []
    for row in rows:
        if not isinstance(row, dict): continue
        date = row.get('created_at'); date = date if isinstance(date, str) else ''
        actual_season = season_for(date, region)
        if year and not date.startswith(year + '-'): continue
        if season and (actual_season or 'unknown') != season: continue
        actual_mode=canonical_game_mode(row.get('queue_id'),row.get('game_mode'))
        if mode != 'all' and actual_mode != mode: continue
        if champion and row.get('champion') != champion: continue
        selected.append({**row,'game_mode':actual_mode} if actual_mode!=row.get('game_mode') else row)
    selected.sort(key=lambda row: str(row.get('created_at') or ''), reverse=True)
    if limit != 'all': selected = selected[:int(limit)]
    known = [r for r in selected if r.get('result') in ('win','loss')]
    wins = sum(r['result'] == 'win' for r in known)
    valid = [r for r in selected if all(type(r.get(k)) is int and 0 <= r[k] <= 10000 for k in ('kills','deaths','assists'))]
    deaths = sum(r['deaths'] for r in valid)
    champions = Counter(r['champion'] for r in selected if isinstance(r.get('champion'), str) and r['champion'])
    return {'matches': selected, 'count': len(selected), 'wins': wins, 'losses': len(known)-wins,
            'win_rate': 100*wins/len(known) if known else None,
            'kda': sum(r['kills']+r['assists'] for r in valid)/deaths if deaths else None,
            'kda_matches': len(valid), 'champions': champions.most_common(5)}
