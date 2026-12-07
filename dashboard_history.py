"""Bounded Dashboard aggregates from the selected profile's local summaries."""
import json
import re
import sqlite3
import threading
import unicodedata
from collections import Counter
from contextlib import closing
from datetime import datetime
from somon_score import match_queue as _category, performance_summary, queue_matches, score_match

def _key(value):
    return ''.join(c for c in unicodedata.normalize('NFKD',value.lower()) if c in 'abcdefghijklmnopqrstuvwxyz0123456789')

def _timestamp(value):
    if not isinstance(value,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})',value): return None
    try:
        date=datetime.fromisoformat(value.replace('Z','+00:00'))
        return date.timestamp() if date.tzinfo and date.timestamp()>0 else None
    except (ValueError,OverflowError,OSError): return None

def _champion_profile(rows, profile_id, champion_id, names):
    stored_count = matched_count = count = wins = kda_count = 0
    totals = dict.fromkeys(('kills', 'deaths', 'assists'), 0)
    coverage_oldest = coverage_latest = oldest = latest = last_known = None
    queues, sources, roles = Counter(), Counter(), Counter()
    recent = []
    for row in rows:
        if not isinstance(row, dict) or row.get('profile_id') != profile_id:
            continue
        stored_count += 1
        date = row.get('created_at')
        timestamp = _timestamp(date)
        dated = (timestamp, date) if timestamp is not None else None
        if dated:
            coverage_oldest = min(coverage_oldest or dated, dated)
            coverage_latest = max(coverage_latest or dated, dated)
        identifier, name = row.get('champion_id'), row.get('champion')
        if type(identifier) is int and identifier > 0:
            if identifier != champion_id:
                continue
        elif not isinstance(name, str) or _key(name.strip()[:80]) not in names:
            continue
        matched_count += 1
        if not dated:
            continue
        last_known = max(last_known or dated, dated)
        if row.get('completed') is not True or row.get('result') not in ('win', 'loss'):
            continue
        count += 1
        wins += row['result'] == 'win'
        oldest = min(oldest or dated, dated)
        latest = max(latest or dated, dated)
        queue = row.get('queue_id')
        queue = queue if type(queue) is int and queue > 0 else None
        queues[queue] += 1
        source = row.get('source')
        sources[source if source in ('riot_api', 'lcu') else 'unknown'] += 1
        role = row.get('role')
        if role in ('TOP', 'JUNGLE', 'MIDDLE', 'BOTTOM', 'UTILITY'):
            roles[role] += 1
        if all(type(row.get(key)) is int and 0 <= row[key] <= 9007199254740991 for key in totals):
            kda_count += 1
            for key in totals:
                totals[key] += row[key]
        recent.append((timestamp, str(row.get('match_id') or ''), {
            'created_at': date, 'queue_id': queue, 'result': row['result'],
        }))
        recent.sort(key=lambda item: item[:2], reverse=True)
        del recent[10:]
    role = roles.most_common(2)
    return {'stored_count': stored_count, 'matched_count': matched_count, 'count': count,
            'wins': wins, 'losses': count - wins, 'win_rate': wins * 100 / count if count else None,
            'kda_count': kda_count, 'average_kda': [totals[key] / kda_count for key in totals] if kda_count else None,
            'kda': (totals['kills'] + totals['assists']) / totals['deaths'] if totals['deaths'] else None,
            'oldest': oldest[1] if oldest else None, 'latest': latest[1] if latest else None,
            'coverage_oldest': coverage_oldest[1] if coverage_oldest else None,
            'coverage_latest': coverage_latest[1] if coverage_latest else None,
            'last_known': last_known[1] if last_known else None,
            'queues': [{'queue_id': queue, 'count': size} for queue, size in queues.most_common()],
            'sources': dict(sources), 'role': role[0][0] if role and (len(role) == 1 or role[0][1] > role[1][1]) else None,
            'recent': [item[2] for item in recent]}

def _aggregate(rows,profile_id):
    names=('all','solo','flex','normal','aram','other')
    groups={name:{'count':0,'wins':0,'kills':0,'deaths':0,'assists':0,'excluded':0,'champions':{},'sample':[]} for name in names}
    queues={}; roles={}; total=0; oldest=None; latest=None
    def positive_int(x): return type(x) is int and 0<=x<=9007199254740991
    for row in rows:
        if not isinstance(row,dict) or row.get('profile_id') != profile_id: continue
        total+=1
        date=_timestamp(row.get('created_at'))
        if date is not None:
            if oldest is None or date < oldest[0]: oldest=(date,row['created_at'])
            if latest is None or date > latest[0]: latest=(date,row['created_at'])
        category=_category(row.get('queue_id'),row.get('game_mode'))
        role=row.get('role')
        if row.get('completed') is True and category in ('solo','flex') and role in ('TOP','JUNGLE','MIDDLE','BOTTOM','UTILITY'):
            roles[role]=roles.get(role,0)+1
        champ=row.get('champion'); champ=champ.strip()[:80] if isinstance(champ,str) else ''
        key=_key(champ)
        valid=row.get('completed') is True and row.get('result') in ('win','loss') and key and all(positive_int(row.get(k)) for k in ('kills','deaths','assists'))
        is_rift = queue_matches(category, 'all')
        for name in (('all', category) if is_rift else (category,)):
            group=groups[name]
            if not valid:
                group['excluded']+=1; continue
            group['count']+=1; group['wins']+=int(row['result']=='win')
            for field in ('kills','deaths','assists'): group[field]+=row[field]
            entry=group['champions'].setdefault(key,{'name':champ,'count':0,'wins':0,'kills':0,'deaths':0,'assists':0})
            entry['count']+=1; entry['wins']+=int(row['result']=='win')
            for field in ('kills','deaths','assists'): entry[field]+=row[field]
            if date is not None:
                sample=group['sample']; sample.append((date,{'profile_id':profile_id,'created_at':row['created_at'],'result':row['result'],'queue_id':row.get('queue_id'),'game_mode':row.get('game_mode')}))
                sample.sort(key=lambda x:x[0],reverse=True)
                del sample[20:]
        if valid and is_rift:
            q=row.get('queue_id'); mode=row.get('game_mode')
            if type(q) is not int: q=None
            known={400:'Normal Draft',420:'Ranqueada Solo/Duo',430:'Normal',440:'Ranqueada Flex',450:'ARAM',2400:'ARAM: Caos',490:'Normal Rápida'}
            label=known.get(q) or (f'Fila {q}' if type(q) is int and q>0 else 'ARAM' if mode=='ARAM' else 'Summoner’s Rift' if mode=='RIFT' else 'Modo não informado')
            queues[label]=queues.get(label,0)+1
    for group in groups.values():
        count=group['count']; deaths=group['deaths']
        group['winRate']=group['wins']/count*100 if count else None
        group['kda']=(group['kills']+group['assists'])/deaths if count and deaths else None
        champions=list(group.pop('champions').values())
        for entry in champions:
            entry['winRate']=entry['wins']/entry['count']*100
            entry['kda']=(entry['kills']+entry['assists'])/entry['deaths'] if entry['deaths'] else None
        group['favorites']=sorted(champions,key=lambda e:(-e['count'],e['name'].casefold()))[:3]
        group['best']=sorted(champions,key=lambda e:(-int(e['count']>=3),-e['winRate'],-(e['kda'] if e['kda'] is not None else float('inf')),-e['count'],e['name'].casefold()))[:3]
        group['sample']=[r for _,r in group['sample']]
    groups['all']['queueCounts']=queues
    return {'groups':groups,'roles':roles,'stored_count':total,'oldest':oldest[1] if oldest else None,'latest':latest[1] if latest else None}

def _evolution(rows,profile_id,queue,period):
    """Chronological local samples; undated results cannot define a sequence."""
    eligible=[];undated=0
    for row in rows:
        if not isinstance(row,dict) or row.get('profile_id')!=profile_id or row.get('completed') is not True or row.get('result') not in ('win','loss'):continue
        if not queue_matches(_category(row.get('queue_id'),row.get('game_mode')), queue):continue
        timestamp=_timestamp(row.get('created_at'))
        if timestamp is None:undated+=1;continue
        eligible.append((timestamp,str(row.get('match_id') or ''),row))
    eligible.sort(key=lambda item:(item[0],item[1]),reverse=True)
    current=eligible[:period];previous=eligible[period:period*2]
    def metrics(items):
        count=len(items);wins=sum(row['result']=='win' for _,_,row in items)
        valid=lambda x:type(x) is int and 0<=x<=9007199254740991
        kda_valid=bool(count) and all(all(valid(row.get(key)) for key in ('kills','deaths','assists')) for _,_,row in items)
        deaths=sum(row['deaths'] for _,_,row in items) if kda_valid else None
        kda=(sum(row['kills']+row['assists'] for _,_,row in items)/deaths if deaths else None) if kda_valid else None
        return {'count':count,'wins':wins,'losses':count-wins,'win_rate':wins*100/count if count else None,'kda':kda,'kda_available':kda_valid,'deaths':deaths}
    current_metrics=metrics(current);prior=metrics(previous) if len(current)==period and len(previous)==period else None
    wins=0;trend=[]
    for index,(_,_,row) in enumerate(reversed(current),1):
        wins+=int(row['result']=='win');trend.append(wins*100/index)
    streak={'result':None,'count':0}
    for _,_,row in eligible:
        if streak['result'] is None:streak['result']=row['result']
        if row['result']!=streak['result']:break
        streak['count']+=1
    longest={'result':None,'count':0};last=None;length=0
    for _,_,row in reversed(eligible):
        length=length+1 if row['result']==last else 1;last=row['result']
        if length>longest['count']:longest={'result':last,'count':length}
    return {'period':period,'queue':queue,'current':current_metrics,'previous':prior,'trend':trend,
            'results':[{'result':row['result'],'created_at':row['created_at']} for _,_,row in reversed(current)],
            'streak':streak,'longest':longest,'analyzed_for_streak':len(eligible),'undated_excluded':undated}

def _explore(rows,profile_id,queue,sample,start_date='',end_date=''):
    eligible=[];undated=0
    for row in rows:
        if not isinstance(row,dict) or row.get('profile_id')!=profile_id or row.get('completed') is not True or row.get('result') not in ('win','loss'):continue
        if not queue_matches(_category(row.get('queue_id'),row.get('game_mode')), queue):continue
        timestamp=_timestamp(row.get('created_at'))
        if timestamp is None:undated+=1;continue
        date=row['created_at'][:10]
        if (start_date and date<start_date) or (end_date and date>end_date):continue
        eligible.append((timestamp,str(row.get('match_id') or ''),row))
    eligible.sort(key=lambda x:(x[0],x[1]),reverse=True)
    n=len(eligible) if sample=='all' else int(sample);current=eligible[:n]; previous=eligible[n:2*n] if sample!='all' and len(eligible)>=2*n else []
    def summarize(items):
        wins=sum(r['result']=='win' for _,_,r in items);count=len(items);valid=lambda x:type(x) is int and 0<=x<=9007199254740991
        complete=bool(count) and all(all(valid(r.get(k)) for k in ('kills','deaths','assists')) for _,_,r in items)
        deaths=sum(r['deaths'] for _,_,r in items) if complete else None
        return {'count':count,'wins':wins,'losses':count-wins,'win_rate':100*wins/count if count else None,'kda':sum(r['kills']+r['assists'] for _,_,r in items)/deaths if deaths else None,'kda_available':complete,'deaths':deaths}
    def breakdown(items):
        champions={};roles={}
        for t,mid,r in items:
            name=r.get('champion');key=_key(name.strip()[:80]) if isinstance(name,str) else ''
            if key:champions.setdefault(key,[]).append((t,mid,r))
            role=r.get('role')
            if r.get('queue_id') in (400,420,430,440,490) and role in ('TOP','JUNGLE','MIDDLE','BOTTOM','UTILITY'):roles[role]=roles.get(role,0)+1
        return {'champions':sorted([{'name':items[0][2]['champion'],**summarize(items)} for items in champions.values()],key=lambda x:(-x['count'],x['name'].casefold())), 'roles':roles}
    def streak(items):
        best={'result':None,'count':0};last=None;length=0
        for _,_,r in reversed(items):
            length=length+1 if r['result']==last else 1;last=r['result']
            if length>best['count']:best={'result':last,'count':length}
        now={'result':items[0][2]['result'],'count':0} if items else {'result':None,'count':0}
        for _,_,r in items:
            if r['result']!=now['result']:break
            now['count']+=1
        return {'current':now,'longest':best}
    chronological=list(reversed(current));chart=[];window=[];running_kills=running_assists=running_deaths=0;running_complete=True
    for _,_,r in chronological:
        window.append(r['result']=='win');window=window[-5:]
        valid=all(type(r.get(k)) is int and 0<=r[k]<=9007199254740991 for k in ('kills','deaths','assists'))
        running_complete=running_complete and valid
        if valid:running_kills+=r['kills'];running_assists+=r['assists'];running_deaths+=r['deaths']
        champion=r.get('champion')
        chart.append({'date':r['created_at'],'result':r['result'],'match_id':r.get('match_id') if isinstance(r.get('match_id'),str) else None,'champion':champion.strip()[:80] if isinstance(champion,str) and champion.strip() else None,'queue_id':r.get('queue_id'),
                      'kills':r.get('kills') if valid else None,'deaths':r.get('deaths') if valid else None,'assists':r.get('assists') if valid else None,
                      'duration':r.get('duration') if type(r.get('duration')) is int and 0<r['duration']<=86400 else None,
                      'role':r.get('role') if r.get('role') in ('TOP','JUNGLE','MIDDLE','BOTTOM','UTILITY') else None,
                      'patch':r.get('patch') if isinstance(r.get('patch'),str) else None,
                      'kda':(r['kills']+r['assists'])/r['deaths'] if valid and r['deaths'] else None,'zero_deaths':bool(valid and not r['deaths']),
                      'aggregate_kda':(running_kills+running_assists)/running_deaths if running_complete and running_deaths else None,
                      'moving':100*sum(window)/5 if len(window)==5 else None,'window_wins':sum(window) if len(window)==5 else None})
    return {'current':summarize(current),'previous':summarize(previous) if previous else None,'current_breakdown':breakdown(current),
            'previous_breakdown':breakdown(previous) if previous else None,'streak':streak(current),'charts':chart[-200:],
            'charts_truncated':len(chart)>200,'undated_excluded':undated,'oldest':current[-1][2]['created_at'] if current else None,'latest':current[0][2]['created_at'] if current else None}

class DashboardHistory:
    def __init__(self, store):
        self.store=store; self.lock=threading.Lock(); self.cache={}; self.evolution_cache={};self.explorer_cache={}

    def scored_details(self, profile_id, details, matches):
        """Add ratings to cached placar replies, without changing stored scoreboards."""
        boards = {mid: detail for mid, detail in details.items()
                  if isinstance(detail, dict) and isinstance(detail.get('scoreboard'), dict)}
        if not boards:
            return details
        by_id = {row['match_id']: row for row in matches if row.get('match_id') in boards}
        missing = list(boards.keys() - by_id.keys())
        if missing:
            placeholders = ','.join('?' for _ in missing)
            with closing(self.store._connect(readonly=True)) as con:
                for mid, payload in con.execute(
                    f'SELECT match_id,payload FROM official_matches WHERE profile_id=? AND match_id IN ({placeholders})',
                    (profile_id, *missing)
                ):
                    by_id[mid] = json.loads(payload)
        result = dict(details)
        for mid, detail in boards.items():
            board = detail['scoreboard']
            scores = score_match(by_id.get(mid, {}), board)
            if scores:
                result[mid] = {**detail, 'scoreboard': {**board, 'participants': [
                    {**player, **score} for player, score in zip(board['participants'], scores)
                ]}}
        return result

    def performance(self, profile_id, identity_key, queue, year, rank):
        if queue not in ('all', 'solo', 'flex', 'normal', 'aram', 'other') or not re.fullmatch(r'all|[0-9]{4}', year):
            raise ValueError('Filtro inválido.')
        if not identity_key or not self.store.path.is_file():
            return performance_summary((), queue_filter=queue)

        def selected_matches(rows):
            for summary, detail in rows:
                try:
                    match = json.loads(summary)
                    if match.get('profile_id') != profile_id or match.get('completed') is not True:
                        continue
                    if not queue_matches(_category(match.get('queue_id'), match.get('game_mode')), queue):
                        continue
                    if year != 'all':
                        timestamp = _timestamp(match.get('created_at'))
                        if timestamp is None or datetime.fromtimestamp(timestamp).year != int(year):
                            continue
                    board = json.loads(detail).get('scoreboard')
                except (AttributeError, ValueError, TypeError, OSError, OverflowError):
                    continue
                if board:
                    yield {**match, 'scoreboard': board}

        with closing(self.store._connect(readonly=True)) as con:
            try:
                rows = con.execute(
                    'SELECT m.payload,d.payload FROM official_matches m JOIN official_match_details d '
                    'ON m.profile_id=d.profile_id AND m.match_id=d.match_id '
                    'WHERE m.profile_id=? AND d.identity_key=? ORDER BY m.created_at DESC, m.match_id DESC',
                    (profile_id, identity_key))
                return performance_summary(selected_matches(rows), rank, presorted=True, queue_filter=queue)
            except sqlite3.OperationalError as exc:
                if 'no such table: official_match' not in str(exc).lower():
                    raise
                return performance_summary((), queue_filter=queue)

    def explore(self,profile_id,queue,sample,start='',end=''):
        if queue not in ('all','solo','flex','normal','aram','other') or sample not in ('10','20','50','100','all'):raise ValueError('Filtro inválido.')
        for value in (start,end):
            if value:
                if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',value):raise ValueError('Data inválida.')
                datetime.strptime(value,'%Y-%m-%d')
        if start and end and start>end:raise ValueError('Período inválido.')
        key=(profile_id,queue,sample,start,end)
        with closing(self.store._connect()) as con:
            try:
                count,maxid=con.execute('SELECT COUNT(*),MAX(rowid) FROM official_matches WHERE profile_id=?',(profile_id,)).fetchone();revision=(count,maxid)
                with self.lock:
                    cached=self.explorer_cache.get(key)
                    if cached and cached[0]==revision:return cached[1]
                rows=(json.loads(row[0]) for row in con.execute('SELECT payload FROM official_matches WHERE profile_id=?',(profile_id,)))
                result=_explore(rows,profile_id,queue,sample,start,end)
            except sqlite3.OperationalError as exc:
                if 'no such table: official_matches' not in str(exc).lower():raise
                revision=(0,None);result=_explore([],profile_id,queue,sample,start,end)
        with self.lock:
            if len(self.explorer_cache)>=24:self.explorer_cache.clear()
            self.explorer_cache[key]=(revision,result)
        return result
    def evolution(self,profile_id,queue,period):
        if queue not in ('all','solo','flex','normal','aram','other') or period not in (10,20,50):raise ValueError('Filtro inválido.')
        with closing(self.store._connect()) as con:
            try:
                count,maxid=con.execute('SELECT COUNT(*),MAX(rowid) FROM official_matches WHERE profile_id=?',(profile_id,)).fetchone();revision=(count,maxid)
                key=(profile_id,queue,period)
                with self.lock:
                    cached=self.evolution_cache.get(key)
                    if cached and cached[0]==revision:return cached[1]
                rows=(json.loads(row[0]) for row in con.execute('SELECT payload FROM official_matches WHERE profile_id=?',(profile_id,)))
                result=_evolution(rows,profile_id,queue,period)
            except sqlite3.OperationalError as exc:
                if 'no such table: official_matches' not in str(exc).lower():raise
                revision=(0,None);key=(profile_id,queue,period);result=_evolution([],profile_id,queue,period)
        with self.lock:
            self.evolution_cache={k:v for k,v in self.evolution_cache.items() if k[0]==profile_id and v[0]==revision}
            self.evolution_cache[key]=(revision,result)
        return result
    def get(self,profile_id):
        with closing(self.store._connect()) as con:
            try:
                count,maxid=con.execute('SELECT COUNT(*),MAX(rowid) FROM official_matches WHERE profile_id=?',(profile_id,)).fetchone()
                revision=(count,maxid)
                with self.lock:
                    cached=self.cache.get(profile_id)
                    if cached and cached[0]==revision: return cached[1]
                rows=(json.loads(row[0]) for row in con.execute('SELECT payload FROM official_matches WHERE profile_id=?',(profile_id,)))
                result=_aggregate(rows,profile_id)
            except sqlite3.OperationalError as exc:
                if 'no such table: official_matches' not in str(exc).lower(): raise
                result=_aggregate([],profile_id); revision=(0,None)
        with self.lock:
            self.cache={profile_id:(revision,result)}
        return result

    def champion(self,profile_id,name,alias=None,*,personal_id=None):
        keys={_key(name)}
        if isinstance(alias,str) and alias: keys.add(_key(alias))
        if personal_id is not None:
            if not self.store.path.is_file():
                return _champion_profile((), profile_id, personal_id, keys)
            with closing(self.store._connect(readonly=True)) as con:
                try:
                    rows = con.execute('SELECT payload FROM official_matches WHERE profile_id=?', (profile_id,))
                    return _champion_profile((json.loads(row[0]) for row in rows), profile_id, personal_id, keys)
                except sqlite3.OperationalError as exc:
                    if 'no such table: official_matches' not in str(exc).lower():
                        raise
            return _champion_profile((), profile_id, personal_id, keys)
        count=wins=kills=deaths=assists=0
        with closing(self.store._connect()) as con:
            try:
                rows=con.execute('SELECT payload FROM official_matches WHERE profile_id=?',(profile_id,))
                for (payload,) in rows:
                    row=json.loads(payload); champion=row.get('champion')
                    if row.get('profile_id')!=profile_id or not isinstance(champion,str) or _key(champion.strip()[:80]) not in keys:continue
                    if row.get('completed') is not True or row.get('result') not in ('win','loss'):continue
                    if not all(type(row.get(k)) is int and 0<=row[k]<=9007199254740991 for k in ('kills','deaths','assists')):continue
                    count+=1;wins+=int(row['result']=='win');kills+=row['kills'];deaths+=row['deaths'];assists+=row['assists']
            except sqlite3.OperationalError as exc:
                if 'no such table: official_matches' not in str(exc).lower():raise
        return {'count':count,'wins':wins,'losses':count-wins,'kda':(kills+assists)/deaths if deaths else None,'deaths':deaths}
