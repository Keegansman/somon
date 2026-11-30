"""Verificações locais do catálogo importado; sem cliente ou rede."""
import hashlib,json,shutil,tempfile,unittest,zipfile
from pathlib import Path
from collections import Counter
from unittest.mock import patch
from build_packages import validate_package,load_package,import_package,find_complete
from offline_builds import load_current
ROOT=Path(__file__).resolve().parents[1]
ZIP=ROOT/'.work/catalogo_v052/LOL_Companion_Catalogo_v0_5_2.zip'
ACTIVE=ROOT/'offline-data/build-patches'
OLD='builds-26.22-066a77aca0994d11.json'
BACKUP=ROOT/'.backups/20261105T172454Z/code/offline-data/build-patches'

class CatalogV052Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  assert hashlib.sha256(ZIP.read_bytes()).hexdigest()=='a81d0668180a423666b98e367ae73427f2dd234fc6845c07ae44be968638d638'
  with zipfile.ZipFile(ZIP) as z:
   assert z.testzip() is None
   cls.package=json.loads(z.read('builds-26.22-catalogo-mestre-v0.5.2.json'))
   cls.items=json.loads(z.read('items-16.22.1-rift.json'))
   cls.styles=json.loads(z.read('runes-cliente-16.22-normalizadas.json'))['styles']
   cls.delta=json.loads(z.read('delta-v0.5.1-v0.5.2.json'))
   cls.report=z.read('RELATORIO_EXPANSAO_v0_5_2.md')
  cls.evidence=json.loads((ACTIVE/'metadata-v0.5.2/evidencias-builds-novas-v0.5.2.json').read_text(encoding='utf-8'))
  cls.champions=load_current()['champions']

 def test_archived_package_coverage_preserves_all_previous(self):
  with patch('socket.socket',side_effect=AssertionError('rede')):
   self.assertEqual(validate_package(self.package,self.champions,self.items,self.styles),self.package)
   archived=json.loads((ACTIVE/'builds-26.22-3e6559e63fc8cbcd.json').read_text(encoding='utf-8'))
   self.assertEqual(validate_package(archived['package'],archived['champions'],archived['items'],archived['styles']),self.package)
  rows=self.package['builds'];by={r['id']:r for r in rows};self.assertEqual((len(rows),len(by)),(175,175))
  self.assertEqual((len({x['champion_id'] for x in rows}),len({(x['champion_id'],x['role']) for x in rows})),(57,58))
  self.assertEqual(set(x['role'] for x in rows),{'TOP','JUNGLE','MID','ADC','SUPPORT'})
  self.assertTrue(all(r['win_rate'] is None and r['sample_games'] is None and r['patch']=='26.22' for r in rows))
  old=json.loads((ACTIVE/OLD).read_text(encoding='utf-8'))['package'];oldrows={r['id']:r for r in old['builds']}
  self.assertTrue(all(by.get(k)==v for k,v in oldrows.items()));self.assertEqual(len(by.keys()-oldrows.keys()),62)
  self.assertEqual(set(self.delta['added_build_ids']),by.keys()-oldrows.keys())

 def test_report_classification_and_uncertain_case(self):
  evidence=self.evidence['rows'];self.assertEqual(len(evidence),62)
  self.assertEqual(Counter(r['difference'] for r in evidence),{'runa essencial diferente':28,'ajuste prático de secundárias':34})
  old_report=(ROOT/'.work/catalogo_v051/pacote/CATALOGO_MESTRE_v0_5_1.md').read_text(encoding='utf-8')
  old_classes=Counter(line.split(':',1)[1].strip().rstrip('.') for line in old_report.splitlines() if line.startswith('- Classificação:'))
  self.assertEqual(old_classes,{'principal':53,'única configuração fundamentada':5,'alternativa estratégica':36,'variação contextual de secundárias':19})
  self.assertEqual({r['build_id'] for r in evidence},set(self.delta['added_build_ids']))
  self.assertTrue(all(r['exact_page_version']=='16.21' and r['statistical_claim'] is False for r in evidence))
  rows=self.package['builds'];ahri=[r for r in rows if r['champion_id']==103 and r['role']=='MID' and r['runes'][0]==8992]
  self.assertEqual(len(ahri),2);self.assertNotEqual(ahri[0]['items']['core'],ahri[1]['items']['core'])
  self.assertEqual((ACTIVE/'metadata-v0.5.2/RELATORIO_EXPANSAO_v0_5_2.md').read_bytes(),self.report)
  self.assertEqual((ACTIVE/'metadata-v0.5.2/evidencias-builds-novas-v0.5.2.json').read_bytes(),(ROOT/'.work/catalogo_v052/pesquisa/evidencias-builds-novas-v0.5.2.json').read_bytes())

 def test_sample_five_roles_and_camille(self):
  samples=[(164,'TOP'),(56,'JUNGLE'),(103,'MID'),(222,'ADC'),(412,'SUPPORT')]
  for champion,role in samples:
   rows=find_complete(self.package,champion,role,'RIFT');self.assertGreaterEqual(len(rows),3)
   self.assertTrue(all(len(r['runes'])==9 and r['items']['core'] for r in rows))
  self.assertEqual(len(find_complete(self.package,164,'TOP','RIFT')),4)

 def test_restore_previous_in_temporary_directory(self):
  pointer=(BACKUP/'current.json').read_bytes()
  with tempfile.TemporaryDirectory() as tmp:
   folder=Path(tmp);shutil.copy2(BACKUP/OLD,folder/OLD);(folder/'current.json').write_bytes(pointer)
   previous=load_package(folder);self.assertEqual(len(previous['builds']),113)
   import_package(self.package,self.champions,self.items,self.styles,folder);self.assertEqual(load_package(folder),self.package)
   (folder/'current.json').write_bytes(pointer);self.assertEqual(load_package(folder),previous)

if __name__=='__main__':unittest.main()
