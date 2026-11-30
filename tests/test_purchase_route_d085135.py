import copy
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from ctypes import wintypes

from overlay import WindowsOverlay
from overlay_worker import _parse_packet, _purchase_items, _WindowsOverlay, PURCHASE_SIZE
from purchase_guide import PurchaseGuide
from server import CoachApp
from test_purchase_guide import FakeClient, item, snapshot, own
from test_overlay import purchase_item


class RouteTests(unittest.TestCase):
    def setUp(self):
        self.client=FakeClient();self.guide=PurchaseGuide(self.client);self.guide.load_catalog()
        self.guide.set_build(238,'MID',{'core_ids':[300,200,700,600]},'Zed')
        self.client.calls.clear()

    def test_three_following_targets_in_order_without_duplicate_component_credit(self):
        snap=snapshot(gold=1000,items=[own(100)]);before=copy.deepcopy(snap)
        result=self.guide.status(snap)
        self.assertEqual([r['id'] for r in result['route']],[300,200,700])
        self.assertEqual([r['remaining_cost'] for r in result['route']],[1650,1000,450])
        self.assertEqual(snap,before);self.assertEqual(self.client.calls,[])

    def test_completed_items_skip_and_missing_future_recipe_stops_honestly(self):
        result=self.guide.status(snapshot(items=[own(700)]))
        self.assertEqual([r['id'] for r in result['route']],[300,200,600])
        with self.guide._lock:self.guide._catalog.pop(200)
        # The first item also needs 200, so its guide becomes unavailable.
        self.assertFalse(self.guide.status(snapshot())['available'])
        self.guide.set_build(238,'MID',{'core_ids':[600,200,700]},'Zed')
        result=self.guide.status(snapshot());self.assertEqual([r['id'] for r in result['route']],[600])

    def test_no_route_for_unavailable_complete_or_wrong_context(self):
        for values in [dict(mode='demo'),dict(paused=True),dict(fresh=False)]:
            self.assertFalse(self.guide.status(snapshot(),**values).get('route'))
        self.assertFalse(self.guide.status(snapshot(champion='Ahri')).get('route'))
        self.assertFalse(self.guide.status(snapshot(items=[own(300),own(700,1),own(600,2)])).get('route'))

    def test_overlay_payload_preserves_recipe_order_and_inventory_credit(self):
        app = CoachApp.__new__(CoachApp)
        app.item_assets = Mock()
        app.item_assets.file_ref.side_effect = lambda item_id: f'item-{item_id}-0123456789abcdef.png'
        overlay = WindowsOverlay(enabled=False)
        self.addCleanup(overlay.close)
        overlay._enabled = True
        overlay._status['available'] = True
        self.client.items.append(item(301, 250, 1750, [100, 101, 600, 700]))
        self.assertTrue(self.guide.load_catalog())
        cases = [
            ([], [200, 100, 100, 300], [1000, 350, 350, 2000]),
            ([own(100)], [200, 100, 300], [1000, 350, 1650]),
            ([own(200), own(100, 1)], [100, 300], [350, 650]),
            ([own(200), own(100, 1), own(100, 2)], [300], [300]),
            ([], [100, 101, 600, 700, 301], [350, 400, 300, 450, 1750]),
        ]
        for inventory, identifiers, costs in cases:
            with self.subTest(missing_components=len(identifiers) - 1):
                self.guide.set_build(238, 'MID', {'core_ids': [identifiers[-1]]}, 'Zed')
                result = self.guide.status(snapshot(gold=350, items=inventory))
                self.assertTrue(overlay.show_purchase(result['gold'], app._purchase_overlay_items(result)))
                items = _parse_packet(json.dumps(overlay._purchase_pending))['items']
                self.assertEqual([step['item_id'] for step in items], identifiers)
                self.assertEqual([step['cost'] for step in items], costs)
                self.assertEqual([step['affordable'] for step in items], [cost <= 350 for cost in costs])
                self.assertEqual(items[-1]['icon_ref'], f'item-{identifiers[-1]}-0123456789abcdef.png')
                self.assertTrue(all(not step['owned'] and 'name' not in step for step in items))


class ProtocolAndPaintTests(unittest.TestCase):
    def test_legacy_derivation_and_new_aliases(self):
        old=_purchase_items([purchase_item(cost=1000,missing_gold=350,affordable=False)])[0]
        self.assertAlmostEqual(old['progress'],.65);self.assertEqual(old['item_id'],old['id'])
        packet=purchase_item();packet.pop('id');packet.update(item_id=1001,slot_blocked=True)
        self.assertTrue(_purchase_items([packet])[0]['needs_slot'])

    def test_bad_progress_aliases_and_spoofed_paths_fail_closed(self):
        for progress in [-.1,1.1,float('nan'),float('inf'),True,'0.5',None,.5]:
            with self.subTest(progress=progress),self.assertRaises(ValueError):
                _purchase_items([purchase_item(progress=progress)])
        for changes in [dict(item_id=True),dict(item_id=2000),dict(slot_blocked='yes'),dict(slot_blocked=True,needs_slot=False)]:
            with self.subTest(changes=changes),self.assertRaises(ValueError):_purchase_items([purchase_item(**changes)])
        self.assertIsNone(_purchase_items([purchase_item(icon_ref='../unsafe.png')])[0]['icon_ref'])

    def test_horizontal_icon_geometry_at_multiple_dpi(self):
        items=_purchase_items([purchase_item(),purchase_item(id=2,cost=1000,missing_gold=350,affordable=False),purchase_item(id=3,needs_slot=True)])
        for scale in [1,1.25,1.5,2]:
            window=_WindowsOverlay.__new__(_WindowsOverlay);window.scale=scale;window.fonts=[1,2,3]
            window.packet={'gold':650,'items':items};window.gdi32=SimpleNamespace(SetBkMode=Mock())
            window._text=Mock();window._draw_icon=Mock(return_value=True);window._fill=Mock()
            rect=wintypes.RECT(0,0,round(PURCHASE_SIZE[0]*scale),round(PURCHASE_SIZE[1]*scale));window._paint_purchase(1,rect)
            fills=window._fill.call_args_list
            icons=[c.args[2:] for c in window._draw_icon.call_args_list]
            self.assertEqual([x for x, _, _ in icons], [round(x*scale) for x in (16, 70, 124)])
            self.assertTrue(all(y==round(8*scale) for _, y, _ in icons))
            self.assertTrue(any(c.args[2]=='F5B301' for c in fills))
            for call in fills:
                bounds=call.args[1];self.assertTrue(0<=bounds.left<=bounds.right<=rect.right);self.assertTrue(0<=bounds.top<=bounds.bottom<=rect.bottom)
        self.assertEqual(PURCHASE_SIZE,(168,56))

    def test_native_preview_uses_all_three_states_and_expiration(self):
        service=WindowsOverlay(enabled=False);captured=[]
        service.show_purchase=lambda cash,items,**options:captured.append((cash,_purchase_items(items),options)) or True
        with patch('overlay.threading.Timer') as timer:
            self.assertTrue(service.preview_purchase({'x':0,'y':0,'w':.2,'h':.2,'visible':True},'primary'))
            cash,items,options=captured[0];self.assertEqual(cash,650);self.assertEqual(len(items),3)
            self.assertTrue(items[0]['owned']);self.assertTrue(items[1]['affordable']);self.assertFalse(items[2]['affordable'])
            self.assertTrue(options['preview']);self.assertEqual(timer.call_args.args[0],6)
            timer.return_value.start.assert_called_once()
        service.close()


if __name__=='__main__':unittest.main()
