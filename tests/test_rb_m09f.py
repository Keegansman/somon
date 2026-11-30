"""Testes de catálogo real com leitura local e restauração isolada."""
import hashlib,json,shutil,tempfile,unittest,zipfile
from pathlib import Path
from collections import Counter
from unittest.mock import patch
from build_packages import validate_package,load_package,import_package,find_complete
from offline_builds import load_current
ROOT=Path(__file__).resolve().parents[1]
ZIP=ROOT/'.work/catalogo_v051/LOL_Companion_Catalogo_v0_5_1.zip'
ACTIVE=ROOT/'offline-data/build-patches'
OLD='builds-26.22-19a7d6c868fd0e1f.json'
BACKUP=ROOT/'.backups/20261105T165258Z/code/offline-data/build-patches'

class CatalogV051Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  assert hashlib.sha256(ZIP.read_bytes()).hexdigest()=='4b5e5668d8ceae02bc8130dc918c8b4e69f4d44381c7feb5d68dcf42223c336b'
  with zipfile.ZipFile(ZIP) as z:
   assert z.testzip() is None
   cls.package=json.loads(z.read('builds-26.22-catalogo-mestre-v0.5.1.json'))
   cls.items=json.loads(z.read('items-16.22.1-rift.json'))
   cls.styles=json.loads(z.read('runes-cliente-16.22-normalizadas.json'))['styles']
   cls.pending=z.read('PENDENCIAS_v0_5_1.md')
  cls.champions=load_current()['champions']

 def test_archived_integrity_coverage_diff_and_null_statistics(self):
  with patch('socket.socket',side_effect=AssertionError('rede')):
   self.assertEqual(validate_package(self.package,self.champions,self.items,self.styles),self.package)
   archived=json.loads((ACTIVE/'builds-26.22-066a77aca0994d11.json').read_text(encoding='utf-8'))
   self.assertEqual(validate_package(archived['package'],archived['champions'],archived['items'],archived['styles']),self.package)
  rows=self.package['builds'];self.assertEqual(len(rows),113);self.assertEqual(len({x['id'] for x in rows}),113)
  self.assertEqual(len({x['champion_id'] for x in rows}),57);self.assertEqual(len({(x['champion_id'],x['role']) for x in rows}),58)
  self.assertTrue(all(r['patch']=='26.22' and r['win_rate'] is None and r['sample_games'] is None for r in rows))
  previous=json.loads((ACTIVE/OLD).read_text(encoding='utf-8'))['package'];old={r['id']:r for r in previous['builds']};new={r['id']:r for r in rows}
  self.assertEqual(new.keys()-old.keys(),{'camille_top_conquistador_v051','camille_top_pta_v051'});self.assertFalse(old.keys()-new.keys())
  self.assertTrue(all(all(a[k]==new[id][k] for k in a if k not in ('name','style')) for id,a in old.items()))
  self.assertEqual((ACTIVE/'metadata-v0.5.1/PENDENCIAS_v0_5_1.md').read_bytes(),self.pending)

 def test_camille_four_distinct_choices(self):
  rows=find_complete(self.package,164,'TOP','RIFT');self.assertEqual(len(rows),4)
  self.assertEqual(Counter(r['runes'][0] for r in rows),{8437:2,8010:1,8005:1})
  grasp=[r for r in rows if r['runes'][0]==8437];self.assertEqual({r['secondary'] for r in grasp},{8300,8000})
  self.assertEqual(len({tuple(r['runes']) for r in rows}),4)

 def test_restore_v05_isolated(self):
  pointer=(BACKUP/'current.json').read_bytes()
  with tempfile.TemporaryDirectory() as tmp:
   folder=Path(tmp);shutil.copy2(BACKUP/OLD,folder/OLD);(folder/'current.json').write_bytes(pointer)
   previous=load_package(folder);self.assertEqual(len(previous['builds']),111)
   import_package(self.package,self.champions,self.items,self.styles,folder);self.assertEqual(load_package(folder),self.package)
   (folder/'current.json').write_bytes(pointer);self.assertEqual(load_package(folder),previous)

if __name__=='__main__':unittest.main()
