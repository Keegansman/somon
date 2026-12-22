"""Small, opt-in Riot Web API connector. The key stays in process memory."""
import json
import os
import re
import threading
import time
import tempfile
from http import HTTPStatus
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote
from urllib.request import Request, urlopen

from local_history import RANKED_QUEUE_TYPES

PLATFORM_ROUTE = {
    'BR1': 'americas', 'NA1': 'americas', 'LA1': 'americas', 'LA2': 'americas',
    'EUW1': 'europe', 'EUN1': 'europe', 'TR1': 'europe', 'RU': 'europe',
    'KR': 'asia', 'JP1': 'asia', 'OC1': 'sea', 'PH2': 'sea',
    'SG2': 'sea', 'TH2': 'sea', 'TW2': 'sea', 'VN2': 'sea',
}
_PUUID = re.compile(r'[A-Za-z0-9_-]{20,128}\Z')
_MATCH_ID = re.compile(r'[A-Z0-9]+_[0-9]{1,20}\Z')
DEFAULT_RIOT_PROXY_URL = 'https://setupcoach-riot-proxy.setup-pro.workers.dev'


def _windows_protect(data, decrypt=False):
    if os.name != 'nt':
        raise OSError('Armazenamento protegido indisponível neste sistema.')
    import ctypes
    from ctypes import wintypes
    class Blob(ctypes.Structure):
        _fields_ = [('size', wintypes.DWORD), ('data', ctypes.POINTER(ctypes.c_ubyte))]
    buffer = ctypes.create_string_buffer(data)
    source = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    output = Blob()
    crypt = ctypes.WinDLL('crypt32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    function = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    function.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p,
                         ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    function.restype = wintypes.BOOL
    if not function(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(output)):
        raise OSError('Não foi possível acessar a chave protegida pelo Windows.')
    try:
        return ctypes.string_at(output.data, output.size)
    finally:
        kernel.LocalFree(output.data)


def load_saved_key(directory):
    path = Path(directory) / 'riot-api-key.dat'
    if not path.exists(): return ''
    if path.stat().st_size > 8192: raise OSError('Arquivo de chave protegida inválido.')
    try:
        return _windows_protect(path.read_bytes(), decrypt=True).decode('ascii')
    except (UnicodeError, OSError):
        raise OSError('Não foi possível ler a chave protegida; configure-a novamente.') from None


def save_key(directory, key):
    encrypted = _windows_protect(key.encode('ascii'))
    folder = Path(directory)
    fd, temporary = tempfile.mkstemp(prefix='.riot-key-', suffix='.tmp', dir=folder)
    try:
        with os.fdopen(fd, 'wb') as out:
            out.write(encrypted)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temporary, folder / 'riot-api-key.dat')
    finally:
        if os.path.exists(temporary): os.unlink(temporary)


class RiotAPIError(Exception):
    def __init__(self, category, message, retry_after=None, *, http_status=None, url=None):
        super().__init__(message)
        self.category, self.retry_after = category, retry_after
        self.http_status = self.code = http_status
        self.url = url

    def diagnostic(self):
        return {'category': self.category, 'http_status': self.http_status, 'message': str(self),
                'url': self.url, 'retry_after_seconds': self.retry_after}


def safe_riot_url(route, path):
    """Retain the actual routing host and endpoint; omit account and match identifiers."""
    clean = re.sub(r'(/by-puuid/)[^/?]+', r'\1{puuid}', path)
    clean = re.sub(r'(/by-riot-id/)[^/?]+/[^/?]+', r'\1{gameName}/{tagLine}', clean)
    clean = re.sub(r'(/matches/)[A-Z0-9]+_[0-9]+', r'\1{matchId}', clean)
    return 'https://' + route + '.api.riotgames.com' + clean


def safe_riot_message(value, api_key, path):
    text = value if isinstance(value, str) else ''
    sensitive = [api_key, quote(api_key, safe='')]
    for match in re.finditer(r'/by-puuid/([^/?]+)|/by-riot-id/([^/?]+)/([^/?]+)', path):
        sensitive.extend(part for part in match.groups() if part)
    for part in sorted(set(sensitive), key=len, reverse=True):
        if part:
            for literal in {part, unquote(part)}:
                pattern = re.escape(literal)
                if len(literal) <= 2: pattern = r'(?<!\w)' + pattern + r'(?!\w)'
                text = re.sub(pattern, '[oculto]', text, flags=re.I)
    text = re.sub('RGAPI' + r'-[A-Za-z0-9_-]+', '[chave omitida]', text, flags=re.I)
    text = re.sub(r'(?i)((?:x-riot-token|authorization|api[_-]?key|token)\s*[:=]\s*)\S+', r'\1[oculto]', text)
    text = re.sub(r'(?<![A-Za-z0-9_-])[A-Za-z0-9_-]{32,}(?![A-Za-z0-9_-])', '[identificador omitido]', text)
    return ' '.join(text.split())[:400]


class RiotAPI:
    def __init__(self, key=None, opener=urlopen, clock=time.monotonic, timeout=8, proxy_url=None):
        self._key = key if key is not None else os.environ.get('RIOT_API_KEY', '')
        if proxy_url is not None:
            self._proxy_url = str(proxy_url).strip().rstrip('/')
        elif key is None:
            self._proxy_url = os.environ.get('RIOT_PROXY_URL', DEFAULT_RIOT_PROXY_URL).strip().rstrip('/')
        else:
            self._proxy_url = ''
        self._opener, self._clock, self._timeout = opener, clock, timeout
        self._cooldown_until = 0
        self._quotas = {}
        self._lock = threading.Lock()

    def has_local_key(self):
        with self._lock:
            return bool(isinstance(self._key, str) and self._key.strip())

    def status(self):
        with self._lock:
            now = self._clock()
            remaining = max([0, self._cooldown_until - now] +
                            [reset - now for reset, limit, used in self._quotas.values() if used >= limit])
            configured = bool((isinstance(self._key, str) and self._key.strip()) or self._proxy_url)
        return {'configured': configured, 'available': configured and remaining == 0,
                'retry_after_seconds': int(remaining + .999) if remaining else 0}

    @staticmethod
    def validate_key(key):
        if not isinstance(key, str) or len(key) > 256 or any(not 33 <= ord(c) <= 126 for c in key):
            raise ValueError('Chave inválida. Cole a chave sem espaços ou quebras de linha.')

    def set_key(self, key):
        self.validate_key(key)
        with self._lock:
            self._key = key

    @staticmethod
    def _method(path):
        if '/match/v5/matches/by-puuid/' in path: return 'match-ids'
        if '/match/v5/matches/' in path and path.endswith('/timeline'): return 'match-timeline'
        if '/match/v5/matches/' in path: return 'match-details'
        return path.split('?', 1)[0].split('/by-', 1)[0]

    @staticmethod
    def _rate_pairs(value):
        if not isinstance(value, str) or len(value) > 1024: return {}
        pairs = {}
        for part in value.split(',')[:8]:
            fields = part.strip().split(':')
            if len(fields) != 2 or not all(field.isdecimal() for field in fields): continue
            count, seconds = map(int, fields)
            if 0 <= count <= 100000000 and 1 <= seconds <= 86400: pairs[seconds] = count
        return pairs

    def _observe_rates(self, route, path, headers):
        with self._lock:
            now = self._clock()
            for label, scope in [('App', 'app'), ('Method', self._method(path))]:
                limits = self._rate_pairs(headers.get(f'X-{label}-Rate-Limit'))
                counts = self._rate_pairs(headers.get(f'X-{label}-Rate-Limit-Count'))
                for seconds, limit in limits.items():
                    if limit <= 0 or seconds not in counts: continue
                    key = (route, scope, seconds)
                    reset, _, used = self._quotas.get(key, (now + seconds, limit, 0))
                    if reset <= now: reset, used = now + seconds, 0
                    self._quotas[key] = (reset, limit, max(used, counts[seconds]))

    def _get(self, route, path, cancel=None):
        with self._lock:
            api_key = self._key
            proxy_url = self._proxy_url
        has_key = isinstance(api_key, str) and bool(api_key.strip())
        url = safe_riot_url(route, path)
        if not has_key and not proxy_url:
            raise RiotAPIError('missing_key', 'Configure a chave Riot API no aplicativo para consultar a Riot API.', url=url)
        if cancel is not None and cancel.is_set():
            raise RiotAPIError('cancelled', 'Consulta cancelada.', url=url)
        with self._lock:
            now = self._clock()
            keys = [key for key in self._quotas if key[0] == route and key[1] in ('app', self._method(path))]
            for key in keys:
                reset, limit, used = self._quotas[key]
                if reset <= now: self._quotas[key] = (now + key[2], limit, 0)
            remaining = max([0, self._cooldown_until - now] +
                            [self._quotas[key][0] - now for key in keys if self._quotas[key][2] >= self._quotas[key][1]])
            if remaining <= 0:
                for key in keys:
                    reset, limit, used = self._quotas[key]
                    self._quotas[key] = (reset, limit, used + 1)
        if remaining > 0:
            raise RiotAPIError('rate_limit', 'Pausa local para respeitar o limite da Riot API.', int(remaining + .999), url=url)
        if has_key:
            target_url = 'https://' + route + '.api.riotgames.com' + path
            headers = {'X-Riot-Token': api_key, 'Accept': 'application/json', 'User-Agent': 'SetupCoach/1.7.0'}
        else:
            target_url = proxy_url + '/' + route + path
            headers = {'Accept': 'application/json', 'User-Agent': 'SetupCoach/1.7.0'}
        request = Request(target_url, headers=headers)
        try:
            with self._opener(request, timeout=self._timeout) as response:
                self._observe_rates(route, path, getattr(response, 'headers', {}))
                limit = 8_000_000 if self._method(path) == 'match-timeline' else 2_000_000
                raw = response.read(limit + 1)
                if len(raw) > limit: raise RiotAPIError('invalid_response', 'Resposta da Riot API acima do limite local.', http_status=200, url=url)
        except HTTPError as exc:
            code = exc.code
            try: body = exc.read(8192) or b''
            except (OSError, ValueError): body = b''
            retry_header = exc.headers.get('Retry-After', '1') if exc.headers else '1'
            exc.close()
            try:
                payload = json.loads(body)
                remote = payload.get('status', {}).get('message') if isinstance(payload.get('status'), dict) else payload.get('message')
                remote = safe_riot_message(remote, api_key, path)
            except (ValueError, TypeError, AttributeError, UnicodeError): remote = ''
            try: phrase = HTTPStatus(code).phrase
            except ValueError: phrase = 'HTTP error'
            message = f'{phrase} - {remote}' if remote and remote.casefold() != phrase.casefold() else phrase
            if code == 403 and b'error code: 1010' in body.lower():
                raise RiotAPIError('client_blocked', 'Forbidden - A proteção da Riot bloqueou o aplicativo (Cloudflare 1010).', http_status=code, url=url) from None
            if code == 429:
                try: delay = max(1, int(retry_header))
                except (ValueError, TypeError): delay = 1
                with self._lock: self._cooldown_until = max(self._cooldown_until, self._clock() + delay)
                raise RiotAPIError('rate_limit', message, delay, http_status=code, url=url) from None
            category = {401: 'invalid_key', 403: 'forbidden', 404: 'not_found'}.get(code, 'unavailable' if code >= 500 else 'http_error')
            hints = {400:'Confira os parâmetros da consulta.', 401:'Chave ausente, inválida ou expirada.',
                     403:'Acesso recusado; a chave pode estar expirada ou sem permissão.', 404:'Registro não encontrado nesta rota.'}
            if not remote and code in hints: message += ' - ' + hints[code]
            raise RiotAPIError(category, message, http_status=code, url=url) from None
        except (TimeoutError, URLError, OSError) as exc:
            reason = exc.reason if isinstance(exc, URLError) else exc
            kind = 'Tempo de conexão esgotado' if isinstance(reason, TimeoutError) else 'Falha de conexão'
            detail = safe_riot_message(str(reason), api_key, path)
            raise RiotAPIError('offline', f'{kind}: {detail}' if detail else kind, url=url) from None
        if cancel is not None and cancel.is_set():
            raise RiotAPIError('cancelled', 'Consulta cancelada.', url=url)
        try: return json.loads(raw)
        except (ValueError, UnicodeError): raise RiotAPIError('invalid_response', 'A Riot retornou conteúdo que não é JSON válido.', http_status=200, url=url) from None

    def account_by_riot_id(self, riot_id, platform, cancel=None):
        """Official identity resolved with this key; callers must not substitute an LCU PUUID."""
        if platform not in PLATFORM_ROUTE or not isinstance(riot_id, str) or riot_id.count('#') != 1:
            raise RiotAPIError('invalid_input', 'Riot ID ou região inválida.')
        name, tag = riot_id.split('#')
        name, tag = name.strip(), tag.strip()
        if not name or not tag or len(name) > 48 or len(tag) > 16:
            raise RiotAPIError('invalid_input', 'Riot ID inválido.')
        # Account-V1 has americas/europe/asia routing; SEA accounts use asia here.
        route = 'asia' if PLATFORM_ROUTE[platform] == 'sea' else PLATFORM_ROUTE[platform]
        path = '/riot/account/v1/accounts/by-riot-id/' + quote(name, safe='') + '/' + quote(tag, safe='')
        data = self._get(route, path, cancel)
        if not isinstance(data, dict) or not isinstance(data.get('puuid'), str) or not _PUUID.fullmatch(data['puuid']):
            raise RiotAPIError('invalid_response', 'Identidade incompleta da Riot API.', http_status=200, url=safe_riot_url(route, path))
        game_name, tag_line = data.get('gameName'), data.get('tagLine')
        if (not isinstance(game_name, str) or not isinstance(tag_line, str)
                or game_name.strip().casefold() != name.casefold()
                or tag_line.strip().casefold() != tag.casefold()):
            raise RiotAPIError('conflict', 'A Riot API retornou uma identidade diferente; confirme antes de vincular.', http_status=200, url=safe_riot_url(route, path))
        return {'puuid': data['puuid'], 'riot_id': name + '#' + tag}

    def league_entries(self, puuid, platform, cancel=None):
        """League-V4, fixed platform route, returning only validated ranked queues."""
        if platform not in PLATFORM_ROUTE or not isinstance(puuid, str) or not _PUUID.fullmatch(puuid):
            raise RiotAPIError('invalid_input', 'Perfil sem PUUID confirmado.')
        data = self._get(platform.lower(), '/lol/league/v4/entries/by-puuid/' + quote(puuid, safe=''), cancel)
        if not isinstance(data, list) or len(data) > 100:
            raise RiotAPIError('invalid_response', 'Classificação inválida da Riot API.')
        allowed = RANKED_QUEUE_TYPES.values()
        tiers = {'IRON','BRONZE','SILVER','GOLD','PLATINUM','EMERALD','DIAMOND','MASTER','GRANDMASTER','CHALLENGER'}
        entries = {}
        for row in data:
            if not isinstance(row, dict): raise RiotAPIError('invalid_response', 'Classificação inválida.')
            queue = row.get('queueType')
            if queue not in allowed: continue
            if queue in entries or ('puuid' in row and row['puuid'] != puuid):
                raise RiotAPIError('conflict', 'Classificação ambígua ou de outra conta.')
            tier, division = row.get('tier'), row.get('rank')
            if tier not in tiers or division not in {'I','II','III','IV'}:
                raise RiotAPIError('invalid_response', 'Tier ou divisão inválida.')
            if any(type(row.get(key)) is not int or not 0 <= row[key] <= 1_000_000 for key in ('leaguePoints','wins','losses')):
                raise RiotAPIError('invalid_response', 'Contagem de classificação inválida.')
            entries[queue] = {'tier':tier, 'division':division, 'lp':row['leaguePoints'],
                              'wins':row['wins'], 'losses':row['losses']}
            series = row.get('miniSeries')
            if isinstance(series, dict) and all(type(series.get(k)) is int and 0 <= series[k] <= 100 for k in ('wins','losses','target')):
                progress = series.get('progress')
                if isinstance(progress, str) and re.fullmatch(r'[WLN]{0,20}', progress):
                    entries[queue]['series'] = {'wins':series['wins'], 'losses':series['losses'], 'target':series['target'], 'progress':progress}
        return entries

    def champion_mastery(self, puuid, platform, cancel=None, all_champions=False):
        """Champion-Mastery-V4 by PUUID, bounded to the champion catalog."""
        if platform not in PLATFORM_ROUTE or not isinstance(puuid,str) or not _PUUID.fullmatch(puuid):
            raise RiotAPIError('invalid_input','Perfil sem PUUID confirmado.')
        path='/lol/champion-mastery/v4/champion-masteries/by-puuid/'+quote(puuid,safe='')
        rows=self._get(platform.lower(),path if all_champions else path+'/top?count=3',cancel)
        if not isinstance(rows,list) or len(rows)>(500 if all_champions else 3): raise RiotAPIError('invalid_response','Maestria inválida.')
        result=[];seen=set()
        for row in rows:
            if not isinstance(row,dict) or ('puuid' in row and row['puuid'] != puuid): raise RiotAPIError('invalid_response','Maestria inválida.')
            champion,level,points=row.get('championId'),row.get('championLevel'),row.get('championPoints')
            if any(type(value) is not int or not 0<=value<=2_147_483_647 for value in (champion,level,points)) or champion==0 or champion in seen:
                raise RiotAPIError('invalid_response','Maestria inválida.')
            seen.add(champion)
            def optional(key):
                value=row.get(key)
                return value if type(value) is int and 0<=value<=9_999_999_999_999 else None
            result.append({'champion_id':champion,'level':level,'points':points,'last_played':optional('lastPlayTime'),
                           'points_to_next':optional('championPointsUntilNextLevel'),'tokens':optional('tokensEarned')})
        return sorted(result,key=lambda row:(-row['points'],row['champion_id']))

    def summoner_by_puuid(self, puuid, platform, cancel=None):
        """Read only the fields needed for a profile icon from Summoner-V4."""
        if platform not in PLATFORM_ROUTE or not isinstance(puuid, str) or not _PUUID.fullmatch(puuid):
            raise RiotAPIError('invalid_input', 'Perfil sem PUUID confirmado.')
        data = self._get(platform.lower(), '/lol/summoner/v4/summoners/by-puuid/' + quote(puuid, safe=''), cancel)
        if not isinstance(data, dict) or type(data.get('profileIconId')) is not int or not 0 <= data['profileIconId'] <= 9999999:
            raise RiotAPIError('invalid_response', 'Ícone de perfil inválido na resposta da Riot API.')
        if 'puuid' in data and data['puuid'] != puuid:
            raise RiotAPIError('conflict', 'A Riot API retornou uma conta diferente.')
        level = data.get('summonerLevel')
        if type(level) is not int or not 0 <= level <= 1000000:
            level = None
        return {'profile_icon_id': data['profileIconId'], 'summoner_level': level}

    def match_ids(self, puuid, platform, start=0, count=20, cancel=None, end_time=None):
        if platform not in PLATFORM_ROUTE or not isinstance(puuid, str) or not _PUUID.fullmatch(puuid):
            raise RiotAPIError('invalid_input', 'Perfil sem PUUID confirmado.')
        if type(start) is not int or type(count) is not int or start < 0 or not 1 <= count <= 100:
            raise RiotAPIError('invalid_input', 'Janela de partidas inválida.')
        if end_time is not None and (type(end_time) is not int or end_time <= 0):
            raise RiotAPIError('invalid_input', 'Limite temporal inválido.')
        route = PLATFORM_ROUTE[platform]
        path = '/lol/match/v5/matches/by-puuid/' + quote(puuid, safe='') + '/ids?start=' + str(start) + '&count=' + str(count)
        if end_time is not None: path += '&endTime=' + str(end_time)
        rows = self._get(route, path, cancel)
        if not isinstance(rows, list) or len(rows) > count or any(not isinstance(x, str) or not _MATCH_ID.fullmatch(x) for x in rows):
            raise RiotAPIError('invalid_response', 'Lista de partidas inválida da Riot API.')
        return rows

    def match(self, match_id, platform, cancel=None):
        if platform not in PLATFORM_ROUTE or not isinstance(match_id, str) or not _MATCH_ID.fullmatch(match_id):
            raise RiotAPIError('invalid_input', 'Identificador de partida inválido.')
        route = PLATFORM_ROUTE.get(match_id.split('_', 1)[0])
        if route is None: raise RiotAPIError('invalid_input', 'Plataforma da partida inválida.')
        data = self._get(route, '/lol/match/v5/matches/' + quote(match_id, safe=''), cancel)
        if not isinstance(data, dict) or data.get('metadata', {}).get('matchId') != match_id or not isinstance(data.get('info'), dict):
            raise RiotAPIError('invalid_response', 'Detalhes de partida inválidos da Riot API.')
        return data

    def match_timeline(self, region, match_id, cancel=None):
        if region not in PLATFORM_ROUTE or not isinstance(match_id, str) or not _MATCH_ID.fullmatch(match_id):
            return None
        route = PLATFORM_ROUTE.get(match_id.split('_', 1)[0])
        if route is None:
            return None
        try:
            data = self._get(route, '/lol/match/v5/matches/' + quote(match_id, safe='') + '/timeline', cancel)
        except RiotAPIError:
            return None
        metadata = data.get('metadata') if isinstance(data, dict) else None
        info = data.get('info') if isinstance(data, dict) else None
        if isinstance(metadata, dict) and metadata.get('matchId') == match_id and isinstance(info, dict):
            return data if isinstance(info.get('frames'), list) and info['frames'] else None
        return None
