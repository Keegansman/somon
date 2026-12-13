"""Small validation and geometry helpers for the existing Windows overlay."""
from __future__ import annotations

import math


GAME_MODES = ("RIFT", "ARAM")
PRESET_PANELS = {
    "minimalist": ("alerts",),
    "complete": ("alerts", "purchase"),
    "distributed": ("alerts", "farm", "objectives", "next_purchase"),
}
PANEL_DIMENSIONS = {"alerts": (352, 110), "purchase": (352, 268), "farm": (352, 102),
                    "objectives": (352, 118), "next_purchase": (352, 120)}
PANEL_SCALES = {"compact": .85, "large": 1.15}
PANEL_DISPLAYS = ("always", "tab", "hidden")


def _default_layout(panel, x, y, size="compact"):
    width, height = PANEL_DIMENSIONS[panel]
    scale = PANEL_SCALES[size]
    return {"x": x, "y": y, "w": max(.08, width * scale / 1920), "h": max(.08, height * scale / 1080),
            "visible": True, "display": "always", "size": size}


def _centered_alert_geometry(size):
    box = _default_layout("alerts", 0, 0, size)
    return {"x": round((1.0 - box["w"]) / 2, 4), "y": 0.0, "w": box["w"], "h": box["h"],
            "centered": True}


DEFAULT_OVERLAY_LAYOUTS = {
    mode: {
        "alerts": {**_default_layout("alerts", 0, 0), **_centered_alert_geometry("compact")},
        "purchase": _default_layout("purchase", .05, .13),
        "farm": _default_layout("farm", .03, .15),
        "objectives": _default_layout("objectives", .80, .15),
        "next_purchase": _default_layout("next_purchase", .03, .72),
    } for mode in GAME_MODES
}


def validate_component(value, *, panel=None):
    if not isinstance(value, dict) or set(value) - {"x", "y", "w", "h", "visible", "size", "display", "centered"}:
        raise ValueError("Componente de sobreposição inválido.")
    studio = panel is not None or "size" in value or "display" in value
    legacy_geometry = "size" not in value and "display" not in value and {"w", "h"} <= value.keys()
    fallback = DEFAULT_OVERLAY_LAYOUTS["RIFT"].get(panel or "purchase", {})
    result = {}
    for key in ("x", "y", "w", "h"):
        number = value.get(key, fallback.get(key) if studio and key in ("w", "h") else None)
        if isinstance(number, bool) or not isinstance(number, (int, float)) or not math.isfinite(number):
            raise ValueError("As coordenadas da sobreposição são inválidas.")
        result[key] = float(number)
    if (not 0 <= result["x"] <= 1 or not 0 <= result["y"] <= 1
            or not 0.08 <= result["w"] <= 0.8 or not 0.08 <= result["h"] <= 0.8
            or legacy_geometry and (result["x"] + result["w"] > 1.000001
                                     or result["y"] + result["h"] > 1.000001)):
        raise ValueError("O painel precisa caber dentro da área de prévia.")
    visible = value.get("visible", True if studio else None)
    if type(visible) is not bool:
        raise ValueError("A visibilidade do painel é inválida.")
    if studio:
        display = value.get("display", "always" if visible else "hidden")
        size = value.get("size", "compact")
        if display not in PANEL_DISPLAYS or not isinstance(size, str) or size not in PANEL_SCALES:
            raise ValueError("Visibilidade ou tamanho do painel inválido.")
        result.update(display=display, size=size, visible=display != "hidden")
    else:
        result["visible"] = visible
    if "centered" in value:
        if panel not in (None, "alerts") or type(value["centered"]) is not bool:
            raise ValueError("O alinhamento dos avisos é inválido.")
        result["centered"] = value["centered"]
    return result


def validate_layouts(value):
    if not isinstance(value, dict) or set(value) - {"RIFT", "ARAM"}:
        raise ValueError("Os layouts devem ser separados por modo de jogo.")
    result = {mode: {name: dict(component) for name, component in layout.items()}
              for mode, layout in DEFAULT_OVERLAY_LAYOUTS.items()}
    for mode, layout in value.items():
        if not isinstance(layout, dict) or set(layout) - PANEL_DIMENSIONS.keys():
            raise ValueError("O layout de jogo contém um painel inválido.")
        for name, component in layout.items():
            box = validate_component(component, panel=name)
            if name == "alerts":
                previous_default = (.385 if mode == "RIFT" else .37, .025)
                if box.get("centered", (box["x"], box["y"]) == previous_default):
                    box.update(_centered_alert_geometry(box["size"]))
            result[mode][name] = box
    return result


def studio_bounds(work_width, work_height, component, panel, dpi_scale=1, *, content_height=None):
    """A fixed aspect ratio with a normalized top-left anchor, clamped on this monitor."""
    panel_width, panel_height = PANEL_DIMENSIONS[panel]
    if content_height is not None:
        panel_height = content_height
    scale = min(PANEL_SCALES[component["size"]] * dpi_scale,
                work_width / panel_width, work_height / panel_height)
    width, height = max(1, round(panel_width * scale)), max(1, round(panel_height * scale))
    # During an in-game drag the worker can temporarily override x/y alone.
    centered = (panel == "alerts" and component.get("centered") and component["y"] == 0
                and component["x"] == round((1.0 - component["w"]) / 2, 4))
    x = (work_width - width) // 2 if centered else min(max(0, round(component["x"] * work_width)), work_width - width)
    y = min(max(0, round(component["y"] * work_height)), work_height - height)
    return (x, y, width, height), scale


def normalized_bounds(work_width, work_height, component):
    """Return a size and position bounded by a monitor work area."""
    component = validate_component(component)
    work_width, work_height = max(1, int(work_width)), max(1, int(work_height))
    width = min(work_width, max(1, round(component["w"] * work_width)))
    height = min(work_height, max(1, round(component["h"] * work_height)))
    left = min(max(0, round(component["x"] * work_width)), work_width - width)
    top = min(max(0, round(component["y"] * work_height)), work_height - height)
    return left, top, width, height


def choose_secondary_monitor(handles, primary):
    """Use a non-primary display, or fall back safely when none exists."""
    return next((handle for handle in handles if handle != primary), primary)
