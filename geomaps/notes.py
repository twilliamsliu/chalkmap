"""Notes on the map: words, arrows, lines, boxes and ellipses the user puts on it.

A note is held where it points: `anchor` "map" keeps its points as longitude and latitude, so it stays on
its place when the map is moved; "page" keeps them as millimetres from the sheet's top left, for a world
map (drawn in projections this program cannot work out) and for anything put outside the map frame.
"""
from __future__ import annotations

import math
import re

from . import sheet

KINDS = ("text", "arrow", "line", "box", "ellipse")
POINTS_OF = {"text": ("at",), "arrow": ("from", "to"), "line": ("from", "to"), "box": ("from", "to"), "ellipse": ("from", "to")}
TEXT_SIZE = (6, 72)                            # points: the smallest and largest type of a text
LINE_WIDTH = (0.3, 12)                         # points: the thinnest and thickest line
PAD = (0, 8)                                   # millimetres of backing beside a text
SHADE = (10, 100)                              # per cent: how solid a text's backing is
OLD_SIZES = {"small": 8, "medium": 11, "large": 15}           # files saved when a size was one of three names
OLD_WIDTHS = {"thin": 0.6, "medium": 1.2, "thick": 2.0}
MOST = 40
TEXT_MAX = 120
PAGE_REACH = 2000.0                            # millimetres: no sheet is larger
COLOUR = re.compile(r"#[0-9a-fA-F]{6}")
TEXT_COLOUR, SHAPE_COLOUR = "#222222", "#c0392b"
RISE, PAD_ABOVE = 1.15, 0.5                    # a line of type's height against its size; the backing above and below it against that beside it
LINE_BOX = 1.45                                # the height of the box the engine is given for a line of type, against its size: it sets the type from the top
BACKING, SOFT_FILL = "#ffffff", "30"           # what stands behind a text; how solid a filled shape's own colour is
# How wide the engine draws a character of a note, against a CJK glyph: measured on its output in Noto Sans TC.
DIGIT, UPPER, LOWER, SPACE, THIN, NARROW, OTHER = 0.56, 0.64, 0.53, 0.22, 0.28, 0.37, 0.7
THIN_ONES, NARROW_ONES = ",.:;'!|", "-()[]/"
BOLDER = 1.06                                  # bold type against regular
FLAT = 0.2                                     # millimetres: a line that rises or runs less than this is drawn level or upright
DEFAULTS = {
    "text": {"text": "", "size": 11, "colour": TEXT_COLOUR, "bold": False, "backed": True, "pad": 1.2, "shade": 85},
    "arrow": {"colour": SHAPE_COLOUR, "width": 1.2},
    "line": {"colour": SHAPE_COLOUR, "width": 1.2},
    "box": {"colour": SHAPE_COLOUR, "width": 1.2, "filled": False},
    "ellipse": {"colour": SHAPE_COLOUR, "width": 1.2, "filled": False},
}


class NoteError(ValueError):
    """A note that cannot be drawn; the message is fit to show to the user."""


def _point(value, anchor: str) -> list:
    if (not isinstance(value, list) or len(value) != 2
            or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not (isinstance(v, int) or math.isfinite(v)) for v in value)):
        raise NoteError("標註：位置不對")
    x, y = value
    inside = (abs(x) <= 180 and abs(y) <= 85) if anchor == "map" else (abs(x) <= PAGE_REACH and abs(y) <= PAGE_REACH)
    if not inside:
        raise NoteError("標註：位置超出範圍")
    return [round(x, 6), round(y, 6)] if anchor == "map" else [round(x, 2), round(y, 2)]


def _choice(value, allowed, what: str):
    if not isinstance(value, str) or value not in allowed:
        raise NoteError(f"標註的{what}：不認得「{value}」")
    return value


def _amount(value, limits: tuple, what: str, old: dict | None = None) -> float:
    """A number between two limits, to one decimal place. `old` are names a file from an earlier version may use instead."""
    if old and isinstance(value, str) and value in old:
        value = old[value]
    low, high = limits
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not (isinstance(value, int) or math.isfinite(value)) or not low <= value <= high:
        raise NoteError(f"標註的{what}：要是 {low} 到 {high} 的數字")
    rounded = round(value, 1)
    return int(rounded) if rounded == int(rounded) else rounded


def _flag(value) -> bool:
    if not isinstance(value, bool):
        raise NoteError("標註：是或否的設定寫得不對")
    return value


def normalize(given) -> list:
    """The notes of a recipe, each complete and checked. Raises NoteError."""
    if not isinstance(given, list) or len(given) > MOST:
        raise NoteError(f"標註：最多 {MOST} 個")
    out = []
    for note in given:
        if not isinstance(note, dict) or note.get("type") not in KINDS:
            raise NoteError("標註：種類不對")
        kind = note["type"]
        merged = {**DEFAULTS[kind], **{key: value for key, value in note.items() if key in DEFAULTS[kind]}}
        anchor = _choice(note.get("anchor", "page"), ("map", "page"), "位置")
        colour = merged["colour"]
        if not isinstance(colour, str) or not COLOUR.fullmatch(colour):
            raise NoteError("標註的顏色：要寫成 #rrggbb")
        done = {"type": kind, "anchor": anchor, **{name: _point(note.get(name), anchor) for name in POINTS_OF[kind]}, "colour": colour.lower()}
        if kind == "text":
            text = merged["text"]
            if not isinstance(text, str) or len(text) > TEXT_MAX or any(not char.isprintable() for char in text):
                raise NoteError(f"標註的文字：最多 {TEXT_MAX} 個字，不能換行")
            done.update({"text": text.strip(), "size": _amount(merged["size"], TEXT_SIZE, "字級", OLD_SIZES),
                         "bold": _flag(merged["bold"]), "backed": _flag(merged["backed"]),
                         "pad": _amount(merged["pad"], PAD, "白底大小"), "shade": _amount(merged["shade"], SHADE, "白底深淺")})
        else:
            done["width"] = _amount(merged["width"], LINE_WIDTH, "線條粗細", OLD_WIDTHS)
            if kind in ("box", "ellipse"):
                done["filled"] = _flag(merged["filled"])
        out.append(done)
    return out


def _wide(char: str) -> float:
    if ord(char) >= sheet.FIRST_WIDE:
        return 1.0
    if char == " ":
        return SPACE
    if char.isdigit():
        return DIGIT
    if char in THIN_ONES:
        return THIN
    if char in NARROW_ONES:
        return NARROW
    return UPPER if char.isupper() else LOWER if char.islower() else OTHER


def text_box(note: dict, at: list) -> sheet.Rect:
    """The rectangle a text note takes with its backing, centred on its point."""
    points = note["size"]
    wide = sum(_wide(char) for char in note["text"] or "　") * points * sheet.POINT_MM
    width = wide * (BOLDER if note["bold"] else 1.0) + 2 * note["pad"]
    height = points * sheet.POINT_MM * RISE + 2 * note["pad"] * PAD_ABOVE
    return sheet.Rect(at[0] - width / 2, at[1] - height / 2, width, height)


def bounds(points: list) -> sheet.Rect:
    """The rectangle that holds these points; never thinner than the engine will draw."""
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return sheet.Rect(min(xs), min(ys), max(max(xs) - min(xs), FLAT), max(max(ys) - min(ys), FLAT))


def _inked(note: dict, box: sheet.Rect) -> sheet.Rect:
    """What a note marks of the sheet: a line is as wide as it is drawn, half of that to either side of where it runs."""
    half = 0 if note["type"] == "text" else note["width"] * sheet.POINT_MM / 2
    return sheet.Rect(box.x - half, box.y - half, box.w + 2 * half, box.h + 2 * half)


def placed(notes: list, frame: sheet.Rect, to_page, page: sheet.Rect) -> list:
    """Where each note lies on the sheet: [{"index", "type", "points", "box", "drawn", "outside"}], points and box in millimetres.

    `to_page(lon, lat)` gives a place on the sheet, or is None when the map cannot say (a world map). A note
    held on the map is drawn only while all of it is inside the map frame: the sheet around the map is not
    the map. One held on the page is drawn while any of it is on the sheet (`page`). `outside` says that a
    note which is drawn reaches past what holds it (the map frame, or the sheet): large type does, at the frame's edge.
    """
    out = []
    for index, note in enumerate(notes):
        given = [note[name] for name in POINTS_OF[note["type"]]]
        on_map = note["anchor"] == "map"
        if on_map and to_page is None:
            out.append({"index": index, "type": note["type"], "points": [], "box": None, "drawn": False, "outside": False})
            continue
        points = [[round(v, 2) for v in to_page(*point)] for point in given] if on_map else given
        box = text_box(note, points[0]) if note["type"] == "text" else bounds(points)
        drawn = (all(frame.x <= x <= frame.x + frame.w and frame.y <= y <= frame.y + frame.h for x, y in points) if on_map
                 else sheet.overlap(box, page))
        if note["type"] == "text" and not note["text"]:
            drawn = False                      # nothing to draw yet; the page still shows where it is
        out.append({"index": index, "type": note["type"], "points": points,
                    "box": {"x": round(box.x, 2), "y": round(box.y, 2), "w": round(box.w, 2), "h": round(box.h, 2)}, "drawn": drawn,
                    "outside": drawn and not sheet.inside(_inked(note, box), frame if on_map else page)})
    return out


def line_look(start: list, end: list, arrow: bool) -> dict:
    """How the engine is told of a line from `start` to `end`: the way it leans in its box, and which end has the head.

    The engine calls the right-hand end of a line its end (the lower one, of an upright line).
    """
    dx, dy = end[0] - start[0], end[1] - start[1]
    if abs(dx) < FLAT:
        lean, last = "vertical", dy >= 0
    elif abs(dy) < FLAT:
        lean, last = "horizontal", dx >= 0
    else:
        lean, last = ("falling" if (dy > 0) == (dx > 0) else "rising"), dx > 0
    return {"dir": lean, "head": ("end" if last else "start") if arrow else "none"}


def draw(paper: sheet.Sheet, notes: list, places: list) -> None:
    """Adds the notes that are to be drawn to the sheet, in their order: a later one lies over an earlier."""
    for place in places:
        if not place["drawn"]:
            continue
        note, box = notes[place["index"]], sheet.Rect(**place["box"])
        if note["type"] == "text":
            if note["backed"]:
                paper.box(box, f"{BACKING}{round(note['shade'] * 255 / 100):02x}", note["colour"] + "00", 0.1)
            # The type keeps its own box about the note's point, whatever the backing's size: the engine sets a line from its box's top.
            tall = note["size"] * sheet.POINT_MM * LINE_BOX
            line = sheet.Rect(box.x, round(place["points"][0][1] - tall / 2, 2), box.w, round(tall, 2))
            paper.text(note["text"], line, size=note["size"], bold=note["bold"], align="center", color=note["colour"])
        elif note["type"] in ("arrow", "line"):
            paper.shape("line", box, color=note["colour"], width=note["width"],
                        **line_look(*place["points"], note["type"] == "arrow"))
        else:
            fill = note["colour"] + (SOFT_FILL if note["filled"] else "00")
            paper.shape("rectangle" if note["type"] == "box" else "ellipse", box, fill=fill, color=note["colour"], width=note["width"])
