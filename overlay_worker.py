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
from overlay_layouts import (DEFAULT_OVERLAY_LAYOUTS, GAME_MODES, PANEL_DIMENSIONS, choose_secondary_monitor,
                             normalized_bounds, studio_bounds, validate_component)


MAX_LINE = 4096
MAX_QUEUE = 4
MAX_PENDING_AGE = 5.0
DISPLAY_SECONDS = 7.0
PURCHASE_LEASE_SECONDS = 5.0
PURCHASE_ICON_SIZE = 28
PURCHASE_CELL_WIDTH = 44
PURCHASE_GAP = 10
PURCHASE_PADDING = 8
PURCHASE_HEIGHT = 56
MAX_PURCHASE_STEPS = 17
UNIFIED_WIDTH = PANEL_DIMENSIONS['purchase'][0]
UNIFIED_HEIGHTS = {'objectives': 82, 'farm': 66, 'purchase': 84}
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
VK_TAB = 0x09
VK_LBUTTON = 0x01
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


def _notice_frame(elapsed, duration, reduced=False, height=50, *, slide=True):
    """Opacity, upward offset and remaining time; no extension of the lease."""
    remaining = max(0.0, min(1.0, 1 - elapsed / duration))
    if reduced:
        return (1.0 if elapsed < duration else 0.0), 0.0, remaining
    progress = min(1.0, max(0.0, elapsed / .16), max(0.0, (duration - elapsed) / .16))
    eased = 1 - (1 - progress) ** 3
    if not slide:
        return eased, 0.0, remaining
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


def _unified_data(data):
    def value(number, maximum, *, integer=False):
        types = (int,) if integer else (int, float)
        if type(number) not in types or not 0 <= number <= maximum:
            raise ValueError('Invalid overlay metric')
        return number

    if not isinstance(data, dict) or data.get('state') not in ('partida ativa', 'prévia'):
        raise ValueError('Invalid unified data')
    objectives = data.get('objectives')
    if not isinstance(objectives, list) or len(objectives) > 4:
        raise ValueError('Invalid objectives')
    clean_objectives = []
    for row in objectives:
        name = _clean_text(row.get('name'), 24) if isinstance(row, dict) else ''
        if not name:
            raise ValueError('Invalid objective name')
        clean_objectives.append({'name': name, 'remaining': value(row.get('remaining'), 3600, integer=True)})
    farm = data.get('farm')
    if farm is not None:
        if (not isinstance(farm, dict) or type(farm.get('support')) is not bool
                or not isinstance(farm.get('kda'), list) or len(farm['kda']) != 3):
            raise ValueError('Invalid farm metric')
        farm = {key: None if farm.get(key) is None else value(farm[key], 10000)
                for key in ('rate', 'goal', 'level')} | {
                    'support': farm['support'],
                    'kda': [None if stat is None else value(stat, 10000, integer=True) for stat in farm['kda']]}
    purchase = data.get('purchase')
    if purchase is not None:
        name = _clean_text(purchase.get('name'), 70) if isinstance(purchase, dict) else ''
        if not name:
            raise ValueError('Invalid purchase name')
        gold = value(purchase.get('gold'), 1000000, integer=True)
        purchase = {'gold': gold, 'name': name, 'items': _purchase_items(purchase.get('items'), gold),
                    'missing_gold': value(purchase.get('missing_gold'), 1000000, integer=True)}
    if not (clean_objectives or farm or purchase):
        raise ValueError('No overlay modules')
    return {'state': data['state'], 'time': value(data.get('time'), 1000000, integer=True),
            'objectives': clean_objectives, 'farm': farm, 'purchase': purchase}


def _unified_height(data):
    return 36 + sum(height for module, height in UNIFIED_HEIGHTS.items() if data.get(module))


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
    if command in {"clear", "notices_clear", "stop"}:
        return {"type": command}
    if command == "appearance":
        return {"type": command, "transparency": _transparency(packet.get("transparency")),
                "purchase_transparency": _transparency(packet.get("purchase_transparency"))}
    if command not in {"notify", "purchase", "purchase_clear", "unified", "unified_clear", "panels"}:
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
    context = {}
    if command == 'panels' or command == 'notify' and packet.get('studio_panel') == 'alerts':
        mode, revision = packet.get('mode'), packet.get('revision')
        if mode not in GAME_MODES or type(revision) is not int or revision < 0:
            raise ValueError("Invalid overlay context")
        context = {'mode': mode, 'revision': revision}
    if command == 'panels':
        panels = packet.get('panels')
        distributed = {'farm', 'objectives', 'next_purchase'} if mode == 'RIFT' else {'next_purchase'}
        if (not isinstance(panels, dict) or not panels
                or not (panels.keys() == {'purchase'} or panels.keys() <= distributed)):
            raise ValueError('Invalid overlay panels')
        parsed = {}
        for name, row in panels.items():
            if not isinstance(row, dict):
                raise ValueError('Invalid overlay panel')
            data = _unified_data(row.get('data'))
            if name != 'purchase':
                module = 'purchase' if name == 'next_purchase' else name
                if not data[module] or any(data[key] for key in UNIFIED_HEIGHTS if key != module):
                    raise ValueError('Invalid overlay panel data')
            parsed[name] = {'type': 'unified', 'studio_panel': name, **context,
                            'layout': validate_component(row.get('layout'), panel=name), 'data': data,
                            'monitor': monitor, 'transparency': _transparency(packet.get('transparency', 0)),
                            'preview': preview}
        return {'type': command, 'id': identifier, 'created_at': created, 'panels': parsed,
                'duration_seconds': _duration_seconds(packet.get('duration_seconds')) if preview else PURCHASE_LEASE_SECONDS}
    layout_default = DEFAULT_OVERLAY_LAYOUTS["RIFT"]["purchase" if command == "purchase" else "alerts"]
    layout = validate_component(packet.get("layout", layout_default))
    if command == 'unified':
        return {'type': command, 'id': identifier, 'created_at': created, 'monitor': monitor,
                'transparency': _transparency(packet.get('transparency', 0)), 'layout': layout,
                'data': _unified_data(packet.get('data')),
                **({'preview': True, 'duration_seconds': _duration_seconds(packet.get('duration_seconds'))} if preview else {})}
    if command == "purchase":
        gold = packet.get("gold")
        if type(gold) is not int or not 0 <= gold <= 1000000:
            raise ValueError("Invalid purchase gold")
        lease = packet.get('preview_lease_seconds', 5)
        if type(lease) is not int or not 5 <= lease <= 13 or (not preview and lease != 5):
            raise ValueError('Invalid preview lease')
        return {"type": command, "id": identifier, "created_at": created,
                "gold": gold, "items": _purchase_items(packet.get("items"), gold), "monitor": monitor,
                "transparency": _transparency(packet.get("transparency", 0)), "layout": layout,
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
        "transparency": _transparency(packet.get("transparency", 0)),
        "layout": layout,
        **({'studio_panel': 'alerts', **context} if context else {}),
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
            elif packet["type"] == "notices_clear":
                dropped = [old for old in self._packets if old["type"] == "notify"]
                self._packets = collections.deque(old for old in self._packets if old["type"] not in {"notify", "notices_clear"})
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
                old = next((old for old in self._packets if old["type"] in {"notify", "purchase", "unified", "panels"}), None)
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
            if old["type"] in {"notify", "purchase", "unified", "panels"}:
                cancelled = packet is not None and packet["type"] in {"clear", "stop", "purchase_clear", "notices_clear"}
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
    def __init__(self, inbox, self_test=False, item_icon_dir=None, panel_name=None):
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
        self.transparency = 0
        self.purchase_transparency = 0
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
        self.panel_name = panel_name
        self._studio_windows = {}
        self._studio_packets = {}
        self._studio_deadline = 0.0
        self._studio_position = None
        self._interactive = False
        self._drag = None
        self._class_registered = False
        self._configure_api()
        self._configure_gdiplus()
        self.foreground_before = self.user32.GetForegroundWindow()
        self.instance = self.kernel32.GetModuleHandleW(None)
        self.class_name = f"SetupCoachOverlay_{os.getpid()}_{panel_name or 'notices'}"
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
        bind(self.user32, "SetWindowLongW", wintypes.LONG, wintypes.HWND, ctypes.c_int, wintypes.LONG)
        bind(self.user32, "GetAsyncKeyState", ctypes.c_short, ctypes.c_int)
        bind(self.user32, "GetCursorPos", wintypes.BOOL, ctypes.POINTER(wintypes.POINT))
        bind(self.user32, "SetCapture", wintypes.HWND, wintypes.HWND)
        bind(self.user32, "GetCapture", wintypes.HWND)
        bind(self.user32, "ReleaseCapture", wintypes.BOOL)
        bind(self.user32, "LoadCursorW", wintypes.HANDLE, wintypes.HINSTANCE, ctypes.c_void_p)
        bind(self.user32, "SetCursor", wintypes.HANDLE, wintypes.HANDLE)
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
        if self.panel_name is None and not self.user32.SetTimer(self.hwnd, POLL_TIMER, POLL_MS, None):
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
        specs = PURCHASE_FONT_SPECS if purchase else ((11, 700), (14, 700), (12, 400)) if unified else NOTICE_FONT_SPECS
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
            if getattr(self, '_interactive', False):
                for edge in (wintypes.RECT(1, 1, rect.right - 1, 2),
                             wintypes.RECT(1, rect.bottom - 2, rect.right - 1, rect.bottom - 1),
                             wintypes.RECT(1, 1, 2, rect.bottom - 1),
                             wintypes.RECT(rect.right - 2, 1, rect.right - 1, rect.bottom - 1)):
                    self._fill(memory, edge, '29D3FF')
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
        flags = 0x10
        if self.packet.get('studio_panel'):
            title_bottom = min(title_bottom, px(38))
            flags |= 0x8000  # DT_END_ELLIPSIS for a fixed-size notice.
        body_top = title_bottom + px(3)
        body_bottom = body_top + rows[1][1]
        if self.packet.get('studio_panel'):
            body_bottom = min(body_bottom, rect.bottom - px(9))
        self._text(hdc, rows[0][0], wintypes.RECT(px(18),px(5),rect.right-px(18),title_bottom),
                   self.fonts[1], accent, flags)
        self._text(hdc, rows[1][0], wintypes.RECT(px(18),body_top,rect.right-px(18),body_bottom),
                   self.fonts[2], 'E2EEF7', flags)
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
        px = lambda value: round(value * self.scale)
        clock = lambda value: f'{value // 60:02d}:{value % 60:02d}'
        coins = lambda value: f'{value:,}'.replace(',', '.') + ' g'
        short = lambda value: '—' if value is None else f'{value:g}'
        flags = 0x20 | 0x4 | 0x8000  # single line, vertical centering, ellipsis
        width = UNIFIED_WIDTH

        def field(text, left, top, right, height, font, color, align=0):
            self._text(hdc, text, wintypes.RECT(px(left), px(top), px(right), px(top + height)),
                       self.fonts[font], color, flags | align)

        def box(left, top, right, bottom, color):
            self._fill(hdc, wintypes.RECT(px(left), px(top), px(right), px(bottom)), color)

        def card(top, height, icon, title, accent):
            box(8, top, width - 8, top + height - 6, '25374A')
            box(9, top + 1, width - 9, top + height - 7, '111B28')
            box(9, top + 1, 11, top + height - 7, accent)
            field(icon, 18, top + 4, 36, 20, 1, accent)
            field(title, 38, top + 4, width - 18, 20, 0, 'F5F7FA')

        self.gdi32.SetBkMode(hdc, 1)
        field('SOMON · PRÉVIA' if self.packet.get('preview') else 'SOMON · AO VIVO',
              14, 5, width - 75, 22, 0, '29D3FF')
        field(clock(data['time']), width - 70, 5, width - 14, 22, 1, 'F5F7FA', 2)
        top = 30
        if data['objectives']:
            height = UNIFIED_HEIGHTS['objectives']
            card(top, height, '◷', 'OBJETIVOS', '29D3FF')
            field('Estimativa', width - 85, top + 4, width - 18, 20, 2, 'A8B9CE', 2)
            for index, objective in enumerate(data['objectives']):
                left, y = 17 + (index % 2) * 162, top + 26 + (index // 2) * 22
                box(left, y, left + 158, y + 20, '0A0D12')
                remaining = objective['remaining']
                accent = 'F5B301' if remaining == 0 else 'FA8C96' if remaining < 60 else '9BDEFA'
                field(objective['name'], left + 5, y, left + 105, 20, 2, 'F5F7FA')
                field(clock(remaining) if remaining else 'VIVO', left + 105, y, left + 152, 20, 0, accent, 2)
            top += height

        if farm := data['farm']:
            height = UNIFIED_HEIGHTS['farm']
            card(top, height, '▥', 'RITMO DE FARM', '2F80ED')
            rate, goal = farm['rate'], farm['goal']
            stats = f"Nv. {short(farm['level'])} · KDA " + '/'.join(short(value) for value in farm['kda'])
            field(stats, width - 153, top + 4, width - 18, 20, 2, 'B8CADC', 2)
            if rate is None or not goal:
                message = 'Suporte · foco em visão e jogo em equipe' if farm['support'] else (
                    'Aguardando a primeira leitura de CS/min' if goal else 'Meta disponível quando a rota for identificada')
                field(message, 18, top + 27, width - 18, 20, 2, 'B8CADC')
            else:
                progress = rate / goal
                accent = '53D9AC' if progress >= 1 else 'F5B301' if progress >= .85 else 'FA8C96'
                metric = f'{rate:.1f} / {goal:.1f} CS/min'.replace('.', ',')
                field(metric, 18, top + 23, width - 18, 21, 1, accent)
                box(18, top + 47, width - 18, top + 52, '25374A')
                if progress > 0:
                    box(18, top + 47, 18 + (width - 36) * min(progress, 1), top + 52, accent)
            top += height

        if purchase := data['purchase']:
            card(top, UNIFIED_HEIGHTS['purchase'], '◇', 'PRÓXIMA COMPRA', 'F5B301')
            field(coins(purchase['gold']), width - 115, top + 4, width - 18, 20, 1, 'F5B301', 2)
            target = purchase['items'][-1]
            missing = purchase['missing_gold']
            status = f'Faltam {coins(missing)}' if missing else 'Sem vaga' if target['needs_slot'] else 'Ouro suficiente'
            field(purchase['name'], 18, top + 24, width - 128, 20, 2, 'F5F7FA')
            field(status, width - 127, top + 24, width - 18, 20, 0, 'F5B301' if not missing else 'A8B9CE', 2)
            path = [item for item in purchase['items'][:-1] if not item.get('owned')]
            visible = path[:7] + [target]
            for index, item in enumerate(visible):
                left = 18 + index * 35
                border = 'F5B301' if item['affordable'] and not item['needs_slot'] else '25374A'
                box(left, top + 46, left + 24, top + 70, border)
                box(left + 1, top + 47, left + 23, top + 69, '0A0D12')
                if not self._draw_icon(hdc, item, px(left + 1), px(top + 47), max(1, px(22))):
                    field('◇', left, top + 46, left + 24, 24, 0, 'A8B9CE', 1)
                if item is not target:
                    marker = '…' if len(path) > 7 and index == 6 else '›'
                    field(marker, left + 24, top + 46, left + 35, 24, 2, '29D3FF', 1)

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
            width = monitor_width if packet.get('studio_panel') else min(
                monitor_width, round(480*self.scale), max(round(260*self.scale), max(natural)+2*margin))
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
        if getattr(self, '_interactive', False) and not packet.get('studio_panel'):
            self._set_interactive(False)
        self._apply_transparency(packet.get("transparency", getattr(
            self, "purchase_transparency" if purchase else "transparency", 0)))
        custom_layout = "layout" in packet
        component = validate_component(packet.get("layout", DEFAULT_OVERLAY_LAYOUTS["RIFT"]["purchase" if purchase else "alerts"]))
        studio_panel = packet.get('studio_panel')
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
        card_width, card_height = ((_purchase_width(count), PURCHASE_HEIGHT) if purchase else
                                   (UNIFIED_WIDTH, _unified_height(packet['data'])) if unified else NOTICE_SIZE)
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
        positioning_flags = 0x0010
        if not (unified and self.packet and self.packet.get('type') == 'unified' and not self._focus_hidden):
            positioning_flags |= 0x0080
        if not self.user32.SetWindowPos(self.hwnd, wintypes.HWND(-1), left, top, width, height, positioning_flags):
            raise ctypes.WinError(ctypes.get_last_error())
        dpi = self.user32.GetDpiForWindow(self.hwnd) if hasattr(self.user32, "GetDpiForWindow") else 96
        self.scale = max(1.0, (dpi or 96) / 96.0)
        if studio_panel:
            self._studio_work = work
            self._studio_monitor = monitor
            (x, y, width, height), self.scale = studio_bounds(
                work.right - work.left, work.bottom - work.top, component, studio_panel, self.scale,
                content_height=_unified_height(packet['data']) if studio_panel == 'purchase' else None)
            left, top = work.left + x, work.top + y
        elif not custom_layout:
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
        elif unified:
            self.scale = min(self.scale, width / card_width, height / card_height)
            width = max(1, round(card_width * self.scale))
            height = max(1, round(card_height * self.scale))
        self._make_fonts(self.scale, purchase=purchase, **({'unified': True} if unified else {}))
        if notch:
            measured_width, measured_height, self._notice_text = self._measure_notice(
                packet, width if studio_panel else work.right - work.left)
            if not studio_panel:
                width, height = measured_width, measured_height
            if custom_layout:
                height = min(height, work.bottom - work.top)
                left = max(work.left, min(work.right - width, left))
                top = max(work.top, min(work.bottom - height, top))
            else:
                center = (work.left + work.right) // 2
                left = max(work.left, min(work.right - width, center - width // 2))
                top = work.top
        self.packet = packet
        self._focus_hidden = False
        if notch and getattr(self, '_notice_started', None) is not None:
            self._notice_anchor = (left, top, width, height)
            self._notice_slide = not packet.get('preview') and top <= work.top + round(40 * self.scale)
            alpha, offset, _ = _notice_frame(time.monotonic() - self._notice_started, self._notice_duration,
                                            self.self_test or getattr(self, 'reduce_motion', False),
                                            height=height/self.scale, slide=self._notice_slide)
            if not self._notice_slide:
                self._apply_notice_alpha(packet, alpha)
            top += round(offset * self.scale)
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
        if packet.get('studio_panel'):
            if getattr(self, '_drag', None) is not None:
                self._end_drag()
            packet = self._studio_positioned(packet)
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
        target = _transparency_alpha(packet.get('transparency', getattr(self, 'transparency', 0)))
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
        slide = getattr(self, '_notice_slide', True)
        alpha, offset, _ = _notice_frame(now - self._notice_started, self._notice_duration,
                                        getattr(self, 'reduce_motion', False), height=height/self.scale, slide=slide)
        if slide and not getattr(self, '_drag', None):
            movement = round(offset * self.scale)
            if not self.user32.SetWindowPos(self.hwnd, wintypes.HWND(-1), left, top + movement,
                                           width, height, 0x0015):  # NOSIZE | NOZORDER | NOACTIVATE
                raise OSError('Não foi possível mover o aviso.')
        elif not slide:
            self._apply_notice_alpha(self.packet, alpha)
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
        if getattr(self, '_interactive', False):
            self._set_interactive(False)
        if hasattr(self.user32, 'KillTimer'):
            self.user32.KillTimer(self.hwnd, ANIMATION_TIMER)
        self._notice_anchor = None
        self.user32.ShowWindow(self.hwnd, 0)
        self.packet = None
        self.deadline = 0.0
        self._focus_hidden = False

    def _studio_positioned(self, packet):
        # The preview shows the current Studio draft, independently of the last in-game drag.
        if packet.get('preview'):
            return packet
        position = self._studio_position
        if position is not None:
            mode, revision, x, y = position
            if (mode, revision) == (packet['mode'], packet['revision']):
                return {**packet, 'layout': {**packet['layout'], 'x': x, 'y': y}}
            self._studio_position = None
        return packet

    def _set_interactive(self, enabled):
        if enabled == self._interactive:
            return
        if not enabled:
            self._end_drag()
        style = self.user32.GetWindowLongW(self.hwnd, -20)  # GWL_EXSTYLE
        transparent = EX_STYLES['transparent']
        style = (style & ~transparent) if enabled else (style | transparent)
        ctypes.set_last_error(0)
        if not self.user32.SetWindowLongW(self.hwnd, -20, style) and ctypes.get_last_error():
            raise ctypes.WinError(ctypes.get_last_error())
        self._interactive = enabled
        if not self.user32.SetWindowPos(self.hwnd, None, 0, 0, 0, 0, 0x0037):
            raise ctypes.WinError(ctypes.get_last_error())
        self.user32.InvalidateRect(self.hwnd, None, False)

    def _start_drag(self):
        point, bounds = wintypes.POINT(), wintypes.RECT()
        if (self._drag is None and self.user32.GetAsyncKeyState(VK_TAB) & 0x8000
                and self._game_is_foreground() and self.user32.GetCursorPos(ctypes.byref(point))
                and self.user32.GetWindowRect(self.hwnd, ctypes.byref(bounds))):
            self._drag = (point.x, point.y, bounds, (bounds.left, bounds.top))
            self.user32.SetCapture(self.hwnd)

    def _move_drag(self):
        if self._drag is None:
            return
        mouse_x, mouse_y, bounds, previous = self._drag
        point = wintypes.POINT()
        if not self.user32.GetCursorPos(ctypes.byref(point)):
            return
        width, height = bounds.right - bounds.left, bounds.bottom - bounds.top
        work = self._studio_work
        x = max(work.left, min(work.right - width, bounds.left + point.x - mouse_x))
        y = max(work.top, min(work.bottom - height, bounds.top + point.y - mouse_y))
        if (x, y) == previous:
            return
        if not self.user32.SetWindowPos(self.hwnd, None, x, y, 0, 0, 0x0015):
            raise ctypes.WinError(ctypes.get_last_error())
        self._drag = (mouse_x, mouse_y, bounds, (x, y))

    def _end_drag(self, *, commit=True):
        if self._drag is None:
            return
        _, _, bounds, (left, top) = self._drag
        self._drag = None
        if self.user32.GetCapture() == self.hwnd:
            self.user32.ReleaseCapture()
        if not commit or (left, top) == (bounds.left, bounds.top):
            return
        packet, work = self.packet, self._studio_work
        mode, revision = packet['mode'], packet['revision']
        x = (left - work.left) / (work.right - work.left)
        y = (top - work.top) / (work.bottom - work.top)
        self._studio_position = (mode, revision, x, y)
        self.packet = self._studio_positioned(packet)
        if self._notice_anchor is not None:
            _, _, width, height = self._notice_anchor
            self._notice_anchor = left, top, width, height
            slide = top <= work.top + round(40 * self.scale)
            if slide and not self._notice_slide:
                self._apply_notice_alpha(packet, 1.0)
            self._notice_slide = slide
        _emit({'event': 'layout_moved', 'mode': mode, 'revision': revision,
               'panel': packet['studio_panel'], 'x': x, 'y': y})

    def _poll_drag(self, enabled):
        if self._drag is not None and enabled:
            self._move_drag()
            if not self.user32.GetAsyncKeyState(VK_LBUTTON) & 0x8000:
                self._end_drag()
        self._set_interactive(enabled)

    def _clear_studio_panels(self):
        self._studio_packets = {}
        self._studio_deadline = 0.0
        for window in getattr(self, '_studio_windows', {}).values():
            if window.packet is not None:
                window._hide()
            window._studio_position = None

    def _refresh_studio(self):
        packets = getattr(self, '_studio_packets', {})
        if packets and time.monotonic() >= self._studio_deadline:
            self._clear_studio_panels()
            packets = {}
        notice = self.packet if self.packet and self.packet.get('studio_panel') == 'alerts' else None
        if not (packets or notice or getattr(self, '_interactive', False)):
            return
        live = (notice and not notice.get('preview')) or any(not packet['preview'] for packet in packets.values())
        foreground = bool(live and not self.self_test and self._game_is_foreground())
        tab = bool(foreground and self.user32.GetAsyncKeyState(VK_TAB) & 0x8000)
        self._poll_drag(bool(tab and notice and not notice.get('preview') and not self._focus_hidden))
        for name, window in self._studio_windows.items():
            packet = packets.get(name)
            if not (packet and packet['layout']['visible']
                    and (packet['preview'] or foreground and (packet['layout']['display'] == 'always' or tab))):
                if window.packet is not None:
                    window._hide()
                continue
            previous = window.packet
            packet = window._studio_positioned(packet)
            same_context = previous and all(previous[key] == packet[key] for key in ('mode', 'revision', 'monitor', 'preview'))
            if not same_context:
                window._end_drag(commit=False)
            same_geometry = (same_context and not window._focus_hidden and previous['layout'] == packet['layout']
                             and previous['transparency'] == packet['transparency']
                             and (name != 'purchase' or _unified_height(previous['data']) == _unified_height(packet['data']))
                             and (packet['monitor'] != 'active' or window._studio_monitor == self._select_monitor('active')))
            if not same_geometry and window._drag is None:
                window._position(packet)
            elif same_geometry and previous != packet:
                window.packet = packet
                window.user32.InvalidateRect(window.hwnd, None, False)
            window._poll_drag(tab and not packet['preview'] and not window._focus_hidden)

    def _set_studio_panels(self, packet):
        for name in packet['panels'].keys() - self._studio_windows.keys():
            window = _WindowsOverlay(self.inbox, self_test=self.self_test, item_icon_dir=self.item_icon_dir, panel_name=name)
            self._studio_windows[name] = window
            window.create()
        self._studio_packets = packet['panels']
        self._studio_deadline = time.monotonic() + max(
            0, packet['duration_seconds'] - max(0, time.time() - packet['created_at']))
        self._refresh_studio()

    def _poll(self):
        self.timer_fired = True
        if self.self_test:
            self.user32.PostQuitMessage(0)
            return
        if self.purchase_deadline and time.monotonic() >= self.purchase_deadline:
            self._clear_purchase()
            self._resume_purchase()
        if getattr(self, 'unified_deadline', 0) and time.monotonic() >= self.unified_deadline:
            self.unified_packet = None
            self.unified_deadline = 0.0
            if self.packet and self.packet.get('type') == 'unified':
                self._hide()
                self._resume_purchase()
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
        self._refresh_studio()
        packet = self.inbox.take()
        if packet is None:
            return
        command = packet["type"]
        if command == "stop":
            self._clear_studio_panels()
            self.unified_packet = None
            self._clear_purchase()
            self._hide()
            _emit({"type": "stopped"})
            self.user32.PostQuitMessage(0)
        elif command == "clear":
            self._clear_studio_panels()
            self._studio_position = None
            self.unified_packet = None
            self.unified_deadline = 0.0
            self._clear_purchase()
            self._hide()
            _emit({"type": "cleared"})
        elif command == 'notices_clear':
            if self.deadline:
                self._hide()
                self._resume_purchase()
        elif command == "purchase_clear":
            self._clear_purchase()
            _emit({"type": "cleared", "id": packet["id"]})
        elif command == 'unified_clear':
            self._clear_studio_panels()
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
            if command == 'panels':
                self._set_studio_panels(packet)
            elif command == 'unified':
                self.unified_packet = packet
                lease = packet['duration_seconds'] if packet.get('preview') else PURCHASE_LEASE_SECONDS
                self.unified_deadline = time.monotonic() + max(0, lease - max(0, time.time() - packet['created_at']))
                if packet.get('preview'):
                    if self.deadline:
                        self._hide()
                    self._clear_purchase()
                purchase_preview = self.purchase_packet and self.purchase_packet.get('preview') and time.monotonic() < self.purchase_deadline
                if not self.deadline and not purchase_preview and time.monotonic() < self.unified_deadline:
                    previous = self.packet
                    same_position = (previous and previous.get('type') == 'unified' and not self._focus_hidden
                                     and all(previous.get(key) == packet.get(key) for key in ('monitor', 'layout', 'transparency', 'preview'))
                                     and (packet.get('monitor') != 'active' or previous.get('preview'))
                                     and _unified_height(previous['data']) == _unified_height(packet['data']))
                    if same_position:
                        self.packet = packet
                        self.user32.InvalidateRect(self.hwnd, None, False)
                    else:
                        self._position(packet)
            elif command == "purchase":
                self._set_purchase(packet)
            else:
                self._show(packet)
            _emit({"type": "sent", "id": packet["id"]})

    def _window_proc(self, hwnd, message, wparam, lparam):
        try:
            if message == 0x0084:  # WM_NCHITTEST: secondary safeguard for our own window.
                return 1 if getattr(self, '_interactive', False) else -1  # HTCLIENT / HTTRANSPARENT
            if message == 0x0021:  # WM_MOUSEACTIVATE
                return 3  # MA_NOACTIVATE
            if getattr(self, '_interactive', False):
                if message == 0x0020:  # WM_SETCURSOR
                    self.user32.SetCursor(self.user32.LoadCursorW(None, 32646))  # IDC_SIZEALL
                    return 1
                if message == 0x0201:  # WM_LBUTTONDOWN
                    self._start_drag()
                    return 0
                if message == 0x0200 and self._drag is not None:  # WM_MOUSEMOVE
                    self._move_drag()
                    return 0
                if message in (0x0202, 0x0215, 0x001F):  # mouse release, capture change, cancel mode
                    if message == 0x0215 and self._drag is not None and self.user32.GetAsyncKeyState(VK_LBUTTON) & 0x8000:
                        return 0  # Polling also follows a drag when the game owns mouse capture.
                    if message == 0x0202:
                        self._move_drag()
                    self._end_drag()
                    return 0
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
                if getattr(self, 'panel_name', None) is None:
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
        for window in self._studio_windows.values():
            window.close()
        self._studio_windows.clear()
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
