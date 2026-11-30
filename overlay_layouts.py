"""Small validation and geometry helpers for the existing Windows overlay."""
from __future__ import annotations

import math


DEFAULT_OVERLAY_LAYOUTS = {
    "RIFT": {
        "alerts": {"x": 0.385, "y": 0.025, "w": 0.23, "h": 0.11, "visible": True},
        "purchase": {"x": 0.006, "y": 0.875, "w": 0.127, "h": 0.113, "visible": True},
    },
    "ARAM": {
        "alerts": {"x": 0.37, "y": 0.025, "w": 0.26, "h": 0.13, "visible": True},
        "purchase": {"x": 0.006, "y": 0.855, "w": 0.145, "h": 0.13, "visible": True},
    },
}


def validate_component(value):
    if not isinstance(value, dict) or set(value) - {"x", "y", "w", "h", "visible"}:
        raise ValueError("Componente de sobreposição inválido.")
    result = {}
    for key in ("x", "y", "w", "h"):
        number = value.get(key)
        if isinstance(number, bool) or not isinstance(number, (int, float)) or not math.isfinite(number):
            raise ValueError("As coordenadas da sobreposição são inválidas.")
        result[key] = float(number)
    if (not 0 <= result["x"] <= 1 or not 0 <= result["y"] <= 1
            or not 0.08 <= result["w"] <= 0.8 or not 0.08 <= result["h"] <= 0.8
            or result["x"] + result["w"] > 1.000001
            or result["y"] + result["h"] > 1.000001):
        raise ValueError("O painel precisa caber dentro da área de prévia.")
    if type(value.get("visible")) is not bool:
        raise ValueError("A visibilidade do painel é inválida.")
    result["visible"] = value["visible"]
    return result


def validate_layouts(value):
    if not isinstance(value, dict) or set(value) - {"RIFT", "ARAM"}:
        raise ValueError("Os layouts devem ser separados por modo de jogo.")
    result = {mode: {name: dict(component) for name, component in layout.items()}
              for mode, layout in DEFAULT_OVERLAY_LAYOUTS.items()}
    for mode, layout in value.items():
        if not isinstance(layout, dict) or set(layout) - {"alerts", "purchase"}:
            raise ValueError("O layout de jogo contém um painel inválido.")
        for name, component in layout.items():
            result[mode][name] = validate_component(component)
    return result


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
