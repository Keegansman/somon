"""Exporta itens do Data Dragon para o catálogo de validação de Summoner's Rift."""
import argparse
import json
from pathlib import Path
import re


def filter_items(document, version):
    if not isinstance(document, dict) or document.get('type') != 'item' or document.get('version') != version:
        raise ValueError('Versão ou tipo do catálogo não corresponde ao solicitado.')
    data, basic = document.get('data'), document.get('basic')
    if not isinstance(data, dict) or not isinstance(basic, dict):
        raise ValueError('Catálogo oficial incompleto.')
    output = []
    for key, item in data.items():
        if not isinstance(key, str) or not re.fullmatch(r'[1-9][0-9]{0,5}', key) or not isinstance(item, dict):
            continue
        item_id = int(key)
        maps, gold = item.get('maps'), item.get('gold')
        if not isinstance(maps, dict) or maps.get('11') is not True or not isinstance(gold, dict) or gold.get('purchasable') is not True:
            continue
        if item.get('inStore', basic.get('inStore')) is not True or item.get('hideFromAll', basic.get('hideFromAll', False)) is not False:
            continue
        name = item.get('name')
        if not isinstance(name, str) or not name.strip() or len(name) > 200:
            continue
        output.append({'id': item_id, 'name': name})
    return sorted(output, key=lambda row: row['id'])


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--version', default='16.22.1')
    args=parser.parse_args()
    try:
        if args.source.stat().st_size > 8*1024*1024: raise ValueError('Arquivo excede o limite.')
        source=json.loads(args.source.read_text(encoding='utf-8-sig'))
        items=filter_items(source,args.version)
        if not items: raise ValueError('Nenhum item elegível.')
        with args.output.open('x',encoding='utf-8',newline='\n') as out:
            json.dump(items,out,ensure_ascii=False,indent=2);out.write('\n')
    except (OSError,ValueError,TypeError) as exc:
        parser.exit(1,f'Exportação não concluída: {exc}\n')
    print(f'{len(items)} itens de Summoner’s Rift exportados; versão {args.version}.')

if __name__ == '__main__': main()
