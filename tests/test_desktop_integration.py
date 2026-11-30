"""Launcher orchestration only: no real browser, server, client or user data."""
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import ANY, MagicMock, patch

import server


class DesktopLauncherIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.directory = Path(self.tmp.name)
        self.stdout, self.stderr = io.StringIO(), io.StringIO()
        self.argv = ['server.py', '--data-dir', str(self.directory), '--no-voice',
                     '--no-notifications', '--no-overlay']
        self.launcher = MagicMock()
        self.launcher.existing_session.return_value = None
        self.instance = MagicMock()
        self.app = MagicMock()
        self.httpd = MagicMock()
        self.httpd.origin = 'http://127.0.0.1:54321'
        self.httpd.token = 'SESSION_TOKEN_NOT_FOR_ERROR_MESSAGES'
        self.url = self.httpd.origin + '/#token=' + self.httpd.token
        for target, replacement in [('server.desktop_launcher', self.launcher),
                                    ('server.sys.stdout', self.stdout),
                                    ('server.sys.stderr', self.stderr)]:
            patcher = patch(target, replacement, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.lock_factory = self._patch('server.InstanceLock', return_value=self.instance)
        self.app_factory = self._patch('server.CoachApp', return_value=self.app)
        self.server_factory = self._patch('server.LocalHTTPServer', return_value=self.httpd)
        self.timer = self._patch('server.threading.Timer')
        self.startup_error = self._patch('server._startup_error', create=True)
        self.desktop_log = self._patch('server._desktop_startup_log')

    def _patch(self, target, **kwargs):
        patcher = patch(target, **kwargs)
        result = patcher.start()
        self.addCleanup(patcher.stop)
        return result

    def run_main(self, *args):
        with patch.object(server.sys, 'argv', self.argv + list(args)):
            return server.main()

    def locked(self, valid=True):
        self.lock_factory.side_effect = RuntimeError('O Setup Coach já está aberto.')
        self.launcher.existing_session.return_value = self.url if valid else None

    def assert_no_new_instance_or_cleanup(self):
        self.app_factory.assert_not_called()
        self.server_factory.assert_not_called()
        self.launcher.publish_session.assert_not_called()
        self.launcher.clear_session.assert_not_called()
        self.instance.close.assert_not_called()
        self.timer.assert_not_called()

    def test_second_launch_reuses_verified_session_and_opens_app_window(self):
        self.locked()
        self.assertEqual(self.run_main(), 0)
        self.launcher.existing_session.assert_called_once_with(self.directory)
        self.launcher.open_panel.assert_called_once_with(
            self.url, directory=self.directory, browser=False)
        self.assert_no_new_instance_or_cleanup()
        self.startup_error.assert_not_called()

    def test_browser_flag_reopens_existing_session_in_a_browser_tab(self):
        self.locked()
        self.assertEqual(self.run_main('--browser'), 0)
        self.launcher.open_panel.assert_called_once_with(
            self.url, directory=self.directory, browser=True)
        self.assert_no_new_instance_or_cleanup()

    def test_no_browser_reuse_does_not_open_any_window_or_start_a_new_app(self):
        self.locked()
        self.assertEqual(self.run_main('--no-browser'), 0)
        self.launcher.existing_session.assert_called_once_with(self.directory)
        self.launcher.open_panel.assert_not_called()
        self.assert_no_new_instance_or_cleanup()

    def test_window_launch_failure_reports_a_fixed_error_without_session_token(self):
        self.locked()
        self.launcher.open_panel.return_value = False
        self.assertEqual(self.run_main(), 0)
        self.startup_error.assert_called_once()
        message = self.startup_error.call_args.args[0]
        self.assertIn('janela do Setup Coach', message)
        self.assertNotIn(self.url, message)
        self.assert_no_new_instance_or_cleanup()

    def test_native_start_stops_its_server_if_the_window_cannot_start(self):
        self.launcher.open_panel.return_value = False
        self.httpd.serve_forever.side_effect = lambda **kwargs: self.timer.call_args.args[1]()
        self.assertEqual(self.run_main('--desktop'), 1)
        self.launcher.open_panel.assert_called_once_with(self.url, directory=self.directory,
            browser=False, native_only=True, startup_window=True, on_native_failure=ANY)
        self.httpd.shutdown.assert_called_once_with()
        self.app.close.assert_called_once_with()
        self.launcher.clear_session.assert_called_once_with(self.directory, self.httpd.token)
        self.instance.close.assert_called_once_with()
        self.assertNotIn(self.httpd.token, repr(self.desktop_log.call_args_list))
        self.assertNotIn(self.httpd.token, self.stdout.getvalue())

    def test_initial_native_process_failure_stops_only_the_new_session(self):
        def run_window(url, **options):
            options['on_native_failure']()
            return True

        self.launcher.open_panel.side_effect = run_window
        self.httpd.serve_forever.side_effect = lambda **kwargs: self.timer.call_args.args[1]()
        self.assertEqual(self.run_main('--desktop'), 1)
        self.httpd.shutdown.assert_called_once_with()
        self.launcher.clear_session.assert_called_once_with(self.directory, self.httpd.token)

    def test_native_reactivation_failure_does_not_stop_the_existing_server(self):
        self.locked()
        self.launcher.open_panel.return_value = False
        self.assertEqual(self.run_main('--desktop'), 1)
        self.launcher.open_panel.assert_called_once_with(self.url, directory=self.directory,
            browser=False, native_only=True, startup_window=False)
        self.httpd.shutdown.assert_not_called()
        self.assert_no_new_instance_or_cleanup()

    def test_old_or_invalid_descriptor_requires_normal_close_without_touching_old_app(self):
        self.locked(valid=False)
        self.assertEqual(self.run_main(), 1)
        self.startup_error.assert_called_once()
        self.launcher.open_panel.assert_not_called()
        self.assert_no_new_instance_or_cleanup()

    def test_new_server_publishes_its_current_origin_and_session_before_serving(self):
        order = []
        self.launcher.publish_session.side_effect = lambda *args: order.append('publish')
        self.app.start.side_effect = lambda: order.append('start')
        self.httpd.serve_forever.side_effect = lambda **kwargs: order.append('serve')
        self.assertEqual(self.run_main('--no-browser'), 0)
        self.launcher.publish_session.assert_called_once_with(
            self.directory, self.httpd.origin, self.httpd.token)
        self.assertEqual(order, ['publish', 'start', 'serve'])
        self.app_factory.assert_called_once_with(
            self.directory, no_voice=True, no_notifications=True, no_overlay=True)
        self.server_factory.assert_called_once_with(('127.0.0.1', 8723), self.app)
        self.launcher.existing_session.assert_not_called()
        self.timer.assert_not_called()
        self.launcher.open_panel.assert_not_called()

    def test_normal_start_wires_app_window_opening_to_the_current_session(self):
        self.assertEqual(self.run_main(), 0)
        self.timer.assert_called_once()
        self.assertEqual(self.timer.call_args.args[0], .7)
        self.timer.return_value.start.assert_called_once_with()
        self.launcher.open_panel.assert_not_called()
        self.timer.call_args.args[1]()
        self.launcher.open_panel.assert_called_once_with(
            self.url, directory=self.directory, browser=False)

    def test_new_server_browser_flag_uses_the_same_session_in_a_browser_tab(self):
        self.assertEqual(self.run_main('--browser'), 0)
        self.timer.call_args.args[1]()
        self.launcher.open_panel.assert_called_once_with(
            self.url, directory=self.directory, browser=True)

    def test_descriptor_failure_does_not_prevent_app_or_leak_raw_error(self):
        self.launcher.publish_session.side_effect = OSError('PRIVATE_PATH_AND_SECRET')
        self.assertEqual(self.run_main('--no-browser'), 0)
        self.app.start.assert_called_once_with()
        self.httpd.serve_forever.assert_called_once_with(poll_interval=.3)
        self.startup_error.assert_not_called()
        self.assertNotIn('PRIVATE_PATH_AND_SECRET', self.stdout.getvalue() + self.stderr.getvalue())

    def test_shutdown_removes_only_its_session_and_closes_every_new_resource(self):
        self.assertEqual(self.run_main('--no-browser'), 0)
        self.launcher.clear_session.assert_called_once_with(self.directory, self.httpd.token)
        self.app.close.assert_called_once_with()
        self.httpd.server_close.assert_called_once_with()
        self.instance.close.assert_called_once_with()

    def test_startup_failure_before_http_server_does_not_clear_another_session(self):
        self.app_factory.side_effect = ValueError('Configuração indisponível.')
        self.assertEqual(self.run_main('--no-browser'), 1)
        self.startup_error.assert_called_once()
        self.launcher.publish_session.assert_not_called()
        self.launcher.clear_session.assert_not_called()
        self.instance.close.assert_called_once_with()

    def test_requested_zero_port_is_preserved_and_does_not_fallback_on_failure(self):
        self.server_factory.side_effect = OSError('porta indisponível')
        self.assertEqual(self.run_main('--port', '0', '--no-browser'), 1)
        self.server_factory.assert_called_once_with(('127.0.0.1', 0), self.app)
        self.launcher.publish_session.assert_not_called()
        self.launcher.clear_session.assert_not_called()
        self.app.close.assert_called_once_with()
        self.instance.close.assert_called_once_with()

    def test_busy_default_port_falls_back_and_publishes_actual_bound_origin(self):
        self.server_factory.side_effect = [OSError('porta ocupada'), self.httpd]
        self.assertEqual(self.run_main('--no-browser'), 0)
        self.assertEqual(self.server_factory.call_count, 2)
        self.assertEqual(self.server_factory.call_args.args[0], ('127.0.0.1', 0))
        self.launcher.publish_session.assert_called_once_with(
            self.directory, self.httpd.origin, self.httpd.token)


if __name__ == '__main__':
    unittest.main()
