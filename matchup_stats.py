"""Local, educational matchup batches. No network access or live Draft lookup."""
import argparse
import csv
from functools import lru_cache
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
import io
import json
import math
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import urlsplit

from offline_builds import load_current

DATA = Path(__file__).resolve().parent / 'offline-data'
MAX_BYTES = 24_000_000
MAX_ROWS = 50_000
MIN_GAMES = 100
PAGE_SIZE = 30
ROLES = {'TOP', 'JUNGLE', 'MID', 'ADC', 'SUPPORT'}
CONTEXT = ('opponent_id', 'role', 'opponent_role', 'mode', 'queue', 'patch', 'region', 'tier')
FIELDS = set(CONTEXT) | {'champion_id', 'wins', 'games', 'source_id', 'source_revision', 'valid_until', 'publication'}
REFERENCE = {'reference_wins', 'reference_games'}
COMPARISON_FIELDS = {'comparison_type', 'data_date'}
ALLY_COMPARISONS = {'bot_duo', 'ally_role'}
RELATION_FIELDS = {'team_relation'}
SCOPES = ('top', 'all', 'favorites', 'matrix')
NUMBERS = {'champion_id', 'opponent_id', 'queue', 'wins', 'games'} | REFERENCE
DEMO_SOURCE = 'synthetic-demo'


def _today():
    return datetime.now(timezone.utc).date()


def _token(value):
    return isinstance(value, str) and bool(re.fullmatch(r'[A-Za-z0-9_.-]{1,64}', value))


def _patch(value):
    return isinstance(value, str) and bool(re.fullmatch(r'\d{1,3}\.\d{1,3}(?:\.\d{1,3})?', value))


def _day(value):
    if isinstance(value, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    return date.min


def _url(value):
    if not isinstance(value, str) or len(value) > 500 or any(c.isspace() or c == '\\' for c in value):
        return False
    try:
        url = urlsplit(value)
        return url.scheme == 'https' and bool(url.hostname) and url.username is None and url.password is None and url.port in (None, 443)
    except ValueError:
        return False


def _count(value, lower=0, upper=1_000_000_000):
    return type(value) is int and lower <= value <= upper


def _comparison_type(row):
    if 'comparison_type' in row:
        return row['comparison_type']
    # D08.3 supported role pairs without asserting that every pair was a lane.
    return 'lane' if row.get('mode') == 'RIFT' and row.get('role') == row.get('opponent_role') else 'legacy'


def valid_context(row):
    mode, role, opponent_role = row.get('mode'), row.get('role'), row.get('opponent_role')
    comparison = _comparison_type(row)
    known_role = isinstance(role, str) and role in ROLES
    known_opponent_role = isinstance(opponent_role, str) and opponent_role in ROLES
    if comparison == 'lane':
        roles_valid = mode == 'RIFT' and known_role and role == opponent_role
    elif comparison == 'match':
        roles_valid = opponent_role == 'ANY' and (
            (mode == 'RIFT' and (known_role or role == 'ANY')) or (mode == 'ARAM' and role == 'ARAM'))
    elif comparison == 'legacy':
        roles_valid = ((mode == 'RIFT' and known_role and known_opponent_role and role != opponent_role)
                       or mode == role == opponent_role == 'ARAM')
    elif comparison == 'bot_duo':
        roles_valid = mode == 'RIFT' and known_role and known_opponent_role and {role, opponent_role} == {'ADC', 'SUPPORT'}
    elif comparison == 'ally_role':
        roles_valid = (mode == 'RIFT' and known_role and known_opponent_role and role != opponent_role
                       and {role, opponent_role} != {'ADC', 'SUPPORT'})
    else:
        return False
    relation = 'ally' if comparison in ALLY_COMPARISONS else 'opponent'
    if row.get('team_relation', 'opponent') != relation:
        return False
    return (_count(row.get('opponent_id'), 1, 9_999_999)
            and roles_valid
            and _count(row.get('queue'), 1, 99999) and _patch(row.get('patch'))
            and isinstance(row.get('region'), str) and bool(re.fullmatch(r'[A-Z0-9]{2,8}', row['region']))
            and _token(row.get('tier')))


def _row_shape(row):
    return (isinstance(row, dict) and FIELDS <= row.keys() <= FIELDS | REFERENCE | COMPARISON_FIELDS | RELATION_FIELDS
            and (not COMPARISON_FIELDS & row.keys() or
                 COMPARISON_FIELDS <= row.keys() and row['comparison_type'] in ('lane', 'match', 'bot_duo', 'ally_role')))


def _source(registry, row, today):
    source_id = row['source_id']
    source = registry.get(source_id) if _token(source_id) else None
    if (not isinstance(source, dict) or source.get('permission') != 'educational'
            or not _token(source.get('authorization')) or not _url(source.get('url'))
            or not isinstance(source.get('name'), str) or not source['name'].strip()
            or not source['name'].isprintable() or len(source['name']) > 100
            or not isinstance(source.get('revisions'), list) or not _token(row['source_revision'])
            or row['source_revision'] not in source['revisions'] or _day(source.get('valid_until')) < today):
        return None
    return source


def _problem(row, champions, registry, patch, today):
    if not _row_shape(row):
        return 'invalid_record'
    if (not valid_context(row) or not _count(row['champion_id'], 1, 9_999_999)
            or row['champion_id'] == row['opponent_id']
            or not {row['champion_id'], row['opponent_id']} <= champions):
        return 'invalid_direction_or_role'
    if row['patch'] != patch:
        return 'incompatible_patch'
    if row['publication'] != 'educational' or not _source(registry, row, today):
        return 'unauthorized_source'
    if _day(row['valid_until']) < today:
        return 'expired_record'
    if 'data_date' in row and not date.min < _day(row['data_date']) <= today:
        return 'invalid_data_date'
    if not _count(row['games']) or not _count(row['wins'], upper=row['games']):
        return 'invalid_record'
    if row['games'] < MIN_GAMES:
        return 'insufficient_sample'
    if REFERENCE & row.keys() and (not _count(row.get('reference_games'), MIN_GAMES)
                                    or not _count(row.get('reference_wins'), upper=row['reference_games'])):
        return 'invalid_reference'
    return None


def _key(row):
    return (row['champion_id'], _comparison_type(row), *(row[key] for key in CONTEXT))


def _slice_key(row):
    return (_comparison_type(row), *(row[key] for key in CONTEXT[1:]))


def import_batch(package, rows, *, batch, revision, patch, champions, registry, today=None):
    today = today or _today()
    batches = package['batches']
    if not _token(batch) or not _count(revision, 1) or not _patch(patch):
        raise ValueError('Lote, revisão ou patch inválido.')
    if batch in batches and revision <= batches[batch]['revision']:
        raise ValueError('A revisão precisa ser superior à que está ativa neste lote.')
    if not isinstance(rows, list) or len(rows) > MAX_ROWS:
        raise ValueError('Quantidade de registros inválida.')
    existing = {_key(row) for name, data in batches.items() if name != batch for row in data['records']}
    report, accepted, rejected = Counter(), [], []
    for position, row in enumerate(rows, 1):
        reason = ('unauthorized_source' if isinstance(row, dict) and row.get('source_id') == DEMO_SOURCE
                  else _problem(row, champions, registry, patch, today))
        if not reason:
            key = _key(row)
            if key in existing:
                reason = 'duplicate'
            else:
                existing.add(key)
        if reason:
            report[reason] += 1
            if len(rejected) < 100:
                rejected.append({'record': position, 'reason': reason})
        else:
            accepted.append(row)
    if accepted:
        if len(existing) > MAX_ROWS:
            raise ValueError('Limite total de registros excedido.')
        package = {'schema': 1, 'batches': {**batches, batch: {'revision': revision, 'patch': patch, 'records': accepted}}}
    return package, {'accepted': len(accepted), 'rejected': len(rows) - len(accepted),
                     'reasons': dict(report), 'rejected_examples': rejected}


def _wilson(wins, games):
    rate, z = wins / games, 1.959963984540054
    square = z * z
    center = rate + square / (2 * games)
    radius = z * math.sqrt(rate * (1 - rate) / games + square / (4 * games * games))
    return [max(0, (center - radius) / (1 + square / games)), min(1, (center + radius) / (1 + square / games))]


class MatchupStats:
    def __init__(self, package, champions, registry, today=None):
        self.index = defaultdict(lambda: defaultdict(list))
        today = today or _today()
        seen = set()
        for batch, data in package['batches'].items():
            for row in data['records']:
                if not _problem(row, champions, registry, data['patch'], today) and _key(row) not in seen:
                    seen.add(_key(row))
                    source = _source(registry, row, today)
                    expires = min(_day(row['valid_until']), _day(source['valid_until']))
                    self.index[_slice_key(row)][row['opponent_id']].append((row, source, batch, data['revision'], expires))

    @staticmethod
    def _eligible(entries, today):
        for row, source, batch, revision, expires in entries:
            if expires >= today:
                yield row, source, batch, revision

    def available_contexts(self, context, today=None):
        opponent = context.get('opponent_id')
        if not _count(opponent, 0, 9_999_999) or not valid_context(
                {**context, 'opponent_id': opponent or 1, 'queue': 1, 'patch': '0.0', 'region': 'ZZ', 'tier': 'all'}):
            raise ValueError('Escolha um tipo de confronto, modo e função válidos.')
        today = today or _today()
        prefix = (_comparison_type(context), context['role'], context['opponent_role'], context['mode'])
        keys = sorted((key for key in self.index if key[:4] == prefix),
                      key=lambda key: tuple(map(int, key[5].split('.'))), reverse=True)
        matches = []
        for key in keys:
            groups = self.index[key]
            entries = (row for group in groups.values() for row in group) if opponent == 0 else groups.get(opponent, ())
            if next(self._eligible(entries, today), None):
                matches.append(dict(zip(CONTEXT[4:], key[4:])))
                if len(matches) > 100:
                    break
        return {'contexts': matches[:100], 'truncated': len(matches) > 100}

    def champion_card_lanes(self, champion, role, patch, today=None):
        """Only same-role opposition is compatible with the current authorized schema."""
        today = today or _today()
        rows = []
        for key, opponents in self.index.items():
            if key[:4] != ('lane', role, role, 'RIFT') or key[5] != patch:
                continue
            for entries in opponents.values():
                for row, source, batch, revision in self._eligible(entries, today):
                    if row['champion_id'] == champion:
                        rows.append(self._result(row, source, batch, revision))
        return sorted(rows, key=lambda row: (-row['evidence']['games'], row['opponentId']))[:30]

    def champion_card_duos(self, champion, role, patch, today=None):
        """Explicit allied records only; never reinterpret lane/match/legacy opposition."""
        today = today or _today()
        rows = []
        for key, partners in self.index.items():
            if key[0] not in ALLY_COMPARISONS or key[1] != role or key[3] != 'RIFT' or key[5] != patch:
                continue
            for entries in partners.values():
                for row, source, batch, revision in self._eligible(entries, today):
                    if row['champion_id'] == champion:
                        rows.append(self._result(row, source, batch, revision))
        return sorted(rows, key=lambda row: (-row['evidence']['games'], row['opponentId']))[:30]

    def query(self, context, today=None, *, scope='top', favorites=(), page=1):
        opponent = context.get('opponent_id')
        target = {**context, 'opponent_id': 1} if scope == 'matrix' and opponent == 0 else context
        if (scope not in SCOPES or not _count(page, 1, MAX_ROWS) or not valid_context(target)
                or scope == 'matrix' and opponent != 0 or scope == 'top' and page != 1
                or not isinstance(favorites, (list, tuple)) or len(favorites) > 500
                or any(not _count(id_, 1, 9_999_999) for id_ in favorites)):
            raise ValueError('Informe tipo, recorte, adversário e página válidos.')
        today = today or _today()
        groups = self.index.get(_slice_key(context), {})
        start = (page - 1) * PAGE_SIZE
        if scope == 'matrix':
            total, rows = 0, []
            for key in sorted(groups):
                entries = list(self._eligible(groups[key], today))
                if total + len(entries) > start and total < start + PAGE_SIZE:
                    _, ranked = self._rank(entries)
                    rows.extend(ranked[max(0, start - total):start + PAGE_SIZE - total])
                total += len(entries)
            return {'method': 'matrix', 'rows': rows, 'total': total, 'page': page, 'page_size': PAGE_SIZE}
        method, rows = self._rank(self._eligible(groups.get(opponent, ()), today))
        if scope == 'favorites':
            chosen = set(favorites)
            rows = [row for row in rows if row['champion_id'] in chosen]
        size = 3 if scope == 'top' else PAGE_SIZE
        return {'method': method, 'rows': rows[start:start + size], 'total': len(rows), 'page': page, 'page_size': size}

    def _rank(self, entries):
        rows = [self._result(row, source, batch, revision) for row, source, batch, revision in entries]
        adjusted = bool(rows) and all(row['evidence']['comparison'] is not None for row in rows)
        def order(row):
            evidence = row['evidence']
            lower = evidence['uncertainty']['lower']
            score = lower - evidence['comparison']['upper'] if adjusted else lower
            return (-score, -lower, -evidence['games'], row['champion_id'])
        return ('wilson_delta' if adjusted else 'wilson'), sorted(rows, key=order)

    @staticmethod
    def _result(row, source, batch, revision):
        wins, games = row['wins'], row['games']
        lower, upper = (100 * value for value in _wilson(wins, games))
        rate = 100 * wins / games
        comparison = None
        if 'reference_games' in row:
            rw, rg = row['reference_wins'], row['reference_games']
            baseline = 100 * rw / rg
            ref_lower, ref_upper = (100 * value for value in _wilson(rw, rg))
            comparison = {'wins': rw, 'games': rg, 'rate': baseline, 'delta': rate - baseline,
                          'upper': ref_upper,
                          'assessment': 'above' if lower > ref_upper else 'below' if upper < ref_lower else 'inconclusive'}
        result = {'champion_id': row['champion_id'], 'opponentId': row['opponent_id'], 'kind': 'statistical',
                'context': {**{key: row[key] for key in CONTEXT[1:]}, 'comparison_type': _comparison_type(row)},
                'evidence': {'wins': wins, 'games': games, 'rate': rate,
                             'uncertainty': {'lower': lower, 'upper': upper, 'level': 95},
                             'confidence': {'minimumGames': MIN_GAMES}, 'comparison': comparison,
                             'source': {'name': source['name'], 'url': source['url'], 'authorized': True,
                                        'permission': source['permission'], 'revision': row['source_revision'],
                                        'dataDate': row.get('data_date'),
                                        'validUntil': min(row['valid_until'], source['valid_until']),
                                        'batch': batch, 'batchRevision': revision}}}
        if _comparison_type(row) in ALLY_COMPARISONS:
            result['partnerId'] = row['opponent_id']
            result['context']['team_relation'] = 'ally'
        return result


def _read(path):
    with path.open('rb') as file:
        raw = file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError('Arquivo excede o limite.')
    return raw.decode('utf-8-sig')


def _versioned(path, field):
    if not path.exists():
        return {'schema': 1, field: {}}
    result = json.loads(_read(path))
    if not isinstance(result, dict) or type(result.get('schema')) is not int or result['schema'] != 1 or not isinstance(result.get(field), dict):
        raise ValueError('Formato local inválido.')
    return result


def _package(path):
    package = _versioned(path, 'batches')
    total = 0
    for name, batch in package['batches'].items():
        if (not _token(name) or not isinstance(batch, dict) or not _count(batch.get('revision'), 1)
                or not _patch(batch.get('patch')) or not isinstance(batch.get('records'), list)
                or any(not _row_shape(row) or not valid_context(row) or not _count(row['champion_id'], 1, 9_999_999)
                       for row in batch['records'])):
            raise ValueError('Pacote local inválido.')
        total += len(batch['records'])
        if total > MAX_ROWS:
            raise ValueError('Pacote local excede o limite.')
    return package


def load_stats(champions, directory):
    try:
        registry = _versioned(directory / 'matchup-sources.json', 'sources')['sources']
        registry.pop(DEMO_SOURCE, None)
        return MatchupStats(_package(directory / 'matchup-stats.json'), champions,
                            registry)
    except (OSError, ValueError, RecursionError):
        return MatchupStats({'batches': {}}, champions, {})


def demo_stats():
    """A tiny, explicitly synthetic example. Never merged with imported batches."""
    context = {'opponent_id': 122, 'role': 'TOP', 'opponent_role': 'TOP', 'mode': 'RIFT',
               'queue': 420, 'patch': '26.22', 'region': 'BR1', 'tier': 'all'}
    rows = [{**context, 'champion_id': champion, 'wins': wins, 'games': games,
             'source_id': DEMO_SOURCE, 'source_revision': 'demo-1', 'valid_until': '2099-12-31',
             'publication': 'educational'} for champion, wins, games in [(86, 292, 500), (54, 156, 290), (78, 74, 125), (58, 27, 30)]]
    registry = {DEMO_SOURCE: {'name': 'Fixture sintética · Demonstração', 'url': 'https://example.invalid',
                'permission': 'educational', 'authorization': 'synthetic-fixture', 'revisions': ['demo-1'], 'valid_until': '2099-12-31'}}
    package = {'batches': {'demo': {'revision': 1, 'patch': context['patch'], 'records': rows}}}
    result = MatchupStats(package, {122, 86, 54, 78, 58}, registry).query(context)
    names = {86: 'Garen', 54: 'Malphite', 78: 'Poppy'}
    for row in result['rows']:
        row['kind'] = 'statistical-demo'
        row['name'] = names[row['champion_id']]
        row['evidence']['source'] = {'name': registry[DEMO_SOURCE]['name']}
    return result['rows']


@lru_cache(maxsize=4)
def _demo_card_rows(patch):
    """A separate generated visual fixture, never loaded by load_stats/import_batch."""
    if not _patch(patch):
        return ()
    try:
        data = json.loads(_read(DATA / f'demo-matchups-{patch}.json'))
        if (not isinstance(data, dict) or data.get('schema') != 1 or data.get('scope') != 'demo' or data.get('synthetic') is not True
                or data.get('patch') != patch or not isinstance(data.get('records'), list)
                or len(data['records']) > MAX_ROWS):
            return ()
        return tuple(row for row in data['records'] if isinstance(row, dict)
                     and row.get('source_id') == DEMO_SOURCE and row.get('synthetic') is True
                     and row.get('team_relation') in ('ally', 'opponent')
                     and valid_context(row) and row.get('patch') == patch
                     and _count(row.get('champion_id'), 1, 9_999_999)
                     and row['champion_id'] != row['opponent_id']
                     and _count(row.get('games'), MIN_GAMES) and _count(row.get('wins'), upper=row['games']))
    except (OSError, ValueError, TypeError, RecursionError):
        return ()


def demo_card_stats(champion, role, patch):
    groups = {'mesma_rota': [], 'adversarios_outras_funcoes': [], 'duplas_mesma_rota': []}
    for row in _demo_card_rows(patch):
        if row['champion_id'] != champion or row['role'] != role or row['mode'] != 'RIFT':
            continue
        comparison = _comparison_type(row)
        if comparison not in {'lane'} | ALLY_COMPARISONS:
            continue
        context = {key: row[key] for key in CONTEXT[1:]}
        context.update(comparison_type=comparison, team_relation=row['team_relation'])
        result = {'champion_id': champion, 'opponentId': row['opponent_id'], 'kind': 'statistical-demo',
                  'presentation_relevance': row.get('presentation_relevance', 0),
                  'context': context, 'evidence': {'wins': row['wins'], 'games': row['games'],
                  'rate': 100 * row['wins'] / row['games'], 'source': {
                      'name': 'Demonstração sintética local · sem partidas observadas',
                      'synthetic': True, 'authorized': False}}}
        if comparison in ALLY_COMPARISONS:
            result['partnerId'] = row['opponent_id']
        groups['mesma_rota' if comparison == 'lane' else 'duplas_mesma_rota'].append(result)
    return groups


def champion_card_stats(statistics, champion, role, patch):
    """Champion consultation only: prefer measured data, otherwise identify the generated local base."""
    groups = {'mesma_rota': statistics.champion_card_lanes(champion, role, patch),
              'adversarios_outras_funcoes': [],
              'duplas_mesma_rota': statistics.champion_card_duos(champion, role, patch)}
    if any(groups.values()):
        return groups
    generated = demo_card_stats(champion, role, patch)
    for rows in generated.values():
        for row in rows:
            row['kind'] = 'statistical-local-generated'
            row['evidence']['source'].update(name='Base local gerada', catalog='bundled-generated',
                description='Percentuais e contagens sintéticos gerados para consulta visual. Não são partidas coletadas nem estatísticas verificadas. Não comprovam counters ou sinergias.')
    return generated


def read_batch(path):
    raw = _read(path)
    if path.suffix.lower() == '.csv':
        reader = csv.DictReader(io.StringIO(raw), strict=True)
        fields = reader.fieldnames or []
        if (len(fields) != len(set(fields)) or not FIELDS <= set(fields) <= FIELDS | REFERENCE | COMPARISON_FIELDS | RELATION_FIELDS
                or COMPARISON_FIELDS.intersection(fields) not in (set(), COMPARISON_FIELDS)):
            raise ValueError('Cabeçalho CSV inválido.')
        rows = []
        for row in reader:
            if all(row.get(key) == '' for key in COMPARISON_FIELDS):
                for key in COMPARISON_FIELDS:
                    row.pop(key)
            if row.get('team_relation') == '':
                row.pop('team_relation')
            for key in NUMBERS & row.keys():
                value = row[key]
                if key in REFERENCE and value == '':
                    del row[key]
                elif isinstance(value, str) and re.fullmatch(r'[0-9]{1,10}', value):
                    row[key] = int(value)
            rows.append(row)
            if len(rows) > MAX_ROWS:
                raise ValueError('Quantidade de registros inválida.')
        return rows
    if path.suffix.lower() != '.json':
        raise ValueError('Use um arquivo JSON ou CSV.')
    data = json.loads(raw)
    if not isinstance(data, dict) or type(data.get('schema')) is not int or data['schema'] != 1:
        raise ValueError('Schema JSON inválido.')
    return data.get('records')


def apply_batch(path, rows, apply=False, *, strict=False, **options):
    if not apply:
        return import_batch(_package(path), rows, **options)[1]
    lock_path = path.with_suffix('.lock')
    with lock_path.open('x'):
        pass
    temporary = None
    try:
        package, report = import_batch(_package(path), rows, **options)
        if report['accepted'] and (not strict or not report['rejected']):
            encoded = json.dumps(package, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8')
            if len(encoded) > MAX_BYTES:
                raise ValueError('Pacote resultante excede o limite.')
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
                temporary = Path(file.name)
                file.write(encoded)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary, path)
        return report
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        lock_path.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path)
    parser.add_argument('--batch', required=True)
    parser.add_argument('--revision', type=int, required=True)
    parser.add_argument('--patch', required=True)
    parser.add_argument('--catalog-dir', type=Path, required=True)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    try:
        champions = {row['id'] for row in (load_current(DATA) or {}).get('champions', [])}
        if not champions:
            raise ValueError('Catálogo local de campeões indisponível.')
        registry = _versioned(args.catalog_dir / 'matchup-sources.json', 'sources')['sources']
        report = apply_batch(args.catalog_dir / 'matchup-stats.json', read_batch(args.input), args.apply, batch=args.batch,
                             revision=args.revision, patch=args.patch, champions=champions, registry=registry)
        print(json.dumps({'applied': args.apply and bool(report['accepted']), **report}, ensure_ascii=False))
    except (OSError, ValueError, csv.Error, RecursionError) as error:
        parser.exit(2, f'{error}\n')


if __name__ == '__main__':
    main()
