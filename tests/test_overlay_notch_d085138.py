"""Classic notch geometry, rendering and monitor-edge animation regressions."""
import ctypes
import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import overlay_worker as worker
import test_overlay as fixtures


class NotchTests(unittest.TestCase):
    def test_full_height_slide_in_and_out_with_reduced_motion(self):
        for height in (54,60,90,120):
            self.assertEqual(worker._notice_frame(0,3,height=height),(1,-height,1))
            self.assertEqual(worker._notice_frame(.16,3,height=height)[:2],(1,0))
            self.assertEqual(worker._notice_frame(3,3,height=height),(0,-height,0))
            entry=worker._notice_frame(.08,3,height=height)
            exit=worker._notice_frame(2.92,3,height=height)
            self.assertAlmostEqual(entry[1],exit[1])
            self.assertTrue(-height < entry[1] < 0)
            self.assertEqual(worker._notice_frame(0,3,True,height=height),(1,0,1))

    def test_notch_border_is_above_client_top_and_gdi_objects_are_released(self):
        window=worker._WindowsOverlay.__new__(worker._WindowsOverlay)
        window.scale=1
        window.gdi32=SimpleNamespace(CreateSolidBrush=Mock(return_value=10),CreatePen=Mock(return_value=11),
            SelectObject=Mock(),RoundRect=Mock(return_value=True),DeleteObject=Mock())
        window._round_background(1,ctypes.wintypes.RECT(0,0,348,60),'29D3FF')
        window.gdi32.RoundRect.assert_called_once_with(1,0,-32,348,60,32,32)
        self.assertEqual(window.gdi32.DeleteObject.call_count,2)
        window._round_background(1,ctypes.wintypes.RECT(0,0,244,62),'184A6B',purchase=True)
        window.gdi32.RoundRect.assert_called_with(1,0,0,244,62,24,24)

    def test_slide_moves_from_selected_monitor_top_and_clips_overhang(self):
        window=fixtures.OverlayWorkerProtocolTests().purchase_window()
        window.packet={'type':'notify','transparency':40};window.scale=1
        window._notice_started=10;window._notice_duration=3;window.deadline=13
        window._notice_anchor=(-900,-1080,348,60);window.reduce_motion=False
        window.user32.SetWindowPos=Mock(return_value=True);window.user32.InvalidateRect=Mock()
        for t in (10,10.08,10.16,12.92):
            with patch.object(worker.time,'monotonic',return_value=t):window._animate_notice()
            _,_,left,top,width,height,flags=window.user32.SetWindowPos.call_args.args
            self.assertEqual((left,width,height,flags),(-900,348,60,0x0015))
            self.assertGreaterEqual(top,-1140);self.assertLessEqual(top,-1080)
            window._set_round_region.assert_not_called()
            window.user32.SetLayeredWindowAttributes.assert_not_called()

    def test_compact_text_has_two_single_lines_without_brand_label(self):
        window=worker._WindowsOverlay.__new__(worker._WindowsOverlay)
        class Paint(ctypes.Structure):_fields_=[('dummy',ctypes.c_int)]
        window.PAINTSTRUCT=Paint;window.scale=1;window.fonts=[1,2,3]
        window.packet={'type':'notify','kind':'objectives','title':'Dragão em ~45s','body':'Prepare visão e onda.'}
        window._notice_started=10;window._notice_duration=3
        def client(hwnd,pointer):pointer._obj.right=348;pointer._obj.bottom=60
        window.user32=SimpleNamespace(BeginPaint=Mock(return_value=1),GetClientRect=Mock(side_effect=client),EndPaint=Mock())
        window.gdi32=SimpleNamespace(SetBkMode=Mock())
        window._text=Mock();window._fill=Mock();window._round_background=Mock()
        with patch.object(worker.time,'monotonic',return_value=11):window._paint_content(1,ctypes.wintypes.RECT(0,0,348,60))
        self.assertEqual([call.args[1] for call in window._text.call_args_list],['Dragão em ~45s','Prepare visão e onda.'])
        for call in window._text.call_args_list:
            rect=call.args[2]
            self.assertEqual((rect.left,rect.right),(18,330))
            self.assertTrue(call.args[-1] & 0x10)  # DT_WORDBREAK
            self.assertFalse(call.args[-1] & 0x8000)  # no ellipsis
        self.assertEqual(window._fill.call_args.args[-1],'29D3FF')

    @unittest.skipUnless(os.name=='nt','Native GDI test requires Windows')
    def test_hidden_native_concave_shoulders_bottom_rounding_and_top_anchor(self):
        window=worker._WindowsOverlay(worker._Inbox(),self_test=True)
        try:
            window.create()
            window._show({'type':'notify','title':'Teste','body':'Sem exibição.','kind':'test','monitor':'primary',
                          'layout':{'x':.2,'y':.6,'w':.3,'h':.2,'visible':True}})
            monitor=window.MONITORINFO();monitor.cbSize=ctypes.sizeof(monitor)
            self.assertTrue(window.user32.GetMonitorInfoW(window._select_monitor('primary'),ctypes.byref(monitor)))
            rect=ctypes.wintypes.RECT();window.user32.GetWindowRect(window.hwnd,ctypes.byref(rect))
            self.assertEqual(rect.top,monitor.rcMonitor.top)
            self.assertGreaterEqual(rect.right-rect.left,round(260*window.scale))
            self.assertLessEqual(rect.right-rect.left,round(480*window.scale))
            self.assertGreaterEqual(rect.bottom-rect.top,round(50*window.scale))
            get=window.user32.GetWindowRgn;get.argtypes=[ctypes.wintypes.HWND,ctypes.wintypes.HRGN];get.restype=ctypes.c_int
            inside=window.gdi32.PtInRegion;inside.argtypes=[ctypes.wintypes.HRGN,ctypes.c_int,ctypes.c_int];inside.restype=ctypes.wintypes.BOOL
            region=window.gdi32.CreateRectRgn(0,0,0,0)
            try:
                self.assertGreater(get(window.hwnd,region),0)
                width,height=rect.right-rect.left,rect.bottom-rect.top
                self.assertTrue(inside(region,round(6*window.scale),0));self.assertTrue(inside(region,width-round(6*window.scale),0))
                self.assertFalse(inside(region,0,height-1));self.assertFalse(inside(region,width-1,height-1))
                self.assertTrue(inside(region,width//2,height-2))
                # Concave shoulders taper from the screen edge into the body.
                self.assertFalse(inside(region,0,round(12*window.scale)))
                self.assertTrue(inside(region,round(14*window.scale),round(12*window.scale)))
            finally:window.gdi32.DeleteObject(region)
            self.assertFalse(window.user32.IsWindowVisible(window.hwnd))
        finally:window.close()


if __name__=='__main__':unittest.main()
