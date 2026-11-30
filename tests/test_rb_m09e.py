"""Catálogo real; sem usar rede, cliente LoL ou dados pessoais."""
import hashlib,json,tempfile,unittest,zipfile,shutil
from collections import Counter
from pathlib import Path
from unittest.mock import patch
from build_packages import validate_package,load_package,import_package
from offline_builds import load_current

ROOT=Path(__file__).resolve().parents[1]
ZIP=ROOT/'.work/catalogo_v05/LOL_Companion_Catalogo_v0_5.zip'
ACTIVE=ROOT/'offline-data/build-patches'
OLD='builds-26.22-15944faa1ba531ee.json'

class CatalogV05Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        assert hashlib.sha256(ZIP.read_bytes()).hexdigest()=='3591cf7e8ecf0d0db462962e0f0b836e578e66622eef0d92482ff200b1626c50'
        with zipfile.ZipFile(ZIP) as z:
            assert z.testzip() is None
            cls.package=json.loads(z.read('builds-26.22-catalogo-mestre-v0.5.json'))
            cls.items=json.loads(z.read('items-16.22.1-rift.json'))
            cls.styles=json.loads(z.read('runes-cliente-16.22-normalizadas.json'))['styles']
            cls.doc=z.read('CATALOGO_MESTRE_v0_5.md').decode('utf-8-sig')
            cls.delta=json.loads(z.read('delta-v0.4-v0.5.json'))
            cls.coverage=json.loads(z.read('cobertura-v0.5.json'))
        cls.champions=load_current()['champions']

    def test_validated_archived_integrity_and_coverage(self):
        with patch('socket.socket',side_effect=AssertionError('rede')):
            self.assertEqual(validate_package(self.package,self.champions,self.items,self.styles),self.package)
            archived=json.loads((ACTIVE/'builds-26.22-19a7d6c868fd0e1f.json').read_text(encoding='utf-8'))
            self.assertEqual(validate_package(archived['package'],archived['champions'],archived['items'],archived['styles']),self.package)
        rows=self.package['builds']
        self.assertEqual(len(rows),111);self.assertEqual(len({r['id'] for r in rows}),111)
        self.assertEqual(len({r['champion_id'] for r in rows}),57)
        self.assertEqual(len({(r['champion_id'],r['role']) for r in rows}),58)
        self.assertEqual(set(r['role'] for r in rows),{'TOP','JUNGLE','MID','ADC','SUPPORT'})
        self.assertTrue(all(r['patch']=='26.22' and r['win_rate'] is None and r['sample_games'] is None for r in rows))
        old=json.loads((ACTIVE/OLD).read_text(encoding='utf-8'))['package']
        byid={r['id']:r for r in rows};self.assertTrue(all(byid.get(r['id'])==r for r in old['builds']))
        self.assertEqual(len(self.delta['added_build_ids']),99);self.assertEqual(len(self.delta['review_priority']),13)

    def test_provenance_samples_in_all_five_roles(self):
        names=[('Camille','TOP','26.20'),('Darius','TOP','26.21'),('Lee Sin','JUNGLE','26.22'),('Zed','MID','26.20'),('Sivir','ADC','26.21'),('Nautilus','SUPPORT','26.20')]
        lines=self.doc.splitlines()
        for champion,role,version in names:
            rows=[s.split('|') for s in lines if s.startswith('| '+champion+' |') and s.split('|')[2].strip()==role]
            self.assertEqual(len(rows),1);self.assertIn(version,rows[0][5])
        self.assertEqual(self.coverage['source_patch_audit'],{'26.22':20,'26.21':19,'26.20':11})
        stored=(ACTIVE/'metadata-v0.5/CATALOGO_MESTRE_v0_5.md').read_bytes().decode('utf-8-sig')
        self.assertEqual(stored,self.doc)

    def test_reimport_and_restore_v04_isolated(self):
        backup=ROOT/'.backups/20261105T162807Z/code/offline-data/build-patches'
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp);shutil.copy2(backup/'current.json',folder/'current.json');shutil.copy2(backup/OLD,folder/OLD)
            before=load_package(folder);self.assertEqual(len(before['builds']),12)
            import_package(self.package,self.champions,self.items,self.styles,folder);self.assertEqual(load_package(folder),self.package)
            shutil.copy2(backup/'current.json',folder/'current.json');self.assertEqual(load_package(folder),before)

if __name__=='__main__':unittest.main()
