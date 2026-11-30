"""Text metrics, exact circular shoulders, comfortable preview duration."""
import copy
import ctypes
import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import overlay
import overlay_worker as worker
import test_overlay as fixtures
import test_server as server_tests


class AdaptiveNotchTests(unittest.TestCase):
    def test_wrap_preserves_every_character_and_never_inserts_ellipsis(self):
        text='Visão e objetivos ' + 'X'*120
        wrapped=worker._wrap_notice_text(text,30,len)
        self.assertTrue(all(len(line)<=30 for line in wrapped.splitlines()))
        self.assertEqual(''.join(wrapped.split()),''.join(text.split()))
        self.assertNotIn('...',wrapped)

    def test_measured_width_clamps_and_long_messages_wrap_without_loss(self):
        window=worker._WindowsOverlay.__new__(worker._WindowsOverlay)
        window.hwnd=1;window.scale=1;window.fonts=[1,2,3]
        window.user32=SimpleNamespace(GetDC=Mock(return_value=10),ReleaseDC=Mock())
        def extent(hdc,text,count,pointer):
            self.assertEqual(count,len(text.encode('utf-16-le'))//2)
            pointer._obj.cx=len(text)*7;pointer._obj.cy=16
            return True
        window.gdi32=SimpleNamespace(SelectObject=Mock(return_value=99),GetTextExtentPoint32W=Mock(side_effect=extent))
        for body,expected in [('Curto',260),('a'*50,386),('Uma mensagem longa '*25,480)]:
            width,height,rows=window._measure_notice({'title':'Objetivo','body':body},1920)
            self.assertEqual(width,expected)
            self.assertEqual(''.join(rows[1][0].split()),''.join(body.split()))
            self.assertTrue(all(len(line)*7<=width-36 for row in rows for line in row[0].splitlines()))
            self.assertGreaterEqual(height,50)
        self.assertGreater(height,50)
        window.user32.ReleaseDC.assert_called_with(1,10)
        window.gdi32.SelectObject.assert_called_with(10,99)

    def test_real_arc_regions_use_ellipses_and_release_temporary_shapes(self):
        window=worker._WindowsOverlay.__new__(worker._WindowsOverlay);window.scale=1
        window.gdi32=SimpleNamespace(CreateRoundRectRgn=Mock(return_value=1),CreateRectRgn=Mock(side_effect=[2,5]),
            CreateEllipticRgn=Mock(side_effect=[3,4]),CombineRgn=Mock(return_value=2),DeleteObject=Mock())
        self.assertEqual(window._notch_region(300,50),1)
        window.gdi32.CreateRoundRectRgn.assert_called_once_with(12,-28,288,50,28,28)
        self.assertEqual([call.args for call in window.gdi32.CreateEllipticRgn.call_args_list],[(-12,0,12,24),(288,0,312,24)])
        self.assertEqual([call.args for call in window.gdi32.CombineRgn.call_args_list],[(1,1,2,2),(1,1,3,4),(1,1,4,4),(1,1,5,1)])
        self.assertEqual([call.args[0] for call in window.gdi32.DeleteObject.call_args_list],[2,3,4,5])

    def test_extended_preview_lease_is_bounded_and_never_extends_live_items(self):
        template=fixtures.OverlayWorkerProtocolTests()
        with patch.object(worker.time,'time',return_value=1000):
            raw=template.packet(type='purchase',gold=1250,items=[fixtures.purchase_item()],preview=True,preview_lease_seconds=13)
            packet=worker._parse_packet(raw)
            for invalid in (True,4,14,6.5,'13'):
                with self.assertRaises(ValueError):worker._parse_packet(template.packet(type='purchase',gold=1,items=[fixtures.purchase_item()],preview=True,preview_lease_seconds=invalid))
            with self.assertRaises(ValueError):worker._parse_packet(template.packet(type='purchase',gold=1,items=[fixtures.purchase_item()],preview_lease_seconds=13))
        window=template.purchase_window()
        with patch.object(worker.time,'time',return_value=1002),patch.object(worker.time,'monotonic',return_value=10):
            window._set_purchase(packet);self.assertEqual(window.purchase_deadline,21)
            window._set_purchase(dict(packet,preview=False));self.assertEqual(window.purchase_deadline,13)

    def test_preview_timer_retains_items_after_eight_second_notice(self):
        service=overlay.WindowsOverlay(enabled=False);service._enabled=True;service._status['available']=True
        try:
            with patch.object(overlay.threading,'Timer') as timer:
                service.preview_purchase(service._layout('purchase'),'primary',after_seconds=8)
            self.assertEqual(timer.call_args.args[0],14)
            self.assertEqual(service._purchase_pending['preview_lease_seconds'],13)
            self.assertEqual(len(service._purchase_pending['items']),3)
        finally:service.close()

    def test_preview_uses_six_to_eight_seconds_without_changing_preferences(self):
        fixture=server_tests.NotificationIntegrationTests();fixture.setUp()
        try:
            app=fixture.open_app();service=fixture.fake_overlay()
            with patch('server.WindowsOverlay',return_value=service):
                for duration in (2,6,7,8):
                    app.settings['overlay_duration']=duration
                    before=copy.deepcopy(app.settings)
                    self.assertTrue(app.action('test_overlay')['ok'])
                    self.assertEqual(service.notify.call_args.kwargs['duration_seconds'],max(6,duration))
                    self.assertEqual(service.preview_purchase.call_args.kwargs['after_seconds'],max(6,duration))
                    self.assertEqual(app.settings,before)
        finally:fixture.tearDown()

    @unittest.skipUnless(os.name=='nt','Native text measurement requires Windows')
    def test_native_measurement_preserves_long_text_and_centers_on_monitor(self):
        window=worker._WindowsOverlay(worker._Inbox(),self_test=True)
        try:
            window.create()
            body='Visão antes do objetivo: prepare a onda e acompanhe sua equipe. '*5
            window._show({'type':'notify','kind':'objectives','title':'Objetivo em ~45s','body':body,'monitor':'primary'})
            width,height,rows=window._measure_notice(window.packet,1920)
            self.assertEqual(width,round(480*window.scale))
            self.assertGreater(height,round(50*window.scale))
            self.assertEqual(rows,window._notice_text)
            self.assertEqual(''.join(rows[1][0].split()),''.join(body.split()))
            rect=ctypes.wintypes.RECT();window.user32.GetWindowRect(window.hwnd,ctypes.byref(rect))
            info=window.MONITORINFO();info.cbSize=ctypes.sizeof(info)
            window.user32.GetMonitorInfoW(window._select_monitor('primary'),ctypes.byref(info))
            self.assertLessEqual(abs((rect.left+rect.right)-(info.rcMonitor.left+info.rcMonitor.right)),1)
            self.assertFalse(window.user32.IsWindowVisible(window.hwnd))
            self.assertFalse(window.callback_failed)
        finally:window.close()


if __name__=='__main__':unittest.main()
