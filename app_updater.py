"""Check the official SOMON release channel and stage verified Windows updates."""

import base64
from dataclasses import dataclass
from datetime import date, datetime, timezone
import hashlib
import hmac
import http.client
import json
import os
from pathlib import Path
import re
import stat
import subprocess
from threading import Event, Lock, Thread
import time
from urllib.error import HTTPError
from urllib.parse import unquote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


RELEASES_URL = 'https://github.com/Keegansman/somon/releases'
LATEST_URL = RELEASES_URL + '/latest/download/latest.json'
_HOSTS = {'github.com', 'objects.githubusercontent.com', 'release-assets.githubusercontent.com'}
_NO_RELEASE = 'Você já está na versão mais recente (nenhuma release mais nova publicada).'
_MAX_MANIFEST = 64 * 1024
_MAX_INSTALLER = 512 * 1024 * 1024
_BLOCK = 256 * 1024
_BUSY = {'checking', 'downloading', 'applying'}
_MATCH_MESSAGE = 'Aplique a atualização depois de terminar a partida real.'


class UpdateError(ValueError):
    pass


def version_tuple(version):
    if not isinstance(version, str) or not re.fullmatch(r'(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}', version):
        raise UpdateError('O canal de atualizações informou uma versão inválida.')
    return tuple(map(int, version.split('.')))


def _trusted_url(url):
    if (not isinstance(url, str) or not 1 <= len(url) <= 8192
            or '\\' in url or any(character.isspace() or ord(character) < 32 for character in url)):
        raise UpdateError('O canal de atualizações informou um endereço inválido.')
    target = urlsplit(url)
    if target.scheme != 'https' or target.netloc.lower() not in _HOSTS or target.fragment:
        raise UpdateError('O canal de atualizações informou um endereço fora do GitHub.')
    return target


class _ReleaseRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _trusted_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


@dataclass(frozen=True)
class _Release:
    version: str
    url: str
    sha256: str
    notes: str
    published_at: str

    @classmethod
    def from_json(cls, raw):
        try:
            if len(raw) > _MAX_MANIFEST:
                raise ValueError()
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError()
            version, url, digest = (data[field] for field in ('version', 'url', 'sha256'))
            version_tuple(version)
            target = _trusted_url(url)
            if target.hostname == 'github.com':
                path = unquote(target.path)
                if not re.fullmatch(r'/Keegansman/somon/releases/download/[^/]+/[^/]+\.exe', path, re.I):
                    raise UpdateError('O instalador precisa ser um arquivo da Release oficial do SOMON.')
            if not isinstance(digest, str) or not re.fullmatch(r'[0-9a-fA-F]{64}', digest):
                raise UpdateError('O canal de atualizações informou um SHA-256 inválido.')
            notes, published_at = data.get('notes', ''), data.get('published_at', '')
            if not isinstance(notes, str) or len(notes) > 4000 or not isinstance(published_at, str):
                raise ValueError()
            if published_at and date.fromisoformat(published_at).isoformat() != published_at:
                raise ValueError()
            return cls(version, url, digest.lower(), notes.strip(), published_at)
        except UpdateError:
            raise
        except (KeyError, ValueError, TypeError, RecursionError):
            raise UpdateError('O arquivo latest.json da Release não pôde ser lido.') from None


def _plain_path(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
        raise UpdateError('A pasta de atualizações contém um atalho de arquivo ou pasta.')


def _has_hash(path, expected):
    _plain_path(path)
    if not path.is_file() or not 0 < path.stat().st_size <= _MAX_INSTALLER:
        return False
    with path.open('rb') as stream:
        return hmac.compare_digest(hashlib.file_digest(stream, 'sha256').hexdigest(), expected)


_INSTALL_AFTER_EXIT = r"""
$ErrorActionPreference = 'Stop'
try {
    $backend = Get-Process -Id ([int]$env:SOMON_UPDATE_PID) -ErrorAction SilentlyContinue
    if ($backend -and -not $backend.WaitForExit(60000)) {
        throw 'O SOMON ainda está encerrando. Reabra o aplicativo e tente novamente.'
    }
    $launcher = Get-Process -Id ([int]$env:SOMON_UPDATE_PARENT_PID) -ErrorAction SilentlyContinue
    if ($launcher -and $launcher.Path -eq $env:SOMON_UPDATE_LAUNCHER -and -not $launcher.WaitForExit(15000)) {
        throw 'O iniciador do SOMON ainda está aberto. Reabra o aplicativo e tente novamente.'
    }
    if ($env:SOMON_UPDATE_EVENT) {
        try {
            $event = [System.Threading.EventWaitHandle]::OpenExisting($env:SOMON_UPDATE_EVENT)
            try { [void]$event.Set() } finally { $event.Dispose() }
        } catch [System.Threading.WaitHandleCannotBeOpenedException] {}
    }
    $deadline = [DateTime]::UtcNow.AddSeconds(20)
    while ($true) {
        try { $desktop = [System.Threading.Mutex]::OpenExisting('Local\SetupCoach.Desktop') }
        catch [System.Threading.WaitHandleCannotBeOpenedException] { break }
        $desktop.Dispose()
        if ([DateTime]::UtcNow -ge $deadline) {
            throw 'Feche as outras janelas do SOMON antes de tentar instalar novamente.'
        }
        Start-Sleep -Milliseconds 200
    }
    $path = $env:SOMON_UPDATE_INSTALLER
    # Hold a read handle through process creation so the verified file cannot be replaced.
    $file = [System.IO.File]::Open($path, 'Open', 'Read', 'Read')
    try {
        $sha = [System.Security.Cryptography.SHA256]::Create()
        try { $digest = [BitConverter]::ToString($sha.ComputeHash($file)).Replace('-', '') }
        finally { $sha.Dispose() }
        if ($digest -ne $env:SOMON_UPDATE_SHA256) { throw 'O SHA-256 do instalador mudou. Baixe novamente.' }
        $start = New-Object System.Diagnostics.ProcessStartInfo
        $start.FileName = $path
        $start.WorkingDirectory = [System.IO.Path]::GetDirectoryName($path)
        $start.UseShellExecute = $false
        $process = [System.Diagnostics.Process]::Start($start)
        if ($null -eq $process) { throw 'Não foi possível abrir o instalador.' }
        $process.Dispose()
    } finally { $file.Dispose() }
} catch {
    Add-Type -AssemblyName System.Windows.Forms
    [void][System.Windows.Forms.MessageBox]::Show($_.Exception.Message, 'Atualização do SOMON')
    exit 1
}
"""


def _launch_after_exit(path, digest, desktop_event):
    powershell = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    environment = dict(os.environ, SOMON_UPDATE_PID=str(os.getpid()), SOMON_UPDATE_PARENT_PID=str(os.getppid()),
                       SOMON_UPDATE_INSTALLER=str(path), SOMON_UPDATE_SHA256=digest, SOMON_UPDATE_EVENT=desktop_event,
                       SOMON_UPDATE_LAUNCHER=str(Path(__file__).resolve().parent / 'desktop/SetupCoach.exe'))
    encoded = base64.b64encode(_INSTALL_AFTER_EXIT.encode('utf-16-le')).decode('ascii')
    subprocess.Popen([str(powershell), '-NoLogo', '-NoProfile', '-NonInteractive', '-EncodedCommand', encoded],
                     env=environment, cwd=path.parent, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True,
                     creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)


class AppUpdater:
    def __init__(self, current_version, data_directory, *, in_match=lambda: False, stop_event=None, opener=None):
        self.current_version = current_version
        self._current = version_tuple(current_version)
        self._directory = Path(data_directory).resolve() / 'updates'
        self._in_match = in_match
        self._stop = stop_event if stop_event is not None else Event()
        self._opener = opener if opener is not None else build_opener(_ReleaseRedirects())
        self._lock = Lock()
        self._release = self._verified = None
        self._state = 'idle'
        self._message = self._error = self._checked_at = None
        self._downloaded = self._total = 0

    def status(self):
        with self._lock:
            release = self._release
            downloaded, total = self._downloaded, self._total
            return {
                'state': self._state,
                'current_version': self.current_version,
                'latest_version': release.version if release else None,
                'update_available': bool(release and version_tuple(release.version) > self._current),
                'notes': release.notes if release else '',
                'published_at': release.published_at if release else '',
                'checked_at': self._checked_at,
                'error': self._error,
                'message': self._message,
                'downloaded_bytes': downloaded,
                'total_bytes': total,
                'progress_pct': min(100, int(downloaded * 100 / total)) if total else 0,
                'can_install': os.name == 'nt',
            }

    def _set_state(self, state, *, message=None, error=None):
        self._state, self._message, self._error = state, message, error

    def _begin_check(self):
        with self._lock:
            if self._state in _BUSY or self._stop.is_set():
                return False
            self._set_state('checking')
            return True

    def check(self):
        if self._begin_check():
            self._check_release()
        return self.status()

    def start_check(self):
        if self._begin_check():
            self._start_worker(self._check_release, 'somon-update-check')
        return self.status()

    def check_after_start(self, delay=20):
        def run():
            if self._stop.wait(delay):
                return
            while self._in_match():
                if self._stop.wait(5):
                    return
            with self._lock:
                if self._state != 'idle' or self._stop.is_set():
                    return
                self._set_state('checking')
            self._check_release()

        self._start_worker(run, 'somon-update-startup')

    def _start_worker(self, target, name, *args):
        try:
            Thread(target=target, args=args, name=name, daemon=True).start()
        except RuntimeError:
            with self._lock:
                self._set_state('error', error='Não foi possível iniciar a atualização. Tente novamente.')

    def _open(self, url, accept, timeout):
        _trusted_url(url)
        return self._opener.open(Request(url, headers={'User-Agent': 'SOMON/' + self.current_version,
                                                       'Accept': accept}), timeout=timeout)

    def _check_release(self):
        release, error = None, None
        try:
            with self._open(LATEST_URL, 'application/json', 6) as response:
                _trusted_url(response.geturl())
                release = _Release.from_json(response.read(_MAX_MANIFEST + 1))
        except HTTPError as exc:
            exc.close()
            if exc.code != 404:
                error = 'Não foi possível consultar as Releases do SOMON no GitHub.'
        except UpdateError as exc:
            error = str(exc)
        except (OSError, http.client.HTTPException, ValueError):
            error = 'Não foi possível consultar as Releases do SOMON. Tente novamente.'
        with self._lock:
            self._checked_at = datetime.now(timezone.utc).isoformat(timespec='seconds')
            if error:
                self._set_state('error', error=error)
                return
            self._release = release
            if release and version_tuple(release.version) > self._current:
                if self._verified == (release.version, release.sha256):
                    self._set_state('ready_to_install')
                else:
                    self._downloaded = self._total = 0
                    self._set_state('available')
            else:
                self._verified = None
                self._downloaded = self._total = 0
                self._set_state('up_to_date', message=_NO_RELEASE)

    def _installer(self, release):
        return self._directory / f'SOMON-Setup-{release.version}.exe'

    def start_download(self):
        with self._lock:
            start = self._state != 'downloading'
            if start:
                release = self._release
                if (self._state in _BUSY or self._stop.is_set() or not release
                        or version_tuple(release.version) <= self._current):
                    raise UpdateError('Verifique se há uma versão nova antes de baixar.')
                self._downloaded = self._total = 0
                self._verified = None
                self._set_state('downloading')
        if start:
            self._start_worker(self._download, 'somon-update-download', release)
        return self.status()

    def _download(self, release):
        installer = self._installer(release)
        part = installer.with_suffix('.exe.part')
        size, error = 0, None
        try:
            _plain_path(self._directory)
            self._directory.mkdir(parents=True, exist_ok=True)
            if not _has_hash(installer, release.sha256):
                _plain_path(part)
                part.unlink(missing_ok=True)
                self._stream_installer(release, part)
                if self._stop.is_set():
                    raise UpdateError('Download interrompido. Tente novamente ao abrir o SOMON.')
                part.replace(installer)
            size = installer.stat().st_size
        except UpdateError as exc:
            error = str(exc)
        except (OSError, http.client.HTTPException, ValueError):
            error = 'Não foi possível baixar o instalador do SOMON. Tente novamente.'
        finally:
            try:
                _plain_path(self._directory)
                part.unlink(missing_ok=True)
            except (OSError, UpdateError):
                pass
        with self._lock:
            if error:
                self._set_state('error', error=error)
            else:
                self._verified = (release.version, release.sha256)
                self._downloaded = self._total = size
                self._set_state('ready_to_install')

    def _stream_installer(self, release, part):
        digest, downloaded = hashlib.sha256(), 0
        deadline = time.monotonic() + 15 * 60
        with self._open(release.url, 'application/octet-stream', 10) as response, part.open('xb') as stream:
            _trusted_url(response.geturl())
            length = response.headers.get('Content-Length')
            total = int(length) if length is not None else 0
            if length is not None and not 0 < total <= _MAX_INSTALLER:
                raise UpdateError('O instalador tem um tamanho inválido.')
            with self._lock:
                self._total = total
            while not self._stop.is_set() and time.monotonic() < deadline:
                chunk = response.read1(_BLOCK)
                if not chunk:
                    break
                downloaded += len(chunk)
                if downloaded > (total or _MAX_INSTALLER):
                    raise UpdateError('O instalador tem um tamanho inválido.')
                stream.write(chunk)
                digest.update(chunk)
                with self._lock:
                    self._downloaded = downloaded
            else:
                raise UpdateError('Download interrompido. Tente novamente.')
            if not downloaded or (total and downloaded != total) or not hmac.compare_digest(digest.hexdigest(), release.sha256):
                raise UpdateError('Falha de integridade no instalador (SHA-256). Baixe novamente.')
            stream.flush()
            os.fsync(stream.fileno())

    def apply_update(self, shutdown_callback, *, desktop_event=''):
        if self._in_match():
            raise UpdateError(_MATCH_MESSAGE)
        with self._lock:
            if os.name != 'nt':
                raise UpdateError('O instalador do SOMON está disponível para Windows.')
            release = self._release
            if self._state != 'ready_to_install' or self._stop.is_set() or not release:
                raise UpdateError('Baixe e verifique a atualização antes de instalar.')
            self._set_state('applying')
        try:
            installer = self._installer(release)
            _plain_path(self._directory)
            if not _has_hash(installer, release.sha256):
                raise UpdateError('Falha de integridade no instalador (SHA-256). Baixe novamente.')
            if self._in_match():
                with self._lock:
                    self._set_state('ready_to_install')
                raise UpdateError(_MATCH_MESSAGE)
            _launch_after_exit(installer, release.sha256, desktop_event)
        except (OSError, UpdateError) as exc:
            with self._lock:
                if self._state == 'applying':
                    self._verified = None
                    self._set_state('error', error=str(exc) if isinstance(exc, UpdateError)
                                    else 'Não foi possível preparar a instalação do SOMON.')
            raise UpdateError(self.status()['error'] or _MATCH_MESSAGE) from None
        shutdown_callback()
        return self.status()
