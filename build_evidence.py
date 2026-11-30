"""Evidências editoriais locais, vinculadas por hash ao pacote de builds ativo."""
import copy
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit

CONFIDENCE = {'confirmação forte', 'confirmação parcial', 'evidência limitada'}
MAX_BYTES = 2 * 1024 * 1024


def _text(value, maximum=500):
    if value is None: return None
    if not isinstance(value, str) or len(value) > maximum or not value.isprintable():
        raise ValueError('Texto de evidência inválido')
    return value


def _url(value):
    if value is None: return None
    _text(value, 500)
    parsed = urlsplit(value)
    if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError('Fonte inválida')
    return value


def load_evidence(directory, package):
    """Falha fechada para arquivos divergentes; nunca modifica o pacote ativo."""
    try:
        directory = Path(directory)
        pointer = json.loads((directory / 'current.json').read_text(encoding='utf-8'))
        location = directory / 'metadata-v1.0-candidato'
        manifest = json.loads((location / 'evidence-binding.json').read_text(encoding='utf-8'))
        if not isinstance(package, dict) or pointer.get('sha256') != manifest.get('active_package_sha256'):
            return {}
        path = location / 'EVIDENCIAS_820_v1_0_CANDIDATO.json'
        if path.stat().st_size > MAX_BYTES: raise ValueError('Evidências excedem limite')
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != manifest.get('evidence_sha256'): raise ValueError('Hash de evidências divergente')
        body = json.loads(raw)
        if not isinstance(body, dict) or body.get('schema') != 1 or not isinstance(body.get('rows'), list): raise ValueError('Formato inválido')
        expected = {r['id']: (r['champion_id'], r['role']) for r in package.get('builds', [])}
        if len(expected) != len(package.get('builds', [])) or len(body['rows']) != len(expected): raise ValueError('Cobertura inválida')
        result = {}
        for row in body['rows']:
            if not isinstance(row, dict): raise ValueError('Entrada inválida')
            identifier = row.get('build_id')
            if identifier in result or identifier not in expected or (row.get('champion_id'), row.get('role')) != expected[identifier] or row.get('confidence') not in CONFIDENCE:
                raise ValueError('Identidade ou confiança divergente')
            sources = row.get('evidence'); pending = row.get('pending')
            if not isinstance(sources, list) or len(sources) > 10 or not isinstance(pending, list) or len(pending) > 20: raise ValueError('Fontes inválidas')
            clean = []
            for source in sources:
                if not isinstance(source, dict) or source.get('validates_combination') is not False: raise ValueError('Escopo inválido')
                clean.append({'source': _text(source.get('source'), 100), 'url': _url(source.get('url')),
                    'runes_url': _url(source.get('runes_url')), 'patch': _text(source.get('patch'), 80),
                    'region': _text(source.get('region'), 100), 'rank': _text(source.get('rank'), 100),
                    'queue': _text(source.get('queue'), 100), 'scope': _text(source.get('scope'), 500)})
            result[identifier] = {'confidence': row['confidence'], 'sources': clean,
                                  'pending': [_text(note, 500) for note in pending]}
        return result
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        return {}


def for_builds(evidence, builds):
    return {row['id']: copy.deepcopy(evidence[row['id']]) for row in builds
            if isinstance(row, dict) and row.get('id') in evidence}
