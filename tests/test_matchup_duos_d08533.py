"""Isolated synthetic proof records only; never write the normal source registry."""
import copy
import csv
from datetime import date
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from matchup_stats import MatchupStats, apply_batch, import_batch, load_stats, read_batch
from tests.test_matchup_stats_d083 import CHAMPIONS, EMPTY, REGISTRY, TODAY, options, row


CHAMPION_IDS = CHAMPIONS | {202}


def allied(champion=202, partner=89, role='ADC', partner_role='SUPPORT', comparison='bot_duo', **changes):
    return row(champion, partner, role=role, opponent_role=partner_role, comparison_type=comparison,
               team_relation='ally', data_date='2026-11-07', tier='emerald_plus', **changes)


def import_proof(records):
    return import_batch(EMPTY, records, **options(champions=CHAMPION_IDS))


class MatchupDuosTests(unittest.TestCase):
    def test_allied_and_enemy_directions_and_roles_never_mix(self):
        records = [allied(), allied(64, 103, 'JUNGLE', 'MID', 'ally_role'),
                   row(202, 89, role='ADC', opponent_role='SUPPORT'),
                   row(202, 51, role='ADC', opponent_role='ADC'),
                   row(64, 19, role='JUNGLE', opponent_role='JUNGLE')]
        package, report = import_proof(records)
        self.assertEqual(report['accepted'], 5)
        catalog = MatchupStats(package, CHAMPION_IDS, REGISTRY, TODAY)
        self.assertEqual([entry['partnerId'] for entry in catalog.champion_card_duos(202, 'ADC', '26.22', TODAY)], [89])
        self.assertEqual([entry['partnerId'] for entry in catalog.champion_card_duos(64, 'JUNGLE', '26.22', TODAY)], [103])
        self.assertEqual([entry['opponentId'] for entry in catalog.champion_card_lanes(202, 'ADC', '26.22', TODAY)], [51])
        self.assertEqual(catalog.champion_card_duos(89, 'SUPPORT', '26.22', TODAY), [], 'Do not fabricate reverse observations')
        for champion, role, patch_id in [(202, 'MID', '26.22'), (202, 'ADC', '26.21'), (64, 'TOP', '26.22')]:
            self.assertEqual(catalog.champion_card_duos(champion, role, patch_id, TODAY), [])
        query = {key: value for key, value in records[0].items() if key not in {'champion_id', 'wins', 'games',
                 'source_id', 'source_revision', 'valid_until', 'publication', 'data_date'}}
        result = catalog.query(query, TODAY, scope='all')['rows'][0]
        self.assertEqual(result['context']['comparison_type'], 'bot_duo')
        self.assertEqual(result['context']['team_relation'], 'ally')
        self.assertEqual(result['evidence']['rate'], 60)

    def test_invalid_relation_roles_authorization_and_samples_are_rejected(self):
        base = allied()
        bad = [
            {key: value for key, value in base.items() if key != 'team_relation'},
            {**base, 'team_relation': 'opponent'},
            {**base, 'role': 'JUNGLE'}, {**base, 'opponent_role': 'ADC'},
            {**base, 'comparison_type': 'ally_role'},
            {**base, 'comparison_type': 'lane', 'opponent_role': 'ADC'},
            {**base, 'mode': 'ARAM'}, {**base, 'role': []}, {**base, 'comparison_type': []},
            {**base, 'source_id': 'opgg'}, {**base, 'source_id': 'synthetic-demo'},
            {**base, 'wins': 3, 'games': 9}, {**base, 'wins': 201},
            {**base, 'valid_until': '2020-01-01'}, {**base, 'patch': '26.21'},
            {key: value for key, value in base.items() if key != 'data_date'},
        ]
        package, report = import_proof(bad)
        self.assertEqual(report['accepted'], 0)
        self.assertEqual(report['rejected'], len(bad))
        self.assertEqual(package, EMPTY)

    def test_csv_json_import_restart_and_source_revocation_in_temporary_directory(self):
        records = [allied(), row(202, 51, role='ADC', opponent_role='ADC')]
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            source, csv_source = directory / 'proof.json', directory / 'proof.csv'
            registry, target = directory / 'matchup-sources.json', directory / 'matchup-stats.json'
            source.write_text(json.dumps({'schema': 1, 'records': records}), encoding='utf-8')
            registry.write_text(json.dumps({'schema': 1, 'sources': REGISTRY}), encoding='utf-8')
            with csv_source.open('w', encoding='utf-8', newline='') as stream:
                writer = csv.DictWriter(stream, fieldnames=list(records[0]))
                writer.writeheader()
                writer.writerows(records)
            self.assertEqual(read_batch(source), records)
            self.assertEqual(read_batch(csv_source), records)
            report = apply_batch(target, read_batch(source), True, **options(champions=CHAMPION_IDS))
            self.assertEqual(report['accepted'], 2)
            before = target.read_bytes()
            with patch('matchup_stats._today', return_value=TODAY):
                loaded = load_stats(CHAMPION_IDS, directory)
            self.assertEqual(len(loaded.champion_card_duos(202, 'ADC', '26.22', TODAY)), 1)
            self.assertEqual(target.read_bytes(), before)
            self.assertEqual(loaded.champion_card_duos(202, 'ADC', '26.22', date(2030, 1, 2)), [])
            registry.write_text(json.dumps({'schema': 1, 'sources': {}}), encoding='utf-8')
            with patch('matchup_stats._today', return_value=TODAY):
                revoked = load_stats(CHAMPION_IDS, directory)
            self.assertEqual(revoked.champion_card_duos(202, 'ADC', '26.22', TODAY), [])
            self.assertEqual(target.read_bytes(), before)

    def test_two_perspectives_require_explicit_rows_and_batch_revision(self):
        records = [allied(), allied(89, 202, 'SUPPORT', 'ADC')]
        original = copy.deepcopy(records)
        package, report = import_proof(records)
        self.assertEqual(report['accepted'], 2)
        self.assertEqual(records, original)
        catalog = MatchupStats(package, CHAMPION_IDS, REGISTRY, TODAY)
        self.assertEqual(catalog.champion_card_duos(89, 'SUPPORT', '26.22', TODAY)[0]['partnerId'], 202)
        with self.assertRaises(ValueError):
            import_batch(package, records, **options(champions=CHAMPION_IDS))
        _, updated = import_batch(package, records, **options(champions=CHAMPION_IDS, revision=2))
        self.assertEqual(updated['accepted'], 2)


if __name__ == '__main__':
    unittest.main()
