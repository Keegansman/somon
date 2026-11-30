"""Stable-opacity animation, one-time geometry and buffered frame regressions."""
import ctypes
import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import overlay_worker as worker
import test_overlay as fixtures


class StableNotchTests(unittest.TestCase):
    def test_opacity_is_constant_and_motion_spans_full_height(self):
        for time in (0,.02,.08,.16,1,2.85,2.99):
            alpha,y,remaining=worker._notice_frame(time,3)
            self.assertEqual(alpha,1)
            self.assertTrue(-50 <= y <= 0)
        self.assertEqual(worker._notice_frame(0,3),(1,-50,1))
        self.assertEqual(worker._notice_frame(3,3),(0,-50,0))
        self.assertEqual(worker.NOTICE_SIZE,(300,50))

    def test_region_is_created_once_per_size_or_panel_kind(self):
        window=worker._WindowsOverlay.__new__(worker._WindowsOverlay)
        window.hwnd=1;window.scale=1
        window._notch_region=Mock(return_value=10)
        window.gdi32=SimpleNamespace(CreatePolygonRgn=Mock(return_value=10),CreateRoundRectRgn=Mock(return_value=11),DeleteObject=Mock())
        window.user32=SimpleNamespace(SetWindowRgn=Mock(return_value=1))
        for _ in range(50):window._set_round_region(300,50)
        window._notch_region.assert_called_once()
        window.user32.SetWindowRgn.assert_called_once()
        window.gdi32.DeleteObject.assert_not_called()
        window._set_round_region(450,75)
        self.assertEqual(window._notch_region.call_count,2)
        window._set_round_region(244,62,purchase=True)
        window.gdi32.CreateRoundRectRgn.assert_called_once_with(0,0,245,63,24,24)

    def test_animation_never_changes_region_alpha_or_size(self):
        window=fixtures.OverlayWorkerProtocolTests().purchase_window()
        window._notice_anchor=(500,0,300,50);window.scale=1
        window._notice_started=10;window._notice_duration=3;window.deadline=13
        window.packet={'type':'notify','transparency':35};window.reduce_motion=False
        window.user32.SetWindowPos=Mock(return_value=True);window.user32.InvalidateRect=Mock()
        for time in (10,10.02,10.08,10.16,12.9):
            with patch.object(worker.time,'monotonic',return_value=time):window._animate_notice()
        window._set_round_region.assert_not_called()
        window.user32.SetLayeredWindowAttributes.assert_not_called()
        for call in window.user32.SetWindowPos.call_args_list:
            self.assertEqual(call.args[-1],0x0015)  # NOSIZE, NOZORDER, NOACTIVATE

    def buffer_window(self):
        window=worker._WindowsOverlay.__new__(worker._WindowsOverlay)
        class Paint(ctypes.Structure):_fields_=[('unused',ctypes.c_int)]
        def bounds(hwnd,pointer):pointer._obj.right=300;pointer._obj.bottom=50
        window.PAINTSTRUCT=Paint
        window.user32=SimpleNamespace(BeginPaint=Mock(return_value=1),GetClientRect=Mock(side_effect=bounds),EndPaint=Mock())
        window.gdi32=SimpleNamespace(CreateCompatibleDC=Mock(return_value=2),CreateCompatibleBitmap=Mock(return_value=3),
            SelectObject=Mock(return_value=4),DeleteObject=Mock(),DeleteDC=Mock(),BitBlt=Mock(return_value=True))
        window._paint_content=Mock()
        return window

    def test_buffer_presents_complete_frame_once_then_releases_handles(self):
        window=self.buffer_window();events=[]
        window._paint_content.side_effect=lambda *_:events.append('draw')
        window.gdi32.BitBlt.side_effect=lambda *_:events.append('present') or True
        window._paint(1)
        self.assertEqual(events,['draw','present'])
        window._paint_content.assert_called_once()
        self.assertEqual(window._paint_content.call_args.args[0],2)
        window.gdi32.BitBlt.assert_called_once_with(1,0,0,300,50,2,0,0,0x00CC0020)
        window.gdi32.SelectObject.assert_any_call(2,4)
        window.gdi32.DeleteObject.assert_called_once_with(3)
        window.gdi32.DeleteDC.assert_called_once_with(2)
        window.user32.EndPaint.assert_called_once()

    def test_buffer_failure_never_presents_partial_frame_and_cleans_up(self):
        window=self.buffer_window();window._paint_content.side_effect=OSError('draw failed')
        with self.assertRaises(OSError):window._paint(1)
        window.gdi32.BitBlt.assert_not_called()
        window.gdi32.DeleteObject.assert_called_once_with(3)
        window.gdi32.DeleteDC.assert_called_once_with(2)
        window.user32.EndPaint.assert_called_once()

    def test_black_content_has_no_border_and_only_time_bar_is_colored(self):
        window=self.buffer_window();del window._paint_content
        window.packet={'type':'notify','kind':'gold','title':'Compra pronta','body':'Já pode comprar.'}
        window.scale=1;window.fonts=[1,2,3];window._notice_started=10;window._notice_duration=3
        window._fill=Mock();window._text=Mock();window._round_background=Mock();window.gdi32.SetBkMode=Mock()
        with patch.object(worker.time,'monotonic',return_value=11):window._paint_content(2,ctypes.wintypes.RECT(0,0,300,50))
        window._round_background.assert_not_called()
        self.assertEqual([call.args[-1] for call in window._fill.call_args_list],['05070A','252A31','F5B301'])
        self.assertEqual([call.args[-2] for call in window._text.call_args_list],['F5B301','E2EEF7'])

    @unittest.skipUnless(os.name=='nt','Native window APIs require Windows')
    def test_hidden_native_animation_keeps_alpha_region_and_gdi_count_stable(self):
        window=worker._WindowsOverlay(worker._Inbox(),self_test=True)
        try:
            window.create()
            window._show({'type':'notify','kind':'gold','title':'Teste','body':'Sem janela visível.','transparency':40})
            window.reduce_motion=False
            window._set_round_region=Mock(wraps=window._set_round_region)
            resources=window.user32.GetGuiResources
            resources.argtypes=[ctypes.wintypes.HANDLE,ctypes.wintypes.DWORD];resources.restype=ctypes.wintypes.DWORD
            process=window.kernel32.GetCurrentProcess
            process.argtypes=[];process.restype=ctypes.wintypes.HANDLE
            before=resources(process(),0)
            for index in range(30):
                with patch.object(worker.time,'monotonic',return_value=window._notice_started + index*.005):
                    window._animate_notice()
                    window._paint(window.hwnd)
                alpha,key,flags=ctypes.wintypes.BYTE(),ctypes.wintypes.DWORD(),ctypes.wintypes.DWORD()
                self.assertTrue(window.user32.GetLayeredWindowAttributes(window.hwnd,ctypes.byref(key),ctypes.byref(alpha),ctypes.byref(flags)))
                self.assertEqual(alpha.value,153)
                self.assertFalse(window.user32.IsWindowVisible(window.hwnd))
            window._set_round_region.assert_not_called()
            self.assertLessEqual(resources(process(),0),before+1)
            self.assertFalse(window.callback_failed)
        finally:window.close()


if __name__=='__main__':unittest.main()
