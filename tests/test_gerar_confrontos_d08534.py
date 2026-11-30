"""Synthetic-only generation and future authorized import, with isolated storage."""
from collections import Counter
import copy
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from build_packages import load_package
import matchup_stats
from server import CoachApp
from situational_guidance import load_champion_cards
from tests.test_matchup_stats_d083 import REGISTRY, TODAY, row
from tools.gerar_confrontos_patch import DATA, PRIMARY_ROLES, SECONDARY_ROLES, generate_demo, import_real, sampling_band, write_demo


class GeneratedMatchupsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.package = load_package(DATA / 'build-patches', include_item_names=True)
        cls.demo = generate_demo(cls.package)
        cls.cards = load_champion_cards(DATA / 'build-patches', cls.package)

    def test_deterministic_catalog_coverage_and_explicit_simulation(self):
        self.assertEqual(self.demo, generate_demo(self.package))
        rows = self.demo['records']
        self.assertEqual(len(rows), 4080)
        self.assertEqual(len({r['champion_id'] for r in rows}), 173)
        cuts = {(r['champion_id'], r['role']) for r in rows}
        self.assertEqual(len(cuts), 272)
        self.assertEqual(set(Counter((r['champion_id'], r['role']) for r in rows).values()), {15})
        for champion, role in cuts:
            cut = [r for r in rows if r['champion_id'] == champion and r['role'] == role]
            self.assertEqual(len({r['games'] for r in cut}), 15)
            self.assertTrue(all(r['games'] % 10 != 0 for r in cut))
            self.assertEqual(len({(r['opponent_id'], r['team_relation']) for r in cut}), 15)
            rates = [100 * r['wins'] / r['games'] for r in cut if r['team_relation'] == 'opponent']
            self.assertEqual(sum(rate < 50 for rate in rates), 5)
            self.assertEqual(sum(rate > 50 for rate in rates), 5)
        for entry in rows:
            self.assertTrue(matchup_stats.valid_context(entry))
            self.assertEqual(entry['source_id'], 'synthetic-demo')
            self.assertTrue(entry['synthetic'])
            self.assertTrue(100 <= entry['games'] <= 35000)
            self.assertNotIn('authorization', entry)
            self.assertNotIn('valid_until', entry)
        with self.assertRaises(ValueError):
            generate_demo(self.package, '26.21')

    def test_role_pools_and_explicit_synthetic_volume_bands(self):
        rows = self.demo['records']
        for entry in rows:
            if entry['comparison_type'] == 'lane':
                role = entry['role']
                self.assertIn(entry['opponent_id'], PRIMARY_ROLES[role] + SECONDARY_ROLES[role])
                low, high = min(sampling_band(entry['champion_id'], role), sampling_band(entry['opponent_id'], role))
                self.assertTrue(low <= entry['games'] <= high)
        jhin = [r for r in rows if r['champion_id'] == 202 and r['role'] == 'ADC']
        lanes = [r for r in jhin if r['comparison_type'] == 'lane']
        self.assertEqual(sum(r['opponent_id'] in PRIMARY_ROLES['ADC'] for r in lanes), 9)
        self.assertEqual(sum(r['opponent_id'] in SECONDARY_ROLES['ADC'] for r in lanes), 1)
        self.assertNotIn(55, [r['opponent_id'] for r in rows if r['comparison_type'] == 'lane' and r['role'] == 'ADC'])
        self.assertNotIn(103, [r['opponent_id'] for r in rows if r['comparison_type'] == 'lane' and r['role'] == 'TOP'])
        self.assertTrue(all(12300 <= r['games'] <= 24700 for r in jhin if r['team_relation'] == 'ally'))
        camille = [r for r in rows if r['champion_id'] == 164 and r['role'] == 'TOP' and r['comparison_type'] == 'lane']
        self.assertTrue({122, 114, 24, 106} <= {r['opponent_id'] for r in camille})
        self.assertTrue(all(18200 <= r['games'] <= 34800 for r in camille))

    def test_demo_write_is_idempotent_and_does_not_replace_real_files(self):
        with tempfile.TemporaryDirectory() as root:
            target = Path(root) / 'demo.json'
            self.assertTrue(write_demo(target, self.demo))
            before = target.read_bytes(), target.stat().st_mtime_ns
            self.assertFalse(write_demo(target, self.demo))
            self.assertEqual((target.read_bytes(), target.stat().st_mtime_ns), before)
            for forbidden in ['matchup-stats.json', 'MATCHUP-SOURCES.JSON', 'matchup-stats/demo.json']:
                with self.assertRaises(ValueError):
                    write_demo(Path(root) / forbidden, self.demo)
            unrelated = Path(root) / 'existing.json'
            unrelated.write_text('{}', encoding='utf-8')
            with self.assertRaises(ValueError):
                write_demo(unrelated, self.demo)
            self.assertEqual(unrelated.read_text(), '{}')

    def test_backend_normal_card_fallback_identifies_generated_data_without_real_import(self):
        with tempfile.TemporaryDirectory() as root:
            write_demo(Path(root) / 'demo-matchups-26.22.json', self.demo)
            with patch.object(matchup_stats, 'DATA', Path(root)):
                matchup_stats._demo_card_rows.cache_clear()
                try:
                    statistics = Mock()
                    statistics.champion_card_lanes.return_value = []
                    statistics.champion_card_duos.return_value = []
                    app = SimpleNamespace(champion_cards=self.cards, champion_assets=Mock(),
                                          settings={'mode': 'demo'}, matchups=SimpleNamespace(statistics=statistics))
                    for champion, role in [(202, 'ADC'), (64, 'JUNGLE'), (103, 'MID'), (89, 'SUPPORT')]:
                        card = CoachApp.preparation_champion_card(app, champion)['card']
                        self.assertEqual(card['stats_scope'], 'demo')
                        groups = card['stats'][role]
                        self.assertEqual(len(groups['mesma_rota']), 10)
                        self.assertEqual(len(groups['duplas_mesma_rota']), 5)
                        for entry in groups['mesma_rota'] + groups['duplas_mesma_rota']:
                            self.assertEqual(entry['kind'], 'statistical-demo')
                            self.assertFalse(entry['evidence']['source']['authorized'])
                    statistics.champion_card_lanes.assert_not_called()
                    statistics.champion_card_duos.assert_not_called()
                    app.settings['mode'] = 'live'
                    for champion, role in [(202, 'ADC'), (64, 'JUNGLE'), (238, 'MID'), (89, 'SUPPORT')]:
                        card = CoachApp.preparation_champion_card(app, champion)['card']
                        self.assertEqual(card['stats_scope'], 'real')
                        self.assertEqual(len(card['stats'][role]['mesma_rota']), 10)
                        self.assertEqual(len(card['stats'][role]['duplas_mesma_rota']), 5)
                        for entry in card['stats'][role]['mesma_rota'] + card['stats'][role]['duplas_mesma_rota']:
                            self.assertEqual(entry['kind'], 'statistical-local-generated')
                            self.assertEqual(entry['evidence']['source']['catalog'], 'bundled-generated')
                            self.assertFalse(entry['evidence']['source']['authorized'])
                    measured = {'kind': 'statistical', 'opponentId': 51}
                    statistics.champion_card_lanes.return_value = [measured]
                    groups = CoachApp.preparation_champion_card(app, 202)['card']['stats']['ADC']
                    self.assertEqual(groups['mesma_rota'], [measured])
                    self.assertEqual(groups['duplas_mesma_rota'], [], 'Não misturar uma amostra real com duplas geradas')
                    self.assertFalse((Path(root) / 'matchup-stats.json').exists())
                    self.assertFalse(matchup_stats.demo_card_stats(202, 'ADC', '26.21')['mesma_rota'])
                finally:
                    matchup_stats._demo_card_rows.cache_clear()

    def test_real_import_dry_run_atomic_apply_reapply_and_revision(self):
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            source, target = root / 'input.json', root / 'matchup-stats.json'
            registry = root / 'matchup-sources.json'
            registry.write_text(json.dumps({'schema': 1, 'sources': REGISTRY}), encoding='utf-8')
            registry_before = registry.read_bytes()
            records = [row(64, 19, role='JUNGLE', opponent_role='JUNGLE'),
                       row(202, 89, role='ADC', opponent_role='SUPPORT', comparison_type='bot_duo',
                           team_relation='ally', data_date='2026-11-07')]
            def run(records, revision=1, apply=False):
                source.write_text(json.dumps({'schema': 1, 'records': records}), encoding='utf-8')
                return import_real(source, root, batch='proof', revision=revision, apply=apply, today=TODAY)
            self.assertEqual(run(records)['accepted'], 2)
            self.assertFalse(target.exists())
            self.assertTrue(run(records, apply=True)['applied'])
            before = target.read_bytes(), target.stat().st_mtime_ns
            self.assertTrue(run(list(reversed(records)), apply=True)['unchanged'])
            self.assertEqual((target.read_bytes(), target.stat().st_mtime_ns), before)
            modified = copy.deepcopy(records)
            modified[0]['wins'] += 1
            with self.assertRaises(ValueError):
                run(modified, apply=True)
            self.assertTrue(run(modified, revision=2, apply=True)['applied'])
            with self.assertRaises(ValueError):
                run(records, revision=1, apply=True)
            self.assertEqual(registry.read_bytes(), registry_before)

    def test_demo_loader_fails_closed_on_bad_scope_patch_and_rows(self):
        with tempfile.TemporaryDirectory() as root:
            target = Path(root) / 'demo-matchups-26.22.json'
            with patch.object(matchup_stats, 'DATA', Path(root)):
                try:
                    for changes in [{'scope': 'real'}, {'patch': '26.21'}, {'synthetic': False}, {'schema': 2}]:
                        target.write_text(json.dumps({**self.demo, **changes}), encoding='utf-8')
                        matchup_stats._demo_card_rows.cache_clear()
                        self.assertEqual(matchup_stats.demo_card_stats(202, 'ADC', '26.22')['mesma_rota'], [])
                    bad = copy.deepcopy(self.demo['records'][0])
                    bad['team_relation'] = 'ally'
                    target.write_text(json.dumps({**self.demo, 'records': [bad]}), encoding='utf-8')
                    matchup_stats._demo_card_rows.cache_clear()
                    self.assertEqual(matchup_stats._demo_card_rows('26.22'), ())
                finally:
                    matchup_stats._demo_card_rows.cache_clear()

    def test_real_import_rejects_synthetic_unregistered_or_mixed_without_writes(self):
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            source, target = root / 'input.json', root / 'matchup-stats.json'
            registry = root / 'matchup-sources.json'
            for records, sources in [([self.demo['records'][0]], REGISTRY), ([row(64, 19)], {}),
                                     ([row(64, 19), row(19, 64, source_id='blocked')], REGISTRY)]:
                registry.write_text(json.dumps({'schema': 1, 'sources': sources}), encoding='utf-8')
                source.write_text(json.dumps({'schema': 1, 'records': records}), encoding='utf-8')
                report = import_real(source, root, batch='proof', revision=1, apply=True, today=TODAY)
                self.assertGreater(report['rejected'], 0)
                self.assertFalse(report['applied'])
                self.assertFalse(target.exists())


if __name__ == '__main__':
    unittest.main()
