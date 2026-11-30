import threading
import unittest
from pathlib import Path
from unittest.mock import Mock

from build_packages import load_package
from offline_builds import load_current
from server import CoachApp, PreparationError
from situational_guidance import load_champion_cards


class ModernLoadoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1] / 'offline-data'
        cls.package = load_package(root / 'build-patches', include_item_names=True)
        cls.cards = load_champion_cards(root / 'build-patches', cls.package)
        cls.offline = load_current(root)

    def setUp(self):
        self.app = CoachApp.__new__(CoachApp)
        self.app.complete_builds = self.package
        self.app.champion_cards = self.cards
        self.app.offline_builds = self.offline
        self.app.settings = {'mode': 'live'}
        self.app.stop_event = threading.Event()
        self.app.lock = threading.RLock()
        self.app.purchase_guide = Mock()
        self.app.purchase_guide.set_build.return_value = {'ok': True}
        self.app.saved_purchase_plans = Mock()
        self.app.saved_purchase_plans.save.return_value = True
        self.app.purchase_overlay_plan = None
        self.app._clear_purchase_overlay = Mock()
        self.app._purchase_context = Mock(return_value=('fixture',))

    def query(self, variant='leesin_jungle_principal'):
        card = self.cards['champions']['64']['variants'][variant]
        return {'editorial_id': variant, 'champion_id': 64, 'role': 'JUNGLE', 'mode': 'RIFT',
                'final_item_ids': list(card['initial']),
                'purchase_order': [6692, 3008, 3071, 6333, 3026, 3814]}

    def test_three_variants_use_existing_guide_and_save_only_after_explicit_request(self):
        self.app.purchase_guide.set_build.assert_not_called()
        for variant in ('leesin_jungle_principal', 'leesin_jungle_alt', 'leesin_jungle_v052_3'):
            with self.subTest(variant=variant):
                query = self.query(variant)
                self.app.preparation_plan(query)
                build = self.app.purchase_guide.set_build.call_args.kwargs['build']
                self.assertEqual(build['core_ids'], query['purchase_order'])
                self.assertEqual(build['boots_ids'], [3008])
                self.assertEqual(self.app.purchase_selection['editorial_id'], variant)
                self.assertEqual(self.app.purchase_selection['final_item_ids'], query['final_item_ids'])
                self.app.saved_purchase_plans.save.assert_called()

    def test_edited_or_wrong_variant_items_and_unreviewed_order_are_rejected(self):
        for change in (
            {'final_item_ids': [3008, 6692, 3071, 6333, 3026, 99999]},
            {'purchase_order': [3008, 3814, 6692, 3071, 6333, 3026]},
            {'role': 'TOP'}, {'editorial_id': 'leona_support_principal'},
            {'purchase_order': [6692, 6692]},
        ):
            with self.subTest(change=change), self.assertRaises(PreparationError):
                self.app.preparation_plan({**self.query(), **change})
        self.app.purchase_guide.set_build.assert_not_called()
        self.app.saved_purchase_plans.save.assert_not_called()

    def test_support_mission_and_reviewed_replacement_are_preserved(self):
        variant = self.cards['champions']['89']['variants']['leona_support_principal']
        slots = next(row['slots'] for row in variant['combinations'] if row['slots'][0] == 3047
                     and row['slots'][3] == 2504 and row['slots'][4] == 2524)
        query = {'editorial_id': 'leona_support_principal', 'champion_id': 89,
                 'role': 'SUPPORT', 'mode': 'RIFT', 'final_item_ids': slots,
                 'purchase_order': [3190, 3047, 3109, 2504, 2524]}
        self.app.preparation_plan(query)
        build = self.app.purchase_guide.set_build.call_args.kwargs['build']
        self.assertEqual(set(build['core_ids']), set(slots))
        self.assertNotIn(3075, build['core_ids'])
        self.assertIn(3869, build['core_ids'])

    def test_demo_and_incompatible_catalog_do_not_write(self):
        self.app.settings['mode'] = 'demo'
        with self.assertRaises(PreparationError):
            self.app.preparation_plan(self.query())
        self.app.settings['mode'] = 'live'
        self.app.champion_cards = {**self.cards, 'patch': 'different'}
        with self.assertRaises(PreparationError):
            self.app.preparation_plan(self.query())
        self.app.purchase_guide.set_build.assert_not_called()
        self.app.saved_purchase_plans.save.assert_not_called()


if __name__ == '__main__':
    unittest.main()
