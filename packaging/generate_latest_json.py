"""Generate the SOMON update manifest for a GitHub Release asset."""

import argparse
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from urllib.parse import quote


ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description='Gera o latest.json para a Release do SOMON.')
    parser.add_argument('installer', type=Path, help='Caminho do instalador .exe')
    parser.add_argument('version', help='Versão da Release, por exemplo 1.3.0')
    parser.add_argument('--notes', default='', help='Resumo das novidades')
    parser.add_argument('--published-at', type=date.fromisoformat, default=date.today(), metavar='AAAA-MM-DD')
    parser.add_argument('--output', type=Path, default=ROOT / 'dist/latest.json')
    args = parser.parse_args()
    if not re.fullmatch(r'(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}', args.version):
        parser.error('A versão deve seguir o formato X.Y.Z.')
    if args.installer.suffix.lower() != '.exe' or not args.installer.is_file() or not args.installer.stat().st_size:
        parser.error('Informe um instalador .exe existente e não vazio.')
    if len(args.notes) > 4000:
        parser.error('O resumo pode ter até 4000 caracteres.')
    if args.output.resolve() == args.installer.resolve():
        parser.error('O manifesto e o instalador precisam ser arquivos separados.')

    with args.installer.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    asset = quote(args.installer.name, safe='')
    manifest = {
        'version': args.version,
        'url': f'https://github.com/Keegansman/somon/releases/download/v{args.version}/{asset}',
        'sha256': digest,
        'notes': args.notes.strip(),
        'published_at': args.published_at.isoformat(),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(mode='w', encoding='utf-8', newline='\n', dir=args.output.parent, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(manifest, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(args.output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    print(args.output.resolve())


if __name__ == '__main__':
    main()
