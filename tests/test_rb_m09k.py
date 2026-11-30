"""Auditoria RB-M09K: ZIP real, serviço simulado e dados temporários."""
import collections,copy,hashlib,json,shutil,tempfile,unittest,zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
from build_packages import validate_package,import_package,load_package,find_complete
from offline_builds import load_current
from preparation import PreparationError
from server import CoachApp
ROOT=Path(__file__).resolve().parents[1]
ZIP=ROOT/'.work/catalogo_v08/LOL_Companion_Catalogo_v0_8.zip'
EVIDENCE=ROOT/'.work/catalogo_v08/pesquisa/evidencias-e-pendencias-v0.8.json'
ACTIVE=ROOT/'offline-data/build-patches'
OLD='builds-26.22-2eda52cbacb46b7a.json'
BACKUP=ROOT/'.backups/20261105T205821Z/code/offline-data/build-patches'

class CatalogV08Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  raw=ZIP.read_bytes();assert hashlib.sha256(raw).hexdigest()=='9dad4f27e1ec02999e3fc2b2c7d7e0c3157980d633974fc0f737651f99fa5783'
  with zipfile.ZipFile(ZIP) as z:
   assert z.testzip() is None
   body=z.read('builds-26.22-catalogo-mestre-v0.8.json');assert hashlib.sha256(body).hexdigest()=='1f8bc8f50ca86cb0e19804c922af36a3729d40a03afa5bd51af1616af8072067'
   cls.package=json.loads(body);cls.items=json.loads(z.read('items-16.22.1-rift.json'));cls.styles=json.loads(z.read('runes-cliente-16.22-normalizadas.json'))['styles'];cls.delta=json.loads(z.read('delta-v0.7-v0.8.json'))
  cls.evidence=json.loads(EVIDENCE.read_bytes());cls.champions=load_current()['champions'];cls.old=json.loads((ACTIVE/OLD).read_text(encoding='utf-8'))['package']

 def test_archived_integrity_old_runes_and_all_526_evidence(self):
  with patch('socket.socket',side_effect=AssertionError('rede')):self.assertEqual(validate_package(self.package,self.champions,self.items,self.styles),self.package)
  archived=json.loads((ACTIVE/'builds-26.22-3ec1d828d3dcdffe.json').read_text(encoding='utf-8'))
  self.assertEqual(validate_package(archived['package'],archived['champions'],archived['items'],archived['styles']),self.package)
  self.assertEqual(next(r['name'] for r in archived['items'] if r['id']==8010),'Maldição Sanguinária')
  rows=self.package['builds'];new={r['id']:r for r in rows};old={r['id']:r for r in self.old['builds']}
  self.assertEqual((len(rows),len(new)),(526,526));self.assertEqual(new.keys(),old.keys())
  for id,r in new.items():
   for field in ('champion_id','role','mode','primary','secondary','runes','patch','name','style'):self.assertEqual(r[field],old[id][field],(id,field))
   self.assertTrue(r['items']['situational']);self.assertIsNone(r['win_rate']);self.assertIsNone(r['sample_games'])
  evidence={r['build_id']:r for r in self.evidence['rows']};self.assertEqual(evidence.keys(),new.keys())
  for id,row in new.items():
   e=evidence[id];self.assertEqual(e['after'],row['items']);self.assertEqual(e['before'],old[id]['items']);self.assertIn(e['selected_current_core'],e['current_core_alternatives']);self.assertTrue(e['rationale']);self.assertFalse(e['statistical_combination_claim'])

 def test_taliyah_evidence_and_shared_core(self):
  rows=find_complete(self.package,163,'MID','RIFT');self.assertEqual(len(rows),4)
  self.assertEqual(len({tuple(r['items']['core']) for r in rows}),3)
  ev={r['build_id']:r for r in self.evidence['rows']}
  expected=['sustained','burst','mobility','poke']
  self.assertEqual([ev[r['id']]['strategy_category'] for r in rows],expected)
  self.assertEqual(rows[0]['items']['core'],rows[2]['items']['core'])
  self.assertNotEqual(rows[0]['items']['complement'],rows[2]['items']['complement'])
  for r in rows:
   e=ev[r['id']];self.assertEqual(e['selected_current_core'],r['items']['core']+r['items']['complement']);self.assertIn(e['selected_current_core'],e['current_core_alternatives']);self.assertTrue(e['rationale'])

 def test_import_names_preview_isolation_offline_and_restore(self):
  with tempfile.TemporaryDirectory() as tmp:
   folder=Path(tmp);shutil.copy2(ACTIVE/OLD,folder/OLD);oldptr=json.loads((BACKUP/'current.json').read_text(encoding='utf-8'));self.assertEqual(oldptr['file'],OLD)
   (folder/'current.json').write_text(json.dumps(oldptr),encoding='utf-8');self.assertEqual(load_package(folder),self.old)
   import_package(self.package,self.champions,self.items,self.styles,folder)
   loaded=load_package(folder,include_item_names=True);self.assertEqual(loaded['item_names']['8010'],'Maldição Sanguinária')
   app=CoachApp.__new__(CoachApp);app.complete_builds=loaded;app.offline_builds=load_current();app.preparation=Mock();app.preparation.search.side_effect=PreparationError('offline');app.preparation.cache_status.return_value={};app.item_assets=Mock();app.preparation_client=Mock(return_value={})
   for champion,role in {(r['champion_id'],r['role']) for r in self.package['builds']}:
    preview=app.preparation_search({'champion_id':champion,'role':role})['preview'];expected=find_complete(self.package,champion,role,'RIFT')
    self.assertEqual(preview['complete_builds'],expected)
    for r in expected:
     for id in sum(r['items'].values(),[]):self.assertEqual(preview['complete_item_names'].get(str(id)),loaded['item_names'].get(str(id)))
   app.preparation.apply.assert_not_called();(folder/'current.json').write_text(json.dumps(oldptr),encoding='utf-8');self.assertEqual(load_package(folder),self.old)

if __name__=='__main__':unittest.main()
