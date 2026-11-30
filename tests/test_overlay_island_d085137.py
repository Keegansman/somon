"""Deterministic animation, GDI ownership, content height and local icon tests."""
import ctypes
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import overlay
import overlay_worker as worker
import test_overlay as fixtures


class IslandTests(unittest.TestCase):
    def test_entry_hold_exit_and_time_progress_respect_original_duration(self):
        frames = [worker._notice_frame(t, 3) for t in (0, .09, .18, 1.5, 2.84, 2.92, 3, 4)]
        self.assertEqual(frames[0], (1, -50, 1))
        self.assertEqual(frames[1][0], 1)
        self.assertEqual(frames[2][:2], (1, 0))
        self.assertEqual(frames[3], (1, 0, .5))
        self.assertEqual(frames[5][0], 1)
        self.assertEqual(frames[6], (0, -50, 0))
        self.assertEqual(frames[7], (0, -50, 0))
        self.assertTrue(all(0 <= a <= 1 and -50 <= y <= 0 and 0 <= p <= 1 for a,y,p in frames))

    def test_reduced_motion_has_no_fade_or_translation_and_still_expires(self):
        self.assertEqual(worker._notice_frame(0, 3, True), (1, 0, 1))
        self.assertEqual(worker._notice_frame(1.5, 3, True), (1, 0, .5))
        self.assertEqual(worker._notice_frame(3, 3, True), (0, 0, 0))

    def test_category_colors_include_enemy_milestone(self):
        for kind,title,color in [('gold','','F5B301'),('objectives','','29D3FF'),('health','','FA8C96'),('milestones','Adversário de rota','FA8C96'),('milestones','Vantagem','53D9AC')]:
            self.assertEqual(worker._notice_accent(kind,title), color)

    def test_purchase_width_one_two_three_and_monitor_bounds(self):
        rect=ctypes.wintypes.RECT(-1920,0,0,1080)
        for scale in (1,1.25,1.5,2):
            for count,logical in [(1,60),(2,114),(3,168)]:
                left,top,width,height=worker._purchase_bounds(rect,scale,count)
                self.assertEqual(width,round(logical*scale))
                self.assertEqual(height,round(56*scale))
                self.assertGreaterEqual(left,rect.left)
                self.assertLessEqual(top+height,rect.bottom)

    def region_window(self):
        window=worker._WindowsOverlay.__new__(worker._WindowsOverlay)
        window.hwnd=1;window.scale=1
        window._notch_region=Mock(return_value=123)
        window.user32=SimpleNamespace(SetWindowRgn=Mock(return_value=1))
        window.gdi32=SimpleNamespace(CreateRoundRectRgn=Mock(return_value=123),CreatePolygonRgn=Mock(return_value=123),CreateRectRgn=Mock(return_value=124),CombineRgn=Mock(return_value=2),DeleteObject=Mock())
        return window

    def test_rounded_regions_transfer_ownership_or_cleanup_on_failure(self):
        window=self.region_window()
        window._set_round_region(440,114)
        window._notch_region.assert_called_once()
        window.gdi32.DeleteObject.assert_not_called()
        window.gdi32.DeleteObject.reset_mock()
        window._set_round_region(244,62,purchase=True)
        window.gdi32.CreateRoundRectRgn.assert_called_with(0,0,245,63,24,24)
        window._set_round_region(400,300,unified=True)
        window.user32.SetWindowRgn.assert_called_with(1,None,True)
        window.user32.SetWindowRgn.return_value=0
        window._region_key=None
        with self.assertRaises(OSError):window._set_round_region(244,62,purchase=True)
        window.gdi32.DeleteObject.assert_called_with(123)

    def test_animation_uses_configured_opacity_noactivate_and_resumes_after_expiry(self):
        window=fixtures.OverlayWorkerProtocolTests().purchase_window()
        window._notice_anchor=(100,50,440,114);window._notice_monitor_top=0
        window._notice_started=10;window._notice_duration=3;window.deadline=13;window.scale=1
        window.packet={'type':'notify','transparency':40};window.reduce_motion=False
        window.user32.SetWindowPos=Mock(return_value=True)
        window.user32.InvalidateRect=Mock();window.user32.KillTimer=Mock()
        window._resume_purchase=Mock()
        with patch.object(worker.time,'monotonic',return_value=10.09):window._animate_notice()
        window.user32.SetLayeredWindowAttributes.assert_not_called()
        window._set_round_region.assert_not_called()
        self.assertEqual(window.user32.SetWindowPos.call_args.args[-1],0x0015)
        with patch.object(worker.time,'monotonic',return_value=13):window._animate_notice()
        self.assertIsNone(window.packet)
        window.user32.KillTimer.assert_called_with(1,worker.ANIMATION_TIMER)
        window._resume_purchase.assert_called_once()

    def test_preview_uses_only_existing_safe_local_icons(self):
        with tempfile.TemporaryDirectory() as directory:
            for identifier in (1036,1028):
                Path(directory,f'item-{identifier}-0123456789abcdef.png').write_bytes(fixtures.small_png())
            Path(directory,'item-3044-invalid.png').write_bytes(b'bad')
            service=overlay.WindowsOverlay(enabled=False,item_icon_dir=directory)
            service._enabled=True;service._status['available']=True
            try:
                with patch.object(overlay.threading,'Timer'):
                    service.preview_purchase(service._layout('purchase'),'primary')
                items=service._purchase_pending['items']
                self.assertEqual([i['item_id'] for i in items],[1036,1028,3044])
                self.assertEqual(worker._icon_path(Path(directory),items[0]).name,items[0]['icon_ref'])
                self.assertIsNone(items[2]['icon_ref'])
            finally:service.close()

    def test_round_background_restores_and_releases_gdi_objects(self):
        window=self.region_window()
        window.gdi32.CreateSolidBrush=Mock(return_value=10);window.gdi32.CreatePen=Mock(return_value=11)
        window.gdi32.SelectObject=Mock(side_effect=[1,2,11,10]);window.gdi32.RoundRect=Mock(return_value=True)
        window._round_background(1,ctypes.wintypes.RECT(0,0,440,114),'29D3FF')
        self.assertEqual([call.args[0] for call in window.gdi32.DeleteObject.call_args_list],[11,10])

    @unittest.skipUnless(os.name == 'nt', 'Native window APIs require Windows')
    def test_hidden_native_regions_content_heights_and_fade_alpha(self):
        window=worker._WindowsOverlay(worker._Inbox(),self_test=True)
        try:
            window.create()
            for count in (1,2,3):
                packet={'type':'purchase','id':'hidden','created_at':worker.time.time(),'gold':1250,
                        'items':worker._purchase_items([fixtures.purchase_item() for _ in range(count)]),'transparency':20}
                window._set_purchase(packet)
                rect=ctypes.wintypes.RECT()
                self.assertTrue(window.user32.GetClientRect(window.hwnd,ctypes.byref(rect)))
                self.assertEqual(rect.bottom,round(worker.PURCHASE_HEIGHT*window.scale))
                self.assertFalse(window.user32.IsWindowVisible(window.hwnd))
            # Inspect the real rounded HRGN; its corner must be outside the window.
            create=window.gdi32.CreateRectRgn
            create.argtypes=[ctypes.c_int]*4;create.restype=ctypes.wintypes.HRGN
            get=window.user32.GetWindowRgn
            get.argtypes=[ctypes.wintypes.HWND,ctypes.wintypes.HRGN];get.restype=ctypes.c_int
            inside=window.gdi32.PtInRegion
            inside.argtypes=[ctypes.wintypes.HRGN,ctypes.c_int,ctypes.c_int];inside.restype=ctypes.wintypes.BOOL
            region=create(0,0,0,0)
            try:
                self.assertGreater(get(window.hwnd,region),0)
                self.assertFalse(inside(region,0,0))
                self.assertTrue(inside(region,rect.right//2,rect.bottom//2))
            finally:window.gdi32.DeleteObject(region)
            window._apply_notice_alpha({'transparency':40},.5)
            key,alpha,flags=ctypes.wintypes.DWORD(),ctypes.wintypes.BYTE(),ctypes.wintypes.DWORD()
            self.assertTrue(window.user32.GetLayeredWindowAttributes(window.hwnd,ctypes.byref(key),ctypes.byref(alpha),ctypes.byref(flags)))
            self.assertEqual(alpha.value,round(153*.5))
            self.assertFalse(window.user32.IsWindowVisible(window.hwnd))
        finally:window.close()


if __name__=='__main__':unittest.main()
