import collections
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from build_packages import load_package
from situational_guidance import load_guidance_m10b as load_guidance, for_builds, REVIEWED_ITEMS
from build_evidence import load_evidence

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'offline-data/build-patches'
OVERLAY = DATA / 'metadata-m10b'


class SituationalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.package = load_package(DATA)
        cls.guidance = load_guidance(DATA, cls.package)
        cls.rows = json.loads((OVERLAY / 'ORIENTACOES_SITUACIONAIS_M10B.json').read_text(encoding='utf-8'))['rows']

    def test_integrity_coverage_and_pending(self):
        path = ROOT / '.work/catalogo_m10b/LOL_Companion_M10B_Orientacoes_Situacionais.zip'
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), 'ef9f1e448f796605629532729144257289bdb0a47064364c9dfb6263f536f77e')
        with zipfile.ZipFile(path) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(hashlib.sha256(z.read('ORIENTACOES_SITUACIONAIS_M10B.json')).hexdigest(), '5322ebe05d1dc0fb6e4a9c21d4aaaca97fc41576f62fd676359e0b050f5f489b')
        self.assertEqual(len(self.rows), 3432)
        self.assertEqual(collections.Counter(r['final_status'] for r in self.rows), {'aprovada': 3354, 'pendente': 78})
        names = load_package(DATA, include_item_names=True)['item_names']
        self.assertTrue(all(names.get(str(r['item_id'])) == r['item'] for r in self.rows))
        pending = json.loads((OVERLAY / 'PENDENCIAS_M10B.json').read_text(encoding='utf-8'))['rows']
        self.assertEqual({r['orientation_id'] for r in pending}, {r['orientation_id'] for r in self.rows if r['final_status'] == 'pendente'})
        self.assertEqual(sum(map(len, self.guidance.values())), 569)
        for row in self.rows:
            present = str(row['item_id']) in self.guidance.get(row['build_id'], {})
            self.assertEqual(present, row['final_status'] == 'aprovada' and row['item_id'] in REVIEWED_ITEMS)

    def test_selected_scope_and_unchanged_builds(self):
        self.assertEqual(len(load_evidence(DATA, self.package)), 820)
        for build in self.package['builds']:
            chosen = for_builds(self.guidance, [build])
            self.assertTrue(set(chosen).issubset({build['id']}))
            self.assertTrue(set(map(int, chosen.get(build['id'], {}))).issubset(build['items']['situational']))
            for row in chosen.get(build['id'], {}).values():
                self.assertEqual(set(row), {'why', 'against', 'when', 'avoid'})
                self.assertNotIn('No plano ', row['why'])
        changed = dict(self.package)
        changed['builds'] = [dict(x) for x in self.package['builds']]
        changed['builds'][0]['role'] = 'MID'
        self.assertEqual(load_guidance(DATA, changed), {})

    def test_no_substitute_and_problematic_items(self):
        self.assertTrue({3032, 3146, 4645}.isdisjoint(REVIEWED_ITEMS))
        self.assertFalse(any('substitute' in row for build in self.guidance.values() for row in build.values()))

    def test_previous_catalog_disables_overlay(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            Path(folder, 'current.json').write_text(json.dumps({'sha256': '0' * 64}), encoding='utf-8')
            self.assertEqual(load_guidance(folder, self.package), {})


if __name__ == '__main__':
    unittest.main()
