"""Pacotes locais de configurações completas; nenhuma consulta de rede."""
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import re
import tempfile
from build_sanitizer import clean_complete

MAX_BYTES = 8 * 1024 * 1024
ROLES = {'TOP', 'JUNGLE', 'MID', 'ADC', 'SUPPORT'}
PATCH = re.compile(r'\d{1,3}\.\d{1,3}(?:\.\d{1,3})?\Z')


def validate_package(package, champions, items, styles):
    if not isinstance(package, dict) or set(package) != {'schema', 'patch', 'builds'} or type(package['schema']) is not int or package['schema'] != 1 or not isinstance(package['patch'], str) or not PATCH.fullmatch(package['patch']):
        raise ValueError('Pacote ou patch inválido')
    if not isinstance(package['builds'], list) or len(package['builds']) > 10000:
        raise ValueError('Lista de builds inválida')
    if not isinstance(champions, list) or not isinstance(items, list) or not isinstance(styles, list):
        raise ValueError('Catálogos de validação ausentes')
    champion_ids = {r['id'] for r in champions if isinstance(r, dict) and type(r.get('id')) is int}
    item_ids = {r['id'] for r in items if isinstance(r, dict) and type(r.get('id')) is int}
    style_map = {r['id']: r for r in styles if isinstance(r, dict) and type(r.get('id')) is int}
    if not champion_ids or not item_ids or not style_map: raise ValueError('Catálogos de validação vazios')
    seen_ids, seen_content = set(), set()
    fields = {'id','champion_id','role','mode','name','style','primary','secondary','runes','items','source','patch','win_rate','sample_games','purchase_order','order_basis'}
    for row in package['builds']:
        if not isinstance(row, dict) or set(row) != fields: raise ValueError('Campos de build inválidos')
        if not isinstance(row['id'], str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',row['id']) or row['id'] in seen_ids: raise ValueError('ID duplicado ou inválido')
        seen_ids.add(row['id'])
        if type(row['champion_id']) is not int or row['champion_id'] not in champion_ids: raise ValueError('Campeão desconhecido')
        if (row['mode'] == 'RIFT' and row['role'] not in ROLES) or (row['mode'] == 'ARAM' and row['role'] != 'ARAM') or row['mode'] not in ('RIFT','ARAM'): raise ValueError('Modo ou função inválido')
        for field in ('name','style','source'):
            if not isinstance(row[field],str) or not row[field].strip() or len(row[field])>160 or not row[field].isprintable(): raise ValueError('Texto inválido')
        if row['patch'] != package['patch']: raise ValueError('Patch inconsistente')
        if type(row['primary']) is not int or type(row['secondary']) is not int: raise ValueError('Árvores inválidas')
        primary, secondary = style_map.get(row['primary']), style_map.get(row['secondary'])
        runes=row['runes']
        if not primary or not secondary or row['primary']==row['secondary'] or row['secondary'] not in primary.get('allowed_sub_styles',[]): raise ValueError('Árvores inválidas')
        if (not isinstance(runes,list) or len(runes)!=9 or any(type(x) is not int for x in runes)
                or len(set(runes[:6])) != 6 or set(runes[:6]).intersection(runes[6:])): raise ValueError('Runas inválidas')
        ps,ss=primary.get('slots',[]),secondary.get('slots',[])
        if len(ps)!=7 or len(ss)!=7 or any(runes[i] not in ps[i].get('perks',[]) for i in range(4)) or any(runes[6+i] not in ps[4+i].get('perks',[]) for i in range(3)): raise ValueError('Posições de runas inválidas')
        secondary_slots=[next((i for i in range(1,4) if rid in ss[i].get('perks',[])),None) for rid in runes[4:6]]
        if None in secondary_slots or len(set(secondary_slots))!=2: raise ValueError('Runas secundárias inválidas')
        groups=row['items']
        if not isinstance(groups,dict) or set(groups)!={'starter','core','boots','complement','situational'}: raise ValueError('Grupos de itens inválidos')
        for key, ids in groups.items():
            if not isinstance(ids,list) or len(ids)>12 or any(type(i) is not int or i not in item_ids for i in ids) or len(set(ids))!=len(ids): raise ValueError('Itens desconhecidos ou duplicados')
        if not groups['core'] or not groups['starter'] or not groups['boots'] or not groups['complement']: raise ValueError('Configuração incompleta')
        order=row['purchase_order']; basis=row['order_basis']
        if not isinstance(order,list) or len(order)>30 or any(type(i) is not int or i not in item_ids for i in order) or (order and basis not in ('editorial','source')) or (not order and basis is not None): raise ValueError('Ordem inválida')
        if any(i not in sum(groups.values(),[]) for i in order): raise ValueError('Ordem contém item não relacionado')
        sample,rate=row['sample_games'],row['win_rate']
        if sample is not None and (type(sample) is not int or not 1<=sample<=100000000): raise ValueError('Amostra inválida')
        if rate is not None and (type(rate) not in (int,float) or not math.isfinite(rate) or not 0<=rate<=100 or sample is None): raise ValueError('Taxa inválida')
        fingerprint=json.dumps([row['champion_id'],row['role'],row['mode'],row['primary'],row['secondary'],runes,groups],sort_keys=True)
        if fingerprint in seen_content: raise ValueError('Configuração duplicada')
        seen_content.add(fingerprint)
    return copy.deepcopy(package)


def _atomic(path, content):
    fd, temp = tempfile.mkstemp(prefix='.build-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as output: output.write(content); output.flush(); os.fsync(output.fileno())
        os.replace(temp,path)
    finally:
        if os.path.exists(temp): os.unlink(temp)


def import_package(package, champions, items, styles, directory):
    validated=validate_package(package,champions,items,styles)
    payload={'package':validated,'champions':champions,'items':items,'styles':styles}
    raw=json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')
    if len(raw)>MAX_BYTES: raise ValueError('Pacote excede o limite')
    digest=hashlib.sha256(raw).hexdigest(); directory=Path(directory); directory.mkdir(parents=True,exist_ok=True)
    name='builds-'+validated['patch']+'-'+digest[:16]+'.json'; path=directory/name
    if path.exists() and path.read_bytes()!=raw: raise ValueError('Conflito de pacote')
    if not path.exists(): _atomic(path,raw)
    _atomic(directory/'current.json',json.dumps({'file':name,'sha256':digest}).encode('utf-8'))
    return name


def item_recipe(value, item_id, names):
    """Validate immediate recipe IDs; preserve duplicate components and empty recipes."""
    if not isinstance(value, list) or len(value) > 8:
        return None
    result = []
    for component in value:
        if isinstance(component, str) and re.fullmatch(r'[1-9][0-9]{0,6}', component):
            component = int(component)
        if (type(component) is not int or not 0 < component <= 9999999
                or component == item_id or str(component) not in names):
            return None
        result.append(component)
    return result


def _load_item_details(directory, patch, names):
    path = directory / f'item-details-{patch}.json'
    try:
        if path.stat().st_size > MAX_BYTES:
            return {}
        document = json.loads(path.read_text(encoding='utf-8'))
        if (not isinstance(document, dict) or type(document.get('schema')) is not int or document['schema'] != 1
                or document.get('patch') != patch or not isinstance(document.get('items'), list)
                or len(document['items']) > 10000):
            return {}
        details = {}
        for row in document['items']:
            if (not isinstance(row, dict) or type(row.get('id')) is not int
                    or str(row['id']) not in names or row['id'] in details
                    or type(row.get('cost')) is not int or not 0 <= row['cost'] <= 100000
                    or type(row.get('boots')) is not bool or not isinstance(row.get('attributes'), str)
                    or len(row['attributes']) > 350
                    or (row['attributes'] and not row['attributes'].isprintable())):
                return {}
            details[row['id']] = {key: row[key] for key in ('cost', 'boots', 'attributes')}
            if 'from' in row:
                recipe = item_recipe(row['from'], row['id'], names)
                if recipe is not None:
                    details[row['id']]['from'] = recipe
        return details
    except (OSError, ValueError, RecursionError):
        return {}


def load_package(directory, include_item_names=False):
    try:
        directory=Path(directory); pointer=json.loads((directory/'current.json').read_text(encoding='utf-8'))
        name=pointer['file']; digest=pointer['sha256']
        if not isinstance(name,str) or not re.fullmatch(r'builds-\d{1,3}\.\d{1,3}(?:\.\d{1,3})?-[0-9a-f]{16}\.json',name): raise ValueError('Arquivo inválido')
        path=directory/name
        if path.stat().st_size>MAX_BYTES: raise ValueError('Pacote excede limite')
        raw=path.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=digest: raise ValueError('Integridade inválida')
        payload=json.loads(raw)
        result = validate_package(payload['package'],payload['champions'],payload['items'],payload['styles'])
        if include_item_names:
            result['package_sha256'] = digest
            result['rune_styles'] = copy.deepcopy(payload['styles'])
            result['item_names'] = {str(row['id']): row['name'] for row in payload['items']
                                    if isinstance(row, dict) and type(row.get('id')) is int
                                    and isinstance(row.get('name'), str) and row['name'].strip()
                                    and len(row['name']) <= 200 and row['name'].isprintable()}
            result['item_details'] = _load_item_details(directory, result['patch'], result['item_names'])
        return result
    except (OSError,ValueError,TypeError,KeyError,RecursionError): return None


def find_complete(package,champion_id,role,mode,rules=None):
    if not package:
        return []
    return [clean for build in package['builds'] if (build['champion_id'], build['role'], build['mode']) == (champion_id, role, mode)
            if (clean := clean_complete(build, rules)) is not None]
