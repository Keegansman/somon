"""Validação do catálogo real importado; não aciona cliente ou rede."""
import copy,json,tempfile,unittest
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
from build_packages import validate_package,load_package,import_package,find_complete
from offline_builds import load_current
from server import CoachApp

ROOT=Path(__file__).resolve().parents[1]
INPUT=ROOT/'.work/rb_m09c'
ACTIVE=ROOT/'offline-data/build-patches'
EXPECTED={(56,'JUNGLE'):2,(106,'JUNGLE'):1,(82,'TOP'):1,(103,'MID'):2,(222,'ADC'):1,(412,'SUPPORT'):1}

class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.package=json.loads((INPUT/'builds-26.22-lote01-editorial.json').read_text(encoding='utf-8'))
        cls.items=json.loads((INPUT/'items-16.22.1-rift.json').read_text(encoding='utf-8'))
        cls.styles=json.loads((INPUT/'runes-cliente-16.22-normalizadas.json').read_text(encoding='utf-8'))['styles']
        cls.champions=load_current()['champions']

    def test_archived_import_and_counts_are_exact_and_editorial(self):
        self.assertEqual(validate_package(self.package,self.champions,self.items,self.styles),self.package)
        archived=json.loads((ACTIVE/'builds-26.22-fdf417ee1a309810.json').read_text(encoding='utf-8'))
        self.assertEqual(validate_package(archived['package'],archived['champions'],archived['items'],archived['styles']),self.package)
        self.assertEqual(Counter((r['champion_id'],r['role']) for r in self.package['builds']),EXPECTED)
        self.assertEqual(len({r['id'] for r in self.package['builds']}),8)
        self.assertTrue(all(r['style'].startswith('Editorial:') and r['sample_games'] is None and r['win_rate'] is None for r in self.package['builds']))
        for (champion,role), count in EXPECTED.items():
            self.assertEqual(len(find_complete(self.package,champion,role,'RIFT')),count)
            self.assertFalse(find_complete(self.package,champion,role,'ARAM'))

    def test_import_and_restore_previous_package_in_temporary_directory(self):
        earlier=copy.deepcopy(self.package);earlier['patch']='26.21'
        for row in earlier['builds']:row['patch']='26.21'
        with tempfile.TemporaryDirectory() as d:
            import_package(earlier,self.champions,self.items,self.styles,d)
            pointer=(Path(d)/'current.json').read_bytes()
            import_package(self.package,self.champions,self.items,self.styles,d)
            self.assertEqual(load_package(d),self.package)
            (Path(d)/'current.json').write_bytes(pointer)
            self.assertEqual(load_package(d),earlier)

    def test_prepares_item_icons_without_client_calls_or_writes(self):
        icons=Mock(); app=SimpleNamespace(item_assets=icons)
        preview={'item_builds':[],'complete_builds':find_complete(self.package,56,'JUNGLE','RIFT')}
        with patch('socket.socket',side_effect=AssertionError('rede')):
            CoachApp._prepare_preview_item_icons(app,preview)
        requested=icons.request.call_args.args[0]
        self.assertTrue({1102,2031,6698,6696,3111,6699,3047}.issubset(requested))
        self.assertEqual(len(requested),len(set(requested)))
        self.assertLessEqual(len(requested),32)

    def test_independent_catalog_not_replaced(self):
        old=load_current();self.assertEqual((len(old['champions']),len(old['builds'])),(173,280))
        self.assertEqual(old['source_trend_version'],'16.21')

    def test_search_provides_local_cards_when_independent_source_is_unavailable(self):
        from preparation import PreparationError
        app=CoachApp.__new__(CoachApp)
        app.complete_builds=self.package
        app.offline_builds=load_current()
        app.preparation=Mock()
        app.preparation.search.side_effect=PreparationError('offline')
        app.preparation.cache_status.return_value={}
        app.item_assets=Mock()
        app.preparation_client=Mock(return_value={})
        for (champion,role), count in EXPECTED.items():
            response=app.preparation_search({'champion_id':champion,'role':role})
            self.assertEqual(len(response['preview']['complete_builds']),count)
            self.assertEqual(response['preview']['rune_pages'],[])
            self.assertEqual(response['preview']['item_builds'],[])
        app.preparation.apply.assert_not_called()

if __name__=='__main__':unittest.main()
