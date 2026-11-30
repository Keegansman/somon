"""Testes locais; recomendações usadas abaixo são apenas fixtures sintéticas."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from build_packages import validate_package, import_package, load_package
from offline_builds import load_current
from tools.export_rift_items import filter_items

BASE=Path(__file__).resolve().parents[1]
SOURCE=BASE/'.work/item-16.22.1-source.json'
RUNES=BASE/'.work/export_runes_16_22/runes-cliente-16.22-normalizadas.json'

class RiftItemsTests(unittest.TestCase):
    def test_filter_respects_default_store_and_excludes_unavailable(self):
        item=lambda maps=True, purch=True, **more: {'name':'Fixture', 'maps':{'11':maps},'gold':{'purchasable':purch},**more}
        data={'type':'item','version':'16.22.1','basic':{'inStore':True},'data':{'1':item(),'2':item(False),'3':item(purch=False),'4':item(inStore=False),'5':item(hideFromAll=True),'bad':item(),'6':item(inStore=True)}}
        self.assertEqual([r['id'] for r in filter_items(data,'16.22.1')],[1,6])
        with self.assertRaises(ValueError): filter_items(data,'16.22.2')
        data['basic']['inStore']=False
        self.assertEqual([r['id'] for r in filter_items(data,'16.22.1')],[6])

    @unittest.skipUnless(SOURCE.is_file() and RUNES.is_file(), 'Dados locais oficiais não disponíveis')
    def test_real_catalogs_and_synthetic_complete_builds(self):
        source=json.loads(SOURCE.read_text(encoding='utf-8-sig'))
        items=filter_items(source,'16.22.1'); ids={x['id'] for x in items}
        self.assertEqual(len(items),253)
        self.assertIn(1001,ids); self.assertNotIn(1040,ids); self.assertNotIn(1501,ids)
        styles=json.loads(RUNES.read_text(encoding='utf-8'))['styles']
        champions=load_current()['champions']
        entry={'id':'fixture','champion_id':1,'role':'MID','mode':'RIFT','name':'Fixture de teste',
               'style':'Teste','primary':8400,'secondary':8100,
               'runes':[8437,8446,8429,8451,8126,8137,5008,5008,5011],
               'items':{'starter':[1001],'core':[1004],'boots':[1006],'complement':[1011],'situational':[]},
               'source':'Fixture de teste','patch':'16.22.1','win_rate':None,'sample_games':None,
               'purchase_order':[],'order_basis':None}
        doc={'schema':1,'patch':'16.22.1','builds':[entry]}
        self.assertEqual(validate_package(doc,champions,items,styles),doc)
        entry['runes'][6:]=[5008,5001,5001]
        self.assertEqual(validate_package(doc,champions,items,styles),doc)
        with tempfile.TemporaryDirectory() as directory:
            import_package(doc, champions, items, styles, directory)
            self.assertEqual(load_package(directory), doc)
        for position,invalid in [(6,5011),(7,5005),(8,5008),(1,8437),(5,8126)]:
            mutated=copy.deepcopy(doc);mutated['builds'][0]['runes'][position]=invalid
            with self.subTest(position=position), self.assertRaises(ValueError): validate_package(mutated,champions,items,styles)
        for missing in (1040,1501):
            mutated=copy.deepcopy(doc);mutated['builds'][0]['items']['core']=[missing]
            with self.subTest(item=missing), self.assertRaises(ValueError): validate_package(mutated,champions,items,styles)

if __name__=='__main__': unittest.main()
