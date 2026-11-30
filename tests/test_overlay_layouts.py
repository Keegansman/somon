import copy
import unittest

from overlay_layouts import (DEFAULT_OVERLAY_LAYOUTS, choose_secondary_monitor,
                             normalized_bounds, validate_component, validate_layouts)


class OverlayLayoutTests(unittest.TestCase):
    def test_defaults_are_separate_per_game_mode_and_fit_a_work_area(self):
        layouts = validate_layouts(DEFAULT_OVERLAY_LAYOUTS)
        self.assertEqual(set(layouts), {'RIFT', 'ARAM'})
        for mode in layouts.values():
            for panel in mode.values():
                left, top, width, height = normalized_bounds(1920, 1040, panel)
                self.assertGreaterEqual(left, 0)
                self.assertGreaterEqual(top, 0)
                self.assertLessEqual(left + width, 1920)
                self.assertLessEqual(top + height, 1040)

    def test_layout_rejects_nonfinite_values_and_panels_outside_preview(self):
        for component in (
            {'x': float('nan'), 'y': 0, 'w': .2, 'h': .2, 'visible': True},
            {'x': .9, 'y': 0, 'w': .2, 'h': .2, 'visible': True},
            {'x': 0, 'y': 0, 'w': .2, 'h': .2, 'visible': 1},
        ):
            with self.subTest(component=component), self.assertRaises(ValueError):
                validate_component(component)

    def test_invalid_mode_and_unknown_panel_fail_closed(self):
        with self.assertRaises(ValueError):
            validate_layouts({'TFT': {}})
        with self.assertRaises(ValueError):
            validate_layouts({'RIFT': {'unknown': {}}})

    def test_layout_edit_does_not_mutate_defaults(self):
        layouts = copy.deepcopy(DEFAULT_OVERLAY_LAYOUTS)
        layouts['RIFT']['alerts']['x'] = .5
        validate_layouts(layouts)
        self.assertNotEqual(DEFAULT_OVERLAY_LAYOUTS['RIFT']['alerts']['x'], .5)

    def test_second_monitor_selection_falls_back_to_primary(self):
        self.assertEqual(choose_secondary_monitor([1, 2], 1), 2)
        self.assertEqual(choose_secondary_monitor([1], 1), 1)
        self.assertEqual(choose_secondary_monitor([], 1), 1)
