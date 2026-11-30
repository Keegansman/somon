"""Validação do pacote v0.6 ativo; sem cliente, rede ou dados pessoais."""
import hashlib,json,shutil,tempfile,unittest,zipfile
from pathlib import Path
from collections import Counter
from unittest.mock import patch
from build_packages import validate_package,load_package,import_package,find_complete
from offline_builds import load_current
ROOT=Path(__file__).resolve().parents[1]
ZIP=ROOT/'.work/catalogo_v06/LOL_Companion_Catalogo_v0_6.zip'
ACTIVE=ROOT/'offline-data/build-patches'
OLD='builds-26.22-3e6559e63fc8cbcd.json'
BACKUP=ROOT/'.backups/20261105T181522Z/code/offline-data/build-patches'

class CatalogV06Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  assert hashlib.sha256(ZIP.read_bytes()).hexdigest()=='0c5ab457aae61465910601defc11208c82acd3c4d619ec6fbbe240992b6f7ba7'
  with zipfile.ZipFile(ZIP) as z:
   assert z.testzip() is None
   cls.package=json.loads(z.read('builds-26.22-catalogo-mestre-v0.6.json'))
   cls.items=json.loads(z.read('items-16.22.1-rift.json'))
   cls.styles=json.loads(z.read('runes-cliente-16.22-normalizadas.json'))['styles']
   cls.delta=json.loads(z.read('delta-v0.5.2-v0.6.json'))
   cls.report=z.read('RELATORIO_COBERTURA_v0_6.md')
  cls.evidence=json.loads((ACTIVE/'metadata-v0.6/fontes-e-evidencias-v0.6.json').read_text(encoding='utf-8'))
  cls.champions=load_current()['champions']

 def test_archived_integrity_coverage_and_editorial_ahri_revisions(self):
  with patch('socket.socket',side_effect=AssertionError('rede')):
   self.assertEqual(validate_package(self.package,self.champions,self.items,self.styles),self.package)
   archived=json.loads((ACTIVE/'builds-26.22-2430300946668615.json').read_text(encoding='utf-8'))
   self.assertEqual(validate_package(archived['package'],archived['champions'],archived['items'],archived['styles']),self.package)
  rows=self.package['builds'];by={r['id']:r for r in rows};self.assertEqual((len(rows),len(by)),(326,326))
  self.assertEqual((len({x['champion_id'] for x in rows}),len({(x['champion_id'],x['role']) for x in rows})),(107,108))
  self.assertEqual(set(x['role'] for x in rows),{'TOP','JUNGLE','MID','ADC','SUPPORT'})
  self.assertTrue(all(r['win_rate'] is None and r['sample_games'] is None and r['patch']=='26.22' for r in rows))
  old=json.loads((ACTIVE/OLD).read_text(encoding='utf-8'))['package'];oldrows={r['id']:r for r in old['builds']}
  self.assertFalse(oldrows.keys()-by.keys());self.assertEqual(len(by.keys()-oldrows.keys()),151)
  changed={k for k in oldrows if oldrows[k]!=by[k]};self.assertEqual(changed,{'ahri_explosao','ahri_rota','ahri_mid_v052_3'})
  self.assertTrue(all(all(oldrows[k][f]==by[k][f] for f in oldrows[k] if f not in ('name','style')) for k in changed))
  self.assertEqual(set(self.delta['added_build_ids']),by.keys()-oldrows.keys())

 def test_classifications_and_historical_source_records(self):
  e=self.evidence['rows'];self.assertEqual(len(e),151)
  self.assertEqual(Counter(r['classification'] for r in e),{'estratégia principal':50,'estratégia real — runa essencial diferente':54,'variação contextual fundamentada':47})
  self.assertEqual({r['build_id'] for r in e},set(self.delta['added_build_ids']))
  self.assertTrue(all(r['exact_page_patch']=='16.21' and r['statistical_claim'] is False for r in e))
  by={r['id']:r for r in self.package['builds']}
  for item in e:
   row=by[item['build_id']];peers=[by[x['build_id']] for x in e if (x['champion']['id'],x['role'])==(item['champion']['id'],item['role']) and x['classification']!='variação contextual fundamentada']
   if item['classification']=='estratégia real — runa essencial diferente':
    principal=[by[x['build_id']] for x in e if (x['champion']['id'],x['role'])==(item['champion']['id'],item['role']) and x['classification']=='estratégia principal']
    self.assertEqual(len(principal),1);self.assertNotEqual(row['runes'][0],principal[0]['runes'][0])
   if item['classification']=='variação contextual fundamentada':
    self.assertTrue(any(p['runes'][0]==row['runes'][0] and p['items']['core']==row['items']['core'] for p in peers),row['id'])
  self.assertEqual((ACTIVE/'metadata-v0.6/RELATORIO_COBERTURA_v0_6.md').read_bytes(),self.report)
  self.assertEqual((ACTIVE/'metadata-v0.6/fontes-e-evidencias-v0.6.json').read_bytes(),(ROOT/'.work/catalogo_v06/pesquisa/fontes-e-evidencias-v0.6.json').read_bytes())

 def test_five_roles_rengar_four_and_independent_cache(self):
  samples=[(10,'TOP'),(107,'JUNGLE'),(103,'MID'),(222,'ADC'),(412,'SUPPORT')]
  for champion,role in samples:
   rows=find_complete(self.package,champion,role,'RIFT');self.assertGreaterEqual(len(rows),3)
   self.assertTrue(all(len(r['runes'])==9 and r['items']['core'] for r in rows))
  rengar=find_complete(self.package,107,'JUNGLE','RIFT');self.assertEqual(len(rengar),4)
  self.assertEqual({r['runes'][0] for r in rengar},{8021,8112,8010,8369})
  old=load_current();self.assertEqual((len(old['champions']),len(old['builds'])),(173,280))

 def test_restore_v052_in_temporary_directory(self):
  pointer=(BACKUP/'current.json').read_bytes()
  with tempfile.TemporaryDirectory() as tmp:
   folder=Path(tmp);shutil.copy2(BACKUP/OLD,folder/OLD);(folder/'current.json').write_bytes(pointer)
   previous=load_package(folder);self.assertEqual(len(previous['builds']),175)
   import_package(self.package,self.champions,self.items,self.styles,folder);self.assertEqual(load_package(folder),self.package)
   (folder/'current.json').write_bytes(pointer);self.assertEqual(load_package(folder),previous)

if __name__=='__main__':unittest.main()
