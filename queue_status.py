"""Estado público da fila/grupo, somente em RAM e com worker independente.

status nunca lê o cliente. Respostas vencidas, desativadas ou anteriores a
clear/close não podem recuperar o grupo de uma leitura anterior.
"""
from __future__ import annotations

import copy
from datetime import datetime, timezone
import math
import re
import threading
import time

from league_client import LeagueClient
from scouting import public_slot


TTL_SECONDS = 6.0
MAX_RETRY_SECONDS = 30.0
_PHASES = {'None', 'Lobby', 'Matchmaking', 'ReadyCheck', 'ChampSelect', 'GameStart',
           'InProgress', 'Reconnect', 'WaitingForStats', 'PreEndOfGame', 'EndOfGame',
           'TerminatedInError', 'CheckedIntoTournament'}
_PARTY_PHASES = {'Lobby', 'Matchmaking', 'ReadyCheck', 'ChampSelect'}
_SEARCH_STATES = {'searching', 'found', 'idle', 'canceled', 'error', 'unknown'}
_QUEUES = {420: ('ranked_solo_duo', 'Ranqueada Solo/Duo'),
           440: ('ranked_flex', 'Ranqueada Flex')}
_PENDING = 'Aguardando leitura atual do cliente.'
_DISABLED = 'Fila e grupo disponíveis somente no modo Jogo real.'
_FAILURE = 'Não foi possível confirmar a fila no cliente agora.'
_STALE = 'Informação da fila desatualizada; aguardando nova leitura.'
_CLOSED = 'Leitura da fila encerrada.'


def _empty(message):
    return {'available': False, 'phase': None, 'queue_id': None, 'queue_type': 'unknown',
            'queue_label': 'Fila não confirmada', 'ranked_confirmed': False,
            'search_state': 'unknown', 'elapsed_seconds': None, 'party_size': None,
            'party_status': 'unknown', 'message': message, 'fresh': False,
            'observed_at': None, 'age_seconds': None}


def _public(value):
    """Whitelist de campos públicos; sem PUUID, respostas LCU ou identidades ocultas."""
    if (not isinstance(value, dict) or value.get('available') is not True
            or value.get('phase') not in _PHASES
            or value.get('phase') == 'TerminatedInError'
            or value.get('search_state') not in _SEARCH_STATES
            or value.get('search_state') == 'error'):
        return None
    phase, state = value['phase'], value['search_state']
    identifier, kind = value.get('queue_id'), value.get('queue_type')
    if identifier is None and kind == 'unknown' and value.get('ranked_confirmed') is False:
        label, ranked = 'Fila não confirmada', False
    elif type(identifier) is int and 1 <= identifier <= 100_000:
        if identifier in _QUEUES:
            expected_kind, label = _QUEUES[identifier]
            if kind != expected_kind or value.get('ranked_confirmed') is not True:
                return None
            ranked = True
        elif kind == 'other' and value.get('ranked_confirmed') is False:
            label, ranked = 'Outra fila', False
        else:
            return None
    else:
        return None
    party = value.get('party_size')
    if phase not in _PARTY_PHASES or type(party) is not int or not 1 <= party <= 5:
        party = None
    party_state = 'unknown' if party is None else 'solo' if party == 1 else 'duo' if party == 2 else 'group'
    elapsed = value.get('elapsed_seconds')
    if (phase != 'Matchmaking' or state != 'searching' or type(elapsed) not in (int, float)
            or not math.isfinite(elapsed) or elapsed < 0):
        elapsed = None
    if phase not in _PARTY_PHASES:
        state = 'unknown'
    result = {'available': True, 'phase': phase, 'queue_id': identifier, 'queue_type': kind,
            'queue_label': label, 'ranked_confirmed': ranked, 'search_state': state,
            'elapsed_seconds': elapsed, 'party_size': party, 'party_status': party_state,
            'message': 'Fila informada pelo cliente.' if identifier is not None else 'Cliente ainda não confirmou a fila.'}
    draft = value.get('draft')
    version = value.get('game_version')
    if phase == 'ChampSelect' and isinstance(version, str) and re.fullmatch(r'\d{1,3}\.\d{1,3}(?:\.\d{1,6}){0,2}', version):
        result['game_version'] = version
    if phase == 'ChampSelect' and isinstance(draft, dict):
        clean = {}
        for side in ('allies', 'enemies'):
            slots = draft.get(side)
            if not isinstance(slots, list) or len(slots) != 5:
                break
            clean[side] = [public_slot(slot,allies=side == 'allies') for slot in slots]
        if len(clean) == 2 and sum(s['self'] for s in clean['allies']) == 1:
            if draft.get('mode') == 'ARAM' and draft.get('aram_variant') in ('NORMAL', 'CAOS'):
                clean.update(mode='ARAM', aram_variant=draft['aram_variant'])
                bench = draft.get('bench')
                if isinstance(bench, list) and len(bench) <= 10:
                    clean['bench'] = [value for value in bench if type(value) is int and 0 < value <= 10000]
            bans = draft.get('bans')
            if isinstance(bans,list):
                clean['bans'] = sorted({i for i in bans[:20] if type(i) is int and 0<i<=100000})
            result['draft'] = clean
    scout = value.get('scouting')
    if phase in {'GameStart','InProgress','Reconnect'} and isinstance(scout,dict):
        allies,enemies = scout.get('allies'),scout.get('enemies')
        if isinstance(allies,list) and isinstance(enemies,list) and len(allies)==len(enemies)==5:
            teams = {side:[public_slot(slot,scouting=True) for slot in slots]
                     for side,slots in (('allies',allies),('enemies',enemies))}
            perspective = scout.get('perspective_confirmed') is True and sum(s['self'] for s in teams['allies'])==1 and not any(s['self'] for s in teams['enemies'])
            if not perspective:
                for slots in teams.values():
                    for slot in slots:
                        slot['self'] = False
            game_id = scout.get('game_id')
            result['scouting'] = {**teams,'perspective_confirmed':perspective,
                                  'game_id':game_id if type(game_id) is int and 0<game_id<2**64 else None}
    return result


class QueueStatus:
    def __init__(self, client=None, enabled=None, clock=None, interval=2.0):
        if type(interval) not in (int, float) or not math.isfinite(interval) or not .1 <= interval <= 30:
            raise ValueError('Intervalo de leitura da fila inválido.')
        if enabled is not None and type(enabled) is not bool and not callable(enabled):
            raise ValueError('Ativação da leitura da fila inválida.')
        self.client = client if client is not None else LeagueClient()
        self._enabled = enabled if callable(enabled) else lambda: True if enabled is None else enabled
        self._clock = clock or time.monotonic
        self._interval = float(interval)
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self._closed = False
        self._generation = 0
        self._inflight = False
        self._next_start = 0.0
        self._failures = 0
        self._snapshot = None
        self._observed = None
        self._observed_at = None
        self._reason = _PENDING

    def _allowed(self):
        # The application callback must never execute while holding our lock.
        try:
            return self._enabled() is True
        except Exception:
            return False

    def _clear_locked(self, message, invalidate=False):
        self._snapshot, self._observed, self._observed_at = None, None, None
        self._reason = message
        if invalidate:
            self._generation += 1

    def clear(self):
        """A mode-change barrier; no I/O and no older request can repopulate it."""
        with self._lock:
            self._clear_locked(_CLOSED if self._closed else _PENDING, invalidate=True)
            self._next_start, self._failures = 0.0, 0

    def status(self):
        allowed = self._allowed()
        now = self._clock()
        with self._lock:
            if self._closed:
                return _empty(_CLOSED)
            if not allowed:
                self._clear_locked(_DISABLED, invalidate=True)
            elif self._observed is not None and (now < self._observed or now - self._observed >= TTL_SECONDS):
                self._clear_locked(_STALE)
            if self._snapshot is None:
                return _empty(self._reason)
            result = copy.deepcopy(self._snapshot)
            result.update(fresh=True, observed_at=self._observed_at, age_seconds=round(now - self._observed, 3))
            return result

    def step(self):
        """At most one request; also used by deterministic tests without a thread."""
        allowed = self._allowed()
        now = self._clock()
        with self._lock:
            if self._closed:
                return False
            if not allowed:
                self._clear_locked(_DISABLED, invalidate=True)
                self._next_start = now + self._interval
                return False
            if self._inflight or now < self._next_start:
                return False
            self._inflight = True
            generation = self._generation
            self._next_start = now + self._interval
        # Recheck after reserving the request: a mode-change callback/clear may
        # have run between the first enabled check and that reservation.
        allowed = self._allowed()
        with self._lock:
            if self._closed or not allowed or generation != self._generation:
                self._inflight = False
                if not self._closed and not allowed:
                    self._clear_locked(_DISABLED, invalidate=True)
                return False
        try:
            snapshot = _public(self.client.queue_state())
        except Exception:
            # API bodies, paths, account identities and credentials never leak.
            snapshot = None
        allowed = self._allowed()
        finished = self._clock()
        observed_at = datetime.now(timezone.utc).isoformat()
        with self._lock:
            self._inflight = False
            if self._closed:
                return False
            if not allowed:
                self._clear_locked(_DISABLED, invalidate=True)
                return False
            if generation != self._generation:
                return False
            if snapshot is None:
                self._clear_locked(_FAILURE)
                self._failures = min(self._failures + 1, 10)
                delay = min(MAX_RETRY_SECONDS, self._interval * 2 ** (self._failures - 1))
                self._next_start = finished + delay
            else:
                self._snapshot, self._observed, self._observed_at = snapshot, finished, observed_at
                self._reason, self._failures = _PENDING, 0
                self._next_start = finished + (max(self._interval, 4.0) if snapshot['phase'] in {'InProgress', 'GameStart', 'Reconnect'} else self._interval)
            return True

    def _run(self):
        while not self._stop.is_set():
            self.step()
            self._stop.wait(min(self._interval, .25))

    def start(self):
        with self._lock:
            if self._closed or self._thread is not None:
                return
            self._thread = threading.Thread(target=self._run, name='SetupCoachQueueStatus', daemon=True)
            thread = self._thread
        thread.start()

    def close(self):
        with self._lock:
            self._closed = True
            self._clear_locked(_CLOSED, invalidate=True)
            self._stop.set()
            thread = self._thread
        if thread is not None and thread is not threading.current_thread() and thread.is_alive():
            thread.join(timeout=1.0)
