"""Fichas editoriais locais para a Demonstração do Draft."""
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from build_packages import PATCH, ROLES

MAX_BYTES = 256 * 1024
MAX_PLANS = 100
PLAN_TEXT = ('ownName', 'opponentName', 'roleLabel', 'research', 'title',
             'review', 'summary', 'strengths', 'limits', 'confidence')
PLAN_FIELDS = set(PLAN_TEXT) | {'scene', 'ownId', 'opponentId', 'role', 'mode',
                               'patch', 'briefing', 'sources', 'buildIds',
                               'editorialStatus', 'confidenceLevel'}
BRIEF_TEXT = ('label', 'brief', 'heading', 'body')


def _text(value, limit=1000):
    return isinstance(value, str) and 0 < len(value) <= limit and bool(value.strip()) and value.isprintable()


def _source(entry):
    if not isinstance(entry, list) or len(entry) != 2 or not _text(entry[0], 120) or not _text(entry[1], 500):
        return False
    try:
        url = urlsplit(entry[1])
        return (url.scheme == 'https' and bool(url.hostname) and url.username is None
                and url.password is None and url.port in (None, 443)
                and not any(ch.isspace() or ch == '\\' for ch in entry[1]))
    except ValueError:
        return False


def _valid_plan(row, champions):
    if not isinstance(row, dict) or not PLAN_FIELDS <= row.keys() <= PLAN_FIELDS | {'sourceVersion', 'candidateScope'}:
        return False
    if (not all(_text(row[field]) for field in PLAN_TEXT)
            or ('sourceVersion' in row and not _text(row['sourceVersion'], 200))
            or ('candidateScope' in row and row['candidateScope'] != 'demo')
            or not _text(row['scene'], 80) or not re.fullmatch(r'matchup(?:-[a-z0-9]+)*', row['scene'])
            or row['editorialStatus'] != 'reviewed' or row['confidenceLevel'] not in ('documented', 'qualified')
            or not _text(row['patch'], 20) or not PATCH.fullmatch(row['patch'])):
        return False
    own, opponent, role, mode = (row[field] for field in ('ownId', 'opponentId', 'role', 'mode'))
    if (type(own) is not int or type(opponent) is not int or own == opponent
            or champions.get(own) != row['ownName'] or champions.get(opponent) != row['opponentName']
            or not ((mode == 'RIFT' and isinstance(role, str) and role in ROLES)
                    or (mode == 'ARAM' and role == 'ARAM'))):
        return False
    brief, sources, ids = (row[field] for field in ('briefing', 'sources', 'buildIds'))
    return (isinstance(brief, list) and len(brief) == 3
            and all(isinstance(point, dict) and set(point) == {*BRIEF_TEXT, 'icon'}
                    and point['icon'] in ('shield', 'eye', 'spark')
                    and all(_text(point[field]) for field in BRIEF_TEXT) for point in brief)
            and isinstance(sources, list) and 1 <= len(sources) <= 12 and all(_source(link) for link in sources)
            and isinstance(ids, list) and len(ids) <= 12
            and all(_text(value, 80) and re.fullmatch(r'[a-zA-Z0-9_-]+', value) for value in ids)
            and len(set(ids)) == len(ids))


def _build_options(plan, builds, item_names):
    options = []
    for build_id in plan['buildIds']:
        row = builds.get(build_id)
        if row and (row['champion_id'], row['role'], row['mode'], row['patch']) == (
                plan['ownId'], plan['role'], plan['mode'], plan['patch']):
            options.append({'id': build_id, 'name': row['name'], 'keystone': row['runes'][0],
                            'core': [item_names.get(str(item), f'Item {item}') for item in row['items']['core']],
                            'coreIds': row['items']['core'], 'runeIds': row['runes'][:6]})
    return options


def load_draft_plan_catalog(path, champions, build_package):
    """Read and validate once. Omit ambiguous or unreviewed plans and unresolved build links."""
    try:
        with Path(path).open('rb') as file:
            data = file.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            return None
        catalog = json.loads(data.decode('utf-8'))
    except (OSError, ValueError, RecursionError):
        return None
    if (not isinstance(catalog, dict) or set(catalog) != {'schema', 'revision', 'scope', 'plans'}
            or type(catalog['schema']) is not int or catalog['schema'] != 1 or catalog['scope'] != 'demo'
            or type(catalog['revision']) is not int or not 1 <= catalog['revision'] <= 2**31 - 1
            or not isinstance(catalog['plans'], list) or len(catalog['plans']) > MAX_PLANS):
        return None

    names = {row['id']: row['name'] for row in champions}
    package = build_package or {}
    builds = {row['id']: row for row in package.get('builds', []) if row['patch'] == package.get('patch')}
    item_names = package.get('item_names', {})
    by_scene, by_key = {}, {}
    for row in catalog['plans']:
        if not _valid_plan(row, names):
            continue
        key = (row['ownId'], row['opponentId'], row['role'], row['mode'], row['patch'])
        by_scene.setdefault(row['scene'], []).append((key, row))
        by_key[key] = by_key.get(key, 0) + 1
    plans = [{**row, 'buildOptions': _build_options(row, builds, item_names)}
             for entries in by_scene.values() if len(entries) == 1
             for key, row in entries if by_key[key] == 1]
    return {**catalog, 'plans': plans}
