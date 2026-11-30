"""Own, click-through Windows window for silent Setup Coach notices.

The worker receives bounded JSON lines on stdin and replies on stdout.  It does
not open, capture, inject into, or send input to another process.  A ``sent``
reply confirms a successful window update, not that a person saw the notice.
``--self-test`` exercises a window that remains hidden for the entire test.
"""
from __future__ import annotations

import collections
import ctypes
from ctypes import wintypes
import json
import math
import os
from pathlib import Path
import re
import stat
import struct
import sys
import threading
import time
import unicodedata
import zlib
from overlay_layouts import DEFAULT_OVERLAY_LAYOUTS, choose_secondary_monitor, normalized_bounds, validate_component


MAX_LINE = 4096
MAX_QUEUE = 4
MAX_PENDING_AGE = 5.0
DISPLAY_SECONDS = 6.0
PURCHASE_LEASE_SECONDS = 5.0
PURCHASE_ICON_SIZE = 28
PURCHASE_CELL_WIDTH = 44
PURCHASE_GAP = 10
PURCHASE_PADDING = 8
PURCHASE_HEIGHT = 56
MAX_PURCHASE_STEPS = 17
NOTICE_SIZE = (300, 50)
NOTICE_FONT_SPECS = ((10, 700), (13, 700), (11, 400))
PURCHASE_FONT_SPECS = ((10, 700), (12, 600), (11, 400))
MAX_ICON_BYTES = 1000000
MAX_BITMAPS = 12
ICON_REF = re.compile(r"item-([1-9][0-9]{0,9})-[0-9a-f]{16}\.png")
POLL_TIMER = 1
ANIMATION_TIMER = 2
ANIMATION_MS = 16
POLL_MS = 50
ALLOWED_KINDS = {"health", "gold", "vision", "objectives", "milestones", "matchup", "info", "test"}
EX_STYLES = {
    "topmost": 0x00000008,
    "transparent": 0x00000020,
    "toolwindow": 0x00000080,
    "layered": 0x00080000,
    "noactivate": 0x08000000,
}
_output_lock = threading.Lock()


def _purchase_width(count):
    return 2 * PURCHASE_PADDING + count * PURCHASE_CELL_WIDTH + (count - 1) * PURCHASE_GAP


PURCHASE_SIZE = (_purchase_width(3), PURCHASE_HEIGHT)


def _notice_accent(kind, title=''):
    if kind == 'gold':
        return 'F5B301'
    if kind in {'health', 'matchup'} or any(word in title.casefold() for word in ('adversário', 'inimig')):
        return 'FA8C96'
    if kind == 'milestones':
        return '53D9AC'
    return '29D3FF'


def _notice_frame(elapsed, duration, reduced=False, height=50):
    """Opacity, upward offset and remaining time; no extension of the lease."""
    remaining = max(0.0, min(1.0, 1 - elapsed / duration))
    if reduced:
        return (1.0 if elapsed < duration else 0.0), 0.0, remaining
    progress = min(1.0, max(0.0, elapsed / .16), max(0.0, (duration - elapsed) / .16))
    eased = 1 - (1 - progress) ** 3
    return (1.0 if elapsed < duration else 0.0), -height * (1 - eased), remaining


def _wrap_notice_text(text, width, measure):
    """Wrap with real font metrics, including words longer than the width cap."""
    lines, line = [], ''
    for word in text.split():
        candidate = (line + ' ' + word).strip()
        if measure(candidate) <= width:
            line = candidate
            continue
        if line:
            lines.append(line)
            line = ''
        while word and measure(word) > width:
            low, high = 1, len(word)
            while low < high:
                middle = (low + high + 1) // 2
                if measure(word[:middle]) <= width:
                    low = middle
                else:
                    high = middle - 1
            lines.append(word[:low])
            word = word[low:]
        line = word
    if line:
        lines.append(line)
    return '\n'.join(lines)


def _purchase_bounds(work, scale, count=3):
    """Keep the bottom-left card inside the selected monitor's full area."""
    margin = round(12 * scale)
    width = min(round(_purchase_width(count) * scale), max(1, work.right - work.left - 2 * margin))
    height = min(round(PURCHASE_HEIGHT * scale), max(1, work.bottom - work.top - 2 * margin))
    left = min(work.left + margin, work.right - width)
    top = max(work.top, work.bottom - height - margin)
    return left, top, width, height


def _emit(packet):
    with _output_lock:
        sys.stdout.write(json.dumps(packet, ensure_ascii=False, allow_nan=False) + "\n")
        sys.stdout.flush()


def _clean_text(value, limit):
    if not isinstance(value, str):
        return ""
    value = "".join(char for char in value if unicodedata.category(char) not in {"Cc", "Cs", "Cf"})
    return value.strip()[:limit]


def _duration_seconds(value):
    if isinstance(value, int) and not isinstance(value, bool) and 2 <= value <= 8:
        return value
    return int(DISPLAY_SECONDS)


def _transparency(value):
    if type(value) is not int or not 0 <= value <= 80:
        raise ValueError("Invalid overlay transparency")
    return value


def _transparency_alpha(value):
    return round(255 * (100 - _transparency(value)) / 100)


def _purchase_icon_ref(item_id, reference):
    match = ICON_REF.fullmatch(reference) if isinstance(reference, str) else None
    return reference if match and int(match[1]) == item_id else None


def _purchase_path(items, gold):
    result = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Invalid purchase step")
        item_id, cost = item.get("item_id"), item.get("cost")
        affordable, owned, needs_slot = item.get("affordable"), item.get("owned"), item.get("needs_slot", False)
        if (type(item_id) is not int or not 1 <= item_id <= 2_147_483_647
                or type(cost) is not int or not 0 <= cost <= 100_000
                or any(type(flag) is not bool for flag in (affordable, owned, needs_slot))
                or (gold is not None and affordable != (cost <= gold))
                or (owned and (cost or needs_slot))):
            raise ValueError("Invalid purchase step")
        result.append({"item_id": item_id, "cost": cost, "affordable": affordable, "owned": owned,
                       "needs_slot": needs_slot, "icon_ref": _purchase_icon_ref(item_id, item.get("icon_ref"))})
    if result[-1]["owned"]:
        raise ValueError("Invalid purchase target")
    return result


def _purchase_items(items, gold=None):
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_PURCHASE_STEPS:
        raise ValueError("Invalid purchase items")
    if isinstance(items[0], dict) and "owned" in items[0]:
        return _purchase_path(items, gold)
    # Accept compact updates from older callers until their active lease ends.
    result = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Invalid purchase item")
        item_id, cost, missing = item.get("id", item.get("item_id")), item.get("cost"), item.get("missing_gold")
        name = _clean_text(item.get("name"), 70)
        if (type(item_id) is not int or not 1 <= item_id <= 9999999999 or not name
                or type(cost) is not int or not 0 <= cost <= 1000000
                or type(missing) is not int or not 0 <= missing <= cost
                or type(item.get("affordable")) is not bool
                or type(item.get("needs_slot", False)) is not bool):
            raise ValueError("Invalid purchase item")
        if ('item_id' in item and (type(item['item_id']) is not int or item['item_id'] != item_id)
                or 'slot_blocked' in item and type(item['slot_blocked']) is not bool
                or 'slot_blocked' in item and 'needs_slot' in item and item['slot_blocked'] != item['needs_slot']):
            raise ValueError("Invalid purchase aliases")
        progress = 1.0 - missing / cost if cost else 1.0
        supplied = item.get('progress', progress)
        if type(supplied) not in (int, float) or not math.isfinite(supplied) or not 0 <= supplied <= 1 or abs(supplied-progress) > 1e-6:
            raise ValueError("Invalid purchase progress")
        reference = _purchase_icon_ref(item_id, item.get("icon_ref"))
        needs_slot = item.get("needs_slot", item.get("slot_blocked", False))
        result.append({"id": item_id, "item_id": item_id, "name": name, "cost": cost, "missing_gold": missing,
                       "progress": progress, "slot_blocked": needs_slot,
                       "affordable": item["affordable"] and missing == 0 and not needs_slot,
                       "needs_slot": needs_slot, "icon_ref": reference})
    return result


def _png_valid(raw):
    """Bound dimensions and decoded data before handing a local PNG to GDI+."""
    if len(raw) > MAX_ICON_BYTES or not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return False
    offset, dimensions, compressed, ended = 8, None, [], False
    while offset + 12 <= len(raw):
        length = struct.unpack_from(">I", raw, offset)[0]
        kind = raw[offset + 4:offset + 8]
        end = offset + length + 12
        if end > len(raw) or length > MAX_ICON_BYTES:
            return False
        content = raw[offset + 8:offset + 8 + length]
        if zlib.crc32(kind + content) & 0xffffffff != struct.unpack_from(">I", raw, end - 4)[0]:
            return False
        if dimensions is None:
            if kind != b"IHDR" or length != 13:
                return False
            width, height, depth, color, compression, filtering, interlace = struct.unpack(">IIBBBBB", content)
            depths = {0: {1, 2, 4, 8, 16}, 2: {8, 16}, 3: {1, 2, 4, 8}, 4: {8, 16}, 6: {8, 16}}
            if (not 1 <= width <= 256 or not 1 <= height <= 256 or depth not in depths.get(color, set())
                    or compression or filtering or interlace not in {0, 1}):
                return False
            dimensions = (width, height)
        elif kind == b"IHDR":
            return False
        elif kind == b"IDAT":
            compressed.append(content)
        elif kind == b"IEND":
            ended = length == 0 and end == len(raw)
            break
        offset = end
    if not ended or not compressed:
        return False
    try:
        decoder = zlib.decompressobj()
        decoded = decoder.decompress(b"".join(compressed), 600000)
        return bool(decoded) and decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail
    except zlib.error:
        return False


def _icon_path(directory, item):
    reference = item.get("icon_ref")
    match = ICON_REF.fullmatch(reference) if isinstance(reference, str) else None
    if directory is None or not match or int(match[1]) != item.get("item_id", item.get("id")):
        return None
    try:
        base = Path(directory)
        path = base / reference
        if not base.is_absolute():
            return None
        # Check from the volume root down, before opening the image. Comparing
        # resolved paths alone would accept a redirected ancestor on both sides.
        for ancestor in reversed((base, *base.parents)):
            info = ancestor.lstat()
            if (not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode)
                    or getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)):
                return None
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode)
                or getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
                or not 0 < info.st_size <= MAX_ICON_BYTES or path.resolve().parent != base.resolve()):
            return None
        with path.open("rb") as stream:
            raw = stream.read(MAX_ICON_BYTES + 1)
        return path if _png_valid(raw) else None
    except (OSError, ValueError):
        return None


def _parse_packet(line):
    packet = json.loads(line)
    if not isinstance(packet, dict):
        raise ValueError("Invalid packet")
    command = packet.get("type")
    if command in {"clear", "stop"}:
        return {"type": command}
    if command == "appearance":
        return {"type": command, "transparency": _transparency(packet.get("transparency")),
                "purchase_transparency": _transparency(packet.get("purchase_transparency"))}
    if command not in {"notify", "purchase", "purchase_clear", "unified", "unified_clear"}:
        raise ValueError("Invalid command")
    created = packet.get("created_at")
    if isinstance(created, bool) or not isinstance(created, (int, float)):
        raise ValueError("Invalid notice")
    created = float(created)
    if not math.isfinite(created) or created > time.time() + MAX_PENDING_AGE:
        raise ValueError("Invalid timestamp")
    identifier = _clean_text(packet.get("id"), 48)
    if command in {"purchase_clear", "unified_clear"}:
        return {"type": command, "id": identifier, "created_at": created}
    monitor = packet.get("monitor")
    monitor = monitor if isinstance(monitor, str) and monitor in {"primary", "active", "secondary"} else "primary"
    preview = packet.get("preview", False)
    if type(preview) is not bool:
        raise ValueError("Invalid preview flag")
    layout_default = DEFAULT_OVERLAY_LAYOUTS["RIFT"]["purchase" if command == "purchase" else "alerts"]
    layout = validate_component(packet.get("layout", layout_default))
    if command == 'unified':
        data = packet.get('data')
        if not isinstance(data, dict) or data.get('state') not in {'partida ativa', 'demonstração', 'aguardando partida', 'desconectado', 'partida encerrada', 'dados desatualizados'}:
            raise ValueError('Invalid unified data')
        fields = data.get('fields')
        names = {'health', 'level', 'kills', 'deaths', 'assists', 'cs', 'cs_per_min', 'gold', 'time'}
        if not isinstance(fields, dict) or set(fields) != names:
            raise ValueError('Invalid fields')
        for value in fields.values():
            if value is not None and (type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 1000000):
                raise ValueError('Invalid value')
        inventory, build, events = data.get('inventory'), data.get('build'), data.get('events')
        if inventory is not None and (not isinstance(inventory, list) or len(inventory) > 7):
            raise ValueError('Invalid inventory')
        if not isinstance(build, list) or len(build) > 6 or not isinstance(events, list) or len(events) > 5:
            raise ValueError('Invalid lists')
        if any(not isinstance(x, str) for x in (inventory or []) + build):
            raise ValueError('Invalid item')
        clean_events = []
        for event in events:
            if not isinstance(event, dict) or type(event.get('time')) is not int or not 0 <= event['time'] <= 1000000 or not isinstance(event.get('title'), str):
                raise ValueError('Invalid event')
            clean_events.append({'time': event['time'], 'title': _clean_text(event['title'], 60)})
        return {'type': command, 'id': identifier, 'created_at': created, 'monitor': monitor,
                'transparency': _transparency(packet.get('transparency', 20)), 'layout': layout,
                'data': {'state': data['state'], 'fields': fields, 'inventory': None if inventory is None else [_clean_text(x, 60) for x in inventory],
                         'build': [_clean_text(x, 40) for x in build], 'events': clean_events}}
    if command == "purchase":
        gold = packet.get("gold")
        if type(gold) is not int or not 0 <= gold <= 1000000:
            raise ValueError("Invalid purchase gold")
        lease = packet.get('preview_lease_seconds', 5)
        if type(lease) is not int or not 5 <= lease <= 13 or (not preview and lease != 5):
            raise ValueError('Invalid preview lease')
        return {"type": command, "id": identifier, "created_at": created,
                "gold": gold, "items": _purchase_items(packet.get("items"), gold), "monitor": monitor,
                "transparency": _transparency(packet.get("transparency", 20)), "layout": layout,
                **({"preview": True, 'preview_lease_seconds': lease} if preview else {})}
    title, body = _clean_text(packet.get("title"), 100), _clean_text(packet.get("body"), 500)
    if not title or not body:
        raise ValueError("Invalid notice")
    kind = packet.get("kind")
    return {
        "type": "notify", "id": identifier,
        "title": title, "body": body, "created_at": created,
        "kind": kind if isinstance(kind, str) and kind in ALLOWED_KINDS else "info",
        "monitor": monitor,
        "duration_seconds": _duration_seconds(packet.get("duration_seconds")),
        "transparency": _transparency(packet.get("transparency", 20)),
        "layout": layout,
        **({"preview": True} if preview else {}),
    }


class _Inbox:
    """A bounded inbox; clear/stop form barriers for queued notifications."""

    def __init__(self):
        self._lock = threading.Lock()
        self._packets = collections.deque()
        self._stopped = False

    def put(self, packet):
        dropped = []
        with self._lock:
            if self._stopped:
                return
            if packet["type"] in {"clear", "stop"}:
                dropped = list(self._packets)
                self._packets.clear()
            elif packet["type"] == "purchase_clear":
                dropped = [old for old in self._packets if old["type"] in {"purchase", "purchase_clear"}]
                self._packets = collections.deque(old for old in self._packets if old["type"] not in {"purchase", "purchase_clear"})
            elif packet["type"] == "purchase":
                dropped = [old for old in self._packets if old["type"] == "purchase"]
                self._packets = collections.deque(old for old in self._packets if old["type"] != "purchase")
            elif packet["type"] == "appearance":
                self._packets = collections.deque(old for old in self._packets if old["type"] != "appearance")
            if len(self._packets) >= MAX_QUEUE:
                # Never discard a cancellation barrier to make room for data.
                old = next((old for old in self._packets if old["type"] in {"notify", "purchase"}), None)
                if old is not None:
                    self._packets.remove(old)
                    dropped.append(old)
                else:
                    dropped.append(packet)
                    packet = None
            if packet is not None:
                self._packets.append(packet)
            if packet is not None and packet["type"] == "stop":
                self._stopped = True
        for old in dropped:
            if old["type"] in {"notify", "purchase"}:
                cancelled = packet is not None and packet["type"] in {"clear", "stop", "purchase_clear"}
                _emit({"type": "skipped", "id": old["id"], "reason": "cancelled" if cancelled else "replaced"})

    def take(self):
        with self._lock:
            if not self._packets:
                return None
            return self._packets.popleft()


def _read_stdin(inbox):
    try:
        while True:
            line = sys.stdin.readline(MAX_LINE + 1)
            if not line:
                break
            if len(line) > MAX_LINE:
                while line and not line.endswith("\n"):
                    line = sys.stdin.readline(MAX_LINE + 1)
                _emit({"type": "error", "message": "Comando da sobreposição inválido."})
                continue
            try:
                packet = _parse_packet(line)
            except (ValueError, TypeError, OverflowError, RecursionError):
                _emit({"type": "error", "message": "Comando da sobreposição inválido."})
                continue
            inbox.put(packet)
            if packet["type"] == "stop":
                return
    except (OSError, UnicodeError):
        pass
    finally:
        inbox.put({"type": "stop"})


class _WindowsOverlay:
    def __init__(self, inbox, self_test=False, item_icon_dir=None):
        self.inbox = inbox
        self.self_test = self_test
        self.hwnd = None
        self.fonts = []
        self.packet = None
        self.deadline = 0.0
        self.purchase_packet = None
        self.purchase_deadline = 0.0
        self.unified_packet = None
        self.unified_deadline = 0.0
        self.transparency = 20
        self.purchase_transparency = 20
        self.item_icon_dir = Path(item_icon_dir) if item_icon_dir is not None else None
        self.bitmaps = collections.OrderedDict()
        self.gdiplus = None
        self.gdiplus_token = ctypes.c_size_t()
        self.timer_fired = False
        self.callback_failed = False
        self._focus_window = None
        self._focus_is_game = False
        self._focus_hidden = False
        self._notice_anchor = None
        self._notice_started = None
        self._notice_duration = DISPLAY_SECONDS
        self.reduce_motion = False
        self._class_registered = False
        self._configure_api()
        self._configure_gdiplus()
        self.foreground_before = self.user32.GetForegroundWindow()
        self.instance = self.kernel32.GetModuleHandleW(None)
        self.class_name = "SetupCoachOverlay_" + str(os.getpid())
        self.callback = self.WNDPROC(self._window_proc)
        self.class_info = self.WNDCLASS()
        self.class_info.lpfnWndProc = self.callback
        self.class_info.hInstance = self.instance
        self.class_info.lpszClassName = self.class_name

    def _configure_api(self):
        self.user32 = ctypes.WinDLL("user32", use_last_error=True)
        self.gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
        self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self.WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

        class WNDCLASS(ctypes.Structure):
            _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", self.WNDPROC), ("cbClsExtra", ctypes.c_int),
                        ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                        ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                        ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]

        class PAINTSTRUCT(ctypes.Structure):
            _fields_ = [("hdc", wintypes.HDC), ("fErase", wintypes.BOOL), ("rcPaint", wintypes.RECT),
                        ("fRestore", wintypes.BOOL), ("fIncUpdate", wintypes.BOOL), ("rgbReserved", ctypes.c_byte * 32)]

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                        ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

        class LOGFONT(ctypes.Structure):
            _fields_ = [("height", wintypes.LONG), ("width", wintypes.LONG),
                        ("escapement", wintypes.LONG), ("orientation", wintypes.LONG),
                        ("weight", wintypes.LONG), ("italic", wintypes.BYTE),
                        ("underline", wintypes.BYTE), ("strikeout", wintypes.BYTE),
                        ("charset", wintypes.BYTE), ("outprecision", wintypes.BYTE),
                        ("clipprecision", wintypes.BYTE), ("quality", wintypes.BYTE),
                        ("pitchandfamily", wintypes.BYTE), ("face", wintypes.WCHAR * 32)]

        self.WNDCLASS, self.PAINTSTRUCT, self.MONITORINFO = WNDCLASS, PAINTSTRUCT, MONITORINFO
        self.LOGFONT = LOGFONT
        self.MONITORENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC,
                                                   ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

        def bind(library, name, result, *arguments):
            function = getattr(library, name)
            function.restype, function.argtypes = result, arguments
            return function

        bind(self.kernel32, "GetModuleHandleW", wintypes.HMODULE, wintypes.LPCWSTR)
        bind(self.kernel32, "OpenProcess", wintypes.HANDLE, wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        bind(self.kernel32, "QueryFullProcessImageNameW", wintypes.BOOL, wintypes.HANDLE, wintypes.DWORD,
             wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))
        bind(self.kernel32, "CloseHandle", wintypes.BOOL, wintypes.HANDLE)
        bind(self.user32, "RegisterClassW", wintypes.ATOM, ctypes.POINTER(WNDCLASS))
        bind(self.user32, "UnregisterClassW", wintypes.BOOL, wintypes.LPCWSTR, wintypes.HINSTANCE)
        bind(self.user32, "CreateWindowExW", wintypes.HWND, wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,
             wintypes.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND,
             wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID)
        bind(self.user32, "DefWindowProcW", ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        bind(self.user32, "DestroyWindow", wintypes.BOOL, wintypes.HWND)
        bind(self.user32, "IsWindow", wintypes.BOOL, wintypes.HWND)
        bind(self.user32, "IsWindowVisible", wintypes.BOOL, wintypes.HWND)
        bind(self.user32, "GetForegroundWindow", wintypes.HWND)
        bind(self.user32, "GetWindowThreadProcessId", wintypes.DWORD, wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
        bind(self.user32, "GetWindowLongW", wintypes.LONG, wintypes.HWND, ctypes.c_int)
        bind(self.user32, "MonitorFromWindow", wintypes.HANDLE, wintypes.HWND, wintypes.DWORD)
        bind(self.user32, "GetMonitorInfoW", wintypes.BOOL, wintypes.HANDLE, ctypes.POINTER(MONITORINFO))
        bind(self.user32, "EnumDisplayMonitors", wintypes.BOOL, wintypes.HDC, ctypes.POINTER(wintypes.RECT),
             self.MONITORENUMPROC, wintypes.LPARAM)
        bind(self.user32, "SetLayeredWindowAttributes", wintypes.BOOL, wintypes.HWND, wintypes.DWORD, wintypes.BYTE, wintypes.DWORD)
        bind(self.user32, "GetLayeredWindowAttributes", wintypes.BOOL, wintypes.HWND,
             ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.BYTE), ctypes.POINTER(wintypes.DWORD))
        bind(self.user32, "SetWindowPos", wintypes.BOOL, wintypes.HWND, wintypes.HWND,
             ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT)
        bind(self.user32, "ShowWindow", wintypes.BOOL, wintypes.HWND, ctypes.c_int)
        bind(self.user32, "SetTimer", ctypes.c_size_t, wintypes.HWND, ctypes.c_size_t, wintypes.UINT, ctypes.c_void_p)
        bind(self.user32, "KillTimer", wintypes.BOOL, wintypes.HWND, ctypes.c_size_t)
        bind(self.user32, "GetMessageW", wintypes.BOOL, ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT)
        bind(self.user32, "TranslateMessage", wintypes.BOOL, ctypes.POINTER(wintypes.MSG))
        bind(self.user32, "DispatchMessageW", ctypes.c_ssize_t, ctypes.POINTER(wintypes.MSG))
        bind(self.user32, "PostQuitMessage", None, ctypes.c_int)
        bind(self.user32, "SendMessageW", ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        bind(self.user32, "InvalidateRect", wintypes.BOOL, wintypes.HWND, ctypes.POINTER(wintypes.RECT), wintypes.BOOL)
        bind(self.user32, "UpdateWindow", wintypes.BOOL, wintypes.HWND)
        bind(self.user32, "GetClientRect", wintypes.BOOL, wintypes.HWND, ctypes.POINTER(wintypes.RECT))
        bind(self.user32, "GetWindowRect", wintypes.BOOL, wintypes.HWND, ctypes.POINTER(wintypes.RECT))
        bind(self.user32, 'SetWindowRgn', ctypes.c_int, wintypes.HWND, wintypes.HRGN, wintypes.BOOL)
        bind(self.user32, 'SystemParametersInfoW', wintypes.BOOL, wintypes.UINT, wintypes.UINT, wintypes.LPVOID, wintypes.UINT)
        bind(self.user32, "BeginPaint", wintypes.HDC, wintypes.HWND, ctypes.POINTER(PAINTSTRUCT))
        bind(self.user32, "EndPaint", wintypes.BOOL, wintypes.HWND, ctypes.POINTER(PAINTSTRUCT))
        bind(self.user32, "FillRect", ctypes.c_int, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.HBRUSH)
        bind(self.user32, "DrawTextW", ctypes.c_int, wintypes.HDC, wintypes.LPCWSTR, ctypes.c_int,
             ctypes.POINTER(wintypes.RECT), wintypes.UINT)
        bind(self.gdi32, "CreateSolidBrush", wintypes.HBRUSH, wintypes.DWORD)
        bind(self.gdi32, 'CreateRoundRectRgn', wintypes.HRGN, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int)
        bind(self.gdi32, 'CreateRectRgn', wintypes.HRGN, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int)
        bind(self.gdi32, 'CombineRgn', ctypes.c_int, wintypes.HRGN, wintypes.HRGN, wintypes.HRGN, ctypes.c_int)
        bind(self.gdi32, 'CreateEllipticRgn', wintypes.HRGN, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int)
        bind(self.gdi32, 'GetTextExtentPoint32W', wintypes.BOOL, wintypes.HDC, wintypes.LPCWSTR, ctypes.c_int, ctypes.POINTER(wintypes.SIZE))
        bind(self.user32, 'GetDC', wintypes.HDC, wintypes.HWND)
        bind(self.user32, 'ReleaseDC', ctypes.c_int, wintypes.HWND, wintypes.HDC)
        bind(self.gdi32, 'CreateCompatibleDC', wintypes.HDC, wintypes.HDC)
        bind(self.gdi32, 'CreateCompatibleBitmap', wintypes.HBITMAP, wintypes.HDC, ctypes.c_int, ctypes.c_int)
        bind(self.gdi32, 'DeleteDC', wintypes.BOOL, wintypes.HDC)
        bind(self.gdi32, 'BitBlt', wintypes.BOOL, wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
             wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.DWORD)
        bind(self.gdi32, 'CreatePen', wintypes.HPEN, ctypes.c_int, ctypes.c_int, wintypes.DWORD)
        bind(self.gdi32, 'RoundRect', wintypes.BOOL, wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int)
        bind(self.gdi32, "DeleteObject", wintypes.BOOL, wintypes.HANDLE)
        bind(self.gdi32, "GetObjectW", ctypes.c_int, wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID)
        bind(self.gdi32, "CreateFontW", wintypes.HANDLE, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
             ctypes.c_int, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
             wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.LPCWSTR)
        bind(self.gdi32, "SelectObject", wintypes.HANDLE, wintypes.HDC, wintypes.HANDLE)
        bind(self.gdi32, "SetTextColor", wintypes.DWORD, wintypes.HDC, wintypes.DWORD)
        bind(self.gdi32, "SetBkMode", ctypes.c_int, wintypes.HDC, ctypes.c_int)
        if hasattr(self.user32, "GetDpiForWindow"):
            bind(self.user32, "GetDpiForWindow", wintypes.UINT, wintypes.HWND)
        if hasattr(self.user32, "SetProcessDpiAwarenessContext"):
            bind(self.user32, "SetProcessDpiAwarenessContext", wintypes.BOOL, wintypes.HANDLE)
            self.user32.SetProcessDpiAwarenessContext(wintypes.HANDLE(-4))

    def _configure_gdiplus(self):
        # System GDI+ decodes only already validated local PNGs. Failure leaves
        # names/initials usable; there is no download or alternative executable.
        try:
            library = ctypes.WinDLL("gdiplus", use_last_error=True)

            class StartupInput(ctypes.Structure):
                _fields_ = [("version", wintypes.UINT), ("callback", ctypes.c_void_p),
                            ("suppress_thread", wintypes.BOOL), ("suppress_codecs", wintypes.BOOL)]

            signatures = {
                "GdiplusStartup": (ctypes.c_int, ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(StartupInput), ctypes.c_void_p),
                "GdiplusShutdown": (None, ctypes.c_size_t),
                "GdipLoadImageFromFile": (ctypes.c_int, wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p)),
                "GdipDisposeImage": (ctypes.c_int, ctypes.c_void_p),
                "GdipCreateFromHDC": (ctypes.c_int, wintypes.HDC, ctypes.POINTER(ctypes.c_void_p)),
                "GdipDeleteGraphics": (ctypes.c_int, ctypes.c_void_p),
                "GdipDrawImageRectI": (ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p,
                                       ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int),
            }
            for name, signature in signatures.items():
                function = getattr(library, name)
                function.restype, function.argtypes = signature[0], signature[1:]
            if library.GdiplusStartup(ctypes.byref(self.gdiplus_token), ctypes.byref(StartupInput(1, None, False, True)), None) == 0:
                self.gdiplus = library
        except (OSError, AttributeError):
            self.gdiplus = None

    def _bitmap(self, item):
        if self.gdiplus is None:
            return None
        reference = item.get("icon_ref")
        if reference in self.bitmaps:
            self.bitmaps.move_to_end(reference)
            return self.bitmaps[reference]
        path = _icon_path(self.item_icon_dir, item)
        if path is None:
            return None
        bitmap = ctypes.c_void_p()
        if self.gdiplus.GdipLoadImageFromFile(str(path), ctypes.byref(bitmap)) != 0 or not bitmap:
            if bitmap:
                self.gdiplus.GdipDisposeImage(bitmap)
            return None
        self.bitmaps[reference] = bitmap
        while len(self.bitmaps) > MAX_BITMAPS:
            _, old = self.bitmaps.popitem(last=False)
            self.gdiplus.GdipDisposeImage(old)
        return bitmap

    def _draw_icon(self, hdc, item, x, y, size):
        bitmap = self._bitmap(item)
        if bitmap is None:
            return False
        graphics = ctypes.c_void_p()
        if self.gdiplus.GdipCreateFromHDC(hdc, ctypes.byref(graphics)) != 0 or not graphics:
            return False
        try:
            return self.gdiplus.GdipDrawImageRectI(graphics, bitmap, x, y, size, size) == 0
        finally:
            self.gdiplus.GdipDeleteGraphics(graphics)

    def create(self):
        if not self.user32.RegisterClassW(ctypes.byref(self.class_info)):
            raise ctypes.WinError(ctypes.get_last_error())
        self._class_registered = True
        styles = sum(EX_STYLES.values())
        self.hwnd = self.user32.CreateWindowExW(styles, self.class_name, "Setup Coach · Sobreposição",
                                               0x80000000, 0, 0, 440, 114, None, None, self.instance, None)
        if not self.hwnd or not self.user32.SetLayeredWindowAttributes(self.hwnd, 0, 248, 2):
            raise ctypes.WinError(ctypes.get_last_error())
        if not self.user32.SetTimer(self.hwnd, POLL_TIMER, POLL_MS, None):
            raise ctypes.WinError(ctypes.get_last_error())

    @staticmethod
    def _color(hex_value):
        red, green, blue = bytes.fromhex(hex_value)
        return red | (green << 8) | (blue << 16)

    def _fill(self, hdc, rect, color):
        brush = self.gdi32.CreateSolidBrush(self._color(color))
        if not brush:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            self.user32.FillRect(hdc, ctypes.byref(rect), brush)
        finally:
            self.gdi32.DeleteObject(brush)

    def _make_fonts(self, scale, purchase=False, unified=False):
        for font in self.fonts:
            self.gdi32.DeleteObject(font)
        self.fonts = []
        specs = PURCHASE_FONT_SPECS if purchase else ((11, 700), (17, 600), (14, 400)) if unified else NOTICE_FONT_SPECS
        for size, weight in specs:
            font = self.gdi32.CreateFontW(-round(size * scale), 0, 0, 0, weight, 0, 0, 0,
                                            1, 0, 0, 5, 0, "Segoe UI")
            if not font:
                raise ctypes.WinError(ctypes.get_last_error())
            self.fonts.append(font)

    def _text(self, hdc, text, rect, font, color, flags):
        old = self.gdi32.SelectObject(hdc, font)
        try:
            self.gdi32.SetTextColor(hdc, self._color(color))
            self.user32.DrawTextW(hdc, text, -1, ctypes.byref(rect), flags | 0x00000800)
        finally:
            self.gdi32.SelectObject(hdc, old)

    def _paint(self, hwnd):
        # Win32 equivalent of OptimizedDoubleBuffer/AllPaintingInWmPaint:
        # compose a complete frame off-screen and copy it in a single operation.
        paint = self.PAINTSTRUCT()
        target = self.user32.BeginPaint(hwnd, ctypes.byref(paint))
        memory = bitmap = previous = None
        try:
            rect = wintypes.RECT()
            self.user32.GetClientRect(hwnd, ctypes.byref(rect))
            if rect.right <= 0 or rect.bottom <= 0:
                return
            memory = self.gdi32.CreateCompatibleDC(target)
            bitmap = self.gdi32.CreateCompatibleBitmap(target, rect.right, rect.bottom)
            if not memory or not bitmap:
                raise OSError('Não foi possível criar o buffer do overlay.')
            previous = self.gdi32.SelectObject(memory, bitmap)
            if not previous or previous == ctypes.c_void_p(-1).value:
                raise OSError('Não foi possível selecionar o buffer do overlay.')
            self._paint_content(memory, rect)
            if not self.gdi32.BitBlt(target, 0, 0, rect.right, rect.bottom, memory, 0, 0, 0x00CC0020):
                raise OSError('Não foi possível apresentar o overlay.')
        finally:
            if previous and previous != ctypes.c_void_p(-1).value:
                self.gdi32.SelectObject(memory, previous)
            if bitmap:
                self.gdi32.DeleteObject(bitmap)
            if memory:
                self.gdi32.DeleteDC(memory)
            self.user32.EndPaint(hwnd, ctypes.byref(paint))

    def _paint_content(self, hdc, rect):
        notice = self.packet and self.packet.get('type') not in {'purchase', 'unified'}
        if notice:
            self._fill(hdc, rect, '05070A')
        else:
            self._fill(hdc, rect, '252A31')
            self._fill(hdc, wintypes.RECT(1, 1, rect.right - 1, rect.bottom - 1), '0A0D12')
        if not self.packet or len(self.fonts) != 3:
            return
        if self.packet.get("type") == "purchase":
            self._round_background(hdc, rect, '252A31', purchase=True)
            self._paint_purchase(hdc, rect)
            return
        if self.packet.get('type') == 'unified':
            self._paint_unified(hdc, rect)
            return
        scale = self.scale
        px = lambda value: round(value * scale)
        accent = _notice_accent(self.packet['kind'], self.packet.get('title', ''))
        self.gdi32.SetBkMode(hdc, 1)
        rows = getattr(self, '_notice_text', [(self.packet['title'],px(18)), (self.packet['body'],px(15))])
        title_bottom = px(5) + rows[0][1]
        body_top = title_bottom + px(3)
        self._text(hdc, rows[0][0], wintypes.RECT(px(18),px(5),rect.right-px(18),title_bottom),
                   self.fonts[1], accent, 0x10)
        self._text(hdc, rows[1][0], wintypes.RECT(px(18),body_top,rect.right-px(18),body_top+rows[1][1]),
                   self.fonts[2], 'E2EEF7', 0x10)
        remaining = _notice_frame(time.monotonic() - getattr(self, '_notice_started', time.monotonic()), getattr(self, '_notice_duration', DISPLAY_SECONDS))[2]
        left, right = px(18), rect.right - px(18)
        self._fill(hdc, wintypes.RECT(left, rect.bottom - px(6), right, rect.bottom - px(4)), '252A31')
        if remaining:
            self._fill(hdc, wintypes.RECT(left, rect.bottom - px(6), left + round((right-left)*remaining), rect.bottom - px(4)), accent)

    def _round_background(self, hdc, rect, accent, purchase=False):
        diameter = min(rect.bottom, round((24 if purchase else 32) * self.scale))
        brush = self.gdi32.CreateSolidBrush(self._color('0A0D12'))
        pen = self.gdi32.CreatePen(0, 1, self._color(accent))
        if not brush or not pen:
            if brush: self.gdi32.DeleteObject(brush)
            if pen: self.gdi32.DeleteObject(pen)
            raise OSError('Não foi possível desenhar a borda arredondada.')
        old_brush = self.gdi32.SelectObject(hdc, brush)
        old_pen = self.gdi32.SelectObject(hdc, pen)
        try:
            # Put the rounded top and its stroke above the client area. Only
            # straight sides and the two rounded bottom corners remain visible.
            if not self.gdi32.RoundRect(hdc, 0, 0 if purchase else -diameter, rect.right, rect.bottom, diameter, diameter):
                raise OSError('Não foi possível desenhar o painel arredondado.')
        finally:
            self.gdi32.SelectObject(hdc, old_pen)
            self.gdi32.SelectObject(hdc, old_brush)
            self.gdi32.DeleteObject(pen)
            self.gdi32.DeleteObject(brush)

    def _notch_region(self, width, height):
        # Exact circular GDI arcs: OR the top shoulders, subtract circles at
        # their outer edges, then clip the rounded body to the client area.
        tab, radius = round(12*self.scale), round(14*self.scale)
        owned = []
        def keep(handle):
            if not handle:
                raise OSError('Não foi possível criar os arcos do notch.')
            owned.append(handle)
            return handle
        def combine(target, other, mode):
            if not self.gdi32.CombineRgn(target, target, other, mode):
                raise OSError('Não foi possível combinar os arcos do notch.')
        try:
            body = keep(self.gdi32.CreateRoundRectRgn(tab, -2*radius, width-tab, height, 2*radius, 2*radius))
            shoulders = keep(self.gdi32.CreateRectRgn(0,0,width,tab))
            combine(body, shoulders, 2)  # OR
            left = keep(self.gdi32.CreateEllipticRgn(-tab,0,tab,2*tab))
            right = keep(self.gdi32.CreateEllipticRgn(width-tab,0,width+tab,2*tab))
            combine(body, left, 4)  # DIFF
            combine(body, right, 4)
            bounds = keep(self.gdi32.CreateRectRgn(0,0,width,height))
            combine(body, bounds, 1)  # AND
            owned.remove(body)
            return body
        finally:
            for handle in owned:
                self.gdi32.DeleteObject(handle)

    def _set_round_region(self, width, height, purchase=False, unified=False):
        key = (width, height, purchase, unified, self.scale)
        if getattr(self, '_region_key', None) == key:
            return
        if unified:
            if not self.user32.SetWindowRgn(self.hwnd, None, True):
                raise OSError('Não foi possível restaurar a região do painel.')
        else:
            if purchase:
                diameter = min(height, round(24 * self.scale))
                region = self.gdi32.CreateRoundRectRgn(0, 0, width + 1, height + 1, diameter, diameter)
            else:
                region = self._notch_region(width, height)
            if not region:
                raise OSError('Não foi possível criar a região do overlay.')
            if not self.user32.SetWindowRgn(self.hwnd, region, True):
                self.gdi32.DeleteObject(region)
                raise OSError('Não foi possível aplicar a região do overlay.')
            # Ownership transfers to Windows only after a successful call.
        self._region_key = key

    def _paint_unified(self, hdc, rect):
        data = self.packet['data']
        f = data['fields']
        val = lambda x: '—' if x is None else str(x)
        clock = '—' if f['time'] is None else f"{int(f['time']) // 60}:{int(f['time']) % 60:02d}"
        lines = [f"SETUP COACH · {data['state'].upper()} · {clock}",
                 'DESEMPENHO PESSOAL',
                 f"Vida {val(f['health'])}%   Nível {val(f['level'])}   KDA {val(f['kills'])}/{val(f['deaths'])}/{val(f['assists'])}",
                 f"Farm {val(f['cs'])}   CS/min {val(f['cs_per_min'])}   Ouro {val(f['gold'])}",
                 'BUILD ESCOLHIDA E INVENTÁRIO',
                 'Build: ' + (', '.join(data['build']) if data['build'] else 'Indisponível'),
                 'Inventário: ' + ('Indisponível' if data['inventory'] is None else ', '.join(data['inventory']) or 'Vazio'),
                 'EVENTOS RECENTES']
        lines += [f"{e['time'] // 60}:{e['time'] % 60:02d}  {e['title']}" for e in data['events']] or ['Nenhum evento observado']
        self.gdi32.SetBkMode(hdc, 1)
        step = max(20, round(25 * self.scale))
        for i, line in enumerate(lines):
            top = 10 + i * step
            if top + step > rect.bottom:
                break
            self._text(hdc, line, wintypes.RECT(14, top, rect.right - 14, top + step), self.fonts[0 if i in (0, 1, 4, 7) else 2], '29D3FF' if i in (0, 1, 4, 7) else 'F5F7FA', 0x20 | 0x8000)

    def _paint_purchase(self, hdc, rect):
        px = lambda value: round(value * self.scale)
        self.gdi32.SetBkMode(hdc, 1)
        items = self.packet["items"]
        top = PURCHASE_PADDING
        centered = 0x20 | 0x4 | 0x1
        for index, item in enumerate(items):
            left = PURCHASE_PADDING + index * (PURCHASE_CELL_WIDTH + PURCHASE_GAP)
            right = left + PURCHASE_CELL_WIDTH
            icon_left = left + (PURCHASE_CELL_WIDTH - PURCHASE_ICON_SIZE) // 2
            icon = wintypes.RECT(px(icon_left), px(top), px(icon_left + PURCHASE_ICON_SIZE),
                                 px(top + PURCHASE_ICON_SIZE))
            owned = item.get("owned", False)
            ready = item["affordable"] and not owned
            last = index == len(items) - 1
            border = "F5B301" if ready else "29D3FF" if last else "252A31"
            self._fill(hdc, wintypes.RECT(icon.left - 1, icon.top - 1, icon.right + 1, icon.bottom + 1), border)
            self._fill(hdc, icon, "171E26")
            if not self._draw_icon(hdc, item, icon.left, icon.top, max(1, icon.right - icon.left)):
                self._text(hdc, "◇", icon, self.fonts[1], "A8B1BD", centered)
            if owned or item["needs_slot"]:
                badge_size = max(1, px(12))
                badge = wintypes.RECT(icon.right - badge_size, icon.bottom - badge_size, icon.right, icon.bottom)
                self._fill(hdc, badge, "0A0D12")
                self._text(hdc, "✓" if owned else "×", badge, self.fonts[0],
                           "53D9AC" if owned else "A8B1BD", centered)
            price = f"{item['cost']:,}".replace(",", ".") + " g"
            price_rect = wintypes.RECT(px(left), px(39), px(right), px(51))
            self._text(hdc, price, price_rect, self.fonts[0], "F5B301" if ready else "A8B1BD", centered)
            if not last:
                arrow = wintypes.RECT(px(right), icon.top, px(right + PURCHASE_GAP), icon.bottom)
                self._text(hdc, "›", arrow, self.fonts[1], "29D3FF", centered)

    def _select_monitor(self, selection):
        primary = self.user32.MonitorFromWindow(None, 1)
        if selection == "active":
            return self.user32.MonitorFromWindow(self.user32.GetForegroundWindow(), 2)
        if selection != "secondary":
            return primary
        monitors = []
        callback = self.MONITORENUMPROC(lambda handle, _dc, _rect, _data: monitors.append(handle) or True)
        if not self.user32.EnumDisplayMonitors(None, None, callback, 0):
            return primary
        return choose_secondary_monitor(monitors, primary)

    def _game_is_foreground(self):
        """Cache the owning executable while the foreground window is unchanged."""
        foreground = self.user32.GetForegroundWindow()
        if foreground == self._focus_window:
            return self._focus_is_game
        self._focus_window = foreground
        self._focus_is_game = False
        if not foreground or foreground == self.hwnd:
            return False
        pid = wintypes.DWORD()
        if not self.user32.GetWindowThreadProcessId(foreground, ctypes.byref(pid)) or not pid.value:
            return False
        handle = self.kernel32.OpenProcess(0x1000, False, pid.value)
        if not handle:
            return False
        try:
            capacity = wintypes.DWORD(512)
            image = ctypes.create_unicode_buffer(capacity.value)
            if self.kernel32.QueryFullProcessImageNameW(handle, 0, image, ctypes.byref(capacity)):
                self._focus_is_game = os.path.basename(image.value).casefold() == "league of legends.exe"
        finally:
            self.kernel32.CloseHandle(handle)
        return self._focus_is_game

    def _allowed_on_screen(self, packet):
        return self.self_test or packet.get("preview") is True or self._game_is_foreground()

    def _measure_notice(self, packet, monitor_width):
        hdc = self.user32.GetDC(self.hwnd)
        if not hdc:
            raise OSError('Não foi possível medir o texto do notch.')
        previous = None
        try:
            def size(text):
                extent = wintypes.SIZE()
                if not self.gdi32.GetTextExtentPoint32W(hdc, text, len(text.encode('utf-16-le'))//2, ctypes.byref(extent)):
                    raise OSError('Não foi possível medir a mensagem.')
                return extent.cx, extent.cy
            natural, rows = [], []
            for index, key in ((1,'title'), (2,'body')):
                old = self.gdi32.SelectObject(hdc, self.fonts[index])
                if previous is None:
                    previous = old
                natural.append(size(packet[key])[0])
            margin = round(18*self.scale)
            width = min(monitor_width, round(480*self.scale), max(round(260*self.scale), max(natural)+2*margin))
            for index, key in ((1,'title'), (2,'body')):
                self.gdi32.SelectObject(hdc, self.fonts[index])
                text = _wrap_notice_text(packet[key], max(1,width-2*margin), lambda value:size(value)[0])
                line_height = size('Ág')[1]
                rows.append((text, max(1,len(text.splitlines()))*line_height))
            height = max(round(50*self.scale), rows[0][1]+rows[1][1]+round(18*self.scale))
            return width, height, rows
        finally:
            if previous:
                self.gdi32.SelectObject(hdc, previous)
            self.user32.ReleaseDC(self.hwnd, hdc)

    def _position(self, packet, purchase=False):
        self._apply_transparency(packet.get("transparency", getattr(
            self, "purchase_transparency" if purchase else "transparency", 20)))
        custom_layout = "layout" in packet
        component = validate_component(packet.get("layout", DEFAULT_OVERLAY_LAYOUTS["RIFT"]["purchase" if purchase else "alerts"]))
        if not component["visible"]:
            self._hide()
            return
        if not self._allowed_on_screen(packet):
            self.packet = packet
            self._focus_hidden = True
            self.user32.ShowWindow(self.hwnd, 0)
            return
        monitor = self._select_monitor(packet.get("monitor", "primary"))
        info = self.MONITORINFO()
        info.cbSize = ctypes.sizeof(info)
        if not self.user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            raise ctypes.WinError(ctypes.get_last_error())
        work = info.rcMonitor
        count = len(packet.get('items', [None] * 3))
        unified = packet.get('type') == 'unified'
        notch = not purchase and not unified
        card_width, card_height = (_purchase_width(count), PURCHASE_HEIGHT) if purchase else (440, 114) if unified else NOTICE_SIZE
        if custom_layout:
            work_width, work_height = work.right - work.left, work.bottom - work.top
            offset_x, offset_y, width, height = normalized_bounds(work_width, work_height, component)
            left, top = work.left + offset_x, work.top + offset_y
        else:
            # Preserve the original fixed anchors for legacy packets and the
            # hidden native self-test. Saved layouts use normalized coordinates.
            width = min(card_width, max(1, work.right - work.left - 24))
            left, top = work.left + (work.right - work.left - width) // 2, work.top + 26
            if purchase:
                left, top, width, height = _purchase_bounds(work, 1.0, count)
            else:
                height = card_height
        # Place the hidden window on the destination display before reading DPI.
        if not self.user32.SetWindowPos(self.hwnd, wintypes.HWND(-1), left, top, width, height, 0x0010 | 0x0080):
            raise ctypes.WinError(ctypes.get_last_error())
        dpi = self.user32.GetDpiForWindow(self.hwnd) if hasattr(self.user32, "GetDpiForWindow") else 96
        self.scale = max(1.0, (dpi or 96) / 96.0)
        if not custom_layout:
            width = min(round(card_width * self.scale), max(1, work.right - work.left - round(24 * self.scale)))
            height = round(card_height * self.scale)
            left = work.left + (work.right - work.left - width) // 2
            top = work.top + round(26 * self.scale)
            if purchase:
                left, top, width, height = _purchase_bounds(work, self.scale, count)
                self.scale = min(self.scale, width / card_width, height / card_height)
        elif purchase:
            # The saved width sets the scale of a standard card. Longer paths
            # can grow beyond it while staying inside the selected monitor.
            reference_width = min(card_width, PURCHASE_SIZE[0])
            self.scale = min(self.scale, width / reference_width, height / card_height, work_width / card_width)
            width = max(1, round(card_width * self.scale))
            height = max(1, round(card_height * self.scale))
            left = min(left, work.right - width)
        self._make_fonts(self.scale, purchase=purchase, **({'unified': True} if unified else {}))
        if notch:
            center = (work.left + work.right) // 2
            width, height, self._notice_text = self._measure_notice(packet, work.right - work.left)
            left = max(work.left, min(work.right - width, center - width // 2))
            top = work.top
        self.packet = packet
        self._focus_hidden = False
        if not purchase and not unified and getattr(self, '_notice_started', None) is not None:
            self._notice_anchor = (left, top, width, height)
            self._notice_monitor_top = work.top
            alpha, offset, _ = _notice_frame(time.monotonic() - self._notice_started, self._notice_duration,
                                            self.self_test or getattr(self, 'reduce_motion', False), height=height/self.scale)
            movement = round(offset * self.scale)
            top += movement
        self._set_round_region(width, height, purchase=purchase, unified=unified)
        # HWND_TOPMOST + SWP_NOACTIVATE; self-tests deliberately omit SHOWWINDOW.
        flags = 0x0010 | (0 if self.self_test else 0x0040)
        if not self.user32.SetWindowPos(self.hwnd, wintypes.HWND(-1), left, top, width, height, flags):
            raise ctypes.WinError(ctypes.get_last_error())
        self.user32.InvalidateRect(self.hwnd, None, False)
        self.user32.UpdateWindow(self.hwnd)
        if self.callback_failed:
            raise RuntimeError("Window callback failed")

    def _show(self, packet):
        self._notice_started = time.monotonic()
        self._notice_duration = _duration_seconds(packet.get('duration_seconds'))
        self.deadline = self._notice_started + self._notice_duration
        animation = wintypes.BOOL(True)
        if self.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(animation), 0):
            self.reduce_motion = not bool(animation.value)
        self._position(packet)
        if not self.self_test and not self.user32.SetTimer(self.hwnd, ANIMATION_TIMER, ANIMATION_MS, None):
            raise OSError('Não foi possível iniciar a animação do aviso.')

    def _apply_notice_alpha(self, packet, factor):
        target = _transparency_alpha(packet.get('transparency', getattr(self, 'transparency', 20)))
        if not self.user32.SetLayeredWindowAttributes(self.hwnd, 0, round(target * factor), 2):
            raise OSError('Não foi possível atualizar a transparência do aviso.')

    def _animate_notice(self):
        if not self.packet or self.packet.get('type') in {'purchase', 'unified'} or not getattr(self, '_notice_anchor', None):
            return
        now = time.monotonic()
        if now >= self.deadline:
            self._hide()
            self._resume_purchase()
            return
        if self._focus_hidden:
            return
        left, top, width, height = self._notice_anchor
        alpha, offset, _ = _notice_frame(now - self._notice_started, self._notice_duration,
                                        getattr(self, 'reduce_motion', False), height=height/self.scale)
        movement = round(offset * self.scale)
        if not self.user32.SetWindowPos(self.hwnd, wintypes.HWND(-1), left, top + movement,
                                       width, height, 0x0015):  # NOSIZE | NOZORDER | NOACTIVATE
            raise OSError('Não foi possível mover o aviso.')
        self.user32.InvalidateRect(self.hwnd, None, False)

    def _apply_transparency(self, transparency):
        alpha = _transparency_alpha(transparency)
        if not self.user32.SetLayeredWindowAttributes(self.hwnd, 0, alpha, 2):
            raise ctypes.WinError(ctypes.get_last_error())

    def _set_appearance(self, packet):
        self.transparency = _transparency(packet["transparency"])
        self.purchase_transparency = _transparency(packet["purchase_transparency"])
        if self.purchase_packet is not None:
            self.purchase_packet["transparency"] = self.purchase_transparency
        if self.packet is not None and self.packet.get('type') != 'unified':
            value = self.purchase_transparency if self.packet.get("type") == "purchase" else self.transparency
            self._apply_transparency(value)
            self.packet["transparency"] = value

    def _set_purchase(self, packet):
        items = packet.get("items", [])
        if any(item.get("owned") for item in items[:-1]):
            packet = {**packet, "items": [item for item in items[:-1] if not item.get("owned")] + items[-1:]}
        self.purchase_packet = packet
        # Queue transit consumes the lease too; old data never gets five new seconds.
        lease = packet.get('preview_lease_seconds', PURCHASE_LEASE_SECONDS) if packet.get('preview') else PURCHASE_LEASE_SECONDS
        remaining = max(0.0, lease - max(0.0, time.time() - packet["created_at"]))
        self.purchase_deadline = time.monotonic() + remaining
        if not self.deadline and (packet.get('preview') or not (getattr(self, 'unified_packet', None) and time.monotonic() < self.unified_deadline)) and remaining:
            self._position(packet, purchase=True)

    def _clear_purchase(self):
        self.purchase_packet = None
        self.purchase_deadline = 0.0
        if self.packet and self.packet.get("type") == "purchase":
            self._hide()

    def _resume_purchase(self):
        if getattr(self, 'purchase_packet', None) and self.purchase_packet.get('preview') and time.monotonic() < self.purchase_deadline:
            self._position(self.purchase_packet, purchase=True)
        elif getattr(self, 'unified_packet', None) and time.monotonic() < self.unified_deadline:
            self._position(self.unified_packet)
        elif self.purchase_packet and time.monotonic() < self.purchase_deadline:
            self._position(self.purchase_packet, purchase=True)

    def _hide(self):
        if hasattr(self.user32, 'KillTimer'):
            self.user32.KillTimer(self.hwnd, ANIMATION_TIMER)
        self._notice_anchor = None
        self.user32.ShowWindow(self.hwnd, 0)
        self.packet = None
        self.deadline = 0.0
        self._focus_hidden = False

    def _poll(self):
        self.timer_fired = True
        if self.self_test:
            self.user32.PostQuitMessage(0)
            return
        if self.purchase_deadline and time.monotonic() >= self.purchase_deadline:
            self._clear_purchase()
            self._resume_purchase()
        if getattr(self, 'unified_deadline', 0) and time.monotonic() >= self.unified_deadline:
            expired = self.unified_packet
            self.unified_deadline = 0.0
            if expired:
                stale = dict(expired)
                stale['data'] = {'state': 'dados desatualizados',
                                 'fields': dict.fromkeys(expired['data']['fields']),
                                 'inventory': None, 'build': [], 'events': []}
                self.unified_packet = stale
                self.unified_deadline = float('inf')
                if not self.deadline and not (getattr(self, 'purchase_packet', None) and self.purchase_packet.get('preview') and time.monotonic() < self.purchase_deadline):
                    self._position(stale)
        if self.deadline and time.monotonic() >= self.deadline:
            self._hide()
            self._resume_purchase()
        if self.packet is not None:
            allowed = self._allowed_on_screen(self.packet)
            if not allowed and not self._focus_hidden:
                self.user32.ShowWindow(self.hwnd, 0)
                self._focus_hidden = True
            elif allowed and self._focus_hidden:
                self._position(self.packet, purchase=self.packet.get("type") == "purchase")
        packet = self.inbox.take()
        if packet is None:
            return
        command = packet["type"]
        if command == "stop":
            self.unified_packet = None
            self._clear_purchase()
            self._hide()
            _emit({"type": "stopped"})
            self.user32.PostQuitMessage(0)
        elif command == "clear":
            self.unified_packet = None
            self.unified_deadline = 0.0
            self._clear_purchase()
            self._hide()
            _emit({"type": "cleared"})
        elif command == "purchase_clear":
            self._clear_purchase()
            _emit({"type": "cleared", "id": packet["id"]})
        elif command == 'unified_clear':
            self.unified_packet = None
            self.unified_deadline = 0.0
            if self.packet and self.packet.get('type') == 'unified':
                self._hide()
                self._resume_purchase()
            _emit({'type': 'cleared', 'id': packet['id']})
        elif command == "appearance":
            self._set_appearance(packet)
            _emit({"type": "appearance"})
        elif time.time() - packet["created_at"] > MAX_PENDING_AGE:
            _emit({"type": "skipped", "id": packet["id"], "reason": "expired"})
        else:
            if command == 'unified':
                self.unified_packet = packet
                self.unified_deadline = time.monotonic() + max(0, PURCHASE_LEASE_SECONDS - max(0, time.time() - packet['created_at']))
                if not self.deadline and self.unified_deadline > time.monotonic() and not (getattr(self, 'purchase_packet', None) and self.purchase_packet.get('preview') and time.monotonic() < self.purchase_deadline):
                    self._position(packet)
            elif command == "purchase":
                self._set_purchase(packet)
            else:
                self._show(packet)
            _emit({"type": "sent", "id": packet["id"]})

    def _window_proc(self, hwnd, message, wparam, lparam):
        try:
            if message == 0x0084:  # WM_NCHITTEST: secondary safeguard for our own window.
                return -1  # HTTRANSPARENT; layered + WS_EX_TRANSPARENT also pass mouse input.
            if message == 0x0021:  # WM_MOUSEACTIVATE
                return 3  # MA_NOACTIVATE
            if message == 0x0014:  # WM_ERASEBKGND: the paint handler fills the complete card.
                return 1
            if message == 0x000F:
                self._paint(hwnd)
                return 0
            if message == 0x0113 and wparam == POLL_TIMER:
                self._poll()
                return 0
            if message == 0x0113 and wparam == ANIMATION_TIMER:
                self._animate_notice()
                return 0
            if message == 0x0010:  # WM_CLOSE
                self.user32.DestroyWindow(hwnd)
                return 0
            if message == 0x0002:  # WM_DESTROY
                self.user32.PostQuitMessage(0)
                return 0
        except Exception:
            # Never allow a Python exception to escape the native callback.
            self.callback_failed = True
            try:
                _emit({"type": "error", "message": "Não foi possível atualizar a sobreposição."})
            except (OSError, UnicodeError):
                # The parent may have closed the pipe while this window exits.
                pass
            finally:
                self.user32.PostQuitMessage(1)
            return 0
        return self.user32.DefWindowProcW(hwnd, message, wparam, lparam)

    def run(self):
        message = wintypes.MSG()
        while True:
            result = self.user32.GetMessageW(ctypes.byref(message), None, 0, 0)
            if result == -1:
                raise ctypes.WinError(ctypes.get_last_error())
            if result == 0:
                return int(message.wParam)
            self.user32.TranslateMessage(ctypes.byref(message))
            self.user32.DispatchMessageW(ctypes.byref(message))

    def verify_hidden(self):
        # Exercise layout without ever setting WS_VISIBLE.
        self._show({"title": "Teste oculto", "body": "Verificação da janela própria.", "kind": "test"})
        alert_layout_hidden = not bool(self.user32.IsWindowVisible(self.hwnd))

        def font_heights():
            heights = []
            for font in self.fonts:
                info = self.LOGFONT()
                if self.gdi32.GetObjectW(font, ctypes.sizeof(info), ctypes.byref(info)) != ctypes.sizeof(info):
                    raise ctypes.WinError(ctypes.get_last_error())
                heights.append(info.height)
            return heights

        alert_font_heights = font_heights()
        alert_scale = self.scale
        self.deadline = 0.0
        self._set_purchase({"type": "purchase", "id": "hidden", "created_at": time.time(), "monitor": "primary", "gold": 650,
                            "items": _purchase_items([
                                {"item_id": 1036, "cost": 350, "owned": False, "affordable": True},
                                {"item_id": 1028, "cost": 400, "owned": False, "affordable": True},
                                {"item_id": 3044, "cost": 750, "owned": False, "affordable": False},
                            ], 650)})
        purchase_layout_hidden = not bool(self.user32.IsWindowVisible(self.hwnd))
        bounds, client = wintypes.RECT(), wintypes.RECT()
        monitor = self.user32.MonitorFromWindow(self.hwnd, 2)
        info = self.MONITORINFO()
        info.cbSize = ctypes.sizeof(info)
        if (not self.user32.GetWindowRect(self.hwnd, ctypes.byref(bounds))
                or not self.user32.GetClientRect(self.hwnd, ctypes.byref(client))
                or not self.user32.GetMonitorInfoW(monitor, ctypes.byref(info))):
            raise ctypes.WinError(ctypes.get_last_error())
        expected = _purchase_bounds(info.rcMonitor, self.scale)
        actual = (bounds.left, bounds.top, bounds.right - bounds.left, bounds.bottom - bounds.top)
        expected_heights = [-round(size * self.scale) for size, _ in PURCHASE_FONT_SPECS]
        purchase_font_heights = font_heights()
        last_row_bottom = round(51 * self.scale)
        compact_layout_passed = (actual == expected and last_row_bottom <= client.bottom
                                 and purchase_font_heights == expected_heights
                                 and alert_font_heights == [-round(size * alert_scale) for size in (10, 13, 11)])
        purchase_layout = {"logical_size": list(PURCHASE_SIZE), "bounds": list(actual),
                           "monitor_area": [info.rcMonitor.left, info.rcMonitor.top,
                                            info.rcMonitor.right, info.rcMonitor.bottom],
                           "scale": self.scale, "expected_bounds": list(expected),
                           "font_heights": purchase_font_heights, "expected_font_heights": expected_heights,
                           "last_row_bottom": last_row_bottom, "client_height": client.bottom,
                           "icon_size": round(PURCHASE_ICON_SIZE * self.scale), "passed": compact_layout_passed}
        self.run()
        style = self.user32.GetWindowLongW(self.hwnd, -20)
        styles = {name: bool(style & value) for name, value in EX_STYLES.items()}
        hit_test = self.user32.SendMessageW(self.hwnd, 0x0084, 0, 0)
        mouse_activate = self.user32.SendMessageW(self.hwnd, 0x0021, 0, 0)
        hidden = not bool(self.user32.IsWindowVisible(self.hwnd))
        foreground = self.user32.GetForegroundWindow()
        foreground_unchanged = foreground == self.foreground_before
        foreground_not_overlay = foreground != self.hwnd
        monitor_is_primary = self.user32.MonitorFromWindow(self.hwnd, 2) == self.user32.MonitorFromWindow(None, 1)
        passed = all(styles.values()) and hit_test == -1 and mouse_activate == 3 and hidden and alert_layout_hidden and purchase_layout_hidden and compact_layout_passed and foreground_not_overlay and monitor_is_primary and self.timer_fired and not self.callback_failed
        # A user can change focus while the test runs; report that separately.
        return {"type": "self_test", "available": True, "passed": passed, "styles": styles,
                "hit_test": hit_test, "mouse_activate": mouse_activate,
                "timer_fired": self.timer_fired, "window_hidden": hidden,
                "foreground_unchanged": foreground_unchanged,
                "foreground_not_overlay": foreground_not_overlay,
                "monitor": "primary", "monitor_is_primary": monitor_is_primary, "silent": True,
                "alert_layout_hidden": alert_layout_hidden, "purchase_layout_hidden": purchase_layout_hidden,
                "alert_font_heights": alert_font_heights, "alert_scale": alert_scale,
                "purchase_layout": purchase_layout}

    def close(self):
        if self.hwnd and self.user32.IsWindow(self.hwnd):
            self.user32.KillTimer(self.hwnd, ANIMATION_TIMER)
            self.user32.KillTimer(self.hwnd, POLL_TIMER)
            self.user32.DestroyWindow(self.hwnd)
        self.hwnd = None
        for font in self.fonts:
            self.gdi32.DeleteObject(font)
        self.fonts = []
        if self.gdiplus is not None:
            for bitmap in self.bitmaps.values():
                self.gdiplus.GdipDisposeImage(bitmap)
            self.bitmaps.clear()
            self.gdiplus.GdiplusShutdown(self.gdiplus_token)
            self.gdiplus = None
        if self._class_registered:
            self.user32.UnregisterClassW(self.class_name, self.instance)
            self._class_registered = False


def main():
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if os.name != "nt":
        _emit({"type": "ready", "available": False, "message": "A sobreposição funciona somente no Windows."})
        return 1
    arguments = sys.argv[1:]
    self_test = "--self-test" in arguments
    if self_test:
        arguments = arguments.copy()
        arguments.remove("--self-test")
    item_icon_dir = None
    if len(arguments) == 2 and arguments[0] == "--item-icon-dir" and Path(arguments[1]).is_absolute():
        item_icon_dir = arguments[1]
        arguments = []
    if arguments:
        _emit({"type": "error", "message": "Argumento da sobreposição inválido."})
        return 1
    window = None
    try:
        inbox = _Inbox()
        window = _WindowsOverlay(inbox, self_test=self_test, item_icon_dir=item_icon_dir)
        window.create()
        if self_test:
            result = window.verify_hidden()
            _emit(result)
            return 0 if result["passed"] else 1
        _emit({"type": "ready", "available": True, "message": "Sobreposição silenciosa pronta; exibição ainda depende de confirmação visual."})
        threading.Thread(target=_read_stdin, args=(inbox,), daemon=True, name="setup-overlay-input").start()
        return window.run()
    except (OSError, ValueError, RuntimeError, AttributeError):
        _emit({"type": "error", "available": False, "message": "Não foi possível iniciar a sobreposição do Windows."})
        return 1
    finally:
        if window is not None:
            window.close()


if __name__ == "__main__":
    raise SystemExit(main())
