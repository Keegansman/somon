import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest


ROOT = Path(__file__).resolve().parents[1]


class LauncherSourceTests(unittest.TestCase):
    def test_default_launcher_requires_native_host_and_logs_without_starting_python(self):
        launcher = (ROOT / 'INICIAR.bat').read_bytes()
        self.assertNotIn(b'\n', launcher.replace(b'\r\n', b''))
        normal, backend = launcher.split(b'\r\n:backend\r\n', 1)
        self.assertIn(b'goto missing_host', normal)
        self.assertIn(b'desktop-startup.log', normal)
        self.assertIn(b'MessageBox]::Show', normal)
        self.assertNotIn(b'python.exe', normal)
        self.assertIn(b'"runtime\\python.exe" "server.py" %*', backend)
        gui, _ = (ROOT / 'ABRIR_APP.bat').read_text().split(':backend\n', 1)
        self.assertIn('"%~dp0INICIAR.bat"', gui)

    def test_native_source_uses_captionless_maximized_frame_and_silent_runtime(self):
        host = (ROOT / 'desktop' / 'CoachWindow.cs').read_text(encoding='utf-8')
        self.assertIn('FormBorderStyle = FormBorderStyle.Sizable;', host)
        self.assertNotIn('protected override CreateParams', host)
        self.assertIn('ShowInTaskbar = true;', host)
        self.assertIn('ControlBox = true;', host)
        self.assertIn('MinimizeBox = true;', host)
        self.assertIn('MaximizeBox = true;', host)
        self.assertIn('WindowState = FormWindowState.Maximized;', host)
        self.assertIn('Screen.FromPoint(Cursor.Position).WorkingArea', host)
        self.assertIn('SetProcessDpiAwarenessContext', host)
        self.assertIn('minimizeWindowButton.Click +=', host)
        self.assertIn('closeWindowButton.Click += (s, e) => Close();', host)
        self.assertIn('UseShellExecute = false, CreateNoWindow = true', host)
        self.assertIn('backend.WaitForExit();', host)
        self.assertIn('if (stopped) stopped = await WaitForBackendState(false);', host)

    def test_maximized_geometry_uses_the_proposed_monitor_work_area(self):
        host = (ROOT / 'desktop' / 'CoachWindow.cs').read_text(encoding='utf-8')
        position_handler, _, sizing_handler = host.partition('// WM_WINDOWPOSCHANGING')
        self.assertIn('m.Msg == 0x0046', position_handler)
        self.assertIn('limits.SetMaximizedArea(monitor.Bounds, monitor.WorkingArea);', position_handler)
        sizing_handler, _, client_handler = sizing_handler.partition('// WM_NCCALCSIZE')
        self.assertIn('NativeFrame.IsZoomed(m.HWnd) && !NativeFrame.IsIconic(m.HWnd)', sizing_handler)
        self.assertIn('Screen.FromRectangle(requested).WorkingArea', sizing_handler)
        self.assertIn('position.FitWorkArea(requested, workArea);', sizing_handler)
        self.assertIn('FitActualMaximizedBounds(m.HWnd);', sizing_handler)
        self.assertIn('if (NativeFrame.IsZoomed(m.HWnd))', client_handler)
        self.assertIn('original.RestrictTo(Screen.FromRectangle(original.Bounds).WorkingArea);', client_handler)
        self.assertIn('if (actual.Bounds == workArea) return;', client_handler)
        self.assertIn('QueuePositionFlags | SwpNoSendChanging', client_handler)
        self.assertNotIn('TopMost = true', host)

    def test_custom_caption_routes_its_buttons_to_the_native_window(self):
        host = (ROOT / 'desktop' / 'CoachWindow.cs').read_text(encoding='utf-8')
        self.assertIn('minimizeWindowButton.Click += (s, e) => RunWindowButtonCommand(NativeFrame.SwMinimize);', host)
        self.assertRegex(host, r'maximizeWindowButton\.Click \+= \(s, e\) => RunWindowButtonCommand\(\s+NativeFrame\.MaximizeOrRestoreCommand\(NativeFrame\.IsZoomed\(Handle\)\)\);')
        command = host.split('void RunWindowButtonCommand', 1)[1].split('protected override void OnHandleCreated', 1)[0]
        self.assertIn('IntPtr hwnd = Handle;', command)
        self.assertIn('ShowWindow(hwnd, command);', command)
        self.assertIn('if (NativeFrame.IsIconic(Handle)) ShowWindow(Handle, NativeFrame.SwRestore);', host)
        self.assertIn('closeWindowButton.Click += (s, e) => Close();', host)
        self.assertNotIn('SendSystemCommand', host)
        self.assertIn('SetWindowPos(Handle, IntPtr.Zero, 0, 0, 0, 0, RefreshFrameFlags);', host)
        self.assertIn('client.Top = original.Top;', host)
        hit_test = host.split('// WM_NCHITTEST:', 1)[1].split('base.WndProc(ref m);', 1)[0]
        self.assertLess(hit_test.index('IsWindowButtonAt(minimizeWindowButton, local)'), hit_test.index('NativeFrame.HitTest(local,'))
        self.assertIn('IsWindowButtonAt(maximizeWindowButton, local)', hit_test)
        self.assertIn('m.Result = (IntPtr)1; // HTCLIENT', hit_test)
        for override in ('DwmExtendFrameIntoClientArea', 'TransitionsForcedDisabled', 'AnimateWindow'):
            self.assertNotIn(override, host)


@unittest.skipUnless(os.name == 'nt', 'O iniciador BAT exige Windows.')
@unittest.skipUnless((ROOT / 'runtime' / 'python.exe').is_file(), 'O teste exige o runtime portátil.')
class WindowsLauncherTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.native_tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.native_tmp.cleanup)
        folder = Path(cls.native_tmp.name)
        source = folder / 'Probe.cs'
        source.write_text(
            'using System; using System.IO; '
            'class Probe { static void Main(string[] args) { '
            'File.WriteAllLines("native-received.txt", '
            'new [] { Environment.CurrentDirectory, args.Length.ToString() }); } }',
            encoding='utf-8',
        )
        compiler = Path(os.environ['WINDIR']) / 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
        cls.native_probe = folder / 'SetupCoach.exe'
        result = subprocess.run([str(compiler), '/nologo', '/target:exe',
                                 '/out:' + str(cls.native_probe), str(source)],
                                capture_output=True, timeout=30)
        if result.returncode:
            raise RuntimeError(result.stdout.decode(errors='replace'))

    def install_native_probe(self):
        desktop = self.project / 'desktop'
        desktop.mkdir()
        shutil.copy2(self.native_probe, desktop / 'SetupCoach.exe')

    def test_default_prefers_native_host_without_starting_python(self):
        self.install_native_probe()
        (self.project / 'runtime' / 'python.exe').unlink()
        result = self.run_launcher()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        path = self.project / 'native-received.txt'
        deadline = time.monotonic() + 5
        while not path.exists() and time.monotonic() < deadline:
            time.sleep(.05)
        self.assertEqual(path.read_text().splitlines(), [str(self.project), '0'])
        self.assertFalse((self.project / 'received.json').exists())
        self.assertFalse((self.base / 'isolated-localappdata').exists())

    def test_explicit_browser_bypasses_native_and_preserves_arguments(self):
        self.install_native_probe()
        args = ['--browser', '--label', 'valor com espacos & simbolos']
        result = self.run_launcher(*args)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        received = json.loads((self.project / 'received.json').read_text(encoding='utf-8'))
        self.assertEqual(received['args'], args)
        self.assertEqual(Path(received['cwd']), self.project)
        self.assertFalse((self.project / 'native-received.txt').exists())

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.project = self.base / 'Setup Coach teste & caminhos com espacos'
        self.project.mkdir()
        shutil.copy2(ROOT / 'INICIAR.bat', self.project / 'INICIAR.bat')
        shutil.copy2(ROOT / 'ABRIR_APP.bat', self.project / 'ABRIR_APP.bat')
        shutil.copytree(ROOT / 'runtime', self.project / 'runtime', copy_function=self.copy_runtime_file)
        (self.project / 'server.py').write_text(
            "import json, os, sys\n"
            "from pathlib import Path\n"
            "Path('received.json').write_text(json.dumps({'cwd': str(Path.cwd()), 'args': sys.argv[1:]}), encoding='utf-8')\n"
            "raise SystemExit(int(os.environ.get('SETUP_COACH_TEST_EXIT', '0')))\n",
            encoding='utf-8',
        )

    @staticmethod
    def copy_runtime_file(source, target):
        try:
            os.link(source, target)
        except OSError:
            shutil.copy2(source, target)
        return target

    def run_launcher(self, *args, exit_code=0, launcher='INICIAR.bat'):
        env = os.environ.copy()
        env['LOCALAPPDATA'] = str(self.base / 'isolated-localappdata')
        env['SETUP_COACH_TEST_EXIT'] = str(exit_code)
        command = subprocess.list2cmdline([str(self.project / launcher), *args])
        comspec = os.environ.get('COMSPEC', 'cmd.exe')
        return subprocess.run(
            f'"{comspec}" /d /s /c "{command}"',
            cwd=self.base,
            env=env,
            input='\n',
            capture_output=True,
            encoding='utf-8',
            errors='replace',
            timeout=20,
        )

    def test_project_directory_and_development_arguments_reach_server(self):
        args = ['--data-dir', r'.\.dev-data', '--no-browser', '--no-voice', '--no-notifications', '--label', 'valor com espacos & simbolos']
        result = self.run_launcher(*args)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        received = json.loads((self.project / 'received.json').read_text(encoding='utf-8'))
        self.assertEqual(Path(received['cwd']), self.project)
        self.assertEqual(received['args'], args)
        self.assertFalse((self.base / 'isolated-localappdata').exists())

    def test_server_failure_preserves_exit_code(self):
        result = self.run_launcher('--no-browser', exit_code=7)
        self.assertEqual(result.returncode, 7, result.stdout + result.stderr)
        self.assertIn('O aplicativo nao conseguiu iniciar.', result.stdout)

    def test_missing_runtime_returns_error_without_running_server(self):
        (self.project / 'runtime' / 'python.exe').unlink()
        result = self.run_launcher('--no-browser')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('O pacote esta incompleto.', result.stdout)
        self.assertFalse((self.project / 'received.json').exists())

    @unittest.skipUnless((ROOT / 'runtime' / 'pythonw.exe').is_file(), 'O teste exige Python GUI.')
    def test_app_launcher_runs_gui_runtime_with_arguments_and_correct_directory(self):
        args = ['--browser', '--label', 'valor com espacos & simbolos']
        result = self.run_launcher(*args, launcher='ABRIR_APP.bat')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        path = self.project / 'received.json'
        deadline = time.monotonic() + 5
        while not path.exists() and time.monotonic() < deadline:
            time.sleep(.05)
        self.assertTrue(path.is_file(), 'O Python GUI não executou o servidor de prova.')
        received = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(Path(received['cwd']), self.project)
        self.assertEqual(received['args'], args)
        self.assertFalse((self.base / 'isolated-localappdata').exists())

    def test_app_launcher_reports_missing_gui_runtime_without_starting_server(self):
        (self.project / 'runtime' / 'pythonw.exe').unlink(missing_ok=True)
        result = self.run_launcher('--browser', launcher='ABRIR_APP.bat')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('O pacote esta incompleto.', result.stdout)
        self.assertFalse((self.project / 'received.json').exists())


if __name__ == '__main__':
    unittest.main()
