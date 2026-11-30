import copy
import json
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, mock_open, patch

from aram_builds_catalog import ITEM_DETAILS as ARAM_ITEM_DETAILS, ITEM_NAMES as ARAM_ITEM_NAMES, editorial as aram_main_editorial
from build_packages import _load_item_details, load_package
from draft_plans import load_draft_plan_catalog
from league_client import LeagueClient
from offline_builds import draft_status, load_current
from queue_status import QueueStatus
from server import CoachApp, COUNTER_AUTHORIZED_SOURCES, Handler
from situational_guidance import load_flexible_builds, load_guidance, load_purchase_comparisons


def session():
    return {'localPlayerCellId': 0,
            'myTeam': [{'cellId': 0, 'championId': 1, 'name': 'PRIVATE'}, {'cellId': 1, 'championId': 2}],
            'theirTeam': [{'cellId': 5, 'championId': 3}, {'cellId': 6, 'championId': 4}],
            'actions': [[{'type': 'pick', 'actorCellId': 1, 'championId': 2, 'completed': True},
                         {'type': 'pick', 'actorCellId': 5, 'championId': 3, 'completed': True},
                         {'type': 'pick', 'actorCellId': 6, 'championId': 4, 'completed': False}]]}


class DraftPlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1] / 'offline-data'
        cls.path = root / 'draft-plans.json'
        cls.champions = load_current(root)['champions']
        cls.package = load_package(root / 'build-patches', include_item_names=True)

    def test_equipment_metadata_is_optional_and_matches_the_active_item_allowlist(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            path = directory / 'item-details-26.22.json'
            names = {'1001': 'Botas'}
            self.assertEqual(_load_item_details(directory, '26.22', names), {})
            row = {'id': 1001, 'cost': 300, 'boots': True, 'attributes': '25 de Velocidade de Movimento'}
            document = {'schema': 1, 'patch': '26.22', 'items': [row]}
            path.write_text(json.dumps(document), encoding='utf-8')
            self.assertEqual(_load_item_details(directory, '26.22', names)[1001]['cost'], 300)
            invalid = ({'patch': '26.21'}, {'items': [row, row]},
                       {'items': [{**row, 'id': 3340}]}, {'items': [{**row, 'cost': True}]})
            for change in invalid:
                with self.subTest(change=change):
                    path.write_text(json.dumps({**document, **change}), encoding='utf-8')
                    self.assertEqual(_load_item_details(directory, '26.22', names), {})

    def test_quick_build_projection_reuses_every_validated_build_without_client_calls(self):
        assets = SimpleNamespace(cached_rune_labels=Mock(return_value=({8010: 'Conquistador'}, {8010: 'Descrição local'})))
        app = object.__new__(CoachApp)
        app.complete_builds = self.package
        app.complete_guidance = load_guidance(self.path.parent / 'build-patches', self.package)
        app.flexible_builds = load_flexible_builds(self.path.parent / 'build-patches', self.package)
        app.purchase_comparisons = load_purchase_comparisons(self.path.parent / 'build-patches',
                                                            self.package, app.flexible_builds)
        app.editorial_build_revision = 'fixture-revisao'
        app.offline_builds = load_current(self.path.parent)
        app.preparation = SimpleNamespace(assets=assets)
        handler = object.__new__(Handler)
        handler.server = SimpleNamespace(app=app)
        handler.path = '/api/preparation/catalog?view=editorial'
        handler._authorized = Mock(return_value=True)
        handler._write = Mock()
        handler.do_GET()
        handler._authorized.assert_called_once_with(True)
        status, response = handler._write.call_args.args
        self.assertEqual(status, 200)
        catalog = response['editorial']
        self.assertEqual(catalog['patch'], self.package['patch'])
        self.assertEqual(catalog['revision'], 'fixture-revisao')
        self.assertEqual(catalog['champions'], self.champions)
        self.assertEqual(catalog['item_names'], {**ARAM_ITEM_NAMES, **self.package['item_names']})
        self.assertEqual(catalog['item_details'], {**ARAM_ITEM_DETAILS, **self.package['item_details']})
        plans = catalog['flexible_builds']
        self.assertEqual(set(catalog['purchase_comparisons']), {'leona_support_principal'})
        self.assertEqual(len(plans), 24)
        self.assertEqual(sum(len(review['items']) for review in plans.values()), 45)
        self.assertEqual(sum(len(review['approved_pairs']) for review in plans.values()), 16)
        self.assertEqual(sum(bool(review['approved_pairs']) for review in plans.values()), 15)
        self.assertEqual(sum(review['reserved_slots'] for review in plans.values()), 4)
        self.assertNotIn('karma_support_v06_1', plans)
        self.assertEqual(plans['camille_top_principal']['approved_pairs'][0]['item_ids'], [3026, 6609])
        self.assertEqual(plans['leona_support_principal']['approved_pairs'], [])
        details = catalog['item_details']
        self.assertTrue(details[1001]['boots'])
        self.assertTrue(details[3111]['boots'])
        self.assertEqual(details[3071]['cost'], 3000)
        self.assertIn('400 de Vida', details[3071]['attributes'])
        self.assertEqual(details[2003]['cost'], 50)  # consumível de ARAM
        self.assertNotIn(3340, details)  # berloque
        self.assertNotIn(3128, details)  # outro mapa
        self.assertTrue(all(str(id) in catalog['item_names'] for id in details))
        self.assertEqual(catalog['rune_names'], {8010: 'Conquistador'})
        self.assertNotIn('styles', app.offline_builds)
        self.assertEqual(catalog['rune_styles'], self.package['rune_styles'])
        self.assertEqual(len(catalog['rune_styles']), 5)
        for style in catalog['rune_styles']:
            self.assertEqual(len(style['slots']), 7)
            self.assertTrue(all(slot['perks'] for slot in style['slots']))
        self.assertEqual(catalog['rune_descriptions'], {8010: 'Descrição local'})
        expected = self.package['builds']
        self.assertEqual(len(expected), 820)
        self.assertTrue(all(len(row['items']['core']) == 2 for row in expected))
        self.assertTrue(all(len(set(row['items']['boots'] + row['items']['core'] + row['items']['complement'])) == 4
                            for row in expected))
        aram_builds = aram_main_editorial()
        self.assertTrue(aram_builds)
        expected = aram_builds + expected
        self.assertEqual(len(catalog['builds']), len(expected))
        self.assertEqual(len({row['id'] for row in catalog['builds']}), len(expected))
        self.assertEqual(sum(len(entry.get('substitutions', ())) for rows in catalog['guidance'].values()
                             for entry in rows.values()), 146)
        for row, original in zip(catalog['builds'], expected):
            self.assertEqual(row, {key: original[key] for key in row})
            self.assertNotIn('win_rate', row)
        for row in catalog['builds']:
            for entry in catalog['guidance'].get(row['id'], {}).values():
                self.assertLessEqual(set(entry), {'when', 'substitutions'})
                for swap in entry.get('substitutions', []):
                    self.assertIn(swap['original_item_id'], row['items']['situational'])
                    self.assertIn(swap['alternative_item_id'], row['items']['situational'])
        app.complete_builds = None
        assets.cached_rune_labels.assert_called_once()
        fallback = app.preparation_editorial_catalog()['editorial']
        self.assertEqual([row['id'] for row in fallback['builds']], [row['id'] for row in aram_builds])
        self.assertEqual(fallback['item_names'], ARAM_ITEM_NAMES)
        self.assertEqual(fallback['item_details'], ARAM_ITEM_DETAILS)

    def test_flexible_catalog_requires_explicit_review_and_exact_build_context(self):
        package = {'patch': '26.22', 'package_sha256': 'fixture-sha', 'builds': [
            {'id': 'fixture', 'champion_id': 58, 'role': 'TOP', 'mode': 'RIFT',
             'items': {'core': [200], 'boots': [100], 'complement': [201], 'starter': [202]}},
        ], 'item_details': {100: {'boots': True}, **{i: {'boots': False} for i in range(200, 206)}}}
        candidate = {'item_id': 203, 'situation': 'Situação de teste', 'condition': 'Condição',
                     'rationale': 'Justificativa', 'source': {'name': 'Fonte local de teste', 'ref': 'fixture'},
                     'review': {'status': 'approved', 'revision': 'r1'}, 'incompatible_item_ids': [204]}
        row = {'build_id': 'fixture', 'champion_id': 58, 'role': 'TOP', 'mode': 'RIFT',
               'essential_item_ids': [200], 'complements': [candidate]}
        document = {'schema': 1, 'patch': '26.22', 'package_sha256': 'fixture-sha', 'builds': [row]}
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            path = directory / 'flexible-builds.json'
            self.assertEqual(load_flexible_builds(directory, package), {})
            path.write_text(json.dumps(document), encoding='utf-8')
            self.assertEqual(load_flexible_builds(directory, package), {'fixture': [candidate]})
            for change in ({'schema': True}, {'patch': '26.21'}, {'package_sha256': 'outro'}, {'builds': [row, row]}):
                with self.subTest(change=change):
                    path.write_text(json.dumps({**document, **change}), encoding='utf-8')
                    self.assertEqual(load_flexible_builds(directory, package), {})
            for change in ({'champion_id': 24}, {'role': 'MID'}, {'mode': 'ARAM'}, {'essential_item_ids': [201]},
                           {'complements': [{**candidate, 'review': {'status': 'pending', 'revision': 'r1'}}]},
                           {'complements': [{**candidate, 'item_id': 100}]},
                           {'complements': [{**candidate, 'item_id': 201}]},
                           {'complements': [{**candidate, 'item_id': 999}]},
                           {'complements': [{**candidate, 'source': {}}]},
                           {'complements': [{**candidate, 'incompatible_item_ids': [200]}]}):
                with self.subTest(change=change):
                    path.write_text(json.dumps({**document, 'builds': [{**row, **change}]}), encoding='utf-8')
                    self.assertEqual(load_flexible_builds(directory, package), {})

    def test_flexible_plan_review_rejects_divergent_base_and_unusable_pairs(self):
        folder = self.path.parent / 'build-patches'
        document = json.loads((folder / 'flexible-builds.json').read_bytes())
        rows = {row['build_id']: row for row in document['builds']}
        camille = rows['camille_top_principal']
        jinx = rows['jinx_critico']
        leona = rows['leona_support_principal']
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'flexible-builds.json'

            def load(row):
                path.write_text(json.dumps({**document, 'builds': [row]}), encoding='utf-8')
                return load_flexible_builds(temporary, self.package)

            self.assertIn(camille['build_id'], load(camille))
            self.assertIn(leona['build_id'], load(leona))
            for row, changes in (
                (camille, {'base_items': {**camille['plan_review']['base_items'], 'boots': [3111]}}),
                (camille, {'approved_pairs': [{'item_ids': [3026, 3026], 'condition': 'Teste'}]}),
                (camille, {'approved_pairs': [{'item_ids': [3026, 9999], 'condition': 'Teste'}]}),
                (jinx, {'approved_pairs': [{'item_ids': [3033, 3036], 'condition': 'Teste'}]}),
                (leona, {'reserved_slots': 0}),
                (leona, {'approved_pairs': [{'item_ids': [2504, 2524], 'condition': 'Teste'}]}),
            ):
                with self.subTest(changes=changes):
                    self.assertEqual(load({**row, 'plan_review': {**row['plan_review'], **changes}}), {})
            self.assertEqual(load({**camille, 'build_id': 'gnar_top_v06_1'}), {})
            self.assertEqual(load({**camille, 'complements': camille['complements'][:1]}), {})
            path.write_text(json.dumps({**document, 'builds': [camille], 'patch': '26.21'}), encoding='utf-8')
            self.assertEqual(load_flexible_builds(temporary, self.package), {})
            path.write_text(json.dumps({**document, 'builds': [camille], 'package_sha256': 'outro'}), encoding='utf-8')
            self.assertEqual(load_flexible_builds(temporary, self.package), {})

    def test_purchase_comparisons_require_exact_base_and_fit_the_mission_slot(self):
        folder = self.path.parent / 'build-patches'
        reviews = load_flexible_builds(folder, self.package)
        document = json.loads((folder / 'purchase-comparisons.json').read_bytes())
        key = 'leona_support_principal'
        row = document['builds'][key]
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'purchase-comparisons.json'

            def load(data):
                path.write_text(json.dumps(data), encoding='utf-8')
                return load_purchase_comparisons(temporary, self.package, reviews)

            self.assertEqual(load(document), {key: row})
            self.assertEqual(load({**document, 'patch': '26.21'}), {})
            self.assertEqual(load({**document, 'package_sha256': 'outro'}), {})
            self.assertEqual(load({**document, 'builds': {'leona_support_alt': row}}), {})
            with_mission = {**row, 'support_item_id': 3869}
            self.assertEqual(load({**document, 'builds': {key: with_mission}}), {key: with_mission})
            for invalid in (
                {'base_item_ids': [3111, 3190, 3109, 3075]},
                {'replacements': [{**row['replacements'][0], 'replaces': 3075}]},
                {'combinations': [{'replacements': [2504], 'addition': 2504}]},
                {'combinations': [{'replacements': [3111], 'addition': 3065}]},
                {'support_item_id': 3865},
                {'support_item_id': 2504},
                {'support_item_id': '3869'},
            ):
                with self.subTest(invalid=invalid):
                    self.assertEqual(load({**document, 'builds': {key: {**row, **invalid}}}), {})

    def test_build_references_resolve_in_the_active_local_package(self):
        catalog = load_draft_plan_catalog(self.path, self.champions, self.package)
        self.assertEqual(catalog['schema'], 1)
        self.assertEqual([row['scene'] for row in catalog['plans'] if row.get('candidateScope') == 'demo'], ['matchup-poppy'])
        plans = {(row['ownId'], row['opponentId'], row['role'], row['mode'], row['patch']): row['buildOptions']
                 for row in catalog['plans']}
        self.assertEqual(set(plans), {(58, 24, 'TOP', 'RIFT', '26.22'), (78, 164, 'TOP', 'RIFT', '26.22'),
                                     (19, 20, 'JUNGLE', 'RIFT', '26.22')})
        rows = {row['id']: row for row in plans[(58, 24, 'TOP', 'RIFT', '26.22')]}
        self.assertEqual(rows['renekton_top_principal']['keystone'], 8010)
        self.assertEqual(rows['renekton_top_alt']['keystone'], 8005)
        self.assertEqual(rows['renekton_top_v052_3']['keystone'], 8005)
        self.assertEqual(rows['renekton_top_principal']['core'], ['Eclipse', 'Cutelo Negro'])
        poppy = {row['id']: row for row in plans[(78, 164, 'TOP', 'RIFT', '26.22')]}
        self.assertEqual(set(poppy), {'poppy_top_v09_1', 'poppy_top_v09_3'})
        self.assertEqual(poppy['poppy_top_v09_1']['keystone'], 8437)
        self.assertEqual(poppy['poppy_top_v09_3']['keystone'], 8437)
        self.assertNotEqual(poppy['poppy_top_v09_1']['core'], poppy['poppy_top_v09_3']['core'])
        warwick = {row['id']: row for row in plans[(19, 20, 'JUNGLE', 'RIFT', '26.22')]}
        self.assertEqual(set(warwick), {'warwick_jungle_v06_1', 'warwick_jungle_v06_2'})
        self.assertEqual(warwick['warwick_jungle_v06_1']['keystone'], 8008)
        self.assertEqual(warwick['warwick_jungle_v06_2']['keystone'], 8005)
        for options in plans.values():
            for row in options:
                self.assertNotIn('win_rate', row)
                self.assertNotIn('sample_games', row)
        for package in (None, {**self.package, 'patch': '26.21'}):
            unavailable = load_draft_plan_catalog(self.path, self.champions, package)
            self.assertEqual([row['buildOptions'] for row in unavailable['plans']], [[], [], []])

    def test_rejects_bad_catalogs_and_quarantines_bad_rows(self):
        original = json.loads(self.path.read_text(encoding='utf-8'))
        self.assertIsNone(load_draft_plan_catalog(self.path.with_name('missing.json'), self.champions, self.package))
        for data in (b'{', json.dumps({**original, 'schema': 2}).encode(),
                     json.dumps({**original, 'scope': 'live'}).encode()):
            with patch.object(Path, 'open', mock_open(read_data=data)):
                self.assertIsNone(load_draft_plan_catalog(self.path, self.champions, self.package))
        for changes in ({'ownId': 999999}, {'ownName': 'Outro campeão'}, {'role': 'MID', 'mode': 'invalid'},
                        {'sources': [['Fonte', 'javascript:alert(1)']]}, {'confidenceLevel': 'unknown'},
                        {'editorialStatus': 'pending_review'}, {'patch': 'invalid'}, {'buildIds': [False]}):
            with self.subTest(changes=changes):
                rows = [{**original['plans'][0], **changes}, *original['plans'][1:]]
                data = json.dumps({**original, 'plans': rows}).encode()
                with patch.object(Path, 'open', mock_open(read_data=data)):
                    loaded = load_draft_plan_catalog(self.path, self.champions, self.package)
                self.assertEqual([row['scene'] for row in loaded['plans']], ['matchup-poppy', 'matchup-warwick'])

    def test_drops_ambiguous_keys_and_checks_build_ownership(self):
        original = json.loads(self.path.read_text(encoding='utf-8'))
        renekton, poppy, warwick = original['plans']
        rows = [renekton, {**renekton, 'scene': 'matchup-duplicate'},
                {**poppy, 'buildIds': ['renekton_top_principal', 'missing', 'poppy_top_v09_3']}, warwick]
        data = json.dumps({**original, 'plans': rows}).encode()
        with patch.object(Path, 'open', mock_open(read_data=data)):
            loaded = load_draft_plan_catalog(self.path, self.champions, self.package)
        self.assertEqual([row['scene'] for row in loaded['plans']], ['matchup-poppy', 'matchup-warwick'])
        self.assertEqual([row['id'] for row in loaded['plans'][0]['buildOptions']], ['poppy_top_v09_3'])

    def test_state_serves_draft_options_only_in_demo(self):
        app = Mock(lock=nullcontext(), settings={'mode': 'demo', 'paused': False,
                   'performance_auto': False, 'performance_mode': 'normal'},
                   connection='waiting', last_good_at=None, offline_builds=None,
                   draft_plan_catalog={'schema': 1})
        app.stop_event.is_set.return_value = False
        app.queue_status.status.return_value = {'available': False, 'fresh': False}
        app.performance_metrics.snapshot.return_value = {}
        self.assertEqual(CoachApp.state(app)['draft_plan_catalog'], {'schema': 1})
        app.settings['mode'] = 'live'
        self.assertNotIn('draft_plan_catalog', CoachApp.state(app))
        app.settings['mode'] = 'demo'
        app.stop_event.is_set.return_value = True
        self.assertNotIn('draft_plan_catalog', CoachApp.state(app))

    def test_candidate_pilot_requires_review_and_valid_sources_and_real_allowlist_stays_closed(self):
        original = json.loads(self.path.read_text(encoding='utf-8'))
        renekton, poppy, warwick = original['plans']
        for changes in ({'candidateScope': 'live'}, {'editorialStatus': 'pending_review'}, {'sources': []}):
            with self.subTest(changes=changes):
                data = json.dumps({**original, 'plans': [renekton, {**poppy, **changes}, warwick]}).encode()
                with patch.object(Path, 'open', mock_open(read_data=data)):
                    loaded = load_draft_plan_catalog(self.path, self.champions, self.package)
                self.assertFalse(any(row.get('candidateScope') for row in loaded['plans']))
        self.assertFalse(COUNTER_AUTHORIZED_SOURCES)
        sample = {'champion_id': 78, 'opponent_id': 164, 'role': 'TOP', 'mode': 'RIFT',
                  'patch': '16.22.1', 'source': 'Fixture', 'result': 'favorable'}
        result = draft_status({'patch': None, 'source_trend_version': None, 'matchups': [sample]},
                              [164], '16.22.1', COUNTER_AUTHORIZED_SOURCES)
        self.assertEqual(result['counters'], [])


class DraftTests(unittest.TestCase):
    def setUp(self):
        self.client = LeagueClient()

    def test_confirmed_only_and_no_identities(self):
        draft = self.client.draft_state(session())
        self.assertEqual([s['champion_id'] for s in draft['allies']], [1, 2, 0, 0, 0])
        self.assertEqual([s['champion_id'] for s in draft['enemies']], [3, 0, 0, 0, 0])
        self.assertTrue(draft['allies'][0]['self'])
        self.assertNotIn('PRIVATE', repr(draft))

    def test_draft_roles_for_allies_and_revealed_enemies_when_assigned(self):
        data = session()
        data['myTeam'][0]['assignedPosition'] = 'NONE'
        data['myTeam'][1]['assignedPosition'] = 'middle'
        data['theirTeam'][0]['assignedPosition'] = 'top'
        data['theirTeam'][1]['assignedPosition'] = 'support'
        draft = self.client.draft_state(data)
        self.assertNotIn('role', draft['allies'][0])
        self.assertEqual(draft['allies'][1]['role'], 'MID')
        self.assertEqual(draft['enemies'][0]['role'], 'TOP')
        self.assertNotIn('role', draft['enemies'][1])
        data['actions'][0][0]['completed'] = False
        ally = self.client.draft_state(data)['allies'][1]
        self.assertEqual(ally['champion_id'], 0)
        self.assertEqual(ally['role'], 'MID')

    def test_inconsistent_and_missing_data_fail_closed(self):
        for change in (lambda s: s.update(localPlayerCellId=None),
                       lambda s: s['theirTeam'].append({'cellId': 0}),
                       lambda s: s.update(isSpectating=True)):
            data = session(); change(data)
            self.assertIsNone(self.client.draft_state(data))
        data = session(); data['actions'][0][1]['championId'] = 99
        self.assertEqual(self.client.draft_state(data)['enemies'][0]['champion_id'], 0)

    def test_phase_queries_and_blind_queue(self):
        calls = []
        current = {'phase': 'ChampSelect', 'queue': 420}
        def request(method, path):
            calls.append(path)
            if path.endswith('gameflow-phase'): return current['phase']
            if path.endswith('/lobby'): return {'gameConfig': {'queueId': current['queue']}}
            if path.endswith('/search'): return {'queueId': current['queue']}
            if path.endswith('/session') and 'gameflow' in path: return {'gameData': {'queue': {'id': current['queue']}}}
            if 'champ-select' in path: return copy.deepcopy(session())
        with patch.object(self.client, '_request', side_effect=request):
            self.assertEqual(self.client.queue_state()['draft']['enemies'][0]['champion_id'], 3)
            current['queue'] = 430
            self.assertEqual(self.client.queue_state()['draft']['enemies'][0]['champion_id'], 0)
            calls.clear(); current['phase'] = 'InProgress'
            self.assertNotIn('draft', self.client.queue_state())
            self.assertFalse(any('champ-select' in p for p in calls))

    def test_worker_clears_on_disconnect_and_slows_in_game(self):
        now = [100.0]
        class Client:
            def queue_state(inner): return inner.value
        c = Client()
        def value(phase):
            return {'available': True, 'phase': phase, 'queue_id': None, 'queue_type': 'unknown',
                    'ranked_confirmed': False, 'search_state': 'found', 'draft': self.client.draft_state(session())}
        c.value = value('ChampSelect')
        worker = QueueStatus(c, clock=lambda: now[0]); self.addCleanup(worker.close)
        worker.step(); self.assertEqual(worker.status()['draft']['enemies'][0]['champion_id'], 3)
        now[0] += 2; c.value = None; worker.step(); self.assertFalse(worker.status()['available'])
        now[0] += 2; c.value = value('InProgress'); worker.step(); self.assertNotIn('draft', worker.status())
        now[0] += 2; self.assertFalse(worker.step())
        now[0] += 2; self.assertTrue(worker.step())

    def test_version_is_read_only_in_draft_and_cached(self):
        from unittest.mock import patch
        now = [100.0]; phase = ['ChampSelect']; calls = []
        def request(method, path):
            calls.append(path)
            if path.endswith('gameflow-phase'): return phase[0]
            if path.endswith('game-version'): return '16.22.123.456'
            if 'champ-select' in path: return session()
            if path.endswith('/lobby'): return {'gameConfig': {'queueId': 420}}
            if path.endswith('/search'): return {'queueId': 420}
            if 'gameflow' in path: return {'gameData': {'queue': {'id': 420}}}
        with patch.object(self.client, '_request', side_effect=request), patch('league_client.time.monotonic', side_effect=lambda: now[0]):
            self.assertEqual(self.client.queue_state()['game_version'], '16.22.123.456')
            self.client.queue_state()
            self.assertEqual(sum(p.endswith('game-version') for p in calls), 1)
            now[0] += 61; self.client.queue_state()
            self.assertEqual(sum(p.endswith('game-version') for p in calls), 2)
            phase[0] = 'InProgress'; self.assertNotIn('game_version', self.client.queue_state())
            phase[0] = 'ChampSelect'; self.client.queue_state()
            self.assertEqual(sum(p.endswith('game-version') for p in calls), 3)


if __name__ == '__main__': unittest.main()
