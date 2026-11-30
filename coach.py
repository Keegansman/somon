"""Contextual local rules. Observations are consumed even while outputs are blocked.

Spawn times are explicit estimates, never visibility/location or bounty claims.
No network, game writes, persistent state or account identifiers are used here.
"""
from collections import Counter
from functools import lru_cache
import json
from pathlib import Path
import unicodedata


def number(value):
    return type(value) in (int, float) and 0 <= value <= 1_000_000


def key(value):
    normalized = ''.join(c for c in unicodedata.normalize('NFKD', str(value)).casefold()
                         if c.isalnum() and not unicodedata.combining(c))
    return {'bard':'bardo','nunu':'nunuewillump','nunuwillump':'nunuewillump',
            'monkeyking':'wukong'}.get(normalized, normalized)


def label(value):
    return ' '.join(str(value or '').split())[:80]


def gold(value):
    return f'{round(value):,}'.replace(',', '.')


@lru_cache(maxsize=1)
def champion_compositions():
    try:
        data = json.loads((Path(__file__).parent / 'web/champion-profiles.json').read_text(encoding='utf-8'))
        return {key(row['name']): row['comp'] for row in data['champions'].values()
                if isinstance(row, dict) and isinstance(row.get('comp'), dict)}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


class ContextCoach:
    def __init__(self):
        self.compositions = champion_compositions()
        self.births = set()
        self.dragon = None
        self.buy_target = None
        self.buy_ready = {}
        self.buy_seen = set()
        self.buy_gold = None
        self.own_items = None
        self.lane = None
        self.lane_previous = None
        self.lane_notice = -float('inf')
        self.strong = set()
        self.composition_done = False
        self.aram_relic_reminded = False

    @staticmethod
    def equipment(snapshot, items):
        totals = []
        for side in ('allies', 'enemies'):
            players = snapshot.get(side, [])
            if len(players) != 5:
                return None
            total = 0
            for player in players:
                if not player.get('items_available') or player.get('borrowed_form'):
                    return None
                for item in player.get('items', []):
                    if item.get('slot') not in range(6):
                        continue
                    price = items.get(item.get('id'), {}).get('total')
                    count = item.get('count')
                    if not number(price) or type(count) is not int or not 1 <= count <= 100:
                        return None
                    total += price * count
            totals.append(total)
        return totals[0] - totals[1]

    def observe(self, snapshot, context, settings, baseline=False, clock=0):
        t = snapshot['game_time']
        rift = snapshot.get('map_number') == 11 and snapshot.get('game_mode') in ('CLASSIC', 'PRACTICETOOL')
        mode = snapshot.get('game_mode')
        aram = snapshot.get('map_number') == 12 or isinstance(mode, str) and mode.upper() in ('ARAM', 'KIWI')
        blocked = baseline or settings.get('paused')
        items = context.get('items', {})
        candidates = []

        def emit(kind, title, text, priority):
            if not blocked and settings.get('modules', {}).get(kind):
                candidates.append(dict(kind=kind, title=title, text=text, priority=priority))

        if aram and not self.aram_relic_reminded and t >= 180:
            self.aram_relic_reminded = True
            if t <= 240:
                emit('milestones', 'Relíquias de cura', 'Lembrete: as relíquias de cura podem ajudar a equipe; gaste o ouro na próxima morte.', 35)

        if rift and not aram:
            for event in snapshot.get('objectives', []):
                at = event.get('time')
                if event.get('name') == 'Dragão abatido' and number(at):
                    self.dragon = max(self.dragon or 0, at)
            births = [('Dragão', self.dragon + 300 if self.dragon is not None else 300),
                      ('Vastilarvas', 360), ('Arauto', 840), ('Barão', 1200)]
            killed = {event.get('name') for event in snapshot.get('objectives', [])}
            for name, at in births:
                if name != 'Dragão' and {'Vastilarvas': 'Vastilarva abatida', 'Arauto': 'Arauto abatido', 'Barão': 'Barão abatido'}[name] in killed:
                    self.births.add((name, at))
                    continue
                cycle = (name, at)
                remaining = at - t
                if remaining <= 47 and cycle not in self.births:
                    self.births.add(cycle)
                    if 30 <= remaining <= 47:
                        diff = self.equipment(snapshot, items)
                        text = f'{name} em ~{round(remaining)}s (estimado) · '
                        if diff is not None and diff <= -1200:
                            text += f'inimigos +{gold(-diff)}g em itens — cuidado ao contestar.'
                        elif diff is not None and diff >= 1200:
                            text += f'seu time +{gold(diff)}g em itens — boa janela para contestar.'
                        else:
                            text += 'prepare visão e onda.'
                        emit('objectives', 'Prepare o objetivo', text, 76)

        guide = context.get('guide', {})
        target = guide.get('target') if guide.get('available') else None
        target_id = target.get('id') if isinstance(target, dict) else None
        if guide.get('available') and target_id != self.buy_target:
            self.buy_ready = {}; self.buy_seen = set(); self.buy_target = target_id; self.buy_gold = None
        player = snapshot.get('player', {})
        inventory = Counter({}) if player.get('items_available') else None
        if inventory is not None:
            for item in player.get('items', []):
                if item.get('slot') in range(6) and type(item.get('count')) is int:
                    inventory[item.get('id')] += item['count']
            if self.own_items is not None:
                self.buy_seen.difference_update(identifier for identifier,count in inventory.items() if count > self.own_items[identifier])
        self.own_items = inventory
        options = ([dict(target, cost=target.get('remaining_cost'), final=True)] if target else [])
        options += [row for row in guide.get('affordable', []) + guide.get('upcoming', [])
                    if isinstance(row, dict) and row.get('id') != target_id and number(row.get('cost')) and row['cost'] >= 800] if target else []
        current_ready = {}
        for row in options:
            identifier, cost = row.get('id'), row.get('cost')
            if type(identifier) is not int or not number(cost) or cost <= 0 or not label(row.get('name')):
                continue
            cash = snapshot.get('player', {}).get('gold_exact')
            ready = number(cash) and cash >= cost and not row.get('needs_slot')
            current_ready[identifier] = ready
            crossed = number(self.buy_gold) and self.buy_gold < cost
            if ready and crossed and identifier not in self.buy_seen:
                self.buy_seen.add(identifier)
                emit('gold', 'Compra pronta', f"{'Já fecha' if row.get('final') else 'Base boa: já fecha'} {label(row['name'])} ({gold(cost)}g){'; compre na próxima morte' if aram else ''}.", 80)
        self.buy_ready = current_ready
        self.buy_gold = snapshot.get('player', {}).get('gold_exact') if target else None

        matchup = snapshot.get('lane_opponent', {})
        opponent, own = matchup.get('opponent') or {}, matchup.get('own') or {}
        lane = (opponent.get('champion'), opponent.get('role')) if matchup.get('status') == 'available' else None
        observed_items = ({item['id'] for item in opponent.get('items', []) if item.get('slot') in range(6)}
                          if opponent.get('items_available') and not opponent.get('borrowed_form') else None)
        levels = (own.get('level'), opponent.get('level'))
        levels = levels if all(number(v) for v in levels) else None
        previous = self.lane_previous if lane and lane == self.lane else None
        if previous and not blocked and clock - self.lane_notice >= settings.get('lane_alert_cooldown', 90):
            notice = None
            if levels and previous['levels']:
                own_level, rival_level = levels
                old_own, old_rival = previous['levels']
                delta, old_delta = rival_level-own_level, old_rival-old_own
                if delta >= 1 and (delta > max(0, old_delta) or rival_level == 6 and old_rival < 6 and own_level < 6):
                    notice = f"{label(opponent['champion'])} chegou {int(delta)} {'nível' if delta == 1 else 'níveis'} à frente (Nv. {int(rival_level)} × {int(own_level)}) — respeite a troca."
            if observed_items is not None and previous['items'] is not None:
                for identifier in sorted(observed_items - previous['items']):
                    item = items.get(identifier, {})
                    if number(item.get('total')) and item['total'] >= 2200 and item.get('complete') and label(item.get('name')):
                        notice = f"{label(opponent['champion'])} fechou {label(item['name'])} — atenção nas trocas."
                        break
            if notice:
                self.lane_notice = clock
                if settings.get('opponent_comparison_enabled'):
                    emit('milestones', 'Adversário de rota', notice, 75)
        self.lane, self.lane_previous = lane, dict(levels=levels, items=observed_items) if lane else None

        enemies = snapshot.get('enemies', [])
        due = 240 if rift else 120 if aram else None
        if due is not None and t >= due and not self.composition_done:
            self.composition_done = True
            profiles = context.get('compositions', self.compositions)
            comp = [profiles.get(key(p.get('champion'))) for p in enemies]
            if len(comp) == 5 and all(isinstance(c, dict) and c.get('damage') in ('ad', 'ap', 'mixed') for c in comp):
                ad = sum(1 if c['damage'] == 'ad' else .5 if c['damage'] == 'mixed' else 0 for c in comp)/5
                cc = sum({'low': 0, 'med': 1, 'high': 2}.get(c.get('cc'), 0) for c in comp)/5
                category = 'ap' if ad <= .3 else 'ad' if ad >= .7 else 'cc' if cc >= 1.4 else None
                descriptions = {'ap': 'muito AP — considere resistência mágica', 'ad': 'muito AD — considere armadura', 'cc': 'muito controle — considere tenacidade'}
                if category:
                    names = {'ap': {3156,3065,4401,2504,3091,3102}, 'ad': {3075,3110,3143,3742,3047,6333,3157}, 'cc': {3111,3139}}
                    choice = next((row for row in context.get('situational', []) if row.get('id') in names[category] and label(row.get('name'))), None)
                    text = f'Time inimigo com {descriptions[category]} na build'
                    text += f" (opção da sua build: {label(choice['name'])})." if choice else '.'
                    emit('milestones', 'Composição inimiga', text, 50)

        roster = Counter((p.get('champion'), p.get('role')) for p in enemies)
        for enemy in enemies:
            champion = label(enemy.get('champion')); identity = (enemy.get('champion'), enemy.get('role'))
            k, d, a = (enemy.get(field) for field in ('kills', 'deaths', 'assists'))
            if not champion or roster[identity] != 1 or not number(k) or not number(d):
                continue
            if not (k >= 4 and d <= 1 or k >= 6 and number(a) and (k+a)/max(1,d) >= 4):
                continue
            milestone = 4 if k < 6 else int(k)//2*2
            marker = (identity, milestone)
            if marker not in self.strong:
                self.strong.add(marker)
                emit('milestones', 'Adversário em destaque', f'{champion} está {int(k)}/{int(d)} — cuidado nas lutas; acompanhe com seu time.', 65)
        return candidates
