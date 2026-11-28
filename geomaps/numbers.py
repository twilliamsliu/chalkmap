"""How figures are written on a map: in the legend's classes and in the labels on the counties.

A format is {"decimals": -1 (as the figure has, up to six) or 0–3, "grouping": thousands separated,
"scale": "" or "萬" or "億" (the figure divided so), "unit": words after the figure ("人", "%", "元")}.
235000 with {"decimals": 1, "scale": "萬", "unit": "人"} is written 23.5 萬人.
"""
from __future__ import annotations

SCALES = {"": 1, "萬": 10_000, "億": 100_000_000}
DECIMALS = (-1, 0, 1, 2, 3)
UNIT_MAX = 8
TEMPLATE_MAX = 40
NAME, VALUE = "{名稱}", "{數值}"
PLAIN = {"decimals": -1, "grouping": True, "scale": "", "unit": ""}
NO_FIGURE = "—"


def number(value: float, fmt: dict = PLAIN) -> str:
    """The figure alone, scaled and rounded: no unit."""
    v = value / SCALES[fmt["scale"]]
    comma = "," if fmt["grouping"] else ""
    if fmt["decimals"] >= 0:
        text = f"{v:{comma}.{fmt['decimals']}f}"
    elif v == int(v):
        text = f"{int(v):{comma}}"
    else:
        text = f"{v:{comma}.6f}".rstrip("0").rstrip(".")
    return text[1:] if text.startswith("-") and text.strip("-0.,") == "" else text      # no "-0"


def suffix(fmt: dict = PLAIN) -> str:
    """What follows the figure: " 萬人", "%", " 人", or nothing. A per cent sign sits against the figure."""
    words = f"{fmt['scale']}{fmt['unit']}"
    if not words:
        return ""
    return words if words[0] in "%‰％" else f" {words}"


def written(value: float, fmt: dict = PLAIN) -> str:
    return number(value, fmt) + suffix(fmt)


def labels(bounds: list, fmt: dict = PLAIN) -> list:
    """What to call each class. Divided at whole numbers and written whole, they read "200 – 499 人", the way a
    textbook legend does; otherwise "1.5 – 未滿 2.5", there being no last number below 2.5 to name."""
    if not bounds:
        return ["全部"]
    whole = fmt["scale"] == "" and fmt["decimals"] <= 0 and all(b == int(b) for b in bounds)
    end = suffix(fmt)
    out = [f"未滿 {number(bounds[0], fmt)}{end}"]
    for low, high in zip(bounds, bounds[1:]):
        out.append(f"{number(low, fmt)} – {number(high - 1, fmt)}{end}" if whole else f"{number(low, fmt)} – 未滿 {number(high, fmt)}{end}")
    return [*out, f"{number(bounds[-1], fmt)}{end}{'以上' if end else ' 以上'}"]


def filled(template: str, name: str, value: float | None, fmt: dict = PLAIN) -> str:
    """A label from its template: {名稱} the place's name, {數值} its figure as `fmt` writes it (— when it has none)."""
    figure = NO_FIGURE if value is None else written(value, fmt)
    return template.replace(NAME, name).replace(VALUE, figure).strip()
