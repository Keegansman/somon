"""Shared purchase and rune rules for Rift and ARAM recommendations."""
from functools import lru_cache
import json
from pathlib import Path


# Shop limits can overlap. Terminus, for example, occupies Fatality and Blight.
# https://wiki.leagueoflegends.com/en-us/Item_group
EXCLUSIVE = {
    'hidra': {3077, 3074, 3748, 6698, 6631},
    'armadura': {3035, 3036, 3033, 6694, 3071, 3302},
    'magica': {4630, 3135, 3137, 3302, 8010},
    'lifeline': {2525, 3003, 3040, 3048, 3053, 3155, 3156, 6673},
    'lagrima': {2526, 2530, 3070, 3003, 3004, 3119, 3040, 3042, 3121},
    'spellblade': {3057, 3078, 3025, 3100, 3508, 2510, 3877},
    'annul': {3102, 3814, 4632},
    'eternity': {3803, 6657},
    'glory': {1082, 3041},
    'guardian': {2050, 2051, 3112, 3177},
    'jungle': {1101, 1102, 1103},
    'support': {3865, 3866, 3867, 3869, 3870, 3871, 3876, 3877},
}
SHARDS = ({5008, 5005, 5007}, {5008, 5010, 5001}, {5011, 5013, 5001})
MAPS = {'RIFT': '11', 'ARAM': '12'}
# Post-game builds report these transformed items. Recommend their shop recipes.
PURCHASE_FORM = {2530: 2526, 3040: 3003, 3042: 3004, 3121: 3119}
FINAL_GROUPS = ('core', 'boots', 'complement', 'situational')


def catalog_rules(version, raw_items, raw_runes):
    """Keep the Data Dragon fields the sanitizer needs; identical for disk and live catalogs."""
    items = {}
    for identifier, row in raw_items.items():
        maps = [mode for mode, key in MAPS.items() if row.get('maps', {}).get(key) is True]
        if not maps:
            continue
        items[identifier] = {
            'name': row['name'], 'modes': maps,
            'buyable': row.get('gold', {}).get('purchasable') is True and row.get('inStore') is not False,
            'boots': 'Boots' in row.get('tags', []),
            'owner': row.get('requiredChampion'),
        }
    styles = {str(row['id']): [[rune['id'] for rune in slot['runes']] for slot in row['slots']] for row in raw_runes}
    return {'version': version, 'items': items, 'styles': styles}


@lru_cache(maxsize=1)
def bundled_rules():
    path = Path(__file__).resolve().parent / 'offline-data' / 'build-rules.json'
    return json.loads(path.read_bytes())


def valid_runes(primary, secondary, perks, rules=None):
    if (type(primary) is not int or type(secondary) is not int or primary == secondary
            or not isinstance(perks, (list, tuple)) or len(perks) != 9
            or any(type(perk) is not int for perk in perks) or len(set(perks[:6])) != 6):
        return False
    styles = (rules or bundled_rules())['styles']
    left, right = styles.get(str(primary)), styles.get(str(secondary))
    if not left or not right or len(left) != 4 or len(right) != 4:
        return False
    secondary_rows = [next((index for index in range(1, 4) if perk in right[index]), None) for perk in perks[4:6]]
    return (all(perk in slot for perk, slot in zip(perks[:4], left))
            and None not in secondary_rows and len(set(secondary_rows)) == 2
            and all(perk in slot for perk, slot in zip(perks[6:], SHARDS)))


class BuildRules:
    def __init__(self, mode, champion_id=None, champion_key=None, rules=None):
        self.mode = mode
        self.champion_id = champion_id
        self.champion_key = champion_key
        self.no_boots = champion_id == 69 or (champion_key or '').casefold() == 'cassiopeia'
        self.catalog = rules or bundled_rules()
        self.items = self.catalog['items']

    def item(self, identifier):
        return self.items.get(str(identifier), {}) if type(identifier) is int else {}

    def groups(self, identifier):
        groups = {name for name, identifiers in EXCLUSIVE.items() if identifier in identifiers}
        if self.item(identifier).get('boots'):
            groups.add('botas')
        return groups

    def allowed(self, identifier, *, inventory=False):
        row = self.item(identifier)
        return bool(row and self.mode in row['modes'] and
                    (row['buyable'] or (inventory and (identifier in PURCHASE_FORM or identifier == 2422))) and
                    (not row.get('owner') or row['owner'] == self.champion_key) and
                    not (row['boots'] and self.no_boots))

    def problems(self, identifier, selected, *, inventory=False):
        if not self.allowed(identifier, inventory=inventory):
            return {'cassiopeia' if self.no_boots and self.item(identifier).get('boots') else 'indisponivel'}
        if identifier in selected:
            return {'duplicado'}
        return self.groups(identifier) & set().union(*(self.groups(item) for item in selected))

    def valid_final(self, identifiers, *, inventory=False):
        selected = set()
        for identifier in identifiers:
            if self.problems(identifier, selected, inventory=inventory):
                return False
            selected.add(identifier)
        return True

    def clean_items(self, groups, rejected=None, *, separate_boots=True):
        """Keep the first legal choice, then continue through the ranked alternatives."""
        clean = {key: [] for key in groups}
        selected = set()
        final = set()
        for key in (*FINAL_GROUPS, 'starter'):
            if key not in groups:
                continue
            # Starters are an earlier inventory. A Tear can legitimately become Seraph's later.
            if key == 'starter':
                final = selected.copy()
                selected.clear()
            for raw in groups[key]:
                identifier = PURCHASE_FORM.get(raw, raw)
                conflicts = self.problems(identifier, selected)
                if key == 'starter' and identifier in final:
                    conflicts.add('duplicado')
                if conflicts:
                    if rejected is not None:
                        rejected.append((key, raw, conflicts))
                    continue
                bucket = ('boots' if separate_boots and key != 'starter' and self.item(identifier).get('boots')
                          and 'boots' in clean else key)
                if key == 'boots' and not self.item(identifier).get('boots'):
                    continue
                selected.add(identifier)
                clean[bucket].append(identifier)
        return clean

    def valid_page(self, page):
        return valid_runes(page.get('primary_style_id'), page.get('sub_style_id'), page.get('selected_perk_ids'), self.catalog)


def clean_complete(row, rules=None):
    policy = BuildRules(row['mode'], row['champion_id'], rules=rules)
    if not valid_runes(row['primary'], row['secondary'], row['runes'], policy.catalog):
        return None
    items = policy.clean_items(row['items'])
    wanted = sum(not policy.item(item).get('boots') for item in row['items']['core'])
    for bucket in ('complement', 'situational'):
        while len(items['core']) < wanted and items[bucket]:
            items['core'].append(items[bucket].pop(0))
    if not items['core']:
        return None
    eligible = set().union(*items.values())
    order = list(dict.fromkeys(item for old in row['purchase_order'] if (item := PURCHASE_FORM.get(old, old)) in eligible))
    if row['purchase_order']:
        order.extend(item for item in items['core'] if item not in order)
    return {**row, 'items': items, 'purchase_order': order, 'order_basis': row['order_basis'] if order else None}


def clean_loadout(row, rules=None):
    policy = BuildRules(row['mode'], row['champion_id'], rules=rules)
    page = row['runes']
    if page and not valid_runes(page['primaryStyleId'], page['subStyleId'], page['selectedPerkIds'], policy.catalog):
        return None
    items = policy.clean_items({key.removesuffix('_ids'): ids for key, ids in row['build'].items()})
    return {**row, 'build': {key + '_ids': ids for key, ids in items.items()}} if items['core'] else None


def clean_preview(value, mode='RIFT', rules=None):
    champion = value['champion']
    policy = BuildRules(mode, champion['id'], champion.get('key'), rules)
    builds = []
    for build in value['item_builds']:
        groups = {key: build[key + '_ids'] for key in ('starter', 'boots', 'core')}
        items = policy.clean_items(groups)
        if not items['core']:
            continue
        names = {identifier: name for key, ids in groups.items()
                 for identifier, name in zip(ids, build[key + '_names'])}
        output = dict(build)
        for key, ids in items.items():
            output[key + '_ids'] = ids
            output[key + '_names'] = [names[item] if item in names else policy.item(item)['name'] for item in ids]
        if items['core'] != groups['core']:
            output.update(sample_games=None, wins=None, pick_rate=None, published_win_rate=None)
        builds.append(output)
    return {**value, 'item_builds': builds, 'rune_pages': [page for page in value['rune_pages'] if policy.valid_page(page)]}


def clean_card_variants(card, champion_id, rules=None):
    """Keep only reviewed combinations/routes that are still legal; fall back to the base build."""
    policy = BuildRules('RIFT', champion_id, rules=rules)

    def valid(slots):
        return policy.valid_final((item for item in slots if item is not None), inventory=True)

    variants = {}
    for key, original in card['variants'].items():
        if not valid(original['base']):
            continue
        combinations = [row for row in original.get('combinations', []) if valid(row['slots'])]
        initial = original['initial']
        if not valid(initial):
            initial = combinations[0]['slots'] if combinations else original['base']
        purchase = original.get('purchase')
        if purchase:
            boots = (purchase.get('boots') or {}).get('ids', [])
            boot = boots[-1] if boots else None
            mission = (purchase.get('mission') or {}).get('id')
            opening = purchase.get('opening') or {}

            def route_valid(route):
                return valid([route.get('boot', boot), mission, *route['ids']])

            def clean_route(route):
                return {**route, 'advances': [advance for advance in route.get('advances', [])
                                              if valid([route.get('boot', boot), mission, *advance['ids']])]}

            routes = {name: clean_route(route) for name, route in purchase.get('routes', {}).items() if route_valid(route)}
            deviations = []
            for row in purchase.get('deviations', []):
                if valid(row['slots']):
                    sequences = [clean_route(seq) for seq in row['sequences'] if seq.get('route') in routes and route_valid(seq)]
                    if sequences:
                        deviations.append({**row, 'sequences': sequences, 'advances': []})
            if all(policy.allowed(item, inventory=True) for item in boots):
                purchase = {**purchase, 'routes': routes, 'deviations': deviations, 'opening': {
                    **opening, 'ids': policy.clean_items({'starter': opening.get('ids', [])})['starter'],
                    'alternatives': [row for row in opening.get('alternatives', []) if valid(row['ids'])],
                }}
            else:
                purchase = None
        variants[key] = {**original, 'initial': initial, 'combinations': combinations, 'purchase': purchase}
    return {**card, 'variants': variants}


def clean_flexible(row, build, rules=None):
    """Alternatives are reviewed independently; approve a pair only if both fit the same inventory."""
    policy = BuildRules(build['mode'], build['champion_id'], rules=rules)
    base = [item for group in ('boots', 'core', 'complement') for item in build['items'][group]]
    if isinstance(row, list):
        return [entry for entry in row if policy.valid_final(base + [entry['item_id']])]
    if row['base_item_ids'] != base:
        return None
    eligible = [entry for entry in row['items'] if policy.valid_final(base + [entry['item_id']])]
    ids = {entry['item_id'] for entry in eligible}
    return {**row, 'items': eligible, 'approved_pairs': [
        pair for pair in row['approved_pairs'] if set(pair['item_ids']) <= ids and policy.valid_final(base + pair['item_ids'])
    ]}


def clean_comparison(row, build, rules=None):
    policy = BuildRules(build['mode'], build['champion_id'], rules=rules)
    base = [item for group in ('boots', 'core', 'complement') for item in build['items'][group]]
    if row['base_item_ids'] != base:
        return None
    mission = [row['support_item_id']] if row.get('support_item_id') else []
    swaps = {entry['item_id']: entry['replaces'] for entry in row['replacements']}

    def choice_valid(choice):
        picked = choice['replacements']
        removed = {swaps[item] for item in picked}
        return policy.valid_final([item for item in base if item not in removed] + picked + [choice['addition']] + mission)

    combinations = [choice for choice in row['combinations'] if choice_valid(choice)]
    used = {item for choice in combinations for item in choice['replacements']}
    return {**row, 'combinations': combinations, 'replacements': [entry for entry in row['replacements'] if entry['item_id'] in used]}


def clean_guidance(entries, build, rules=None):
    policy = BuildRules(build['mode'], build['champion_id'], rules=rules)
    base = [item for group in FINAL_GROUPS for item in build['items'][group]]
    result = {}
    for key, entry in entries.items():
        if not key.isdecimal() or int(key) not in base:
            continue
        copy = dict(entry)
        if 'substitutions' in entry:
            others = [item for item in base if item != int(key)]
            copy['substitutions'] = [swap for swap in entry['substitutions']
                                     if policy.valid_final(others + [swap['alternative_item_id']])]
        result[key] = copy
    return result
