"""Sincronização de página única, exclusivamente pelo cliente local."""
import copy
import threading
from local_history import parse_page


class LcuHistorySync:
    def __init__(self, client, resolve_profile, commit, catalog, enabled, stop, interval=30, allow_in_game=None, capture_details=None):
        self.client, self.resolve_profile, self.commit, self.catalog = client, resolve_profile, commit, catalog
        self.enabled, self.stop, self.interval = enabled, stop, interval
        self.allow_in_game = allow_in_game or (lambda: False)
        self.capture_details = capture_details
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.cursor = 0
        self.identity = None
        self.scan_ids = set()
        self.scan_valid = True
        self.thread = None
        self._status = {'state':'waiting', 'message':'Aguardando cliente do LoL.', 'imported':0,
                        'pages':0, 'examined':0, 'complete':False, 'profile_id':None}

    def status(self):
        with self.lock: return copy.deepcopy(self._status)

    def _set(self, state, message, added=0):
        with self.lock:
            if state in ('syncing', 'limited'): self._status['complete'] = False
            self._status.update(state=state, message=message, imported=self._status['imported']+added)

    def step(self):
        try:
            if not self.enabled() or self.stop.is_set():
                self._set('paused', 'Sincronização local pausada no modo atual.')
                return False
            if not self._phase_allowed(self.client.player_phase()):
                self._set('paused', 'Sincronização local aguardando o fim da seleção ou partida.')
                return False
            account = self.client.current_account()
            puuid = account.get('puuid') if isinstance(account, dict) else None
            region = self.client.current_region()
            if not isinstance(puuid, str) or not region:
                self._set('waiting', 'Conta ou região ainda não confirmada pelo cliente.')
                return False
            verify = self.client.current_account()
            if not isinstance(verify, dict) or verify.get('puuid') != puuid or self.client.current_region() != region:
                self._set('waiting', 'A conta mudou durante a identificação.')
                return False
            profile = self.resolve_profile(account, region)
            if not profile:
                self._set('waiting', 'Conta não vinculada com segurança. Confira o perfil em Meu Perfil Riot.')
                return False
            identity = (profile['id'], puuid, region)
            if identity != self.identity:
                self.identity, self.cursor = identity, 0
                self.scan_ids.clear(); self.scan_valid = True
                with self.lock:
                    self._status.update(profile_id=profile['id'], pages=0, examined=0, imported=0, complete=False)
            payload = self.client.match_history_page(puuid, self.cursor)
            games = payload.get('games', {}).get('games') if isinstance(payload, dict) and isinstance(payload.get('games'), dict) else None
            if not isinstance(games, list) or len(games) > 20: raise ValueError('Página inválida')
            rows = parse_page(payload, puuid, profile['id'], region, self.catalog())
            if games and len(rows) == 0: raise ValueError('Nenhuma partida identificada com segurança')
            ids = [game.get('gameId') for game in games if isinstance(game, dict) and type(game.get('gameId')) is int and game['gameId'] > 0]
            repeated = bool(self.cursor and ids and set(ids).issubset(self.scan_ids))
            if not self._phase_allowed(self.client.player_phase()):
                self._set('paused', 'Sincronização local pausada durante seleção ou partida.')
                return False
            current = self.client.current_account()
            if not isinstance(current, dict) or current.get('puuid') != puuid or self.client.current_region() != region:
                self.identity, self.cursor = None, 0
                self._set('waiting', 'A conta mudou durante a leitura; aguardando nova consulta.')
                return False
            added = self.commit(profile, rows)
            if added is None:
                self.identity, self.cursor = None, 0
                return False
            if self.capture_details is not None and self.client.player_phase() in ('None','Lobby','EndOfGame'):
                self.capture_details(profile, games, puuid, region)
            self.scan_valid = self.scan_valid and len(ids) == len(games) and len(set(ids)) == len(ids) and len(rows) == len(games)
            self.scan_ids.update(ids)
            with self.lock:
                self._status['pages'] += 1
                self._status['examined'] += len(games)
            if repeated:
                self.cursor = 0
                self._set('limited', 'O cliente repetiu uma página; não foi possível confirmar o fim do histórico.', added)
            elif len(games) < 20:
                complete = self.scan_valid
                self.cursor = 0
                with self.lock: self._status['complete'] = complete
                self._set('complete' if complete else 'limited',
                          'Fim da lista disponível nesta leitura; o cliente pode não fornecer partidas mais antigas.' if complete else
                          'Algumas partidas não puderam ser identificadas; fim do histórico não confirmado.', added)
            elif self.cursor >= 10000:
                self.cursor = 0
                self._set('limited', 'Limite local de páginas atingido; histórico mais antigo não confirmado.', added)
            else:
                self.cursor += 20
                self._set('syncing', 'Página local processada; a próxima será consultada no próximo ciclo.', added)
            if self.cursor == 0:
                self.scan_ids.clear(); self.scan_valid = True
            return True
        except Exception:
            self.identity, self.cursor = None, 0
            self._set('waiting', 'Cliente ou histórico indisponível; dados locais preservados.')
            return False

    def start(self):
        if self.thread is None:
            self.thread = threading.Thread(target=self._run, name='lcu-history', daemon=True)
            self.thread.start()

    def _phase_allowed(self, phase):
        return phase in ('None', 'Lobby', 'EndOfGame') or (phase == 'InProgress' and self.allow_in_game())

    def _run(self):
        while not self.stop.is_set():
            self.wake.clear()
            self.step()
            # Keep stop responsive while allowing a first-access refresh to
            # wake this same worker, without concurrent history scans.
            for _ in range(max(1, int(self.interval * 4))):
                if self.stop.wait(.25) or self.wake.is_set(): break

    def request_refresh(self):
        self.wake.set()
