"""Isolated session files and loopback fakes; no real app data or browser."""
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import stat
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch

import desktop_launcher as launcher


TOKEN = 'A' * 43
OTHER_TOKEN = 'B' * 43
ORIGIN = 'http://127.0.0.1:8723'
URL = ORIGIN + '/#token=' + TOKEN


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.directory = Path(self.tmp.name) / 'dados com espaços'
        self.directory.mkdir()
        self.path = self.directory / launcher.SESSION_FILE

    def publish(self):
        launcher.publish_session(self.directory, ORIGIN, TOKEN)

    def response(self, body=None, status=200):
        raw = json.dumps(body if body is not None else {'app': {'name': 'Setup Coach'}}).encode()
        connection = MagicMock()
        response = connection.getresponse.return_value
        response.status = status
        response.getheader.side_effect = lambda key, default=None: {
            'Content-Type': 'application/json; charset=utf-8', 'Content-Length': str(len(raw))}.get(key, default)
        response.read.return_value = raw
        return connection, response

    def test_atomic_publish_does_not_change_preferences_or_history(self):
        for name in ('settings.json', 'history.json'):
            (self.directory / name).write_text('KEEP', encoding='utf-8')
        self.publish()
        self.assertEqual(json.loads(self.path.read_text(encoding='utf-8')),
                         {'version': 1, 'origin': ORIGIN, 'token': TOKEN})
        self.assertEqual(list(self.directory.glob('.active-session-*.tmp')), [])
        for name in ('settings.json', 'history.json'):
            self.assertEqual((self.directory / name).read_text(encoding='utf-8'), 'KEEP')
        if os.name != 'nt':
            self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)

    def test_publish_validates_origin_and_token_before_writing(self):
        for origin, token in [('http://example.com:8723', TOKEN), ('http://localhost:8723', TOKEN),
                              ('http://127.0.0.1:65536', TOKEN), ('https://127.0.0.1:8723', TOKEN),
                              ('http://127.0.0.1:8723/path', TOKEN), (ORIGIN, 'short'), (ORIGIN, '../' + TOKEN)]:
            with self.subTest(origin=origin, token=token):
                with self.assertRaises(ValueError):
                    launcher.publish_session(self.directory, origin, token)
        self.assertFalse(self.path.exists())

    def test_replace_failure_preserves_previous_descriptor_and_cleans_temporary(self):
        self.publish()
        original = self.path.read_bytes()
        with patch.object(launcher.os, 'replace', side_effect=OSError('PRIVATE_PATH')):
            with self.assertRaises(OSError):
                launcher.publish_session(self.directory, ORIGIN, OTHER_TOKEN)
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(list(self.directory.glob('.active-session-*.tmp')), [])

    def test_existing_requires_a_successful_authenticated_fixed_loopback_get(self):
        self.publish()
        before = self.path.read_bytes()
        connection, response = self.response()
        with patch.object(launcher.http.client, 'HTTPConnection', return_value=connection) as factory:
            self.assertEqual(launcher.existing_session(self.directory), URL)
        factory.assert_called_once_with('127.0.0.1', 8723, timeout=launcher.SESSION_TIMEOUT)
        connection.request.assert_called_once_with('GET', '/api/session', headers={
            'X-Setup-Token': TOKEN, 'Origin': ORIGIN})
        response.read.assert_called_once_with(launcher.MAX_STATE_BYTES + 1)
        connection.close.assert_called_once_with()
        self.assertEqual(self.path.read_bytes(), before)

    def test_http_error_redirect_wrong_application_and_invalid_json_never_open(self):
        self.publish()
        for status, body in [(401, None), (302, None), (500, None), (200, {'app': {'name': 'Other'}}),
                             (200, []), (200, {'app': None})]:
            with self.subTest(status=status, body=body):
                connection, _ = self.response(body, status)
                with patch.object(launcher.http.client, 'HTTPConnection', return_value=connection):
                    self.assertIsNone(launcher.existing_session(self.directory))
                connection.close.assert_called_once_with()
        connection, response = self.response()
        response.read.return_value = b'not-json'
        with patch.object(launcher.http.client, 'HTTPConnection', return_value=connection):
            self.assertIsNone(launcher.existing_session(self.directory))

    def test_failed_connection_is_a_stale_session_without_mutating_descriptor(self):
        self.publish()
        before = self.path.read_bytes()
        connection, _ = self.response()
        for error in (OSError('PRIVATE_TOKEN'), http.client.BadStatusLine('PRIVATE_TOKEN')):
            connection.request.side_effect = error
            with patch.object(launcher.http.client, 'HTTPConnection', return_value=connection):
                self.assertIsNone(launcher.existing_session(self.directory))
        self.assertEqual(self.path.read_bytes(), before)

    def test_response_size_and_content_type_are_bounded(self):
        self.publish()
        for length, content_type in [(str(launcher.MAX_STATE_BYTES + 1), 'application/json'),
                                     ('bogus', 'application/json'), ('10', 'text/html')]:
            connection, response = self.response()
            response.getheader.side_effect = lambda key, default=None: {
                'Content-Type': content_type, 'Content-Length': length}.get(key, default)
            with patch.object(launcher.http.client, 'HTTPConnection', return_value=connection):
                self.assertIsNone(launcher.existing_session(self.directory))
            response.read.assert_not_called()
        connection, response = self.response()
        response.read.return_value = b'x' * (launcher.MAX_STATE_BYTES + 1)
        with patch.object(launcher.http.client, 'HTTPConnection', return_value=connection):
            self.assertIsNone(launcher.existing_session(self.directory))

    def test_malformed_large_or_missing_file_never_performs_network_or_deletes_file(self):
        values = ['not json', 'x' * 4097,
                  json.dumps({'version': True, 'origin': ORIGIN, 'token': TOKEN}),
                  json.dumps({'version': 1, 'origin': 'http://example.com:8723', 'token': TOKEN}),
                  json.dumps({'version': 1, 'origin': ORIGIN, 'token': 'bad'}),
                  json.dumps({'version': 1, 'origin': ORIGIN, 'token': TOKEN, 'extra': True})]
        with patch.object(launcher.http.client, 'HTTPConnection') as connection:
            self.assertIsNone(launcher.existing_session(self.directory))
            for value in values:
                self.path.write_text(value, encoding='utf-8')
                self.assertIsNone(launcher.existing_session(self.directory))
                self.assertEqual(self.path.read_text(encoding='utf-8'), value)
            connection.assert_not_called()

    def test_only_own_token_cleans_session_and_newer_or_invalid_descriptor_survives(self):
        self.publish()
        self.assertFalse(launcher.clear_session(self.directory, OTHER_TOKEN))
        self.assertTrue(self.path.exists())
        self.assertFalse(launcher.clear_session(self.directory, 'invalid'))
        self.assertTrue(launcher.clear_session(self.directory, TOKEN))
        self.assertFalse(self.path.exists())
        self.path.write_text('not-json', encoding='utf-8')
        self.assertFalse(launcher.clear_session(self.directory, TOKEN))
        self.assertEqual(self.path.read_text(encoding='utf-8'), 'not-json')

    def test_simulated_reparse_file_and_directory_are_rejected(self):
        self.publish()
        original = launcher._safe_node
        for target in (self.path, self.directory):
            def reject(path):
                if path == target:
                    raise OSError('link')
                return original(path)
            with self.subTest(target=target), patch.object(launcher, '_safe_node', side_effect=reject):
                self.assertIsNone(launcher.existing_session(self.directory))
                self.assertFalse(launcher.clear_session(self.directory, TOKEN))
                with self.assertRaises(OSError):
                    launcher.publish_session(self.directory, ORIGIN, TOKEN)

    def test_reparse_attribute_and_posix_symlink_mode_are_detected_before_open(self):
        path = MagicMock()
        for attributes, mode in [(0x400, stat.S_IFREG), (0, stat.S_IFLNK)]:
            path.lstat.return_value = SimpleNamespace(st_file_attributes=attributes, st_mode=mode)
            with self.subTest(attributes=attributes, mode=mode):
                with self.assertRaises(OSError):
                    launcher._safe_node(path)

    def test_real_loopback_handshake_is_authenticated_read_only_and_never_follows_redirect(self):
        requests = []
        response_status = [200]

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                requests.append((self.path, self.headers.get('Host'), self.headers.get('Origin'),
                                 self.headers.get('X-Setup-Token')))
                body = json.dumps({'app': {'name': 'Setup Coach', 'version': 'proof'}}).encode()
                self.send_response(response_status[0])
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Location', 'http://example.invalid/private')
                self.end_headers()
                self.wfile.write(body)

        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        thread = threading.Thread(target=lambda: server.serve_forever(poll_interval=.01), daemon=True)
        thread.start()
        origin = 'http://127.0.0.1:' + str(server.server_port)
        try:
            launcher.publish_session(self.directory, origin, TOKEN)
            before = self.path.read_bytes()
            self.assertEqual(launcher.existing_session(self.directory), origin + '/#token=' + TOKEN)
            self.assertEqual(requests, [('/api/session', '127.0.0.1:' + str(server.server_port), origin, TOKEN)])
            response_status[0] = 302
            self.assertIsNone(launcher.existing_session(self.directory))
            self.assertEqual(len(requests), 2)
            self.assertEqual(self.path.read_bytes(), before)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


class OpenPanelTests(unittest.TestCase):
    def setUp(self):
        native = patch.object(launcher, '_native_executable', return_value=None)
        native.start()
        self.addCleanup(native.stop)

    def test_browser_candidates_are_existing_official_paths_with_edge_first(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            edge = root / 'Microsoft/Edge/Application/msedge.exe'
            chrome = root / 'Google/Chrome/Application/chrome.exe'
            edge.parent.mkdir(parents=True)
            chrome.parent.mkdir(parents=True)
            edge.write_bytes(b'proof')
            chrome.write_bytes(b'proof')
            with patch.dict(launcher.os.environ, {'ProgramFiles(x86)': str(root), 'ProgramFiles': str(root),
                                                   'LOCALAPPDATA': str(root), 'PATH': '/untrusted'}, clear=True):
                self.assertEqual(list(launcher._browser_candidates()), [edge, chrome])

    def test_non_windows_and_explicit_browser_use_usual_browser(self):
        for platform, explicit in [('posix', False), ('nt', True)]:
            with self.subTest(platform=platform), patch.object(launcher, '_WINDOWS', platform == 'nt'), \
                    patch.object(launcher.webbrowser, 'open', return_value=True) as browser, \
                    patch.object(launcher.subprocess, 'Popen') as process:
                self.assertTrue(launcher.open_panel(URL, browser=explicit))
                browser.assert_called_once_with(URL)
                process.assert_not_called()

    def test_invalid_or_non_loopback_urls_never_open(self):
        with patch.object(launcher.webbrowser, 'open') as browser, patch.object(launcher.subprocess, 'Popen') as process:
            for url in ('https://example.com', ORIGIN, URL + '&other=1', URL.replace('127.0.0.1', 'localhost'),
                        URL.replace('8723', '65536'), URL.replace(TOKEN, 'short'), None):
                self.assertFalse(launcher.open_panel(url))
            browser.assert_not_called()
            process.assert_not_called()

    def test_app_window_passes_literal_url_without_shell_or_security_flags(self):
        executable = Path('C:/Program Files/Edge/Application/msedge.exe')
        with patch.object(launcher, '_WINDOWS', True), patch.object(launcher, '_browser_candidates', return_value=[executable]), \
                patch.object(launcher.subprocess, 'Popen') as process, patch.object(launcher.webbrowser, 'open') as browser:
            self.assertTrue(launcher.open_panel(URL))
        arguments = process.call_args.args[0]
        self.assertEqual(arguments[0], str(executable))
        self.assertIn('--app=' + URL, arguments)
        self.assertFalse(process.call_args.kwargs['shell'])
        self.assertTrue(process.call_args.kwargs['close_fds'])
        for flag in ('--disable-web-security', '--remote-debugging-port', '--ignore-certificate-errors', '--kiosk'):
            self.assertFalse(any(value.startswith(flag) for value in arguments))
        browser.assert_not_called()

    def test_dedicated_profile_uses_only_the_data_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            profile = directory / 'window-profile'
            executable = directory / 'msedge.exe'
            # Patch the platform check without replacing pathlib's host-specific class.
            with patch.object(launcher, '_WINDOWS', True), \
                    patch.object(launcher, '_directory', side_effect=lambda path, create=False: profile if Path(path).name == 'window-profile' else directory), \
                    patch.object(launcher, '_browser_candidates', return_value=[executable]), \
                    patch.object(launcher.subprocess, 'Popen') as process:
                self.assertTrue(launcher.open_panel(URL, directory=directory))
            self.assertIn('--user-data-dir=' + str(profile), process.call_args.args[0])

    def test_missing_browser_and_launch_error_fall_back_without_exposing_error(self):
        executable = Path('C:/Program Files/Edge/Application/msedge.exe')
        for candidates in ([], [executable]):
            with self.subTest(candidates=candidates), patch.object(launcher, '_WINDOWS', True), \
                    patch.object(launcher, '_browser_candidates', return_value=candidates), \
                    patch.object(launcher.subprocess, 'Popen', side_effect=OSError('PRIVATE_PATH')), \
                    patch.object(launcher.webbrowser, 'open', return_value=True) as browser:
                self.assertTrue(launcher.open_panel(URL))
                browser.assert_called_once_with(URL)

    def test_usual_browser_failure_returns_false(self):
        with patch.object(launcher.webbrowser, 'open', side_effect=OSError('PRIVATE_TOKEN')):
            self.assertFalse(launcher.open_panel(URL, browser=True))


class NativeWindowTests(unittest.TestCase):
    def test_native_process_watcher_only_reports_failure_exit_codes(self):
        process, callback = Mock(), Mock()
        process.wait.return_value = 0
        launcher._watch_native_failure(process, callback)
        callback.assert_not_called()
        process.wait.return_value = 1
        launcher._watch_native_failure(process, callback)
        callback.assert_called_once_with()

    def test_native_only_does_not_open_a_browser_if_host_is_missing(self):
        with patch.object(launcher, '_WINDOWS', True), \
                patch.object(launcher, '_native_executable', return_value=None), \
                patch.object(launcher, '_browser_candidates') as candidates, \
                patch.object(launcher.webbrowser, 'open') as browser:
            self.assertFalse(launcher.open_panel(URL, native_only=True))
            candidates.assert_not_called()
            browser.assert_not_called()

    def test_only_initial_native_window_can_close_backend_on_startup_failure(self):
        with tempfile.TemporaryDirectory() as directory, \
                patch.dict(launcher.os.environ, {'SETUP_COACH_STARTUP_WINDOW': '1'}), \
                patch.object(launcher, '_WINDOWS', True), \
                patch.object(launcher, '_native_executable', return_value=Path(directory) / 'SetupCoach.exe'), \
                patch.object(launcher.subprocess, 'Popen') as process:
            self.assertTrue(launcher.open_panel(URL, directory=directory, native_only=True, startup_window=True))
            self.assertEqual(process.call_args.kwargs['env']['SETUP_COACH_STARTUP_WINDOW'], '1')
            self.assertTrue(launcher.open_panel(URL, directory=directory, native_only=True))
            self.assertNotIn('SETUP_COACH_STARTUP_WINDOW', process.call_args.kwargs['env'])

    def test_native_receives_literal_session_and_separate_profile_without_browser(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            native = directory / 'SetupCoach.exe'
            with patch.object(launcher, '_WINDOWS', True), \
                    patch.object(launcher, '_native_executable', return_value=native), \
                    patch.object(launcher.subprocess, 'Popen') as process, \
                    patch.object(launcher.webbrowser, 'open') as browser, \
                    patch.object(launcher, '_browser_candidates') as candidates:
                self.assertTrue(launcher.open_panel(URL, directory=directory))
                process.assert_called_once_with(
                    [str(native), '--window', URL, str(directory / 'webview-profile')],
                    shell=False, close_fds=True, cwd=native.parent,
                    creationflags=getattr(launcher.subprocess, 'CREATE_NO_WINDOW', 0))
                self.assertTrue((directory / 'webview-profile').is_dir())
                browser.assert_not_called()
                candidates.assert_not_called()

    def test_native_launch_error_does_not_silently_open_edge(self):
        with tempfile.TemporaryDirectory() as temporary:
            with patch.object(launcher, '_WINDOWS', True), \
                    patch.object(launcher, '_native_executable', return_value=Path(temporary) / 'SetupCoach.exe'), \
                    patch.object(launcher.subprocess, 'Popen', side_effect=OSError('PRIVATE')), \
                    patch.object(launcher.webbrowser, 'open') as browser:
                self.assertFalse(launcher.open_panel(URL, directory=temporary))
                self.assertFalse(launcher.open_panel(URL))
                browser.assert_not_called()

    def test_browser_override_skips_native_host(self):
        with patch.object(launcher, '_WINDOWS', True), \
                patch.object(launcher, '_native_executable') as native, \
                patch.object(launcher.webbrowser, 'open', return_value=True) as browser:
            self.assertTrue(launcher.open_panel(URL, browser=True))
            native.assert_not_called()
            browser.assert_called_once_with(URL)

    def test_native_discovery_requires_a_regular_file_and_rejects_reparse(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            desktop = root / 'desktop'
            desktop.mkdir()
            with patch.object(launcher, '__file__', str(root / 'desktop_launcher.py')):
                self.assertIsNone(launcher._native_executable())
                executable = desktop / 'SetupCoach.exe'
                executable.write_bytes(b'proof')
                self.assertEqual(launcher._native_executable(), executable)
                with patch.object(launcher, '_safe_node', side_effect=OSError('link')):
                    self.assertIsNone(launcher._native_executable())


if __name__ == '__main__':
    unittest.main()
