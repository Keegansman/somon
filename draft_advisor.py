"""Draft informativo: histórico real por rota + snapshot público + kits revelados.

Não envia comandos ao cliente. Pontuações são uma combinação local explicável,
não uma probabilidade de vitória. Winrates de builds não viram winrates de campeão.
"""
from collections import defaultdict
import json
import math
from pathlib import Path
import unicodedata

from local_history import RIFT_QUEUE_IDS, V5_QUEUE_ID

BASE = Path(__file__).resolve().parent
ROLES = {'TOP','JUNGLE','MID','ADC','SUPPORT'}
MIN_POWER_GAMES = 3
MIN_COUNTER_GAMES = 50
ENGAGE = {12,14,32,54,59,79,89,111,113,120,154,201,497,516,526,875}
TIER_ORDER = {'S+':0,'S':1,'A':2,'B':3,'C':4}

def different_account(profile, puuid, riot_id):
    def normalized(value):
        return ''.join(value.split()).casefold() if isinstance(value, str) else ''

    pairs = [(normalized(profile.get(field)), normalized(local))
             for field, local in (('puuid', puuid), ('riot_id', riot_id))]
    comparable = [(saved, local) for saved, local in pairs if saved and local]
    return bool(comparable) and all(saved != local for saved, local in comparable)


def role(value):
    return {'MIDDLE':'MID','BOTTOM':'ADC','UTILITY':'SUPPORT'}.get(value,value) if isinstance(value,str) else None


def key(value):
    return ''.join(c for c in unicodedata.normalize('NFKD',value.casefold()) if c.isalnum()) if isinstance(value,str) else ''


def personal_score(row):
    n,wins = row['count'],row['wins']
    # Seis jogos de prior neutro reduzem o efeito de um 1/1; KDA nunca vale sozinho.
    rate = (wins+3)/(n+6)
    volume = min(1,math.log1p(n)/math.log(31))
    kda = min(1,(row.get('kda') if row.get('kda') is not None else 2.5)/5)
    return round(55*rate+25*volume+20*kda,2)


class DraftAdvisor:
    def __init__(self, champions, meta=None, profiles=None):
        self.champions = {c['id']:c['name'] for c in champions}
        self.names = {key(c.get(field)):c['id'] for c in champions for field in ('name','key') if c.get(field)}
        if meta is None:
            try:
                meta = json.loads((BASE/'offline-data/draft-meta-16.23.json').read_text(encoding='utf-8'))
            except (OSError,ValueError):
                meta = {}
        if profiles is None:
            try:
                profiles = json.loads((BASE/'web/champion-profiles.json').read_text(encoding='utf-8'))['champions']
            except (OSError,ValueError,KeyError):
                profiles = {}
        self.profiles = profiles if isinstance(profiles,dict) else {}
        self.meta_info = {k:meta.get(k) for k in ('patch','retrieved_at','source','region','rank')}
        self.meta = {}
        for r in meta.get('rows',[]):
            if not isinstance(r,dict) or r.get('champion_id') not in self.champions or r.get('role') not in ROLES:
                continue
            if type(r.get('source_tier')) is not int or not 0<=r['source_tier']<=5:
                continue
            if any(type(r.get(k)) not in (int,float) or not math.isfinite(r[k]) or not 0<=r[k]<=100 for k in ('win_rate','pick_rate','ban_rate')):
                continue
            self.meta[(r['champion_id'],r['role'])] = {**r,'tier':{0:'S+',1:'S+',2:'S',3:'A',4:'B',5:'C'}[r['source_tier']]}

    def personal(self, matches, details, profile_id, lane):
        champions, opponents = defaultdict(list),defaultdict(list)
        seen = set()
        for row in matches:
            if (not isinstance(row,dict) or not profile_id or row.get('profile_id') != profile_id
                    or row.get('source') not in ('riot_api','lcu') or row.get('completed') is not True
                    or row.get('result') not in ('win','loss') or role(row.get('role')) != lane
                    or row.get('queue_id') not in RIFT_QUEUE_IDS
                    or row.get('completeness') not in (None,'complete') or row.get('partial') is True
                    or row.get('demo') is True or row.get('mode') == 'demo'
                    or (row.get('game_mode') not in (None,'CLASSIC','RIFT')
                        and (row.get('queue_id'), row.get('game_mode')) != (V5_QUEUE_ID, 'OTHER'))
                    or type(row.get('duration')) in (int,float) and row['duration']<300):
                continue
            mid = row.get('match_id')
            cid = row.get('champion_id')
            if type(cid) is not int or cid not in self.champions:
                cid = self.names.get(key(row.get('champion')))
            if not isinstance(mid,str) or not mid or mid in seen or cid not in self.champions:
                continue
            seen.add(mid)
            champions[cid].append(row)
            detail = details.get(mid)
            board = detail.get('scoreboard') if isinstance(detail,dict) else None
            players = board.get('participants') if isinstance(board,dict) else None
            if not isinstance(players,list) or len(players)>10:
                continue
            own = [p for p in players if isinstance(p,dict) and p.get('selected') is True]
            if len(own)!=1 or own[0].get('team') not in (100,200) or own[0].get('champion_id')!=cid:
                continue
            enemy_ids = {p.get('champion_id') for p in players if isinstance(p,dict) and p.get('team') in (100,200)
                         and p['team']!=own[0]['team'] and type(p.get('champion_id')) is int}
            for enemy in enemy_ids & self.champions.keys():
                opponents[enemy].append(row)
        def aggregate(rows):
            n=len(rows);wins=sum(r['result']=='win' for r in rows)
            kda_rows=[r for r in rows if all(type(r.get(k)) is int and 0<=r[k]<=1000 for k in ('kills','deaths','assists'))]
            return {'count':n,'wins':wins,'losses':n-wins,'rate':round(100*wins/n,1),
                    'kda':round(sum(r['kills']+r['assists'] for r in kda_rows)/max(1,sum(r['deaths'] for r in kda_rows)),2) if kda_rows else None,
                    'kda_count':len(kda_rows)}
        return {cid:aggregate(rows) for cid,rows in champions.items()}, {cid:aggregate(rows) for cid,rows in opponents.items()}

    def comp(self, cid):
        row = self.profiles.get(str(cid),{})
        return row.get('comp',{}) if isinstance(row,dict) else {}

    def counter(self, cid, opponent, lane):
        if not opponent:
            return 50,None
        # Fonte lista os três confrontos difíceis do campeão em questão.
        # Se A é um counter de B, a winrate publicada pertence a B contra A.
        for subject,enemy,direction in ((opponent,cid,1),(cid,opponent,-1)):
            for row in self.meta.get((subject,lane),{}).get('counters',[]):
                games,wins = row.get('games'),row.get('wins')
                if row.get('champion_id')!=enemy or type(games) is not int or games<MIN_COUNTER_GAMES or type(wins) is not int or not 0<=wins<=games:
                    continue
                advantage = max(0,50-100*wins/games)
                if advantage < 2:
                    continue
                score=max(0,min(100,50+direction*min(40,advantage*4)))
                return score,{'opponent_id':opponent,'games':games,'favorable':direction==1,'source':'OP.GG'}
        return 50,None

    def recommend(self, matches, details, profile_id, lane, draft):
        if lane not in ROLES:
            raise ValueError('Escolha uma rota válida.')
        history,opponents = self.personal(matches,details,profile_id,lane)
        powers = {cid for cid,row in history.items() if row['count']>=MIN_POWER_GAMES}
        allies=[s for s in draft.get('allies',[]) if s.get('champion_id') in self.champions and not s.get('self')]
        enemies=[s for s in draft.get('enemies',[]) if s.get('champion_id') in self.champions]
        direct=[s['champion_id'] for s in enemies if s.get('role')==lane]
        opponent=direct[0] if len(direct)==1 else None
        estimated = False
        if not direct:
            # Só estima quando um único pick revelado tem esta como rota principal
            # no snapshot. Flex picks continuam sem oponente direto confirmado.
            def primary_role(cid):
                rows=[r for (champ,r_role),r in self.meta.items() if champ==cid]
                return max(rows,key=lambda r:r['pick_rate'])['role'] if rows else None
            probable=[s['champion_id'] for s in enemies if not s.get('role') and primary_role(s['champion_id'])==lane]
            if len(probable)==1:
                opponent=probable[0];estimated=True
        banned={i for i in draft.get('bans',[]) if type(i) is int}
        taken={s['champion_id'] for s in allies+enemies} | banned
        all_taken=taken | {s.get('champion_id') for s in draft.get('allies',[])}
        meta_rows={cid:r for (cid,r_role),r in self.meta.items() if r_role==lane}
        comp=[self.comp(s['champion_id']) for s in allies]
        comp=[c for c in comp if c.get('damage') in ('ad','ap','mixed')]
        ad=sum(1 if c['damage']=='ad' else .5 if c['damage']=='mixed' else 0 for c in comp)/len(comp) if comp else .5
        lacks_tank=len(comp)>=2 and not any(c.get('tank') for c in comp)
        lacks_engage=len(comp)>=2 and not any(s['champion_id'] in ENGAGE or self.comp(s['champion_id']).get('cc')=='high' and self.comp(s['champion_id']).get('range')=='melee' for s in allies)
        def base(cid):
            meta=meta_rows.get(cid,{})
            return {'champion_id':cid,'name':self.champions[cid],'tier':meta.get('tier'),'power_pick':cid in powers,
                    'personal':history.get(cid),'meta_win_rate':meta.get('win_rate'),'pick_rate':meta.get('pick_rate')}
        picks=[]
        for cid in (meta_rows.keys() | history.keys())-taken:
            row=base(cid);personal=history.get(cid);kit=self.comp(cid);reasons=[];synergy=50
            if cid in powers:
                reasons.append('Seu Power Pick')
            counter,evidence=self.counter(cid,opponent,lane)
            if evidence:
                evidence['estimated_role'] = estimated
            if evidence and evidence['favorable']:
                reasons.append(('Possível counter de ' if estimated else 'Bom contra ')+self.champions[opponent])
            if comp and ad>=.7 and kit.get('damage') in ('ap','mixed'):
                synergy+=25 if kit['damage']=='ap' else 12;reasons.append('Traz dano AP')
            elif comp and ad<=.3 and kit.get('damage') in ('ad','mixed'):
                synergy+=25 if kit['damage']=='ad' else 12;reasons.append('Traz dano AD')
            if lacks_tank and kit.get('tank'):
                synergy+=20;reasons.append('Reforça a frontline')
            if lacks_engage and (cid in ENGAGE or kit.get('cc')=='high' and kit.get('range')=='melee'):
                synergy+=15;reasons.append('Traz iniciação')
            personal_value=personal_score(personal) if personal else 40
            meta_value=100-8*meta_rows[cid]['source_tier'] if cid in meta_rows else 40
            synergy=min(100,synergy)
            score=.45*personal_value+.30*meta_value+.15*synergy+.10*counter
            if not reasons:
                reasons.append('Força na rota' if cid in meta_rows else 'Conforto na rota')
            if len(reasons)==1 and personal:
                reasons.append(str(personal['count'])+' jogos completos')
            picks.append({**row,'score':round(score,2),'reasons':reasons[:2],
                          'pillars':{'personal':personal_value,'meta':meta_value,'synergy':synergy,'counter':counter},
                          'counter_evidence':evidence})
        picks.sort(key=lambda r:(-r['score'],-(r['personal'] or {}).get('count',0),r['name']))
        power_rows=[{**base(cid),'score':personal_score(history[cid]),'unavailable':cid in all_taken} for cid in powers]
        power_rows.sort(key=lambda r:(-r['score'],-r['personal']['count'],r['name']))
        ban_rows=[]
        threats=defaultdict(float)
        for cid in powers:
            for r in meta_rows.get(cid,{}).get('counters',[]):
                if type(r.get('games')) is int and r['games']>=MIN_COUNTER_GAMES:
                    threats[r['champion_id']]+=min(20,max(0,50-100*r['wins']/r['games'])*3)
        for cid,meta in meta_rows.items():
            if cid in all_taken:
                continue
            poor=opponents.get(cid);reasons=[]
            score=100-8*meta['source_tier']
            if poor and poor['count']>=3 and poor['losses']>poor['wins']:
                score+=min(35,poor['losses']*3+(50-poor['rate'])/2)
                reasons.append(f"{poor['losses']} derrotas em {poor['count']} jogos")
            if threats[cid]:
                score+=threats[cid];reasons.append('Ameaça aos seus Power Picks')
            if not reasons:
                reasons.append('Ameaça do meta na rota')
            ban_rows.append({**base(cid),'score':round(score,2),'reasons':reasons[:2],'opponent_history':poor})
        ban_rows.sort(key=lambda r:(-r['score'],r['name']))
        tiers=[base(cid) for cid,r in meta_rows.items() if r['tier'] in ('S+','S','A')]
        tiers.sort(key=lambda r:(TIER_ORDER[r['tier']],meta_rows[r['champion_id']]['rank'],r['name']))
        return {'role':lane,'profile_id':profile_id,'games':sum(r['count'] for r in history.values()),
                'power_picks':power_rows[:5],'picks':picks[:6],'bans':ban_rows[:5],'tier_list':tiers,
                'meta':{**self.meta_info,'source_url':'https://op.gg/lol/champions',
                        'tier_legend':'Conversão local da classificação OP.GG: tiers 0/1 → S+, 2 → S, 3 → A, 4 → B, 5 → C.'},
                'opponent_id':opponent,'opponent_estimated':estimated,'minimum_power_games':MIN_POWER_GAMES}
