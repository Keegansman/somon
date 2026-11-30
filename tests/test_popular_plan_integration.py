"""Saved choices take priority over transient cached builds; isolated app data only."""

import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server import CoachApp


def choice(champion_id=31, champion_name="Cho'Gath", role='JUNGLE', core=None):
    return {'champion_id': champion_id, 'champion_name': champion_name, 'role': role,
            'build': {'core_ids': list(core or [3084, 3742, 4401]),
                      'starter_ids': [1102], 'boots_ids': [3009]}}


def cached_choice(champion_id=31, champion_name="Cho'Gath", role='JUNGLE', core=None):
    result = choice(champion_id, champion_name, role, core)
    result['automatic'] = {'source': 'OP.GG', 'pick_rate': 0.3, 'sample_games': 100,
                           'rank_metric': 'pick_rate', 'cached_at': '2026-10-25T00:00:00+00:00',
                           'stale': False}
    return result


class PopularPlanIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.apps = []
        self.patches = []
        self.clock = 1000.0
        clock = patch('server.time.monotonic', side_effect=lambda: self.clock)
        clock.start()
        self.patches.append(clock)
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
        for target, name, kwargs in ((app.purchase_guide, 'start', {}),
                                     (app.preparation, 'automatic_build',
                                      {'return_value': None, 'create': True})):
            mocked = patch.object(target, name, **kwargs)
            mocked.start()
            self.patches.append(mocked)
        self.apps.append(app)
        return app

    def live(self, app=None, champion="Cho'Gath", role='JUNGLE',
             session='match-one', champion_id=None):
        app = app or self.app
        player = {'champion': champion, 'role': role, 'gold_exact': 100.5,
                  'items': [], 'items_available': True}
        if champion_id is not None:
            player['champion_id'] = champion_id
        app.snapshot = {'game_time': 120.0, 'game_mode': 'CLASSIC', 'map_number': 11,
                        'player': player}
        app.connection = 'connected'
        app.current_complete = False
        app.last_good_at = self.clock
        app.engine.session_id = session
        return app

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

    def test_saved_pair_wins_without_consulting_the_cached_popular_build(self):
        selected = choice(core=[3068, 3742])
        self.app.saved_purchase_plans.save(selected)
        path = Path(self.tmp.name) / 'purchase-plans.json'
        before = path.read_bytes()
        self.app.preparation.automatic_build.return_value = cached_choice()
        self.live()
        self.assertTrue(self.restore(self.app))
        self.assertEqual(self.active_ids(self.app), selected['build']['core_ids'])
        self.assertTrue(self.app.purchase_selection['saved'])
        self.assertTrue(self.app.purchase_selection['restored'])
        self.assertFalse(self.app.purchase_selection.get('automatic', False))
        self.app.preparation.automatic_build.assert_not_called()
        self.assertEqual(path.read_bytes(), before)

    def test_cached_build_is_transient_and_is_not_written_as_a_personal_choice(self):
        settings, history = copy.deepcopy(self.app.settings), copy.deepcopy(self.app.history)
        self.app.preparation.automatic_build.return_value = cached_choice()
        self.live()
        self.assertTrue(self.restore(self.app))
        self.assertEqual(self.active_ids(self.app), [3084, 3742, 4401])
        selected = self.app.state()['purchase_guide']['selection']
        self.assertTrue(selected['automatic'])
        self.assertFalse(selected['saved'])
        self.assertFalse(selected['restored'])
        self.assertEqual(selected['source'], 'OP.GG')
        self.assertEqual(selected['pick_rate'], 0.3)
        self.assertIsNone(self.app.saved_purchase_plans.get(31, 'JUNGLE'))
        self.assertFalse((Path(self.tmp.name) / 'purchase-plans.json').exists())
        self.assertEqual(self.app.settings, settings)
        self.assertEqual(self.app.history, history)

    def test_automatic_fallback_does_not_rewrite_a_different_saved_role(self):
        top = choice(role='TOP', core=[3068])
        self.app.saved_purchase_plans.save(top)
        path = Path(self.tmp.name) / 'purchase-plans.json'
        before = path.read_bytes()
        self.app.preparation.automatic_build.return_value = cached_choice()
        self.live(role='JUNGLE')
        self.restore(self.app)
        self.assertTrue(self.app.purchase_selection['automatic'])
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(self.app.saved_purchase_plans.get(31, 'TOP'), top)
        self.assertIsNone(self.app.saved_purchase_plans.get(31, 'JUNGLE'))

    def test_manual_selection_immediately_overrides_automatic_and_is_remembered(self):
        self.app.preparation.automatic_build.return_value = cached_choice()
        self.live()
        self.restore(self.app)
        manual = choice(core=[3068, 4401])
        self.manual(self.app, manual)
        self.restore(self.app)
        self.assertEqual(self.active_ids(self.app), manual['build']['core_ids'])
        self.assertEqual(self.app.saved_purchase_plans.get(31, 'JUNGLE'), manual)
        self.assertTrue(self.app.purchase_selection['saved'])
        self.assertFalse(self.app.purchase_selection.get('automatic', False))
        self.assertEqual(self.app.preparation.automatic_build.call_count, 1)

    def test_failed_manual_save_keeps_manual_active_instead_of_reapplying_fallback(self):
        self.app.preparation.automatic_build.return_value = cached_choice()
        self.live()
        self.restore(self.app)
        with patch.object(self.app.store, 'write', return_value=False):
            result = self.manual(self.app, choice(core=[3068]))
        self.clock += 10
        self.app.last_good_at = self.clock
        self.restore(self.app)
        self.assertTrue(result['ok'])
        self.assertEqual(self.active_ids(self.app), [3068])
        self.assertFalse(self.app.purchase_selection['saved'])
        self.assertFalse(self.app.purchase_selection.get('automatic', False))
        self.assertIsNone(self.app.saved_purchase_plans.get(31, 'JUNGLE'))
        self.assertEqual(self.app.preparation.automatic_build.call_count, 1)

    def test_restart_does_not_turn_an_automatic_build_into_a_saved_choice(self):
        self.app.preparation.automatic_build.return_value = cached_choice()
        self.live()
        self.restore(self.app)
        restarted = self.make_app()
        self.live(restarted)
        self.restore(restarted)
        self.assertEqual(restarted.saved_purchase_plans.entries(), [])
        self.assertEqual(self.active_ids(restarted), [])
        self.assertFalse((Path(self.tmp.name) / 'purchase-plans.json').exists())

    def test_active_automatic_build_is_stable_until_the_context_changes(self):
        self.app.preparation.automatic_build.return_value = cached_choice()
        self.live()
        self.restore(self.app)
        self.app.preparation.automatic_build.return_value = cached_choice(core=[3068])
        self.clock += 20
        self.app.last_good_at = self.clock
        self.restore(self.app)
        self.assertEqual(self.active_ids(self.app), [3084, 3742, 4401])
        self.assertEqual(self.app.preparation.automatic_build.call_count, 1)
        self.app.engine.session_id = 'match-two'
        self.restore(self.app)
        self.assertEqual(self.active_ids(self.app), [3068])
        self.assertEqual(self.app.preparation.automatic_build.call_count, 2)

    def test_missing_cache_is_retried_after_five_seconds_without_repeated_polling(self):
        self.live()
        self.restore(self.app)
        self.app.preparation.automatic_build.assert_called_once()
        self.app.preparation.automatic_build.return_value = cached_choice()
        self.clock += 4.9
        self.app.last_good_at = self.clock
        self.restore(self.app)
        self.assertEqual(self.active_ids(self.app), [])
        self.assertEqual(self.app.preparation.automatic_build.call_count, 1)
        self.clock += 0.2
        self.app.last_good_at = self.clock
        self.restore(self.app)
        self.assertEqual(self.active_ids(self.app), [3084, 3742, 4401])
        self.assertEqual(self.app.preparation.automatic_build.call_count, 2)

    def test_manual_selection_cancels_a_pending_cache_retry(self):
        self.live()
        self.restore(self.app)
        self.manual(self.app, choice(core=[3068]))
        self.app.preparation.automatic_build.return_value = cached_choice()
        self.clock += 10
        self.app.last_good_at = self.clock
        self.restore(self.app)
        self.assertEqual(self.active_ids(self.app), [3068])
        self.app.preparation.automatic_build.assert_called_once()

    def test_each_context_uses_its_own_saved_or_cached_pair(self):
        self.app.saved_purchase_plans.save(choice(role='TOP', core=[3068]))
        self.app.preparation.automatic_build.return_value = cached_choice()
        self.live()
        self.restore(self.app)
        self.app.snapshot['player']['role'] = 'TOP'
        self.restore(self.app)
        self.assertEqual(self.active_ids(self.app), [3068])
        self.assertTrue(self.app.purchase_selection['saved'])
        self.assertEqual(self.app.preparation.automatic_build.call_count, 1)
        self.live(champion='Warwick', session='match-two')
        self.app.preparation.automatic_build.return_value = cached_choice(
            19, 'Warwick', core=[6631, 3153, 6333])
        self.restore(self.app)
        self.assertEqual(self.active_ids(self.app), [6631, 3153, 6333])
        self.assertTrue(self.app.purchase_selection['automatic'])

    def test_invalid_or_inactive_contexts_do_not_consult_the_cache(self):
        for condition in ('demo', 'paused', 'ended', 'disconnected', 'stale',
                          'future', 'unsupported-map', 'shutdown', 'unknown-role', 'empty-champion'):
            with self.subTest(condition=condition):
                app = self.live(self.make_app())
                app.preparation.automatic_build.return_value = cached_choice()
                if condition == 'demo': app.settings['mode'] = 'demo'
                elif condition == 'paused': app.settings['paused'] = True
                elif condition == 'ended': app.current_complete = True
                elif condition == 'disconnected': app.connection = 'disconnected'
                elif condition == 'stale': app.last_good_at -= 5.1
                elif condition == 'future': app.last_good_at += 1
                elif condition == 'unsupported-map': app.snapshot.update(map_number=30, game_mode='ARENA')
                elif condition == 'shutdown': app.stop_event.set()
                elif condition == 'unknown-role': app.snapshot['player']['role'] = 'AUTO'
                elif condition == 'empty-champion': app.snapshot['player']['champion'] = ''
                self.restore(app)
                app.preparation.automatic_build.assert_not_called()
                self.assertEqual(self.active_ids(app), [])

    def test_cached_plans_for_another_champion_role_or_invalid_items_are_rejected(self):
        invalids = [cached_choice(19, 'Warwick'), cached_choice(role='TOP'), cached_choice()]
        invalids[-1]['build']['core_ids'] = []
        for invalid in invalids:
            with self.subTest(plan=invalid):
                app = self.live(self.make_app())
                app.preparation.automatic_build.return_value = invalid
                self.restore(app)
                self.assertEqual(self.active_ids(app), [])
                self.assertFalse(app.purchase_selection.get('automatic', False))
                self.assertFalse((Path(self.tmp.name) / 'purchase-plans.json').exists())

    def test_trusted_player_id_is_forwarded_and_mismatched_cached_id_is_rejected(self):
        self.live(champion_id=31)
        self.app.preparation.automatic_build.return_value = cached_choice(19, "Cho'Gath")
        self.restore(self.app)
        self.app.preparation.automatic_build.assert_called_once_with(
            "Cho'Gath", 'JUNGLE', champion_id=31)
        self.assertEqual(self.active_ids(self.app), [])

    def test_fallback_does_not_read_write_search_or_apply_during_polling(self):
        self.app.preparation.automatic_build.return_value = cached_choice()
        self.live()
        with patch.object(self.app.store, 'read', side_effect=AssertionError('poll read disk')), \
                patch.object(self.app.store, 'write', side_effect=AssertionError('poll write disk')), \
                patch.object(self.app.preparation, 'search', side_effect=AssertionError('poll source')), \
                patch.object(self.app.preparation, 'apply', side_effect=AssertionError('poll import')), \
                patch.object(self.app.preparation.client, '_request', side_effect=AssertionError('poll client')):
            for _ in range(6):
                self.restore(self.app)
        self.app.preparation.automatic_build.assert_called_once()
        self.assertEqual(self.active_ids(self.app), [3084, 3742, 4401])

    def test_automatic_metadata_is_copied_for_state_and_does_not_enter_history_or_export(self):
        self.app.preparation.automatic_build.return_value = cached_choice()
        self.live()
        self.restore(self.app)
        selected = self.app.state()['purchase_guide']['selection']
        self.assertEqual(selected['source'], 'OP.GG')
        self.assertTrue(selected['automatic'])
        selected['source'] = 'changed outside state'
        self.assertEqual(self.app.purchase_selection['source'], 'OP.GG')
        exported = self.app.export()
        self.assertNotIn('purchase_guide', exported)
        self.assertNotIn('purchase_plans', exported)
        self.assertNotIn('pick_rate', json.dumps(exported))
        self.assertEqual(self.app.history, [])


if __name__ == '__main__':
    unittest.main()
