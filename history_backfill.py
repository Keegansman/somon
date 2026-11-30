"""Explicit, resumable history retrieval; no work starts on application launch."""
import threading
import time
from datetime import datetime, timezone

from match_details import identity_key
from riot_api import RiotAPIError

PAGE = 100

class HistoryBackfill:
    def __init__(self, store, api, current, summarize, recent_running, stop, request_delay=1.5, commit=None):
        self.store, self.api, self.current, self.summarize = store, api, current, summarize
        self.recent_running, self.stop = recent_running, stop
        self.lock = threading.RLock()
        self.running = None
        self.pause_event = threading.Event()
        self.request_delay = request_delay
        self.commit = commit or (lambda profile,match_id,summary: self.store.add_official(profile['id'],match_id,summary))

    def status(self, profile):
        key = identity_key(profile)
        if not key: return {'state':'unavailable','error':'missing_identity'}
        row = self.store.backfill_status(profile['id'], key) or {'state':'idle','imported':0}
        with self.lock:
            active = self.running == (profile['id'],key)
        result = dict(row)
        if result.get('state') == 'running' and not active:
            result['state'] = 'interrupted'
        return result

    def start(self, profile):
        key = identity_key(profile)
        if not key: raise ValueError('Perfil sem identidade confirmada.')
        if not self.api.status().get('configured'): raise ValueError('Configure a chave Riot API.')
        token = (profile['id'],key)
        with self.lock:
            if self.running: raise ValueError('Já existe uma recuperação em andamento.')
            state = self.store.backfill_status(*token) or {'state':'idle','imported':0,'anchor':None,'offset':-1}
            if state.get('retry_until',0) > time.time(): raise ValueError('Aguarde o prazo do limite Riot antes de retomar.')
            if state.get('state') == 'complete': return {'state':'complete'}
            state.setdefault('end_time',int(time.time()))
            self.pause_event.clear()
            state.update(state='running',error='',updated_at=datetime.now(timezone.utc).isoformat())
            self.store.save_backfill(*token,state)
            self.running = token
            threading.Thread(target=self._worker,args=(dict(profile),token,state),daemon=True,name='history-backfill').start()
        return {'state':'running'}

    def pause(self, profile):
        token = (profile.get('id'),identity_key(profile))
        with self.lock:
            if self.running != token: raise ValueError('Não há recuperação ativa para este perfil.')
            self.pause_event.set()
        return {'state':'pausing'}

    def _check(self, profile):
        if self.pause_event.is_set(): raise RiotAPIError('paused','Pausado.')
        if self.stop.is_set() or not self.current(profile): raise RiotAPIError('cancelled','Interrompido.')

    def _wait(self, profile):
        while self.recent_running():
            self._check(profile)
            self.pause_event.wait(.5)
        self._check(profile)

    def _worker(self, profile, token, state):
        try:
            while True:
                self._wait(profile)
                anchor = state.get('anchor')
                offset = max(0, int(state.get('offset',-1)) - PAGE) if anchor else 0
                found = not anchor
                while True:
                    self._wait(profile)
                    ids = self.api.match_ids(profile['puuid'],profile['region'],start=offset,count=PAGE,cancel=self.stop,end_time=state['end_time'])
                    self._check(profile)
                    if not found:
                        if anchor in ids:
                            position=ids.index(anchor)+1
                            found=True
                        elif len(ids)<PAGE:
                            raise RiotAPIError('anchor_missing','Ponto de retomada indisponível.')
                        else:
                            offset+=len(ids)
                            continue
                    else: position=0
                    known = self.store.official_known_ids(profile['id'],ids[position:])
                    for index in range(position,len(ids)):
                        match_id=ids[index]
                        self._wait(profile)
                        if match_id not in known:
                            detail=self.api.match(match_id,profile['region'],self.stop)
                            summary=self.summarize(detail,profile['puuid'],profile['id'])
                            self._check(profile)
                            if self.commit(profile,match_id,summary): state['imported']+=1
                            known.add(match_id)
                            if self.pause_event.wait(self.request_delay): self._check(profile)
                        state['anchor'],state['offset']=match_id,offset+index
                    state['updated_at']=datetime.now(timezone.utc).isoformat()
                    self.store.save_backfill(*token,state)
                    if len(ids)<PAGE:
                        state['state']='complete'
                        return
                    if position == len(ids):
                        offset+=len(ids)
                        continue
                    break
        except RiotAPIError as exc:
            state['state'] = 'paused' if exc.category == 'paused' else 'interrupted'
            state['error'] = '' if exc.category == 'paused' else exc.category
            if exc.category == 'rate_limit': state['retry_until'] = time.time() + max(1,exc.retry_after or 1)
        except Exception:
            state['state']='interrupted';state['error']='unavailable'
        finally:
            state['updated_at']=datetime.now(timezone.utc).isoformat()
            try: self.store.save_backfill(*token,state)
            finally:
                with self.lock: self.running=None
