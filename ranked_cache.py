"""Private, bounded ranked status cache for one Riot account and platform."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import threading
import time
from datetime import datetime, timezone
from local_history import RANKED_QUEUE_TYPES
from riot_api import PLATFORM_ROUTE, RiotAPIError
from item_assets import _is_link

VALID_PUUID = re.compile(r'[A-Za-z0-9_-]{20,128}\Z')
QUEUES = frozenset(RANKED_QUEUE_TYPES.values())
RANKED_CACHE_VERSION = 2
TIERS = {'IRON','BRONZE','SILVER','GOLD','PLATINUM','EMERALD','DIAMOND','MASTER','GRANDMASTER','CHALLENGER'}

def valid_entries(rows):
    if not isinstance(rows, dict) or not set(rows).issubset(QUEUES): return False
    for row in rows.values():
        if not isinstance(row,dict) or row.get('tier') not in TIERS or row.get('division') not in {'I','II','III','IV'}: return False
        if any(type(row.get(k)) is not int or not 0 <= row[k] <= 1_000_000 for k in ('lp','wins','losses')): return False
        series=row.get('series')
        if series is not None:
            if not isinstance(series,dict) or any(type(series.get(k)) is not int or not 0 <= series[k] <= 100 for k in ('wins','losses','target')): return False
            if not isinstance(series.get('progress'),str) or not re.fullmatch(r'[WLN]{0,20}',series['progress']): return False
    return True

class RankedCache:
    def __init__(self, directory, api, resolve, clock=time.time):
        self.path = Path(directory) / 'game-assets' / 'ranked'
        self.api, self.resolve, self.clock = api, resolve, clock
        self.lock=threading.RLock(); self.running=set(); self.retry={}; self.errors={}; self.generation=0; self.closed=False
    @staticmethod
    def key(puuid, platform):
        if platform not in PLATFORM_ROUTE or not isinstance(puuid,str) or not VALID_PUUID.fullmatch(puuid): return None
        return hashlib.sha256((platform+':'+puuid).encode('ascii')).hexdigest()
    def _safe_directory(self, create=False):
        for path in reversed((self.path, *self.path.parents)):
            try: info=path.lstat()
            except FileNotFoundError:
                if not create: return False
                try: path.mkdir(); info=path.lstat()
                except OSError: return False
            except OSError: return False
            if _is_link(info) or not stat.S_ISDIR(info.st_mode): return False
        return True
    def read(self,key):
        if not key or not self._safe_directory(): return None
        try:
            path=self.path/(key+'.json')
            if path.is_symlink() or path.stat().st_size > 16000: return None
            data=json.loads(path.read_text(encoding='utf-8'))
            if not valid_entries(data.get('entries')): return None
            updated=data.get('updated')
            if type(updated) not in (int,float) or not 0<updated<=self.clock()+300: return None
            return data
        except (OSError,ValueError,TypeError,AttributeError): return None
    def write(self,key,data):
        if not valid_entries(data['entries']): raise ValueError('Dados de classificação inválidos.')
        if not self._safe_directory(create=True): raise OSError('Cache indisponível.')
        fd,name=tempfile.mkstemp(dir=self.path,prefix='.ranked-',suffix='.tmp')
        try:
            with os.fdopen(fd,'w',encoding='utf-8') as stream:
                json.dump(data,stream,allow_nan=False);stream.flush();os.fsync(stream.fileno())
            if not self._safe_directory(): raise OSError('Cache indisponível.')
            os.replace(name,self.path/(key+'.json'))
        finally:
            if os.path.exists(name):os.unlink(name)
    def get(self,profile):
        if not isinstance(profile,dict): return {'state':'no_profile','entries':{}}
        key=self.key(profile.get('puuid'),profile.get('region')); cached=self.read(key); job=profile.get('id')
        with self.lock:
            now=self.clock()
            if (not self.closed and job and job not in self.running and now>=self.retry.get(job,0)
                and self.api.status()['configured'] and (not cached or cached.get('version') != RANKED_CACHE_VERSION
                    or now-cached['updated']>=21600)):
                self.running.add(job)
                threading.Thread(target=self.worker,args=(dict(profile),self.generation),daemon=True,name='ranked-cache').start()
            running=job in self.running; error=self.errors.get(job,''); retry=max(0,int(self.retry.get(job,0)-now+.999))
        configured = bool(self.api.status()['configured'])
        if not configured and not error: error='missing_key'
        state='loading' if running else 'cached' if cached and error else 'ready' if cached else 'error' if error else 'unavailable'
        return {'state':state,'entries':cached['entries'] if cached else {}, 'has_cache':bool(cached),
                'updated_at':datetime.fromtimestamp(cached['updated'],timezone.utc).isoformat() if cached else None,
                'error':error, 'retry_after_seconds':retry}
    def worker(self,profile,generation):
        job=profile['id']
        try:
            puuid=profile.get('puuid'); platform=profile.get('region')
            if not self.key(puuid,platform):
                puuid=self.api.account_by_riot_id(profile['riot_id'],platform)['puuid']
                if not self.resolve(profile,puuid): return
            key=self.key(puuid,platform)
            if not key: raise ValueError('Perfil inválido.')
            entries=self.api.league_entries(puuid,platform)
            if not valid_entries(entries): raise ValueError('Classificação inválida.')
            if not self.closed:self.write(key,{'version':RANKED_CACHE_VERSION,'updated':self.clock(),'entries':entries})
            with self.lock:self.errors.pop(job,None);self.retry.pop(job,None)
        except Exception as error:
            category=error.category if isinstance(error,RiotAPIError) else 'unavailable'
            with self.lock:
                if generation==self.generation or category=='rate_limit':
                    self.errors[job]=category; self.retry[job]=self.clock()+max(300,getattr(error,'retry_after',0) or 0)
        finally:
            with self.lock:self.running.discard(job)
    def credentials_updated(self):
        with self.lock:
            self.generation+=1
            for job,error in list(self.errors.items()):
                if error in ('invalid_key','forbidden'):
                    self.errors.pop(job,None);self.retry.pop(job,None)
    def close(self):
        with self.lock:self.closed=True
