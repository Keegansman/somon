import csv
from contextlib import nullcontext
from datetime import date
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
from urllib.parse import urlencode

from matchup_stats import (COMPARISON_FIELDS, CONTEXT, DATA, FIELDS, MatchupStats, apply_batch, demo_stats,
                           import_batch, load_stats, read_batch)
from server import CoachApp, Handler


TODAY = date(2026, 11, 9)
CHAMPIONS = set(range(1, 181))
EMPTY = {'schema': 1, 'batches': {}}
REGISTRY = {'fixture': {'name': 'Fonte de teste', 'url': 'https://example.invalid/fixture',
                       'permission': 'educational', 'authorization': 'fixture-only',
                       'revisions': ['r1'], 'valid_until': '2030-01-01'}}


def row(champion=1, opponent=180, **changes):
    return {'champion_id': champion, 'opponent_id': opponent, 'role': 'TOP', 'opponent_role': 'TOP',
            'mode': 'RIFT', 'queue': 420, 'patch': '26.22', 'region': 'BR1', 'tier': 'all',
            'wins': 120, 'games': 200, 'source_id': 'fixture', 'source_revision': 'r1',
            'valid_until': '2029-01-01', 'publication': 'educational', **changes}


def options(**changes):
    return {'batch': 'fixture', 'revision': 1, 'patch': '26.22',
            'champions': CHAMPIONS, 'registry': REGISTRY, 'today': TODAY, **changes}


def context(**changes):
    return {**{key: row()[key] for key in CONTEXT}, **changes}


class MatchupStatsTests(unittest.TestCase):
    def test_batch_120_validation_and_deduplication(self):
        valid = [row(i) for i in range(1, 121)]
        bad = [row(1), row(121, patch='26.21'), row(122, source_id='blocked'),
               row(123, wins=3, games=5), row(180), row(124, opponent_role='AUTO'),
               row(125, wins=300), row(126, source_revision='unknown'), row(127, valid_until='2020-01-01')]
        package, report = import_batch(EMPTY, valid + bad, **options())
        self.assertEqual(report['accepted'], 120)
        self.assertEqual(report['rejected'], len(bad))
        self.assertEqual(report['reasons'], {'duplicate': 1, 'incompatible_patch': 1, 'unauthorized_source': 2,
            'insufficient_sample': 1, 'invalid_direction_or_role': 2, 'invalid_record': 1, 'expired_record': 1})
        _, collision = import_batch(package, [row(3)], **options(batch='other'))
        self.assertEqual(collision['reasons'], {'duplicate': 1})
        with self.assertRaises(ValueError):
            import_batch(package, valid, **options())
        updated, report = import_batch(package, [row(2, wins=130)], **options(revision=2))
        self.assertEqual(report['accepted'], 1)
        result = MatchupStats(updated, CHAMPIONS, REGISTRY, TODAY).query(context(), TODAY)['rows']
        self.assertEqual([(r['champion_id'], r['evidence']['rate']) for r in result], [(2, 65)])

    def test_scale_5000_rows_and_exact_context(self):
        rows = [row(i % 100 + 1, 130 + i // 100, wins=110 + i % 70) for i in range(5000)]
        match_rows = [{**r, 'comparison_type':'match', 'opponent_role':'ANY', 'data_date':'2026-11-01'} for r in rows]
        package, report = import_batch(EMPTY, rows + match_rows, **options())
        self.assertEqual(report['accepted'], 10000)
        catalog = MatchupStats(package, CHAMPIONS, REGISTRY, TODAY)
        actual = catalog.query(context(opponent_id=155), TODAY)['rows']
        self.assertEqual(len(actual), 3)
        self.assertEqual(len({r['champion_id'] for r in actual}), 3)
        self.assertTrue(all(r['opponentId'] == 155 for r in actual))
        for changes in ({'patch':'26.21'}, {'region':'NA1'}, {'tier':'diamond'}, {'queue':440}, {'opponent_role':'MID'}):
            self.assertEqual(catalog.query(context(opponent_id=155, **changes), TODAY)['rows'], [])
        same_match = context(comparison_type='match', opponent_role='ANY', opponent_id=155)
        all_rows = catalog.query(same_match, TODAY, scope='all')
        self.assertEqual((all_rows['total'], len(all_rows['rows'])), (100, 30))
        self.assertEqual(len(catalog.query(same_match, TODAY, scope='all', page=4)['rows']), 10)
        favorites = [all_rows['rows'][2]['champion_id'], all_rows['rows'][0]['champion_id']]
        filtered = catalog.query(same_match, TODAY, scope='favorites', favorites=favorites)
        self.assertEqual([row['champion_id'] for row in filtered['rows']], list(reversed(favorites)))
        self.assertEqual(catalog.query(same_match, TODAY, scope='favorites')['rows'], [])
        matrix = {**same_match, 'opponent_id':0}
        first = catalog.query(matrix, TODAY, scope='matrix')
        boundary = catalog.query(matrix, TODAY, scope='matrix', page=4)
        last = catalog.query(matrix, TODAY, scope='matrix', page=167)
        self.assertEqual((first['total'], len(first['rows']), len(last['rows'])), (5000, 30, 20))
        self.assertEqual({row['opponentId'] for row in boundary['rows']}, {130, 131})
        self.assertEqual({row['opponentId'] for row in last['rows']}, {179})
        self.assertEqual(catalog.available_contexts(same_match, TODAY)['contexts'],
                         [{'queue':420, 'patch':'26.22', 'region':'BR1', 'tier':'all'}])
        self.assertEqual(catalog.available_contexts({**same_match, 'opponent_id':180}, TODAY)['contexts'], [])

    def test_modes_are_directional_off_meta_and_preserve_legacy_cross_role(self):
        lane = row(22)
        opposite = row(180, 22)
        legacy = row(22, opponent_role='JUNGLE')
        same_match = row(22, comparison_type='match', opponent_role='ANY', wins=130, data_date='2026-11-01')
        aggregated = {**same_match, 'role':'ANY', 'wins':125}
        invalid = [{**same_match, 'opponent_role':'TOP'}, {**same_match, 'comparison_type':'lane', 'opponent_role':'MID'},
                   {**same_match, 'data_date':'2026-11-10'}, {**lane, 'comparison_type':'lane'}]
        package, report = import_batch(EMPTY, [lane, opposite, legacy, same_match, aggregated, *invalid], **options())
        self.assertEqual(report['accepted'], 5)
        self.assertEqual(report['reasons'], {'invalid_direction_or_role':2, 'invalid_data_date':1, 'invalid_record':1})
        catalog = MatchupStats(package, CHAMPIONS, REGISTRY, TODAY)
        def result(**params):
            return catalog.query(context(**params), TODAY)['rows'][0]
        self.assertEqual(result()['context']['comparison_type'], 'lane')
        self.assertEqual(result()['champion_id'], 22)
        self.assertEqual(result(opponent_id=22)['champion_id'], 180)
        self.assertEqual(result(opponent_role='JUNGLE')['context']['comparison_type'], 'legacy')
        self.assertIsNone(result()['evidence']['source']['dataDate'])
        self.assertEqual(result(comparison_type='match', opponent_role='ANY')['evidence']['source']['dataDate'], '2026-11-01')
        self.assertEqual(result(comparison_type='match', opponent_role='ANY', role='ANY')['evidence']['rate'], 62.5)
        with self.assertRaises(ValueError):
            catalog.query(context(comparison_type='match'), TODAY)

    def test_ranking_conservative_and_reference_only_when_complete(self):
        rows = [row(1, wins=65, games=100), row(2, wins=625, games=1000), row(3, wins=19, games=20)]
        package, _ = import_batch(EMPTY, rows, **options())
        catalog = MatchupStats(package, CHAMPIONS, REGISTRY, TODAY)
        result = catalog.query(context(), TODAY)
        self.assertEqual(result['method'], 'wilson')
        self.assertEqual([r['champion_id'] for r in result['rows']], [2, 1])
        self.assertEqual(catalog.query(context(), date(2029, 1, 2))['rows'], [])
        rows = [row(1, wins=620, games=1000, reference_wins=600, reference_games=1000),
                row(2, wins=580, games=1000, reference_wins=490, reference_games=1000)]
        package, _ = import_batch(EMPTY, rows, **options())
        result = MatchupStats(package, CHAMPIONS, REGISTRY, TODAY).query(context(), TODAY)
        self.assertEqual(result['method'], 'wilson_delta')
        self.assertEqual([r['champion_id'] for r in result['rows']], [2, 1])
        self.assertAlmostEqual(result['rows'][0]['evidence']['comparison']['delta'], 9)
        self.assertEqual(result['rows'][0]['evidence']['comparison']['assessment'], 'above')
        self.assertEqual(result['rows'][1]['evidence']['comparison']['assessment'], 'inconclusive')
        package, _ = import_batch(EMPTY, [rows[0], row(3)], **options())
        mixed = MatchupStats(package, CHAMPIONS, REGISTRY, TODAY).query(context(), TODAY)
        self.assertEqual(mixed['method'], 'wilson')
        self.assertTrue(any(r['evidence']['comparison'] is None for r in mixed['rows']))

    def test_csv_json_dry_run_atomic_revision_and_empty_replacement(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            source, target = base / 'input.csv', base / 'package.json'
            with source.open('w', newline='', encoding='utf-8') as file:
                writer = csv.DictWriter(file, fieldnames=sorted(FIELDS))
                writer.writeheader()
                writer.writerow(row())
            rows = read_batch(source)
            self.assertEqual(rows, [row()])
            self.assertEqual(apply_batch(target, rows, **options())['accepted'], 1)
            self.assertFalse(target.exists())
            self.assertEqual(apply_batch(target, rows, True, **options())['accepted'], 1)
            saved = target.read_bytes()
            source = base / 'input.json'
            source.write_text(json.dumps({'schema': 1, 'records': [row(wins=20, games=25)]}), encoding='utf-8')
            report = apply_batch(target, read_batch(source), True, **options(revision=2))
            self.assertEqual(report['accepted'], 0)
            self.assertEqual(target.read_bytes(), saved)
            self.assertFalse(target.with_suffix('.lock').exists())
            source = base / 'typed.csv'
            typed = row(comparison_type='match', opponent_role='ANY', data_date='2026-11-01')
            with source.open('w', newline='', encoding='utf-8') as file:
                writer = csv.DictWriter(file, fieldnames=sorted(FIELDS | COMPARISON_FIELDS))
                writer.writeheader()
                writer.writerow(typed)
                writer.writerow(row())
            self.assertEqual(read_batch(source), [typed, row()])

    def test_demo_is_synthetic_and_independent_of_local_real_catalog(self):
        demo = demo_stats()
        self.assertEqual(len(demo), 3)
        self.assertTrue(all(r['kind'] == 'statistical-demo' and 'authorized' not in r['evidence']['source'] for r in demo))
        registry = json.loads((DATA / 'matchup-sources.json').read_bytes())
        self.assertNotIn('synthetic-demo', registry['sources'])
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(load_stats(CHAMPIONS, Path(directory)).query(context(opponent_id=122))['rows'], [])

    def test_local_route_requires_token_and_live_state_has_no_synthetic_rankings(self):
        handler = Handler.__new__(Handler)
        handler.path = '/api/matchups?' + urlencode({'view': 'statistics', **context()})
        handler.headers = {'Host': '127.0.0.1:7777'}
        handler.server = Mock(expected_host='127.0.0.1:7777', token='fixture')
        handler._write = Mock()
        handler.do_GET()
        self.assertEqual(handler._write.call_args.args[0], 401)
        handler.server.app.matchups.statistics_view.assert_not_called()
        handler.headers['X-Setup-Token'] = 'fixture'
        handler.do_GET()
        handler.server.app.matchups.statistics_view.assert_called_once_with(context())
        self.assertEqual(handler._write.call_args.args[0], 200)
        typed = context(comparison_type='match', opponent_role='ANY')
        handler.path = '/api/matchups?' + urlencode({'view':'statistics', **typed, 'scope':'favorites', 'page':2, 'favorites':'22,78'})
        handler.do_GET()
        handler.server.app.matchups.statistics_view.assert_called_with(typed, scope='favorites', page=2, favorites=[22, 78])
        context_keys = ('comparison_type', *CONTEXT[:4])
        picker = {key: typed[key] for key in context_keys}
        handler.path = '/api/matchups?' + urlencode({'view':'statistics-contexts', **picker})
        handler.server.app.matchups.statistics.available_contexts.return_value = {'contexts': []}
        handler.do_GET()
        handler.server.app.matchups.statistics.available_contexts.assert_called_once_with(picker)
        app = Mock(lock=nullcontext(), settings={'mode': 'demo', 'paused': False,
                   'performance_auto': False, 'performance_mode': 'normal'}, connection='waiting',
                   last_good_at=None, offline_builds=None, draft_plan_catalog=None, demo_matchup_stats=demo_stats())
        app.stop_event.is_set.return_value = False
        app.queue_status.status.return_value = {'available': False, 'fresh': False}
        app.performance_metrics.snapshot.return_value = {}
        self.assertEqual(len(CoachApp.state(app)['demo_matchup_stats']), 3)
        app.settings['mode'] = 'live'
        self.assertNotIn('demo_matchup_stats', CoachApp.state(app))
