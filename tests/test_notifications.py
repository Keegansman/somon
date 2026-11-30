"""Worker protocol tests; these do not claim to verify Windows banner delivery."""
import json
import os
from pathlib import Path
import queue
import subprocess
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import notifications


class FakeOutput:
    def __init__(self):
        self.lines = queue.Queue()

    def readline(self, limit):
        return self.lines.get(timeout=3)[:limit]


class FakeInput:
    def __init__(self, process):
        self.process = process

    def write(self, line):
        packet = json.loads(line)
        with self.process.condition:
            self.process.commands.append(packet)
            self.process.condition.notify_all()
        if packet["type"] == "stop":
            self.process.finish()
        elif self.process.acknowledge:
            kind = "sent" if packet["type"] == "notify" else "cleared"
            self.process.emit({"type": kind, "id": packet.get("id", "")})
        return len(line)

    def flush(self):
        pass


class FakeProcess:
    """A live stdin/stdout subprocess substitute, including EOF and timeouts."""
    def __init__(self, ready=True, acknowledge=True, available=True):
        self.stdout = FakeOutput()
        self.stdin = FakeInput(self)
        self.condition = threading.Condition()
        self.commands = []
        self.done = threading.Event()
        self.returncode = None
        self.acknowledge = acknowledge
        self.terminated = False
        if ready:
            self.state(available, packet_type="ready")

    def emit(self, packet):
        self.stdout.lines.put(json.dumps(packet) + "\n")

    def state(self, available, packet_type="state"):
        self.emit({
            "type": packet_type, "available": available,
            "setting": "Enabled" if available else "DisabledForApplication",
            "message": "Pronto" if available else "Desativado no Windows",
        })

    def wait_commands(self, count, timeout=2):
        with self.condition:
            ok = self.condition.wait_for(lambda: len(self.commands) >= count, timeout)
            if not ok:
                raise AssertionError("worker did not receive command in time")
            return list(self.commands)

    def finish(self):
        if not self.done.is_set():
            self.returncode = 0
            self.done.set()
            self.stdout.lines.put("")

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        if not self.done.wait(timeout):
            raise subprocess.TimeoutExpired("fake notifier", timeout)
        return self.returncode

    def terminate(self):
        self.terminated = True
        self.finish()

    def kill(self):
        self.terminate()


class NotificationTests(unittest.TestCase):
    def wait_for(self, predicate, timeout=2):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(0.005)
        self.fail("notification state did not settle in time")

    def start_service(self, **kwargs):
        process = FakeProcess(**kwargs)
        # Replacing this module's os reference avoids changing global os.name,
        # which would make pathlib use WindowsPath on the Linux test runner.
        fake_os = SimpleNamespace(name="nt", environ=dict(os.environ))
        os_patch = patch.object(notifications, "os", fake_os)
        popen_patch = patch.object(notifications.subprocess, "Popen", return_value=process)
        os_patch.start()
        popen = popen_patch.start()
        self.addCleanup(os_patch.stop)
        self.addCleanup(popen_patch.stop)
        service = notifications.WindowsNotifications()
        self.addCleanup(service.close)
        self.wait_for(lambda: service._process is process)
        if kwargs.get("ready", True):
            self.wait_for(lambda: service.status()["windows_setting"] != "unknown")
        return service, process, popen

    def test_disabled_and_non_windows_never_spawn(self):
        with patch.object(notifications.subprocess, "Popen") as popen:
            disabled = notifications.WindowsNotifications(enabled=False)
            self.assertFalse(disabled.notify("Vida", "Aviso"))
            disabled.clear()
            disabled.close()
            with patch.object(notifications, "os", SimpleNamespace(name="posix")):
                unsupported = notifications.WindowsNotifications()
            self.assertFalse(unsupported.status()["available"])
            self.assertIn("Windows 10/11", unsupported.status()["message"])
            unsupported.close()
            popen.assert_not_called()

    def test_first_command_is_sent_without_second_command(self):
        service, process, _ = self.start_service()
        self.assertTrue(service.notify("Vida", "Sua vida está baixa.", "health"))
        packet = process.wait_commands(1)[0]
        self.assertEqual(packet["type"], "notify")
        self.wait_for(lambda: service.status()["sent"] == 1)
        self.assertIn("encaminhado ao Windows", service.status()["message"])

    def test_one_persistent_worker_and_text_is_json_only(self):
        service, process, popen = self.start_service()
        hostile_text = "É um teste: $(whoami); <toast> & \"aspas\" `comando`"
        for count in range(1, 4):
            self.assertTrue(service.notify("Notificação", hostile_text, "test"))
            process.wait_commands(count)
            self.wait_for(lambda: service.status()["sent"] == count)
        popen.assert_called_once()
        argv = popen.call_args.args[0]
        self.assertNotIn(hostile_text, " ".join(argv))
        self.assertNotIn("shell", popen.call_args.kwargs)
        self.assertTrue(all(c["body"] == hostile_text for c in process.commands))
        self.assertEqual(popen.call_args.kwargs["env"]["SETUP_COACH_HOME"], str(Path(notifications.__file__).resolve().parent))

    def test_text_bounded_sanitized_and_invalid_input_rejected(self):
        service, process, _ = self.start_service()
        self.assertFalse(service.notify(None, "Body"))
        self.assertFalse(service.notify("Title", {"text": "Body"}))
        self.assertFalse(service.notify("\x00\n", "Body"))
        self.assertTrue(service.notify("á\x00" * 150, "😀\ud800\n" * 600, "unsupported"))
        packet = process.wait_commands(1)[0]
        self.assertEqual(packet["title"], "á" * 100)
        self.assertEqual(packet["body"], "😀" * 500)
        self.assertEqual(packet["kind"], "info")

    def test_matchup_kind_is_preserved_as_json_data(self):
        service, process, popen = self.start_service()
        self.assertTrue(service.notify("Desvantagem confirmada", "10 CS atrás na função informada.", "matchup"))
        packet = process.wait_commands(1)[0]
        self.assertEqual(packet["kind"], "matchup")
        self.assertEqual(packet["body"], "10 CS atrás na função informada.")
        self.wait_for(lambda: service.status()["sent"] == 1)
        popen.assert_called_once()

    def test_pending_queue_keeps_only_latest(self):
        service, process, _ = self.start_service(acknowledge=False)
        service.notify("A", "First")
        first = process.wait_commands(1)[0]
        service.notify("B", "Outdated")
        service.notify("C", "Latest")
        process.emit({"type": "sent", "id": first["id"]})
        commands = process.wait_commands(2)
        self.assertEqual([c["title"] for c in commands], ["A", "C"])

    def test_clear_drops_pending_and_does_not_wait_for_old_ack(self):
        service, process, _ = self.start_service(acknowledge=False)
        service.notify("A", "Shown")
        first = process.wait_commands(1)[0]
        service.notify("B", "Pending")
        service.clear()
        commands = process.wait_commands(2)
        self.assertEqual(commands[1], {"type": "clear"})
        process.emit({"type": "sent", "id": first["id"]})
        process.emit({"type": "cleared"})
        self.wait_for(lambda: service._inflight is None)
        with service._lock:
            self.assertIsNone(service._pending)

    def test_late_clear_ack_does_not_release_a_newer_notification(self):
        service, process, _ = self.start_service(acknowledge=False)
        service.clear()
        self.assertEqual(process.wait_commands(1)[0], {"type": "clear"})
        service.notify("B", "New notification")
        second = process.wait_commands(2)[1]
        # A clear ACK has no notification ID. It cannot acknowledge B even if
        # B was written while the ACK was still travelling through stdout.
        service._handle_packet({"type": "cleared"})
        with service._lock:
            self.assertEqual(service._inflight, second["id"])

    def test_stale_pending_alert_is_discarded(self):
        service, process, _ = self.start_service(acknowledge=False)
        service.notify("A", "Current")
        first = process.wait_commands(1)[0]
        service.notify("B", "Expired")
        with service._lock:
            service._pending["created_at"] -= notifications.MAX_PENDING_AGE + 1
        process.emit({"type": "sent", "id": first["id"]})
        self.wait_for(lambda: service._pending is None)
        self.assertEqual(len(process.commands), 1)

    def test_windows_permission_refresh_recovers_without_notify(self):
        service, process, _ = self.start_service(available=False)
        self.assertFalse(service.notify("Title", "Body"))
        process.state(True)
        self.wait_for(lambda: service.status()["available"])
        self.assertTrue(service.notify("Title", "Body"))
        process.wait_commands(1)
        process.state(False)
        self.wait_for(lambda: not service.status()["available"])
        self.assertFalse(service.notify("Title", "Body"))

    def test_error_is_visible_and_blocks_additional_enqueue(self):
        service, process, _ = self.start_service()
        process.emit({"type": "error", "message": "O Windows recusou o aviso."})
        self.wait_for(lambda: bool(service.status()["last_error"]))
        self.assertFalse(service.status()["available"])
        self.assertFalse(service.notify("Title", "Body"))
        self.assertEqual(service.status()["last_error"], "O Windows recusou o aviso.")

    def test_startup_timeout_is_bounded(self):
        with patch.object(notifications, "STARTUP_TIMEOUT", 0.05):
            service, process, _ = self.start_service(ready=False)
            self.wait_for(lambda: process.terminated)
            self.assertFalse(service.status()["available"])
            self.assertIn("demorou", service.status()["message"])

    def test_unexpected_worker_exit_is_reported(self):
        service, process, _ = self.start_service()
        process.finish()
        self.wait_for(lambda: not service.status()["available"])
        self.assertIn("encerrou", service.status()["message"])

    def test_close_is_idempotent_and_stops_worker(self):
        service, process, _ = self.start_service()
        service.close()
        service.close()
        self.assertIsNotNone(process.poll())
        self.assertFalse(service.notify("Title", "Body"))
        self.assertFalse(service.status()["available"])
        self.assertEqual(len([c for c in process.commands if c["type"] == "stop"]), 1)

    def test_status_copy_cannot_modify_service(self):
        service, _, _ = self.start_service()
        service.status()["available"] = False
        self.assertTrue(service.status()["available"])

    def test_static_worker_fits_windows_command_line_limit(self):
        # The package embeds the trusted script in -Command to avoid changing
        # execution policy. CreateProcessW imposes a 32,767 UTF-16-unit limit.
        script = (Path(notifications.__file__).resolve().parent / "notifier.ps1").read_text(encoding="utf-8")
        argv = [r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-STA", "-Command", script]
        command = subprocess.list2cmdline(argv)
        self.assertLess(len(command.encode("utf-16-le")) // 2 + 1, 32767)


@unittest.skipUnless(os.name == "nt", "Requires native Windows PowerShell and shell-link COM")
class NativeNotificationTests(unittest.TestCase):
    """Isolated native regression checks; these never send a notification."""

    def run_powershell(self, script, **extra_env):
        executable = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        result = subprocess.run(
            [str(executable), "-NoLogo", "-NoProfile", "-NonInteractive", "-STA", "-Command", script],
            capture_output=True, encoding="utf-8", errors="replace", timeout=20,
            env=dict(os.environ, **extra_env), creationflags=subprocess.CREATE_NO_WINDOW,
        )
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        return [json.loads(line) for line in result.stdout.splitlines() if line.strip()]

    def test_existing_own_shortcut_can_be_updated_and_unrelated_is_preserved(self):
        source = Path(notifications.__file__).with_name("notifier.ps1").read_text(encoding="utf-8")
        interop = source.split("-TypeDefinition @'\n", 1)[1].split("\n'@", 1)[0]
        script = "$ErrorActionPreference = 'Stop'\nAdd-Type -ReferencedAssemblies 'System.Core.dll' -TypeDefinition @'\n" + interop + "\n'@\n" + r'''
$base = $env:SETUP_COACH_TEST_DIR
$shortcut = Join-Path $base 'native-test.lnk'
$first = Join-Path $base 'first.bat'
$second = Join-Path $base 'second.bat'
[SetupCoachNative.Identity]::EnsureShortcut($shortcut, $first, $base, '', 'SetupPro.SetupCoach.Test')
[SetupCoachNative.Identity]::EnsureShortcut($shortcut, $second, $base, '', 'SetupPro.SetupCoach.Test')
$foreignRejected = $false
try { [SetupCoachNative.Identity]::EnsureShortcut($shortcut, $first, $base, '', 'SetupPro.Other') } catch { $foreignRejected = $true }
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($shortcut)
$updated = [string]::Equals($link.TargetPath, $second, [StringComparison]::OrdinalIgnoreCase)
[Console]::WriteLine((@{updated=$updated; foreign_rejected=$foreignRejected} | ConvertTo-Json -Compress))
'''
        with tempfile.TemporaryDirectory(prefix="setup-coach-native-") as directory:
            for name in ("first.bat", "second.bat"):
                (Path(directory) / name).write_bytes(b"@echo off\r\n")
            packets = self.run_powershell(script, SETUP_COACH_TEST_DIR=directory)
        self.assertEqual(packets, [{"updated": True, "foreign_rejected": True}])

    def test_first_use_setting_is_unknown_and_explicit_windows_blocks_are_respected(self):
        source = Path(notifications.__file__).with_name("notifier.ps1").read_text(encoding="utf-8")
        send_packet = source[source.index("function Send-Packet"):source.index("function Limit-Text")]
        publish_setting = source[source.index("function Publish-Setting"):source.index("\ntry {", source.index("function Publish-Setting"))]
        script = r'''
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public class TestNotificationSetting {
    public string State = "unknown";
    public string Setting {
        get {
            if (State == "unknown") throw new COMException("Not registered yet", unchecked((int)0x80070490));
            if (State == "unexpected") throw new COMException("Unexpected error", unchecked((int)0x80070005));
            return State;
        }
    }
}
'@
''' + send_packet + publish_setting + r'''
$script:notifier = New-Object TestNotificationSetting
$script:lastSetting = ''
$script:lastSettingsCheck = [DateTime]::MinValue
if (-not (Publish-Setting 'ready' $true)) { throw 'First attempt was blocked.' }
$script:notifier.State = 'Enabled'
if (-not (Publish-Setting)) { throw 'Enabled state was blocked.' }
foreach ($state in @('DisabledForApplication', 'DisabledForUser', 'DisabledByGroupPolicy', 'DisabledByManifest')) {
    $script:notifier.State = $state
    if (Publish-Setting) { throw 'An explicit Windows block was ignored.' }
}
$script:notifier.State = 'unexpected'
$propagated = $false
try { $null = Publish-Setting } catch { $propagated = $true }
if (-not $propagated) { throw 'An unexpected settings failure was hidden.' }
'''
        packets = self.run_powershell(script)
        self.assertEqual(packets[0]["setting"], "unknown")
        self.assertTrue(packets[0]["available"])
        self.assertIn("Primeiro uso", packets[0]["message"])
        self.assertEqual(packets[1]["setting"], "Enabled")
        self.assertTrue(packets[1]["available"])
        self.assertEqual(len(packets), 6)
        self.assertTrue(all(not packet["available"] for packet in packets[2:]))


if __name__ == "__main__":
    unittest.main()
