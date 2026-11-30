import collections
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from build_evidence import for_builds, load_evidence
from build_packages import load_package

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'offline-data' / 'build-patches'
META = DATA / 'metadata-v1.0-candidato'


class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.package = load_package(DATA)
        cls.evidence = load_evidence(DATA, cls.package)

    def test_coverage_identity_and_confidence(self):
        self.assertEqual(len(self.package['builds']), 820)
        self.assertEqual(len(self.evidence), 820)
        self.assertEqual(collections.Counter(x['confidence'] for x in self.evidence.values()),
                         {'confirmação forte': 9, 'confirmação parcial': 588, 'evidência limitada': 223})
        self.assertEqual(set(self.evidence), {x['id'] for x in self.package['builds']})
        self.assertTrue(all(row['sources'] for row in self.evidence.values()))
        self.assertTrue(all('situational_guidance' not in row for row in self.evidence.values()))
        self.assertTrue(any(s['patch'] == '16.21' for row in self.evidence.values() for s in row['sources']))

    def test_only_selected_builds_and_detached_copy(self):
        rows = self.package['builds'][:3]
        selected = for_builds(self.evidence, rows)
        self.assertEqual(set(selected), {r['id'] for r in rows})
        selected[rows[0]['id']]['sources'].clear()
        self.assertTrue(self.evidence[rows[0]['id']]['sources'])

    def test_corrupt_or_wrong_package_fails_closed(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            target = Path(temp)
            meta = target / META.name
            meta.mkdir()
            pointer = json.loads((DATA / 'current.json').read_text(encoding='utf-8'))
            manifest = json.loads((META / 'evidence-binding.json').read_text(encoding='utf-8'))
            raw = (META / 'EVIDENCIAS_820_v1_0_CANDIDATO.json').read_bytes()
            (target / 'current.json').write_text(json.dumps(pointer), encoding='utf-8')
            (meta / 'evidence-binding.json').write_text(json.dumps(manifest), encoding='utf-8')
            (meta / 'EVIDENCIAS_820_v1_0_CANDIDATO.json').write_bytes(raw + b' ')
            self.assertEqual(load_evidence(target, self.package), {})
            (meta / 'EVIDENCIAS_820_v1_0_CANDIDATO.json').write_bytes(raw)
            pointer['sha256'] = '0' * 64
            (target / 'current.json').write_text(json.dumps(pointer), encoding='utf-8')
            self.assertEqual(load_evidence(target, self.package), {})
            pointer['sha256'] = manifest['active_package_sha256']
            (target / 'current.json').write_text(json.dumps(pointer), encoding='utf-8')
            changed = json.loads(raw)
            changed['rows'][0]['champion_id'] = -1
            raw = json.dumps(changed).encode()
            manifest['evidence_sha256'] = hashlib.sha256(raw).hexdigest()
            (meta / 'evidence-binding.json').write_text(json.dumps(manifest), encoding='utf-8')
            (meta / 'EVIDENCIAS_820_v1_0_CANDIDATO.json').write_bytes(raw)
            self.assertEqual(load_evidence(target, self.package), {})

    def test_candidate_identical_and_hashes(self):
        path = ROOT / '.work/catalogo_v10_candidate/LOL_Companion_Catalogo_v1_0_CANDIDATO.zip'
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), '8eec26f1f90973c3461474f71e91f482fcda07eb2f0facd3b13dac018f618b0a')
        with zipfile.ZipFile(path) as z:
            name = next(n for n in z.namelist() if n.endswith('.json') and hashlib.sha256(z.read(n)).hexdigest() == '712ba98c8d9a5ed40a38bfb77ba1e55aba4e538df6a2963631b36b5fd19441cc')
            candidate = json.loads(z.read(name))
        self.assertEqual(candidate, self.package)


if __name__ == '__main__':
    unittest.main()
