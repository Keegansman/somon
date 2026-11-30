"""Validação do pacote v0.7 ativo; sem cliente, rede ou dados pessoais."""
import hashlib,json,shutil,tempfile,unittest,zipfile
from pathlib import Path
from collections import Counter
from unittest.mock import patch
from build_packages import validate_package,load_package,import_package,find_complete
from offline_builds import load_current
ROOT=Path(__file__).resolve().parents[1]
ZIP=ROOT/'.work/catalogo_v07/LOL_Companion_Catalogo_v0_7.zip'
ACTIVE=ROOT/'offline-data/build-patches'
OLD='builds-26.22-2430300946668615.json'
BACKUP=ROOT/'.backups/20261105T183959Z/code/offline-data/build-patches'

class CatalogV07Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  assert hashlib.sha256(ZIP.read_bytes()).hexdigest()=='57304793245ceaae54fc8c36a894db8129b144545dd03a82ed57bdc58495a864'
  with zipfile.ZipFile(ZIP) as z:
   assert z.testzip() is None
   cls.package=json.loads(z.read('builds-26.22-catalogo-mestre-v0.7.json'))
   cls.items=json.loads(z.read('items-16.22.1-rift.json'))
   cls.styles=json.loads(z.read('runes-cliente-16.22-normalizadas.json'))['styles']
   cls.delta=json.loads(z.read('delta-v0.6-v0.7.json'))
   cls.report=z.read('RELATORIO_COBERTURA_v0_7.md')
  cls.evidence=json.loads((ACTIVE/'metadata-v0.7/fontes-e-evidencias-v0.7.json').read_text(encoding='utf-8'))
  cls.champions=load_current()['champions']

 def test_archived_integrity_coverage_and_preservation(self):
  with patch('socket.socket',side_effect=AssertionError('rede')):
   self.assertEqual(validate_package(self.package,self.champions,self.items,self.styles),self.package)
   archived=json.loads((ACTIVE/'builds-26.22-2eda52cbacb46b7a.json').read_text(encoding='utf-8'))
   self.assertEqual(validate_package(archived['package'],archived['champions'],archived['items'],archived['styles']),self.package)
  rows=self.package['builds'];by={r['id']:r for r in rows};self.assertEqual((len(rows),len(by)),(526,526))
  self.assertEqual({x['champion_id'] for x in rows},{x['id'] for x in self.champions})
  self.assertEqual(len({(x['champion_id'],x['role']) for x in rows}),174)
  pairs={(x['champion_id'],x['role']) for x in rows};baseline=set(load_current()['builds'])
  self.assertTrue(pairs.issubset(baseline));self.assertEqual(len(baseline-pairs),106)
  self.assertEqual(set(x['role'] for x in rows),{'TOP','JUNGLE','MID','ADC','SUPPORT'})
  self.assertTrue(all(r['win_rate'] is None and r['sample_games'] is None and r['patch']=='26.22' for r in rows))
  old=json.loads((ACTIVE/OLD).read_text(encoding='utf-8'))['package'];oldrows={r['id']:r for r in old['builds']}
  self.assertFalse(oldrows.keys()-by.keys());self.assertEqual(len(by.keys()-oldrows.keys()),200)
  self.assertTrue(all(by[k]==v for k,v in oldrows.items()))
  self.assertEqual(set(self.delta['added_build_ids']),by.keys()-oldrows.keys())

 def test_classification_and_historical_sources(self):
  e=self.evidence['rows'];self.assertEqual(len(e),200)
  self.assertEqual(Counter(r['classification'] for r in e),{'estratégia principal':66,'estratégia real — runa essencial diferente':82,'opção situacional fundamentada':52})
  self.assertEqual({r['build_id'] for r in e},set(self.delta['added_build_ids']))
  self.assertTrue(all(r['exact_page_patch']=='16.21' and r['statistical_claim'] is False for r in e))
  by={r['id']:r for r in self.package['builds']}
  for item in e:
   row=by[item['build_id']];group=[x for x in e if (x['champion']['id'],x['role'])==(item['champion']['id'],item['role'])]
   base=[by[x['build_id']] for x in group if x['classification']=='estratégia principal']
   self.assertEqual(len(base),1)
   if item['classification']=='estratégia real — runa essencial diferente':self.assertNotEqual(row['runes'][0],base[0]['runes'][0])
   if item['classification']=='opção situacional fundamentada':
    peers=[by[x['build_id']] for x in group if x['classification']!='opção situacional fundamentada']
    self.assertTrue(any(p['runes'][0]==row['runes'][0] and p['items']['core']==row['items']['core'] for p in peers),row['id'])
  self.assertEqual((ACTIVE/'metadata-v0.7/RELATORIO_COBERTURA_v0_7.md').read_bytes(),self.report)
  self.assertEqual((ACTIVE/'metadata-v0.7/fontes-e-evidencias-v0.7.json').read_bytes(),(ROOT/'.work/catalogo_v07/pesquisa/fontes-e-evidencias-v0.7.json').read_bytes())

 def test_five_roles_and_four_options(self):
  samples=[(799,'TOP'),(107,'JUNGLE'),(163,'MID'),(222,'ADC'),(412,'SUPPORT')]
  for champion,role in samples:
   rows=find_complete(self.package,champion,role,'RIFT');self.assertGreaterEqual(len(rows),3)
   self.assertTrue(all(len(r['runes'])==9 and r['items']['core'] for r in rows))
  for champion,role in ((799,'TOP'),(163,'MID')):
   rows=find_complete(self.package,champion,role,'RIFT');self.assertEqual(len(rows),4);self.assertEqual(len({r['runes'][0] for r in rows}),4)
  old=load_current();self.assertEqual((len(old['champions']),len(old['builds'])),(173,280))

 def test_restore_v06_in_temporary_directory(self):
  pointer=(BACKUP/'current.json').read_bytes()
  with tempfile.TemporaryDirectory() as tmp:
   folder=Path(tmp);shutil.copy2(BACKUP/OLD,folder/OLD);(folder/'current.json').write_bytes(pointer)
   previous=load_package(folder);self.assertEqual(len(previous['builds']),326)
   import_package(self.package,self.champions,self.items,self.styles,folder);self.assertEqual(load_package(folder),self.package)
   (folder/'current.json').write_bytes(pointer);self.assertEqual(load_package(folder),previous)

if __name__=='__main__':unittest.main()
