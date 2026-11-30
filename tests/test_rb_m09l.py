"""RB-M09L: pacote real, caminhos por rota e fixtures isoladas."""
import hashlib,json,shutil,tempfile,unittest,zipfile
from collections import Counter
from pathlib import Path
from unittest.mock import Mock,patch
from build_packages import validate_package,load_package,import_package,find_complete
from offline_builds import load_current
from preparation import PreparationError
from server import CoachApp
ROOT=Path(__file__).resolve().parents[1]
ZIP=ROOT/'.work/catalogo_v091/LOL_Companion_Catalogo_v0_9_1.zip'
ZIP09=ROOT/'.work/catalogo_v09/LOL_Companion_Catalogo_v0_9.zip'
ACTIVE=ROOT/'offline-data/build-patches'
OLD='builds-26.22-3ec1d828d3dcdffe.json'
BACKUP=ROOT/'.backups/20261106T194358Z/code/offline-data/build-patches'
EXPECTED_MISSING={(32,'MID'),(48,'MID'),(56,'MID'),(103,'ADC'),(103,'JUNGLE'),(201,'MID'),(266,'ADC'),(266,'SUPPORT')}
class CatalogV091Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  assert hashlib.sha256(ZIP.read_bytes()).hexdigest()=='c48caa3c2109c1e383bc2802c5e39d8d5d694b4e4c2d89f06b80d057aa123141'
  with zipfile.ZipFile(ZIP) as z:
   assert z.testzip() is None
   raw=z.read('builds-26.22-catalogo-mestre-v0.9.1.json');assert hashlib.sha256(raw).hexdigest()=='712ba98c8d9a5ed40a38bfb77ba1e55aba4e538df6a2963631b36b5fd19441cc'
   cls.package=json.loads(raw);cls.items=json.loads(z.read('items-16.22.1-rift.json'));cls.styles=json.loads(z.read('runes-cliente-16.22-normalizadas.json'))['styles'];cls.mapping=json.loads(z.read('MAPA_FUNCOES_173_v0_9_1.json'));cls.manifest=json.loads(z.read('SHA256SUMS_v0_9_1.json'))
   for n,sha in cls.manifest['files'].items():assert hashlib.sha256(z.read(n)).hexdigest().upper()==sha
  assert hashlib.sha256(ZIP09.read_bytes()).hexdigest()==cls.manifest['preserved_v09']['zip'].lower()
  with zipfile.ZipFile(ZIP09) as z:
   raw=z.read('builds-26.22-catalogo-mestre-v0.9.json');assert hashlib.sha256(raw).hexdigest()==cls.manifest['preserved_v09']['json'].lower();cls.v09=json.loads(raw)
  cls.champions=load_current()['champions']

 def test_integrity_coverage_and_prior_versions(self):
  with patch('socket.socket',side_effect=AssertionError('rede')):self.assertEqual(validate_package(self.package,self.champions,self.items,self.styles),self.package)
  self.assertEqual(load_package(ACTIVE),self.package)
  rows=self.package['builds'];by={r['id']:r for r in rows};self.assertEqual((len(rows),len(by)),(820,820))
  self.assertEqual({r['champion_id'] for r in rows},{r['id'] for r in self.champions})
  pairs={(r['champion_id'],r['role']) for r in rows};baseline=set(load_current()['builds']);self.assertEqual(len(pairs),272);self.assertEqual(baseline-pairs,EXPECTED_MISSING);self.assertFalse(pairs-baseline)
  self.assertTrue(all(r['win_rate'] is None and r['sample_games'] is None and r['patch']=='26.22' for r in rows))
  for prior_file,count in ((ACTIVE/OLD,526),):
   old=json.loads(prior_file.read_text(encoding='utf-8'))['package'];self.assertEqual(len(old['builds']),count);self.assertTrue(all(by.get(r['id'])==r for r in old['builds']))
  self.assertEqual(len(self.v09['builds']),814);self.assertTrue(all(by.get(r['id'])==r for r in self.v09['builds']))
  archived=json.loads((ACTIVE/'builds-26.22-fc2cdeecd053cf52.json').read_text(encoding='utf-8'))
  self.assertEqual(validate_package(archived['package'],archived['champions'],archived['items'],archived['styles']),self.v09)
  self.assertEqual(len(set(by)-{r['id'] for r in self.v09['builds']}),6)
  self.assertEqual({(r['champion_id'],r['role']) for r in self.mapping['rows'] if not r['included_v091']},EXPECTED_MISSING)
  for champion,role,count in ((163,'MID',4),(163,'JUNGLE',3),(91,'MID',3),(50,'MID',3)):
   target=find_complete(self.package,champion,role,'RIFT');self.assertEqual(len(target),count);self.assertTrue(all((r['champion_id'],r['role'])==(champion,role) for r in target))

 def test_every_role_service_preview_and_restoration(self):
  with tempfile.TemporaryDirectory() as tmp:
   folder=Path(tmp);shutil.copy2(BACKUP/OLD,folder/OLD);pointer=(BACKUP/'current.json').read_bytes();(folder/'current.json').write_bytes(pointer)
   prior=load_package(folder);self.assertEqual(len(prior['builds']),526)
   middle='builds-26.22-fc2cdeecd053cf52.json';shutil.copy2(ACTIVE/middle,folder/middle)
   intermediate=(ACTIVE/'metadata-v0.9/restore-pointer.json').read_bytes();(folder/'current.json').write_bytes(intermediate)
   self.assertEqual(load_package(folder),self.v09)
   import_package(self.package,self.champions,self.items,self.styles,folder);loaded=load_package(folder,include_item_names=True)
   app=CoachApp.__new__(CoachApp);app.complete_builds=loaded;app.offline_builds=load_current();app.preparation=Mock();app.preparation.search.side_effect=PreparationError('offline');app.preparation.cache_status.return_value={};app.item_assets=Mock();app.preparation_client=Mock(return_value={})
   with patch('socket.socket',side_effect=AssertionError('rede')):
    for champion,role in load_current()['builds']:
     preview=app.preparation_search({'champion_id':champion,'role':role})['preview'];rows=find_complete(self.package,champion,role,'RIFT')
     self.assertEqual(preview['complete_builds'],rows)
     self.assertTrue(all((r['champion_id'],r['role'])==(champion,role) for r in rows))
     if (champion,role) in EXPECTED_MISSING:
      self.assertEqual(rows,[]);self.assertEqual(preview['editorial_status'],'absent');self.assertIn('não impede jogar',preview['editorial_message'])
     else:
      self.assertEqual(preview['editorial_status'],'available')
      for r in rows:
       for id in sum(r['items'].values(),[]):self.assertEqual(preview['complete_item_names'].get(str(id)),loaded['item_names'].get(str(id)))
   app.preparation.apply.assert_not_called();(folder/'current.json').write_bytes(pointer);self.assertEqual(load_package(folder),prior)
   app.complete_builds=None;preview=app.preparation_search({'champion_id':32,'role':'MID'})['preview'];self.assertEqual(preview['editorial_status'],'unavailable');self.assertIn('indisponível',preview['editorial_message'])
   app.complete_builds=loaded;app.preparation.search.side_effect=None
   app.preparation.search.return_value={'id':'fonte-independente','champion':{'id':32},'role':'MID','mode':'RIFT','source':'OP.GG','item_builds':[{'core_ids':[1001]}],'rune_pages':[]}
   preview=app.preparation_search({'champion_id':32,'role':'MID'})['preview']
   self.assertEqual(preview['editorial_status'],'absent');self.assertEqual(preview['complete_builds'],[])
   self.assertEqual(preview['item_builds'][0]['core_ids'],[1001]);self.assertEqual(preview['source'],'OP.GG')

if __name__=='__main__':unittest.main()
