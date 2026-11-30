"""Smoke the packaged Python runtime and shutdown using temporary data only."""
from http.client import HTTPConnection
import os
from pathlib import Path
import queue
import re
import subprocess
import tempfile
import threading
import time
import unittest


ROOT = Path(__file__).resolve().parents[1]
STAGE = Path(os.environ['SETUPCOACH_PACKAGE_STAGE']).resolve() if os.environ.get('SETUPCOACH_PACKAGE_STAGE') else None


@unittest.skipUnless(STAGE is not None, 'Smoke do pacote não executado: defina SETUPCOACH_PACKAGE_STAGE para um stage compilado.')
class PackagedRuntimeSmokeTests(unittest.TestCase):
    def test_package_resources_start_session_and_shutdown_in_isolated_data_dir(self):
        self.assertTrue(STAGE.is_dir(), f'Stage compilado não encontrado: {STAGE}')
        required = [
            'BUILD_CHANNEL.txt', 'CHANGELOG.md', 'history_store.py', 'server.py', 'ollama_client.py',
            'overlay.py', 'overlay_worker.py', 'desktop/SetupCoach.exe',
            'desktop/Microsoft.Web.WebView2.Core.dll', 'desktop/Microsoft.Web.WebView2.WinForms.dll',
            'desktop/WebView2Loader.dll', 'runtime/python.exe', 'runtime/pythonw.exe',
            'runtime/_sqlite3.pyd', 'runtime/sqlite3.dll', 'certs/riotgames.pem',
            'web/app.js', 'web/index.html', 'web/style.css',
        ]
        for relative in required:
            self.assertTrue((STAGE / relative).is_file(), relative)
        channel = (STAGE / 'BUILD_CHANNEL.txt').read_text(encoding='utf-8')
        is_rc = 'RC1 PESSOAL' in channel
        self.assertTrue(is_rc or 'ESTAVEL PESSOAL' in channel)
        expected_version = '0.22.0 RC1' if is_rc else '1.0.0'
        files = [path.relative_to(STAGE).as_posix().lower() for path in STAGE.rglob('*') if path.is_file()]
        self.assertFalse(any(name.endswith(('.sqlite', '.sqlite3', '.sqlite3-wal', '.sqlite3-shm')) for name in files))
        self.assertFalse(any(name in {'settings.json', 'history.json', 'active-session.json'} for name in files))
        self.assertFalse(any('.backups' in name or '.dev-data' in name or 'qa/' in name for name in files))

        with tempfile.TemporaryDirectory(prefix='setupcoach-rc1-data-') as data_dir:
            process = subprocess.Popen(
                [str(STAGE / 'runtime/python.exe'), '-B', str(STAGE / 'server.py'),
                 '--data-dir', data_dir, '--no-browser', '--no-voice', '--no-notifications', '--port', '0'],
                cwd=STAGE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )
            lines = queue.Queue()
            reader = threading.Thread(target=lambda: [lines.put(line) for line in process.stdout], daemon=True)
            reader.start()
            token = None
            port = None
            deadline = time.monotonic() + 20
            try:
                while time.monotonic() < deadline and process.poll() is None:
                    try:
                        line = lines.get(timeout=0.2)
                    except queue.Empty:
                        continue
                    match = re.search(r'Painel: http://127\.0\.0\.1:(\d+)/#token=([A-Za-z0-9_-]{43})', line)
                    if match:
                        port, token = int(match.group(1)), match.group(2)
                        break
                self.assertIsNotNone(token, 'O backend do estágio não publicou sessão local.')
                conn = HTTPConnection('127.0.0.1', port, timeout=3)
                conn.request('GET', '/api/session', headers={
                    'Host': f'127.0.0.1:{port}', 'X-Setup-Token': token,
                })
                response = conn.getresponse()
                payload = response.read()
                self.assertEqual(response.status, 200)
                self.assertIn(expected_version.encode('ascii'), payload)
                conn.request('POST', '/api/action', '{"action":"shutdown"}', {
                    'Host': f'127.0.0.1:{port}', 'X-Setup-Token': token,
                    'Content-Type': 'application/json',
                })
                shutdown = conn.getresponse()
                self.assertEqual(shutdown.status, 200)
                shutdown.read()
                conn.close()
                self.assertEqual(process.wait(timeout=10), 0)
                self.assertTrue((Path(data_dir) / 'history.sqlite3').is_file())
                self.assertFalse((Path(data_dir) / 'history.json').exists())
            finally:
                if process.poll() is None and token and port:
                    try:
                        conn = HTTPConnection('127.0.0.1', port, timeout=2)
                        conn.request('POST', '/api/action', '{"action":"shutdown"}', {
                            'Host': f'127.0.0.1:{port}', 'X-Setup-Token': token,
                            'Content-Type': 'application/json',
                        })
                        conn.getresponse().read(); conn.close()
                        process.wait(timeout=5)
                    except Exception:
                        process.terminate()
                        process.wait(timeout=5)
                if process.stdout:
                    process.stdout.close()
                if process.stderr:
                    process.stderr.close()
                reader.join(timeout=2)


if __name__ == '__main__':
    unittest.main()
