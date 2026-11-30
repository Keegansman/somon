import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from build_packages import validate_package,import_package,load_package,find_complete
from offline_builds import load_current

CHAMPIONS=[{'id':1,'key':'Annie','name':'Annie'}]
ITEMS=[{'id':i} for i in range(1,25)]
STYLES=[{'id':8000,'allowed_sub_styles':[8100],'slots':[{'perks':[i]} for i in [1,2,3,4,7,8,9]]},
        {'id':8100,'allowed_sub_styles':[8000],'slots':[{'perks':[i]} for i in [11,5,6,12,13,14,15]]}]
def row(n):
    return {'id':'teste'+str(n),'champion_id':1,'role':'MID','mode':'RIFT','name':'Fixture '+str(n),'style':'Teste',
            'primary':8000,'secondary':8100,'runes':[1,2,3,4,5,6,7,8,9],
            'items':{'starter':[1],'core':[2,3,n+5],'boots':[4],'complement':[5],'situational':[]},
            'source':'Fixture simulada','patch':'16.21','win_rate':None,'sample_games':None,'purchase_order':[], 'order_basis':None}
def package(count=1): return {'schema':1,'patch':'16.21','builds':[row(i) for i in range(count)]}

class PackageTests(unittest.TestCase):
    def test_many_distinct_builds_and_offline(self):
        with patch('socket.socket',side_effect=AssertionError('rede')):
            p=validate_package(package(6),CHAMPIONS,ITEMS,STYLES)
            self.assertEqual(len(find_complete(p,1,'MID','RIFT')),6)
            self.assertEqual(find_complete(p,1,'TOP','RIFT'),[])
            self.assertEqual(len(load_current()['champions']),173)
            self.assertEqual(len(load_current()['builds']),280)
    def test_invalid_and_duplicates_rejected(self):
        for mutate in (lambda p:p['builds'][0]['items']['core'].append(999),
                       lambda p:p['builds'][0]['runes'].__setitem__(0,999),
                       lambda p:p['builds'][0].update(champion_id=999),
                       lambda p:p['builds'][0].update(patch='16.20'),
                       lambda p:p['builds'].append(copy.deepcopy(p['builds'][0])),
                       lambda p:p['builds'][0].update(win_rate=54,sample_games=None)):
            p=package();mutate(p)
            with self.assertRaises(ValueError): validate_package(p,CHAMPIONS,ITEMS,STYLES)
    def test_import_update_failure_and_corruption(self):
        with tempfile.TemporaryDirectory() as d:
            first=import_package(package(1),CHAMPIONS,ITEMS,STYLES,d)
            self.assertEqual(len(load_package(d)['builds']),1)
            second=import_package(package(2),CHAMPIONS,ITEMS,STYLES,d)
            self.assertNotEqual(first,second); self.assertTrue((Path(d)/first).exists())
            with self.assertRaises(ValueError): import_package(package(30),CHAMPIONS,ITEMS,STYLES,d)
            self.assertEqual(len(load_package(d)['builds']),2)
            with patch('build_packages.os.replace', side_effect=OSError('fixture: falha de gravação')):
                with self.assertRaises(OSError): import_package(package(3),CHAMPIONS,ITEMS,STYLES,d)
            self.assertEqual(len(load_package(d)['builds']),2)
            (Path(d)/second).write_text('{}',encoding='utf-8')
            self.assertIsNone(load_package(d))

    def test_offline_preview_uses_only_complete_local_rows(self):
        from server import CoachApp
        from types import SimpleNamespace
        app=SimpleNamespace(complete_builds=package(6), offline_builds={'champions':CHAMPIONS})
        preview=CoachApp._complete_build_preview(app,1,'MID','RIFT')
        self.assertEqual(len(preview['complete_builds']),6)
        self.assertEqual(preview['rune_pages'],[])
        self.assertEqual(preview['item_builds'],[])
        missing=CoachApp._complete_build_preview(app,1,'TOP','RIFT')
        self.assertEqual(missing['complete_builds'],[])
        self.assertIn('não impede jogar', missing['editorial_message'])

if __name__=='__main__': unittest.main()
