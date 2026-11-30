"""Saved purchase choices exercised through CoachApp with temporary data only."""

import copy
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server import CoachApp


def choice(champion_id=31, champion_name="Cho'Gath", role='JUNGLE', core=None):
    return {'champion_id': champion_id, 'champion_name': champion_name, 'role': role,
            'build': {'core_ids': list(core or [3084, 3742, 4401]),
                      'starter_ids': [1102], 'boots_ids': [3009]}}


class SavedPlanIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.apps = []
        self.patches = []
        self.app = self.make_app()

    def tearDown(self):
        for app in reversed(self.apps):
            app.close()
        for mocked in reversed(self.patches):
            mocked.stop()
        self.tmp.cleanup()

    def make_app(self):
        app = CoachApp(self.tmp.name, no_voice=True, no_notifications=True, no_overlay=True)
        app.settings.update(mode='live', paused=False, overlay_enabled=False,
                            purchase_overlay_enabled=False)
        # A manual selection normally starts the public price-catalog worker.
        # These tests exercise persistence and routing, never the real client.
        mocked = patch.object(app.purchase_guide, 'start')
        mocked.start()
        self.patches.append(mocked)
        self.apps.append(app)
        return app

    @staticmethod
    def live(app, champion="Cho'Gath", role='JUNGLE', session='match-one', champion_id=None):
        player = {'champion': champion, 'role': role, 'gold_exact': 100.5,
                  'items': [], 'items_available': True}
        if champion_id is not None:
            player['champion_id'] = champion_id
        app.snapshot = {'game_time': 120.0, 'game_mode': 'CLASSIC', 'map_number': 11,
                        'player': player}
        app.connection = 'connected'
        app.current_complete = False
        app.last_good_at = time.monotonic()
        app.engine.session_id = session

    @staticmethod
    def restore(app):
        with app.lock:
            return app._restore_purchase_plan()

    @staticmethod
    def manual(app, plan):
        with patch.object(app.preparation, 'build_plan', return_value=copy.deepcopy(plan)):
            return app.preparation_plan({'preview_id': 'A' * 32, 'index': 0})

    @staticmethod
    def active_ids(app):
        return list((app.purchase_guide._plan or {}).get('core_ids', []))

    def test_manual_choice_is_persisted_without_changing_settings_or_history(self):
        settings, history = copy.deepcopy(self.app.settings), copy.deepcopy(self.app.history)
        plan = choice()
        with patch.object(self.app.preparation, 'apply') as apply:
            response = self.manual(self.app, plan)
        self.assertTrue(response['ok'])
        self.assertEqual(self.app.saved_purchase_plans.get(31, 'JUNGLE'), plan)
        self.assertTrue((Path(self.tmp.name) / 'purchase-plans.json').exists())
        self.assertEqual(self.active_ids(self.app), plan['build']['core_ids'])
        self.assertTrue(self.app.purchase_selection['saved'])
        self.assertFalse(self.app.purchase_selection['restored'])
        self.assertEqual(self.app.settings, settings)
        self.assertEqual(self.app.history, history)
        apply.assert_not_called()

    def test_restart_restores_same_champion_and_role_without_a_new_preview(self):
        self.manual(self.app, choice())
        restarted = self.make_app()
        self.live(restarted)
        with patch.object(restarted.preparation, 'search') as search, \
                patch.object(restarted.preparation, 'apply') as apply, \
                patch.object(restarted.preparation.client, '_request') as client:
            self.restore(restarted)
        self.assertEqual(self.active_ids(restarted), [3084, 3742, 4401])
        self.assertTrue(restarted.purchase_selection['saved'])
        self.assertTrue(restarted.purchase_selection['restored'])
        search.assert_not_called()
        apply.assert_not_called()
        client.assert_not_called()

    def test_same_champion_keeps_separate_choices_for_each_role(self):
        self.app.saved_purchase_plans.save(choice())
        self.app.saved_purchase_plans.save(choice(role='TOP', core=[3084, 3068]))
        self.live(self.app)
        self.restore(self.app)
        self.assertEqual(self.active_ids(self.app), [3084, 3742, 4401])
        self.app.snapshot['player']['role'] = 'TOP'
        self.restore(self.app)
        self.assertEqual(self.active_ids(self.app), [3084, 3068])
        self.assertEqual(self.app.purchase_guide.status(None)['role'], 'TOP')

    def test_accepted_live_reading_restores_without_an_explicit_selection_call(self):
        self.app.saved_purchase_plans.save(choice())
        self.live(self.app)
        snapshot = copy.deepcopy(self.app.snapshot)
        self.app.snapshot = None
        self.app.connection = 'waiting'
        self.app.last_good_at = None
        frame = {'accepted': True, 'snapshot': snapshot, 'reset': False, 'alerts': []}
        with patch.object(self.app.engine, 'update', return_value=frame), \
                patch.object(self.app.player_profiles, 'observe'), \
                patch.object(self.app.preparation, 'apply') as apply, \
                patch.object(self.app.preparation.client, '_request') as client:
            self.app._consume({'activePlayer': {'summonerName': 'isolated fixture'}},
                              'live', time.monotonic())
        self.assertEqual(self.active_ids(self.app), [3084, 3742, 4401])
        self.assertTrue(self.app.purchase_selection['restored'])
        self.assertEqual(self.app.history, [])
        apply.assert_not_called()
        client.assert_not_called()

    def test_valid_champion_id_can_restore_without_a_display_name_match(self):
        self.app.saved_purchase_plans.save(choice())
        self.live(self.app, champion='CHOGATH', champion_id=31)
        with patch.object(self.app.saved_purchase_plans, 'find') as find:
            self.restore(self.app)
        self.assertEqual(self.active_ids(self.app), [3084, 3742, 4401])
        self.assertTrue(self.app.purchase_selection['restored'])
        find.assert_not_called()

    def test_a_new_champion_restores_its_own_saved_sequence(self):
        self.app.saved_purchase_plans.save(choice())
        self.app.saved_purchase_plans.save(choice(19, 'Warwick', core=[6631, 3153, 6333]))
        self.live(self.app)
        self.restore(self.app)
        self.live(self.app, 'Warwick', session='match-two')
        self.restore(self.app)
        self.assertEqual(self.active_ids(self.app), [6631, 3153, 6333])
        self.assertEqual(self.app.purchase_guide.status(None)['champion'], 'Warwick')

    def test_unknown_role_does_not_reuse_a_choice_from_another_role(self):
        self.app.saved_purchase_plans.save(choice())
        self.live(self.app)
        self.restore(self.app)
        self.assertTrue(self.active_ids(self.app))
        self.app.snapshot['player']['role'] = 'AUTO'
        self.restore(self.app)
        self.assertEqual(self.active_ids(self.app), [])
        self.assertFalse(self.app.purchase_selection['restored'])

    def test_missing_choice_clears_previous_champion_without_choosing_a_suggestion(self):
        self.app.saved_purchase_plans.save(choice())
        self.live(self.app)
        self.restore(self.app)
        self.live(self.app, 'Warwick', session='match-two')
        with patch.object(self.app.preparation, 'search') as search, \
                patch.object(self.app.preparation, 'apply') as apply:
            self.restore(self.app)
        self.assertEqual(self.active_ids(self.app), [])
        self.assertFalse(self.app.purchase_selection['saved'])
        self.assertFalse(self.app.purchase_selection['restored'])
        search.assert_not_called()
        apply.assert_not_called()

    def test_missing_role_specific_choice_does_not_fall_back_to_jungle(self):
        self.app.saved_purchase_plans.save(choice())
        self.live(self.app, role='TOP')
        self.restore(self.app)
        self.assertEqual(self.active_ids(self.app), [])
        self.assertIsNone(self.app.saved_purchase_plans.get(31, 'TOP'))

    def test_unsupported_map_clears_previous_plan_and_explains_supported_modes(self):
        self.app.saved_purchase_plans.save(choice())
        self.live(self.app)
        self.restore(self.app)
        self.assertTrue(self.active_ids(self.app))
        self.app.engine.session_id = 'unsupported-map-match'
        self.app.snapshot.update(map_number=30, game_mode='ARENA')
        self.restore(self.app)
        self.assertEqual(self.active_ids(self.app), [])
        guide = self.app.state()['purchase_guide']
        self.assertFalse(guide['selection']['restored'])
        self.assertFalse(guide['selection']['saved'])
        self.assertFalse(guide['available'])
        self.assertIn('Summoner', guide['message'])
        self.assertNotIn('Escolha uma build', guide['message'])

    def test_auto_restore_requires_a_fresh_active_supported_real_game(self):
        self.app.saved_purchase_plans.save(choice())
        for condition in ('demo', 'paused', 'complete', 'disconnected', 'stale', 'unsupported-map', 'shutdown'):
            with self.subTest(condition=condition):
                app = self.make_app()
                self.live(app)
                if condition == 'demo':
                    app.settings['mode'] = 'demo'
                elif condition == 'paused':
                    app.settings['paused'] = True
                elif condition == 'complete':
                    app.current_complete = True
                elif condition == 'disconnected':
                    app.connection = 'disconnected'
                elif condition == 'stale':
                    app.last_good_at -= 10
                elif condition == 'unsupported-map':
                    app.snapshot.update(map_number=30, game_mode='ARENA')
                elif condition == 'shutdown':
                    app.stop_event.set()
                with patch.object(app.purchase_guide, 'set_build') as set_build:
                    self.restore(app)
                set_build.assert_not_called()
                self.assertFalse(app.purchase_selection['restored'])

    def test_lookup_and_repeated_polling_do_not_read_write_or_query(self):
        self.app.saved_purchase_plans.save(choice())
        self.live(self.app)
        with patch.object(self.app.store, 'read', side_effect=AssertionError('poll read disk')), \
                patch.object(self.app.store, 'write', side_effect=AssertionError('poll write disk')), \
                patch.object(self.app.preparation, 'search', side_effect=AssertionError('poll external source')), \
                patch.object(self.app.preparation.client, '_request', side_effect=AssertionError('poll client')), \
                patch.object(self.app.purchase_guide, 'set_build', wraps=self.app.purchase_guide.set_build) as set_build:
            for _ in range(5):
                self.restore(self.app)
        self.assertEqual(set_build.call_count, 1)
        self.assertEqual(self.active_ids(self.app), [3084, 3742, 4401])

    def test_new_session_of_the_same_pair_restores_again(self):
        self.app.saved_purchase_plans.save(choice())
        self.live(self.app)
        self.restore(self.app)
        self.app.purchase_guide.clear_build()
        self.app.engine.session_id = 'match-two'
        self.restore(self.app)
        self.assertEqual(self.active_ids(self.app), [3084, 3742, 4401])
        self.assertTrue(self.app.purchase_selection['restored'])

    def test_restore_starts_price_worker_once_when_app_was_started_in_demo(self):
        self.app.saved_purchase_plans.save(choice())
        self.app.settings['mode'] = 'demo'
        self.app.purchase_guide.start.assert_not_called()
        self.app.configure({'mode': 'live'})
        self.live(self.app)
        with patch.object(self.app.preparation.client, '_request') as client:
            self.restore(self.app)
            self.restore(self.app)
        self.app.purchase_guide.start.assert_called_once_with()
        client.assert_not_called()

    def test_new_manual_choice_wins_over_previous_automatic_choice(self):
        self.app.saved_purchase_plans.save(choice())
        self.live(self.app)
        self.restore(self.app)
        selected = choice(core=[3068, 3742])
        self.manual(self.app, selected)
        self.restore(self.app)
        self.assertEqual(self.active_ids(self.app), [3068, 3742])
        self.assertEqual(self.app.saved_purchase_plans.get(31, 'JUNGLE'), selected)
        self.assertTrue(self.app.purchase_selection['saved'])
        self.assertFalse(self.app.purchase_selection['restored'])

    def test_failed_persistence_does_not_replace_current_manual_choice_with_old_saved_one(self):
        old = choice()
        self.app.saved_purchase_plans.save(old)
        self.live(self.app)
        self.restore(self.app)
        path = Path(self.tmp.name) / 'purchase-plans.json'
        previous = path.read_bytes()
        with patch.object(self.app.store, 'write', return_value=False):
            response = self.manual(self.app, choice(core=[3068]))
        self.restore(self.app)
        self.assertTrue(response['ok'])
        self.assertEqual(self.active_ids(self.app), [3068])
        self.assertEqual(path.read_bytes(), previous)
        self.assertEqual(self.app.saved_purchase_plans.get(31, 'JUNGLE'), old)
        self.assertFalse(self.app.purchase_selection['saved'])
        self.assertFalse(self.app.purchase_selection['restored'])
        self.assertTrue(self.app.purchase_selection['message'])

    def test_selection_status_is_public_but_choices_are_not_added_to_export_or_history(self):
        self.app.saved_purchase_plans.save(choice())
        self.live(self.app)
        self.restore(self.app)
        result = self.app.state()['purchase_guide']['selection']
        self.assertTrue(result['saved'])
        self.assertTrue(result['restored'])
        self.assertIsInstance(result['message'], str)
        result['saved'] = False
        self.assertTrue(self.app.purchase_selection['saved'])
        exported = self.app.export()
        self.assertNotIn('purchase_guide', exported)
        self.assertNotIn('purchase_plans', exported)
        self.assertNotIn('purchase-plans', json.dumps(exported))
        self.assertEqual(self.app.history, [])


if __name__ == '__main__':
    unittest.main()
