import collections
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import tempfile
import unittest
import zipfile

from build_packages import load_package
from build_evidence import load_evidence
from situational_guidance import load_guidance_m10b1 as load_guidance, load_guidance_m10b, BLOCKED_M10B1

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'offline-data/build-patches'
META = DATA / 'metadata-m10b1'


class GuidanceM10B1Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.package = load_package(DATA, include_item_names=True)
        cls.result = load_guidance(DATA, cls.package)
        cls.rows = json.loads((META / 'ORIENTACOES_SITUACIONAIS_M10B1.json').read_text(encoding='utf-8'))['rows']
        cls.swaps = json.loads((META / 'SUBSTITUICOES_FUNDAMENTADAS_M10B1.json').read_text(encoding='utf-8'))['rows']

    def test_hashes_and_base_unchanged(self):
        archive = ROOT / '.work/catalogo_m10b1/LOL_Companion_M10B1_Orientacoes.zip'
        self.assertEqual(hashlib.sha256(archive.read_bytes()).hexdigest(), 'a1e6e7f44b36bf4654c6d6d899711918c22e9d443fa49551aac8a7e4c66b4e06')
        with zipfile.ZipFile(archive) as z:
            self.assertIsNone(z.testzip())
            for name, digest in [('ORIENTACOES_SITUACIONAIS_M10B1.json', 'dffce12d5b477028773a6a3e0b19b7f95c253b69261ec264daf74f3a47194b30'), ('BASE_VALIDADA_104_ITENS_M10B1.json', '1c7bf0f8022912c40c80817a72cc60091eb29b9b9e93ecfd25c3695fcf1b3713')]:
                self.assertEqual(hashlib.sha256(z.read(name)).hexdigest(), digest)
        self.assertEqual(len(self.package['builds']), 820)
        self.assertEqual(len(load_evidence(DATA, self.package)), 820)

    def test_all_associations_pending_and_previous(self):
        builds = {r['id']: r for r in self.package['builds']}
        self.assertEqual(len(self.rows), 3432)
        self.assertEqual(collections.Counter(r['status'] for r in self.rows), {'verificada': 3298, 'pendente': 134})
        self.assertEqual(sum(map(len, self.result.values())), 3055)
        for row in self.rows:
            build = builds[row['build_id']]
            self.assertEqual((row['champion_id'], row['role']), (build['champion_id'], build['role']))
            self.assertIn(row['item_id'], build['items']['situational'])
            self.assertEqual(row['item'], self.package['item_names'][str(row['item_id'])])
            shown = str(row['item_id']) in self.result.get(row['build_id'], {})
            self.assertEqual(shown, row['status'] == 'verificada' and row['item_id'] not in BLOCKED_M10B1)
        previous = load_guidance_m10b(DATA, self.package)
        old = {(b, i) for b, v in previous.items() for i in v}
        now = {(b, i) for b, v in self.result.items() for i in v}
        self.assertEqual((len(old), len(old & now), len(old - now)), (569, 510, 59))

    def test_each_of_146_swaps_and_item_scope(self):
        self.assertEqual(len(self.swaps), 146)
        entries = {(r['build_id'], r['item_id']): r for r in self.rows}
        shown = 0
        for swap in self.swaps:
            bid, current, alt = swap['build_id'], swap['original_item_id'], swap['alternative_item_id']
            self.assertEqual(entries[(bid, current)]['status'], 'verificada')
            self.assertEqual(entries[(bid, alt)]['status'], 'verificada')
            self.assertTrue(swap['tradeoff'] and swap['condition'])
            view = self.result.get(bid, {}).get(str(current), {})
            visible = [s for s in view.get('substitutions', []) if s['alternative_item'] == swap['alternative_item']]
            if current in BLOCKED_M10B1 or alt in BLOCKED_M10B1:
                self.assertFalse(visible)
            else:
                self.assertEqual(len(visible), 1)
                self.assertEqual(visible[0]['tradeoff'], swap['tradeoff'])
                shown += 1
        self.assertEqual(shown, 140)

    def test_item_specific_facts_and_missing(self):
        facts = {r['item_id']: r for r in json.loads((META / 'BASE_VALIDADA_104_ITENS_M10B1.json').read_text(encoding='utf-8'))['rows']}
        for ident, token in [(3146, 'ACTIVE'), (3032, 'Critical Strike Chance'), (4645, '15 Magic Penetration'), (3135, '40% Magic Penetration')]:
            self.assertIn(token, facts[ident]['official_description'])
        self.assertIn('40 Ability Power and 15 Ability Haste', facts[6616]['official_description'])
        self.assertIn(6616, BLOCKED_M10B1)
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            Path(folder, 'current.json').write_text('{"sha256":"previous"}', encoding='utf-8')
            self.assertEqual(load_guidance(folder, self.package), {})

    def test_corrupted_overlay_and_isolated_restore(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            folder = Path(folder)
            shutil.copy2(DATA / 'current.json', folder / 'current.json')
            shutil.copytree(META, folder / 'metadata-m10b1')
            path = folder / 'metadata-m10b1/ORIENTACOES_SITUACIONAIS_M10B1.json'
            with path.open('ab') as output:
                output.write(b' ')
            self.assertEqual(load_guidance(folder, self.package), {})
            shutil.copytree(DATA / 'metadata-m10b', folder / 'metadata-m10b')
            previous = runpy.run_path(str(ROOT / '.backups/20261106T232840Z/situational_guidance.py'))
            restored = previous['load_guidance'](folder, self.package)
            self.assertEqual(sum(map(len, restored.values())), 569)


if __name__ == '__main__':
    unittest.main()
