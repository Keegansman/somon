"""Transparency preferences use only temporary data and mocked overlay services."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from engine import DEFAULT_SETTINGS, Engine
from server import CoachApp, validate_settings


FIELDS = ('overlay_transparency', 'purchase_overlay_transparency')


class TransparencyValidationTests(unittest.TestCase):
    def test_defaults_are_independent_and_keep_silent_channels(self):
        for field in FIELDS:
            self.assertEqual(DEFAULT_SETTINGS[field], 20)
            self.assertIs(type(DEFAULT_SETTINGS[field]), int)
        self.assertTrue(DEFAULT_SETTINGS['notification_enabled'])
        self.assertFalse(DEFAULT_SETTINGS['voice_enabled'])

    def test_integer_endpoints_are_accepted_without_changing_the_other_channel(self):
        previous = copy.deepcopy(DEFAULT_SETTINGS)
        for field in FIELDS:
            other = next(name for name in FIELDS if name != field)
            for value in (0, 1, 20, 79, 80):
                with self.subTest(field=field, value=value):
                    result = validate_settings(previous, {field: value})
                    self.assertEqual(result[field], value)
                    self.assertIs(type(result[field]), int)
                    self.assertEqual(result[other], 20)
        self.assertEqual(previous, DEFAULT_SETTINGS)

    def test_host_rejects_invalid_values_without_mutating_the_previous_settings(self):
        invalid = (-1, 81, True, False, 20.0, 19.5, float('nan'),
                   float('inf'), '20', None, [], {})
        previous = copy.deepcopy(DEFAULT_SETTINGS)
        expected = copy.deepcopy(previous)
        for field in FIELDS:
            for value in invalid:
                with self.subTest(field=field, value=value):
                    with self.assertRaises(ValueError):
                        validate_settings(previous, {'volume': 35, field: value})
                    self.assertEqual(previous, expected)

    def test_focused_profile_does_not_reset_explicit_transparency(self):
        previous = validate_settings(DEFAULT_SETTINGS, {
            'overlay_transparency': 7, 'purchase_overlay_transparency': 68})
        result = validate_settings(previous, {'coach_profile': 'focused'})
        self.assertEqual([result[name] for name in FIELDS], [7, 68])
        self.assertEqual(result['overlay_duration'], 3)
        result = validate_settings(result, {'coach_profile': 'custom'})
        self.assertEqual([result[name] for name in FIELDS], [7, 68])

    def test_engine_independently_clamps_and_rejects_non_numeric_preferences(self):
        engine = Engine({'overlay_transparency': -9,
                         'purchase_overlay_transparency': 99})
        self.assertEqual([engine.settings[name] for name in FIELDS], [0, 80])
        for field in FIELDS:
            for value in (True, None, '50', float('nan'), float('inf')):
                with self.subTest(field=field, value=value):
                    engine.configure({field: value})
                    self.assertEqual(engine.settings[field], 20)


class TransparencyAppTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.directory = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.app = None
        self.addCleanup(self.close_app)

    def close_app(self):
        if self.app is not None:
            self.app.close()
            self.app = None

    def open_app(self):
        self.app = CoachApp(self.directory, no_voice=True, no_notifications=True,
                            no_overlay=True)
        return self.app

    def test_legacy_settings_receive_defaults_without_resetting_existing_choices(self):
        legacy = copy.deepcopy(DEFAULT_SETTINGS)
        for field in FIELDS:
            legacy.pop(field)
        legacy.update(volume=45, coach_profile='focused', overlay_duration=3,
                      overlay_monitor='active', notification_enabled=False)
        path = self.directory / 'settings.json'
        path.write_text(json.dumps(legacy), encoding='utf-8')
        app = self.open_app()
        self.assertEqual([app.settings[name] for name in FIELDS], [20, 20])
        for name, value in legacy.items():
            self.assertEqual(app.settings[name], value)
        self.assertEqual(app.store.warning, '')
        self.assertIsNone(app.overlay)

    def test_explicit_preferences_survive_restart_and_can_be_changed_independently(self):
        app = self.open_app()
        app.configure({'overlay_transparency': 0, 'purchase_overlay_transparency': 80})
        app.configure({'overlay_transparency': 47})
        expected = copy.deepcopy(app.settings)
        self.close_app()
        app = self.open_app()
        self.assertEqual(app.settings, expected)
        self.assertEqual([app.settings[name] for name in FIELDS], [47, 80])
        self.assertIsNone(app.overlay)

    def test_invalid_mixed_patch_keeps_memory_and_saved_bytes_unchanged(self):
        app = self.open_app()
        app.configure({'overlay_transparency': 15, 'purchase_overlay_transparency': 55})
        original = copy.deepcopy(app.settings)
        saved = (self.directory / 'settings.json').read_bytes()
        for field in FIELDS:
            for value in (-1, 81, True, 20.0, '20', None):
                with self.subTest(field=field, value=value):
                    with self.assertRaises(ValueError):
                        app.configure({'volume': 20, field: value})
                    self.assertEqual(app.settings, original)
                    self.assertEqual((self.directory / 'settings.json').read_bytes(), saved)

    def test_changing_transparency_only_preserves_other_preferences_and_history(self):
        history = [{'id': 'isolated-history', 'champion': 'Ashe', 'completed': False}]
        path = self.directory / 'history.json'
        path.write_text(json.dumps(history), encoding='utf-8')
        before = path.read_bytes()
        app = self.open_app()
        original = copy.deepcopy(app.settings)
        app.configure({'overlay_transparency': 35, 'purchase_overlay_transparency': 65})
        changed = {key for key in app.settings if app.settings[key] != original[key]}
        self.assertEqual(changed, set(FIELDS))
        self.assertEqual(app.history, history)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(app.export()['history'], history)

    def test_status_before_worker_exists_reports_preferences_without_starting_it(self):
        app = self.open_app()
        app.configure({'overlay_transparency': 6, 'purchase_overlay_transparency': 71})
        with patch('server.WindowsOverlay') as factory:
            status = app._overlay_status()
        self.assertEqual(status['transparency'], 6)
        self.assertEqual(status['purchase_transparency'], 71)
        self.assertIsNone(app.overlay)
        factory.assert_not_called()

    def test_ensure_overlay_applies_both_settings_without_sending_cards(self):
        app = self.open_app()
        app.configure({'overlay_transparency': 9, 'purchase_overlay_transparency': 63})
        service = MagicMock()
        with patch('server.WindowsOverlay', return_value=service) as factory:
            self.assertIs(app._ensure_overlay(), service)
        factory.assert_called_once()
        service.set_transparency.assert_called_once_with(9, 63)
        service.set_monitor.assert_called_once_with(app.settings['overlay_monitor'])
        service.set_duration.assert_called_once_with(app.settings['overlay_duration'])
        service.notify.assert_not_called()
        service.show_purchase.assert_not_called()

    def test_save_updates_existing_service_and_disk_without_replacing_it(self):
        app = self.open_app()
        service = app.overlay = MagicMock()
        with patch('server.WindowsOverlay') as factory:
            app.configure({'overlay_transparency': 16,
                           'purchase_overlay_transparency': 57})
        factory.assert_not_called()
        self.assertIs(app.overlay, service)
        service.set_transparency.assert_called_once_with(16, 57)
        saved = json.loads((self.directory / 'settings.json').read_text(encoding='utf-8'))
        self.assertEqual([saved[name] for name in FIELDS], [16, 57])
        service.notify.assert_not_called()
        service.show_purchase.assert_not_called()

    def test_paused_or_disabled_channels_do_not_emit_test_cards_when_saving(self):
        app = self.open_app()
        service = app.overlay = MagicMock()
        app.configure({'paused': True, 'overlay_enabled': False,
                       'purchase_overlay_enabled': False, 'overlay_transparency': 0,
                       'purchase_overlay_transparency': 80})
        service.set_transparency.assert_called_once_with(0, 80)
        service.clear.assert_called()
        service.notify.assert_not_called()
        service.show_purchase.assert_not_called()
        self.assertTrue(app.settings['paused'])
        self.assertFalse(app.settings['overlay_enabled'])
        self.assertFalse(app.settings['purchase_overlay_enabled'])


if __name__ == '__main__':
    unittest.main()
