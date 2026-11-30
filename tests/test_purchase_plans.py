import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from purchase_plans import FILE_NAME, SavedPurchasePlans, champion_key
from server import LocalStore


def plan(champion=31, name="Cho'Gath", role='JUNGLE', core=None):
    return {'champion_id': champion, 'champion_name': name, 'role': role,
            'build': {'core_ids': [3084, 3742, 4401] if core is None else core,
                      'starter_ids': [1102, 2003], 'boots_ids': [3009]}}


def aram_plan(champion=31, name="Cho'Gath", core=None):
    return {**plan(champion, name, 'ARAM', core), 'mode': 'ARAM'}


class SavedPurchasePlansTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = LocalStore(self.tmp.name)
        self.plans = SavedPurchasePlans(self.store)

    def tearDown(self):
        self.tmp.cleanup()

    @property
    def path(self):
        return Path(self.tmp.name) / FILE_NAME

    def write_document(self, value):
        self.path.write_text(json.dumps(value), encoding='utf-8')

    def test_new_store_only_reads_once_and_does_not_write_an_empty_file(self):
        with patch.object(self.store, 'read', wraps=self.store.read) as read:
            saved = SavedPurchasePlans(self.store)
            self.assertEqual(saved.entries(), [])
            self.assertIsNone(saved.get(31, 'JUNGLE'))
            self.assertIsNone(saved.find("Cho'Gath", 'JUNGLE'))
        read.assert_called_once_with(FILE_NAME, {'version': 2, 'entries': []})
        self.assertFalse(self.path.exists())

    def test_latest_choice_survives_restart_without_mixing_champion_or_role(self):
        initial = plan()
        top = plan(role='TOP', core=[3084, 2502])
        other = plan(19, 'Warwick', core=[6631, 3153, 6333])
        latest = plan(core=[3084, 4401, 3742])
        for choice in (initial, top, other, latest):
            self.assertTrue(self.plans.save(choice))
        restored = SavedPurchasePlans(LocalStore(self.tmp.name))
        self.assertEqual(restored.get(31, 'JUNGLE'), latest)
        self.assertEqual(restored.get(31, 'TOP'), top)
        self.assertEqual(restored.get(19, 'JUNGLE'), other)
        self.assertIsNone(restored.get(31, 'MID'))
        self.assertEqual(len(restored.entries()), 3)

    def test_only_public_names_and_ids_are_serialized(self):
        choice = plan()
        choice.update(puuid='private-account', source_url='https://example.invalid/', gold=1200)
        choice['build'].update(sample_games=100, wins=60, pick_rate=.5,
                               core_names=['public item'], credentials='never-save')
        self.assertTrue(self.plans.save(choice))
        serialized = json.loads(self.path.read_text(encoding='utf-8'))
        self.assertEqual(serialized, {'version': 2, 'entries': [{**plan(), 'mode': 'RIFT'}]})
        for value in ('private-account', 'example.invalid', 'never-save', 'pick_rate'):
            self.assertNotIn(value, self.path.read_text(encoding='utf-8'))

    def test_optional_item_lists_default_to_empty(self):
        choice = plan()
        choice['build'] = {'core_ids': [3084]}
        self.assertTrue(self.plans.save(choice))
        self.assertEqual(self.plans.get(31, 'JUNGLE')['build'],
                         {'core_ids': [3084], 'starter_ids': [], 'boots_ids': []})

    def test_save_and_every_read_are_deep_copies(self):
        choice = plan()
        self.plans.save(choice)
        choice['build']['core_ids'].append(123)
        for read in (lambda: self.plans.get(31, 'JUNGLE'),
                     lambda: self.plans.find("Cho'Gath", 'JUNGLE'),
                     lambda: self.plans.entries()[0]):
            returned = read()
            returned['build']['core_ids'].append(999)
            returned['champion_name'] = 'changed'
        self.assertEqual(self.plans.get(31, 'JUNGLE'), plan())

    def test_identical_choice_does_not_rewrite_disk(self):
        self.plans.save(plan())
        with patch.object(self.store, 'write', side_effect=AssertionError('unexpected disk write')):
            self.assertTrue(self.plans.save(plan()))

    def test_lookup_and_diagnostics_never_read_or_write_disk(self):
        self.plans.save(plan())
        with patch.object(self.store, 'read', side_effect=AssertionError('unexpected disk read')), \
                patch.object(self.store, 'write', side_effect=AssertionError('unexpected disk write')):
            self.assertEqual(self.plans.get(31, 'JUNGLE'), plan())
            self.assertEqual(self.plans.find('Cho Gath', 'JUNGLE'), plan())
            self.assertEqual(self.plans.entries(), [plan()])

    def test_name_lookup_normalizes_case_punctuation_and_accents(self):
        self.plans.save(plan(name="  Cho'Gáth  "))
        found = self.plans.find('CHOGATH', 'JUNGLE')
        self.assertEqual(found['champion_id'], 31)
        self.assertEqual(found['champion_name'], "Cho'Gáth")
        self.assertIsNone(self.plans.find('Warwick', 'JUNGLE'))
        self.assertIsNone(self.plans.find('chogath', 'TOP'))

    def test_ambiguous_normalized_name_does_not_choose_another_id(self):
        self.plans.save(plan())
        self.plans.save(plan(32, 'Cho Gath'))
        self.assertIsNone(self.plans.find('Chogath', 'JUNGLE'))
        self.assertEqual(self.plans.get(31, 'JUNGLE'), plan())
        self.assertEqual(self.plans.get(32, 'JUNGLE')['champion_id'], 32)

    def test_other_role_with_equal_name_does_not_make_matching_role_ambiguous(self):
        self.plans.save(plan())
        self.plans.save(plan(32, 'Cho Gath', 'TOP'))
        self.assertEqual(self.plans.find('Chogath', 'JUNGLE'), plan())

    def test_nunu_aliases_find_the_same_plan_without_crossing_roles(self):
        choice = plan(20, 'Nunu e Willump')
        self.plans.save(choice)
        for name in ('Nunu e Willump', 'Nunu & Willump', 'Nunu and Willump', 'Nunu', 'NUNU'):
            with self.subTest(name=name):
                self.assertEqual(champion_key(name), 'nunuwillump')
                self.assertEqual(self.plans.find(name, 'JUNGLE'), choice)
                self.assertIsNone(self.plans.find(name, 'TOP'))

    def test_nunu_alias_collision_between_ids_stays_ambiguous(self):
        self.plans.save(plan(20, 'Nunu e Willump'))
        self.plans.save(plan(21, 'Nunu'))
        self.assertIsNone(self.plans.find('Nunu & Willump', 'JUNGLE'))
        self.assertIsNone(self.plans.find('Nunu', 'JUNGLE'))
        self.assertEqual(self.plans.get(20, 'JUNGLE'), plan(20, 'Nunu e Willump'))

    def test_aliases_do_not_remove_connectors_from_other_names(self):
        self.assertEqual(champion_key('Annie e Jax'), 'annieejax')
        self.assertEqual(champion_key('Annie and Jax'), 'annieandjax')
        self.assertEqual(champion_key('Annie & Jax'), 'anniejax')
        self.assertEqual(champion_key('Nunu and Willump X'), 'nunuandwillumpx')
        self.assertEqual(champion_key('Nunu\0'), '')
        self.assertEqual(champion_key('<Nunu>'), '')

    def test_invalid_manual_choices_never_change_previous_choice(self):
        self.plans.save(plan())
        original = self.path.read_bytes()
        invalid = [None, [], {}, {**plan(), 'champion_id': True},
                   {**plan(), 'champion_id': 0}, {**plan(), 'champion_id': 10_001},
                   {**plan(), 'role': 'AUTO'}, {**plan(), 'role': []},
                   {**plan(), 'role': 'mid'}, {**plan(), 'champion_name': ''},
                   {**plan(), 'champion_name': ' '}, {**plan(), 'champion_name': '!' * 4},
                   {**plan(), 'champion_name': '<img>'}, {**plan(), 'champion_name': 'Zed\n'},
                   {**plan(), 'champion_name': 'A' * 49}, {**plan(), 'champion_name': 'Zed\u202e'},
                   {**plan(), 'build': None}]
        for field in ('core_ids', 'starter_ids', 'boots_ids'):
            for value in (None, '3084', [True], [0], [-1], [2_147_483_648], [3.14]):
                choice = plan();choice['build'][field] = value;invalid.append(choice)
        for core in ([], [1, 1], list(range(1, 8))):
            invalid.append(plan(core=core))
        choice = plan();choice['build']['starter_ids'] = list(range(1, 14));invalid.append(choice)
        choice = plan();choice['build']['boots_ids'] = list(range(1, 8));invalid.append(choice)
        for choice in invalid:
            with self.subTest(choice=choice):
                with self.assertRaises(ValueError):
                    self.plans.save(choice)
                self.assertEqual(self.plans.get(31, 'JUNGLE'), plan())
                self.assertEqual(self.path.read_bytes(), original)

    def test_failed_write_preserves_previous_ram_and_disk(self):
        self.plans.save(plan())
        original = self.path.read_bytes()
        latest = plan(core=[3084, 4401])
        with patch.object(self.store, 'write', return_value=False):
            self.assertFalse(self.plans.save(latest))
        self.assertEqual(self.plans.get(31, 'JUNGLE'), plan())
        self.assertEqual(self.path.read_bytes(), original)
        with patch('server.os.replace', side_effect=OSError('locked')):
            self.assertFalse(self.plans.save(latest))
        self.assertEqual(self.plans.get(31, 'JUNGLE'), plan())
        self.assertEqual(self.path.read_bytes(), original)

    def test_failed_first_write_does_not_claim_the_choice_was_saved(self):
        with patch.object(self.store, 'write', side_effect=OSError('disk unavailable')):
            self.assertFalse(self.plans.save(plan()))
        self.assertEqual(self.plans.entries(), [])
        self.assertFalse(self.path.exists())
        self.assertTrue(self.store.warning)

    def test_entry_limit_preserves_all_existing_entries_and_allows_replacement(self):
        with patch('purchase_plans.MAX_ENTRIES', 2):
            self.plans.save(plan())
            self.plans.save(plan(19, 'Warwick'))
            with self.assertRaises(ValueError):
                self.plans.save(plan(238, 'Zed', 'MID'))
            self.assertTrue(self.plans.save(plan(core=[3084])))
            self.assertEqual(len(self.plans.entries()), 2)

    def test_corrupt_json_is_preserved_by_existing_store(self):
        self.path.write_text('{broken', encoding='utf-8')
        loaded = SavedPurchasePlans(self.store)
        copies = list(Path(self.tmp.name).glob(FILE_NAME + '.invalid-*'))
        self.assertEqual(len(copies), 1)
        self.assertEqual(copies[0].read_text(encoding='utf-8'), '{broken')
        self.assertEqual(loaded.entries(), [])
        self.assertTrue(loaded.save(plan()))

    def test_invalid_schema_future_version_and_entry_are_preserved_before_replacement(self):
        cases = [[], {}, {'version': True, 'entries': []}, {'version': 3, 'entries': []},
                 {'version': 2, 'entries': [plan()]},
                 {'version': 1, 'entries': [], 'token': 'must-not-persist'},
                 {'version': 1, 'entries': [plan(), plan()]},
                 {'version': 1, 'entries': [dict(plan(), account='private')]},
                 {'version': 1, 'entries': [dict(plan(), role='AUTO')]},
                 {'version': 1, 'entries': [dict(plan(), build={'core_ids': [3084]})]}]
        for case in cases:
            with self.subTest(case=case), tempfile.TemporaryDirectory() as folder:
                store = LocalStore(folder)
                path = Path(folder) / FILE_NAME
                path.write_text(json.dumps(case), encoding='utf-8')
                original = path.read_bytes()
                loaded = SavedPurchasePlans(store)
                copies = list(Path(folder).glob(FILE_NAME + '.invalid-*'))
                self.assertEqual(len(copies), 1)
                self.assertEqual(copies[0].read_bytes(), original)
                self.assertFalse(path.exists())
                self.assertEqual(loaded.entries(), [])
                self.assertTrue(loaded.save(plan()))
                self.assertEqual(copies[0].read_bytes(), original)
                self.assertTrue(store.warning)

    def test_oversized_entries_are_not_partially_loaded(self):
        choices = [plan(), plan(19, 'Warwick'), plan(238, 'Zed', 'MID')]
        self.write_document({'version': 1, 'entries': choices})
        with patch('purchase_plans.MAX_ENTRIES', 2):
            loaded = SavedPurchasePlans(self.store)
        self.assertEqual(loaded.entries(), [])
        self.assertEqual(len(list(Path(self.tmp.name).glob(FILE_NAME + '.invalid-*'))), 1)

    def test_unrecoverable_invalid_document_is_not_truncated_on_manual_save(self):
        self.write_document({'version': 3, 'entries': []})
        original = self.path.read_bytes()
        with patch('purchase_plans.os.replace', side_effect=OSError('locked')):
            loaded = SavedPurchasePlans(self.store)
        self.assertFalse(loaded.save(plan()))
        self.assertEqual(loaded.entries(), [])
        self.assertEqual(self.path.read_bytes(), original)
        self.assertTrue(self.store.warning)

    def test_invalid_lookups_are_neutral_and_cannot_match_another_role(self):
        self.plans.save(plan())
        for identifier, role in ((True, 'JUNGLE'), (0, 'JUNGLE'), (31, 'AUTO'), (31, []), ('31', 'JUNGLE')):
            self.assertIsNone(self.plans.get(identifier, role))
        for name, role in ((None, 'JUNGLE'), ([], 'JUNGLE'), ('!' * 4, 'JUNGLE'),
                           ('A' * 49, 'JUNGLE'), ('Cho\0Gath', 'JUNGLE'),
                           ('Cho<>Gath', 'JUNGLE'), ("Cho'Gath", 'AUTO'), ("Cho'Gath", [])):
            self.assertIsNone(self.plans.find(name, role))

    def test_v1_choices_load_as_rift_without_writing_or_recovering_the_file(self):
        choices = [plan(), plan(19, 'Warwick'), plan(234, 'Viego')]
        self.write_document({'version': 1, 'entries': choices})
        original = self.path.read_bytes()
        with patch.object(self.store, 'write', side_effect=AssertionError('migration must stay in RAM')):
            loaded = SavedPurchasePlans(self.store)
            for choice in choices:
                self.assertEqual(loaded.get(choice['champion_id'], choice['role']), choice)
                self.assertEqual(loaded.get(choice['champion_id'], choice['role'], 'RIFT'), choice)
                self.assertIsNone(loaded.get(choice['champion_id'], 'ARAM', 'ARAM'))
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(list(Path(self.tmp.name).glob(FILE_NAME + '.invalid-*')), [])
        self.assertEqual(len(loaded.entries()), 3)

    def test_first_explicit_save_migrates_v1_even_if_the_choice_is_unchanged(self):
        choices = [plan(), plan(19, 'Warwick'), plan(234, 'Viego')]
        self.write_document({'version': 1, 'entries': choices})
        loaded = SavedPurchasePlans(self.store)
        with patch.object(self.store, 'write', wraps=self.store.write) as write:
            self.assertTrue(loaded.save(plan()))
            self.assertTrue(loaded.save({**plan(), 'mode': 'RIFT'}))
        write.assert_called_once()
        document = json.loads(self.path.read_text(encoding='utf-8'))
        self.assertEqual(document['version'], 2)
        self.assertEqual(len(document['entries']), 3)
        self.assertTrue(all(row['mode'] == 'RIFT' for row in document['entries']))
        restarted = SavedPurchasePlans(self.store)
        for choice in choices:
            self.assertEqual(restarted.get(choice['champion_id'], choice['role']), choice)

    def test_aram_choice_is_separate_from_both_rift_roles_across_restart(self):
        jungle, top = plan(), plan(role='TOP', core=[3084, 2502])
        first, latest = aram_plan(core=[6653, 3084]), aram_plan(core=[3084, 4401])
        for choice in (jungle, top, first, latest):
            self.assertTrue(self.plans.save(choice))
        loaded = SavedPurchasePlans(self.store)
        self.assertEqual(loaded.get(31, 'JUNGLE'), jungle)
        self.assertEqual(loaded.get(31, 'TOP', 'RIFT'), top)
        self.assertEqual(loaded.get(31, 'ARAM', 'ARAM'), latest)
        self.assertEqual(loaded.find('CHOGATH', 'ARAM', 'ARAM'), latest)
        self.assertEqual(loaded.find('CHOGATH', 'TOP'), top)
        self.assertIsNone(loaded.get(31, 'ARAM'))
        self.assertEqual(len(loaded.entries()), 3)
        document = json.loads(self.path.read_text(encoding='utf-8'))
        self.assertEqual({row['mode'] for row in document['entries']}, {'RIFT', 'ARAM'})

    def test_saving_aram_migrates_old_rift_choices_without_overwriting_them(self):
        choices = [plan(), plan(19, 'Warwick')]
        self.write_document({'version': 1, 'entries': choices})
        loaded = SavedPurchasePlans(self.store)
        self.assertTrue(loaded.save(aram_plan(core=[6653])))
        restarted = SavedPurchasePlans(self.store)
        for choice in choices:
            self.assertEqual(restarted.get(choice['champion_id'], choice['role']), choice)
        self.assertEqual(restarted.get(31, 'ARAM', 'ARAM'), aram_plan(core=[6653]))
        self.assertEqual(json.loads(self.path.read_text(encoding='utf-8'))['version'], 2)

    def test_mode_scopes_name_ambiguity_and_all_reads_are_deep_copies_without_io(self):
        self.plans.save(plan())
        self.plans.save(aram_plan(32, 'Cho Gath'))
        self.assertEqual(self.plans.find('Chogath', 'JUNGLE'), plan())
        self.assertEqual(self.plans.find('Chogath', 'ARAM', 'ARAM')['champion_id'], 32)
        with patch.object(self.store, 'read', side_effect=AssertionError('unexpected read')), \
                patch.object(self.store, 'write', side_effect=AssertionError('unexpected write')):
            for returned in (self.plans.get(32, 'ARAM', 'ARAM'),
                             self.plans.find('CHOGATH', 'ARAM', 'ARAM'), self.plans.entries()[0]):
                returned['build']['core_ids'].append(123)
                returned['mode'] = 'RIFT'
            self.assertEqual(self.plans.get(32, 'ARAM', 'ARAM'), aram_plan(32, 'Cho Gath'))
        self.plans.save(aram_plan(33, 'Chogath'))
        self.assertIsNone(self.plans.find('Chogath', 'ARAM', 'ARAM'))
        self.assertEqual(self.plans.find('Chogath', 'JUNGLE'), plan())

    def test_mode_and_role_mismatches_are_never_inferred_or_saved(self):
        self.plans.save(plan())
        original = self.path.read_bytes()
        invalid = [{**plan(), 'mode': mode} for mode in (None, False, [], '', 'aram', 'KIWI', 'ranked')]
        invalid.extend([{**plan(), 'mode': 'ARAM'}, {**aram_plan(), 'mode': 'RIFT'},
                        {**plan(), 'role': 'ARAM'}, {**aram_plan(), 'role': 'AUTO'}])
        for choice in invalid:
            with self.subTest(choice=choice):
                with self.assertRaises(ValueError):
                    self.plans.save(choice)
                self.assertEqual(self.path.read_bytes(), original)
        for mode in (None, False, [], '', 'aram', 'KIWI'):
            self.assertIsNone(self.plans.get(31, 'JUNGLE', mode))
            self.assertIsNone(self.plans.find("Cho'Gath", 'JUNGLE', mode))
        self.assertIsNone(self.plans.get(31, 'JUNGLE', 'ARAM'))
        self.assertIsNone(self.plans.find("Cho'Gath", 'JUNGLE', 'ARAM'))

    def test_failed_v1_migration_keeps_original_file_and_retries_on_next_explicit_save(self):
        self.write_document({'version': 1, 'entries': [plan()]})
        original = self.path.read_bytes()
        loaded = SavedPurchasePlans(self.store)
        with patch.object(self.store, 'write', return_value=False):
            self.assertFalse(loaded.save(plan()))
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(loaded.get(31, 'JUNGLE'), plan())
        self.assertTrue(loaded.save(plan()))
        self.assertEqual(json.loads(self.path.read_text(encoding='utf-8'))['version'], 2)

    def test_v2_incompatible_modes_and_duplicate_scoped_keys_are_preserved(self):
        cases = [
            {'version': 2, 'entries': [{**plan(), 'mode': 'ARAM'}]},
            {'version': 2, 'entries': [{**aram_plan(), 'mode': 'RIFT'}]},
            {'version': 2, 'entries': [aram_plan(), aram_plan()]},
            {'version': 2, 'entries': [{**aram_plan(), 'mode': 'KIWI'}]},
        ]
        for case in cases:
            with self.subTest(case=case), tempfile.TemporaryDirectory() as folder:
                store = LocalStore(folder)
                path = Path(folder) / FILE_NAME
                path.write_text(json.dumps(case), encoding='utf-8')
                original = path.read_bytes()
                loaded = SavedPurchasePlans(store)
                self.assertEqual(loaded.entries(), [])
                copies = list(Path(folder).glob(FILE_NAME + '.invalid-*'))
                self.assertEqual(len(copies), 1)
                self.assertEqual(copies[0].read_bytes(), original)


if __name__ == '__main__':
    unittest.main()
