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
from situational_guidance import load_guidance, load_guidance_m10b1, BLOCKED_M10B1

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'offline-data/build-patches'
META = DATA / 'metadata-m10b2'


class GuidanceM10B2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.package = load_package(DATA, include_item_names=True)
        cls.result = load_guidance(DATA, cls.package)
        cls.rows = json.loads((META / 'ORIENTACOES_SITUACIONAIS_M10B2.json').read_text(encoding='utf-8'))['rows']
        cls.swaps = json.loads((META / 'SUBSTITUICOES_FUNDAMENTADAS_M10B2.json').read_text(encoding='utf-8'))['rows']
        cls.facts = {r['item_id']: r for r in json.loads((META / 'BASE_VALIDADA_104_ITENS_M10B2.json').read_text(encoding='utf-8'))['rows']}

    def test_hash_integrity_and_unchanged_catalog(self):
        archive = ROOT / '.work/catalogo_m10b2/LOL_Companion_M10B2_Orientacoes.zip'
        self.assertEqual(hashlib.sha256(archive.read_bytes()).hexdigest(), 'be6cfb293f37ec244eaf7ccad8e2a7dbbb15f6265b7fd3c3d8080a60dd6471b9')
        with zipfile.ZipFile(archive) as z:
            self.assertIsNone(z.testzip())
        base = ROOT / '.work/catalogo_v10_candidate/pacote/builds-26.22-catalogo-mestre-v1.0-candidato.json'
        self.assertEqual(hashlib.sha256(base.read_bytes()).hexdigest(), '712ba98c8d9a5ed40a38bfb77ba1e55aba4e538df6a2963631b36b5fd19441cc')
        candidate = json.loads(base.read_text(encoding='utf-8'))
        self.assertEqual(candidate['builds'], self.package['builds'])
        self.assertEqual(len(load_evidence(DATA, self.package)), 820)

    def test_all_identities_pending_and_corrected(self):
        builds = {r['id']: r for r in self.package['builds']}
        previous_rows = {r['orientation_id']: r for r in json.loads((DATA / 'metadata-m10b1/ORIENTACOES_SITUACIONAIS_M10B1.json').read_text(encoding='utf-8'))['rows']}
        self.assertEqual(len(self.rows), 3432)
        self.assertEqual(collections.Counter(r['status'] for r in self.rows), {'verificada': 3298, 'pendente': 134})
        self.assertEqual(sum(map(len, self.result.values())), 3298)
        corrected = [r for r in self.rows if r['m10b2_disposition'] == 'corrigida_e_reverificada_individualmente']
        self.assertEqual(len(corrected), 243)
        self.assertEqual({r['item_id'] for r in corrected}, BLOCKED_M10B1)
        for row in self.rows:
            b = builds[row['build_id']]
            self.assertEqual((row['champion_id'], row['role']), (b['champion_id'], b['role']))
            self.assertIn(row['item_id'], b['items']['situational'])
            self.assertEqual(row['item'], self.package['item_names'][str(row['item_id'])])
            visible = str(row['item_id']) in self.result.get(row['build_id'], {})
            self.assertEqual(visible, row['status'] == 'verificada')
            if row in corrected:
                facts = self.facts[row['item_id']]['editorial_interpretation']
                for key, fact in [('why', 'purpose'), ('against', 'works_against'), ('when', 'recommended_when'), ('avoid', 'avoid_when')]:
                    self.assertIn(facts[fact], row[key])
            if row['m10b2_disposition'] == 'mantida_apos_varredura_sistematica_nao_individual':
                for key in ('why', 'against', 'when', 'avoid', 'status', 'build_id', 'item_id', 'champion_id', 'role'):
                    self.assertEqual(row[key], previous_rows[row['orientation_id']][key])

    def test_source_effects_and_six_reinstated_substitutions(self):
        for item, expected in [(6616, '40 Ability Power and 15 Ability Haste'), (3146, 'ACTIVE'), (3032, 'Critical Strike Chance'), (4645, '15 Magic Penetration'), (3135, '40% Magic Penetration')]:
            self.assertIn(expected, self.facts[item]['official_description'])
        self.assertEqual(len(self.swaps), 146)
        previous = load_guidance_m10b1(DATA, self.package)
        shown = 0; newly_enabled = 0
        for swap in self.swaps:
            bid, current, alt = swap['build_id'], str(swap['original_item_id']), str(swap['alternative_item_id'])
            found = [s for s in self.result[bid][current].get('substitutions', []) if s['alternative_item'] == swap['alternative_item']]
            self.assertEqual(len(found), 1)
            self.assertEqual(found[0]['tradeoff'], swap['tradeoff'])
            shown += 1
            old = previous.get(bid, {}).get(current, {}).get('substitutions', [])
            if not any(s['alternative_item'] == swap['alternative_item'] for s in old):
                newly_enabled += 1
        self.assertEqual((shown, newly_enabled), (146, 6))

    def test_fail_closed_and_previous_restore(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            folder = Path(temp)
            shutil.copy2(DATA / 'current.json', folder / 'current.json')
            shutil.copytree(META, folder / META.name)
            overlay = folder / META.name / 'ORIENTACOES_SITUACIONAIS_M10B2.json'
            with overlay.open('ab') as f:
                f.write(b' ')
            self.assertEqual(load_guidance(folder, self.package), {})
            shutil.copytree(DATA / 'metadata-m10b1', folder / 'metadata-m10b1')
            old = runpy.run_path(str(ROOT / '.backups/20261106T235146Z/situational_guidance.py'))
            restored = old['load_guidance'](folder, self.package)
            self.assertEqual(sum(map(len, restored.values())), 3055)
            pointer = json.loads((folder / 'current.json').read_text(encoding='utf-8'))
            pointer['sha256'] = '0' * 64
            (folder / 'current.json').write_text(json.dumps(pointer), encoding='utf-8')
            self.assertEqual(load_guidance(folder, self.package), {})


if __name__ == '__main__':
    unittest.main()
