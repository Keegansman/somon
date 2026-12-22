"""Local credentials and HTTPS client for the fixed SOMON AI routes."""

import copy
from datetime import datetime, timezone
import http.client
import json
import os
import re
import threading
import time
from urllib.parse import urlsplit
import uuid


DEFAULT_SOMON_AI_URL = 'https://somon-ai-proxy.setup-pro.workers.dev'
CLIENT_FILE = 'ai_client.json'
MAX_PAYLOAD = 24 * 1024
ROUTES = frozenset({'match-review', 'evolution-plan', 'situational-build', 'coach-chat', 'ingame-tip'})
CODE = re.compile(r'[\x21-\x2b\x2d-\x7e]{1,256}')
TIERS = frozenset({'normal', 'vip', 'admin'})
ERRORS = {
    400: 'O Coach IA recusou os dados da consulta. Revise os campos enviados.',
    401: 'Código de acesso inválido ou revogado.',
    403: 'O seu nível de acesso não permite esta consulta do Coach IA.',
    413: 'A consulta excede o limite de 24 KiB do Coach IA.',
    429: 'Aguarde antes de fazer outra consulta ou confira a cota do Coach IA.',
    502: 'O provedor do Coach IA não devolveu uma resposta utilizável.',
    503: 'O Coach IA está pausado, indisponível ou com o limite global atingido.',
    504: 'O Coach IA demorou para responder. Tente novamente em instantes.',
}
WORKER_MESSAGES = frozenset({
    'Só posso ajudar com análises, builds e evolução no League of Legends.',
    'Você atingiu seu limite diário. As consultas voltam à meia-noite UTC.',
    'Aguarde alguns segundos antes de pedir outra consulta nesta opção.',
    'A cota do Gemini está ocupada. Tente novamente mais tarde.',
    'Limite diário global atingido; volta à meia-noite UTC.',
    'O Coach IA está pausado no momento. Tente novamente mais tarde.',
})


class SomonAIError(Exception):
    def __init__(self, status, message=None, *, retry_after_seconds=None, quota=None, elapsed_seconds=None):
        super().__init__(message or ERRORS.get(status, ERRORS[503]))
        self.status = status
        self.retry_after_seconds = retry_after_seconds
        self.quota = quota
        self.elapsed_seconds = elapsed_seconds


def _utc(value):
    try:
        when = datetime.fromisoformat(value)
        return when.astimezone(timezone.utc) if when.tzinfo else None
    except (TypeError, ValueError, OverflowError):
        return None


def _quota(value):
    if not isinstance(value, dict):
        return None
    tier = value.get('tier')
    reset = _utc(value.get('reset_utc'))
    if not isinstance(tier, str) or tier not in TIERS or not reset:
        return None
    keys = ('used_today', 'daily_limit', 'remaining_today', 'cooldown_seconds')
    return {'tier': tier, 'reset_utc': reset.isoformat(),
            **{key: value[key] if type(value.get(key)) is int and 0 <= value[key] <= 86_400 else None
               for key in keys}}


def _label(value, pattern, code):
    return value if isinstance(value, str) and re.fullmatch(pattern, value) and value != code else None


class SomonAIClient:
    def __init__(self, store, version, *, connect=http.client.HTTPSConnection):
        self.store = store
        self.version = version
        self._connect = connect
        self._lock = threading.RLock()
        self._cache = None
        self._cached_at = float('-inf')
        saved = self.store.read(CLIENT_FILE, {})
        saved = saved if isinstance(saved, dict) else {}
        try:
            identity = uuid.UUID(saved['install_id'])
            self._install_id = str(identity) if identity.version == 4 and identity.variant == uuid.RFC_4122 else None
        except (KeyError, TypeError, ValueError, AttributeError):
            self._install_id = None
        code = saved.get('access_code')
        self._access_code = code if isinstance(code, str) and CODE.fullmatch(code) else ''

    def access_status(self):
        with self._lock:
            code = self._access_code
            hint = ('••••-' + code[-4:]) if len(code) >= 6 else '••••'
            return {'has_access_code': bool(code), 'access_code_hint': hint if code else None}

    def _save(self, code):
        install_id = self._install_id or str(uuid.uuid4())
        if not self.store.write(CLIENT_FILE, {'install_id': install_id, 'access_code': code}):
            raise SomonAIError(500, 'Não foi possível salvar as preferências do Coach IA neste computador.')
        self._install_id, self._access_code = install_id, code

    @staticmethod
    def _target():
        try:
            url = urlsplit(os.environ.get('SOMON_AI_URL') or DEFAULT_SOMON_AI_URL)
            if (url.scheme == 'https' and url.hostname and url.username is None and url.password is None
                    and url.path in ('', '/') and not (url.query or url.fragment)
                    and not any(char.isspace() or char == '\\' for char in url.netloc)):
                return url.hostname, url.port
        except ValueError:
            pass
        raise SomonAIError(503, 'O endereço do Coach IA deve ser uma origem HTTPS válida.')

    def _request(self, route, code, body=None):
        host, port = self._target()
        headers = {'X-Somon-Client': 'SOMON', 'X-Somon-Version': self.version,
                   'X-Somon-Install-Id': self._install_id, 'Accept': 'application/json',
                   'User-Agent': 'SOMON/' + self.version}
        if code:
            headers['X-Somon-Access-Code'] = code
        if body is not None:
            headers['Content-Type'] = 'application/json; charset=utf-8'
        started = time.perf_counter()
        try:
            # HTTPSConnection verifies peer certificates by default and never follows redirects.
            connection = self._connect(host, port=port, timeout=6 if body is None else 55)
            try:
                connection.request('GET' if body is None else 'POST', '/v1/' + route, body=body, headers=headers)
                with connection.getresponse() as response:
                    status, retry = response.status, response.getheader('Retry-After')
                    raw = response.read(128 * 1024 + 1)
            finally:
                connection.close()
        except TimeoutError:
            raise SomonAIError(504) from None
        except (OSError, http.client.HTTPException, ValueError):
            raise SomonAIError(503, 'Sem conexão com o Coach IA. Verifique a internet e tente novamente.') from None
        elapsed = round(time.perf_counter() - started, 3)
        try:
            result = json.loads(raw) if len(raw) <= 128 * 1024 else None
        except (ValueError, RecursionError):
            result = None
        result = result if isinstance(result, dict) else {}
        quota = _quota(result.get('quota'))
        if status != 200 or result.get('ok') is not True:
            if status == 200 or 300 <= status < 400:
                status = 502
            delay = result.get('retry_after_seconds')
            if delay is None and retry and re.fullmatch(r'[0-9]{1,5}', retry):
                delay = int(retry)
            message = result.get('error')
            message = message if isinstance(message, str) and message in WORKER_MESSAGES else None
            raise SomonAIError(status, message, retry_after_seconds=delay if type(delay) is int and 0 < delay <= 86_400 else None,
                               quota=quota, elapsed_seconds=elapsed)
        return result, quota, elapsed

    def _read_status(self, code):
        raw, quota, elapsed = self._request('status', code)
        if not quota or type(raw.get('enabled')) is not bool or type(raw.get('available')) is not bool:
            raise SomonAIError(502, elapsed_seconds=elapsed)
        return {'online': True, 'enabled': raw['enabled'], 'available': raw['available'],
                'provider': _label(raw.get('provider'), r'gemini', code),
                'model': _label(raw.get('model'), r'gemini-[a-z0-9][a-z0-9.-]{0,60}', code),
                'quota': quota, 'elapsed_seconds': elapsed}

    def _remember(self, snapshot):
        self._cache = snapshot
        self._cached_at = time.monotonic()
        return copy.deepcopy(snapshot)

    def status(self, force=False, access_code_override=None):
        if access_code_override is not None and (not isinstance(access_code_override, str)
                                                 or (access_code_override and not CODE.fullmatch(access_code_override))):
            raise SomonAIError(400, 'Use um código de até 256 caracteres, sem espaços ou vírgulas.')
        with self._lock:
            if not self._install_id:
                self._save(self._access_code)
            if access_code_override is not None:
                return self._read_status(access_code_override)
            if not force and self._cache and time.monotonic() - self._cached_at < 45:
                if _utc(self._cache['quota']['reset_utc']) > datetime.now(timezone.utc):
                    return copy.deepcopy(self._cache)
            try:
                return self._remember(self._read_status(self._access_code))
            except SomonAIError:
                self._cache = None
                raise

    def set_access_code(self, code):
        if not isinstance(code, str) or (code and not CODE.fullmatch(code)):
            raise SomonAIError(400, 'Use um código de até 256 caracteres, sem espaços ou vírgulas.')
        with self._lock:
            if not code:
                self._save('')
                self._cache = None
                return self.status(force=True)
            snapshot = self.status(force=True, access_code_override=code)
            if snapshot['quota']['tier'] not in ('vip', 'admin'):
                raise SomonAIError(401)
            self._save(code)
            return self._remember(snapshot)

    def _update_quota(self, quota, *, unavailable=False):
        if self._cache and quota and quota['used_today'] is not None:
            self._cache['quota'] = {**quota, 'cooldown_seconds': self._cache['quota']['cooldown_seconds']}
            if quota['remaining_today'] == 0 or unavailable:
                self._cache['available'] = False

    def call(self, route, payload):
        if not isinstance(route, str) or route not in ROUTES or not isinstance(payload, dict):
            raise SomonAIError(400)
        try:
            body = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8')
        except (ValueError, TypeError, RecursionError):
            raise SomonAIError(400) from None
        if len(body) > MAX_PAYLOAD:
            raise SomonAIError(413)
        with self._lock:
            if not self._install_id:
                self._save(self._access_code)
            try:
                result, quota, elapsed = self._request(route, self._access_code, body)
            except SomonAIError as exc:
                if exc.status == 401:
                    self._cache = None
                self._update_quota(exc.quota, unavailable=exc.status == 503)
                raise
            self._update_quota(quota)
            answer = {key: result[key] for key in ('data', 'reply') if key in result}
            duration = result.get('elapsed_seconds')
            return {'ok': True, **answer, 'elapsed_seconds': duration if type(duration) in (int, float) and 0 <= duration <= 120 else elapsed,
                    'request_elapsed_seconds': elapsed, 'quota': quota,
                    'provider': _label(result.get('provider'), r'gemini', self._access_code),
                    'model': _label(result.get('model'), r'gemini-[a-z0-9][a-z0-9.-]{0,60}', self._access_code)}
