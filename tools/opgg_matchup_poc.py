"""Interpreta resposta MCP de confrontos sem executar código nem acessar rede."""
import math
import re
from build_source import _parse_text

CLASSES = {
    'LolGetChampionAnalysis': {'champion', 'position', 'data'},
    'Data': {'summary', 'strong_counters', 'weak_counters', 'trends', 'counters_meta'},
    'Summary': {'id'},
    'StrongCounter': {'champion_id', 'champion_name', 'play', 'win', 'my_win_rate', 'counter_win_rate', 'win_rate'},
    'WeakCounter': {'champion_id', 'champion_name', 'play', 'win', 'my_win_rate', 'counter_win_rate', 'win_rate'},
    'Trends': {'win'}, 'Win': {'version'}, 'CountersMeta': {'message'},
}


def normalize(text, champion_id, champion_name, role, source_url, retrieved_at):
    data = _parse_text(text, CLASSES)
    root = data.get('data') if isinstance(data, dict) else None
    if (not isinstance(root, dict) or data.get('champion', '').casefold() != champion_name.casefold()
            or data.get('position') != role or root.get('summary', {}).get('id') != champion_id
            or role not in ('TOP', 'JUNGLE', 'MID', 'ADC', 'SUPPORT')
            or not isinstance(source_url, str) or not source_url.startswith('https://op.gg/lol/champions/')):
        raise ValueError('Campeão ou função não confirmados.')
    trend = (root.get('trends') or {}).get('win') or {}
    trend = trend.get('version') if isinstance(trend, dict) else None
    if trend is not None and (not isinstance(trend, str) or not re.fullmatch(r'\d{1,3}\.\d{1,3}(?:\.\d{1,3})?', trend)):
        raise ValueError('Tendência inválida.')
    rows, seen = [], set()
    for field, result in (('strong_counters', 'favorable'), ('weak_counters', 'unfavorable')):
        values = root.get(field, [])
        if not isinstance(values, list) or len(values) > 100:
            raise ValueError('Lista inválida.')
        for value in values:
            if not isinstance(value, dict): raise ValueError('Confronto inválido.')
            opponent, games, wins = value.get('champion_id'), value.get('play'), value.get('win')
            own_rate, other_rate = value.get('my_win_rate'), value.get('counter_win_rate')
            if (type(opponent) is not int or not 1 <= opponent <= 10000 or opponent == champion_id or opponent in seen
                    or type(games) is not int or not 0 < games <= 100000000 or type(wins) is not int or not 0 <= wins <= games
                    or any(type(r) not in (int, float) or not math.isfinite(r) or not 0 <= r <= 1 for r in (own_rate, other_rate))):
                raise ValueError('Métricas ausentes, inválidas ou confronto duplicado.')
            seen.add(opponent)
            row = {'champion_id': champion_id, 'opponent_id': opponent, 'role': role, 'mode': 'RIFT',
                   'result': result, 'sample_games': games, 'wins': wins, 'win_rate': round(own_rate * 100, 4),
                   'counter_win_rate': round(other_rate * 100, 4), 'source': 'OP.GG', 'source_url': source_url,
                   'patch': None, 'tier': 'emerald_plus', 'retrieved_at': retrieved_at}
            if trend: row['source_trend_version'] = trend
            rows.append(row)
    return rows
