"""Per-account profile icons: bounded background refresh and private disk cache."""
import base64
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import ssl
import tempfile
import threading
import time
from urllib.parse import urlsplit
from item_assets import _item_png_valid
from riot_api import PLATFORM_ROUTE, RiotAPIError

_VERSION = re.compile(r'[1-9][0-9]{0,3}\.[0-9]{1,3}\.[0-9]{1,3}\Z')
_PUUID = re.compile(r'[A-Za-z0-9_-]{20,128}\Z')
_REFRESH = 86400
_RETRY = 300
_MAX_IMAGE = 262144

class ProfileIconCache:
    def __init__(self, directory, api, resolve, fetch=None, clock=time.time):
        self.directory = Path(directory) / 'game-assets' / 'profile-icons'
        self.api, self.resolve = api, resolve
        self.fetch, self.clock = fetch or self._fetch, clock
        self.lock = threading.RLock()
        self.running = set()
        self.retry = {}
        self.diagnostics = {}
        self.stages = {}
        self.failed_stages = {}
        self.credential_generation = 0
        self.closed = False

    @staticmethod
    def _fetch(url, limit):
        target = urlsplit(url)
        if target.scheme != 'https' or target.netloc != 'ddragon.leagueoflegends.com' or target.query or target.fragment:
            raise ValueError('Origem de imagem inválida.')
        if target.path != '/api/versions.json' and not re.fullmatch(r'/cdn/[1-9][0-9]{0,3}\.[0-9]{1,3}\.[0-9]{1,3}/img/profileicon/[0-9]{1,7}\.png', target.path):
            raise ValueError('Caminho de imagem inválido.')
        connection = http.client.HTTPSConnection(target.netloc, timeout=8, context=ssl.create_default_context())
        try:
            connection.request('GET', target.path)
            response = connection.getresponse()
            if response.status != 200: raise ValueError('Recurso de perfil indisponível.')
            data = response.read(limit + 1)
            if len(data) > limit: raise ValueError('Resposta de imagem acima do limite.')
            return data
        finally:
            connection.close()

    @staticmethod
    def _key(puuid, platform):
        if platform not in PLATFORM_ROUTE or not isinstance(puuid, str) or not _PUUID.fullmatch(puuid):
            return None
        return hashlib.sha256((platform + ':' + puuid).encode('ascii')).hexdigest()

    def _read(self, key):
        try:
            raw = (self.directory / (key + '.json')).read_bytes()
            if len(raw) > 400000: return None
            row = json.loads(raw)
            data = base64.b64decode(row['image'], validate=True)
            if len(data) > _MAX_IMAGE or not _item_png_valid(data, max_dimension=512): return None
            icon = row['profile_icon_id']
            if type(icon) is not int or not 0 <= icon <= 9999999: return None
            updated = row['updated']
            if type(updated) not in (int, float) or not 0 < updated <= self.clock() + 300: return None
            level = row.get('summoner_level')
            if type(level) is not int or not 0 <= level <= 1000000: level = None
            checked = row.get('level_checked', 0)
            if type(checked) not in (int,float) or not 0 <= checked <= self.clock()+300: checked = 0
            return {'image':'data:image/png;base64,'+row['image'], 'profile_icon_id':icon,
                    'summoner_level':level, 'updated':updated, 'level_checked':checked}
        except (OSError, ValueError, KeyError, TypeError): return None

    def _write(self, key, row):
        self.directory.mkdir(parents=True, exist_ok=True)
        fd, path = tempfile.mkstemp(dir=self.directory, prefix='.profile-icon-', suffix='.tmp')
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as stream:
                json.dump(row, stream, ensure_ascii=True, allow_nan=False)
                stream.flush(); os.fsync(stream.fileno())
            os.replace(path, self.directory / (key + '.json'))
        finally:
            if os.path.exists(path): os.unlink(path)

    def get(self, profile):
        if not isinstance(profile, dict): return {'state':'empty'}
        key = self._key(profile.get('puuid'), profile.get('region'))
        cached = self._read(key) if key else None
        job = profile.get('id')
        with self.lock:
            now = self.clock()
            need = not cached or now - cached['updated'] >= _REFRESH or (cached['summoner_level'] is None and now-cached['level_checked'] >= _REFRESH)
            if (need and not self.closed and job and job not in self.running
                    and now >= self.retry.get(job, 0) and self.api.status()['configured']):
                self.running.add(job)
                self.stages[job] = 'consulta_iniciada'
                threading.Thread(target=self._worker, args=(dict(profile), self.credential_generation), daemon=True, name='profile-icon').start()
            pending = job in self.running
        return {'state':'loading' if pending else ('ready' if cached else 'unavailable'),
                'stage':self.stages.get(job, 'cache_disponivel' if cached else ('chave_indisponivel' if not self.api.status()['configured'] else 'aguardando')),
                'retry_after_seconds': max(0, int(self.retry.get(job, 0) - now + .999)),
                'diagnostic':self.diagnostics.get(job, ''),
                'failed_stage':self.failed_stages.get(job, ''), **(cached or {})}

    def _worker(self, profile, generation):
        job = profile['id']
        try:
            puuid = profile.get('puuid')
            if not self._key(puuid, profile.get('region')):
                result = self.api.account_by_riot_id(profile['riot_id'], profile['region'])
                puuid = result['puuid']
                if not self.resolve(profile, puuid): return
            key = self._key(puuid, profile['region'])
            if not key: return
            summoner = self.api.summoner_by_puuid(puuid, profile['region'])
            # Preserve a successfully received level even when the image source fails later.
            cached = self._read(key)
            if cached and type(summoner.get('summoner_level')) is int:
                self._write(key, {'profile_icon_id':cached['profile_icon_id'], 'summoner_level':summoner['summoner_level'],
                                  'updated':cached['updated'], 'level_checked':self.clock(), 'image':cached['image'].split(',',1)[1]})
            with self.lock: self.stages[job] = 'icone_identificado'
            versions = json.loads(self.fetch('https://ddragon.leagueoflegends.com/api/versions.json', 50000))
            version = versions[0] if isinstance(versions, list) and versions else None
            if not isinstance(version, str) or not _VERSION.fullmatch(version): raise ValueError('Versão Data Dragon inválida.')
            with self.lock: self.stages[job] = 'versao_identificada'
            icon = summoner['profile_icon_id']
            if type(icon) is not int or not 0 <= icon <= 9999999: raise ValueError('Identificador de ícone inválido.')
            url = f'https://ddragon.leagueoflegends.com/cdn/{version}/img/profileicon/{icon}.png'
            data = self.fetch(url, _MAX_IMAGE)
            if len(data) > _MAX_IMAGE or not _item_png_valid(data, max_dimension=512): raise ValueError('Imagem de perfil inválida.')
            with self.lock: self.stages[job] = 'imagem_validada'
            level = summoner['summoner_level'] if summoner['summoner_level'] is not None else (cached['summoner_level'] if cached else None)
            row = {'profile_icon_id':icon, 'summoner_level':level, 'level_checked':self.clock(),
                   'updated':self.clock(), 'image':base64.b64encode(data).decode('ascii')}
            if not self.closed: self._write(key, row)
            with self.lock:
                self.diagnostics.pop(job, None)
                self.failed_stages.pop(job, None)
                self.retry.pop(job, None)
                self.stages[job] = 'imagem_armazenada'
        except Exception as error:
            category = error.category if isinstance(error, RiotAPIError) else 'image_or_network'
            with self.lock:
                if generation == self.credential_generation or category == 'rate_limit':
                    self.retry[job] = self.clock() + _RETRY
                    self.diagnostics[job] = category
                    self.failed_stages[job] = self.stages.get(job, 'aguardando')
                    self.stages[job] = 'falha'
        finally:
            with self.lock: self.running.discard(job)

    def diagnostic_status(self, profile):
        """Snapshot without triggering downloads or exposing profile identifiers."""
        if not isinstance(profile, dict): return {'profile_selected':False}
        key = self._key(profile.get('puuid'), profile.get('region'))
        cached = self._read(key) if key else None
        job = profile.get('id')
        with self.lock:
            return {'profile_selected':True, 'puuid_valid':bool(key),
                    'key_configured':bool(self.api.status()['configured']),
                    'cache_valid':bool(cached), 'level_available':bool(cached and cached['summoner_level'] is not None), 'running':job in self.running,
                    'stage':self.stages.get(job, 'cache_disponivel' if cached else 'aguardando'),
                    'error':self.diagnostics.get(job, ''),
                    'failed_stage':self.failed_stages.get(job, ''),
                    'retry_after_seconds':max(0,int(self.retry.get(job,0)-self.clock()+.999))}

    def credentials_updated(self):
        """Only authentication failures may be retried immediately with a new key."""
        with self.lock:
            self.credential_generation += 1
            for job, category in list(self.diagnostics.items()):
                if category in ('invalid_key', 'forbidden'):
                    self.retry.pop(job, None)
                    self.diagnostics.pop(job, None)
                    self.failed_stages.pop(job, None)
                    self.stages[job] = 'aguardando'

    def close(self):
        with self.lock: self.closed = True
