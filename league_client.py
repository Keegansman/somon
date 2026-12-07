"""Integração LCU local: leituras próprias e gravações apenas por ação explícita.

O esquema foi conferido no /help?format=Full do cliente instalado. A LCU
não tem contrato público estável; falhas não desativam a validação TLS.
"""

import base64
import copy
import http.client
import json
import math
import os
from pathlib import Path
import re
import ssl
import subprocess
import threading
import time
import unicodedata
import uuid
import zlib
from urllib.parse import quote

from scouting import summarize as scout_summary, label as scout_label


BASE = Path(__file__).resolve().parent
MAX_RESPONSE = 3_000_000
ROLES = {'TOP', 'JUNGLE', 'MID', 'ADC', 'SUPPORT', 'AUTO'}
_READ_PATHS = {
    '/lol-gameflow/v1/gameflow-phase', '/lol-gameflow/v1/session', '/lol-champ-select/v1/session',
    '/lol-lobby/v2/lobby', '/lol-matchmaking/v1/search',
    '/lol-patch/v1/game-version', '/lol-game-data/assets/v1/champion-summary.json',
    '/lol-game-data/assets/v1/items.json',
    '/lol-perks/v1/styles', '/lol-perks/v1/perks', '/lol-perks/v1/pages',
    '/lol-perks/v1/inventory', '/lol-summoner/v1/current-summoner',
    '/riotclient/region-locale',
    '/lol-perks/v1/recommended-champion-positions',
    '/lol-chat/v1/friends',
}
_ITEMSETS_PATH = re.compile(r'/lol-item-sets/v1/item-sets/[1-9][0-9]{0,19}/sets\Z')
_RUNE_PAGE_PATH = re.compile(r'/lol-perks/v1/pages/[1-9][0-9]{0,9}\Z')
_CURRENT_RUNE_PAGE_PATH = '/lol-perks/v1/currentpage'
_RECOMMENDED_PAGE_PATH = re.compile(r'/lol-perks/v1/recommended-pages/champion/[1-9][0-9]{0,6}/position/(?:TOP|JUNGLE|MIDDLE|BOTTOM|UTILITY)/map/11\Z')
_PLAYER_LOOKUP_PATH = re.compile(r'/lol-summoner/v1/summoners\?name=(?:[A-Za-z0-9_.~-]|%[0-9A-F]{2}){1,768}\Z')
_PLAYER_PROFILE_PATH = re.compile(r'/lol-summoner/v2/summoners/puuid/[A-Za-z0-9_-]{20,128}\Z')
_PLAYER_RANK_PATH = re.compile(r'/lol-ranked/v1/ranked-stats/[A-Za-z0-9_-]{20,128}\Z')
_GAME_HISTORY_PATH = re.compile(r'/lol-match-history/v1/games/[1-9][0-9]{0,18}\Z')
_PLAYER_HISTORY_PATH = re.compile(r'/lol-match-history/v1/products/lol/[A-Za-z0-9_-]{20,128}/matches\?begIndex=(0|[1-9][0-9]{0,4})&endIndex=(0|[1-9][0-9]{0,4})\Z')

def _history_path_allowed(path):
    match = _PLAYER_HISTORY_PATH.fullmatch(path)
    if not match: return False
    start, end = map(int, match.groups())
    return 0 <= start <= end <= 10019 and end - start < 20
_PERK_ASSET_PATH = re.compile(r'/lol-game-data/assets/v1/perk-images/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.png\Z')
_ITEM_ASSET_PATH = re.compile(r'/lol-game-data/assets/ASSETS/Items/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*\.png\Z')
MAX_ICON = 1_000_000
_QUEUE_PHASES = {'None', 'Lobby', 'Matchmaking', 'ReadyCheck', 'ChampSelect', 'GameStart',
                 'InProgress', 'Reconnect', 'WaitingForStats', 'PreEndOfGame', 'EndOfGame',
                 'TerminatedInError', 'CheckedIntoTournament'}
_PARTY_PHASES = {'Lobby', 'Matchmaking', 'ReadyCheck', 'ChampSelect'}
_RANKED_QUEUES = {420: ('ranked_solo_duo', 'Ranqueada Solo/Duo'),
                  440: ('ranked_flex', 'Ranqueada Flex')}


def _queue_id(value):
    return value if _positive(value, 100_000) else None


def _lobby_party_size(lobby):
    """Confirma o grupo do lobby, nunca o time da seleção ou uma amizade."""
    if not isinstance(lobby, dict):
        return None
    local, members = lobby.get('localMember'), lobby.get('members')
    config = lobby.get('gameConfig')
    if (not isinstance(config, dict) or config.get('isCustom') is not False
            or not isinstance(local, dict) or not isinstance(members, list) or not 1 <= len(members) <= 5
            or local.get('isBot') is not False or local.get('isSpectator') is not False
            or not _positive(local.get('summonerId'), 2**64 - 1)):
        return None
    identifiers, public_ids = [], []
    for member in members:
        if (not isinstance(member, dict) or member.get('isBot') is not False
                or member.get('isSpectator') is not False
                or not _positive(member.get('summonerId'), 2**64 - 1)):
            return None
        identifiers.append(member['summonerId'])
        if 'puuid' in member:
            if not isinstance(member['puuid'], str) or not 20 <= len(member['puuid']) <= 128:
                return None
            public_ids.append(member['puuid'])
    if len(set(identifiers)) != len(identifiers) or identifiers.count(local['summonerId']) != 1:
        return None
    if len(set(public_ids)) != len(public_ids):
        return None
    own = members[identifiers.index(local['summonerId'])]
    # Se a segunda identidade vier nos dois objetos, ela também precisa conferir.
    if ('puuid' in local or 'puuid' in own) and (not isinstance(local.get('puuid'), str)
            or not 20 <= len(local['puuid']) <= 128 or local['puuid'] != own.get('puuid')):
        return None
    return len(members)


def _png_valid(raw):
    if (not isinstance(raw, bytes) or not 45 <= len(raw) <= MAX_ICON
            or raw[:8] != b'\x89PNG\r\n\x1a\n' or raw[8:16] != b'\x00\x00\x00\rIHDR'
            or not 0 < int.from_bytes(raw[16:20], 'big') <= 2048
            or not 0 < int.from_bytes(raw[20:24], 'big') <= 2048):
        return False
    position, chunks, has_image = 8, 0, False
    while position + 12 <= len(raw) and chunks < 128:
        size = int.from_bytes(raw[position:position + 4], 'big')
        kind = raw[position + 4:position + 8]
        end = position + 12 + size
        if (end > len(raw) or not re.fullmatch(b'[A-Za-z]{4}', kind)
                or zlib.crc32(raw[position + 4:end - 4]) != int.from_bytes(raw[end - 4:end], 'big')):
            return False
        if kind == b'IDAT':
            has_image = True
        if kind == b'IEND':
            return size == 0 and end == len(raw) and has_image
        chunks += 1
        position = end
    return False


class LeagueClientError(Exception):
    """Mensagem pública sem corpo da resposta, caminho privado ou credenciais."""


def _role(value):
    if not isinstance(value, str):
        return 'AUTO'
    value = value.strip().upper()
    return {'MIDDLE': 'MID', 'BOTTOM': 'ADC', 'BOT': 'ADC', 'UTILITY': 'SUPPORT'}.get(
        value, value if value in ROLES else 'AUTO')


def _positive(value, maximum=2_147_483_647):
    return type(value) is int and 0 < value <= maximum


def _item_icon_paths(values):
    """Only current public item IDs with a PNG inside the installed items tree."""
    if not isinstance(values, list) or not 1 <= len(values) <= 4000:
        return {}
    result, seen = {}, set()
    for value in values:
        if not isinstance(value, dict) or not _positive(value.get('id')):
            continue
        item_id, path = value['id'], value.get('iconPath')
        if item_id in seen:
            return {}  # Conflicting IDs cannot authorize either asset.
        seen.add(item_id)
        if isinstance(path, str) and len(path) <= 300 and _ITEM_ASSET_PATH.fullmatch(path):
            result[item_id] = path
    return result


def _label(value, fallback, limit=64):
    if not isinstance(value, str):
        return fallback
    value = ''.join(char for char in value if not unicodedata.category(char).startswith('C'))
    value = re.sub(r'<[^>]*>', '', value)
    value = ' '.join(value.split())[:limit]
    return value or fallback


def _discover_lockfiles(*, check_process=True):
    """Paths de instalação; nunca lê CommandLine, memória ou captura de tela."""
    candidates = []
    drive = os.environ.get('SystemDrive', 'C:')
    candidates.append(Path(drive + '/Riot Games/League of Legends/lockfile'))
    program_data = Path(os.environ.get('PROGRAMDATA', drive + '/ProgramData'))
    try:
        installs_path = program_data / 'Riot Games/RiotClientInstalls.json'
        with installs_path.open('rb') as stream:
            raw = stream.read(65_537)
        installs = json.loads(raw) if len(raw) <= 65_536 else {}
        associated = installs.get('associated_client', {}) if isinstance(installs, dict) else {}
        if isinstance(associated, dict):
            for location in list(associated)[:32]:
                if isinstance(location, str):
                    install = Path(location)
                    if install.name.lower() in {'leagueclient.exe', 'leagueclientux.exe'}:
                        candidates.append(install.parent / 'lockfile')
                    elif install.name.lower() == 'league of legends':
                        candidates.append(install / 'lockfile')
    except (OSError, ValueError, RecursionError):
        pass
    # O caminho conhecido evita iniciar PowerShell em cada leitura do cliente.
    existing = [path for path in candidates if path.is_file()]
    if existing:
        return list(dict.fromkeys(existing))
    # ExecutablePath contém somente o caminho do executável; CommandLine pode conter segredos.
    if check_process and os.name == 'nt':
        try:
            result = subprocess.run(
                ['powershell.exe', '-NoLogo', '-NoProfile', '-NonInteractive', '-Command',
                 "Get-CimInstance Win32_Process -Filter \"Name='LeagueClient.exe'\" | Select-Object -ExpandProperty ExecutablePath"],
                capture_output=True, text=True, timeout=3, creationflags=subprocess.CREATE_NO_WINDOW,
                check=False)
            for location in result.stdout.splitlines()[:8]:
                if location.strip() and Path(location.strip()).name.lower() == 'leagueclient.exe':
                    candidates.append(Path(location.strip()).parent / 'lockfile')
        except (OSError, subprocess.SubprocessError, UnicodeError):
            pass
    return list(dict.fromkeys(candidates))


class LeagueClient:
    def __init__(self, certificate=None, discovery=None, backup=None, before_write=None):
        self._tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        self._tls.minimum_version = ssl.TLSVersion.TLSv1_2
        try:
            self._tls.load_verify_locations(cafile=str(certificate or BASE / 'certs/riotgames.pem'))
        except (OSError, ssl.SSLError) as exc:
            raise LeagueClientError('Não foi possível carregar o certificado local da Riot.') from None
        self._discovery = discovery or _discover_lockfiles
        self._backup = backup
        self._before_write = before_write
        self._write_lock = threading.Lock()
        self._asset_paths = set()
        self._item_asset_paths = set()
        self._queue_version = None
        self._queue_version_at = 0.0
        self._draft_stats_cache = {}
        self._draft_stats_lock = threading.Lock()
        self._scout_slots = threading.BoundedSemaphore(3)
        self._local_scout_puuid = None
        self._local_draft_identity = (None, None)
        self._scout_identity_loading = False
        self._scout_identity_at = 0.0

    def _credentials(self, discovery=None):
        try:
            paths = (discovery or self._discovery)()
            if isinstance(paths, (str, os.PathLike)):
                paths = [paths]
            for candidate in list(paths)[:40]:
                try:
                    with Path(candidate).open('rb') as stream:
                        raw = stream.read(4097)
                    if len(raw) > 4096:
                        continue
                    parts = raw.decode('utf-8').strip().split(':')
                    if (len(parts) != 5 or parts[0] != 'LeagueClient' or parts[4] != 'https'
                            or not parts[1].isdigit() or int(parts[1]) <= 0
                            or not parts[2].isdigit() or not 1 <= int(parts[2]) <= 65535
                            or not 1 <= len(parts[3]) <= 256
                            or any(not 33 <= ord(char) <= 126 for char in parts[3])):
                        continue
                    token = base64.b64encode(('riot:' + parts[3]).encode('ascii')).decode('ascii')
                    return int(parts[2]), 'Basic ' + token
                except (OSError, ValueError, UnicodeError):
                    continue
        except (OSError, ValueError, TypeError):
            pass
        raise LeagueClientError('Cliente do LoL indisponível. Abra o cliente para continuar.')

    def _request(self, method, path, payload=None, *, discovery=None):
        allowed = ((method == 'GET' and (path in _READ_PATHS or _ITEMSETS_PATH.fullmatch(path)
                                         or _RECOMMENDED_PAGE_PATH.fullmatch(path)
                                         or _PLAYER_LOOKUP_PATH.fullmatch(path)
                                         or _PLAYER_RANK_PATH.fullmatch(path) or _PLAYER_PROFILE_PATH.fullmatch(path)
                                         or _history_path_allowed(path) or _GAME_HISTORY_PATH.fullmatch(path)))
                   or (method == 'PUT' and (_ITEMSETS_PATH.fullmatch(path) or _RUNE_PAGE_PATH.fullmatch(path)
                                            or (path == _CURRENT_RUNE_PAGE_PATH and _positive(payload)))))
        if not allowed:
            raise LeagueClientError('Operação local não permitida.')
        port, authorization = self._credentials(discovery) if discovery else self._credentials()
        connection = http.client.HTTPSConnection('127.0.0.1', port, context=self._tls, timeout=2)
        try:
            headers = {'Authorization': authorization, 'Accept': 'application/json'}
            body = None
            if payload is not None:
                body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode('utf-8')
                if len(body) > MAX_RESPONSE:
                    raise LeagueClientError('Os dados para o cliente excedem o limite permitido.')
                headers['Content-Type'] = 'application/json'
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            raw = response.read(MAX_RESPONSE + 1)
            if not 200 <= response.status < 300:
                if response.status in (401, 403):
                    raise LeagueClientError('A conexão com o cliente expirou. Tente novamente.')
                if method != 'GET':
                    raise LeagueClientError('O cliente não confirmou a alteração. Confira o cliente antes de tentar novamente.')
                raise LeagueClientError('Este recurso do cliente não está disponível agora.')
            if len(raw) > MAX_RESPONSE:
                raise LeagueClientError('A resposta do cliente excede o limite permitido.')
            value = json.loads(raw) if raw.strip() else None
            if method == 'GET' and path in {'/lol-perks/v1/styles', '/lol-perks/v1/perks'}:
                self._register_asset_paths(value)
            elif method == 'GET' and path == '/lol-game-data/assets/v1/items.json':
                self._register_item_asset_paths(value)
            return value
        except ssl.SSLCertVerificationError:
            raise LeagueClientError('Não foi possível validar o certificado local do cliente LoL.') from None
        except (OSError, ValueError, RecursionError, http.client.HTTPException):
            message = ('Não foi possível ler o cliente LoL agora.' if method == 'GET' else
                       'O cliente não confirmou a alteração. Confira o cliente antes de tentar novamente.')
            raise LeagueClientError(message) from None
        finally:
            connection.close()

    def scouting_inputs(self, puuid, *, wait=False):
        """Dados em RAM por 10 minutos. Só o worker de perfis pode aguardar."""
        if not isinstance(puuid,str) or not re.fullmatch(r'[A-Za-z0-9_-]{20,128}',puuid):
            return None
        now = time.monotonic()
        with self._draft_stats_lock:
            entry = self._draft_stats_cache.get(puuid)
            if entry is None and sum(v['loading'] for v in self._draft_stats_cache.values()) >= 50:
                return None
            if entry is None or (not entry['loading'] and now-entry['time'] >= 600):
                entry = {'loading':True,'time':now,'ranked':None,'recent':None,'profile':None,
                         'ready':threading.Event()}
                self._draft_stats_cache[puuid] = entry
                for key,value in list(self._draft_stats_cache.items()):
                    if len(self._draft_stats_cache) <= 50:
                        break
                    if key != puuid and not value['loading']:
                        del self._draft_stats_cache[key]
                def fetch():
                    try:
                        with self._scout_slots:
                            for key,method in (('ranked',self.ranked_stats),('recent',self.recent_matches),('profile',self.summoner_profile)):
                                try:
                                    value = method(puuid)
                                    with self._draft_stats_lock:
                                        entry[key] = value
                                except LeagueClientError:
                                    pass
                    finally:
                        with self._draft_stats_lock:
                            entry['time'] = time.monotonic()
                            entry['loading'] = False
                            entry['ready'].set()
                threading.Thread(target=fetch,daemon=True,name='lcu-scout').start()
        if wait:
            entry['ready'].wait(timeout=8)
        with self._draft_stats_lock:
            if entry['loading']:
                return None
            return entry['ranked'], entry['recent'], entry.get('profile')

    def _draft_ally_stats(self, puuid, champion_id):
        data = self.scouting_inputs(puuid)
        if data is None:
            return None
        ranked, recent, profile = data
        if puuid != self._local_scout_puuid and isinstance(ranked,dict):
            # Para terceiros, o LCU pode omitir derrotas ou preencher zero.
            # Conserva o Elo, mas deixa o resumo buscar vitórias/derrotas reais
            # no histórico recente. O cache bruto não é alterado.
            ranked = copy.deepcopy(ranked)
            queue_map,queues = ranked.get('queueMap'),ranked.get('queues')
            rows = list(queue_map.values()) if isinstance(queue_map,dict) else []
            if isinstance(queues,list):
                rows += queues
            for row in rows:
                if isinstance(row,dict) and (type(row.get('losses')) is not int or row['losses']<=0):
                    row.pop('wins',None)
        return scout_summary(ranked,recent,puuid,champion_id,profile)

    @staticmethod
    def _public_riot_id(player):
        name = scout_label(player.get('riotIdGameName') or player.get('gameName'),48)
        tag = scout_label(player.get('riotIdTagLine') or player.get('tagLine'),16)
        return name+'#'+tag if name and tag and '#' not in name+tag else ''

    def _gameflow_scouting(self, flow):
        data = flow.get('gameData') if isinstance(flow,dict) else None
        if not isinstance(data,dict):
            return None
        teams = [data.get('teamOne'),data.get('teamTwo')]
        if any(not isinstance(team,list) or len(team)>5 for team in teams):
            return None
        identities = [r.get('puuid') for team in teams for r in team if isinstance(r,dict)]
        valid = [p for p in identities if isinstance(p,str) and re.fullmatch(r'[A-Za-z0-9_-]{20,128}',p)]
        if len(valid) != len(set(valid)):
            return None
        local = self._local_scout_puuid
        if not local or local not in identities:
            local = None
            now = time.monotonic()
            with self._draft_stats_lock:
                if not self._scout_identity_loading and (not self._scout_identity_at or now-self._scout_identity_at>=30):
                    self._scout_identity_loading = True
                    self._scout_identity_at = now
                    def identify():
                        try:
                            account = self.current_account()
                            identifier = account.get('puuid') if isinstance(account,dict) else None
                            if isinstance(identifier,str) and re.fullmatch(r'[A-Za-z0-9_-]{20,128}',identifier):
                                self._local_scout_puuid = identifier
                        except LeagueClientError:
                            pass
                        finally:
                            with self._draft_stats_lock:
                                self._scout_identity_loading = False
                    threading.Thread(target=identify,daemon=True,name='lcu-scout-self').start()
        own_team = next((i for i,t in enumerate(teams) if local and sum(isinstance(r,dict) and r.get('puuid')==local for r in t)==1),None)
        result = []
        for index,team in enumerate(teams):
            slots = []
            for player in team:
                if not isinstance(player,dict):
                    slots.append({'champion_id':0,'self':False})
                    continue
                puuid = player.get('puuid')
                cid = player.get('championId')
                slot = {'champion_id':cid if _positive(cid,100000) else 0,'self':bool(local and puuid==local)}
                role = _role(player.get('assignedPosition') or player.get('position'))
                if role != 'AUTO':
                    slot['role'] = role
                if player.get('nameVisibilityType') != 'HIDDEN' and isinstance(puuid,str) and re.fullmatch(r'[A-Za-z0-9_-]{20,128}',puuid):
                    slot['identity_visible'] = True
                    stats = self._draft_ally_stats(puuid,slot['champion_id'])
                    if stats:
                        slot['stats'] = stats
                    level = player.get('summonerLevel')
                    if type(level) is int and 0<level<=10000:
                        slot['level'] = level
                    name = self._public_riot_id(player)
                    if not name:
                        with self._draft_stats_lock:
                            profile = (self._draft_stats_cache.get(puuid) or {}).get('profile')
                        if isinstance(profile,dict) and profile.get('puuid') == puuid:
                            name = self._public_riot_id(profile)
                    if name:
                        slot['riot_id'] = name
                slots.append(slot)
            result.append(slots+[{'champion_id':0,'self':False} for _ in range(5-len(slots))])
        return {'game_id':data.get('gameId') if _positive(data.get('gameId'),2**64-1) else None,
                'perspective_confirmed':own_team is not None,
                'allies':result[own_team if own_team is not None else 0],
                'enemies':result[1-own_team if own_team is not None else 1]}

    def draft_state(self, session):
        """Picks expostos e aliados identificados; PUUID permanece somente em RAM."""
        if not isinstance(session, dict) or session.get('isSpectating') is True:
            return None
        own = session.get('localPlayerCellId')
        teams = [session.get('myTeam'), session.get('theirTeam')]
        if type(own) is not int or own < 0 or any(not isinstance(t, list) or len(t) > 5 for t in teams):
            return None
        cells = [p.get('cellId') for team in teams for p in team if isinstance(p, dict)]
        if len(cells) != sum(len(t) for t in teams) or any(type(c) is not int or c < 0 for c in cells) or len(set(cells)) != len(cells):
            return None
        if sum(p.get('cellId') == own for p in teams[0]) != 1:
            return None
        own_player = next(p for p in teams[0] if p['cellId'] == own)
        local = own_player.get('puuid')
        self._local_scout_puuid = local if isinstance(local,str) and re.fullmatch(r'[A-Za-z0-9_-]{20,128}',local) else None
        self._local_draft_identity = (self._local_scout_puuid, self._public_riot_id(own_player))
        confirmed = {}
        bans = set()
        actions = session.get('actions')
        if isinstance(actions, list) and len(actions) <= 40:
            for group in actions:
                if not isinstance(group, list) or len(group) > 20:
                    continue
                for action in group:
                    if isinstance(action,dict) and action.get('type') == 'ban' and action.get('completed') is True and _positive(action.get('championId')):
                        bans.add(action['championId'])
                    if not isinstance(action, dict) or action.get('type') != 'pick' or action.get('completed') is not True:
                        continue
                    cell, champion = action.get('actorCellId'), action.get('championId')
                    if type(cell) is int and cell in cells and _positive(champion):
                        confirmed.setdefault(cell, set()).add(champion)
        result = []
        for team_index, team in enumerate(teams):
            slots = []
            for player in team:
                cell, champion = player['cellId'], player.get('championId')
                selected = champion if _positive(champion) else 0
                choices = confirmed.get(cell, set())
                visible = selected if cell == own or (len(choices) == 1 and selected in choices) else 0
                slot = {'champion_id': visible, 'self': cell == own, 'confirmed':bool(visible and visible in choices and len(choices)==1)}
                puuid = player.get('puuid')
                if (team_index == 0 and player.get('nameVisibilityType') != 'HIDDEN'
                        and isinstance(puuid, str) and re.fullmatch(r'[A-Za-z0-9_-]{20,128}', puuid)):
                    slot['identity_visible'] = True
                    name = self._public_riot_id(player)
                    if name:
                        slot['riot_id'] = name
                    stats = self._draft_ally_stats(puuid, visible)
                    if stats:
                        slot['ally_stats'] = stats
                if team_index == 0 or visible:
                    role = _role(player.get('assignedPosition'))
                    if role != 'AUTO':
                        slot['role'] = role
                slots.append(slot)
            result.append(slots + [{'champion_id': 0, 'self': False} for _ in range(5 - len(slots))])
        raw_bans = session.get('bans')
        if isinstance(raw_bans,dict):
            for key in ('myTeamBans','theirTeamBans'):
                values = raw_bans.get(key)
                if isinstance(values,list):
                    bans.update(i for i in values[:5] if _positive(i,100000))
        draft = {'allies': result[0], 'enemies': result[1], 'bans':sorted(bans)}
        if session.get('benchEnabled') is True and isinstance(session.get('benchChampions'), list):
            draft['bench'] = [row['championId'] for row in session['benchChampions'][:10]
                              if isinstance(row, dict) and _positive(row.get('championId'), 10000)]
        return draft

    def player_phase(self, *, check_process=True):
        path = '/lol-gameflow/v1/gameflow-phase'
        if not check_process and self._discovery is _discover_lockfiles:
            return self._request('GET', path, discovery=lambda: _discover_lockfiles(check_process=False))
        return self._request('GET', path)

    def queue_state(self):
        """Fila, draft e scouting público em RAM, sem PUUID no resultado ou escrita."""
        result = {'available': False, 'phase': '', 'queue_id': None, 'queue_type': 'unknown',
                  'queue_label': 'Fila não confirmada', 'ranked_confirmed': False,
                  'search_state': 'unknown', 'elapsed_seconds': None,
                  'party_size': None, 'party_status': 'unknown',
                  'message': 'Não foi possível confirmar a fila agora.'}
        try:
            phase = self.player_phase()
            if not isinstance(phase, str) or phase not in _QUEUE_PHASES:
                self._queue_version = None
                self._queue_version_at = 0.0
                return result
            if phase != 'ChampSelect':
                self._queue_version = None
                self._queue_version_at = 0.0
            lobby = search = flow = draft = None
            def read(path):
                try:
                    return self._request('GET', path)
                except LeagueClientError:
                    return None
            if phase in _PARTY_PHASES:
                lobby = read('/lol-lobby/v2/lobby')
                search = read('/lol-matchmaking/v1/search')
                flow = read('/lol-gameflow/v1/session')
                if phase == 'ChampSelect':
                    draft = self.draft_state(read('/lol-champ-select/v1/session'))
                    now = time.monotonic()
                    if self._queue_version_at == 0 or now < self._queue_version_at or now - self._queue_version_at >= 60:
                        version = read('/lol-patch/v1/game-version')
                        self._queue_version = version if isinstance(version, str) and re.fullmatch(r'\d{1,3}\.\d{1,3}(?:\.\d{1,6}){0,2}', version) else None
                        self._queue_version_at = now
            elif phase in {'GameStart', 'InProgress', 'Reconnect'}:
                flow = read('/lol-gameflow/v1/session')
            if self.player_phase() != phase:
                self._queue_version = None
                self._queue_version_at = 0.0
                result['message'] = 'O estado do cliente mudou; aguardando atualização.'
                return result
        except LeagueClientError:
            self._queue_version = None
            self._queue_version_at = 0.0
            return result
        result.update(available=True, phase=phase, search_state='idle', message='Fora da fila.')
        if phase not in _PARTY_PHASES | {'GameStart', 'InProgress', 'Reconnect'}:
            return result
        config = lobby.get('gameConfig') if isinstance(lobby, dict) else None
        data = flow.get('gameData') if isinstance(flow, dict) else None
        queue = data.get('queue') if isinstance(data, dict) else None
        lobby_id = _queue_id(config.get('queueId')) if isinstance(config, dict) else None
        flow_id = _queue_id(queue.get('id')) if isinstance(queue, dict) else None
        search_id = _queue_id(search.get('queueId')) if isinstance(search, dict) else None
        identifiers = {value for value in (lobby_id, flow_id, search_id) if value is not None}
        # Endpoints com filas diferentes podem pertencer a contextos distintos.
        # Não combine a fila de um deles com o grupo ou tempo de outro.
        contradictory = len(identifiers) > 1
        for value, identifier in ((config, lobby_id), (queue, flow_id)):
            if identifier in _RANKED_QUEUES:
                contradictory |= (('mapId' in value and (type(value['mapId']) is not int or value['mapId'] != 11))
                                  or ('gameMode' in value and value['gameMode'] != 'CLASSIC')
                                  or value.get('isCustom') is True
                                  or ('isRanked' in value and value['isRanked'] is not True))
        if contradictory:
            result.update(search_state='unknown', message='A fila mudou; aguardando confirmação do cliente.')
            return result
        identifier = next(iter(identifiers), None)
        # Blind/simultaneous modes may conceal locked picks; don't infer visibility.
        if phase == 'ChampSelect' and isinstance(draft, dict) and identifier not in {400, 420, 440}:
            draft['enemies'] = [{'champion_id': 0, 'self': False} for _ in range(5)]
        if phase == 'ChampSelect':
            if isinstance(draft, dict) and isinstance(queue, dict) and queue.get('mapId') == 12 and queue.get('gameMode') in ('ARAM', 'KIWI'):
                draft.update(mode='ARAM', aram_variant='CAOS' if queue['gameMode'] == 'KIWI' else 'NORMAL')
            result['draft'] = draft
            if self._queue_version is not None:
                result['game_version'] = self._queue_version
        if phase in {'GameStart','InProgress','Reconnect'}:
            result['scouting'] = self._gameflow_scouting(flow)
        if identifier is not None:
            queue_type, label = _RANKED_QUEUES.get(identifier, ('other', 'Outra fila'))
            result.update(queue_id=identifier, queue_type=queue_type, queue_label=label,
                          ranked_confirmed=identifier in _RANKED_QUEUES)
        if phase == 'Matchmaking':
            result.update(search_state='unknown', message='Aguardando confirmação da busca.')
            if isinstance(search, dict) and search_id == identifier and identifier is not None:
                raw_state = search.get('searchState')
                state = ({'Searching': 'searching', 'Found': 'found', 'Canceled': 'canceled',
                          'Cancelled': 'canceled', 'Idle': 'idle', 'Error': 'error'}.get(raw_state, 'unknown')
                         if isinstance(raw_state, str) else 'unknown')
                if state == 'searching' and search.get('isCurrentlyInQueue') is not True:
                    state = 'unknown'
                result['search_state'] = state
                if state == 'searching':
                    elapsed = search.get('timeInQueue')
                    if type(elapsed) in (int, float) and 0 <= elapsed <= 86400 and math.isfinite(elapsed):
                        result['elapsed_seconds'] = elapsed
                    result['message'] = 'Busca em andamento.'
                elif state == 'found':
                    result['message'] = 'Partida encontrada.'
                elif state in {'canceled', 'idle'}:
                    result['message'] = 'A busca não está ativa.'
                elif state == 'error':
                    result['message'] = 'O cliente informou uma falha na busca.'
        elif phase in {'ReadyCheck', 'ChampSelect'}:
            result.update(search_state='found', message=('Seleção de campeões.' if phase == 'ChampSelect' else 'Partida encontrada.'))
        elif phase == 'Lobby':
            result['message'] = 'Lobby confirmado.'
        else:
            result['message'] = 'Partida em andamento.'
        if phase in _PARTY_PHASES and identifier is not None and lobby_id == identifier:
            size = _lobby_party_size(lobby)
            if size is not None:
                result.update(party_size=size, party_status='solo' if size == 1 else 'duo' if size == 2 else 'group')
        return result

    def lookup_summoner(self, riot_id):
        if (not isinstance(riot_id, str) or not 3 <= len(riot_id) <= 80
                or riot_id.count('#') != 1 or riot_id != riot_id.strip()
                or _label(riot_id, '', 80) != riot_id):
            raise LeagueClientError('Identidade pública do jogador indisponível.')
        name, tag = riot_id.split('#')
        if not name.strip() or not tag.strip() or len(name) > 48 or len(tag) > 16:
            raise LeagueClientError('Identidade pública do jogador indisponível.')
        return self._request('GET', '/lol-summoner/v1/summoners?name=' + quote(riot_id, safe=''))

    def _friend_rows(self):
        rows = self._request('GET', '/lol-chat/v1/friends')
        if not isinstance(rows, list) or len(rows) > 2000 or any(not isinstance(row, dict) for row in rows):
            raise LeagueClientError('A lista de amigos não pôde ser confirmada agora.')
        return [row for row in rows if row.get('relationshipOnRiot') == 'friend']

    def friend_puuids(self):
        """Internal account identifiers for exact matching; never a public DTO."""
        result = set()
        for row in self._friend_rows():
            identifier = row.get('puuid')
            if not isinstance(identifier, str) or not re.fullmatch(r'[A-Za-z0-9_-]{20,128}', identifier):
                raise LeagueClientError('A lista de amigos não pôde ser confirmada agora.')
            result.add(identifier)
        return frozenset(result)

    def friend_riot_ids(self):
        """Return display identities without exporting presence or account identifiers."""
        names = []
        for row in self._friend_rows():
            riot_id = self._public_riot_id(row)
            if not riot_id:
                name = scout_label(row.get('gameName'), 48)
                tag = scout_label(row.get('gameTag'), 16)
                if name and tag and '#' not in name + tag:
                    riot_id = f'{name}#{tag}'
                elif isinstance(row.get('name'), str) and row['name'].count('#') == 1:
                    riot_id = row['name']
            if riot_id:
                names.append(riot_id)
        return names

    def current_account(self):
        """Read only the signed-in account from the authenticated local client."""
        return self._request('GET', '/lol-summoner/v1/current-summoner')

    def current_region(self):
        value = self._request('GET', '/riotclient/region-locale')
        region = value.get('region') if isinstance(value, dict) else None
        region = region.strip().upper() if isinstance(region, str) else None
        # Região obtida do cliente, nunca inferida a partir da língua ou do nome.
        return {'BR':'BR1', 'NA':'NA1', 'EUW':'EUW1', 'EUNE':'EUN1', 'LAN':'LA1',
                'LAS':'LA2', 'KR':'KR', 'JP':'JP1', 'OCE':'OC1', 'TR':'TR1', 'RU':'RU',
                'BR1':'BR1', 'NA1':'NA1', 'EUW1':'EUW1', 'EUN1':'EUN1', 'LA1':'LA1',
                'LA2':'LA2', 'JP1':'JP1', 'OC1':'OC1', 'TR1':'TR1',
                'PH':'PH2','PH2':'PH2','SG':'SG2','SG2':'SG2','TH':'TH2','TH2':'TH2',
                'TW':'TW2','TW2':'TW2','VN':'VN2','VN2':'VN2'}.get(region)

    def summoner_profile(self, puuid):
        if not isinstance(puuid,str) or not re.fullmatch(r'[A-Za-z0-9_-]{20,128}',puuid):
            raise LeagueClientError('Perfil do jogador indisponível.')
        return self._request('GET','/lol-summoner/v2/summoners/puuid/'+puuid)

    def ranked_stats(self, puuid):
        if not isinstance(puuid, str) or not re.fullmatch(r'[A-Za-z0-9_-]{20,128}', puuid):
            raise LeagueClientError('Perfil do jogador indisponível.')
        return self._request('GET', '/lol-ranked/v1/ranked-stats/' + puuid)

    def recent_matches(self, puuid):
        return self.match_history_page(puuid, 0)

    def match_history_page(self, puuid, start):
        if not isinstance(puuid, str) or not re.fullmatch(r'[A-Za-z0-9_-]{20,128}', puuid):
            raise LeagueClientError('Perfil do jogador indisponível.')
        if type(start) is not int or not 0 <= start <= 10000:
            raise LeagueClientError('Página do histórico indisponível.')
        return self._request('GET', '/lol-match-history/v1/products/lol/' + puuid + '/matches?begIndex=' + str(start) + '&endIndex=' + str(start + 19))

    def match_history_game(self, game_id):
        """Post-game read through the existing authenticated TLS loopback client."""
        if type(game_id) is not int or not 0 < game_id < 2**63:
            raise LeagueClientError('Identificador local de partida inválido.')
        return self._request('GET', '/lol-match-history/v1/games/' + str(game_id))

    def _register_asset_paths(self, values):
        if not isinstance(values, list) or len(values) > 1000:
            return
        paths = [value.get('iconPath') for value in values if isinstance(value, dict)
                 and _positive(value.get('id'))]
        self._asset_paths.update(path for path in paths if isinstance(path, str)
                                 and len(path) <= 300 and _PERK_ASSET_PATH.fullmatch(path))

    def _register_item_asset_paths(self, values):
        self._item_asset_paths = set(_item_icon_paths(values).values())

    def _asset_request(self, path):
        is_item = (isinstance(path, str) and _ITEM_ASSET_PATH.fullmatch(path)
                   and path in self._item_asset_paths)
        is_perk = (isinstance(path, str) and _PERK_ASSET_PATH.fullmatch(path)
                   and path in self._asset_paths)
        if not (is_item or is_perk):
            raise LeagueClientError('Ícone do cliente não permitido.')
        port, authorization = self._credentials()
        connection = http.client.HTTPSConnection('127.0.0.1', port, context=self._tls, timeout=2)
        try:
            # Installed LCU rejects image/png negotiation (406), although the asset is PNG.
            connection.request('GET', path, headers={'Authorization': authorization, 'Accept': 'application/octet-stream'})
            response = connection.getresponse()
            raw = response.read(MAX_ICON + 1)
            if (not 200 <= response.status < 300 or not _png_valid(raw)
                    or (is_item and (int.from_bytes(raw[16:20], 'big') > 256
                                     or int.from_bytes(raw[20:24], 'big') > 256))):
                raise LeagueClientError('O ícone do cliente não está disponível agora.')
            return raw
        except ssl.SSLCertVerificationError:
            raise LeagueClientError('Não foi possível validar o certificado local do cliente LoL.') from None
        except (OSError, ValueError, http.client.HTTPException):
            raise LeagueClientError('Não foi possível ler o ícone do cliente LoL agora.') from None
        finally:
            connection.close()

    def _read_context(self, include_version=True):
        phase = self._request('GET', '/lol-gameflow/v1/gameflow-phase')
        if not isinstance(phase, str) or not re.fullmatch(r'[A-Za-z]{1,40}', phase):
            raise LeagueClientError('A fase do cliente não está disponível agora.')
        result = {'available': True, 'phase': phase, 'champion_id': 0, 'role': 'AUTO',
                  'mode': None, 'map_id': None, 'queue_id': None,
                  'can_apply': False, 'message': 'Escolha seu campeão na seleção para aplicar.', 'game_version': ''}
        if phase == 'ChampSelect':
            flow = self._request('GET', '/lol-gameflow/v1/session')
            data = flow.get('gameData') if isinstance(flow, dict) else None
            queue = data.get('queue') if isinstance(data, dict) else None
            if isinstance(queue, dict):
                map_id, queue_id = queue.get('mapId'), queue.get('id')
                result['map_id'] = map_id if _positive(map_id, 10000) else None
                result['queue_id'] = queue_id if type(queue_id) is int and 0 <= queue_id <= 2_147_483_647 else None
                # O mapa/modo da fila da sessão local autoriza a escrita; função,
                # nome da fila e intenção de escolha não identificam o modo.
                if result['map_id'] == 11 and queue.get('gameMode') in ('CLASSIC', 'PRACTICETOOL'):
                    result['mode'] = 'RIFT'
                elif result['map_id'] == 12 and queue.get('gameMode') in ('ARAM', 'KIWI'):
                    result['mode'] = 'ARAM'
                    result['aram_variant'] = 'CAOS' if queue['gameMode'] == 'KIWI' else 'NORMAL'
            session = self._request('GET', '/lol-champ-select/v1/session')
            if not isinstance(session, dict) or session.get('isSpectating') is True:
                raise LeagueClientError('Sua seleção de campeão não está disponível agora.')
            cell = session.get('localPlayerCellId')
            team = session.get('myTeam')
            if type(cell) is not int or cell < 0 or not isinstance(team, list) or len(team) > 20:
                raise LeagueClientError('Sua seleção de campeão não está disponível agora.')
            own = [player for player in team if isinstance(player, dict)
                   and type(player.get('cellId')) is int and player['cellId'] == cell]
            if len(own) != 1:
                raise LeagueClientError('Sua seleção de campeão não está disponível agora.')
            champion = own[0].get('championId')
            result['champion_id'] = champion if _positive(champion) else 0
            result['role'] = 'ARAM' if result['mode'] == 'ARAM' else _role(own[0].get('assignedPosition'))
            # Uma transição durante as duas leituras invalida o alvo.
            if self._request('GET', '/lol-gameflow/v1/gameflow-phase') != 'ChampSelect':
                raise LeagueClientError('A fase do cliente mudou. Atualize a prévia.')
            result['can_apply'] = result['champion_id'] > 0 and result['mode'] is not None
            if result['can_apply']:
                result['message'] = 'Prévia disponível. Aplique somente se quiser levar ao cliente.'
            elif result['mode'] is None:
                result['message'] = 'Não foi possível confirmar o modo da seleção. Nenhuma alteração pode ser enviada.'
        elif phase in {'InProgress', 'GameStart', 'Reconnect'}:
            result['message'] = 'Aplicação bloqueada durante a partida.'
        if include_version:
            try:
                version = self._request('GET', '/lol-patch/v1/game-version')
                if isinstance(version, str):
                    result['game_version'] = _label(version, '', 120)
            except LeagueClientError:
                pass
        return result

    def context(self):
        try:
            return self._read_context()
        except LeagueClientError as exc:
            return {'available': False, 'phase': '', 'champion_id': 0, 'role': 'AUTO',
                    'mode': None, 'map_id': None, 'queue_id': None,
                    'can_apply': False, 'message': str(exc), 'game_version': ''}

    def catalog(self):
        value = self._request('GET', '/lol-game-data/assets/v1/champion-summary.json')
        if not isinstance(value, list) or len(value) > 2000:
            raise LeagueClientError('O catálogo de campeões não está disponível agora.')
        result = {}
        for champion in value:
            if not isinstance(champion, dict) or not _positive(champion.get('id')):
                continue
            key = champion.get('alias')
            if not isinstance(key, str) or not re.fullmatch(r'[A-Za-z0-9]{1,60}', key):
                continue
            result[champion['id']] = {'id': champion['id'], 'name': _label(champion.get('name'), key), 'key': key}
        return sorted(result.values(), key=lambda champion: champion['name'].casefold())

    def _assert_target(self, champion_id, role, mode='RIFT'):
        if (not isinstance(mode, str) or mode not in {'RIFT', 'ARAM'}
                or not _positive(champion_id) or not isinstance(role, str)
                or (role != 'ARAM' if mode == 'ARAM' else role not in ROLES or role == 'AUTO')):
            raise LeagueClientError('Escolha um campeão e uma função válidos para aplicar.')
        current = self._read_context(include_version=False)
        if not current['can_apply'] or current['champion_id'] != champion_id:
            raise LeagueClientError('O campeão ou a fase mudou. Atualize a prévia antes de aplicar.')
        if current['mode'] != mode:
            raise LeagueClientError('O modo no cliente mudou. Atualize a prévia antes de aplicar.')
        if current['role'] != 'AUTO' and current['role'] != role:
            raise LeagueClientError('A função no cliente mudou. Atualize a prévia antes de aplicar.')

    def _save_backup(self, kind, original):
        if not callable(self._backup):
            raise LeagueClientError('A cópia de segurança não está disponível; nenhuma alteração foi enviada.')
        try:
            if self._backup(kind, copy.deepcopy(original)) is False:
                raise ValueError('backup_failed')
        except Exception:
            raise LeagueClientError('Não foi possível salvar a cópia de segurança; nenhuma alteração foi enviada.') from None

    def _check_before_write(self):
        if self._before_write is not None:
            try:
                if self._before_write() is not True:
                    raise ValueError('preview_changed')
            except Exception:
                raise LeagueClientError('A prévia ou o estado do Coach mudou; nenhuma alteração foi enviada.') from None

    def _rune_page(self, page):
        if not isinstance(page, dict):
            raise LeagueClientError('A página de runas é inválida.')
        primary, secondary, selections = (page.get('primaryStyleId'), page.get('subStyleId'), page.get('selectedPerkIds'))
        if (not _positive(primary) or not _positive(secondary) or primary == secondary
                or not isinstance(selections, list) or len(selections) != 9
                or not all(_positive(perk) for perk in selections)):
            raise LeagueClientError('Escolha duas árvores válidas e nove runas/fragmentos.')
        styles = self._request('GET', '/lol-perks/v1/styles')
        perks = self._request('GET', '/lol-perks/v1/perks')
        if not isinstance(styles, list) or not isinstance(perks, list):
            raise LeagueClientError('O catálogo de runas do cliente está incompleto.')
        style_map = {style['id']: style for style in styles if isinstance(style, dict) and _positive(style.get('id'))}
        perk_ids = {perk['id'] for perk in perks if isinstance(perk, dict) and _positive(perk.get('id'))}
        main, sub = style_map.get(primary), style_map.get(secondary)
        if not main or not sub or not all(perk in perk_ids for perk in selections):
            raise LeagueClientError('A prévia contém runas que não existem neste cliente.')
        allowed = main.get('allowedSubStyles')
        main_slots, sub_slots = main.get('slots'), sub.get('slots')
        if (not isinstance(allowed, list) or secondary not in allowed
                or not isinstance(main_slots, list) or not isinstance(sub_slots, list)):
            raise LeagueClientError('As árvores de runas da prévia não são compatíveis.')
        primary_slots = [slot for slot in main_slots if isinstance(slot, dict) and slot.get('type') != 'kStatMod']
        stat_slots = [slot for slot in main_slots if isinstance(slot, dict) and slot.get('type') == 'kStatMod']
        secondary_slots = [slot for slot in sub_slots if isinstance(slot, dict)
                           and slot.get('type') not in {'kStatMod', 'kKeyStone'}]
        def contains(slot, perk):
            return isinstance(slot.get('perks'), list) and perk in slot['perks']
        secondary_indexes = [[index for index, slot in enumerate(secondary_slots) if contains(slot, perk)]
                             for perk in selections[4:6]]
        valid_secondary = (all(secondary_indexes) and selections[4] != selections[5]
                           and any(left != right for left in secondary_indexes[0] for right in secondary_indexes[1]))
        if (len(primary_slots) != 4 or len(stat_slots) != 3
                or not all(contains(slot, perk) for slot, perk in zip(primary_slots, selections[:4]))
                or not all(contains(slot, perk) for slot, perk in zip(stat_slots, selections[6:]))
                or not valid_secondary):
            raise LeagueClientError('A posição de uma runa ou fragmento não corresponde às árvores escolhidas.')
        return {'primaryStyleId': primary, 'subStyleId': secondary,
                'selectedPerkIds': list(selections), 'current': True}

    @staticmethod
    def _editable_page(page):
        return (isinstance(page, dict) and _positive(page.get('id'))
                and page.get('isEditable') is True and page.get('isDeletable') is True
                and page.get('isTemporary') is False)

    def _assert_rune_target(self, champion_id, role, mode):
        self._assert_target(champion_id, role, mode)
        if mode == 'ARAM' and self._read_context(include_version=False).get('aram_variant') == 'CAOS':
            raise LeagueClientError('ARAM Caos não usa runas.')

    def preferred_rune_page(self):
        pages = self._request('GET', '/lol-perks/v1/pages')
        if not isinstance(pages, list) or len(pages) > 100:
            raise LeagueClientError('Não foi possível ler as páginas de runas do LoL.')
        editable = [page for page in pages if self._editable_page(page)]
        if not editable:
            raise LeagueClientError('Nenhuma página editável está disponível no cliente do LoL.')
        return next((page for page in editable if page.get('current') is True), editable[0])['id']

    def ensure_rune_page_active(self, target_page_id, page, champion_id, role, mode, guard):
        with self._write_lock:
            expected = {'primaryStyleId': page['primary_style_id'], 'subStyleId': page['sub_style_id'],
                        'selectedPerkIds': page['selected_perk_ids']}

            def read_target():
                pages = self._request('GET', '/lol-perks/v1/pages')
                if not isinstance(pages, list) or len(pages) > 100:
                    raise LeagueClientError('Não foi possível confirmar a página ativa no cliente.')
                targets = [row for row in pages if self._editable_page(row) and row['id'] == target_page_id]
                if len(targets) != 1 or any(targets[0].get(key) != value for key, value in expected.items()):
                    raise LeagueClientError('A página atualizada não foi confirmada pelo cliente.')
                return targets[0]

            if read_target().get('current') is True:
                return True
            self._assert_rune_target(champion_id, role, mode)
            if not guard():
                return False
            self._request('PUT', _CURRENT_RUNE_PAGE_PATH, target_page_id)
            return read_target().get('current') is True

    def apply_runes(self, page, champion_id, role, target_page_id=None, *, mode='RIFT'):
        with self._write_lock:
            if not _positive(target_page_id):
                raise LeagueClientError('Escolha uma página existente para substituir as runas.')
            self._assert_rune_target(champion_id, role, mode)
            selections = self._rune_page(page)
            pages = self._request('GET', '/lol-perks/v1/pages')
            if not isinstance(pages, list) or len(pages) > 100:
                raise LeagueClientError('Não foi possível copiar suas páginas atuais; nenhuma alteração foi enviada.')
            targets = [value for value in pages if isinstance(value, dict)
                       and type(value.get('id')) is int and value['id'] == target_page_id]
            if len(targets) != 1 or not self._editable_page(targets[0]):
                raise LeagueClientError('A página escolhida não existe ou não pode ser editada. Nenhuma página nova foi criada.')
            payload = copy.deepcopy(targets[0])
            payload.update(selections)
            self._save_backup('runes', pages)
            if self._request('GET', '/lol-perks/v1/pages') != pages:
                raise LeagueClientError('Suas páginas mudaram durante a preparação. Atualize o editor e tente novamente.')
            self._assert_rune_target(champion_id, role, mode)
            self._check_before_write()
            self._assert_rune_target(champion_id, role, mode)
            self._check_before_write()
            self._request('PUT', '/lol-perks/v1/pages/' + str(target_page_id), payload)
            return {'ok': True, 'message': 'Runas substituídas na página escolhida e selecionadas no cliente.'}

    def apply_build(self, blocks, champion_id, role):
        with self._write_lock:
            self._assert_target(champion_id, role)
            if not isinstance(blocks, list) or not 1 <= len(blocks) <= 5:
                raise LeagueClientError('A lista de blocos da build é inválida.')
            clean_blocks = []
            for block in blocks:
                if not isinstance(block, dict) or not isinstance(block.get('items'), list) or not 1 <= len(block['items']) <= 20:
                    raise LeagueClientError('Um bloco da build é inválido.')
                items = []
                for item in block['items']:
                    if (not isinstance(item, dict) or not isinstance(item.get('id'), str)
                            or not re.fullmatch(r'[1-9][0-9]{0,9}', item['id'])
                            or type(item.get('count')) is not int or not 1 <= item['count'] <= 10):
                        raise LeagueClientError('Um item da build é inválido.')
                    items.append({'id': item['id'], 'count': item['count']})
                clean_blocks.append({'type': _label(block.get('type'), 'Itens', 50), 'items': items,
                                     'hideIfSummonerSpell': '', 'showIfSummonerSpell': ''})
            catalog = self._request('GET', '/lol-game-data/assets/v1/items.json')
            if not isinstance(catalog, list):
                raise LeagueClientError('O catálogo de itens do cliente está incompleto.')
            item_ids = {str(item['id']) for item in catalog if isinstance(item, dict)
                        and _positive(item.get('id')) and item.get('inStore') is True
                        and item.get('displayInItemSets') is True}
            if any(item['id'] not in item_ids for block in clean_blocks for item in block['items']):
                raise LeagueClientError('A build contém itens que não estão disponíveis no catálogo do cliente.')
            summoner = self._request('GET', '/lol-summoner/v1/current-summoner')
            if not isinstance(summoner, dict) or not _positive(summoner.get('summonerId'), 2**64 - 1):
                raise LeagueClientError('Não foi possível localizar sua coleção de itens no cliente.')
            path = '/lol-item-sets/v1/item-sets/' + str(summoner['summonerId']) + '/sets'
            original = self._request('GET', path)
            if not isinstance(original, dict) or not isinstance(original.get('itemSets'), list):
                raise LeagueClientError('Sua coleção atual de itens está incompleta; nenhuma alteração foi enviada.')
            updated = copy.deepcopy(original)
            updated['itemSets'].append({
                'uid': str(uuid.uuid4()), 'title': 'Setup Coach — ' + str(champion_id) + ' ' + role,
                'mode': 'any', 'map': 'any', 'type': 'custom', 'sortrank': 0, 'startedFrom': 'blank',
                'associatedChampions': [champion_id], 'associatedMaps': [11], 'blocks': clean_blocks,
                'preferredItemSlots': [],
            })
            self._save_backup('itemsets', original)
            # Detecta edição concorrente observada; a LCU não fornece CAS documentado.
            if self._request('GET', path) != original:
                raise LeagueClientError('Sua coleção mudou durante a preparação. Atualize a prévia e tente novamente.')
            self._assert_target(champion_id, role)
            self._check_before_write()
            self._request('PUT', path, updated)
            return {'ok': True, 'message': 'Novo conjunto Setup Coach adicionado; seus conjuntos anteriores foram preservados.'}
