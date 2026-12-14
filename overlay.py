"""Optional desktop overlay, sharing the bounded, expiring JSON worker protocol."""
from __future__ import annotations

import os
import json
from pathlib import Path
import sys
import threading
import time

from notifications import MAX_PENDING_AGE, WindowsNotifications
from overlay_worker import _purchase_items, ICON_REF
from overlay_layouts import DEFAULT_OVERLAY_LAYOUTS, GAME_MODES, PANEL_DIMENSIONS, validate_component, validate_layouts


class WindowsOverlay(WindowsNotifications):
    BACKEND = "overlay"
    IDENTITY = "SetupPro.SetupCoach.Overlay"
    NOTICE = "Experimental: use janela ou janela sem bordas. Tela cheia exclusiva não tem exibição garantida."
    MESSAGES = {
        "starting": "Preparando a sobreposição silenciosa…",
        "disabled": "Sobreposição desativada neste ambiente.",
        "unsupported": "A sobreposição funciona no Windows 10/11. Os avisos continuam no painel.",
        "invalid": "A sobreposição retornou uma resposta inválida.",
        "start_failed": "Não foi possível iniciar a sobreposição. Os avisos continuam no painel.",
        "exited": "A sobreposição encerrou. Reinicie o Setup Coach para tentar novamente.",
        "startup_timeout": "A sobreposição demorou para iniciar. Reinicie o Setup Coach para tentar novamente.",
        "ready": "Sobreposição pronta. Os cliques passam para o jogo fora do modo de arraste com TAB.",
        "sent": "Aviso enviado à sobreposição, sem som. Confirme a exibição no seu monitor.",
        "rejected": "A sobreposição não aceitou o aviso. Os avisos continuam no painel.",
        "ack_timeout": "A sobreposição parou de responder. Os avisos continuam no painel.",
        "write_failed": "Não foi possível enviar o aviso à sobreposição. Os avisos continuam no painel.",
        "closed": "Sobreposição encerrada.",
    }

    def __init__(self, enabled=True, item_icon_dir=None):
        self.monitor = "primary"
        self.duration_seconds = 7
        self.transparency = 0
        self.purchase_transparency = 0
        self.layouts = validate_layouts(DEFAULT_OVERLAY_LAYOUTS)
        self.layout_mode = "RIFT"
        self.layout_revision = None
        self._layout_moves = {}
        self.item_icon_dir = str(Path(item_icon_dir).absolute()) if item_icon_dir is not None else None
        self._purchase_pending = None
        self._purchase_clear = None
        self._purchase_preview_id = None
        self._preview_receipts = {}
        self._appearance_pending = None
        self._unified_pending = None
        self._notices_clear = False
        self.unified_layout = {'x': .05, 'y': .09, 'w': .34, 'h': .36, 'visible': True}
        self.unified_transparency = 0
        super().__init__(enabled=enabled)

    def set_monitor(self, monitor):
        if not isinstance(monitor, str) or monitor not in {"primary", "active", "secondary"}:
            raise ValueError("Monitor da sobreposição inválido.")
        with self._lock:
            self.monitor = monitor

    def status(self):
        with self._lock:
            return dict(super().status(), monitor=self.monitor, duration_seconds=self.duration_seconds,
                        transparency=self.transparency, purchase_transparency=self.purchase_transparency,
                        layout_mode=self.layout_mode)

    def set_layouts(self, layouts, revision=None):
        validated = validate_layouts(layouts)
        with self._lock:
            self.layouts = validated
            self.layout_revision = revision

    def set_layout_mode(self, game_mode):
        with self._lock:
            self.layout_mode = "ARAM" if game_mode in ("ARAM", "KIWI") else "RIFT"

    def _layout(self, name):
        return dict(self.layouts[self.layout_mode][name])

    def set_duration(self, seconds):
        if type(seconds) is not int or not 2 <= seconds <= 8:
            raise ValueError("Duração da sobreposição deve ser de 2 a 8 segundos.")
        with self._lock:
            self.duration_seconds = seconds

    def set_transparency(self, alerts, purchase):
        if any(type(value) is not int or not 0 <= value <= 80 for value in (alerts, purchase)):
            raise ValueError("A transparência da sobreposição deve ser de 0 a 80%.")
        with self._condition:
            changed = (alerts, purchase) != (self.transparency, self.purchase_transparency)
            self.transparency, self.purchase_transparency = alerts, purchase
            if self._pending is not None:
                self._pending["transparency"] = alerts
            if self._purchase_pending is not None:
                self._purchase_pending["transparency"] = purchase
            if changed and not self._closed and self._enabled:
                # Appearance is one coalesced control slot, not a queued notice.
                self._appearance_pending = {"type": "appearance", "transparency": alerts,
                                            "purchase_transparency": purchase}
                self._condition.notify_all()

    def begin_preview(self):
        with self._condition:
            return self._serial

    def _handle_packet(self, packet):
        with self._condition:
            if packet.get('event') == 'layout_moved':
                mode, panel, revision = (packet.get(key) for key in ('mode', 'panel', 'revision'))
                if (not self._closed and mode in GAME_MODES and isinstance(panel, str) and panel in PANEL_DIMENSIONS
                        and type(revision) is int and revision == self.layout_revision
                        and all(type(packet.get(key)) in (int, float) and 0 <= packet[key] <= 1 for key in ('x', 'y'))):
                    self._layout_moves[mode, panel] = (revision, packet['x'], packet['y'])
                return
            super()._handle_packet(packet)
            identifier = str(packet.get('id', ''))
            if identifier in self._preview_receipts and packet.get('type') in {'sent', 'error', 'skipped'}:
                self._preview_receipts[identifier] = packet['type']
            self._condition.notify_all()

    def take_layout_moves(self):
        with self._condition:
            moves, self._layout_moves = self._layout_moves, {}
        return moves

    def wait_for_preview(self, after, timeout=3):
        """Wait for worker receipts, never equate queue acceptance with rendering."""
        deadline = time.monotonic() + timeout
        with self._condition:
            while True:
                receipts = [value for key, value in self._preview_receipts.items() if int(key) > after]
                if self._closed or not self._status['available']:
                    return False
                if receipts and all(value == 'sent' for value in receipts):
                    self._status['last_error'] = ''
                    return True
                failed = any(value in {'error', 'skipped'} for value in receipts)
                remaining = deadline - time.monotonic()
                if failed or remaining <= 0:
                    message = 'Prévia cancelada antes da exibição.' if failed else 'O worker não confirmou a prévia no prazo esperado.'
                    self._status.update(message=message, last_error=message)
                    return False
                self._condition.wait(remaining)

    def _track_preview(self, identifier):
        self._preview_receipts[identifier] = None
        while len(self._preview_receipts) > 8:
            del self._preview_receipts[next(iter(self._preview_receipts))]

    def notify(self, title, body, kind="info", layout=None, monitor=None, duration_seconds=None, preview=False,
               transparency=None, *, preview_mode=None):
        with self._condition:
            if type(preview) is not bool:
                raise ValueError("Tipo de prévia inválido.")
            if preview_mode is not None and (not preview or preview_mode not in GAME_MODES):
                raise ValueError("Modo da prévia inválido.")
            if transparency is not None and (type(transparency) is not int or not 0 <= transparency <= 80):
                raise ValueError('Transparência da prévia inválida.')
            if duration_seconds is not None and (type(duration_seconds) is not int or not 2 <= duration_seconds <= 8):
                raise ValueError("Duração da prévia inválida.")
            layout = self._layout("alerts") if layout is None else validate_component(layout)
            if not layout["visible"]:
                return False
            selected = self.monitor if monitor is None else monitor
            if selected not in {"primary", "active", "secondary"}:
                raise ValueError("Monitor da prévia inválido.")
            accepted = super().notify(title, body, kind)
            if accepted:
                self._pending["monitor"] = selected
                self._pending["duration_seconds"] = self.duration_seconds if duration_seconds is None else duration_seconds
                self._pending["transparency"] = self.transparency if transparency is None else transparency
                self._pending["layout"] = layout
                if preview:
                    self._pending["preview"] = True
                    self._track_preview(self._pending['id'])
                if self.layout_revision is not None or preview_mode is not None:
                    self._pending.update(studio_panel='alerts', mode=preview_mode or self.layout_mode,
                                         revision=self.layout_revision if self.layout_revision is not None else 0)
            return accepted

    def show_purchase(self, gold, items, monitor=None, layout=None, preview=False, transparency=None, preview_lease_seconds=5):
        """Keep only the latest HUD update in RAM; acceptance is not visibility."""
        if type(gold) is not int or not 0 <= gold <= 1000000:
            return False
        try:
            items = _purchase_items(items, gold)
        except (TypeError, ValueError):
            return False
        if type(preview) is not bool:
            return False
        if type(preview_lease_seconds) is not int or not 5 <= preview_lease_seconds <= 13 or (not preview and preview_lease_seconds != 5):
            raise ValueError('Prazo da prévia inválido.')
        if transparency is not None and (type(transparency) is not int or not 0 <= transparency <= 80):
            raise ValueError('Transparência da prévia inválida.')
        with self._condition:
            if self._closed or not self._enabled or not self._status["available"]:
                return False
            layout = self._layout("purchase") if layout is None else validate_component(layout)
            if not layout["visible"]:
                return False
            selected = self.monitor if monitor is None else monitor
            if not isinstance(selected, str) or selected not in {"primary", "active", "secondary"}:
                return False
            self._serial += 1
            self._purchase_preview_id = None
            self._purchase_pending = {
                "type": "purchase", "id": str(self._serial), "created_at": time.time(),
                "gold": gold, "items": items, "monitor": selected,
                "transparency": self.purchase_transparency if transparency is None else transparency,
                "layout": layout,
            }
            if preview:
                self._purchase_pending["preview"] = True
                self._purchase_pending['preview_lease_seconds'] = preview_lease_seconds
                self._track_preview(self._purchase_pending['id'])
            self._condition.notify_all()
            return True

    def preview_purchase(self, layout, monitor, transparency=None, after_seconds=0):
        """Show a harmless sample briefly, without changing the saved layout."""
        if type(after_seconds) is not int or not 0 <= after_seconds <= 8:
            raise ValueError('Duração de espera da prévia inválida.')
        items = [{"item_id": 1036, "cost": 0, "owned": True, "affordable": True},
                 {"item_id": 1028, "cost": 400, "owned": False, "affordable": True},
                 {"item_id": 3044, "cost": 750, "owned": False, "affordable": False}]
        # Cached files only: never start a network download for a monitor test.
        if self.item_icon_dir is not None:
            for item in items:
                try:
                    names = sorted(path.name for path in Path(self.item_icon_dir).glob(f"item-{item['item_id']}-*.png")
                                   if ICON_REF.fullmatch(path.name))
                    item['icon_ref'] = names[0] if names else None
                except OSError:
                    pass
        if not self.show_purchase(650, items, monitor=monitor, layout=layout, preview=True, transparency=transparency,
                                  preview_lease_seconds=5+after_seconds):
            return False
        with self._condition:
            preview_id = self._serial
            self._purchase_preview_id = preview_id

        def expire():
            with self._condition:
                if self._purchase_preview_id == preview_id:
                    self.clear_purchase()

        timer = threading.Timer(6+after_seconds, expire)
        timer.daemon = True
        timer.start()
        return True

    def set_unified_appearance(self, layout, transparency):
        layout = validate_component(layout)
        if type(transparency) is not int or not 0 <= transparency <= 80:
            raise ValueError('Transparência inválida.')
        with self._condition:
            self.unified_layout, self.unified_transparency = layout, transparency

    def show_unified(self, payload, *, monitor=None, layout=None, transparency=None, preview_seconds=None):
        with self._condition:
            if self._closed or not self._enabled or not self._status['available']:
                return False
            layout = dict(self.unified_layout) if layout is None else validate_component(layout)
            if not layout['visible']:
                return False
            self._serial += 1
            identifier = str(self._serial)
            self._unified_pending = {'type': 'unified', 'id': identifier, 'created_at': time.time(),
                'monitor': monitor or self.monitor,
                'transparency': self.unified_transparency if transparency is None else transparency,
                'layout': layout, 'data': payload}
            if preview_seconds is not None:
                self._unified_pending.update(preview=True, duration_seconds=preview_seconds)
                self._track_preview(identifier)
            self._condition.notify_all()
            return True

    def show_panels(self, panels, layouts, *, mode, monitor=None, transparency=None, preview_seconds=None):
        if not panels:
            return False
        with self._condition:
            if self._closed or not self._enabled or not self._status['available']:
                return False
            self._serial += 1
            identifier = str(self._serial)
            self._unified_pending = {
                'type': 'panels', 'id': identifier, 'created_at': time.time(), 'mode': mode,
                'revision': self.layout_revision if self.layout_revision is not None else 0,
                'monitor': monitor or self.monitor,
                'transparency': self.purchase_transparency if transparency is None else transparency,
                'panels': {name: {'layout': layouts[name], 'data': data} for name, data in panels.items()},
            }
            if preview_seconds is not None:
                self._unified_pending.update(preview=True, duration_seconds=preview_seconds)
                self._track_preview(identifier)
            self._condition.notify_all()
            return True

    def clear_notices(self):
        with self._condition:
            self._pending = None
            if not self._closed and self._enabled and self._status['available']:
                self._notices_clear = True
                self._condition.notify_all()

    def clear_unified(self):
        with self._condition:
            self._unified_pending = None
            if not self._closed and self._enabled and self._status['available']:
                self._serial += 1
                self._unified_pending = {'type': 'unified_clear', 'id': str(self._serial), 'created_at': time.time()}
                self._condition.notify_all()

    def clear_purchase(self):
        """Cancel only the HUD, preserving pending and displayed normal notices."""
        with self._condition:
            self._purchase_preview_id = None
            self._purchase_pending = None
            if self._closed or not self._enabled or not self._status["available"]:
                return False
            self._serial += 1
            self._purchase_clear = {"type": "purchase_clear", "id": str(self._serial), "created_at": time.time()}
            self._condition.notify_all()
            return True

    def clear(self):
        with self._condition:
            self._layout_moves.clear()
            self._notices_clear = False
            self._unified_pending = None
            self._purchase_preview_id = None
            self._purchase_pending = self._purchase_clear = None
            super().clear()

    def close(self):
        with self._condition:
            self._unified_pending = None
            self._purchase_preview_id = None
            self._purchase_pending = self._purchase_clear = None
            self._appearance_pending = None
        super().close()

    def _write_loop(self):
        # One pipe writer and one acknowledged payload in flight, as in the toast
        # service. Independent single slots prevent HUD refreshes replacing alerts.
        while True:
            timed_out = False
            with self._condition:
                while True:
                    proc = self._process
                    if proc is None or proc.poll() is not None:
                        return
                    if self._closed:
                        command = {"type": "stop"}
                        break
                    if self._ready.is_set() and self._pending_clear:
                        self._pending_clear = False
                        command = {"type": "clear"}
                        break
                    if self._ready.is_set() and self._notices_clear:
                        self._notices_clear = False
                        command = {"type": "notices_clear"}
                        break
                    if self._ready.is_set() and self._purchase_clear is not None:
                        command, self._purchase_clear = self._purchase_clear, None
                        break
                    if self._ready.is_set() and self._appearance_pending is not None:
                        command, self._appearance_pending = self._appearance_pending, None
                        break
                    if self._inflight and time.monotonic() - self._inflight_since > 8:
                        timed_out, command = True, None
                        break
                    if self._ready.is_set() and self._inflight is None:
                        if self._pending is not None:
                            command, self._pending = self._pending, None
                        elif self._unified_pending is not None:
                            command, self._unified_pending = self._unified_pending, None
                        elif self._purchase_pending is not None:
                            command, self._purchase_pending = self._purchase_pending, None
                        else:
                            self._condition.wait(timeout=0.5)
                            continue
                        if time.time() - command["created_at"] > MAX_PENDING_AGE:
                            continue
                        self._inflight = command["id"]
                        self._inflight_since = time.monotonic()
                        break
                    self._condition.wait(timeout=0.5)
            if timed_out:
                self._fail(self.MESSAGES["ack_timeout"])
                self._terminate(proc)
                return
            try:
                if proc.stdin is None:
                    raise OSError("stdin unavailable")
                proc.stdin.write(json.dumps(command, ensure_ascii=False, separators=(",", ":")) + "\n")
                proc.stdin.flush()
            except (OSError, ValueError):
                self._fail(self.MESSAGES["write_failed"])
                return
            if command["type"] == "stop":
                return

    def _worker_spec(self):
        worker = Path(__file__).with_name("overlay_worker.py")
        if not worker.is_file():
            raise OSError("Overlay worker unavailable")
        argv = [sys.executable, "-X", "utf8", "-u", str(worker)]
        if self.item_icon_dir is not None:
            argv.extend(["--item-icon-dir", self.item_icon_dir])
        return (argv, dict(os.environ))

    def wait_until_ready(self, timeout=3):
        if not self._enabled or not self._supported:
            return False
        self._ready.wait(timeout)
        return self.status()["available"]
