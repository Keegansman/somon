"""Importação local validada; não acessa a rede nem altera o pacote anterior."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from build_packages import import_package
from offline_builds import load_current


def main():
    parser=argparse.ArgumentParser(description='Importar pacote local de builds completas')
    parser.add_argument('package',type=Path)
    parser.add_argument('--items',required=True,type=Path,help='JSON: lista do catálogo local de itens, com id')
    parser.add_argument('--runes',required=True,type=Path,help='JSON: catálogo local normalizado, com styles e slots')
    parser.add_argument('--destination',type=Path,default=Path(__file__).resolve().parents[1]/'offline-data'/'build-patches')
    args=parser.parse_args()
    try:
        base=load_current()
        if not base: raise ValueError('Catálogo de campeões local indisponível')
        if any(p.stat().st_size > 8*1024*1024 for p in (args.package,args.items,args.runes)): raise ValueError('Arquivo excede o limite')
        package=json.loads(args.package.read_text(encoding='utf-8'))
        items=json.loads(args.items.read_text(encoding='utf-8'))
        runes=json.loads(args.runes.read_text(encoding='utf-8'))
        result=import_package(package,base['champions'],items,runes['styles'],args.destination)
    except (OSError,ValueError,TypeError,KeyError,RecursionError) as exc:
        parser.exit(1,'Importação cancelada; versão anterior preservada. '+str(exc)+'\n')
    print('Pacote validado:',result,'· configurações:',len(package['builds']))

if __name__=='__main__': main()
