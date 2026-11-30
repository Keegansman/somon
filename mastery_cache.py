"""Private bounded cache of official champion mastery for the selected profile."""
import json
import os
import tempfile
import threading
from datetime import datetime,timezone
from ranked_cache import RankedCache
from riot_api import RiotAPIError

def valid_rows(rows):
    if not isinstance(rows,list) or len(rows)>500:return False
    seen=set()
    for row in rows:
        if not isinstance(row,dict):return False
        if any(type(row.get(k)) is not int or not 0<=row[k]<=2_147_483_647 for k in ('champion_id','level','points')):return False
        if not row['champion_id'] or row['champion_id'] in seen:return False
        seen.add(row['champion_id'])
        if any(row.get(k) is not None and (type(row[k]) is not int or not 0<=row[k]<=9_999_999_999_999) for k in ('last_played','points_to_next','tokens')):return False
    return True

class MasteryCache(RankedCache):
    def __init__(self,directory,api,resolve,clock=None):
        super().__init__(directory,api,resolve,**({'clock':clock} if clock else {}))
        self.path=self.path.parent/'mastery'
    def read(self,key):
        if not key or not self._safe_directory():return None
        try:
            path=self.path/(key+'.json')
            if path.is_symlink() or path.stat().st_size>256000:return None
            data=json.loads(path.read_text(encoding='utf8'))
            if not valid_rows(data.get('entries')):return None
            updated=data.get('updated')
            if type(updated) not in (int,float) or not 0<updated<=self.clock()+300:return None
            return data
        except (OSError,ValueError,TypeError,AttributeError):return None
    def write(self,key,data):
        if not valid_rows(data['entries']):raise ValueError('Maestria inválida.')
        if not self._safe_directory(create=True):raise OSError('Cache indisponível.')
        fd,name=tempfile.mkstemp(dir=self.path,prefix='.mastery-',suffix='.tmp')
        try:
            with os.fdopen(fd,'w',encoding='utf8') as stream:
                json.dump(data,stream,allow_nan=False);stream.flush();os.fsync(stream.fileno())
            if not self._safe_directory():raise OSError('Cache indisponível.')
            os.replace(name,self.path/(key+'.json'))
        finally:
            if os.path.exists(name):os.unlink(name)
    def get(self,profile,full=False):
        if not isinstance(profile,dict):return {'state':'no_profile','entries':[]}
        key=self.key(profile.get('puuid'),profile.get('region'));cached=self.read(key);job=profile.get('id')
        with self.lock:
            now=self.clock()
            if (not self.closed and job and job not in self.running and now>=self.retry.get(job,0)
                and self.api.status()['configured'] and (not cached or now-cached['updated']>=21600 or (full and not cached.get('complete',False)))):
                self.running.add(job)
                threading.Thread(target=self.worker,args=(dict(profile),self.generation,bool(full or (cached and cached.get('complete')))),daemon=True,name='mastery-cache').start()
            running=job in self.running;error=self.errors.get(job,'');retry=max(0,int(self.retry.get(job,0)-now+.999))
        if not self.api.status()['configured'] and not error:error='missing_key'
        state='loading' if running else 'cached' if cached and error else 'ready' if cached else 'error' if error else 'unavailable'
        return {'state':state,'entries':cached['entries'] if cached else [],'has_cache':bool(cached),'complete':bool(cached and cached.get('complete') is True),
                'updated_at':datetime.fromtimestamp(cached['updated'],timezone.utc).isoformat() if cached else None,
                'error':error,'retry_after_seconds':retry}
    def worker(self,profile,generation,full=False):
        job=profile['id']
        try:
            puuid,platform=profile.get('puuid'),profile.get('region')
            if not self.key(puuid,platform):
                puuid=self.api.account_by_riot_id(profile['riot_id'],platform)['puuid']
                if not self.resolve(profile,puuid):return
            key=self.key(puuid,platform)
            if not key:raise ValueError('Perfil inválido.')
            entries=self.api.champion_mastery(puuid,platform,all_champions=True) if full else self.api.champion_mastery(puuid,platform)
            if not valid_rows(entries):raise ValueError('Maestria inválida.')
            if not self.closed:self.write(key,{'updated':self.clock(),'entries':entries,'complete':full})
            with self.lock:self.errors.pop(job,None);self.retry.pop(job,None)
        except Exception as error:
            category=error.category if isinstance(error,RiotAPIError) else 'unavailable'
            with self.lock:
                if generation==self.generation or category=='rate_limit':
                    self.errors[job]=category;self.retry[job]=self.clock()+max(300,getattr(error,'retry_after',0) or 0)
        finally:
            with self.lock:self.running.discard(job)
