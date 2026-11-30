"""Orientação local de compra a partir da build escolhida e do inventário próprio.

O catálogo é lido fora do caminho da partida. ``status`` não faz rede e não
compra itens, não estima renda futura nem determina quando voltar à base.
"""

from __future__ import annotations

from collections import Counter
import copy
import html
import math
import re
import threading
import unicodedata

from league_client import LeagueClient, LeagueClientError
from purchase_plans import champion_key


_ITEMS_PATH = '/lol-game-data/assets/v1/items.json'
_ROLES = {'TOP', 'JUNGLE', 'MID', 'ADC', 'SUPPORT'}


class PurchaseGuideError(Exception):
    """Mensagem pública de dados insuficientes, sem informações do cliente."""


def _positive(value, maximum=2_147_483_647):
    return type(value) is int and 0 < value <= maximum


def _price(value):
    return type(value) is int and 0 <= value <= 100_000


def _label(value, limit=80):
    if not isinstance(value, str):
        return ''
    value = re.sub(r'<[^>]*>', '', value)
    return ' '.join(''.join(c for c in value if not unicodedata.category(c).startswith('C')).split())[:limit]


def _champion_key(value):
    return champion_key(_label(value))


def _description(value):
    if not isinstance(value, str) or len(value) > 5000 or re.search(r'@[^@]+@|\{\{|%i:', value, re.I):
        return ''
    return _label(html.unescape(value.replace('<br>', ' ').replace('<br/>', ' ')), 600)


def purchase_mode(snapshot):
    if not isinstance(snapshot, dict) or type(snapshot.get('map_number')) is not int:
        return None
    game_mode = snapshot.get('game_mode')
    if not isinstance(game_mode, str):
        return None
    if snapshot['map_number'] == 11 and game_mode in {'CLASSIC', 'PRACTICETOOL'}:
        return 'RIFT'
    if snapshot['map_number'] == 12 and game_mode in {'ARAM', 'KIWI'}:
        return 'ARAM'
    return None


class PurchaseGuide:
    def __init__(self, client=None):
        self.client = client or LeagueClient()
        self._lock = threading.Lock()
        self._load_lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self._catalog = {}
        self._catalog_status = 'waiting'
        self._plan = None

    def start(self):
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop.clear()
            self._thread = threading.Thread(target=self._worker, name='purchase-catalog', daemon=True)
            self._thread.start()

    def close(self):
        self._stop.set()
        worker = self._thread
        if worker is not None and worker is not threading.current_thread():
            worker.join(timeout=2.5)

    def _worker(self):
        while not self._stop.is_set():
            loaded = self.load_catalog()
            if self._stop.wait(3600 if loaded else 30):
                return

    def load_catalog(self):
        """Leitura explícita ou worker; nunca chamada por status/set_build."""
        with self._load_lock:
            with self._lock:
                self._catalog_status = 'refreshing' if self._catalog else 'loading'
            try:
                raw = self.client._request('GET', _ITEMS_PATH)
                if not isinstance(raw, list) or not 1 <= len(raw) <= 4000:
                    raise PurchaseGuideError('Catálogo de itens incompleto.')
                catalog = {}
                for item in raw:
                    if not isinstance(item, dict) or not _positive(item.get('id')):
                        continue
                    item_id = item['id']
                    if item_id in catalog:
                        raise PurchaseGuideError('Catálogo de itens ambíguo.')
                    recipe = item.get('from')
                    valid = (isinstance(recipe, list) and len(recipe) <= 16
                             and all(_positive(component) for component in recipe)
                             and _price(item.get('price')) and _price(item.get('priceTotal'))
                             and bool(_label(item.get('name'))))
                    catalog[item_id] = {
                        'id': item_id, 'name': _label(item.get('name')),
                        'description': _description(item.get('description')),
                        'valid': valid, 'recipe': list(recipe) if valid else [],
                        'price': item.get('price') if valid else None,
                        'total': item.get('priceTotal') if _price(item.get('priceTotal')) else None,
                        'purchasable': item.get('inStore') is True and item.get('displayInItemSets') is True,
                        'special': bool(item.get('requiredChampion') or item.get('requiredAlly')
                                        or item.get('requiredBuffCurrencyName') or item.get('requiredBuffCurrencyCost')
                                        or item.get('specialRecipe') or item.get('isEnchantment')),
                        'special_recipe': item.get('specialRecipe') if _positive(item.get('specialRecipe')) else 0,
                        'consumable': isinstance(item.get('categories'), list) and 'Consumable' in item['categories'],
                        'max_stacks': item.get('maxStacks') if _positive(item.get('maxStacks'), 100) else 1,
                    }
                if not catalog:
                    raise PurchaseGuideError('Catálogo de itens incompleto.')
            except (LeagueClientError, PurchaseGuideError, OSError, ValueError, TypeError, RecursionError):
                with self._lock:
                    # Um catálogo anterior permanece disponível até o próximo refresh.
                    self._catalog_status = 'ready' if self._catalog else 'unavailable'
                return False
            with self._lock:
                self._catalog = catalog
                self._catalog_status = 'ready'
            return True

    def descriptions(self, identifiers):
        """Somente informações já carregadas do catálogo local; não faz I/O."""
        if not isinstance(identifiers, (list, tuple)): return []
        with self._lock:
            result = []
            for item_id in dict.fromkeys(value for value in identifiers[:12] if _positive(value)):
                row = self._catalog.get(item_id)
                if row and row.get('description'):
                    result.append({'id': item_id, 'name': row['name'], 'description': row['description']})
            return result

    def observed_prices(self, identifiers):
        """Preços totais de itens já observados, exclusivamente do catálogo em memória."""
        with self._lock:
            return {item_id: row['total'] for item_id in identifiers
                    if (row := self._catalog.get(item_id)) and _price(row.get('total'))}

    def set_build(self, champion_id, role, build, champion_name='', mode='RIFT'):
        roles = _ROLES if mode == 'RIFT' else {'ARAM'} if mode == 'ARAM' else set()
        if (not _positive(champion_id) or role not in roles or not isinstance(build, dict)
                or not _label(champion_name, 48)):
            raise PurchaseGuideError('Escolha uma build de campeão e função válidos.')
        clean = {}
        for key, limit, required in (('core_ids', 6, True), ('starter_ids', 12, False), ('boots_ids', 6, False)):
            values = build.get(key, [])
            if (not isinstance(values, list) or len(values) > limit or (required and not values)
                    or any(not _positive(value) for value in values)):
                raise PurchaseGuideError('A build escolhida não contém itens principais válidos.')
            clean[key] = list(values)
        if len(set(clean['core_ids'])) != len(clean['core_ids']):
            raise PurchaseGuideError('Escolha uma sequência de itens principais sem repetições.')
        plan = {'champion_id': champion_id, 'champion': _label(champion_name, 48),
                'role': role, 'mode': mode, **clean}
        with self._lock:
            self._plan = plan
        return {'ok': True, 'message': 'Build escolhida para acompanhar suas compras na partida.',
                'champion': plan['champion'], 'role': role}

    def clear_build(self):
        """Discard only the active plan; keep the already validated item catalog."""
        with self._lock:
            self._plan = None

    @staticmethod
    def _recipe(catalog, item_id, path=(), budget=None):
        if budget is None:
            budget = [0]
        budget[0] += 1
        if item_id in path or len(path) >= 12 or budget[0] > 96:
            raise PurchaseGuideError('A receita do item não pode ser conferida com segurança.')
        item = catalog.get(item_id)
        if (not item or not item['valid'] or not item['purchasable'] or item['special']
                or item['consumable'] or item['total'] <= 0):
            raise PurchaseGuideError('A receita desse item está ausente ou exige uma condição especial.')
        children = [PurchaseGuide._recipe(catalog, component, (*path, item_id), budget)
                    for component in item['recipe']]
        if item['price'] + sum(child['item']['total'] for child in children) != item['total']:
            raise PurchaseGuideError('Os custos da receita não conferem no catálogo do cliente.')
        return {'item': item, 'children': children}

    @staticmethod
    def _descends(catalog, owned_id, target_id, path=(), budget=None):
        """Upgrade/transformação só comprova posse; nunca vira compra sugerida."""
        if budget is None:
            budget = [0]
        budget[0] += 1
        if owned_id == target_id:
            return True
        if owned_id in path or len(path) >= 12 or budget[0] > 96:
            return False
        item = catalog.get(owned_id)
        if item is None:
            return False
        ancestors = list(item['recipe']) if item['valid'] else []
        if item['special_recipe']:
            ancestors.append(item['special_recipe'])
        return any(PurchaseGuide._descends(catalog, parent, target_id, (*path, owned_id), budget)
                   for parent in ancestors)

    @staticmethod
    def _cost(tree, inventory, components=None):
        item = tree['item']
        if inventory[item['id']]:
            inventory[item['id']] -= 1
            return 0, Counter({item['id']: 1}), []
        cost = item['price']
        consumed = Counter()
        candidates = []
        owned_components = set()
        if components is not None:
            # Reserve direct matches before a different branch uses them as ingredients.
            for index, child in enumerate(tree['children']):
                component_id = child['item']['id']
                if inventory[component_id]:
                    inventory[component_id] -= 1
                    consumed[component_id] += 1
                    owned_components.add(index)
        for index, child in enumerate(tree['children']):
            if index in owned_components:
                continue
            child_cost, child_consumed, child_candidates = PurchaseGuide._cost(child, inventory)
            if components is not None:
                components.append({'item_id': child['item']['id'], 'cost': child_cost,
                                   'consumed': child_consumed})
            cost += child_cost
            consumed.update(child_consumed)
            candidates.extend(child_candidates)
        candidates.append({'id': item['id'], 'name': item['name'], 'cost': cost,
                           'total_cost': item['total'], 'consumed': consumed.copy()})
        return cost, consumed, candidates

    @staticmethod
    def _needs_slot(slots, consumed):
        if len(slots) < 6:
            return False
        # Consumir uma unidade de uma pilha não libera seu slot inteiro.
        for item_id, count in consumed.items():
            stacks = sorted(slot['count'] for slot in slots if slot['id'] == item_id)
            if stacks and count >= stacks[0]:
                return False
        return True

    def status(self, snapshot, fresh=True, *, mode='live', paused=False, completed=False):
        with self._lock:
            plan = copy.deepcopy(self._plan)
            catalog = self._catalog
            catalog_status = self._catalog_status
        result = {'available': False, 'message': '', 'champion': plan['champion'] if plan else '',
                  'role': plan['role'] if plan else '', 'gold': None, 'target': None,
                  'mode': plan['mode'] if plan else purchase_mode(snapshot),
                  'variant_note': ('Fonte de builds: ARAM. O provedor não separa estatísticas do ARAM Caos.'
                                   if purchase_mode(snapshot) == 'ARAM' and snapshot.get('game_mode') == 'KIWI' else ''),
                  'affordable': [], 'upcoming': [], 'missing_gold': None, 'inventory_full': False,
                  'complete': False, 'completed_core_ids': [], 'catalog_status': catalog_status,
                  'categories': {'starter_ids': plan['starter_ids'] if plan else [],
                                 'boots_ids': plan['boots_ids'] if plan else []}}

        def unavailable(message):
            result['message'] = message
            return result

        if not plan:
            return unavailable('Escolha uma build na aba Build e runas para acompanhar as compras.')
        if mode != 'live':
            return unavailable('Orientação de compra disponível somente em Jogo real.')
        if paused:
            return unavailable('Acompanhamento pausado.')
        if completed:
            return unavailable('Partida encerrada; nenhuma compra é sugerida.')
        if not fresh or not isinstance(snapshot, dict):
            return unavailable('Aguardando dados atuais da sua partida.')
        current_mode = purchase_mode(snapshot)
        if current_mode is None:
            return unavailable('Orientação de compra disponível no Summoner’s Rift ou no ARAM.')
        if current_mode != plan['mode']:
            return unavailable('A build escolhida é de outro modo. Escolha uma build deste modo.')
        player = snapshot.get('player')
        if not isinstance(player, dict):
            return unavailable('Seus dados não estão disponíveis nesta leitura.')
        own_id = player.get('champion_id')
        if ((_positive(own_id) and own_id != plan['champion_id'])
                or (not _positive(own_id) and _champion_key(player.get('champion')) != _champion_key(plan['champion']))):
            return unavailable('A build escolhida é de outro campeão. Escolha a build desta partida.')
        if player.get('borrowed_form') is True:
            return unavailable('Compras pausadas durante a possessão do Viego; aguardando seu inventário próprio.')
        current_gold = player.get('gold_exact', player.get('gold'))
        if (isinstance(current_gold, bool) or not isinstance(current_gold, (int, float))
                or not math.isfinite(current_gold) or not 0 <= current_gold <= 1_000_000):
            return unavailable('O ouro atual não foi informado nesta leitura.')
        result['gold'] = math.floor(current_gold)
        inventory = player.get('items')
        if player.get('items_available') is False or not isinstance(inventory, list) or len(inventory) > 7:
            return unavailable('Seu inventário atual não foi informado por completo.')
        slots = []
        seen_slots = set()
        for item in inventory:
            if (not isinstance(item, dict) or not _positive(item.get('id'))
                    or not _positive(item.get('count'), 10) or type(item.get('slot')) is not int
                    or not 0 <= item['slot'] <= 6 or item['slot'] in seen_slots):
                return unavailable('Seu inventário atual não pôde ser conferido por completo.')
            seen_slots.add(item['slot'])
            if item['slot'] <= 5:
                slots.append({'id': item['id'], 'count': item['count'], 'slot': item['slot']})
        result['inventory_full'] = len(slots) == 6
        if not catalog:
            return unavailable('Aguardando o catálogo local de preços e receitas do cliente.')
        for item in slots:
            entry = catalog.get(item['id'])
            if not entry or item['count'] > entry['max_stacks']:
                return unavailable('Um item do seu inventário não consta no catálogo atual do cliente.')
        owned = Counter()
        for item in slots:
            owned[item['id']] += item['count']
        # Uma melhoria também comprova o core que ela consumiu. A mesma peça só
        # é descontada uma vez no cálculo da receita do próximo item.
        remaining = []
        for core_id in plan['core_ids']:
            candidates = [item_id for item_id, count in owned.items()
                          if count and self._descends(catalog, item_id, core_id)]
            exact = core_id if owned[core_id] else None
            matched = exact if exact is not None else (candidates[0] if candidates else None)
            if matched is None:
                remaining.append(core_id)
            else:
                result['completed_core_ids'].append(core_id)
        if not remaining:
            result.update(available=True, complete=True,
                          message='Todos os itens principais escolhidos já estão no seu inventário ou foram aprimorados.')
            return result
        try:
            tree = self._recipe(catalog, remaining[0])
        except PurchaseGuideError as exc:
            return unavailable(str(exc))
        total = tree['item']['total']
        components = []
        remaining_cost, consumed, candidates = self._cost(tree, owned.copy(), components)
        missing_gold = max(0, remaining_cost - result['gold'])
        target_needs_slot = self._needs_slot(slots, consumed)
        result.update(available=True, missing_gold=missing_gold,
                      message='Custos do próximo item principal da build escolhida, usando somente seu ouro atual.')
        result['target'] = {'id': tree['item']['id'], 'name': tree['item']['name'],
                            'total_cost': total, 'remaining_cost': remaining_cost,
                            'owned_value': total - remaining_cost, 'missing_gold': missing_gold,
                            'affordable': missing_gold == 0 and not target_needs_slot,
                            'needs_slot': target_needs_slot}
        result['overlay_path'] = [
            {'item_id': step['item_id'], 'cost': step['cost'], 'owned': False,
             'affordable': step['cost'] <= result['gold'],
             'needs_slot': self._needs_slot(slots, step['consumed'])}
            for step in components
        ]
        result['overlay_path'].append({'item_id': tree['item']['id'], 'cost': remaining_cost,
                                       'owned': False, 'affordable': missing_gold == 0,
                                       'needs_slot': target_needs_slot})
        # Reserve observed components once, in purchase order. Future prices do
        # not assume future income or purchases; missing recipes stop the route.
        result['route'] = [dict(result['target'])]
        route_owned = owned.copy()
        for identifier, count in consumed.items():
            route_owned[identifier] -= count
        for identifier in remaining[1:3]:
            try:
                next_tree = self._recipe(catalog, identifier)
            except PurchaseGuideError:
                break
            cost, used, _ = self._cost(next_tree, route_owned.copy())
            blocked = self._needs_slot(slots, used)
            result['route'].append({'id': identifier, 'name': next_tree['item']['name'],
                                    'remaining_cost': cost, 'total_cost': next_tree['item']['total'],
                                    'needs_slot': blocked, 'affordable': result['gold'] >= cost and not blocked})
            for component, count in used.items():
                route_owned[component] -= count
        seen = set()
        # As alternativas são independentes: os valores não devem ser somados.
        options = []
        for item_id in {entry['id'] for entry in candidates}:
            candidate_tree = self._recipe(catalog, item_id)
            candidate_inventory = owned.copy()
            # Outra unidade do mesmo item não é desconto na unidade a comprar.
            candidate_inventory[item_id] = 0
            candidate_cost, candidate_consumed, _ = self._cost(candidate_tree, candidate_inventory)
            options.append({'id': item_id, 'name': candidate_tree['item']['name'],
                            'cost': candidate_cost, 'total_cost': candidate_tree['item']['total'],
                            'consumed': candidate_consumed})
        for candidate in sorted(options, key=lambda entry: (-entry['cost'], entry['id'])):
            item_id = candidate['id']
            if item_id in seen or candidate['cost'] > result['gold'] or candidate['cost'] <= 0:
                continue
            seen.add(item_id)
            needs_slot = self._needs_slot(slots, candidate['consumed'])
            if needs_slot:
                continue
            result['affordable'].append({
                'id': item_id, 'name': candidate['name'], 'cost': candidate['cost'],
                'total_cost': candidate['total_cost'], 'needs_slot': False,
                'kind': 'complete' if item_id == tree['item']['id'] else 'component',
                'consumes': [{'id': owned_id, 'count': count}
                             for owned_id, count in sorted(candidate['consumed'].items())],
            })
            if len(result['affordable']) == 3:
                break
        for candidate in sorted(options, key=lambda entry: (entry['cost'], entry['id'])):
            if (candidate['cost'] <= result['gold'] or candidate['cost'] <= 0
                    or self._needs_slot(slots, candidate['consumed'])):
                continue
            result['upcoming'].append({'id': candidate['id'], 'name': candidate['name'],
                                       'cost': candidate['cost'],
                                       'missing_gold': candidate['cost'] - result['gold'],
                                       'needs_slot': False})
            if len(result['upcoming']) == 3:
                break
        if result['inventory_full'] and not result['affordable']:
            result['message'] = 'Inventário cheio: nenhuma compra desta receita cabe agora sem liberar espaço.'
        return result
