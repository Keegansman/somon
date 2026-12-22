"""Catálogo local das lojas de Rift, ARAM e Arena, fixado no Data Dragon 16.23.1."""

from collections import Counter, defaultdict
import html
import json
import math
import re
import sqlite3
import threading
import time
import unicodedata

from champion_assets import ChampionAssets, ChampionAssetsError


PATCH = '16.23.1'
CACHE_FILE = f'items-hub-pt_BR-{PATCH}.json'
DATA_PATH = f'/cdn/{PATCH}/data/pt_BR/item.json'
MAPS = {'11': 'RIFT', '12': 'ARAM', '30': 'ARENA'}
GUARDIANS = {2051, 3112, 3177, 3184}
STARTERS = {1054, 1055, 1056, 1082, 1083} | GUARDIANS
STAT_NAMES = {
    'dano de ataque': 'ad', 'poder de habilidade': 'ap', 'vida': 'health',
    'armadura': 'armor', 'resistencia magica': 'mr', 'mana': 'mana',
    'velocidade de ataque': 'as', 'chance de acerto critico': 'crit',
    'dano de acerto critico': 'crit_damage', 'aceleracao de habilidade': 'haste',
    'regeneracao de mana base': 'mana_regen', 'regeneracao de vida base': 'health_regen',
    'velocidade de movimento': 'move_speed', 'roubo de vida': 'lifesteal',
    'letalidade': 'lethality', 'cura e resistencia do escudo': 'heal_shield',
    'penetracao de armadura': 'armor_pen', 'penetracao magica': 'magic_pen',
    'tenacidade': 'tenacity', 'vampirismo': 'omnivamp', 'vampirismo universal': 'omnivamp',
}
BASIC_REFERENCES = {
    'ad': 1036, 'ap': 1052, 'health': 1028, 'armor': 1029, 'mr': 1033, 'mana': 1027,
    'as': 1042, 'crit': 1018, 'haste': 2022, 'move_speed': 1001,
    'mana_regen': 1004, 'health_regen': 1006,
}
MIXED_REFERENCES = {'lethality': 3134, 'lifesteal': 1053, 'heal_shield': 3114,
                    'move_speed_pct': 3113, 'armor_pen': 3035}
TAG_CATEGORIES = {'Damage': 'AD', 'SpellDamage': 'AP', 'CriticalStrike': 'CRIT',
                  'AttackSpeed': 'AS', 'Armor': 'ARMOR', 'SpellBlock': 'MR',
                  'MagicResist': 'MR', 'Boots': 'BOOTS', 'ArmorPenetration': 'PENETRATION',
                  'MagicPenetration': 'PENETRATION', 'Aura': 'SUPPORT', 'GoldPer': 'SUPPORT',
                  'Vision': 'SUPPORT'}
STAT_CATEGORIES = {'ad':'AD', 'ap':'AP', 'crit':'CRIT', 'as':'AS', 'armor':'ARMOR',
                   'mr':'MR', 'heal_shield':'SUPPORT', 'lethality':'LETHALITY',
                   'armor_pen':'PENETRATION', 'magic_pen':'PENETRATION'}
STATS = re.compile(r'<stats\b[^>]*>(.*?)</stats>', re.I | re.S)
EFFECT = re.compile(r'(?:^|<(?:br|li)\s*/?>)\s*<(passive|active|jadeUnique)>([^<]*)</\1>', re.I)
NUMBER_STAT = re.compile(r'^([+-]?\d+(?:[.,]\d+)?)\s*(%)?\s+(?:de\s+)?(.+)$', re.I)
STRUCTURED_STATS = {
    'FlatPhysicalDamageMod': ('ad', 'Dano de Ataque', ''),
    'FlatMagicDamageMod': ('ap', 'Poder de Habilidade', ''),
    'FlatHPPoolMod': ('health', 'Vida', ''),
    'FlatMPPoolMod': ('mana', 'Mana', ''),
    'FlatArmorMod': ('armor', 'Armadura', ''),
    'FlatSpellBlockMod': ('mr', 'Resistência Mágica', ''),
    'FlatMovementSpeedMod': ('move_speed', 'Velocidade de Movimento', ''),
    'PercentMovementSpeedMod': ('move_speed_pct', 'Velocidade de Movimento', '%'),
    'PercentAttackSpeedMod': ('as', 'Velocidade de Ataque', '%'),
    'FlatCritChanceMod': ('crit', 'Chance de Acerto Crítico', '%'),
    'PercentLifeStealMod': ('lifesteal', 'Roubo de Vida', '%'),
}


class ItemsHubError(Exception):
    """Erro de catálogo que pode ser exibido no painel local."""


def _key(value):
    return ''.join(c for c in unicodedata.normalize('NFD', value.casefold()) if not unicodedata.combining(c))


def _plain(value):
    value = html.unescape(value)
    value = re.sub(r'<(?:br\s*/?|/?li|/p)\s*>', '\n', value, flags=re.I)
    value = re.sub(r'<[^<>]*>', '', value)
    value = re.sub(r'\{\{[^{}]*\}\}|@[\w.:]+@|%[\w.:]+%', '', value)
    return '\n'.join(line for raw in value.splitlines() if (line := ' '.join(raw.split())))


def _attributes(raw):
    stats = []
    for line in _plain(raw).splitlines():
        match = NUMBER_STAT.fullmatch(line)
        if not match:
            stats.append({'label':line, 'value':None, 'unit':''})
            continue
        number, percent, label = match.groups()
        key = STAT_NAMES.get(_key(label), _key(label).replace(' ', '_'))
        if key == 'move_speed' and percent:
            key = 'move_speed_pct'
        value = float(number.replace(',', '.'))
        if math.isfinite(value):
            stats.append({'key':key, 'label':label, 'value':value, 'unit':percent or ''})
    return stats


def _description(raw):
    attributes = STATS.search(raw)
    stats = _attributes(attributes[1]) if attributes else []
    body = re.sub(r'</?mainText\b[^>]*>', '', STATS.sub('', raw), flags=re.I)
    markers = list(EFFECT.finditer(body))
    intro = _plain(body[:markers[0].start()]) if markers else _plain(body)
    effects = []
    for index, match in enumerate(markers):
        end = markers[index+1].start() if index+1 < len(markers) else len(body)
        effects.append({'kind':'Ativa' if match[1].lower() == 'active' else 'Passiva',
                        'name':_plain(match[2]).rstrip(':'), 'text':_plain(body[match.end():])})
    return stats, intro, effects


def ai_item_metadata(raw):
    """Project live Data Dragon values and effect text for the tactical index."""
    stat_fields = {'ad': 'ad', 'ap': 'ap', 'armor': 'armor', 'mr': 'mr', 'health': 'health', 'haste': 'haste',
                   'lethality': 'lethality', 'armor_pen': 'armor_penetration_pct', 'tenacity': 'tenacity_pct',
                   'lifesteal': 'lifesteal_pct', 'omnivamp': 'omnivamp_pct'}
    result = {}
    for identifier, row in raw.items():
        gold = row.get('gold', {})
        if gold.get('purchasable') is not True or not isinstance(row.get('description'), str):
            continue
        lines, intro, effects = _description(row['description'])
        attributes = {stat['key']: (stat['value'], stat['unit']) for stat in lines if stat.get('key')}
        structured = row.get('stats')
        structured = structured if isinstance(structured, dict) else {}
        for field, (key, _, unit) in STRUCTURED_STATS.items():
            value = structured.get(field)
            if key not in attributes and type(value) in (float, int) and math.isfinite(value) and value > 0:
                attributes[key] = (value * (100 if unit else 1), unit)
        stats = {stat_fields[key]: value for key, (value, _) in attributes.items() if key in stat_fields}
        if 'magic_pen' in attributes:
            value, unit = attributes['magic_pen']
            stats['magic_penetration_pct' if unit else 'magic_penetration'] = value
        summary = ' '.join([intro, *(f"{effect['name']}: {effect['text']}" for effect in effects if effect['text'])]).strip()
        result[identifier] = {'name': row['name'], 'cost': gold.get('total'), 'summary': summary[:240], 'stats': stats,
                              'mana': attributes.get('mana', (0, ''))[0] > 0}
    return result


def _ids(row, field):
    values = row.get(field)
    return [int(value) for value in values if isinstance(value, str) and re.fullmatch(r'[1-9]\d{0,6}', value)] if isinstance(values, list) else []


def _item_modes(identifier, row):
    maps = row.get('maps')
    if not isinstance(maps, dict) or row.get('requiredAlly') or 770000 <= identifier < 780000:
        return []
    # O Data Dragon compartilha o mapa 11 com variantes de filas especiais.
    standard = identifier < 100000 and identifier not in GUARDIANS
    return [mode for number, mode in MAPS.items() if maps.get(number) is True and (mode != 'RIFT' or standard)]


def _gold_values(items):
    values = {}
    references = {}
    for key, identifier in {**BASIC_REFERENCES, **MIXED_REFERENCES}.items():
        item = items.get(identifier)
        if not item or item['description'] or item['effects']:
            continue
        stats = {row['key']:row['value'] for row in item['stats'] if row.get('key') and row['value'] is not None}
        amount = stats.pop(key, 0)
        if amount <= 0 or not all(other in values for other in stats):
            continue
        price = (item['gold_total'] - sum(value * values[other] for other, value in stats.items())) / amount
        if price > 0:
            values[key] = price
            references[key] = {'item_id':identifier, 'name':item['name'], 'gold_per_unit':round(price, 3)}
    return values, references


def build_catalog(document):
    if not isinstance(document, dict) or document.get('version') != PATCH or document.get('type') != 'item':
        raise ValueError('Versão de itens incompatível.')
    source = document.get('data')
    if not isinstance(source, dict) or not 0 < len(source) <= 2000:
        raise ValueError('Catálogo de itens incompleto.')
    raw = {int(key):row for key, row in source.items() if re.fullmatch(r'[1-9]\d{0,6}', key) and isinstance(row, dict)}
    items, graph, seen_names = {}, defaultdict(set), set()
    raw_modes = {identifier:_item_modes(identifier, row) for identifier, row in raw.items()}
    # O ID padrão precede variantes com o mesmo nome no respectivo modo.
    for identifier, row in sorted(raw.items()):
        for component in _ids(row, 'from'):
            graph[component].add(identifier)
        graph[identifier].update(_ids(row, 'into'))
        if type(row.get('specialRecipe')) is int and row['specialRecipe'] in raw:
            graph[row['specialRecipe']].add(identifier)
        gold = row.get('gold')
        if not isinstance(gold, dict) or gold.get('purchasable') is not True or row.get('inStore') is False or row.get('hideFromAll') is True:
            continue
        cost, base = gold.get('total'), gold.get('base')
        name, description, tags = row.get('name'), row.get('description'), row.get('tags')
        if (type(cost) is not int or type(base) is not int or not 0 <= base <= cost <= 100_000
                or not isinstance(name, str) or not name or not isinstance(description, str)
                or not isinstance(tags, list)):
            continue
        name_key = _key(name).strip()
        available = [mode for mode in raw_modes[identifier] if (mode, name_key) not in seen_names]
        if not available:
            continue
        seen_names.update((mode, name_key) for mode in available)
        stats, intro, effects = _description(description)
        if not description and isinstance(row.get('stats'), dict):
            for field, (key, label, unit) in STRUCTURED_STATS.items():
                amount = row['stats'].get(field)
                if type(amount) in (int, float) and math.isfinite(amount) and amount != 0:
                    stats.append({'key':key, 'label':label, 'value':round(amount * (100 if unit else 1), 4), 'unit':unit})
        description = _plain(STATS.sub('', description)) or (_plain(row['plaintext']) if not stats and isinstance(row.get('plaintext'), str) else '')
        stats_keys = {stat.get('key') for stat in stats}
        categories = {TAG_CATEGORIES[tag] for tag in tags if isinstance(tag, str) and tag in TAG_CATEGORIES}
        categories.update(STAT_CATEGORIES[key] for key in stats_keys if key in STAT_CATEGORIES)
        if categories.intersection({'ARMOR', 'MR'}) or 'health' in stats_keys and not categories.intersection({'AD','AP','AS','CRIT'}):
            categories.add('TANK')
        if re.search(r'\bferimentos?\b|feridas dolorosas', _key(description)):
            categories.add('GRIEVOUS')
        starter = (identifier in STARTERS or 'Consumable' in tags or 'Trinket' in tags
                   or not row.get('from') and ('Jungle' in tags or 'GoldPer' in tags))
        items[identifier] = {'id':identifier, 'name':name, 'gold_total':cost, 'gold_base':base, 'maps':available,
                             'tier':'boots' if 'BOOTS' in categories else 'starter' if starter else None,
                             'categories':sorted(categories), 'stats':stats, 'description':description,
                             'effect_intro':intro or (description if not effects else ''), 'effects':effects}
    if not items:
        raise ValueError('Nenhum item de loja encontrado.')
    values, references = _gold_values(items)
    for identifier, item in items.items():
        row = raw[identifier]
        components = _ids(row, 'from')
        recipes = {}
        for mode in item['maps']:
            from_ids = [cid for cid in components if mode in items.get(cid, {}).get('maps', ())]
            requirements = [raw[cid]['name'] for cid in components if cid not in from_ids
                            and isinstance(raw.get(cid, {}).get('name'), str)]
            into_ids = sorted(cid for cid in graph[identifier] if cid != identifier
                              and mode in items.get(cid, {}).get('maps', ()))
            recipes[mode] = {'from_ids':from_ids, 'recipe_requirements':requirements, 'into_ids':into_ids}
        item['recipes'] = recipes
        item['from_ids'] = [cid for cid in components if any(cid in recipe['from_ids'] for recipe in recipes.values())]
        item['recipe_requirements'] = [raw[cid]['name'] for cid in components if cid not in item['from_ids']
                                       and isinstance(raw.get(cid, {}).get('name'), str)]
        item['into_ids'] = sorted({cid for recipe in recipes.values() for cid in recipe['into_ids']})
        if item['tier'] is None:
            item['tier'] = 'component' if item['into_ids'] else 'legendary' if components or item['gold_total'] >= 1000 else 'starter'
        valued = [stat['value'] * values[stat['key']] for stat in item['stats'] if stat.get('key') in values]
        unpriced = [stat['label'] for stat in item['stats'] if stat.get('key') not in values]
        gold = sum(valued)
        item['gold_value'] = round(gold, 2) if valued else None
        item['gold_efficiency'] = round(100 * gold / item['gold_total'], 1) if valued and item['gold_total'] else None
        item['unpriced_stats'] = unpriced
        item['efficiency_note'] = ('Passivas e ativas ficam fora do cálculo.' if item['effects'] or item['description'] else '')

    for identifier, item in items.items():
        for mode, recipe in item['recipes'].items():
            reached = set()
            stack, seen = list(graph[identifier]), {identifier}
            while stack:
                target = stack.pop()
                if target in seen or mode not in raw_modes.get(target, ()):
                    continue
                seen.add(target)
                stack.extend(graph[target])
                if mode in items.get(target, {}).get('maps', ()) and items[target]['tier'] in ('legendary', 'boots'):
                    reached.add(target)
            recipe['final_into_ids'] = sorted(reached.difference(recipe['into_ids']))
        item['final_into_ids'] = sorted({cid for recipe in item['recipes'].values() for cid in recipe['final_into_ids']}
                                        .difference(item['into_ids']))
    return items, references


def build_usage(items, builds, names):
    uses = defaultdict(lambda: defaultdict(Counter))
    for row in builds:
        cid, mode, role = row.get('champion_id'), row.get('mode'), row.get('role')
        if cid not in names or mode not in MAPS.values():
            continue
        groups = row.get('items') or row.get('build') or {}
        used = {identifier for key in ('core','boots','complement','situational','core_ids','boots_ids')
                for identifier in groups.get(key, ()) if type(identifier) is int}
        for identifier in used:
            item = items.get(identifier)
            if item and mode in item['maps']:
                uses[identifier][cid][mode, role] += 1
    return {identifier: sorted(({'champion_id':cid, 'champion_name':names[cid], 'count':sum(counts.values()),
                                  'modes':sorted({mode for mode, _ in counts}),
                                  'roles':{mode:next(role for (available, role), _ in counts.most_common() if available == mode)
                                           for mode in sorted({available for available, _ in counts})}}
                                 for cid, counts in by_champion.items()),
                                key=lambda row: (-row['count'], _key(row['champion_name'])))[:8]
            for identifier, by_champion in uses.items()}


def personal_usage(items, matches):
    counts, wins, seen = Counter(), Counter(), set()
    for row in matches:
        if (not isinstance(row, dict) or row.get('completed') is not True or row.get('result') not in ('win', 'loss')
                or any(row.get(key) == 'demo' for key in ('mode', 'source', 'game_mode'))):
            continue
        inventory = row.get('item_slots') or row.get('items')
        if not isinstance(inventory, list):
            continue
        used = {identifier for identifier in inventory if type(identifier) is int and identifier in items}
        match_id = row.get('match_id') or row.get('id')
        if not used or not isinstance(match_id, str) or not match_id or match_id in seen:
            continue
        seen.add(match_id)
        counts.update(used)
        if row['result'] == 'win':
            wins.update(used)
    return {identifier:{'games':count, 'wins':wins[identifier], 'win_rate':round(100*wins[identifier]/count, 1)}
            for identifier, count in counts.items()}


class ItemsHub:
    def __init__(self, store, download=ChampionAssets._download):
        self.store = store
        self.download = download
        self._lock = threading.Lock()
        self._payload_lock = threading.Lock()
        self._catalog = None
        self._payload_cache = None
        self._history_db = None
        self._closed = False
        self._retry_at = 0

    def catalog(self):
        with self._lock:
            if self._catalog is not None:
                return self._catalog
            try:
                self._catalog = build_catalog(self.store.read(CACHE_FILE, None))
            except (ValueError, TypeError, OverflowError, RecursionError):
                if time.monotonic() < self._retry_at:
                    raise ItemsHubError('Catálogo 16.23.1 indisponível. Tente novamente em alguns instantes.') from None
                try:
                    document = json.loads(self.download(DATA_PATH, 2_000_000))
                    self._catalog = build_catalog(document)
                    self.store.write(CACHE_FILE, document)
                except (ChampionAssetsError, OSError, ValueError, TypeError, OverflowError, RecursionError):
                    self._retry_at = time.monotonic() + 10
                    raise ItemsHubError('Não foi possível carregar o catálogo 16.23.1 do Data Dragon.') from None
            return self._catalog

    def _history_revision(self, path):
        # SQLite's data_version also detects updates to existing matches (item slots, for example).
        try:
            if self._history_db is None:
                self._history_db = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True,
                                                   timeout=2, check_same_thread=False)
            return self._history_db.execute('PRAGMA data_version').fetchone()[0]
        except (sqlite3.Error, OSError):
            if self._history_db is not None:
                self._history_db.close()
                self._history_db = None
            self._payload_cache = None
            return None

    def payload(self, profile_id, history, history_store, builds, names):
        items, references = self.catalog()
        with self._payload_lock:
            if self._closed:
                raise ItemsHubError('O SOMON está encerrando.')
            revision = self._history_revision(history_store.path) if profile_id else 0
            cached = self._payload_cache
            if cached and cached[:2] == (profile_id, revision) and cached[2] is history:
                return cached[3]
            usage = build_usage(items, builds(), names)
            matches = []
            if profile_id:
                try:
                    matches = history_store.official_matches(profile_id, strict=True, all_rows=True)
                except (sqlite3.Error, OSError, ValueError, TypeError):
                    revision = None
                matches += [row for row in history if row.get('profile_id') == profile_id]
            personal = personal_usage(items, matches)
            payload = {'ok': True, 'patch': PATCH, 'profile_id': profile_id, 'references': references,
                       'items': [{**row, 'top_champions': usage.get(identifier, []), 'personal': personal.get(identifier)}
                                 for identifier, row in items.items()]}
            if revision is not None:
                self._payload_cache = (profile_id, revision, history, payload)
            return payload

    def invalidate_payload(self):
        with self._payload_lock:
            self._payload_cache = None

    def close(self):
        with self._payload_lock:
            self._closed = True
            if self._history_db is not None:
                self._history_db.close()
                self._history_db = None
