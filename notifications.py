"""Silent Windows notifications with one persistent, unprivileged worker.

Only our own Start-menu shortcut is created by notifier.ps1. There is no service,
scheduled task, downloaded dependency, browser requirement, or cloud connection.
An accepted notification means it was handed to Windows, not that a banner was
visible: Focus Assist / Do Not Disturb / full-screen rules remain authoritative.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import threading
import time
import unicodedata


APP_ID = "SetupPro.SetupCoach"
STARTUP_TIMEOUT = 15.0
MAX_RESPONSE = 4096
MAX_PENDING_AGE = 5.0
WINDOWS_NOTICE = "O Windows pode ocultar banners em tela cheia ou com Não perturbe/Assistente de foco."


def _clean_text(value, limit):
    if not isinstance(value, str):
        return ""
    # Exclude control characters and lone surrogate code points; XML receives text.
    value = "".join(c for c in value if unicodedata.category(c) not in ("Cc", "Cs"))
    return value.strip()[:limit]


class WindowsNotifications:
    """Thread-safe, nonblocking caller API. `enabled=False` avoids all startup.

    notify returns True for a bounded enqueue, never for visual delivery.
    At most one notification is in flight and one latest notification is pending.
    clear drops pending work and clears only Setup Coach's current notification.
    """

    BACKEND = "toast"
    IDENTITY = APP_ID
    NOTICE = WINDOWS_NOTICE
    MESSAGES = {
        "starting": "Preparando as notificações silenciosas do Windows…",
        "disabled": "Notificações nativas desativadas neste ambiente.",
        "unsupported": "As notificações nativas desta versão funcionam no Windows 10/11. Os avisos continuam no painel.",
        "invalid": "O serviço de notificações retornou uma resposta inválida.",
        "start_failed": "Não foi possível iniciar as notificações do Windows. Os avisos continuam no painel.",
        "exited": "O serviço de notificações encerrou. Reinicie o Setup Coach para tentar novamente.",
        "startup_timeout": "O Windows demorou para preparar as notificações. Reinicie o Setup Coach para tentar novamente.",
        "ready": "Notificações locais prontas para encaminhar ao Windows.",
        "sent": "Aviso encaminhado ao Windows, sem som. " + WINDOWS_NOTICE,
        "rejected": "O Windows não aceitou esta notificação. Os avisos continuam no painel.",
        "ack_timeout": "O serviço de notificações parou de responder. Os avisos continuam no painel.",
        "write_failed": "Não foi possível encaminhar o aviso ao Windows. Os avisos continuam no painel.",
        "closed": "Serviço de notificações encerrado.",
    }

    def __init__(self, enabled=True):
        self._lock = threading.RLock()
        self._condition = threading.Condition(self._lock)
        self._ready = threading.Event()
        self._closed = False
        self._enabled = bool(enabled)
        self._supported = os.name == "nt"
        self._process = None
        self._pending = None
        self._pending_clear = False
        self._inflight = None
        self._inflight_since = 0.0
        self._serial = 0
        self._status = {
            "available": False, "enabled": self._enabled, "backend": "none",
            "app_id": self.IDENTITY, "sent": 0, "last_error": "",
            "windows_setting": "unknown", "silent": True,
            "message": self.MESSAGES["starting"],
            "notice": self.NOTICE,
        }
        if not self._enabled:
            self._status["message"] = self.MESSAGES["disabled"]
        elif not self._supported:
            self._status["message"] = self.MESSAGES["unsupported"]
        else:
            threading.Thread(target=self._start, daemon=True, name="setup-notification-start").start()

    def status(self):
        with self._lock:
            return dict(self._status)

    def notify(self, title, body, kind="info"):
        title, body = _clean_text(title, 100), _clean_text(body, 500)
        if not title or not body:
            return False
        kind = kind if isinstance(kind, str) and kind in {"health", "gold", "vision", "objectives", "milestones", "matchup", "info", "test"} else "info"
        with self._condition:
            if self._closed or not self._enabled or not self._status["available"]:
                return False
            self._serial += 1
            self._pending = {
                "type": "notify", "id": str(self._serial), "title": title,
                "body": body, "kind": kind, "created_at": time.time(),
            }
            self._condition.notify_all()
        return True

    def clear(self):
        with self._condition:
            self._pending = None
            if self._closed:
                return
            self._pending_clear = True
            self._condition.notify_all()

    def _worker_spec(self):
        base = Path(__file__).resolve().parent
        script = (base / "notifier.ps1").read_text(encoding="utf-8")
        powershell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        env = dict(os.environ)
        env["SETUP_COACH_HOME"] = str(base)
        return ([str(powershell), "-NoLogo", "-NoProfile", "-NonInteractive", "-STA", "-Command", script], env)

    def _start(self):
        process = None
        try:
            argv, env = self._worker_spec()
            with self._lock:
                if self._closed:
                    return
            process = subprocess.Popen(
                argv,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                encoding="utf-8", errors="replace", bufsize=1, env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            with self._lock:
                self._process = process
                closed = self._closed
            if closed:
                self._terminate(process)
                return
            threading.Thread(target=self._write_loop, daemon=True, name="setup-notification-write").start()
            threading.Thread(target=self._startup_watchdog, daemon=True, name="setup-notification-timeout").start()
            while not self._closed and process.stdout is not None:
                line = process.stdout.readline(MAX_RESPONSE + 1)
                if not line:
                    break
                if len(line) > MAX_RESPONSE:
                    self._fail(self.MESSAGES["invalid"])
                    self._terminate(process)
                    break
                try:
                    packet = json.loads(line)
                except (ValueError, TypeError):
                    continue
                if isinstance(packet, dict):
                    self._handle_packet(packet)
        except (OSError, ValueError):
            self._fail(self.MESSAGES["start_failed"])
        finally:
            with self._condition:
                self._ready.set()
                self._pending = None
                self._inflight = None
                self._status["available"] = False
                if not self._closed and not self._status["last_error"]:
                    self._status["message"] = self.MESSAGES["exited"]
                self._condition.notify_all()
            if process is not None and process.poll() is None:
                self._terminate(process)

    def _startup_watchdog(self):
        if self._ready.wait(STARTUP_TIMEOUT):
            return
        with self._lock:
            process = self._process
            closed = self._closed
        if not closed:
            self._fail(self.MESSAGES["startup_timeout"])
            if process is not None:
                self._terminate(process)

    def _handle_packet(self, packet):
        kind = packet.get("type")
        with self._condition:
            if self._closed:
                return
            if kind in ("ready", "state"):
                self._ready.set()
                available = packet.get("available") is True
                self._status.update({
                    "available": available, "backend": self.BACKEND,
                    "windows_setting": _clean_text(packet.get("setting"), 80) or "unknown",
                    "message": _clean_text(packet.get("message"), 500) or self.MESSAGES["ready"],
                })
                if available:
                    self._status["last_error"] = ""
                self._condition.notify_all()
            elif kind in ("sent", "skipped", "error", "cleared"):
                if str(packet.get("id", "")) == self._inflight:
                    self._inflight = None
                if kind == "sent":
                    self._status["sent"] += 1
                    self._status["message"] = self.MESSAGES["sent"]
                elif kind == "error":
                    message = _clean_text(packet.get("message"), 500) or self.MESSAGES["rejected"]
                    self._status["available"] = False
                    self._status["message"] = message
                    self._status["last_error"] = message
                    self._pending = None
                    self._ready.set()
                self._condition.notify_all()

    def _fail(self, message):
        with self._condition:
            if self._closed:
                return
            self._status.update({"available": False, "message": message, "last_error": message})
            self._pending = None
            self._inflight = None
            self._ready.set()
            self._condition.notify_all()

    def _write_loop(self):
        while True:
            timed_out = False
            with self._condition:
                while True:
                    proc = self._process
                    if proc is None or proc.poll() is not None:
                        return
                    if self._closed:
                        command = {"type": "stop"}
                        break
                    if self._ready.is_set() and self._pending_clear:
                        self._pending_clear = False
                        command = {"type": "clear"}
                        break
                    if self._inflight and time.monotonic() - self._inflight_since > 8:
                        timed_out = True
                        command = None
                        break
                    if self._ready.is_set() and self._inflight is None and self._pending is not None:
                        command, self._pending = self._pending, None
                        if time.time() - command["created_at"] > MAX_PENDING_AGE:
                            continue
                        self._inflight = command["id"]
                        self._inflight_since = time.monotonic()
                        break
                    self._condition.wait(timeout=0.5)
            if timed_out:
                self._fail(self.MESSAGES["ack_timeout"])
                self._terminate(proc)
                return
            try:
                if proc.stdin is None:
                    raise OSError("stdin unavailable")
                # Notification text is JSON data only; it never becomes a shell command.
                proc.stdin.write(json.dumps(command, ensure_ascii=False, separators=(",", ":")) + "\n")
                proc.stdin.flush()
            except (OSError, ValueError):
                self._fail(self.MESSAGES["write_failed"])
                return
            if command["type"] == "stop":
                return

    @staticmethod
    def _terminate(process):
        try:
            process.terminate()
        except OSError:
            return
        try:
            process.wait(timeout=0.5)
        except (subprocess.TimeoutExpired, OSError):
            try:
                process.kill()
            except OSError:
                pass

    def close(self):
        with self._condition:
            if self._closed:
                return
            self._closed = True
            self._pending = None
            self._status["available"] = False
            self._status["message"] = self.MESSAGES["closed"]
            process = self._process
            self._condition.notify_all()
        if process is not None:
            try:
                process.wait(timeout=0.5)
            except (subprocess.TimeoutExpired, OSError):
                self._terminate(process)
