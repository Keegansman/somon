"""Local session discovery and a desktop window; never a permanent token.

The session file belongs to the normal data directory, not the distributable
project. Call publish/clear while holding the application's instance lock.
"""

from __future__ import annotations

import hmac
import http.client
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import threading
import webbrowser


SESSION_FILE = 'active-session.json'
MAX_SESSION_BYTES = 4096
MAX_STATE_BYTES = 4096
SESSION_TIMEOUT = 2.0
_WINDOWS = os.name == 'nt'
_ORIGIN = re.compile(r'http://127\.0\.0\.1:([1-9][0-9]{0,4})\Z')
_TOKEN = re.compile(r'[A-Za-z0-9_-]{43}\Z')
_URL = re.compile(r'(http://127\.0\.0\.1:[1-9][0-9]{0,4})/#token=([A-Za-z0-9_-]{43})\Z')


def _valid_origin(origin):
    match = _ORIGIN.fullmatch(origin) if isinstance(origin, str) else None
    return int(match[1]) if match and int(match[1]) <= 65535 else None


def _valid_token(token):
    return isinstance(token, str) and _TOKEN.fullmatch(token) is not None


def _safe_node(path):
    """Reject links, including Windows junctions/reparse points, before access."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
        raise OSError('O caminho da sessão local não pode ser um link.')
    return info


def _directory(directory, *, create=False):
    path = Path(os.path.abspath(directory))
    for part in reversed((path, *path.parents)):
        info = _safe_node(part)
        if info is not None and not stat.S_ISDIR(info.st_mode):
            raise OSError('A pasta da sessão local não está disponível.')
    if create:
        path.mkdir(parents=True, exist_ok=True)
    return path


def _read_session(directory):
    path = _directory(directory) / SESSION_FILE
    before = _safe_node(path)
    if before is None or not stat.S_ISREG(before.st_mode) or before.st_size > MAX_SESSION_BYTES:
        return None
    flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
    with os.fdopen(os.open(path, flags), 'rb') as stream:
        opened = os.fstat(stream.fileno())
        if not stat.S_ISREG(opened.st_mode) or (before.st_dev, before.st_ino) != (opened.st_dev, opened.st_ino):
            return None
        raw = stream.read(MAX_SESSION_BYTES + 1)
    if len(raw) > MAX_SESSION_BYTES:
        return None
    value = json.loads(raw)
    if (not isinstance(value, dict) or set(value) != {'version', 'origin', 'token'}
            or type(value['version']) is not int or value['version'] != 1
            or not _valid_origin(value['origin']) or not _valid_token(value['token'])):
        return None
    return value


def publish_session(directory, origin, token):
    """Atomically publish only this process's transient loopback credentials."""
    if not _valid_origin(origin) or not _valid_token(token):
        raise ValueError('Sessão local inválida.')
    base = _directory(directory, create=True)
    target = base / SESSION_FILE
    info = _safe_node(target)
    if info is not None and not stat.S_ISREG(info.st_mode):
        raise OSError('O arquivo da sessão local não está disponível.')
    descriptor = {'version': 1, 'origin': origin, 'token': token}
    handle, temporary = tempfile.mkstemp(prefix='.active-session-', suffix='.tmp', dir=base)
    try:
        with os.fdopen(handle, 'w', encoding='utf-8', newline='\n') as stream:
            json.dump(descriptor, stream, allow_nan=False)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        if os.name != 'nt':
            os.chmod(temporary, 0o600)
        _safe_node(target)
        os.replace(temporary, target)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def clear_session(directory, token):
    """Remove an owned descriptor only; leave a newer or malformed file intact."""
    if not _valid_token(token):
        return False
    try:
        value = _read_session(directory)
        if value is None or not hmac.compare_digest(value['token'], token):
            return False
        path = _directory(directory) / SESSION_FILE
        _safe_node(path)
        path.unlink()
        return True
    except (OSError, ValueError, TypeError, RecursionError):
        return False


def existing_session(directory):
    """Return a URL only after a bounded, authenticated local GET succeeds.

    http.client deliberately avoids proxy settings and redirect handling. Reading
    the descriptor or finding a listener alone does not prove an active session.
    """
    connection = None
    try:
        value = _read_session(directory)
        if value is None:
            return None
        port = _valid_origin(value['origin'])
        connection = http.client.HTTPConnection('127.0.0.1', port, timeout=SESSION_TIMEOUT)
        connection.request('GET', '/api/session', headers={
            'X-Setup-Token': value['token'], 'Origin': value['origin']})
        response = connection.getresponse()
        if response.status != 200:
            return None
        content_type = response.getheader('Content-Type', '').split(';', 1)[0].strip().lower()
        length = response.getheader('Content-Length')
        if content_type != 'application/json' or length is not None and (not length.isascii()
                or not length.isdigit() or int(length) > MAX_STATE_BYTES):
            return None
        raw = response.read(MAX_STATE_BYTES + 1)
        if len(raw) > MAX_STATE_BYTES:
            return None
        state_value = json.loads(raw)
        app = state_value.get('app') if isinstance(state_value, dict) else None
        if not isinstance(app, dict) or app.get('name') != 'Setup Coach':
            return None
        return value['origin'] + '/#token=' + value['token']
    except (OSError, ValueError, TypeError, RecursionError, http.client.HTTPException):
        return None
    finally:
        if connection is not None:
            connection.close()


def _browser_candidates():
    roots = [os.environ.get('ProgramFiles(x86)'), os.environ.get('ProgramFiles'),
             os.environ.get('LOCALAPPDATA')]
    for vendor, executable in [('Microsoft/Edge', 'msedge.exe'), ('Google/Chrome', 'chrome.exe')]:
        for root in dict.fromkeys(root for root in roots if root):
            path = Path(root) / vendor / 'Application' / executable
            try:
                info = _safe_node(path)
                if info is not None and stat.S_ISREG(info.st_mode):
                    yield path
            except OSError:
                continue


def _native_executable():
    executable = Path(__file__).resolve().parent / 'desktop' / 'SetupCoach.exe'
    try:
        folder = _safe_node(executable.parent)
        info = _safe_node(executable)
        if (folder is not None and stat.S_ISDIR(folder.st_mode)
                and info is not None and stat.S_ISREG(info.st_mode)):
            return executable
    except OSError:
        pass
    return None


def _watch_native_failure(process, callback):
    if process.wait() != 0:
        callback()


def open_panel(url, directory=None, browser=False, *, native_only=False, startup_window=False,
               on_native_failure=None):
    """Request the compiled desktop host, or the source checkout's browser window.

    True means that an opening request was accepted, not that a window has been
    visually verified. Closing this window does not stop the Coach backend.
    """
    match = _URL.fullmatch(url) if isinstance(url, str) else None
    if match is None or not _valid_origin(match[1]):
        return False
    if native_only and (not _WINDOWS or browser):
        return False
    if _WINDOWS and not browser:
        native = _native_executable()
        if native is not None:
            if directory is None:
                return False
            try:
                profile = _directory(_directory(directory, create=True) / 'webview-profile', create=True)
                options = {}
                if native_only:
                    environment = os.environ.copy()
                    environment.pop('SETUP_COACH_STARTUP_WINDOW', None)
                    if startup_window:
                        environment['SETUP_COACH_STARTUP_WINDOW'] = '1'
                    options['env'] = environment
                process = subprocess.Popen([str(native), '--window', url, str(profile)],
                                           shell=False, close_fds=True, cwd=native.parent,
                                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), **options)
                if on_native_failure is not None:
                    threading.Thread(target=_watch_native_failure, args=(process, on_native_failure),
                                     daemon=True).start()
                return True
            except OSError:
                return False
        if native_only:
            return False
        profile = None
        if directory is not None:
            try:
                profile = _directory(_directory(directory, create=True) / 'window-profile', create=True)
            except OSError:
                profile = None
        for executable in _browser_candidates():
            arguments = [str(executable), '--no-first-run', '--no-default-browser-check']
            if profile is not None:
                arguments.append('--user-data-dir=' + str(profile))
            arguments.append('--app=' + url)
            try:
                subprocess.Popen(arguments, shell=False, close_fds=True, cwd=executable.parent,
                                 creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                return True
            except OSError:
                continue
    try:
        return bool(webbrowser.open(url))
    except (OSError, webbrowser.Error):
        return False
