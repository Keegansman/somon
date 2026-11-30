"""ARAM rune previews and explicit mode-bound imports; only temporary data."""
import copy
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from preparation import Preparation, PreparationError
from server import CoachApp


def aram_data():
    return {'source': 'OP.GG', 'mode': 'ARAM', 'role': 'ARAM',
            'source_url': 'https://op.gg/lol/modes/aram/vladimir/build',
            'requested_filters': {'game_mode': 'aram', 'locale': 'pt_BR'},
            'champion': {'id': 8, 'key': 'Vladimir', 'name': 'Vladimir'},
            'retrieved_at': '2026-10-26T03:00:00+00:00',
            'rune_pages': [{'primary_style_id': 8100, 'sub_style_id': 8200,
                            'selected_perk_ids': [8128, 8139, 8140, 8135, 8210, 8236, 5007, 5008, 5001],
                            'names': ['Public rune'] * 9, 'sample_games': 100, 'wins': 50,
                            'pick_rate': .3}],
            'item_builds': [{'core_ids': [4633, 4629, 3065], 'starter_ids': [], 'boots_ids': []}]}


def aram_context():
    return {'available': True, 'can_apply': True, 'phase': 'ChampSelect',
            'champion_id': 8, 'role': 'ARAM', 'mode': 'ARAM', 'message': ''}


class AramRunePreparationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.now = 0
        self.context = aram_context()
        self.client, self.rift, self.native = MagicMock(), MagicMock(), MagicMock()
        self.client.context.side_effect = lambda: copy.deepcopy(self.context)
        self.client.apply_runes.return_value = {'ok': True}
        self.service = Preparation(self.tmp.name, client=self.client, source=self.rift,
                                   recommendations=self.native, clock=lambda: self.now)
        self.service.aram_source = MagicMock()
        self.service.aram_source.fetch.side_effect = lambda *_: aram_data()

    def preview(self):
        return self.service.search(8, 'ARAM', mode='ARAM')

    def test_preview_uses_only_aram_pages_with_own_source_and_no_client_write(self):
        preview = self.preview()
        self.assertEqual(len(preview['rune_pages']), 1)
        self.assertEqual(preview['recommendation_coverage']['provided'], 1)
        self.assertEqual(preview['rune_pages'][0]['requested_filters']['game_mode'], 'aram')
        self.assertIn('/modes/aram/', preview['rune_pages'][0]['source_url'])
        self.native.request.assert_not_called()
        self.native.get.assert_not_called()
        self.rift.fetch.assert_not_called()
        self.client.apply_runes.assert_not_called()

    def test_absent_aram_runes_are_not_replaced_by_rift_or_invented(self):
        data = aram_data()
        data['rune_pages'] = []
        self.service.aram_source.fetch.side_effect = None
        self.service.aram_source.fetch.return_value = data
        preview = self.preview()
        self.assertEqual(preview['rune_pages'], [])
        self.assertEqual(preview['recommendation_coverage']['provided'], 0)
        with self.assertRaises(PreparationError):
            self.service.apply(preview['id'], 'runes', 0, target_page_id=42)
        self.client.apply_runes.assert_not_called()

    def test_explicit_import_targets_the_existing_page_in_aram(self):
        preview = self.preview()
        self.assertTrue(self.service.apply(preview['id'], 'runes', 0, target_page_id=42)['ok'])
        sent = self.client.apply_runes.call_args
        self.assertEqual(sent.args[1:], (8, 'ARAM', 42))
        self.assertEqual(sent.kwargs, {'mode': 'ARAM'})
        self.assertEqual(sent.args[0]['selectedPerkIds'], preview['rune_pages'][0]['selected_perk_ids'])
        self.client.apply_build.assert_not_called()

    def test_customized_aram_page_sends_exact_choices_without_altering_source_stats(self):
        preview = self.preview()
        original = copy.deepcopy(preview['rune_pages'][0])
        page = {'primaryStyleId': 8100, 'subStyleId': 8200,
                'selectedPerkIds': list(original['selected_perk_ids'])}
        page['selectedPerkIds'][-1] = 5011
        self.service.apply(preview['id'], 'runes', 0, target_page_id=42, rune_page=page)
        self.assertEqual(self.client.apply_runes.call_args.args[0], page)
        self.assertEqual(self.service.previews[preview['id']]['data']['rune_pages'][0], original)

    def test_wrong_unknown_or_unconfirmed_client_mode_blocks_before_apply(self):
        for client_mode in ('RIFT', None, 'KIWI', 'ARENA', 'missing'):
            with self.subTest(mode=client_mode):
                self.context = aram_context()
                if client_mode == 'missing':
                    self.context.pop('mode')
                else:
                    self.context['mode'] = client_mode
                with self.assertRaises(PreparationError):
                    self.service.apply(self.preview()['id'], 'runes', 0, target_page_id=42)
        self.client.apply_runes.assert_not_called()

    def test_wrong_champion_phase_or_permission_never_applies(self):
        for values in ({'champion_id': 13}, {'phase': 'InProgress'}, {'can_apply': False}):
            with self.subTest(values=values):
                self.context = {**aram_context(), **values}
                with self.assertRaises(PreparationError):
                    self.service.apply(self.preview()['id'], 'runes', 0, target_page_id=42)
        self.client.apply_runes.assert_not_called()

    def test_expired_preview_or_app_guard_prevents_aram_write(self):
        expired = self.preview()
        self.now = 601
        with self.assertRaises(PreparationError):
            self.service.apply(expired['id'], 'runes', 0, target_page_id=42)
        with self.assertRaises(PreparationError):
            self.service.apply(self.preview()['id'], 'runes', 0, target_page_id=42, guard=lambda: False)
        self.client.apply_runes.assert_not_called()

    def test_page_destination_is_required_and_duplicate_click_does_not_rewrite(self):
        preview = self.preview()
        with self.assertRaises(PreparationError):
            self.service.apply(preview['id'], 'runes', 0)
        self.service.apply(preview['id'], 'runes', 0, target_page_id=42)
        self.service.apply(preview['id'], 'runes', 0, target_page_id=42)
        self.assertEqual(self.client.apply_runes.call_count, 1)

    def test_aram_item_import_remains_blocked_without_reading_client(self):
        preview = self.preview()
        with self.assertRaises(PreparationError):
            self.service.apply(preview['id'], 'build', 0)
        self.client.context.assert_not_called()
        self.client.apply_build.assert_not_called()


class AramRuneCoachTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.app = CoachApp(self.tmp.name, no_voice=True, no_notifications=True, no_overlay=True)
        self.addCleanup(self.app.close)
        self.app.settings['mode'] = 'live'

    def test_client_capabilities_enable_only_matching_aram_runes_in_champselect(self):
        with patch.object(self.app.preparation, 'context', return_value=aram_context()):
            aram = self.app.preparation_client('ARAM')
            rift = self.app.preparation_client('RIFT')
        self.assertTrue(aram['can_apply_runes'])
        self.assertFalse(aram['can_apply_build'])
        self.assertFalse(aram['build_only'])
        self.assertEqual(aram['client_mode'], 'ARAM')
        self.assertFalse(rift['can_apply'])
        self.assertEqual(rift['client_mode'], 'ARAM')

    def test_aram_capabilities_block_live_game_demo_and_unknown_mode(self):
        for condition in ('demo', 'game', 'unknown', 'missing', 'phase', 'invalid_champion'):
            with self.subTest(condition=condition):
                self.app.settings['mode'] = 'demo' if condition == 'demo' else 'live'
                self.app.connection = 'connected' if condition == 'game' else 'disconnected'
                self.app.current_complete = False
                context = aram_context()
                if condition == 'unknown':
                    context['mode'] = None
                elif condition == 'missing':
                    context.pop('mode')
                elif condition == 'phase':
                    context['phase'] = 'InProgress'
                elif condition == 'invalid_champion':
                    context['champion_id'] = True
                with patch.object(self.app.preparation, 'context', return_value=context):
                    self.assertFalse(self.app.preparation_client('ARAM')['can_apply_runes'])

    def test_rift_preview_cannot_write_while_client_is_aram(self):
        preview = aram_data()
        preview.update(mode='RIFT', role='MID')
        service = self.app.preparation
        service.previews['A' * 32] = {'data': preview, 'deadline': service.clock() + 600,
                                    'applied': set(), 'uncertain': set()}
        with patch.object(service, 'context', return_value=aram_context()), \
                patch.object(service.client, 'apply_runes') as write:
            with self.assertRaises(PreparationError):
                service.apply('A' * 32, 'runes', 0, target_page_id=42)
        write.assert_not_called()


if __name__ == '__main__':
    unittest.main()
