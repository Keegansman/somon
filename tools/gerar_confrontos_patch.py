"""Gera apenas demonstração sintética; importa lotes reais fornecidos e autorizados."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from build_packages import load_package
from matchup_stats import DATA, DEMO_SOURCE, MAX_BYTES, _package, _versioned, apply_batch, import_batch, read_batch
from offline_builds import load_current


GENERATOR = 'D08.5.37-demo-v3'
# Presentation scenarios, not measured popularity or a patch-specific meta ranking.
PRIMARY_ROLES = {
    'TOP': [122, 114, 24, 106, 164, 266, 58, 86, 82, 875, 92, 420, 516, 897, 887, 150, 98, 54, 75, 36],
    'JUNGLE': [64, 19, 20, 59, 104, 234, 254, 121, 141, 203, 120, 5, 76, 60, 33, 32, 113, 876, 56],
    'MID': [103, 238, 157, 61, 134, 112, 55, 7, 84, 90, 105, 1, 4, 38, 245, 517, 777, 136],
    'ADC': [202, 51, 22, 81, 222, 119, 236, 145, 18, 21, 15, 67, 110, 498, 429, 523, 221, 360, 96, 29],
    'SUPPORT': [89, 111, 412, 117, 40, 201, 12, 53, 267, 497, 526, 555, 16, 43, 25, 37, 235, 902, 888],
}
SECONDARY_ROLES = {'TOP': [8, 13, 50, 67, 79, 85, 133], 'JUNGLE': [30, 63, 143, 91],
                   'MID': [18, 50, 115, 126], 'ADC': [45, 50, 115, 147, 30],
                   'SUPPORT': [50, 63, 78, 80, 99, 101, 143, 161, 518]}


def sampling_band(champion, role):
    if champion in PRIMARY_ROLES[role]:
        return (18200, 34800)
    if champion in SECONDARY_ROLES[role]:
        return (2400, 5800)
    # Keep the consulted off-role champion accessible, without a large invented sample.
    return (100, 900)


def synthetic_games(champion, role, other, other_role, comparison, used=()):
    if comparison == 'lane':
        low, high = min(sampling_band(champion, role), sampling_band(other, other_role))
    elif champion in PRIMARY_ROLES[role] and other in PRIMARY_ROLES[other_role]:
        low, high = 12300, 24700
    else:
        low, high = min(sampling_band(champion, role), sampling_band(other, other_role))
    key = f'{champion}:{role}:{other}:{other_role}:{comparison}'.encode('ascii')
    value = low + int.from_bytes(hashlib.sha256(key).digest()[:8], 'big') % (high - low + 1)
    # Deterministic collision resolution, with no repeated or round counts within a consultation.
    while value in used or value % 10 == 0:
        value = low + (value - low + 1) % (high - low + 1)
    return value


def generate_demo(package, patch='26.22'):
    if not package or package['patch'] != patch:
        raise ValueError('O patch precisa corresponder ao catálogo ativo.')
    pools = {role: sorted({row['champion_id'] for row in package['builds']
                          if row['mode'] == 'RIFT' and row['role'] == role})
             for role in ('TOP', 'JUNGLE', 'MID', 'ADC', 'SUPPORT')}
    favorites = {'SUPPORT': [89, 111, 412, 117, 40], 'ADC': [202, 51, 22],
                 'JUNGLE': [64, 19, 20], 'MID': [103, 238, 157]}
    partner_roles = {'TOP': 'JUNGLE', 'JUNGLE': 'MID', 'MID': 'JUNGLE', 'ADC': 'SUPPORT', 'SUPPORT': 'ADC'}
    records = []
    for index, (role, pool) in enumerate(pools.items()):
        for champion in pool:
            primary = [id_ for id_ in PRIMARY_ROLES[role] if id_ in pool and id_ != champion]
            secondary = [id_ for id_ in SECONDARY_ROLES[role] if id_ in pool and id_ != champion]
            if len(primary) < 10:
                raise ValueError('Catálogo insuficiente para dez exemplos distintos por função.')
            # Bot retains one explicitly allowed APC scenario; off-role anomalies never enter this pool.
            opponents = primary[:9] + [secondary[champion % len(secondary)]] if role == 'ADC' and secondary else primary[:10]
            partner_role = partner_roles[role]
            partners = list(dict.fromkeys(favorites.get(partner_role, []) + PRIMARY_ROLES[partner_role]))
            partners = [id_ for id_ in partners if id_ != champion and id_ in pools[partner_role]][:5]
            if len(partners) != 5:
                raise ValueError('Catálogo insuficiente para cinco parceiros simulados.')
            used_games = set()
            for offset, (other, other_role, comparison) in enumerate(
                    [(id_, role, 'lane') for id_ in opponents] +
                    [(id_, partner_role, 'bot_duo' if {role, partner_role} == {'ADC', 'SUPPORT'} else 'ally_role') for id_ in partners]):
                seed = champion * 13 + other * 7 + index * 11 + offset
                rate = 44 + seed % 6 if offset < 5 else 51 + seed % (7 if offset < 10 else 5)
                games = synthetic_games(champion, role, other, other_role, comparison, used_games)
                used_games.add(games)
                records.append({'champion_id': champion, 'opponent_id': other, 'role': role,
                                'opponent_role': other_role, 'mode': 'RIFT', 'patch': patch,
                                'queue': 420, 'region': 'BR1', 'tier': 'emerald_plus',
                                'comparison_type': comparison, 'team_relation': 'opponent' if comparison == 'lane' else 'ally',
                                'wins': games * rate // 100, 'games': games, 'source_id': DEMO_SOURCE,
                                'synthetic': True, 'presentation_relevance': 2 if other in PRIMARY_ROLES[other_role] else 1})
    return {'schema': 1, 'scope': 'demo', 'synthetic': True, 'generator': GENERATOR, 'patch': patch,
            'notice': 'Percentuais e amostras sintéticos. Faixas de apresentação por função, sem frequência de rota medida ou partidas observadas.',
            'records': records}


def write_demo(path, data):
    path = Path(path).resolve()
    if path.name.casefold() in {'matchup-stats.json', 'matchup-sources.json'} or path.parent.name.casefold() == 'matchup-stats':
        raise ValueError('Demonstração não pode usar o diretório/arquivos do catálogo real.')
    encoded = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8')
    if path.exists():
        if path.stat().st_size > MAX_BYTES:
            raise ValueError('Destino excede o limite; arquivo preservado.')
        previous = path.read_bytes()
        if previous == encoded:
            return False
        old = json.loads(previous)
        if not isinstance(old, dict) or old.get('scope') != 'demo' or old.get('generator') not in {GENERATOR, 'D08.5.34-demo-v1', 'D08.5.36-demo-v2'}:
            raise ValueError('O destino contém outro arquivo; ele foi preservado.')
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return True


def import_real(input_path, directory, *, batch, revision, patch='26.22', apply=False, today=None):
    directory = Path(directory)
    rows = read_batch(Path(input_path))
    registry = _versioned(directory / 'matchup-sources.json', 'sources')['sources']
    package = _package(directory / 'matchup-stats.json')
    previous = package['batches'].get(batch)
    if previous and revision < previous['revision']:
        raise ValueError('A revisão é anterior à revisão instalada.')
    base = package
    if previous and revision == previous['revision']:
        base = {'schema': 1, 'batches': {key: value for key, value in package['batches'].items() if key != batch}}
    champions = {row['id'] for row in (load_current(DATA) or {}).get('champions', [])}
    if not champions:
        raise ValueError('Catálogo oficial local indisponível.')
    options = dict(batch=batch, revision=revision, patch=patch, champions=champions, registry=registry, today=today)
    _, report = import_batch(base, rows, **options)
    result = {**report, 'applied': False, 'unchanged': False}
    if report['rejected'] or not report['accepted']:
        return result
    canonical = lambda records: sorted(json.dumps(row, sort_keys=True, separators=(',', ':')) for row in records)
    if previous and revision == previous['revision']:
        if previous['patch'] != patch or canonical(previous['records']) != canonical(rows):
            raise ValueError('A mesma revisão contém dados diferentes. Forneça uma nova revisão.')
        return {**result, 'unchanged': True}
    if apply:
        # Reuse the existing lock, import_batch validation and atomic writer. Never write the source registry.
        report = apply_batch(directory / 'matchup-stats.json', rows, True, strict=True, **options)
        result = {**report, 'applied': bool(report['accepted']) and not report['rejected'], 'unchanged': False}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--demo', action='store_true')
    mode.add_argument('--input', type=Path, help='Lote JSON/CSV real com contagens verificadas')
    parser.add_argument('--patch', default='26.22')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--catalog-dir', type=Path)
    parser.add_argument('--batch')
    parser.add_argument('--revision', type=int)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    try:
        if args.demo or args.input is None:
            if args.apply or args.catalog_dir or args.batch or args.revision is not None:
                raise ValueError('Demonstração não usa registro de fontes, revisão real ou --apply.')
            data = generate_demo(load_package(DATA / 'build-patches'), args.patch)
            path = args.output or DATA / f'demo-matchups-{args.patch}.json'
            changed = write_demo(path, data)
            result = {'scope': 'demo', 'synthetic': True, 'records': len(data['records']),
                      'changed': changed, 'output': str(path)}
        else:
            if args.output or not args.catalog_dir or not args.batch or args.revision is None:
                raise ValueError('Importação real requer --catalog-dir, --batch e --revision; não usa --output.')
            result = import_real(args.input, args.catalog_dir, batch=args.batch, revision=args.revision,
                                 patch=args.patch, apply=args.apply)
        print(json.dumps(result, ensure_ascii=False))
        return 1 if result.get('rejected') else 0
    except (OSError, ValueError, TypeError, KeyError, RecursionError) as error:
        parser.exit(2, f'Operação cancelada: {error}\n')


if __name__ == '__main__':
    sys.exit(main())
