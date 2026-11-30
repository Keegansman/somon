"""ARAM mode, saved-choice priority and purchases using temporary data only."""

import copy
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from preparation import PreparationError
from purchase_guide import PurchaseGuide, purchase_mode
from server import CoachApp


def choice(mode='ARAM', champion=8, name='Vladimir', role=None, core=None):
    result = {'champion_id': champion, 'champion_name': name,
              'role': role or ('ARAM' if mode == 'ARAM' else 'MID'),
              'build': {'core_ids': list(core or [300]), 'starter_ids': [], 'boots_ids': []}}
    if mode != 'RIFT':
        result['mode'] = mode
    return result


def automatic_choice(mode='ARAM', **kwargs):
    result = choice(mode, **kwargs)
    result['automatic'] = {'source': 'OP.GG', 'pick_rate': .25, 'sample_games': 1000,
                           'rank_metric': 'pick_rate',
                           'cached_at': '2026-10-25T00:00:00+00:00', 'stale': False}
    return result


def own(identifier, slot=0):
    return {'id': identifier, 'name': 'Public item', 'count': 1, 'slot': slot}


def snapshot(mode='ARAM', gold=500, items=None, game_mode=None):
    return {'game_time': 120.0, 'map_number': 12 if mode == 'ARAM' else 11,
            'game_mode': game_mode or ('ARAM' if mode == 'ARAM' else 'CLASSIC'),
            'player': {'champion': 'Vladimir', 'role': 'AUTO' if mode == 'ARAM' else 'MID',
                       'gold_exact': gold, 'gold': gold, 'items': items or [],
                       'items_available': True}}


def item(identifier, price, total=None, recipe=None):
    return {'id': identifier, 'name': 'Item ' + str(identifier), 'price': price,
            'priceTotal': price if total is None else total, 'from': recipe or [],
            'inStore': True, 'displayInItemSets': True, 'categories': [],
            'specialRecipe': 0, 'maxStacks': 1}


class AramPurchaseGuideTests(unittest.TestCase):
    def setUp(self):
        self.client = MagicMock()
        self.client._request.return_value = [item(100, 350), item(200, 100, 800, [100, 100]),
                                             item(300, 200, 1000, [200]),
                                             *[item(900 + offset, 100) for offset in range(6)]]
        self.guide = PurchaseGuide(self.client)
        self.assertTrue(self.guide.load_catalog())
        self.client._request.reset_mock()

    def test_purchase_mode_accepts_supported_maps_and_rejects_unsupported_pairs(self):
        for map_number, game_mode, expected in ((11, 'CLASSIC', 'RIFT'),
                                                (11, 'PRACTICETOOL', 'RIFT'),
                                                (12, 'ARAM', 'ARAM'), (12, 'KIWI', 'ARAM'),
                                                (12, 'CLASSIC', None), (11, 'ARAM', None),
                                                (30, 'CHERRY', None)):
            with self.subTest(map=map_number, mode=game_mode):
                self.assertEqual(purchase_mode({'map_number': map_number, 'game_mode': game_mode}), expected)
        for absent in (None, {}, [], False):
            self.assertIsNone(purchase_mode(absent))

    def test_aram_plan_works_without_a_lane_and_never_uses_rift_prices_as_a_mode_label(self):
        self.guide.set_build(**choice())
        current = self.guide.status(snapshot())
        self.assertTrue(current['available'])
        self.assertEqual(current['mode'], 'ARAM')
        self.assertEqual(current['role'], 'ARAM')
        self.assertEqual(current['target']['remaining_cost'], 1000)
        self.client._request.assert_not_called()

    def test_a_saved_build_from_one_mode_does_not_run_in_the_other_mode(self):
        self.guide.set_build(**choice('RIFT'))
        self.assertFalse(self.guide.status(snapshot('ARAM'))['available'])
        self.guide.set_build(**choice('ARAM'))
        self.assertFalse(self.guide.status(snapshot('RIFT'))['available'])
        self.client._request.assert_not_called()

    def test_kiwi_is_labelled_as_an_aram_statistical_variant(self):
        self.guide.set_build(**choice())
        current = self.guide.status(snapshot(game_mode='KIWI'))
        self.assertTrue(current['available'])
        note = current.get('variant_note', '')
        self.assertTrue(note)
        self.assertIn('ARAM', note.upper())
        self.assertNotEqual(current.get('variant_note'), self.guide.status(snapshot()).get('variant_note'))

    def test_aram_recipe_discounts_repeated_components_and_combines_with_full_slots(self):
        self.guide.set_build(**choice())
        slots = [own(100, 0), own(100, 1), *[own(900 + i, i + 2) for i in range(4)]]
        current = self.guide.status(snapshot(items=slots))
        self.assertTrue(current['available'])
        self.assertTrue(current['inventory_full'])
        self.assertEqual(current['target']['owned_value'], 700)
        self.assertEqual(current['target']['remaining_cost'], 300)
        self.assertTrue(current['target']['affordable'])
        self.assertFalse(current['target']['needs_slot'])
        self.assertTrue(any(option['id'] == 300 for option in current['affordable']))
        self.client._request.assert_not_called()

    def test_aram_stale_paused_ended_and_simulated_states_never_suggest_a_purchase(self):
        self.guide.set_build(**choice())
        for changes in ({'fresh': False}, {'paused': True}, {'completed': True}, {'mode': 'demo'}):
            with self.subTest(changes=changes):
                result = self.guide.status(snapshot(), **changes)
                self.assertFalse(result['available'])
                self.assertEqual(result['affordable'], [])


class AramCoachIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.apps, self.patches = [], []
        self.app = self.make_app()

    def tearDown(self):
        for app in reversed(self.apps):
            app.close()
        for patched in reversed(self.patches):
            patched.stop()
        self.tmp.cleanup()

    def make_app(self):
        app = CoachApp(self.tmp.name, no_voice=True, no_notifications=True, no_overlay=True)
        app.settings.update(mode='live', paused=False, purchase_overlay_enabled=False,
                            overlay_enabled=False)
        for target, method, kwargs in ((app.purchase_guide, 'start', {}),
                                       (app.preparation, 'automatic_build', {'return_value': None}),
                                       (app.preparation.aram_source, 'request', {}),
                                       (app.preparation.aram_source, 'request_name', {})):
            patched = patch.object(target, method, **kwargs)
            patched.start()
            self.patches.append(patched)
        self.apps.append(app)
        return app

    @staticmethod
    def live(app, mode='ARAM', game_mode=None, session='aram-one'):
        app.snapshot = snapshot(mode, game_mode=game_mode)
        app.connection = 'connected'
        app.current_complete = False
        app.last_good_at = time.monotonic()
        app.engine.session_id = session

    @staticmethod
    def restore(app):
        with app.lock:
            return app._restore_purchase_plan()

    @staticmethod
    def active(app):
        return list((app.purchase_guide._plan or {}).get('core_ids', []))

    @staticmethod
    def manual(app, selected):
        with patch.object(app.preparation, 'build_plan', return_value=copy.deepcopy(selected)):
            return app.preparation_plan({'preview_id': 'A' * 32, 'index': 0})

    def test_saved_aram_choice_has_priority_and_does_not_reuse_rift_mid_choice(self):
        rift, aram = choice('RIFT', core=[3084]), choice(core=[6653])
        self.app.saved_purchase_plans.save(rift)
        self.app.saved_purchase_plans.save(aram)
        self.app.preparation.automatic_build.return_value = automatic_choice()
        self.live(self.app)
        with patch.object(self.app.preparation, 'apply') as apply:
            self.assertTrue(self.restore(self.app))
        self.assertEqual(self.active(self.app), [6653])
        self.assertTrue(self.app.purchase_selection['saved'])
        self.assertTrue(self.app.purchase_selection['restored'])
        self.app.preparation.automatic_build.assert_not_called()
        self.assertEqual(self.app.saved_purchase_plans.get(8, 'MID'), rift)
        apply.assert_not_called()

    def test_aram_fallback_is_automatic_without_persisting_a_personal_choice(self):
        self.app.saved_purchase_plans.save(choice('RIFT', core=[3084]))
        path = Path(self.tmp.name) / 'purchase-plans.json'
        before = path.read_bytes()
        self.app.preparation.automatic_build.return_value = automatic_choice()
        self.live(self.app)
        self.assertTrue(self.restore(self.app))
        self.assertEqual(self.active(self.app), [300])
        self.assertTrue(self.app.purchase_selection['automatic'])
        self.assertFalse(self.app.purchase_selection['saved'])
        self.assertEqual(path.read_bytes(), before)
        self.assertIsNone(self.app.saved_purchase_plans.get(8, 'ARAM', 'ARAM'))
        call = self.app.preparation.automatic_build.call_args
        self.assertEqual(call.args[:2], ('Vladimir', 'ARAM'))
        self.assertEqual(call.kwargs['mode'], 'ARAM')

    def test_rift_fallback_is_never_accepted_as_an_aram_build(self):
        self.app.preparation.automatic_build.return_value = automatic_choice('RIFT')
        self.live(self.app)
        self.assertFalse(self.restore(self.app))
        self.assertEqual(self.active(self.app), [])
        self.assertFalse(self.app.purchase_selection.get('automatic', False))

    def test_aram_data_is_never_accepted_as_a_rift_build(self):
        self.app.preparation.automatic_build.return_value = automatic_choice()
        self.live(self.app, 'RIFT')
        self.assertFalse(self.restore(self.app))
        self.assertEqual(self.active(self.app), [])

    def test_manual_aram_choice_is_persisted_and_preserves_the_rift_choice(self):
        rift = choice('RIFT', core=[3084])
        self.app.saved_purchase_plans.save(rift)
        self.app.preparation.automatic_build.return_value = automatic_choice()
        self.live(self.app)
        self.restore(self.app)
        manual = choice(core=[4401, 3084])
        with patch.object(self.app.preparation, 'apply') as apply:
            self.assertTrue(self.manual(self.app, manual)['ok'])
        self.restore(self.app)
        self.assertEqual(self.active(self.app), [4401, 3084])
        self.assertEqual(self.app.saved_purchase_plans.get(8, 'ARAM', 'ARAM'), manual)
        self.assertEqual(self.app.saved_purchase_plans.get(8, 'MID'), rift)
        self.assertTrue(self.app.purchase_selection['saved'])
        self.assertFalse(self.app.purchase_selection.get('automatic', False))
        apply.assert_not_called()

    def test_saved_aram_choice_survives_restart_and_is_restored_without_a_lane(self):
        self.app.saved_purchase_plans.save(choice(core=[6653, 3084]))
        restarted = self.make_app()
        self.live(restarted)
        self.assertTrue(self.restore(restarted))
        self.assertEqual(self.active(restarted), [6653, 3084])
        restarted.preparation.automatic_build.assert_not_called()
        self.assertTrue(restarted.purchase_selection['restored'])

    def test_new_rift_context_restores_its_saved_build_after_an_aram_context(self):
        self.app.saved_purchase_plans.save(choice(core=[6653]))
        self.app.saved_purchase_plans.save(choice('RIFT', core=[3084]))
        self.live(self.app)
        self.restore(self.app)
        self.live(self.app, 'RIFT', session='rift-next')
        self.assertTrue(self.restore(self.app))
        self.assertEqual(self.active(self.app), [3084])
        self.assertEqual((self.app.purchase_guide._plan or {}).get('mode', 'RIFT'), 'RIFT')

    def test_failed_manual_save_keeps_the_manual_aram_plan_instead_of_returning_to_auto(self):
        self.app.preparation.automatic_build.return_value = automatic_choice()
        self.live(self.app)
        self.restore(self.app)
        with patch.object(self.app.saved_purchase_plans, 'save', return_value=False):
            result = self.manual(self.app, choice(core=[4401]))
        self.assertTrue(result['ok'])
        self.restore(self.app)
        self.assertEqual(self.active(self.app), [4401])
        self.assertFalse(self.app.purchase_selection.get('automatic', False))
        self.assertFalse(self.app.purchase_selection['saved'])

    def test_aram_cache_is_warmed_once_per_retry_window_and_later_ram_data_can_activate(self):
        self.live(self.app)
        now = time.monotonic()
        with patch('server.time.monotonic', return_value=now):
            self.assertFalse(self.restore(self.app))
            self.assertFalse(self.restore(self.app))
        self.app.preparation.aram_source.request_name.assert_called_once()
        self.app.preparation.aram_source.request.assert_not_called()
        self.app.preparation.automatic_build.return_value = automatic_choice()
        self.app.last_good_at = now + 6
        with patch('server.time.monotonic', return_value=now + 6):
            self.assertTrue(self.restore(self.app))
            self.assertFalse(self.restore(self.app))
        self.assertEqual(self.active(self.app), [300])
        self.assertEqual(self.app.preparation.aram_source.request_name.call_count, 2)

    def test_aram_restore_is_blocked_for_paused_stale_ended_demo_and_disconnected_states(self):
        for state in ('paused', 'stale', 'ended', 'demo', 'disconnected', 'shutdown'):
            with self.subTest(state=state):
                app = self.make_app()
                app.preparation.automatic_build.return_value = automatic_choice()
                self.live(app)
                if state == 'paused':
                    app.settings['paused'] = True
                elif state == 'stale':
                    app.last_good_at -= 10
                elif state == 'ended':
                    app.current_complete = True
                elif state == 'demo':
                    app.settings['mode'] = 'demo'
                elif state == 'disconnected':
                    app.connection = 'disconnected'
                else:
                    app.stop_event.set()
                self.assertFalse(self.restore(app))
                app.preparation.automatic_build.assert_not_called()
                app.preparation.aram_source.request.assert_not_called()
                app.preparation.aram_source.request_name.assert_not_called()

    def test_aram_public_selection_context_does_not_enter_history_or_export(self):
        self.app.preparation.automatic_build.return_value = automatic_choice()
        self.live(self.app, game_mode='KIWI')
        self.restore(self.app)
        current = self.app.state()['purchase_guide']
        self.assertEqual(current['mode'], 'ARAM')
        self.assertTrue(current.get('variant_note'))
        self.assertEqual(self.app.history, [])
        self.assertNotIn('purchase_guide', self.app.export())
        self.assertNotIn('purchase-plans', json.dumps(self.app.export()))

    def test_search_for_aram_forwards_the_mode_without_creating_a_client_write(self):
        with patch.object(self.app.preparation, 'search', return_value={'mode': 'ARAM'}) as search, \
                patch.object(self.app, 'preparation_client', return_value={}), \
                patch.object(self.app.preparation, 'cache_status', return_value={}), \
                patch.object(self.app.preparation, 'apply') as apply:
            response = self.app.preparation_search({'champion_id': 8, 'role': 'ARAM', 'mode': 'ARAM'})
        self.assertTrue(response['ok'])
        call = search.call_args
        self.assertEqual(call.args[:2], (8, 'ARAM'))
        self.assertEqual(call.kwargs.get('mode', call.args[2] if len(call.args) > 2 else None), 'ARAM')
        apply.assert_not_called()

    def test_invalid_search_modes_roles_or_extra_fields_never_query_either_source(self):
        bodies = [
            {'champion_id': 8, 'role': 'ARAM', 'mode': 'KIWI'},
            {'champion_id': 8, 'role': 'MID', 'mode': 'ARAM'},
            {'champion_id': 8, 'role': 'ARAM', 'mode': 'RIFT'},
            {'champion_id': True, 'role': 'ARAM', 'mode': 'ARAM'},
            {'champion_id': 8, 'role': 'ARAM', 'mode': 'ARAM', 'url': 'https://invalid.example'},
        ]
        with patch.object(self.app.preparation.source, 'fetch', side_effect=AssertionError('No Rift query')) as rift, \
                patch.object(self.app.preparation.aram_source, 'fetch', side_effect=AssertionError('No ARAM query')) as aram, \
                patch.object(self.app.preparation.recommendations, 'request', side_effect=AssertionError('No rune query')):
            for body in bodies:
                with self.subTest(body=body), self.assertRaises(PreparationError):
                    self.app.preparation_search(body)
        rift.assert_not_called()
        aram.assert_not_called()
        self.assertEqual(self.app.preparation.previews, {})

    def test_stored_preview_record_preserves_aram_mode_when_saved_as_the_manual_choice(self):
        rift_choice = choice('RIFT', core=[3084])
        self.app.saved_purchase_plans.save(rift_choice)
        data = {'mode': 'ARAM', 'role': 'ARAM', 'source': 'OP.GG',
                'champion': {'id': 8, 'key': 'Vladimir', 'name': 'Vladimir'},
                'source_url': 'https://op.gg/lol/modes/aram/vladimir/build',
                'requested_filters': {'game_mode': 'aram', 'locale': 'pt_BR'},
                'item_builds': [{'core_ids': [300], 'starter_ids': [], 'boots_ids': [],
                                 'sample_games': 100, 'wins': 50, 'pick_rate': .5}]}
        with patch.object(self.app.preparation.aram_source, 'fetch', return_value=data) as aram, \
                patch.object(self.app.preparation.source, 'fetch', side_effect=AssertionError('No Rift query')), \
                patch.object(self.app, 'preparation_client', return_value={}), \
                patch.object(self.app.preparation, 'cache_status', return_value={}), \
                patch.object(self.app.preparation, 'apply') as apply:
            response = self.app.preparation_search({'champion_id': 8, 'role': 'ARAM', 'mode': 'ARAM'})
            preview = response['preview']
            self.assertEqual(preview['mode'], 'ARAM')
            self.assertTrue(self.app.preparation_plan({'preview_id': preview['id'], 'index': 0})['ok'])
        aram.assert_called_once_with(8, 'ARAM')
        self.assertEqual(self.app.saved_purchase_plans.get(8, 'ARAM', 'ARAM'), choice())
        self.assertEqual(self.app.saved_purchase_plans.get(8, 'MID'), rift_choice)
        apply.assert_not_called()

    def test_aram_preview_cannot_be_imported_into_the_client_as_a_rift_item_set(self):
        service = self.app.preparation
        identifier = 'A' * 32
        preview = {'mode': 'ARAM', 'role': 'ARAM', 'champion': {'id': 8, 'name': 'Vladimir'},
                   'item_builds': [{'core_ids': [300], 'starter_ids': [], 'boots_ids': []}]}
        service.previews[identifier] = {'data': preview, 'deadline': service.clock() + 600,
                                       'applied': set(), 'uncertain': set()}
        with patch.object(service, 'context', side_effect=AssertionError('ARAM import must not query the client')), \
                patch.object(service.client, 'apply_build') as write:
            with self.assertRaises(PreparationError):
                service.apply(identifier, 'build', 0)
        write.assert_not_called()


if __name__ == '__main__':
    unittest.main()
