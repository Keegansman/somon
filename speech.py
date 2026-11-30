"""Offline Windows speech; the application never sends text to a cloud TTS."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import threading


class WindowsSpeech:
    def __init__(self, enabled: bool = True):
        self._lock = threading.RLock()
        self._process = None
        self._status = {
            'available': False, 'voices': [], 'selected': '',
            'message': 'Preparando as vozes instaladas no Windows…',
        }
        if not enabled:
            self._status['message'] = 'Voz desativada neste ambiente de teste.'
            return
        if os.name != 'nt':
            self._status['message'] = 'A voz nativa desta versão funciona no Windows. Os avisos continuam no painel.'
            return
        threading.Thread(target=self._start, daemon=True, name='setup-voice-start').start()

    def _start(self):
        try:
            powershell = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
            script = Path(__file__).with_name('speaker.ps1').read_text(encoding='utf-8')
            process = subprocess.Popen(
                [str(powershell), '-NoLogo', '-NoProfile', '-NonInteractive', '-Command', script],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                encoding='utf-8', errors='replace', bufsize=1,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )
            with self._lock:
                self._process = process
            for line in process.stdout:
                try:
                    message = json.loads(line)
                except (ValueError, TypeError):
                    continue
                with self._lock:
                    if message.get('type') == 'ready':
                        voices = message.get('voices', [])
                        if isinstance(voices, dict):
                            voices = [voices]
                        voices = [v for v in voices if isinstance(v, dict) and isinstance(v.get('name'), str)]
                        selected = message.get('selected', '')
                        has_pt = any(str(v.get('culture', '')).lower().startswith('pt') for v in voices)
                        self._status = {
                            'available': bool(voices), 'voices': voices, 'selected': selected,
                            'message': ('Voz local pronta. Nenhum áudio é enviado à internet.' if has_pt else
                                        'Nenhuma voz portuguesa detectada. Você pode testar outra voz ou instalar Português (Brasil) no Windows.'),
                        }
                    elif message.get('type') == 'error':
                        self._status['message'] = message.get('message', 'Falha na voz do Windows.')
            with self._lock:
                self._status['available'] = False
                self._status['message'] = 'O serviço de voz encerrou. Reinicie o Setup Coach para tentar novamente.'
        except (OSError, ValueError):
            with self._lock:
                self._status['available'] = False
                self._status['message'] = 'Não foi possível iniciar a voz do Windows. Os avisos continuam no painel.'

    def status(self):
        with self._lock:
            return json.loads(json.dumps(self._status))

    def _send(self, data):
        with self._lock:
            proc = self._process
            if proc is None or proc.poll() is not None or proc.stdin is None:
                return False
            try:
                proc.stdin.write(json.dumps(data, ensure_ascii=False) + '\n')
                proc.stdin.flush()
                return True
            except (OSError, ValueError):
                self._status['available'] = False
                return False

    def say(self, text, settings):
        if not self.status()['available']:
            return False
        return self._send({
            'type': 'speak', 'text': str(text)[:600],
            'voice': settings.get('voice_name') or self.status()['selected'],
            'volume': settings.get('volume', 75), 'rate': settings.get('rate', 0),
        })

    def cancel(self):
        self._send({'type': 'cancel'})

    def close(self):
        self._send({'type': 'stop'})
        with self._lock:
            proc = self._process
        if proc is not None:
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.terminate()
