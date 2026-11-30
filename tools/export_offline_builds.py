"""Gera um retrato imutável de cache público validado; não acessa a rede."""
import argparse
import json
from pathlib import Path
import re
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from build_cache import _build, _catalog

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('cache', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--trend', required=True)
    parser.add_argument('--patch', help='Patch declarado pela fonte para todas as entradas exportadas')
    parser.add_argument('--matchups-json', type=Path, help='Lista local normalizada de confrontos já verificados')
    args = parser.parse_args()
    if not re.fullmatch(r'\d{1,3}\.\d{1,3}(?:\.\d{1,3})?', args.trend):
        parser.error('Versão de tendência inválida')
    if args.patch and not re.fullmatch(r'\d{1,3}\.\d{1,3}(?:\.\d{1,3})?', args.patch):
        parser.error('Patch inválido')
    catalog = _catalog(json.loads((args.cache / 'catalog.json').read_text(encoding='utf-8'))['data'])
    allowed = {r['id'] for r in catalog}
    rows = []
    for path in sorted((args.cache / 'entries').glob('*.json')):
        if path.stat().st_size > 256 * 1024: continue
        try:
            raw = json.loads(path.read_text(encoding='utf-8')); data = raw['data']
            match = re.fullmatch(r'([1-9]\d{0,4})-(TOP|JUNGLE|MID|ADC|SUPPORT)\.json', path.name)
            if not match or raw['version'] != 1: continue
            key = (int(match.group(1)), match.group(2))
            data = _build(data, key)
            if key[0] not in allowed or data['source_trend_version'] != args.trend: continue
            if args.patch and data['patch'] != args.patch: continue
            rows.append({'cached_at': raw['cached_at'], 'data': data})
        except (KeyError, TypeError, ValueError, OSError): continue
    matchups = json.loads(args.matchups_json.read_text(encoding='utf-8')) if args.matchups_json else []
    package = {'schema': 1, 'version': ('patch-' + args.patch if args.patch else 'trend-' + args.trend), 'patch': args.patch,
               'source_trend_version': args.trend, 'champions': catalog, 'builds': rows, 'matchups': matchups}
    if args.output.exists(): raise SystemExit('Destino já existe; preservado.')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(package, ensure_ascii=False, separators=(',', ':'))
    if len(encoded.encode('utf-8')) > 8 * 1024 * 1024: raise SystemExit('Pacote excede o limite.')
    # Validate before writing the requested destination; never overwrite an older package.
    from offline_builds import validate_package
    validate_package(package)
    with args.output.open('x', encoding='utf-8') as output: output.write(encoded)
    print('Campeões:', len(catalog), 'Entradas:', len(rows))

if __name__ == '__main__': main()
