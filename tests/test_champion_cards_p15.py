import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from build_packages import load_package
from champion_assets import ChampionAssets, ChampionAssetsError
from matchup_stats import MatchupStats, import_batch
from server import CoachApp, Handler
from situational_guidance import load_champion_cards
from tests.test_item_assets import png
from tests.test_matchup_stats_d083 import CHAMPIONS, EMPTY, REGISTRY, TODAY, options, row
from tools.activate_p15 import (
    DATA, DELTA, PURCHASE, encoded, integrate_coverage, integrate_purchase_orders, project,
    project_active, project_coverage, read,
)


class ChampionCardsP15Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.package = load_package(DATA, include_item_names=True)
        cls.data = load_champion_cards(DATA, cls.package)

    def test_projection_matches_every_active_variant(self):
        self.assertEqual(json.loads(json.dumps(project_active())), self.data)
        self.assertEqual(len(self.data['champions']), 173)
        self.assertEqual(sum(len(card['variants']) for card in self.data['champions'].values()), 820)
        self.assertEqual(self.data['counts'], {'roles': 272, 'additions': 45, 'addition_variants': 24, 'pairs': 16,
            'swaps': 2, 'six_items': 253, 'orders': 256, 'skills': 865, 'skins': 2142, 'missions': 144})
        for field, expected in [('boots', 0), ('boots_3172', 15), ('support', 0)]:
            self.assertEqual(len(self.data['pending'][field]), expected)
        self.assertEqual(load_champion_cards(DATA, {**self.package, 'patch': '26.23'}), {})
        self.assertEqual(load_champion_cards(DATA, {**self.package, 'package_sha256': 'different'}), {})

    def test_variant_scopes_and_slots(self):
        leona = self.data['champions']['89']['variants']
        self.assertEqual(leona['leona_support_principal']['initial'], [3047, 3190, 3109, 3075, 2504, 3869])
        self.assertEqual(leona['leona_support_alt']['initial'], [3047, 3190, 3109, 3075, 2504, 3869])
        self.assertEqual(leona['leona_support_v052_3']['initial'], [3047, 3190, 3109, 2524, 2504, 3876])
        self.assertTrue(all(v['order']['scope'] == 'funcao' for v in leona.values()))
        jinx = self.data['champions']['222']['variants']
        self.assertEqual(jinx['jinx_critico']['order']['scope'], 'variante')
        self.assertEqual(sum('order' in v for v in jinx.values()), 3)
        entries = {key: entry for card in self.data['champions'].values() for key, entry in card['variants'].items()}
        self.assertTrue(all(row['base'][0] for row in entries.values()))
        self.assertTrue(all(entries[key]['base'][0] == 3172 and entries[key]['role'] == 'MID'
                            for key in self.data['pending']['boots_3172']))

    def test_delta_reapplication_and_wrong_role_rejection(self):
        baseline = project()
        prior = baseline['champions'][89]['variants']['leona_support_principal'].copy()
        delta = read(DELTA)
        once = encoded(integrate_coverage(baseline, delta))
        self.assertEqual(once, encoded(project_coverage()))
        combined = self.data['champions']['89']['variants']['leona_support_principal']
        self.assertEqual(prior, {key: value for key, value in combined.items() if key != 'purchase'})
        self.assertEqual(self.data['p15_1'], {'counts': {'combinations': 417, 'missions': 138, 'orders': 233, 'boots': 55},
                                            'variants': 281, 'profiles': 82})
        bad = delta['registros'][0]
        bad['role'] = 'TOP'
        with self.assertRaisesRegex(AssertionError, bad['build_id']):
            integrate_coverage(project(), delta)

    def test_purchase_order_coverage_and_exact_slots(self):
        self.assertEqual(encoded(project_active()), (DATA / 'champion-cards-p15.json').read_bytes())
        self.assertEqual(self.data['p15_2']['issues'], [])
        self.assertEqual(self.data['p15_2']['counts'], {'variants': 820, 'opening': 819, 'base': 735,
                         'preferred': 198, 'six': 230, 'deviations': 482})
        leona = self.data['champions']['89']['variants']['leona_support_principal']['purchase']
        self.assertEqual(leona['opening']['ids'], [3865, 2003])
        self.assertEqual(leona['mission']['ids'], [3865, 3866, 3867, 3869])
        replaced = next(row for row in leona['deviations'] if row['slots'] == [3111, 3190, 3109, 2504, 2524, 3869])
        self.assertEqual(replaced['sequences'][0]['ids'], [3190, 3109, 2504, 2524])
        self.assertEqual(replaced['sequences'][0]['boot'], 3111)
        jinx = self.data['champions']['222']['variants']['jinx_critico']['purchase']
        self.assertEqual([row['id'] for row in jinx['routes']['primeiro-2523']['components']], [1037, 1036, 6670])
        self.assertEqual(self.data['champions']['14']['variants']['sion_top_v06_2']['purchase']['routes'], {})

    def test_purchase_order_rejects_bad_link_without_discarding_other_variants(self):
        batch = read(PURCHASE)
        leona = next(row for row in batch['registros'] if row['build_id'] == 'leona_support_principal')
        jinx = next(row for row in batch['registros'] if row['build_id'] == 'jinx_critico')
        leona['desvios_revisados'][0]['slots_previstos_ids'][-1] = 3877
        jinx['role'] = 'MID'
        combined = integrate_purchase_orders(project_coverage(), batch)
        self.assertEqual({row['id']: row['reason'] for row in combined['p15_2']['issues']}, {
            leona['build_id']: 'combinacao_incompativel', jinx['build_id']: 'variante_incompativel'})
        self.assertIn('purchase', combined['champions'][89]['variants'][leona['build_id']])
        self.assertNotIn('purchase', combined['champions'][222]['variants'][jinx['build_id']])

    def test_authorized_statistics_stay_in_the_exact_bucket(self):
        source, _ = import_batch(EMPTY, [row(89, 180, role='SUPPORT', opponent_role='SUPPORT'),
            row(89, 179, role='SUPPORT', opponent_role='ANY', comparison_type='match', data_date='2026-11-07'),
            row(89, 178, role='SUPPORT', opponent_role='SUPPORT', source_id='blocked')], **options())
        stats = MatchupStats(source, CHAMPIONS, REGISTRY, TODAY)
        app = SimpleNamespace(champion_cards=self.data, champion_assets=Mock(), matchups=SimpleNamespace(statistics=stats))
        card = CoachApp.preparation_champion_card(app, 89)['card']
        buckets = card['stats']['SUPPORT']
        self.assertEqual([entry['opponentId'] for entry in buckets['mesma_rota']], [180])
        self.assertEqual(buckets['mesma_rota'][0]['evidence']['rate'], 60)
        self.assertEqual(buckets['mesma_rota'][0]['evidence']['games'], 200)
        self.assertFalse(buckets['adversarios_outras_funcoes'])
        self.assertFalse(buckets['duplas_mesma_rota'])

    def test_jhin_and_leesin_cards_keep_allied_and_enemy_statistics_separate(self):
        # Proof data only: existing importer and authorization validator, no production writes.
        records = [
            row(202, 51, role='ADC', opponent_role='ADC', wins=93, tier='emerald_plus'),
            row(64, 19, role='JUNGLE', opponent_role='JUNGLE', wins=110, tier='emerald_plus'),
            row(202, 89, role='ADC', opponent_role='SUPPORT', wins=108, tier='emerald_plus',
                comparison_type='bot_duo', team_relation='ally', data_date='2026-11-07'),
            row(202, 111, role='ADC', opponent_role='SUPPORT', wins=112, tier='emerald_plus',
                comparison_type='bot_duo', team_relation='ally', data_date='2026-11-07'),
            row(64, 103, role='JUNGLE', opponent_role='MID', wins=114, tier='emerald_plus',
                comparison_type='ally_role', team_relation='ally', data_date='2026-11-07'),
        ]
        champions = CHAMPIONS | {202}
        package, report = import_batch(EMPTY, records, **options(champions=champions))
        self.assertEqual(report['accepted'], 5)
        app = SimpleNamespace(champion_cards=self.data, champion_assets=Mock(),
                              matchups=SimpleNamespace(statistics=MatchupStats(package, champions, REGISTRY, TODAY)))
        for champion, role, enemies, allies in [(202, 'ADC', [51], [89, 111]), (64, 'JUNGLE', [19], [103])]:
            card = CoachApp.preparation_champion_card(app, champion)['card']
            groups = card['stats'][role]
            self.assertEqual([entry['opponentId'] for entry in groups['mesma_rota']], enemies)
            self.assertEqual([entry['partnerId'] for entry in groups['duplas_mesma_rota']], allies)
            self.assertEqual([entry['opponentId'] for entry in groups['duplas_mesma_rota']], allies)
            for entry in groups['duplas_mesma_rota']:
                self.assertEqual(entry['context']['team_relation'], 'ally')
                self.assertEqual(entry['context']['tier'], 'emerald_plus')
                self.assertEqual(entry['evidence']['games'], 200)
                self.assertEqual(entry['evidence']['rate'], 100 * entry['evidence']['wins'] / 200)
                self.assertTrue(entry['evidence']['source']['authorized'])
            self.assertFalse(groups['adversarios_outras_funcoes'])
        jhin = CoachApp.preparation_champion_card(app, 202)['card']['stats']['ADC']
        self.assertEqual(jhin['mesma_rota'][0]['evidence']['rate'], 46.5)
        self.assertEqual(jhin['duplas_mesma_rota'][0]['evidence']['rate'], 54)

    def test_empty_real_catalog_uses_identified_local_card_fallback(self):
        app = SimpleNamespace(champion_cards=self.data, champion_assets=Mock(),
                              matchups=SimpleNamespace(statistics=MatchupStats(EMPTY, CHAMPIONS | {202}, {}, TODAY)))
        for champion, role in [(202, 'ADC'), (64, 'JUNGLE')]:
            groups = CoachApp.preparation_champion_card(app, champion)['card']['stats'][role]
            self.assertEqual(len(groups['mesma_rota']), 10)
            self.assertEqual(len(groups['duplas_mesma_rota']), 5)
            for entry in groups['mesma_rota'] + groups['duplas_mesma_rota']:
                self.assertEqual(entry['kind'], 'statistical-local-generated')
                self.assertTrue(entry['evidence']['source']['synthetic'])
                self.assertFalse(entry['evidence']['source']['authorized'])

    def test_handler_and_image_validation_without_network(self):
        with tempfile.TemporaryDirectory() as directory:
            fetch = Mock(return_value=png())
            assets = ChampionAssets(directory, fetcher=fetch)
            assets.configure_card_cache(self.data, self.package)
            handler = Handler.__new__(Handler)
            app = Mock(champion_cards=self.data, champion_assets=assets)
            handler.server = Mock(app=app, expected_host='127.0.0.1:7777', token='fixture')
            handler.headers = {'Host': '127.0.0.1:7777', 'X-Setup-Token': 'fixture'}
            handler._write = Mock()
            handler.path = '/api/preparation/catalog?view=champion-card&champion_id=89'
            handler.do_GET()
            app.preparation_champion_card.assert_called_once_with(89)
            handler.path = '/assets/game/champion-card/89/skill/W?v=16.22.1'
            handler.do_GET()
            self.assertEqual(handler._write.call_args.args[0], 404)
            fetch.assert_not_called()
            key = assets._card_routes['89/skill/W']
            self.assertTrue(assets._prepare_card_asset(key))
            handler.do_GET()
            self.assertEqual(handler._write.call_args.args, (200, png(), 'image/png'))
            self.assertIn('immutable', handler._write.call_args.kwargs['cache_control'])
            handler.do_GET()
            fetch.assert_called_once()
            handler.path = '/assets/game/champion-card/89/skin/99999/splash'
            handler.do_GET()
            self.assertEqual(handler._write.call_args.args[0], 404)
            fetch.assert_called_once()
            with self.assertRaises(ChampionAssetsError):
                assets.cached_card_image('/unlisted')
            handler.path = '/assets/game/champion-card/89/skin/1/splash'
            handler.do_GET()
            self.assertEqual(handler._write.call_args.args[0], 404)
            self.assertFalse(assets._prepare_card_asset(assets._card_routes['89/skin/1/splash']))
            handler.do_GET()
            self.assertEqual(handler._write.call_args.args[0], 404)  # A PNG cannot masquerade as splash JPEG.
            assets.close()
