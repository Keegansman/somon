"""Project completed matches into the closed, anonymous Coach AI contract."""

import json

from somon_score import match_queue, score_match


ROLE = {'TOP': 'top', 'JUNGLE': 'jungle', 'MID': 'mid', 'MIDDLE': 'mid', 'ADC': 'adc', 'BOTTOM': 'adc',
        'SUPPORT': 'support', 'UTILITY': 'support'}
SUPPORT_ITEMS = {3865, 3866, 3867, 3869, 3870, 3871, 3876, 3877}
COMPARE = ('gold', 'cs', 'damage', 'vision', 'deaths', 'somon_score', 'assists', 'kp_pct')
TIMELINE_FIELDS = {'gold': 'own_gold', 'rival_gold': 'rival_gold', 'cs': 'own_cs', 'rival_cs': 'rival_cs',
                   'level': 'own_level', 'rival_level': 'rival_level'}
OBJECTIVES = {'Dragão': 'dragon', 'Barão': 'baron', 'Arauto': 'herald', 'Vastilarvas': 'grubs'}


def bounded(value, maximum=1_000_000, minimum=0):
    return value if type(value) is int and minimum <= value <= maximum else None


def _inventory(player):
    return [bounded(value, minimum=1) for value in (player.get('item_slots') or [])[:6]]


def _roles(players, match, owner, lcu):
    def read(value):
        return None if lcu and value == 'BOTTOM' else ROLE.get(value)

    roles = [read(player.get('role')) or (read(match.get('role')) if player is owner else None) for player in players]
    unresolved = [index for index, role in enumerate(roles) if role is None]
    if lcu:
        support = [index for index in unresolved if SUPPORT_ITEMS.intersection(_inventory(players[index]))]
        if 'support' not in roles and len(support) == 1:
            roles[support[0]] = 'support'
        bottom = [index for index in unresolved if roles[index] is None and players[index].get('role') == 'BOTTOM']
        if len(bottom) == 1 and ('support' in roles) != ('adc' in roles):
            roles[bottom[0]] = 'adc' if 'support' in roles else 'support'
    return roles


def _stats(player, allies, duration, *, require_kda=True):
    limits = {'kills': 1000, 'deaths': 1000, 'assists': 1000, 'gold': 1_000_000, 'damage': 1_000_000,
              'damage_taken': 1_000_000, 'vision': 1_000_000, 'level': 30, 'somon_score': 100}
    stats = {key: number for key, limit in limits.items()
             if (number := bounded(player.get(key), limit, int(key == 'level'))) is not None}
    if require_kda and any(key not in stats for key in ('kills', 'deaths', 'assists')):
        raise ValueError('O placar ainda não tem abates, mortes e assistências suficientes.')
    lane, jungle = bounded(player.get('lane_cs')), bounded(player.get('jungle_cs'))
    cs = lane + jungle if lane is not None and jungle is not None else bounded(player.get('cs'))
    if bounded(cs) is not None:
        stats['cs'] = cs
        rate = round(cs * 60 / duration, 2)
        if rate <= 50:
            stats['cs_per_min'] = rate
    if 'gold' in stats and (rate := bounded(round(stats['gold'] * 60 / duration))) is not None:
        stats['gold_per_min'] = rate
    kills = [bounded(member.get('kills'), 1000) for member in allies]
    if 'kills' in stats and 'assists' in stats:
        participation = stats['kills'] + stats['assists']
        if None not in kills and (total := sum(kills)) and participation <= total:
            stats['kp_pct'] = round(participation * 100 / total, 1)
    return stats


def match_context(match, board):
    players = board.get('participants', [])
    duration = bounded(match.get('duration'), 14_400, 1)
    queue_id = match.get('queue_id')
    queue = 'aram_mayhem' if queue_id == 2400 else match_queue(queue_id, match.get('game_mode'))
    if (not duration or match.get('completed') is not True or match.get('completeness') == 'partial'
            or match.get('result') not in ('win', 'loss', 'remake') or queue == 'other' or len(players) != 10):
        raise ValueError('O Coach IA precisa de uma partida concluída de Rift ou ARAM com placar completo.')
    ratings = score_match(match, board)
    if ratings:
        players = [{**player, **rating} for player, rating in zip(players, ratings)]
    selected = [player for player in players if player.get('selected') is True]
    if len(selected) != 1 or selected[0].get('team') not in (100, 200):
        raise ValueError('Não foi possível identificar o jogador selecionado no placar.')
    player = selected[0]
    allies = [row for row in players if row.get('team') == player['team']]
    enemies = [row for row in players if row.get('team') == 300 - player['team']]
    enemy_ids = [bounded(row.get('champion_id'), 10_000, 1) for row in enemies]
    champion_id = bounded(player.get('champion_id'), 10_000, 1)
    ally_ids = [bounded(row.get('champion_id'), 10_000, 1) for row in allies]
    if len(allies) != 5 or len(enemies) != 5 or not champion_id or None in enemy_ids or None in ally_ids:
        raise ValueError('O placar não identifica todos os campeões da partida.')

    if queue.startswith('aram'):
        role, rival = 'aram', max((row for row in enemies if bounded(row.get('somon_score'), 100) is not None),
                                  key=lambda row: (row['somon_score'], -row.get('rank', 10)), default=None)
    else:
        lcu = board.get('source') == 'lcu'
        allied_roles = _roles(allies, match, player, lcu)
        role = allied_roles[allies.index(player)] or 'unknown'
        rivals = [row for row, lane in zip(enemies, _roles(enemies, match, player, lcu)) if lane == role]
        rival = rivals[0] if role != 'unknown' and allied_roles.count(role) == 1 and len(rivals) == 1 else None

    stats = _stats(player, allies, duration)
    rival_context = None
    if rival:
        opponent = _stats(rival, enemies, duration)
        comparison = {}
        for key in COMPARE:
            if key in stats and key in opponent:
                diff = round(stats[key] - opponent[key], 3)
                winner = 'tied' if diff == 0 else 'player' if (diff > 0) != (key == 'deaths') else 'rival'
                comparison[key] = {'player': stats[key], 'rival': opponent[key], 'delta': diff, 'winner': winner}
        stats['vs_rival'] = comparison
        rival_context = {'champion': rival['champion_id'], 'stats': opponent,
                         'items': [item for item in _inventory(rival) if item]}
    payload = {'champion': champion_id, 'role': role, 'queue': queue, 'result': match['result'],
               'duration_seconds': duration, 'stats': stats, 'items': [item for item in _inventory(player) if item],
               'enemies': enemy_ids, 'rival': rival_context}
    display = {'role': role, 'queue': queue, 'comparison': stats.get('vs_rival', {}),
               'player': {'champion_id': champion_id, 'item_slots': _inventory(player),
                          'trinket': bounded(player.get('trinket'), minimum=1), 'stats': stats},
               'rival': {'champion_id': rival_context['champion'], 'stats': rival_context['stats']} if rival_context else None}
    roster = {}
    for side, members in (('allies', allies), ('enemies', enemies)):
        lanes = ['aram'] * len(members) if queue.startswith('aram') else _roles(
            members, match, player, board.get('source') == 'lcu')
        entries = []
        for member, lane in zip(members, lanes):
            metrics = _stats(member, members, duration, require_kda=False)
            metrics.pop('level', None)
            metrics.pop('gold_per_min', None)
            entries.append({'champion_id': member['champion_id'], 'role': lane or 'unknown', 'stats': metrics})
        roster[side] = entries
    display['roster'] = roster
    display['scoreboard'] = {**board, 'participants': players}
    return payload, display


def _timeline_time(seconds):
    minute, second = divmod(seconds, 60)
    return f'{minute:02d}:{second:02d}'


def compact_timeline(timeline, has_lane_rival):
    if not timeline.get('available'):
        return None
    checkpoints, purchases, events, curve = [], [], [], []
    for row in timeline.get('checkpoints', ())[:8]:
        if (seconds := bounded(row.get('seconds'), 14_400)) is not None:
            marker = {'time': _timeline_time(seconds)}
            if row.get('minute') in (5, 10, 14, 20, 30):
                marker['minute_label'] = f"{int(row['minute'])} min"
            marker.update({key: row[field] for key, field in TIMELINE_FIELDS.items()
                           if (has_lane_rival or not key.startswith('rival_'))
                           and bounded(row.get(field), 30 if 'level' in key else 1_000_000, int('level' in key)) is not None})
            checkpoints.append(marker)
    raw_purchases = timeline.get('item_timeline', ())
    # Preserve opening and final slots even in unusually long matches.
    for row in (raw_purchases if len(raw_purchases) <= 32 else [*raw_purchases[:12], *raw_purchases[-20:]]):
        seconds, item = bounded(row.get('seconds'), 14_400), bounded(row.get('item_id'), minimum=1)
        if seconds is not None and item is not None:
            purchases.append({'time': _timeline_time(seconds), 'item_id': item})
    for row in timeline.get('key_events', ())[:24]:
        seconds, kind = bounded(row.get('seconds'), 14_400), row.get('kind')
        label = row.get('label', '').split(' · ')
        kind = OBJECTIVES.get(label[0]) if kind == 'objective' else kind
        if seconds is not None and kind in ('kill', 'death', 'dragon', 'baron', 'herald', 'grubs', 'tower', 'plate'):
            event = {'time': _timeline_time(seconds), 'type': kind}
            if row.get('side') in ('ally', 'enemy'):
                event['ally'] = row['side']
            elif label[-1] in ('seu time', 'time inimigo'):
                event['ally'] = 'ally' if label[-1] == 'seu time' else 'enemy'
            events.append(event)
    for row in timeline.get('gold_curve', ())[:60]:
        if (seconds := bounded(row.get('seconds'), 14_400)) is not None:
            values = {key: row[field] for key, field, limit in
                      [('duel_delta', 'diff', 1_000_000), ('team_delta', 'team_diff', 5_000_000)]
                      if (key != 'duel_delta' or has_lane_rival) and bounded(row.get(field), limit, -limit) is not None}
            if values:
                curve.append({'time': _timeline_time(seconds), **values})
    return {'checkpoints': checkpoints, 'purchases': purchases, 'key_events': events, 'gold_curve': curve}


def fit_payload(document, match, limit=22 * 1024):
    """Retain core stats and trim optional evidence before JSON hits the Worker cap."""
    knowledge, memory, timeline = match['knowledge_slice'], match['memory_slice'], match['timeline'] or {}
    while len(json.dumps(document, ensure_ascii=False, separators=(',', ':')).encode('utf-8')) > limit:
        candidates = knowledge.get('candidate_item_ids', [])
        if candidates:
            removed = candidates.pop()
            knowledge['items'] = [row for row in knowledge['items'] if row['id'] != removed]
            continue
        room = next((rows for rows in (memory.get('learned'), memory.get('preferences'), memory.get('matchup_notes'),
                                       knowledge.get('runes'), timeline.get('gold_curve'), timeline.get('purchases')) if rows), None)
        if room is None:
            raise ValueError('O recorte da partida excede o limite do Coach IA.')
        room.pop(len(room) // 2 if room is timeline.get('gold_curve') else -1)
    return document
