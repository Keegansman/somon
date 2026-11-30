"""Camada local de orientações M10B, conservadora e vinculada ao pacote ativo."""
import copy
import hashlib
import json
from collections import Counter
from pathlib import Path

PACKAGE_SHA = '8e3f5c531e965e708ad390d0c26a6d64131374b76d064aa3e2b6d1b194fda8b9'
BASE_SHA = '712BA98C8D9A5ED40A38BFB77BA1E55ABA4E538DF6A2963631B36B5FD19441CC'
GUIDANCE_SHA = '5322ebe05d1dc0fb6e4a9c21d4aaaca97fc41576f62fd676359e0b050f5f489b'
EVIDENCE_SHA = '7ec6d79e4ba8b21dfaeb566bb231dc45b86fb12820e8b5008b6811b8c9ab3a57'
# Apenas famílias verificadas contra o efeito oficial fornecido no pacote.
REVIEWED_ITEMS = {6676, 3073, 6631, 3071, 3026, 6333, 3075, 3065, 3036, 3033, 4005, 3110, 3107}


def load_guidance_m10b(directory, package):
    try:
        directory = Path(directory)
        pointer = json.loads((directory / 'current.json').read_text(encoding='utf-8'))
        if pointer.get('sha256') != PACKAGE_SHA or not package:
            return {}
        folder = directory / 'metadata-m10b'
        manifest = json.loads((folder / 'MANIFESTO_IMPORTACAO_M10B.json').read_text(encoding='utf-8'))
        if manifest.get('base_package_sha256') != BASE_SHA or manifest.get('guidance_sha256', '').lower() != GUIDANCE_SHA or manifest.get('evidence_sha256', '').lower() != EVIDENCE_SHA:
            return {}
        raw = (folder / 'ORIENTACOES_SITUACIONAIS_M10B.json').read_bytes()
        evidence = (folder / 'EVIDENCIAS_ORIENTACOES_M10B.json').read_bytes()
        if len(raw) > 10_000_000 or len(evidence) > 6_000_000 or hashlib.sha256(raw).hexdigest() != GUIDANCE_SHA or hashlib.sha256(evidence).hexdigest() != EVIDENCE_SHA:
            return {}
        data, evidence = json.loads(raw), json.loads(evidence)
        builds = {r['id']: r for r in package['builds']}
        if len(builds) != 820 or data.get('base_package_sha256') != BASE_SHA or data.get('builds_unchanged') is not True:
            return {}
        expected = {(b['id'], item) for b in builds.values() for item in b['items']['situational']}
        rows, evidence_rows = data['rows'], evidence['rows']
        if len(rows) != 3432 or len(expected) != 3432 or len(evidence_rows) != 3432:
            return {}
        proof = {r['orientation_id']: (r['build_id'], r['item_id']) for r in evidence_rows}
        if len(proof) != 3432:
            return {}
        result, seen = {}, set()
        for row in rows:
            build = builds[row['build_id']]; item = row['item_id']; key = (row['build_id'], item)
            if key in seen or key not in expected or row['orientation_id'] != f"{key[0]}:{item}" or proof.get(row['orientation_id']) != key or row['champion_id'] != build['champion_id'] or row['role'] != build['role'] or row['build_name'] != build['name'] or row.get('statistical_claim') is not False:
                return {}
            seen.add(key)
            if row['final_status'] == 'aprovada' and item in REVIEWED_ITEMS:
                # A referência automática a uma habilidade não demonstra sinergia.
                reason = row['why_buy'].split(' No plano ', 1)[0]
                fields = {'why': reason, 'against': row['against'], 'when': row['recommended_situation'], 'avoid': row['when_avoid']}
                if not all(isinstance(v, str) and v.isprintable() and len(v) <= 600 for v in fields.values()):
                    return {}
                result.setdefault(row['build_id'], {})[str(item)] = fields
        if seen != expected or Counter(r['final_status'] for r in rows) != {'aprovada': 3354, 'pendente': 78}:
            return {}
        return result
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        return {}


def for_builds(guidance, builds):
    return {row['id']: copy.deepcopy(guidance[row['id']]) for row in builds if row.get('id') in guidance}


# As famílias com divergência factual continuam indisponíveis até correção editorial.
BLOCKED_M10B1 = {2502, 2517, 3050, 3065, 3100, 3119, 3748, 4628, 6616, 6699}
# Pares examinados por função e efeito; nunca autorização para alterar inventário.
REVIEWED_PAIRS = {frozenset(x) for x in [(3033,3036), (3075,3143), (3075,3110),
    (3142,3814), (3102,3157), (6653,6655), (3135,4645), (3026,6333),
    (3071,6694), (3107,3190), (6617,6620), (3110,3143), (3137,4645)]}
M10B1_HASHES = {
    'ORIENTACOES_SITUACIONAIS_M10B1.json': 'dffce12d5b477028773a6a3e0b19b7f95c253b69261ec264daf74f3a47194b30',
    'BASE_VALIDADA_104_ITENS_M10B1.json': '1c7bf0f8022912c40c80817a72cc60091eb29b9b9e93ecfd25c3695fcf1b3713',
    'EVIDENCIAS_ORIENTACOES_M10B1.json': 'd9bf94de6876002c1a00e12930dfc4ac15049499da608804c7697fb38f0bd91f',
    'SUBSTITUICOES_FUNDAMENTADAS_M10B1.json': 'be7669e5948bcc40b55ad5842640946b39ed47136cc03179110ff171aac1d1cb',
    'PENDENCIAS_E_REJEICOES_M10B1.json': 'eae68b45efbd3305ac13bd6848983f2a2165cb6bfbef5ca409f07cc90ae8e49f',
    'MANIFESTO_IMPORTACAO_M10B1.json': '041de48b7ee52e0f869cf501e96270c645ed477c14351f7a9fc6c56b7742d0b2',
}


M10B2_HASHES = {
    'ORIENTACOES_SITUACIONAIS_M10B2.json': '7ec243ec59d717de366419508c6f8b88920daa07c71919f93c07d6f5e87cbbd1',
    'BASE_VALIDADA_104_ITENS_M10B2.json': 'e0fc8a99f4a61c4906a835db4839fa2b547be64f2698030be9420692ceb56421',
    'EVIDENCIAS_ORIENTACOES_M10B2.json': '8466ab259f504447f7cd2c43b8d5b512f68ef78f91ce7e7b35c5b0c7bdd98689',
    'SUBSTITUICOES_FUNDAMENTADAS_M10B2.json': 'a38dfcefb707c45e8f366dcac40ede7906e9fbb112e2607c9a69dbb661fdbbb7',
    'PENDENCIAS_E_BLOQUEIOS_M10B2.json': '3c86d7717e275bbdbe5651dabc0fcabcaf6691e7e60cddccdd48a8f6ac5de20c',
    'MANIFESTO_IMPORTACAO_M10B2.json': 'a71e9395b9721c2ec63eb24ba06754c01466f0ab248cf9aca7b389fb18f036c1',
}
REVIEWED_PAIRS_M10B2 = REVIEWED_PAIRS | {frozenset((2504, 3065)), frozenset((3504, 6616))}


def load_guidance_m10b1(directory, package):
    return _load_version(directory, package, 'M10B1', M10B1_HASHES, BLOCKED_M10B1, REVIEWED_PAIRS)


def load_guidance(directory, package):
    return _load_version(directory, package, 'M10B2', M10B2_HASHES, set(), REVIEWED_PAIRS_M10B2)


def _editorial_text(value, limit):
    return isinstance(value, str) and 0 < len(value) <= limit and bool(value.strip()) and value.isprintable()


def _valid_flexible_item(entry, base, equipment):
    if not isinstance(entry, dict) or set(entry) != {
        'item_id', 'situation', 'condition', 'rationale', 'source', 'review', 'incompatible_item_ids',
    }:
        return False
    item_id = entry['item_id']
    source, review, restrictions = entry['source'], entry['review'], entry['incompatible_item_ids']
    return (
        type(item_id) is int and item_id in equipment and item_id not in base and not equipment[item_id]['boots']
        and all(_editorial_text(entry[key], limit) for key, limit in (
            ('situation', 60), ('condition', 240), ('rationale', 320)))
        and isinstance(source, dict) and set(source) == {'name', 'ref'}
        and _editorial_text(source['name'], 100) and _editorial_text(source['ref'], 300)
        and isinstance(review, dict) and set(review) == {'status', 'revision'}
        and review['status'] == 'approved' and _editorial_text(review['revision'], 80)
        and isinstance(restrictions, list) and len(restrictions) <= 24
        and all(type(i) is int and i in equipment and i != item_id and i not in base for i in restrictions)
        and len(set(restrictions)) == len(restrictions)
    )


def _reviewed_flexible_plan(row, build, equipment, eligible):
    """Validate the explicit capacity and allowlist against the reviewed base."""
    review = row.get('plan_review')
    if not isinstance(review, dict) or set(review) != {'base_items', 'reserved_slots', 'approved_pairs'}:
        return None
    groups = ('starter', 'boots', 'core', 'complement')
    base = review['base_items']
    if (not isinstance(base, dict) or set(base) != set(groups)
            or any(base[key] != build['items'][key] for key in groups)
            or len(base['boots']) != 1 or not equipment.get(base['boots'][0], {}).get('boots')):
        return None
    reserved = review['reserved_slots']
    if type(reserved) is not int or reserved != int(build['role'] == 'SUPPORT'):
        return None
    final = base['boots'] + base['core'] + base['complement']
    capacity = 6 - len(final) - reserved
    if capacity not in (1, 2) or len(set(final)) != len(final):
        return None
    by_id = {entry['item_id']: entry for entry in eligible}
    pairs = review['approved_pairs']
    if not isinstance(pairs, list) or len(pairs) > 66 or (pairs and capacity < 2):
        return None
    seen = set()
    for pair in pairs:
        if not isinstance(pair, dict) or set(pair) != {'item_ids', 'condition'}:
            return None
        ids = pair['item_ids']
        if (not isinstance(ids, list) or len(ids) != 2 or any(type(i) is not int or i not in by_id for i in ids)
                or not _editorial_text(pair['condition'], 320)):
            return None
        first, second = ids
        key = frozenset(ids)
        if (first == second or key in seen or second in by_id[first]['incompatible_item_ids']
                or first in by_id[second]['incompatible_item_ids']):
            return None
        seen.add(key)
    return {'items': eligible, 'base_item_ids': final, 'reserved_slots': reserved, 'approved_pairs': pairs}


def load_flexible_builds(directory, package):
    """Only explicitly reviewed additions bound to the exact editorial build."""
    if not package or not package.get('package_sha256'):
        return {}
    try:
        directory = Path(directory)
        path = directory / 'flexible-builds.json'
        if path.stat().st_size > 4_000_000:
            return {}
        data = json.loads(path.read_bytes())
        if (type(data['schema']) is not int or data['schema'] not in (1, 2)
                or data['patch'] != package['patch'] or data['package_sha256'] != package['package_sha256']
                or not isinstance(data['builds'], list)):
            return {}
        builds = {row['id']: row for row in package['builds']}
        if len(data['builds']) > len(builds):
            return {}
        equipment = package.get('item_details', {})
        result = {}
        seen = set()
        for row in data['builds']:
            build_id = row['build_id']
            build = builds.get(build_id)
            if build_id in seen:
                return {}
            seen.add(build_id)
            if (not build or type(row['champion_id']) is not int
                    or any(row[key] != build[key] for key in ('champion_id', 'role', 'mode'))
                    or build['mode'] != 'RIFT' or row['essential_item_ids'] != build['items']['core']
                    or any(type(i) is not int for i in row['essential_item_ids'])):
                continue
            base = {i for key in ('starter', 'boots', 'core', 'complement') for i in build['items'][key]}
            items = row['complements']
            if not isinstance(items, list) or len(items) > 12:
                continue
            eligible = [entry for entry in items if _valid_flexible_item(entry, base, equipment)]
            if eligible and len({entry['item_id'] for entry in eligible}) == len(eligible):
                if data['schema'] == 1:
                    result[build_id] = eligible
                elif len(eligible) == len(items):
                    review = _reviewed_flexible_plan(row, build, equipment, eligible)
                    if review is not None:
                        result[build_id] = review
        return result
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        return {}


# Final upgrades branching from Bounty of Worlds in the local 16.22.1 item snapshot.
_SUPPORT_QUEST_FINAL_IDS = {3869, 3870, 3871, 3876, 3877}


def _purchase_comparison(row, build, equipment, reviewed):
    if not isinstance(reviewed, dict):
        return False
    base = reviewed['base_item_ids']
    notes = row['base']
    text_fields = ('why', 'when', 'limits')
    if (row['base_item_ids'] != base or not isinstance(notes, dict) or set(notes) != {str(i) for i in base}
            or not _editorial_text(row['source'], 180)
            or not isinstance(row['replacements'], list) or len(row['replacements']) > 24
            or not isinstance(row['combinations'], list) or len(row['combinations']) > 66
            or any(not _editorial_text(note[field], 420) for note in notes.values() for field in text_fields)):
        return False
    swaps = {}
    for entry in row['replacements']:
        item, old = entry['item_id'], entry['replaces']
        if (type(item) is not int or type(old) is not int or item in base or old not in base
                or item in swaps or item not in equipment or old not in equipment
                or equipment[item]['boots'] != (old in build['items']['boots'])
                or any(not _editorial_text(entry[field], 420) for field in text_fields)):
            return False
        swaps[item] = old
    additions = {entry['item_id'] for entry in reviewed['items']}
    mission = row.get('support_item_id')
    if mission is not None and (type(mission) is not int or reviewed['reserved_slots'] != 1
                                or mission not in _SUPPORT_QUEST_FINAL_IDS or mission not in equipment
                                or mission in base or mission in swaps or mission in additions):
        return False
    seen = set()
    for choice in row['combinations']:
        picked, extra = choice['replacements'], choice['addition']
        if (type(extra) is not int or extra not in additions or not isinstance(picked, list)
                or any(type(item) is not int or item not in swaps for item in picked)):
            return False
        removed = {swaps[item] for item in picked}
        items = (set(base) - removed) | set(picked) | {extra}
        key = (frozenset(picked), extra)
        if (key in seen or len(removed) != len(picked) or len(items) != len(base) + 1
                or len(items) + reviewed['reserved_slots'] != 6
                or sum(bool(equipment.get(item, {}).get('boots')) for item in items) != 1):
            return False
        seen.add(key)
    return True


def load_purchase_comparisons(directory, package, flexible_builds):
    """Project read-only comparisons for the exact active package and reviewed base."""
    if not package or not flexible_builds:
        return {}
    try:
        path = Path(directory) / 'purchase-comparisons.json'
        if path.stat().st_size > 4_000_000:
            return {}
        data = json.loads(path.read_bytes())
        if (type(data['schema']) is not int or data['schema'] != 1 or data['patch'] != package['patch']
                or data['package_sha256'] != package['package_sha256'] or not isinstance(data['builds'], dict)):
            return {}
        return {build['id']: row for build in package['builds']
                if (row := data['builds'].get(build['id'])) and
                _purchase_comparison(row, build, package['item_details'], flexible_builds.get(build['id']))}
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        return {}


def load_champion_cards(directory, package):
    """Load the local P15 projection only for the exact active editorial package."""
    if not package:
        return {}
    path = Path(directory) / 'champion-cards-p15.json'
    try:
        if path.stat().st_size > 4_000_000:
            return {}
        data = json.loads(path.read_bytes())
        if (data['schema'] == 1 and data['patch'] == package['patch']
                and data['package_sha256'] == package['package_sha256']
                and isinstance(data['champions'], dict) and isinstance(data['rune_names'], dict)
                and data['stats_groups'] == ['mesma_rota', 'adversarios_outras_funcoes', 'duplas_mesma_rota']):
            return data
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        pass
    return {}


def _load_version(directory, package, version, hashes, blocked, reviewed_pairs):
    """Falha fechada: verifica overlay completo antes de expor qualquer entrada."""
    try:
        directory = Path(directory)
        if json.loads((directory / 'current.json').read_text(encoding='utf-8')).get('sha256') != PACKAGE_SHA or not package:
            return {}
        data = {}
        for name, digest in hashes.items():
            path = directory / f'metadata-{version.lower()}' / name
            if path.stat().st_size > 7_000_000:
                return {}
            raw = path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != digest:
                return {}
            data[name] = json.loads(raw)
        manifest = data[f'MANIFESTO_IMPORTACAO_{version}.json']
        overlay = data[f'ORIENTACOES_SITUACIONAIS_{version}.json']
        if manifest.get('base_package_sha256') != BASE_SHA or overlay.get('base_package_sha256') != BASE_SHA or overlay.get('schema') != 2 or overlay.get('builds_unchanged') is not True:
            return {}
        builds = {b['id']: b for b in package['builds']}
        item_rows = data[f'BASE_VALIDADA_104_ITENS_{version}.json']['rows']
        items = {r['item_id']: r for r in item_rows}
        if len(builds) != 820 or len(items) != 104 or len(item_rows) != 104:
            return {}
        expected = {(b['id'], i) for b in builds.values() for i in b['items']['situational']}
        rows = overlay['rows']; evid = data[f'EVIDENCIAS_ORIENTACOES_{version}.json']['rows']
        proof = {r['orientation_id']: r for r in evid}
        pending_name = 'PENDENCIAS_E_REJEICOES_M10B1.json' if version == 'M10B1' else 'PENDENCIAS_E_BLOQUEIOS_M10B2.json'
        pending = data[pending_name]['rows']
        if len(expected) != 3432 or len(rows) != 3432 or len(proof) != 3432 or len(evid) != 3432 or len(pending) != 134:
            return {}
        result, seen, status_by_key = {}, set(), {}
        for row in rows:
            build = builds[row['build_id']]; item = row['item_id']; key = (row['build_id'], item)
            identifier = f"{key[0]}:{item}"; proof_row = proof.get(identifier, {})
            if (key in seen or key not in expected or row['orientation_id'] != identifier or
                row['champion_id'] != build['champion_id'] or row['role'] != build['role'] or
                row['build_name'] != build['name'] or row['item'] != items[item]['name_pt'] or
                row['item_fact_ref'] != item or proof_row.get('item_fact', {}).get('item_id') != item or
                proof_row.get('status') != row['status'] or row.get('statistical_claim') is not False):
                return {}
            seen.add(key); status_by_key[key] = row['status']
            if row['status'] == 'verificada' and item not in blocked:
                if row.get('source_observed_for_role') is not True:
                    return {}
                fields = {name: row[name] for name in ('why', 'against', 'when', 'avoid')}
                if not all(isinstance(v, str) and v.isprintable() and len(v) <= 800 for v in fields.values()):
                    return {}
                # A presença numa fonte não comprova a combinação editorial.
                fields['why'] = fields['why'].split(' A fonte específica registra', 1)[0]
                result.setdefault(key[0], {})[str(item)] = fields
        if seen != expected or Counter(status_by_key.values()) != {'verificada': 3298, 'pendente': 134} or {r['orientation_id'] for r in pending} != {r['orientation_id'] for r in rows if r['status'] == 'pendente'}:
            return {}
        swaps = data[f'SUBSTITUICOES_FUNDAMENTADAS_{version}.json']['rows']
        if len(swaps) != 146 or len({s['substitution_id'] for s in swaps}) != 146:
            return {}
        for swap in swaps:
            bid = swap['build_id']; current = swap['original_item_id']; alt = swap['alternative_item_id']; build = builds[bid]
            if (swap['substitution_id'] != f'{bid}:{current}:{alt}' or current == alt or
                swap['champion_id'] != build['champion_id'] or swap['role'] != build['role'] or
                status_by_key.get((bid, current)) != 'verificada' or status_by_key.get((bid, alt)) != 'verificada' or
                swap['original_item'] != items[current]['name_pt'] or swap['alternative_item'] != items[alt]['name_pt'] or
                swap.get('compatible_with_build') is not True or swap.get('status') != 'aprovada' or swap.get('statistical_claim') is not False):
                return {}
            if current in blocked or alt in blocked or frozenset((current, alt)) not in reviewed_pairs:
                continue
            fields = {k: swap[k] for k in ('original_item', 'alternative_item', 'original_function', 'alternative_function', 'tradeoff', 'condition')}
            if not all(isinstance(v, str) and v.isprintable() and len(v) <= 800 for v in fields.values()):
                return {}
            fields.update(original_item_id=current, alternative_item_id=alt)
            result[bid][str(current)].setdefault('substitutions', []).append(fields)
        return result
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        return {}
