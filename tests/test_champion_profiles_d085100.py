import hashlib
import json
from pathlib import Path
import re
import unittest

from offline_builds import load_current

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / 'web' / 'champion-profiles.json'
BASELINE = ROOT / 'tests' / 'fixtures' / 'champion-profiles-d08599.json'
TEXT_FIELDS = ('threat', 'window', 'strength', 'weakness', 'power_spike')


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Chave duplicada: ' + key)
        result[key] = value
    return result


def strict_json(text):
    return json.loads(text, object_pairs_hook=unique_object,
                      parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))


class CompleteChampionProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = strict_json(CATALOG.read_text(encoding='utf-8'))
        cls.original = strict_json(BASELINE.read_text(encoding='utf-8'))
        cls.local = load_current(ROOT / 'offline-data')

    def test_exact_active_local_roster_coverage(self):
        self.assertIsNotNone(self.local)
        champions = self.local['champions']
        ids = {str(row['id']) for row in champions}
        self.assertEqual(len(ids), len(champions), 'IDs duplicados no catálogo de referência')
        self.assertEqual(set(self.data['champions']), ids, 'Perfis faltantes ou fora do elenco local')
        for row in champions:
            self.assertEqual(self.data['champions'][str(row['id'])]['name'], row['name'])

    def test_all_required_fields_phases_and_canonical_ids(self):
        self.assertEqual(self.data['schema'], 1)
        self.assertEqual(self.data['locale'], 'pt-BR')
        self.assertEqual(self.data['scope'], 'general-kit-editorial')
        self.assertGreaterEqual(self.data['revision'], 2)
        self.assertLess(CATALOG.stat().st_size, 192 * 1024)
        required = {'name', 'phase', 'source_url', 'comp', *TEXT_FIELDS}
        for champion_id, row in self.data['champions'].items():
            with self.subTest(champion_id=champion_id):
                self.assertRegex(champion_id, r'^[1-9][0-9]{0,6}$')
                self.assertEqual(set(row) - {'aliases'}, required)
                self.assertIn(row['phase'], ('early', 'mid', 'late'))
                comp = row['comp']
                self.assertEqual(set(comp), {'damage', 'tank', 'cc', 'range', 'auto_attack'})
                self.assertIn(comp['damage'], ('ad', 'ap', 'mixed'))
                self.assertIn(comp['cc'], ('low', 'med', 'high'))
                self.assertIn(comp['range'], ('melee', 'ranged'))
                self.assertIs(type(comp['tank']), bool)
                self.assertIs(type(comp['auto_attack']), bool)
                for field in ('name', *TEXT_FIELDS):
                    text = row[field]
                    self.assertIsInstance(text, str)
                    self.assertEqual(text, text.strip())
                    self.assertTrue(text)
                    self.assertLessEqual(len(text), 180)
                    self.assertTrue(text.isprintable())
                    self.assertNotIn('\ufffd', text)
                    self.assertNotRegex(text, r'[<>]|(?:https?://)')
                self.assertRegex(row['source_url'], r'^https://www\.leagueoflegends\.com/pt-br/champions/[a-z0-9-]+/$')
                if 'aliases' in row:
                    self.assertIsInstance(row['aliases'], list)
                    self.assertLessEqual(len(row['aliases']), 3)
                    self.assertEqual(len(row['aliases']), len(set(row['aliases'])))
                    self.assertTrue(all(isinstance(alias, str) and 0 < len(alias) <= 80 for alias in row['aliases']))

    def test_original_24_profiles_unchanged(self):
        self.assertEqual(hashlib.sha256(BASELINE.read_bytes()).hexdigest(),
                         '08bb61b9c8a9228fb905e73e766138ad99aa2bbc94b20ff0287cceb6ca2bef26')
        self.assertEqual(len(self.original['champions']), 24)
        for champion_id, original in self.original['champions'].items():
            self.assertEqual({k: v for k, v in self.data['champions'][champion_id].items() if k != 'comp'}, original, champion_id)

    def test_all_173_existing_profile_fields_preserved(self):
        baseline = strict_json((ROOT / 'tests/fixtures/champion-profiles-d085100.json').read_text(encoding='utf-8'))
        self.assertEqual(len(baseline['champions']), 173)
        self.assertEqual({k: v for k, v in self.data.items() if k != 'champions'},
                         {k: v for k, v in baseline.items() if k != 'champions'})
        for champion_id, original in baseline['champions'].items():
            self.assertEqual({k: v for k, v in self.data['champions'][champion_id].items() if k != 'comp'}, original)

    def test_no_repeated_threat_or_window_templates(self):
        for field in ('threat', 'window', 'strength', 'weakness'):
            texts = [re.sub(r'\s+', ' ', row[field]).casefold() for row in self.data['champions'].values()]
            self.assertEqual(len(texts), len(set(texts)), 'Texto repetido em ' + field)

    def test_strict_parser_rejects_duplicate_and_broken_keys(self):
        for text in ('{"champions":{"1":{},"1":{}}}', '{"schema":1,"schema":2}',
                     '{"x":{"phase":"early","phase":"late"}}', '{"x":NaN}', '{"1":'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                strict_json(text)


if __name__ == '__main__':
    unittest.main()
