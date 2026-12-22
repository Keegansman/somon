"""Bounded Match-V5 enrichment; cached separately in the existing SQLite database."""
import hashlib
import math
import re
import sqlite3
import threading
import time
from collections import OrderedDict
from local_history import RIFT_QUEUE_IDS
from riot_api import RiotAPIError, PLATFORM_ROUTE

_PUUID = re.compile(r'[A-Za-z0-9_-]{20,128}\Z')
_MATCH = re.compile(r'[A-Z0-9]+_[0-9]{1,20}\Z')

def identity_key(profile):
    if not isinstance(profile,dict): return None
    puuid,region=profile.get('puuid'),profile.get('region')
    if region not in PLATFORM_ROUTE or not isinstance(puuid,str) or not _PUUID.fullmatch(puuid):return None
    return hashlib.sha256((region+':'+puuid).encode('ascii')).hexdigest()

class DetailsExtractionError(ValueError):
    def __init__(self, category, message):
        super().__init__(message)
        self.category = category


def has_scoreboard(details):
    board = details.get('scoreboard') if isinstance(details, dict) else None
    players = board.get('participants') if isinstance(board, dict) else None
    selected = [p for p in players if isinstance(p,dict) and p.get('selected') is True] if isinstance(players,list) else []
    return isinstance(players,list) and len(players)<=10 and len(selected)==1 and selected[0].get('team') in (100,200)


def extract_details(data, puuid, expected_id):
    if not isinstance(data,dict) or not isinstance(data.get('metadata'),dict) or data['metadata'].get('matchId') != expected_id:
        raise DetailsExtractionError('invalid_match', 'Partida inválida.')
    info=data.get('info'); players=info.get('participants') if isinstance(info,dict) else None
    if not isinstance(players,list):raise DetailsExtractionError('participants_unavailable', 'Participantes indisponíveis.')
    matched=[p for p in players if isinstance(p,dict) and p.get('puuid')==puuid]
    if len(matched)!=1:raise DetailsExtractionError('player_ambiguous' if len(matched)>1 else 'player_unavailable', 'Participante ausente ou ambíguo.')
    player=matched[0]
    def count(name,maximum=100_000_000):
        value=player.get(name)
        return value if type(value) is int and 0<=value<=maximum else None
    return {'item_slots':[count('item'+str(i),9_999_999) for i in range(6)],
            'trinket':count('item6',9_999_999), 'damage':count('totalDamageDealtToChampions'),
            'gold':count('goldEarned'), 'lane_cs':count('totalMinionsKilled'),
            'jungle_cs':count('neutralMinionsKilled'), 'vision':count('visionScore')}

def extract_team_objectives(teams):
    """Optional observed counters only; absent/invalid data never becomes zero."""
    if not isinstance(teams, list):
        return {}
    result = {}
    for team_id in (100, 200):
        matches = [team for team in teams if isinstance(team, dict) and type(team.get('teamId')) is int and team['teamId'] == team_id]
        if len(matches) != 1:
            continue
        team = matches[0]
        objectives = team.get('objectives')
        objectives = objectives if isinstance(objectives, dict) else {}
        counts = {}
        for key, legacy in (('dragon', 'dragonKills'), ('baron', 'baronKills'),
                            ('riftHerald', 'riftHeraldKills'), ('tower', 'towerKills'), ('horde', 'hordeKills')):
            value = objectives.get(key, team.get(legacy))
            if isinstance(value, dict):
                value = value.get('kills')
            if type(value) is int and 0 <= value <= 10000:
                counts[key] = value
        if counts:
            result[str(team_id)] = counts
    return result


def extract_scoreboard(data, puuid, expected_id):
    """Keep only post-game display fields; never persist participant PUUIDs."""
    extract_details(data, puuid, expected_id)
    players = [p for p in data['info']['participants'] if isinstance(p, dict)]
    if len(players) > 10:
        raise DetailsExtractionError('unsupported_mode', 'Quantidade de participantes incompatível com o placar.')
    local = next(p for p in players if p.get('puuid') == puuid)
    if local.get('teamId') not in (100, 200):
        raise DetailsExtractionError('team_unavailable', 'Equipe do participante selecionado indisponível.')
    result = []
    for player in players:
        if not isinstance(player, dict) or player.get('teamId') not in (100, 200):
            continue
        def number(key):
            value = player.get(key)
            return value if type(value) is int and 0 <= value <= 100_000_000 else None
        def label(key, limit=80):
            value = player.get(key)
            return value.strip()[:limit] if isinstance(value, str) and value.strip() else None
        game_name, tag = label('riotIdGameName', 40), label('riotIdTagline', 16)
        perks = player.get('perks')
        styles = perks.get('styles') if isinstance(perks, dict) else None
        primary = None
        if isinstance(styles, list):
            for style in styles:
                if isinstance(style, dict) and style.get('description') == 'primaryStyle':
                    selections = style.get('selections')
                    if isinstance(selections, list) and selections and isinstance(selections[0], dict):
                        value = selections[0].get('perk')
                        if type(value) is int and 0 < value <= 9999999: primary = value
                    break
        teams = data['info'].get('teams')
        outcomes = [t.get('win') for t in teams if isinstance(t,dict) and t.get('teamId')==player['teamId'] and type(t.get('win')) is bool] if isinstance(teams,list) else []
        win = player.get('win') if type(player.get('win')) is bool else outcomes[0] if len(outcomes)==1 else None
        result.append({'team':player['teamId'], 'selected':player.get('puuid') == puuid,
            'name':f'{game_name}#{tag}' if game_name and tag else label('summonerName'),
            'champion':label('championName'), 'champion_id':number('championId'),
            'win':win,
            'kills':number('kills'), 'deaths':number('deaths'), 'assists':number('assists'),
            'item_slots':[number('item'+str(i)) for i in range(6)], 'trinket':number('item6'),
            'spells':[number('summoner1Id'), number('summoner2Id')], 'rune':primary,
            'damage':number('totalDamageDealtToChampions'), 'gold':number('goldEarned'),
            'lane_cs':number('totalMinionsKilled'), 'jungle_cs':number('neutralMinionsKilled'),
            'vision':number('visionScore'), 'role':label('teamPosition',20) or label('individualPosition',20)})
        for key, source in (('wards_placed', 'wardsPlaced'), ('wards_killed', 'wardsKilled')):
            if (value := number(source)) is not None:
                result[-1][key] = value
        if type(player.get('firstBloodKill')) is bool:
            result[-1]['first_blood'] = player['firstBloodKill']
        multi_kill = player.get('largestMultiKill')
        if type(multi_kill) is int and 2 <= multi_kill <= 5:
            result[-1]['multi_kill'] = multi_kill
    if sum(1 for player in result if player['selected']) != 1:
        raise DetailsExtractionError('player_unavailable', 'Participante selecionado indisponível no placar.')
    board = {'participants':result, 'unassigned_participants':len(players)-len(result)}
    objectives = extract_team_objectives(data['info'].get('teams'))
    if objectives:
        board['team_objectives'] = objectives
    return board


def _timeline_roster(match):
    info = match['info']
    players = info.get('participants')
    if not isinstance(players, list) or len(players) != 10:
        return {}
    roster = {}
    for row in players:
        if not isinstance(row, dict):
            return {}
        pid, team, champion = row.get('participantId'), row.get('teamId'), row.get('championId')
        if type(pid) is not int or not 1 <= pid <= 10 or pid in roster or team not in (100, 200) or type(champion) is not int:
            return {}
        position = row.get('teamPosition')
        role = position if position in ('TOP', 'JUNGLE', 'MIDDLE', 'BOTTOM', 'UTILITY') else None
        roster[pid] = {'team': team, 'champion_id': champion, 'champion': row.get('championName') or 'Campeão',
                       'role': role, 'puuid': row.get('puuid')}
    if any(sum(row['team'] == team for row in roster.values()) != 5 for team in (100, 200)):
        return {}
    return {'players': roster, 'rift': info.get('mapId') == 11 or info.get('queueId') in RIFT_QUEUE_IDS}


def _timeline_snapshot(frame, roster, owner, rival):
    samples = frame.get('participantFrames')
    if not isinstance(samples, dict):
        return None

    def stat(pid, field):
        sample = samples.get(str(pid))
        value = sample.get(field) if isinstance(sample, dict) else None
        return value if type(value) is int and 0 <= value <= 1_000_000 else None

    def cs(pid):
        lane, jungle = stat(pid, 'minionsKilled'), stat(pid, 'jungleMinionsKilled')
        return lane + jungle if lane is not None and jungle is not None else None

    gold = {pid: stat(pid, 'totalGold') for pid in roster}
    team_gold = None
    if all(value is not None for value in gold.values()):
        team = roster[owner]['team']
        team_gold = sum(gold[pid] if row['team'] == team else -gold[pid] for pid, row in roster.items())
    own_gold, rival_gold = gold[owner], gold.get(rival)
    if own_gold is None:
        return None
    own_cs, rival_cs = cs(owner), cs(rival)
    return {'seconds': frame['timestamp'] // 1000, 'own_gold': own_gold, 'rival_gold': rival_gold,
            'diff': own_gold - rival_gold if rival_gold is not None else None, 'team_diff': team_gold,
            'own_cs': own_cs, 'rival_cs': rival_cs, 'cs_diff': own_cs - rival_cs if own_cs is not None and rival_cs is not None else None,
            'own_level': stat(owner, 'level'), 'rival_level': stat(rival, 'level')}


def _timeline_events(events, roster, owner, rival, item_names):
    purchases, notable = [], []
    objectives = {'DRAGON': 'Dragão', 'RIFTHERALD': 'Arauto', 'HORDE': 'Vastilarvas', 'BARON_NASHOR': 'Barão'}
    team = roster[owner]['team']
    participants = {pid: row['champion'] for pid, row in roster.items()}
    for event in events:
        seconds = event['timestamp'] // 1000
        kind, pid = event.get('type'), event.get('participantId')
        item_id = event.get('itemId')
        if kind == 'ITEM_PURCHASED' and pid == owner and type(item_id) is int and item_id > 0:
            purchases.append((seconds, item_id))
        if kind == 'ITEM_UNDO' and pid == owner and type(event.get('beforeId')) is int:
            undone = event['beforeId']
            index = next((i for i in range(len(purchases) - 1, -1, -1) if purchases[i][1] == undone), None)
            if index is not None:
                purchases.pop(index)
        killer, victim = event.get('killerId'), event.get('victimId')
        assists = event.get('assistingParticipantIds')
        assists = [p for p in assists if type(p) is int and p in participants] if isinstance(assists, list) else []
        relevant = owner in (killer, victim) or owner in assists
        label, category = None, None
        if kind == 'CHAMPION_KILL' and relevant and type(victim) is int and victim in participants:
            attacker = participants.get(killer, 'O mapa') if type(killer) is int else 'O mapa'
            subject = participants[victim]
            label = f'{attacker} abateu {subject}'
            if assists:
                label += ' · assistência de ' + ', '.join(participants[p] for p in assists)
            category = 'death' if victim == owner else 'kill'
        elif kind == 'ELITE_MONSTER_KILL' and isinstance(event.get('monsterType'), str) and event['monsterType'] in objectives:
            category = 'objective'
            label = objectives[event['monsterType']]
        elif kind in ('BUILDING_KILL', 'TURRET_PLATE_DESTROYED'):
            own_lane = event.get('laneType')
            relevant = relevant or (rival is not None and rival in (killer, *assists))
            if kind == 'BUILDING_KILL' and event.get('buildingType') == 'TOWER_BUILDING':
                label, category = 'Torre destruída', 'tower'
            elif kind == 'TURRET_PLATE_DESTROYED' and relevant:
                label, category = 'Placa destruída', 'plate'
            lane = {'TOP_LANE': 'Topo', 'MID_LANE': 'Meio', 'BOT_LANE': 'Atirador'}
            if label and isinstance(own_lane, str) and own_lane in lane:
                label += f' · {lane[own_lane]}'
        if label:
            side = event.get('killerTeamId')
            if category in ('tower', 'plate') and event.get('teamId') in (100, 200):
                side = 300 - event['teamId']
            if side not in (100, 200) and type(killer) is int and killer in roster:
                side = roster[killer]['team']
            row = {'minute': seconds // 60, 'seconds': seconds, 'kind': category, 'label': label}
            if side in (100, 200):
                row['side'] = 'ally' if side == team else 'enemy'
                if category not in ('kill', 'death'):
                    row['label'] += ' · seu time' if side == team else ' · time inimigo'
            notable.append(row)

    items = [{'minute': seconds // 60, 'seconds': seconds, 'item_id': item,
              'name': item_names.get(str(item)) or f'Item {item}'} for seconds, item in purchases]
    # Sample every phase so fights in a long early game cannot crowd out later objectives.
    selected = []
    for start, end in ((0, 840), (840, 1500), (1500, math.inf)):
        phase = [event for event in notable if start <= event['seconds'] < end]
        first = {}
        for event in phase:
            first.setdefault(event['kind'], event)
        representative = list(first.values())
        additional = [event for event in phase if event is not first[event['kind']]]
        selected.extend((representative + additional)[:6])
    return items, sorted(selected, key=lambda event: event['seconds'])


def empty_timeline():
    return {'available': False, 'gold_curve': [], 'checkpoints': [], 'item_timeline': [], 'key_events': []}


def summarize_timeline(timeline, match, perspective, puuid, item_names):
    roster = match.get('players', {})
    if perspective:
        owners = [pid for pid, row in roster.items() if (row['team'], row['champion_id']) == perspective]
    elif puuid:
        owners = [pid for pid, row in roster.items() if row['puuid'] == puuid]
    else:
        owners = []
    if len(owners) != 1:
        return empty_timeline()
    owner = owners[0]
    side, role = roster[owner]['team'], roster[owner]['role']
    rival = None
    if match['rift'] and role:
        same_role = [pid for pid, row in roster.items() if row['role'] == role]
        rivals = [pid for pid in same_role if roster[pid]['team'] != side]
        if len(same_role) == 2 and len(rivals) == 1:
            rival = rivals[0]

    def stamped(row):
        return isinstance(row, dict) and type(row.get('timestamp')) is int and row['timestamp'] >= 0
    frames = sorted(filter(stamped, timeline['info']['frames']), key=lambda frame: frame['timestamp'])
    snapshots = [snapshot for frame in frames if (snapshot := _timeline_snapshot(frame, roster, owner, rival))]
    if not snapshots:
        return empty_timeline()
    points = {}
    for snapshot in snapshots:
        minute = snapshot['seconds'] // 60
        points.setdefault(minute, {'minute': minute, **{key: snapshot[key] for key in
                           ('seconds', 'own_gold', 'rival_gold', 'diff', 'team_diff')}})
    checkpoints = []
    for minute in (5, 10, 14, 20, 30):
        target = minute * 60
        if snapshots[-1]['seconds'] < target:
            continue
        nearest = min(snapshots, key=lambda point: abs(point['seconds'] - target))
        if abs(nearest['seconds'] - target) <= 30:
            checkpoints.append({'minute': minute, 'gold_diff': nearest['diff'], **nearest})
    events = sorted((event for frame in frames if isinstance(frame.get('events'), list)
                     for event in frame['events'] if stamped(event)), key=lambda event: event['timestamp'])
    items, notable = _timeline_events(events, roster, owner, rival, item_names)
    return {'available': True, 'gold_curve': list(points.values()), 'checkpoints': checkpoints,
            'item_timeline': items, 'key_events': notable,
            'rival_champion': roster[rival]['champion'] if rival is not None else None,
            'rival_champion_id': roster[rival]['champion_id'] if rival is not None else None}


def _compact_timeline(timeline):
    if timeline is None:
        return None
    frames = []
    stats = ('totalGold', 'minionsKilled', 'jungleMinionsKilled', 'level')
    event_fields = ('type', 'timestamp', 'participantId', 'itemId', 'beforeId', 'killerId', 'victimId',
                    'assistingParticipantIds', 'monsterType', 'buildingType', 'killerTeamId', 'teamId', 'laneType')
    relevant = ('ITEM_PURCHASED', 'ITEM_UNDO', 'CHAMPION_KILL', 'ELITE_MONSTER_KILL', 'BUILDING_KILL', 'TURRET_PLATE_DESTROYED')
    for frame in timeline['info']['frames']:
        if not isinstance(frame, dict):
            continue
        players, events = frame.get('participantFrames'), frame.get('events')
        frames.append({'timestamp': frame.get('timestamp'),
                       'participantFrames': {pid: {key: row.get(key) for key in stats}
                                             for pid, row in players.items() if isinstance(row, dict)}
                       if isinstance(players, dict) else {},
                       'events': [{key: event[key] for key in event_fields if key in event}
                                  for event in events if isinstance(event, dict) and event.get('type') in relevant]
                       if isinstance(events, list) else []})
    return {'info': {'frames': frames}}


class MatchDetails:
    def __init__(self,store,api,current,commit,stop_event,clock=time.monotonic,local_details=None):
        self.store,self.api,self.current,self.commit,self.stop=store,api,current,commit,stop_event
        self.local_details=local_details
        self.clock=clock;self.lock=threading.RLock();self.running=None;self.errors={};self.retry={};self.generation=0;self.match_errors={};self.rate_retry={}
        self.timeline_lock = threading.Lock()
        self.timelines, self.timeline_rosters = OrderedDict(), OrderedDict()

    @staticmethod
    def _remember(cache, key, entry, limit):
        cache[key] = entry
        cache.move_to_end(key)
        if len(cache) > limit:
            cache.popitem(last=False)

    def remember_timeline_roster(self, match_id, raw_match):
        roster = _timeline_roster(raw_match)
        if roster:
            with self.timeline_lock:
                self._remember(self.timeline_rosters, match_id, roster, 32)

    def timeline(self, match_id, region, names, *, perspective=None, puuid=None):
        if (not isinstance(match_id, str) or not _MATCH.fullmatch(match_id) or region not in PLATFORM_ROUTE
                or match_id.split('_', 1)[0] != region or (not perspective and not puuid)):
            return empty_timeline()
        with self.timeline_lock:
            cached = self.timelines.get(match_id)
            if cached is None or (cached[1] is None and self.clock() - cached[0] >= 60):
                raw = _compact_timeline(self.api.match_timeline(region, match_id, self.stop))
                self._remember(self.timelines, match_id, (self.clock(), raw), 6)
            else:
                self.timelines.move_to_end(match_id)
                raw = cached[1]
            if raw is None:
                return empty_timeline()
            roster = self.timeline_rosters.get(match_id)
            if roster is None:
                try:
                    roster = _timeline_roster(self.api.match(match_id, region, self.stop))
                except RiotAPIError:
                    return empty_timeline()
                self._remember(self.timeline_rosters, match_id, roster, 32)
            else:
                self.timeline_rosters.move_to_end(match_id)
        return summarize_timeline(raw, roster, perspective, puuid, names)

    def status(self,profile,ids):
        key=identity_key(profile)
        if not key:return {'state':'unavailable','error':'missing_identity','details':{}}
        try: details=self.store.official_details(profile['id'],key,ids)
        except (OSError,ValueError,TypeError,sqlite3.Error):return {'state':'unavailable','error':'storage','details':{}}
        token=(profile['id'],key)
        with self.lock:
            running=self.running==token
            failures={match_id:dict(self.match_errors[(token,match_id)]) for match_id in ids or [] if (token,match_id) in self.match_errors and not has_scoreboard(details.get(match_id))}
            error=next((value['category'] for value in failures.values()),self.errors.get(token,'') if ids is None else '')
            remaining=max(0,math.ceil(self.rate_retry.get(token,0)-self.clock()))
        return {'state':'loading' if running else 'error' if error else 'ready', 'error':error,'details':details,
                'match_errors':failures,'retry_after_seconds':remaining}
    def start(self,profile,ids,full=False):
        key=identity_key(profile)
        if not key:return {'state':'unavailable','error':'missing_identity'}
        if not isinstance(ids,list) or len(ids)>7 or any(not isinstance(v,str) or not _MATCH.fullmatch(v) for v in ids):raise ValueError('Seleção de partidas inválida.')
        ids=list(dict.fromkeys(ids)); contexts={row.get('match_id'):row for row in self.store.official_matches(profile['id'],strict=True,all_rows=True)}
        known=set(contexts)
        if any(v not in known for v in ids):raise ValueError('Partida não pertence ao perfil selecionado.')
        if type(full) is not bool or (full and len(ids) != 1):raise ValueError('Seleção de placar inválida.')
        existing=self.store.official_details(profile['id'],key,ids); pending=[v for v in ids if v not in existing or (full and not has_scoreboard(existing[v]))]
        if not pending:return {'state':'ready'}
        if not self.api.status()['configured'] and not (full and self.local_details):return {'state':'error','error':'missing_key'}
        token=(profile['id'],key)
        with self.lock:
            if self.running:return {'state':'loading' if self.running==token and not full else 'busy'}
            remaining=max(0,math.ceil(self.rate_retry.get(token,0)-self.clock()))
            if remaining:return {'state':'error','error':'rate_limit','retry_after_seconds':remaining}
            if not full and self.clock()<self.retry.get(token,0):return {'state':'error','error':self.errors.get(token,'unavailable')}
            for match_id in pending:self.match_errors.pop((token,match_id),None)
            self.running=token;self.errors.pop(token,None)
            threading.Thread(target=self._worker,args=(dict(profile),pending,token,self.generation,full,{mid:contexts[mid] for mid in ids}),daemon=True,name='match-details').start()
        return {'state':'loading'}
    def _try_local(self, profile, match_id):
        if self.local_details is None:
            return None, None
        try:
            if self.stop.is_set() or not self.current(profile):
                raise RiotAPIError('cancelled', 'Perfil alterado.')
            details = self.local_details(profile, match_id)
            if not isinstance(details, dict) or not has_scoreboard(details) or len(details['scoreboard']['participants']) != 10:
                return None, 'local_unavailable'
            if self.stop.is_set() or not self.current(profile):
                raise RiotAPIError('cancelled', 'Perfil alterado.')
            return details, None
        except DetailsExtractionError as exc:
            return None, exc.category
        except (OSError, ValueError, TypeError, KeyError):
            return None, 'local_unavailable'

    def _worker(self,profile,ids,token,generation,full=False,contexts=None):
        error='';delay=300;failures={};match_id=None;rate_delay=0
        try:
            for i,match_id in enumerate(ids):
                if self.stop.is_set() or not self.current(profile):raise RiotAPIError('cancelled','Perfil alterado.')
                if i and self.stop.wait(.6):raise RiotAPIError('cancelled','Encerrado.')
                local_attempted=False;local_error=None
                try:
                    context=(contexts or {}).get(match_id,{})
                    details=None
                    if full and self.local_details and (context.get('queue_id')==2400 or not self.api.status()['configured']):
                        local_attempted=True;details,local_error=self._try_local(profile,match_id)
                        if details is None and context.get('queue_id')==2400:
                            failures[match_id]={'category':local_error or 'local_unavailable','http_status':None,'fallback_error':local_error or 'local_unavailable','reason':'private_match_v5'}
                            continue
                    if details is None:
                        data=self.api.match(match_id,profile['region'],self.stop)
                        roster = _timeline_roster(data)
                        if roster:
                            with self.timeline_lock:
                                self._remember(self.timeline_rosters, match_id, roster, 32)
                        details=extract_details(data,profile['puuid'],match_id)
                        if full:details['scoreboard']=extract_scoreboard(data,profile['puuid'],match_id)
                except RiotAPIError as exc:
                    if full and exc.category in ('forbidden','not_found') and self.local_details:
                        if not local_attempted:details,local_error=self._try_local(profile,match_id)
                        if details is None:
                            failures[match_id]={'category':exc.category,'http_status':exc.http_status,'fallback_error':local_error or 'local_unavailable'}
                            continue
                    elif exc.category=='not_found':
                        failures[match_id]={'category':'not_found','http_status':exc.http_status}
                        continue
                    else:raise
                except DetailsExtractionError as exc:
                    failures[match_id]={'category':exc.category,'http_status':None}
                    continue
                except (ValueError, KeyError, TypeError):
                    failures[match_id]={'category':'invalid_payload','http_status':None}
                    continue
                if self.stop.is_set() or not self.current(profile):raise RiotAPIError('cancelled','Perfil alterado.')
                if not self.commit(profile,match_id,token[1],details):raise RiotAPIError('cancelled','Perfil alterado.')
        except RiotAPIError as exc:
            error=exc.category
            if error=='rate_limit':rate_delay=max(1,exc.retry_after or 1)
            delay=max(300,rate_delay)
            if match_id and error!='cancelled':failures[match_id]={'category':error,'http_status':exc.http_status}
        except (OSError, sqlite3.Error):
            error='storage'
            if match_id:failures[match_id]={'category':error,'http_status':None}
        except Exception:
            error='internal_error'
            if match_id:failures[match_id]={'category':error,'http_status':None}
        finally:
            with self.lock:
                if not error and failures:error=next(iter(failures.values()))['category']
                if error and error!='cancelled' and (generation==self.generation or error=='rate_limit'):
                    self.errors[token]=error;self.retry[token]=self.clock()+delay
                    for failed_id,diagnostic in failures.items():self.match_errors[(token,failed_id)]=diagnostic
                    if rate_delay:self.rate_retry[token]=self.clock()+rate_delay
                self.running=None
    def credentials_updated(self):
        with self.lock:
            self.generation+=1
            for key,error in list(self.errors.items()):
                if error in ('invalid_key','forbidden'):
                    self.errors.pop(key,None);self.retry.pop(key,None)
            for item in list(self.match_errors):
                if self.match_errors[item]['category'] in ('invalid_key','forbidden'):self.match_errors.pop(item,None)
