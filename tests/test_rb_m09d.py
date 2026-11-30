"""Catálogo real em desenvolvimento; restauração e serviços em dados isolados."""
import hashlib,json,shutil,tempfile,unittest,zipfile
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
from build_packages import validate_package,load_package,import_package,find_complete
from offline_builds import load_current
from preparation import PreparationError
from server import CoachApp

ROOT=Path(__file__).resolve().parents[1]
ZIP=ROOT/'.work/catalogo_v04/LOL_Companion_Catalogo_v0_4.zip'
ACTIVE=ROOT/'offline-data/build-patches'
OLD='builds-26.22-fdf417ee1a309810.json'
EXPECTED={(56,'JUNGLE'):2,(106,'JUNGLE'):1,(82,'TOP'):1,(103,'MID'):2,(222,'ADC'):1,(412,'SUPPORT'):1,(84,'MID'):2,(84,'TOP'):2}

class CatalogV04Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw=ZIP.read_bytes();assert hashlib.sha256(raw).hexdigest()=='dc8c03d5a03556a5a5984a7f2c5f3b5da553d129aed566023ab63104d20c4ba0'
        with zipfile.ZipFile(ZIP) as z:
            assert z.testzip() is None
            cls.package=json.loads(z.read('builds-26.22-catalogo-mestre-v0.4.json'))
            cls.items=json.loads(z.read('items-16.22.1-rift.json'))
            cls.styles=json.loads(z.read('runes-cliente-16.22-normalizadas.json'))['styles']
        cls.champions=load_current()['champions']

    def test_validated_archived_package_and_revised_replacement(self):
        self.assertEqual(validate_package(self.package,self.champions,self.items,self.styles),self.package)
        stored=json.loads((ACTIVE/'builds-26.22-15944faa1ba531ee.json').read_text(encoding='utf-8'))
        active=validate_package(stored['package'],stored['champions'],stored['items'],stored['styles']);self.assertEqual(active,self.package)
        rows=active['builds'];self.assertEqual(len(rows),12);self.assertEqual(len({r['id'] for r in rows}),12)
        self.assertEqual(Counter((r['champion_id'],r['role']) for r in rows),EXPECTED)
        old=json.loads((ACTIVE/OLD).read_text(encoding='utf-8'))['package']
        self.assertTrue({r['id'] for r in old['builds']}.issubset({r['id'] for r in rows}))
        self.assertTrue(any(next(x for x in rows if x['id']==r['id'])!=r for r in old['builds']))
        self.assertTrue(all(r['patch']=='26.22' and r['win_rate'] is None and r['sample_games'] is None for r in rows))
        self.assertEqual(len(find_complete(active,84,'MID','RIFT')),2)
        self.assertEqual(len(find_complete(active,84,'TOP','RIFT')),2)
        self.assertEqual(find_complete(active,84,'JUNGLE','RIFT'),[])

    def test_restore_v03_in_isolated_directory(self):
        pointer=json.loads((ROOT/'.backups/20261105T160908Z/code/offline-data/build-patches/current.json').read_text(encoding='utf-8'))
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d);shutil.copy2(ACTIVE/OLD,folder/OLD)
            (folder/'current.json').write_text(json.dumps(pointer),encoding='utf-8')
            original=load_package(folder);self.assertEqual(len(original['builds']),8)
            import_package(self.package,self.champions,self.items,self.styles,folder)
            self.assertEqual(len(load_package(folder)['builds']),12)
            (folder/'current.json').write_text(json.dumps(pointer),encoding='utf-8')
            self.assertEqual(load_package(folder),original)

    def test_akali_preview_and_icon_requests_without_external_work(self):
        app=CoachApp.__new__(CoachApp);app.complete_builds=self.package;app.offline_builds=load_current()
        app.preparation=Mock();app.preparation.search.side_effect=PreparationError('offline')
        app.preparation.cache_status.return_value={};app.item_assets=Mock();app.preparation_client=Mock(return_value={})
        with patch('socket.socket',side_effect=AssertionError('rede')):
            for role in ('MID','TOP'):
                p=app.preparation_search({'champion_id':84,'role':role})['preview']
                self.assertEqual(len(p['complete_builds']),2)
                expected={x for row in p['complete_builds'] for group in row['items'].values() for x in group}
                queued=set(app.item_assets.request.call_args.args[0]);self.assertTrue(expected.issubset(queued))
                self.assertTrue(all(len(r['runes'])==9 for r in p['complete_builds']))
        app.preparation.apply.assert_not_called()

if __name__=='__main__':unittest.main()
