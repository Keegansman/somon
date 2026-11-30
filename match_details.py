"""Bounded Match-V5 enrichment; cached separately in the existing SQLite database."""
import hashlib
import math
import re
import sqlite3
import threading
import time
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

class MatchDetails:
    def __init__(self,store,api,current,commit,stop_event,clock=time.monotonic,local_details=None):
        self.store,self.api,self.current,self.commit,self.stop=store,api,current,commit,stop_event
        self.local_details=local_details
        self.clock=clock;self.lock=threading.RLock();self.running=None;self.errors={};self.retry={};self.generation=0;self.match_errors={};self.rate_retry={}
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
