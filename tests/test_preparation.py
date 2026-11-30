import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import MagicMock, patch

from preparation import (Preparation, PreparationError, RECOMMENDED_BUILD,
                         OBSERVED_INVENTORY, _classify_builds)
from build_source import BuildSourceError
from build_cache import BuildCache
from league_client import LeagueClientError


def suggestion():
    return {'source': 'OP.GG', 'source_url': 'https://op.gg/lol/champions/sylas/build/mid',
            'champion': {'id': 517, 'key': 'Sylas', 'name': 'Sylas'}, 'role': 'MID',
            'patch': None, 'source_trend_version': '16.21',
            'retrieved_at': '2026-10-23T14:00:00Z',
            'requested_filters': {'game_mode': 'ranked', 'tier': 'emerald_plus', 'locale': 'pt_BR'},
            'rune_pages': [{'primary_style_id': 8000, 'sub_style_id': 8400,
                            'selected_perk_ids': [8010, 8009, 9105, 8299, 8242, 8444, 5008, 5008, 5001],
                            'names': ['Conquistador'], 'sample_games': 100, 'wins': 50, 'pick_rate': .6}],
            'item_builds': [{'starter_ids': [1056, 2003, 2003], 'boots_ids': [3020],
                             'core_ids': [3152, 4633, 3157], 'core_names': ['Item 1', 'Item 2', 'Item 3'],
                             'sample_games': 100, 'wins': 50, 'pick_rate': .5}]}


class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.now = [0]
        self.client = MagicMock()
        self.context = {'available': True, 'phase': 'ChampSelect', 'champion_id': 517,
                        'role': 'MID', 'can_apply': True, 'message': '', 'game_version': '16.21'}
        self.client.context.side_effect = lambda: copy.deepcopy(self.context)
        self.client.apply_runes.return_value = {'ok': True, 'message': 'Runas enviadas.'}
        self.client.apply_build.return_value = {'ok': True, 'message': 'Build enviada.'}
        self.source = MagicMock()
        self.source.fetch.side_effect = lambda *_: suggestion()
        self.source.catalog.return_value = [{'id': 517, 'key': 'Sylas', 'name': 'Sylas'}]
        self.service = Preparation(self.tmp.name, client=self.client, source=self.source, clock=lambda: self.now[0])

    def preview(self):
        return self.service.search(517, 'MID')

    def automatic_cache(self, builds):
        cache = BuildCache(self.tmp.name, wall_clock=lambda: datetime(2026, 10, 25, 12, tzinfo=timezone.utc).timestamp())
        data = suggestion()
        data['item_builds'] = copy.deepcopy(builds)
        cache._catalog = [copy.deepcopy(data['champion'])]
        cache._entries[(517, 'MID')] = {'data': data, 'cached_at': '2025-10-23T14:00:00+00:00'}
        self.service.source = cache
        return cache

    def test_legacy_recommendation_is_typed_and_still_works(self):
        preview = self.preview()
        self.assertEqual(preview['item_builds'][0]['kind'], RECOMMENDED_BUILD)
        config = preview['configurations'][0]
        self.assertEqual(config['association'], 'independent')
        self.assertFalse(config['evidence']['runes_linked'])
        self.assertNotIn('runes', config)
        self.assertNotIn('skill_order', config)
        self.assertNotIn('patch', config)
        self.assertEqual(self.service.build_plan(preview['id'], 0)['build']['kind'], RECOMMENDED_BUILD)
        self.assertTrue(self.service.apply(preview['id'], 'build', 0)['ok'])

    def test_multiple_recommendations_have_distinct_configuration_ids(self):
        data = suggestion()
        data['item_builds'].append({**data['item_builds'][0], 'core_ids': [1234]})
        self.source.fetch.return_value = data
        self.source.fetch.side_effect = None
        configs = self.preview()['configurations']
        self.assertEqual(len(configs), 2)
        self.assertNotEqual(configs[0]['id'], configs[1]['id'])
        self.assertTrue(all(row['association'] == 'independent' for row in configs))

    def test_observed_inventory_and_ambiguous_records_are_never_sent(self):
        preview = self.preview()
        observed = {'kind': OBSERVED_INVENTORY, 'item_ids': [3118, 1056],
                    'match_id': 'match-1', 'participant': {'id': 'player-1'},
                    'runes': {'primary_rune_id': 8112}}
        ambiguous = {**suggestion()['item_builds'][0], 'match_id': 'unknown'}
        record = self.service.previews[preview['id']]['data']
        record['item_builds'].extend([copy.deepcopy(observed), ambiguous])
        for index in (1, 2):
            with self.subTest(index=index):
                with self.assertRaises(PreparationError):
                    self.service.build_plan(preview['id'], index)
                with self.assertRaises(PreparationError):
                    self.service.apply(preview['id'], 'build', index)
        self.assertEqual(record['item_builds'][1], observed)
        self.client.apply_build.assert_not_called()

    def test_partial_observation_is_preserved_without_legacy_permissions(self):
        preview = suggestion()
        observed = {'kind': OBSERVED_INVENTORY, 'item_ids': [42, 12], 'runes': {}}
        preview['item_builds'] = [copy.deepcopy(observed), {'core_ids': [42]}]
        _classify_builds(preview)
        self.assertEqual(preview['item_builds'][0], observed)
        self.assertNotIn('kind', preview['item_builds'][1])
        with self.assertRaises(PreparationError):
            self.service._blocks(observed)

    def test_automatic_build_ignores_observed_or_unknown_kind(self):
        first = suggestion()['item_builds'][0]
        self.automatic_cache([{**first, 'kind': OBSERVED_INVENTORY},
                              {**first, 'kind': 'unknown'}])
        self.assertIsNone(self.service.automatic_build('Sylas', 'MID'))

    def test_automatic_build_selects_pick_rate_then_sample_without_creating_previews(self):
        first = suggestion()['item_builds'][0]
        high_wins = {**first, 'core_ids': [1001], 'pick_rate': .2, 'sample_games': 1000, 'wins': 999}
        popular = {**first, 'core_ids': [2001], 'pick_rate': .5, 'sample_games': 200}
        tied_larger = {**first, 'core_ids': [2002], 'pick_rate': .5, 'sample_games': 500}
        self.automatic_cache([high_wins, popular, tied_larger])
        plan = self.service.automatic_build('Sylas', 'MID')
        self.assertEqual(plan['build']['core_ids'], [2002])
        self.assertEqual(plan['automatic']['rank_metric'], 'pick_rate')
        self.assertEqual(plan['automatic']['pick_rate'], .5)
        self.assertEqual(plan['automatic']['sample_games'], 500)
        self.assertEqual(set(plan['build']), {'core_ids', 'starter_ids', 'boots_ids'})
        self.assertEqual(self.service.previews, {})

    def test_automatic_build_uses_explicit_sample_metric_when_no_pick_rate_exists(self):
        first = suggestion()['item_builds'][0]
        self.automatic_cache([{**first, 'pick_rate': None, 'sample_games': 100},
                              {**first, 'core_ids': [2002], 'pick_rate': None, 'sample_games': 200}])
        plan = self.service.automatic_build('Sylas', 'MID')
        self.assertEqual(plan['build']['core_ids'], [2002])
        self.assertEqual(plan['automatic']['rank_metric'], 'sample_games')
        self.assertIsNone(plan['automatic']['pick_rate'])

    def test_automatic_build_never_calls_sources_client_disk_or_preview_lock(self):
        cache = self.automatic_cache(suggestion()['item_builds'])
        before = copy.deepcopy(cache._entries)
        self.service.query_lock.acquire()
        try:
            with patch.object(cache, 'fetch', side_effect=AssertionError('fetch')), \
                    patch.object(cache, 'request', side_effect=AssertionError('request')), \
                    patch.object(cache, '_read', side_effect=AssertionError('disk read')), \
                    patch.object(cache, '_atomic', side_effect=AssertionError('disk write')):
                plan = self.service.automatic_build('Sylas', 'MID')
        finally:
            self.service.query_lock.release()
        self.assertEqual(self.service.previews, {})
        self.client.assert_not_called()
        self.client.apply_runes.assert_not_called()
        self.client.apply_build.assert_not_called()
        self.assertEqual(cache._entries, before)
        plan['build']['core_ids'].clear()
        self.assertTrue(self.service.automatic_build('Sylas', 'MID')['build']['core_ids'])
        self.assertEqual(list(Path(self.tmp.name).iterdir()), [])

    def test_automatic_build_returns_none_for_missing_role_or_unusable_statistics(self):
        first = suggestion()['item_builds'][0]
        cache = self.automatic_cache([{**first, 'pick_rate': None, 'sample_games': None},
                                      {**first, 'pick_rate': True, 'sample_games': False},
                                      {**first, 'pick_rate': float('nan'), 'sample_games': 0}])
        for name, role in [('Sylas', 'MID'), ('Sylas', 'TOP'), ('Sylas', 'AUTO'), ('Zed', 'MID')]:
            with self.subTest(name=name, role=role):
                self.assertIsNone(self.service.automatic_build(name, role))
        self.assertIsNone(self.service.automatic_build('Sylas', 'MID', True))
        self.service.source = self.source
        self.assertIsNone(self.service.automatic_build('Sylas', 'MID'))
        self.source.fetch.assert_not_called()

    def test_automatic_build_skips_invalid_sequences_and_keeps_cache_age_explicit(self):
        first = suggestion()['item_builds'][0]
        self.automatic_cache([{**first, 'core_ids': [1001, 1001], 'pick_rate': .9},
                              {**first, 'core_ids': [True], 'pick_rate': .8},
                              {**first, 'pick_rate': .1}])
        plan = self.service.automatic_build('Sylas', 'MID')
        self.assertEqual(plan['build']['core_ids'], first['core_ids'])
        self.assertEqual(plan['automatic']['cached_at'], '2025-10-23T14:00:00+00:00')
        self.assertTrue(plan['automatic']['stale'])

    def native_options(self):
        service = MagicMock()
        service.status.return_value = {'state': 'ready', 'ready_count': 1}
        service.roles.return_value = [{'role': role, 'status': 'available' if role == 'MID' else 'unknown',
                                       'declared': role == 'MID', 'stale': False, 'updated_at': '2026-10-23T14:00:00Z'}
                                      for role in ['TOP', 'JUNGLE', 'MID', 'ADC', 'SUPPORT']]
        original = copy.deepcopy(suggestion()['rune_pages'][0])
        rows = []
        for last in [5001, 5011, 5013]:
            row = copy.deepcopy(original)
            row['selected_perk_ids'][8] = last
            row.update(source='Cliente do LoL', source_kind='riot_client', sample_games=None, wins=None,
                       pick_rate=None, source_url='https://www.leagueoflegends.com/en-gb/news/game-updates/patch-13-4-notes/',
                       retrieved_at='2026-10-23T14:00:00Z', cache={'stale': False})
            rows.append(row)
        service.get.return_value = rows
        self.service.recommendations = service
        return service

    def test_three_distinct_site_options_preserve_published_statistics(self):
        native = self.native_options()
        data = suggestion()
        for shard, games, wins, pick in [(5011, 80, 44, .2), (5013, 60, 35, .1)]:
            page = copy.deepcopy(data['rune_pages'][0])
            page['selected_perk_ids'][8] = shard
            page.update(sample_games=games, wins=wins, pick_rate=pick)
            data['rune_pages'].append(page)
        self.source.fetch.side_effect = lambda *_: copy.deepcopy(data)
        value = self.preview()
        pages = value['rune_pages']
        self.assertEqual(len(pages), 3)
        self.assertEqual([page['selected_perk_ids'][8] for page in pages], [5001, 5011, 5013])
        self.assertTrue(all(page['source_kind'] == 'opgg' for page in pages))
        self.assertEqual([page['sample_games'] for page in pages], [100, 80, 60])
        self.assertEqual(value['recommendation_coverage']['provided'], 3)
        native.request.assert_not_called()
        self.client.apply_runes.assert_not_called()
        self.client.apply_build.assert_not_called()

    def test_missing_site_build_never_falls_back_to_client_runes(self):
        native = self.native_options()
        self.source.fetch.side_effect = BuildSourceError('Sem dados da OP.GG.')
        with self.assertRaisesRegex(PreparationError, 'Sem dados da OP.GG.'):
            self.preview()
        native.get.assert_not_called()
        self.assertEqual(list(Path(self.tmp.name).iterdir()), [])

    def test_role_availability_distinguishes_unknown_and_local_off_meta(self):
        native = self.native_options()
        self.source.catalog.return_value[0].update(available_roles=['MID'], cached_roles=['MID', 'TOP'])
        native.roles.return_value[0].update(status='unavailable', declared=False, reason='role_fallback')
        catalog = self.service.catalog()[0]
        states = {row['role']: row for row in catalog['role_availability']}
        self.assertEqual(states['TOP']['state'], 'available')  # A cached OP.GG TOP exists even when the client falls back.
        self.assertEqual(states['TOP']['client_state'], 'unavailable')
        self.assertEqual(states['ADC']['state'], 'unknown')
        self.assertEqual(set(catalog['available_roles']), {'MID'})
        self.assertEqual(set(catalog['cached_roles']), {'MID', 'TOP'})

    def test_missing_alternatives_remain_one_option_and_are_not_padded(self):
        self.native_options().get.return_value = []
        value = self.preview()
        self.assertEqual(len(value['rune_pages']), 1)
        self.assertEqual(value['recommendation_coverage']['provided'], 1)
        self.assertIn('três', value['recommendation_coverage']['message'])

    def test_explicit_refresh_only_requests_site_cache(self):
        native = self.native_options()
        self.service.source = BuildCache(self.tmp.name)
        with patch.object(self.service.source, 'request', return_value={'state': 'updating'}):
            self.service.refresh_cache(517, 'MID')
        native.request.assert_not_called()
        self.service.source = self.source
        self.preview()
        native.request.assert_not_called()

    def test_selected_site_option_uses_its_actual_ids_and_same_existing_page_contract(self):
        self.native_options()
        data = suggestion()
        for shard in (5011, 5013):
            page = copy.deepcopy(data['rune_pages'][0])
            page['selected_perk_ids'][8] = shard
            data['rune_pages'].append(page)
        self.source.fetch.side_effect = lambda *_: copy.deepcopy(data)
        value = self.preview()
        self.service.apply(value['id'], 'runes', 2, target_page_id=42)
        sent = self.client.apply_runes.call_args
        self.assertEqual(sent.args[0]['selectedPerkIds'], value['rune_pages'][2]['selected_perk_ids'])
        self.assertEqual(sent.args[3], 42)

    def test_preview_and_catalog_never_write_client_or_history(self):
        self.service.catalog()
        self.preview()
        self.source.fetch.assert_called_once_with(517, 'MID')
        self.client.apply_runes.assert_not_called()
        self.client.apply_build.assert_not_called()
        self.assertEqual(list(Path(self.tmp.name).iterdir()), [])

    def test_default_cache_miss_never_calls_network_in_preview_request(self):
        with patch('build_source.BuildSource._call_tool', side_effect=AssertionError('network in selection')) as network:
            service = Preparation(self.tmp.name, client=self.client)
            try:
                self.assertIsInstance(service.source, BuildCache)
                self.assertEqual(service.source.directory, Path(self.tmp.name) / 'build-cache')
                with self.assertRaises(PreparationError):
                    service.search(238, 'MID')
                self.assertIn(service.cache_status()['state'], {'starting', 'updating', 'offline'})
                network.assert_not_called()
                self.client.apply_runes.assert_not_called()
            finally:
                service.close()

    def test_local_preview_preserves_cache_age_and_refresh_is_separate_from_import(self):
        service = Preparation(self.tmp.name, client=self.client)
        data = suggestion()
        data['cache'] = {'stale': True, 'refreshing': True, 'cached_at': '2026-10-22T14:00:00Z',
                         'age_seconds': 86400, 'last_error': None}
        with patch.object(service.source, 'fetch', return_value=data), patch.object(service.source, 'request') as request:
            preview = service.search(517, 'MID')
            self.assertEqual(preview['cache'], data['cache'])
            self.assertIsNone(preview['patch'])
            request.return_value = {'state': 'updating'}
            self.assertEqual(service.refresh_cache(517, 'MID'), {'state': 'updating'})
            request.assert_called_once_with(517, 'MID', force=True)
            request.side_effect = BuildSourceError('Campeão indisponível.')
            with self.assertRaisesRegex(PreparationError, 'Campeão indisponível'):
                service.refresh_cache(9999, 'MID')
        self.client.apply_runes.assert_not_called()
        self.client.apply_build.assert_not_called()
        service.close()

    def test_each_explicit_import_is_idempotent_and_uses_stored_ids(self):
        preview = self.preview()
        preview['rune_pages'][0]['selected_perk_ids'][0] = 999999
        self.assertTrue(self.service.apply(preview['id'], 'runes', 0, target_page_id=42)['ok'])
        self.assertTrue(self.service.apply(preview['id'], 'runes', 0, target_page_id=42)['ok'])
        self.client.apply_runes.assert_called_once()
        page, champion, role, target = self.client.apply_runes.call_args.args
        self.assertEqual((champion, role), (517, 'MID'))
        self.assertEqual(page['selectedPerkIds'][0], 8010)
        self.assertEqual(target, 42)
        self.assertNotIn('name', page)
        self.service.apply(preview['id'], 'build', 0)
        blocks, champion, role = self.client.apply_build.call_args.args
        self.assertEqual((champion, role), (517, 'MID'))
        self.assertIn({'id': '2003', 'count': 2}, blocks[0]['items'])

    def test_expired_or_unrecognized_preview_cannot_import(self):
        preview = self.preview()
        self.now[0] = 600
        for preview_id in (preview['id'], 'A' * 32):
            with self.subTest(preview_id=preview_id), self.assertRaises(PreparationError):
                self.service.apply(preview_id, 'runes', 0, target_page_id=42)
        self.client.apply_runes.assert_not_called()

    def test_target_or_phase_change_refuses_without_writes(self):
        preview = self.preview()
        for patch in ({'champion_id': 84}, {'role': 'JUNGLE'}, {'phase': 'InProgress'}, {'can_apply': False}):
            with self.subTest(patch=patch):
                old = copy.deepcopy(self.context)
                self.context.update(patch)
                with self.assertRaises(PreparationError):
                    self.service.apply(preview['id'], 'runes', 0, target_page_id=42)
                self.context = old
        self.client.apply_runes.assert_not_called()

    def test_explicit_role_is_allowed_when_client_role_is_unknown(self):
        preview = self.preview()
        self.context['role'] = 'AUTO'
        self.assertTrue(self.service.apply(preview['id'], 'runes', 0, target_page_id=42)['ok'])

    def test_uncertain_import_is_not_retried_by_repeated_click(self):
        preview = self.preview()
        self.client.apply_runes.side_effect = LeagueClientError('Resposta não confirmada.')
        with self.assertRaises(PreparationError):
            self.service.apply(preview['id'], 'runes', 0, target_page_id=42)
        with self.assertRaisesRegex(PreparationError, 'envio anterior'):
            self.service.apply(preview['id'], 'runes', 0, target_page_id=42)
        self.client.apply_runes.assert_called_once()

    def test_concurrent_click_does_not_duplicate_client_write(self):
        preview = self.preview()
        entered, release = threading.Event(), threading.Event()
        results = []
        def slow_import(*_):
            entered.set()
            release.wait(2)
            return {'ok': True}
        self.client.apply_runes.side_effect = slow_import
        thread = threading.Thread(target=lambda: results.append(self.service.apply(preview['id'], 'runes', 0, target_page_id=42)))
        thread.start()
        try:
            self.assertTrue(entered.wait(1))
            with self.assertRaisesRegex(PreparationError, 'em andamento'):
                self.service.apply(preview['id'], 'runes', 0, target_page_id=42)
        finally:
            release.set()
            thread.join(2)
        self.assertEqual(results, [{'ok': True, 'message': 'Sugestão enviada ao cliente do LoL.'}])
        self.client.apply_runes.assert_called_once()

    def test_bad_requests_never_reach_source_or_client(self):
        for champion, role in ((True, 'MID'), (0, 'MID'), (517, 'AUTO'), (517, [])):
            with self.subTest(champion=champion, role=role), self.assertRaises(PreparationError):
                self.service.search(champion, role)
        preview = self.preview()
        for kind, index in (([], 0), ('runes', True), ('build', -1), ('runes', 10)):
            with self.subTest(kind=kind, index=index), self.assertRaises(PreparationError):
                self.service.apply(preview['id'], kind, index)
        self.source.fetch.assert_called_once()
        self.client.apply_runes.assert_not_called()
        self.client.apply_build.assert_not_called()

    def test_source_identity_mismatch_and_failure_do_not_store_preview(self):
        wrong = suggestion()
        wrong['role'] = 'ADC'
        self.source.fetch.side_effect = lambda *_: wrong
        with self.assertRaises(PreparationError):
            self.preview()
        self.source.fetch.side_effect = BuildSourceError('Fonte indisponível.')
        with self.assertRaisesRegex(PreparationError, 'Fonte indisponível'):
            self.preview()
        self.assertFalse(self.service.previews)

    def test_preview_cache_is_bounded_and_prunes_expired_entries(self):
        for _ in range(12):
            self.preview()
        self.assertEqual(len(self.service.previews), 8)
        self.now[0] = 601
        self.preview()
        self.assertEqual(len(self.service.previews), 1)

    def test_context_cache_never_replaces_fresh_import_validation(self):
        self.assertTrue(self.service.context()['can_apply'])
        self.context['can_apply'] = False
        self.assertTrue(self.service.context()['can_apply'])
        with self.assertRaises(PreparationError):
            self.service.apply(self.preview()['id'], 'build', 0)
        self.client.apply_build.assert_not_called()

    def test_expiry_during_context_read_cancels_before_import(self):
        preview = self.preview()
        self.now[0] = 599
        def slow_context():
            self.now[0] = 601
            return copy.deepcopy(self.context)
        self.client.context.side_effect = slow_context
        with self.assertRaisesRegex(PreparationError, 'expirou'):
            self.service.apply(preview['id'], 'runes', 0, target_page_id=42)
        self.client.apply_runes.assert_not_called()
        self.assertIsNone(self.service.active_deadline)
        self.assertIsNone(self.service.active_guard)

    def test_app_guard_change_during_context_read_cancels_import(self):
        preview = self.preview()
        permitted = [True]
        def changed_context():
            permitted[0] = False
            return copy.deepcopy(self.context)
        self.client.context.side_effect = changed_context
        with self.assertRaisesRegex(PreparationError, 'estado do Coach mudou'):
            self.service.apply(preview['id'], 'runes', 0, target_page_id=42, guard=lambda: permitted[0])
        self.client.apply_runes.assert_not_called()
        with self.assertRaises(PreparationError):
            self.service._before_write()

    def test_atomic_backup_preserves_original_without_export_or_partial_files(self):
        original = {'itemSets': [{'uid': 'personal', 'unknown': {'keep': True}}], 'accountId': 123}
        self.assertTrue(self.service._backup('itemsets', original))
        paths = list((Path(self.tmp.name) / 'client-backups').iterdir())
        self.assertEqual(len(paths), 1)
        self.assertEqual(json.loads(paths[0].read_text(encoding='utf-8')), original)
        with self.assertRaises(ValueError):
            self.service._backup('runes', {'invalid': float('nan')})
        self.assertEqual(list((Path(self.tmp.name) / 'client-backups').iterdir()), paths)

    def test_malformed_build_does_not_import_or_mark_write_attempted(self):
        malformed = suggestion()
        malformed['item_builds'][0]['core_ids'] = [True]
        self.source.fetch.side_effect = lambda *_: malformed
        preview = self.preview()
        with self.assertRaises(PreparationError):
            self.service.apply(preview['id'], 'build', 0)
        self.client.apply_build.assert_not_called()
        self.assertFalse(self.service.previews[preview['id']]['uncertain'])

    def test_edited_runes_are_copied_and_idempotency_includes_page_and_selections(self):
        preview = self.preview()
        page = {'primaryStyleId': 8000, 'subStyleId': 8400,
                'selectedPerkIds': [8010, 8009, 9105, 8299, 8242, 8444, 5008, 5008, 5001]}
        self.service.apply(preview['id'], 'runes', 0, rune_page=page, target_page_id=42)
        self.service.apply(preview['id'], 'runes', 0, rune_page=page, target_page_id=42)
        self.client.apply_runes.assert_called_once_with(page, 517, 'MID', 42)
        page['selectedPerkIds'][6] = 5005
        self.service.apply(preview['id'], 'runes', 0, rune_page=page, target_page_id=42)
        self.service.apply(preview['id'], 'runes', 0, rune_page=page, target_page_id=43)
        self.assertEqual(self.client.apply_runes.call_count, 3)
        page['selectedPerkIds'][0] = 999999
        self.assertEqual(self.client.apply_runes.call_args.args[0]['selectedPerkIds'][0], 8010)
        self.assertEqual(self.service.previews[preview['id']]['data']['rune_pages'][0]['selected_perk_ids'][6], 5008)

    def test_missing_or_invalid_target_and_custom_page_fail_before_client(self):
        preview = self.preview()
        valid = {'primaryStyleId': 8000, 'subStyleId': 8400,
                 'selectedPerkIds': [8010, 8009, 9105, 8299, 8242, 8444, 5008, 5008, 5001]}
        for target in (None, True, '42', 0, -1, 2**31):
            with self.subTest(target=target), self.assertRaises(PreparationError):
                self.service.apply(preview['id'], 'runes', 0, target_page_id=target)
        invalids = [dict(valid, name='arbitrary'), dict(valid, primaryStyleId=True),
                    dict(valid, subStyleId=8000), dict(valid, selectedPerkIds=[5008]),
                    dict(valid, selectedPerkIds=[True] * 9), []]
        for page in invalids:
            with self.subTest(page=page), self.assertRaises(PreparationError):
                self.service.apply(preview['id'], 'runes', 0, target_page_id=42, rune_page=page)
        for kwargs in ({'rune_page': valid}, {'target_page_id': 42}):
            with self.assertRaises(PreparationError):
                self.service.apply(preview['id'], 'build', 0, **kwargs)
        self.client.apply_runes.assert_not_called()
        self.client.apply_build.assert_not_called()
        self.assertFalse(self.service.previews[preview['id']]['uncertain'])

    def test_rune_page_a_b_a_reimports_restored_configuration_but_skips_consecutive_duplicate(self):
        preview = self.preview()
        page_a = {'primaryStyleId': 8000, 'subStyleId': 8400,
                  'selectedPerkIds': [8010, 8009, 9105, 8299, 8242, 8444, 5008, 5008, 5001]}
        page_b = copy.deepcopy(page_a)
        page_b['selectedPerkIds'][6] = 5005
        for page in (page_a, page_a, page_b, page_a, page_a):
            self.service.apply(preview['id'], 'runes', 0, rune_page=page, target_page_id=42)
        self.assertEqual(self.client.apply_runes.call_count, 3)
        self.assertEqual([call.args[0] for call in self.client.apply_runes.call_args_list], [page_a, page_b, page_a])

    def test_rune_replacement_invalidates_same_destination_across_previews_only_after_success(self):
        first, second = self.preview(), self.preview()
        self.service.apply(first['id'], 'build', 0)
        self.service.apply(first['id'], 'runes', 0, target_page_id=42)
        self.service.apply(first['id'], 'runes', 0, target_page_id=43)
        self.client.apply_runes.side_effect = LeagueClientError('Resposta não confirmada.')
        with self.assertRaises(PreparationError):
            self.service.apply(second['id'], 'runes', 0, target_page_id=42)
        second_record = self.service.previews[second['id']]
        original_uncertain = copy.deepcopy(second_record['uncertain'])
        self.assertEqual(len(self.service.previews[first['id']]['applied']), 3)
        self.client.apply_runes.side_effect = None
        third = self.preview()
        self.service.apply(third['id'], 'runes', 0, target_page_id=42)
        self.assertEqual(second_record['uncertain'], original_uncertain)
        self.assertEqual(self.service.previews[first['id']]['applied'], {('build', 0), ('runes', 0, 43, None)})
        self.service.apply(first['id'], 'runes', 0, target_page_id=42)
        self.assertEqual(self.client.apply_runes.call_count, 5)
        self.service.apply(first['id'], 'runes', 0, target_page_id=42)
        self.service.apply(first['id'], 'build', 0)
        self.assertEqual(self.client.apply_runes.call_count, 5)
        self.client.apply_build.assert_called_once()

    def test_build_plan_uses_only_stored_preview_and_never_queries_or_writes(self):
        preview = self.preview()
        preview['item_builds'][0]['core_ids'] = [999999]
        plan = self.service.build_plan(preview['id'], 0)
        self.assertEqual((plan['champion_id'], plan['champion_name'], plan['role']), (517, 'Sylas', 'MID'))
        self.assertEqual(plan['build']['core_ids'], [3152, 4633, 3157])
        plan['build']['core_ids'].clear()
        self.assertEqual(self.service.build_plan(preview['id'], 0)['build']['core_ids'], [3152, 4633, 3157])
        self.source.fetch.assert_called_once()
        self.client.context.assert_not_called()
        self.client.apply_build.assert_not_called()
        for preview_id, index in [('bad', 0), (preview['id'], True), (preview['id'], -1), (preview['id'], 9)]:
            with self.assertRaises(PreparationError):
                self.service.build_plan(preview_id, index)
        self.now[0] = 600
        with self.assertRaisesRegex(PreparationError, 'expirou'):
            self.service.build_plan(preview['id'], 0)

    def test_editor_icon_error_is_public_preparation_error(self):
        self.service.assets = MagicMock()
        self.service.assets.icon.side_effect = LeagueClientError('Ícone desconhecido.')
        with self.assertRaisesRegex(PreparationError, 'Ícone desconhecido'):
            self.service.rune_icon('perk', 123)


if __name__ == '__main__':
    unittest.main()
