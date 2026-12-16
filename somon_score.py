"""Local performance rating for completed, ten-player scoreboards."""

from datetime import datetime
from statistics import mean, pstdev

from local_history import NORMAL_RIFT_QUEUE_IDS, RANKED_QUEUE_CATEGORIES, RANKED_QUEUE_TYPES, RIFT_QUEUE_CATEGORIES


DISCLAIMER = 'Estimativa local do SOMON baseada nas suas estatísticas reais.'
# KDA, participação em abates, dano, ouro, farm, visão e sobrevivência.
_METRICS = ('kda', 'kp', 'damage', 'gold', 'cs', 'vision', 'survival')
_BALANCED = (16, 16, 18, 13, 12, 10, 15)
_WEIGHTS = {
    'TOP': (15, 13, 18, 13, 16, 9, 16),
    'JUNGLE': (14, 21, 16, 12, 11, 12, 14),
    'MID': (20, 13, 22, 15, 15, 5, 10),
    'ADC': (20, 12, 24, 16, 17, 3, 8),
    'SUPPORT': (12, 25, 8, 6, 0, 27, 22),
    'ARAM': (25, 24, 29, 15, 0, 0, 7),
}
_ROLE_ALIASES = {'MIDDLE': 'MID', 'BOTTOM': 'ADC', 'UTILITY': 'SUPPORT'}
_RADAR_PILLARS = (
    ('combate', 'Combate', 'kda'), ('dano', 'Dano', 'damage'),
    ('farm', 'Farm', 'cs'), ('visao', 'Visão', 'vision'),
    ('sobrevivencia', 'Sobrevivência', 'survival'), ('agressividade', 'Agressividade', 'kp'),
    ('consistencia', 'Consistência', None), ('impacto', 'Impacto', None),
)
_RADAR_DETAILS = {
    'combate': (1, 'KDA médio de {value} em {matches} do recorte.'),
    'dano': (0, 'Média de {value} de dano/min, comparada à dos demais jogadores em {matches}.'),
    'farm': (1, 'Média de {value} CS/min em {matches} fora do ARAM e da rota de Suporte.'),
    'visao': (2, 'Média de {value} de visão/min em {matches} fora do ARAM.'),
    'sobrevivencia': (1, 'Média de {value} mortes por partida em {matches}, com nota ajustada ao ritmo de cada jogo.'),
    'agressividade': (0, 'Participação média de {value}% nos abates da equipe (KP) em {matches}.'),
    'consistencia': (1, 'As notas tiveram desvio-padrão de {value} pontos em {matches}.'),
    'impacto': (1, 'Média de {value}/100 no SOMON Score em {matches} do recorte.'),
}
_GOAL_TITLES = {
    'combate': 'Manter KDA de pelo menos 3,0',
    'dano': 'Ficar entre os 3 maiores danos da partida',
    'farm': 'Alcançar 6,0 CS/min',
    'visao': 'Atingir 1,0 de visão/min',
    'agressividade': 'Participar de pelo menos 55% dos abates',
    'consistencia': 'Manter a nota a até 10 pontos da média',
    'impacto': 'Atingir SOMON Score de pelo menos 65',
}
_TIERS = {
    'IRON': 'Ferro', 'BRONZE': 'Bronze', 'SILVER': 'Prata', 'GOLD': 'Ouro',
    'PLATINUM': 'Platina', 'EMERALD': 'Esmeralda', 'DIAMOND': 'Diamante',
    'MASTER': 'Mestre', 'GRANDMASTER': 'Grão-Mestre', 'CHALLENGER': 'Desafiante',
}
_RANKS = [(tier, division) for tier in _TIERS
          for division in (('IV', 'III', 'II', 'I') if tier not in ('MASTER', 'GRANDMASTER', 'CHALLENGER') else ('',))]


def _count(value):
    return type(value) is int and 0 <= value <= 100_000_000


def _cs(player):
    lane, jungle = player.get('lane_cs'), player.get('jungle_cs')
    return lane + jungle if _count(lane) and _count(jungle) else player.get('cs')


def _is_aram(queue_id, game_mode):
    return queue_id in (450, 2400) or game_mode in ('ARAM', 'KIWI')


def match_queue(queue_id, game_mode=None):
    if type(queue_id) is int and queue_id in RANKED_QUEUE_CATEGORIES:
        return RANKED_QUEUE_CATEGORIES[queue_id]
    if queue_id in NORMAL_RIFT_QUEUE_IDS:
        return 'normal'
    return 'aram' if _is_aram(queue_id, game_mode) else 'other'


def queue_matches(category, queue_filter):
    if queue_filter == 'all':
        return category in RIFT_QUEUE_CATEGORIES
    if queue_filter == 'ranked':
        return category in RANKED_QUEUE_TYPES
    return category == queue_filter


def rank_order_key(rank):
    """Compare current ranks by tier and division, then by LP within that rank."""
    if not isinstance(rank, dict):
        return -1, 0
    tier = rank.get('tier')
    reference = (tier, '' if tier in ('MASTER', 'GRANDMASTER', 'CHALLENGER') else rank.get('division'))
    if reference not in _RANKS:
        return -1, 0
    lp = rank.get('lp')
    return _RANKS.index(reference), lp if _count(lp) else 0


def _scoreboard_metrics(scoreboard, duration):
    players = scoreboard.get('participants') if isinstance(scoreboard, dict) else None
    if (not isinstance(players, list) or len(players) != 10
            or type(duration) not in (int, float) or not 1 <= duration <= 86400
            or any(not isinstance(p, dict) or p.get('team') not in (100, 200)
                   or type(p.get('win')) is not bool
                   or not all(_count(p.get(key)) for key in ('kills', 'deaths', 'assists')) for p in players)):
        return None
    teams = {team: [p for p in players if p['team'] == team] for team in (100, 200)}
    if any(len(side) != 5 or any(p['win'] != side[0]['win'] for p in side) for side in teams.values()):
        return None
    if teams[100][0]['win'] == teams[200][0]['win']:
        return None

    minutes = duration / 60
    team_kills = {team: sum(p['kills'] for p in side) for team, side in teams.items()}
    kda = [(p['kills'] + p['assists']) / max(1, p['deaths']) for p in players]
    death_rates = [p['deaths'] / minutes for p in players]
    metrics = {
        'kda': [min(1, value / 8) for value in kda],
        'survival': [1 - value / (max(death_rates) + .10) for value in death_rates],
    }
    participation = []
    for player in players:
        takedowns = player['kills'] + player['assists']
        total = team_kills[player['team']]
        participation.append(takedowns / total if 0 < total and takedowns <= total else None)
    rates = {'kp': participation}
    if None not in participation:
        metrics['kp'] = participation
    for key in ('damage', 'gold', 'cs', 'vision'):
        values = [_cs(p) if key == 'cs' else p.get(key) for p in players]
        rates[key] = [value / minutes if _count(value) else None for value in values]
        if all(_count(value) for value in values) and any(values):
            best = max(rates[key])
            metrics[key] = [rate / best for rate in rates[key]]
    return players, kda, metrics, rates


def _role(player):
    position = str(player.get('role') or '').strip().upper()
    return _ROLE_ALIASES.get(position, position)


def _rank_scoreboard(players, kda, metrics, aram):
    ratings = []
    for index, player in enumerate(players):
        role = 'ARAM' if aram else _role(player)
        weights = [(metric, weight) for metric, weight in zip(_METRICS, _WEIGHTS.get(role, _BALANCED))
                   if weight and metric in metrics]
        ratings.append(100 * sum(weight * metrics[metric][index] for metric, weight in weights)
                       / sum(weight for _, weight in weights))

    ordered = sorted(range(10), key=lambda index: (-ratings[index], -kda[index], index))
    result = [None] * 10
    awarded = set()
    for position, index in enumerate(ordered, 1):
        team = players[index]['team']
        badge = ('MVP' if players[index]['win'] else 'ACE') if team not in awarded else None
        awarded.add(team)
        result[index] = {'somon_score': round(ratings[index]), 'rank': position, 'badge': badge}
    return result


def score_scoreboard(scoreboard, duration, *, game_mode=None, queue_id=None):
    """Return ratings in participant order, without modifying the scoreboard."""
    data = _scoreboard_metrics(scoreboard, duration)
    if data is None:
        return []
    players, kda, metrics, _ = data
    return _rank_scoreboard(players, kda, metrics, _is_aram(queue_id, game_mode))


def score_match(match, scoreboard):
    if match.get('completed') is not True or match.get('completeness') == 'partial':
        return []
    return score_scoreboard(scoreboard, match.get('duration'), game_mode=match.get('game_mode'),
                            queue_id=match.get('queue_id'))


def _match_time(match):
    value = match.get('created_at')
    try:
        return datetime.fromisoformat(value).timestamp() if isinstance(value, str) else 0
    except (ValueError, OSError, OverflowError):
        return 0


def _tier_label(rank):
    tier, division = rank
    return ' '.join(part for part in (_TIERS[tier], division) if part)


def _performance_sample(matches, queue_filter, presorted=False, *, limit=20):
    if not presorted:
        matches = sorted(matches, key=_match_time, reverse=True)
    sample, seen = [], set()
    for match in matches:
        queue_id, game_mode = match.get('queue_id'), match.get('game_mode')
        if not queue_matches(match_queue(queue_id, game_mode), queue_filter):
            continue
        match_id = match.get('match_id')
        if isinstance(match_id, str) and match_id in seen:
            continue
        if match.get('completed') is not True or match.get('completeness') == 'partial':
            continue
        data = _scoreboard_metrics(match.get('scoreboard'), match.get('duration'))
        if data is None:
            continue
        players, kda, metrics, rates = data
        selected = [index for index, player in enumerate(players) if player.get('selected') is True]
        if len(selected) != 1:
            continue
        index = selected[0]
        player = players[index]
        aram = _is_aram(queue_id, game_mode)
        scores = _rank_scoreboard(players, kda, metrics, aram)
        sample.append({**scores[index], 'win': player['win'], 'match_id': match_id,
                       'champion': match.get('champion') or player.get('champion'),
                       'created_at': match.get('created_at'), 'aram': aram,
                       'radar': _player_radar(index, player, aram, kda, metrics, rates)})
        if isinstance(match_id, str):
            seen.add(match_id)
        if len(sample) == limit:
            break
    return sample


def _player_radar(index, player, aram, kda, metrics, rates):
    farm_applies = not aram and _role(player) != 'SUPPORT'
    damage = rates['damage']
    relative = {key: values[index] for key, values in metrics.items()}
    kp = rates['kp'][index]
    if kp is not None:
        relative['kp'] = kp
    for key in ('damage', 'cs', 'vision'):
        if all(value == 0 for value in rates[key]):
            relative[key] = 0
    cs, vision = rates['cs'][index], rates['vision'][index]
    checks = {
        'combate': kda[index] >= 3,
        'dano': (damage[index] > 0 and sum(value > damage[index] for value in damage) < 3)
        if 'damage' in relative else None,
        'farm': cs >= 6 if farm_applies and cs is not None else None,
        'visao': vision >= 1 if not aram and vision is not None else None,
        'sobrevivencia': player['deaths'] <= (8 if aram else 5),
        'agressividade': kp >= .55 if kp is not None else None,
    }
    observed = {'kda': kda[index], 'damage': damage[index], 'cs': cs, 'vision': vision,
                'survival': player['deaths'], 'kp': 100 * kp if kp is not None else None}
    return {'relative': relative, 'observed': observed,
            'applies': {'farm': farm_applies, 'visao': not aram}, 'checks': checks}


def _radar_detail(key, value, count):
    precision, template = _RADAR_DETAILS[key]
    number = f'{value:,.{precision}f}'.translate(str.maketrans(',.', '.,'))
    matches = '1 partida' if count == 1 else f'{count} partidas'
    return template.format(value=number, matches=matches)


def _radar_summary(sample, queue_filter):
    scores = [row['somon_score'] for row in sample]
    average = mean(scores) if scores else None
    ready = len(sample) >= 3
    pillars = []
    for key, label, metric in _RADAR_PILLARS:
        applicable = [row['radar'] for row in sample if row['radar']['applies'].get(key, True)]
        na = (key in ('farm', 'visao') and queue_filter == 'aram'
              or bool(sample) and not applicable)
        score = None
        detail = 'São necessárias pelo menos 3 partidas completas com placar.'
        if na:
            detail = 'Não aplicável ao ARAM.'
            if key == 'farm' and any(not row['aram'] for row in sample):
                detail = 'Farm não se aplica à rota de Suporte nem ao ARAM.'
        elif ready:
            if key == 'impacto':
                score = round(average, 1)
                detail = _radar_detail(key, score, len(sample))
            elif key == 'consistencia':
                deviation = pstdev(scores)
                score = round(max(0, 100 - 4 * deviation))
                detail = _radar_detail(key, deviation, len(sample))
            else:
                rated_rows = [row for row in applicable if metric in row['relative']]
                if rated_rows:
                    score = round(100 * mean(row['relative'][metric] for row in rated_rows))
                    detail = _radar_detail(key, mean(row['observed'][metric] for row in rated_rows), len(rated_rows))
                else:
                    detail = 'Os placares deste recorte não têm dados suficientes para esta métrica.'
        pillars.append({'key': key, 'label': label, 'score': score, 'na': na, 'detail': detail})

    rated = sorted((pillar for pillar in pillars if pillar['score'] is not None), key=lambda pillar: pillar['score'])
    goals = _radar_goals(rated, sample[:5], average)
    return {'sample_size': len(sample), 'pillars': pillars,
            'strongest': max(rated, key=lambda pillar: pillar['score']) if rated else None,
            'weakest': rated[0] if rated else None, 'goals': goals}


def _radar_goals(pillars, recent, average):
    modes = {row['aram'] for row in recent}
    survival_title = {True: 'Terminar com até 8 mortes', False: 'Terminar com até 5 mortes'}
    goals = []
    for pillar in pillars:
        key = pillar['key']
        if key == 'consistencia':
            checks = [abs(row['somon_score'] - average) <= 10 for row in recent]
        elif key == 'impacto':
            checks = [row['somon_score'] >= 65 for row in recent]
        else:
            checks = [row['radar']['checks'][key] for row in recent if row['radar']['checks'][key] is not None]
        if not checks:
            continue
        title = _GOAL_TITLES.get(key)
        if key == 'sobrevivencia':
            title = (survival_title[next(iter(modes))] if len(modes) == 1
                     else 'Terminar com até 5 mortes no Rift ou 8 no ARAM')
        current, target = sum(checks), 3
        goals.append({'id': key, 'pillar': key, 'title': title,
                      'target_label': 'Em 3 das últimas 5 partidas',
                      'current': current, 'target': target, 'sample_size': len(checks),
                      'progress_pct': min(100, round(100 * current / target)), 'completed': current >= target})
        if len(goals) == 3:
            break
    return goals


def radar_and_goals(matches, queue_filter='all', *, limit=20):
    """Profile completed scoreboards and track goals across the latest five."""
    return _radar_summary(_performance_sample(matches, queue_filter, limit=limit), queue_filter)


def performance_summary(matches, current_rank=None, *, presorted=False, queue_filter='all'):
    """Summarize up to 20 completed matches with a valid score for the selected player."""
    sample = _performance_sample(matches, queue_filter, presorted)
    size = len(sample)
    average = round(sum(row['somon_score'] for row in sample) / size, 1) if size else None
    wins = sum(row['win'] for row in sample)
    win_rate = round(100 * wins / size, 1) if size else None
    mvp = sum(row['badge'] == 'MVP' for row in sample)
    ace = sum(row['badge'] == 'ACE' for row in sample)
    top3 = sum(row['rank'] <= 3 for row in sample)
    headline = f'Top 3 do jogo em {top3} de {size} partidas' if size else 'Sem placares completos com dados para pontuar neste recorte.'
    if ace >= 3 and 2 * ace >= size - wins:
        headline = 'Alto impacto individual mesmo nas derrotas'
    tier, estimated_rank = 'Sem amostra', None
    if size >= 5:
        signal = .7 * average + .3 * win_rate
        direction = 1 if signal >= 65 else -1 if signal < 49 else 0
        reference, _ = rank_order_key(current_rank)
        if reference >= 0:
            tier = {-1: 'Abaixo do esperado', 0: 'No nível do seu elo', 1: 'Acima do seu elo'}[direction]
            target = max(0, min(len(_RANKS) - 1, reference + direction))
            estimated_rank = f'Ritmo de {_tier_label(_RANKS[target])}'
        else:
            tier = {-1: 'Ritmo abaixo da referência', 0: 'Ritmo estável', 1: 'Ritmo alto'}[direction]
    elif size:
        tier = 'Amostra inicial'
    return {'sample_size': size, 'avg_score': average,
            'recent_scores': [{field: row[field] for field in ('somon_score', 'match_id', 'champion', 'created_at')}
                              for row in reversed(sample)], 'mvp_count': mvp,
            'ace_count': ace, 'top3_count': top3, 'win_rate': win_rate,
            'performance_tier': tier, 'estimated_rank': estimated_rank,
            'headline': headline, 'disclaimer': DISCLAIMER, 'radar_goals': _radar_summary(sample, queue_filter)}
