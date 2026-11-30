"""Exact ally/friend matching in RAM. No hidden identity or opponent lookup."""
import copy
from datetime import datetime, timezone
import re
import threading
import time

from league_client import LeagueClient
from player_profiles import _roster, _hidden

OBSERVATION_TTL = 5.0
RESULT_TTL = 20.0


class FriendHighlights:
    def __init__(self, client=None, clock=None, interval=15.0):
        self.client = client if client is not None else LeagueClient()
        self.clock = clock or time.monotonic
        self.interval = interval
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.thread = None
        self.generation = 0
        self.key = None
        self.rows = ()
        self.identities = {}
        self.observed = None
        self.updated = None
        self.updated_at = None
        self.players = []
        self.next_poll = 0.0
        self.busy = False

    def _clear_locked(self):
        self.generation += 1
        self.key, self.rows, self.identities = None, (), {}
        self.observed = self.updated = self.updated_at = None
        self.players = []
        self.next_poll = 0.0

    def clear(self):
        with self.lock:
            self._clear_locked()

    def observe(self, raw, snapshot, session_id):
        roster = _roster(raw) if isinstance(snapshot, dict) and session_id else None
        with self.lock:
            if self.stop.is_set():
                return
            if roster is None:
                self._clear_locked()
                return
            if self.observed is not None and not self._valid_locked(self.generation):
                self._clear_locked()
            key = (session_id, roster)
            if key != self.key:
                self._clear_locked()
                self.key = key
                self.rows = tuple(row for row in roster if row[1] == 'ally' and not row[3])
            self.observed = self.clock()

    def _valid_locked(self, generation):
        return (not self.stop.is_set() and generation == self.generation and self.key is not None
                and self.observed is not None and 0 <= self.clock() - self.observed < OBSERVATION_TTL)

    def _valid(self, generation):
        with self.lock:
            return self._valid_locked(generation)

    def status(self, allowed=True):
        with self.lock:
            if not allowed or (self.observed is not None and not self._valid_locked(self.generation)):
                self._clear_locked()
            fresh = (self._valid_locked(self.generation) and self.updated is not None
                     and 0 <= self.clock() - self.updated < RESULT_TTL)
            return {'available': fresh, 'fresh': fresh, 'state': 'ready' if fresh else 'waiting',
                    'message': ('Amigos confirmados no cliente local.' if fresh and self.players else
                                'Nenhum aliado confirmado como amigo nesta leitura.' if fresh else
                                'Aguardando confirmação de amigos no cliente local.'),
                    'updated_at': self.updated_at if fresh else None,
                    'players': copy.deepcopy(self.players) if fresh else []}

    def step(self):
        with self.lock:
            if not self._valid_locked(self.generation) or self.busy or self.clock() < self.next_poll:
                return False
            self.busy = True
            generation, rows, identities = self.generation, self.rows, dict(self.identities)
            self.next_poll = self.clock() + self.interval
        result = None
        try:
            if self.client.player_phase() != 'InProgress' or not self._valid(generation):
                raise ValueError('phase')
            friends = self.client.friend_puuids()
            if not isinstance(friends, frozenset) or any(not isinstance(p, str) or not re.fullmatch(r'[A-Za-z0-9_-]{20,128}', p) for p in friends):
                raise ValueError('friend identities')
            matched = []
            for identity, team, champion, own, champion_id in rows:
                if identity is None:
                    continue
                if not self._valid(generation):
                    raise ValueError('context')
                if identity not in identities:
                    dto = self.client.lookup_summoner('#'.join(identity))
                    if (not isinstance(dto, dict) or dto.get('gameName') != identity[0]
                            or dto.get('tagLine') != identity[1] or _hidden(dto)
                            or not isinstance(dto.get('puuid'), str)
                            or not re.fullmatch(r'[A-Za-z0-9_-]{20,128}', dto['puuid'])):
                        continue
                    identities[identity] = dto['puuid']
                if identities[identity] in friends:
                    # The public row can only identify a unique current ally.
                    if sum(row[2] == champion for row in rows) != 1:
                        continue
                    matched.append({'team': 'ally', 'champion': champion, 'champion_id': champion_id,
                                    'self': False, 'friend': True})
            if self.client.player_phase() != 'InProgress':
                raise ValueError('phase')
            result = matched
        except Exception:
            result = None
        finally:
            with self.lock:
                self.busy = False
                if self._valid_locked(generation):
                    if result is None:
                        self.players = []
                        self.updated = self.updated_at = None
                        self.next_poll = self.clock() + 5.0
                    else:
                        self.identities = identities
                        self.players = result
                        self.updated = self.clock()
                        self.updated_at = datetime.now(timezone.utc).isoformat()
        return True

    def _run(self):
        while not self.stop.is_set():
            self.step()
            self.stop.wait(.25)

    def start(self):
        with self.lock:
            if self.thread is not None or self.stop.is_set():
                return
            self.thread = threading.Thread(target=self._run, name='setup-friend-highlights', daemon=True)
            self.thread.start()

    def close(self):
        self.stop.set()
        self.clear()
        if self.thread is not None and self.thread is not threading.current_thread():
            self.thread.join(timeout=1.0)
