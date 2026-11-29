"""The sheet a map is printed on: where the title, map frame, legend and the rest go.

Built from a blank layout, never from the engine's ready-made publication layout: that one cannot
drop its frame line, does not re-flow when an element is hidden, and renumbers its elements when a
text is empty. Here every element is one this module added, so it knows each one's number.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import tm
from .engine import cmd

MARGIN = 12.0
TITLE_H, SUBTITLE_H, GAP, FOOTER_H = 11.0, 7.0, 3.0, 8.0
SOURCE_SIZE, SOURCE_LINE_H = 7, 3.6            # the sources' type size in points; millimetres from one line to the next
POINT_MM, NARROW, FIRST_WIDE = 0.3528, 0.5, 0x2E80   # a point in mm; a Latin letter's width against a CJK glyph's; the first CJK code point
LEGEND_DASH_SCALE = 1.4                        # a legend's line is drawn heavier than the map's, so its dash pattern is longer too
NOT_FIRST = "）」』】。，、；：？！)]…—%"           # marks that close or follow: a line is not broken in front of one
NOT_LAST = "（「『【(["                         # marks that open: a line is not broken behind one
FIRST_FULL_WIDTH_MARK = 0x2000                 # from the general punctuation on (dashes, ellipses, curly quotes), a mark is set as wide as a glyph
ROOM_LATIN, ROOM_SPACE = 0.7, 0.3              # the most a Latin letter or figure, and a space, take of a glyph's width in a line of them
SEPARATOR = "\u3000"                           # an ideographic space between two sources
LEGEND_ROW, LEGEND_PAD, LEGEND_W, SWATCH_W = 5.5, 2.5, 52.0, 8.0
LEGEND_INSET, LEGEND_MARK_GAP, LEGEND_ITEM_GAP = 4.0, 3.0, 5.0     # from the frame's edge; mark to label; one entry to the next
LEGEND_SIZE, LEGEND_TITLE_SIZE = 8, 8.5       # points
LEGEND_POSITIONS = ("bottom-left", "bottom-right", "top-left", "top-right")
CORNERS = LEGEND_POSITIONS                    # where the north arrow and the scale bar can go, too
CORNER_INSET, STACK_GAP = 4.0, 3.0            # from the frame's edge; between two things in one corner
SIZES = ("small", "medium", "large")
ARROW_SIZES = {"small": (7.0, 10.0), "medium": (9.0, 13.0), "large": (12.0, 17.0)}       # width and height, millimetres
ARROW_STYLES = ("classic", "compass", "triangle", "star")
BAR_SIZES = {"small": (40.0, 10.0), "medium": (56.0, 10.0), "large": (76.0, 10.0)}
BAR_STYLES = ("alternating", "stepped", "line")
BAR_UNITS = ("auto", "kilometers", "meters", "miles")
BAR_DIVISIONS = (0, 2, 3, 4, 5)               # 0 leaves it to the engine
FURNITURE_COLOUR = "#222222"                  # the engine's own: a recipe with this colour asks for nothing special
LEGEND_LAYOUTS = ("vertical", "horizontal")
INSET_GAP = 4.0
LOCATOR_WIDTHS = {"small": 24.0, "medium": 32.0, "large": 42.0}   # millimetres; the height follows what it shows
LOCATOR_MOST_H = 0.45                         # of the frame's height, the most a locator map takes
LOCATOR_MAP = "locator"                       # the engine's second map, drawn only in the locator's frame
FLAT = 0.2                      # millimetres: a line that rises or runs less than this is drawn level or upright
INSET_MIN = 6.0                 # the smallest side of an inset frame: its caption takes 5 millimetres
FIT_MARGIN = 1.08                             # the area fills this much less than the whole frame
WIDE_PAGE = 190                               # millimetres; narrower pages get smaller type


@dataclass(frozen=True)
class Rect:
    x: float
    y: float
    w: float
    h: float


@dataclass(frozen=True)
class View:
    center: list
    scale: int


def text_width(text: str, size: float) -> float:
    """Roughly how many millimetres `text` takes at `size` points: a CJK glyph is a square, anything else narrower."""
    return sum(1.0 if ord(char) >= FIRST_WIDE else NARROW for char in text) * size * POINT_MM


def room_for(text: str, size: float) -> float:
    """The most room `text` is likely to take at `size` points, for lines that must not run off the sheet.

    `text_width` suits Chinese with a few figures in it. A line of capitals or figures is wider than it says,
    and a dash, an ellipsis or a curly quote is set as wide as a glyph: here each is given what it can take.
    """
    def most(char: str) -> float:
        if ord(char) >= FIRST_FULL_WIDTH_MARK:
            return 1.0
        return ROOM_SPACE if char == " " else ROOM_LATIN
    return sum(most(char) for char in text) * size * POINT_MM


def wrap(items: list, lead: str, width: float, size: float) -> list:
    """`items` set out in lines no wider than `width` millimetres, the first line starting with `lead`.

    The engine does not wrap text: a line too long runs off the sheet. An item is kept whole where a line
    will hold it, and one wider than a line by itself is broken where the line ends.
    """
    lines = []
    for item in items:
        if lines and room_for(lines[-1] + SEPARATOR + item, size) <= width:
            lines[-1] += SEPARATOR + item
            continue
        rest = item if lines else lead + item
        while room_for(rest, size) > width and len(rest) > 1:
            fits = next((count for count in range(len(rest) - 1, 0, -1) if room_for(rest[:count], size) <= width), 1)
            # A closing mark is not left to start a line, nor an opening one to end it.
            while fits > 1 and (rest[fits] in NOT_FIRST or rest[fits - 1] in NOT_LAST):
                fits -= 1
            # A word in Latin letters is not cut in two where a space not far back would do.
            space = rest.rfind(" ", 0, fits)
            if rest[fits - 1].isascii() and rest[fits - 1].isalnum() and rest[fits].isascii() and rest[fits].isalnum() and space > fits // 2:
                fits = space
            lines.append(rest[:fits])
            rest = rest[fits:].lstrip()
        if rest:
            lines.append(rest)
    return lines


def footer_height(lines: int) -> float:
    return FOOTER_H + (lines - 1) * SOURCE_LINE_H if lines else 0.0


def frame_rect(page_w: float, page_h: float, title: bool, subtitle: bool, footer_lines: int) -> Rect:
    """The map frame, taking the room that hidden elements leave. `footer_lines` is how many lines of sources there are."""
    top = MARGIN + (TITLE_H if title else 0) + (SUBTITLE_H if subtitle else 0) + (GAP if title or subtitle else 0)
    bottom = MARGIN + footer_height(int(footer_lines))
    return Rect(MARGIN, top, page_w - 2 * MARGIN, page_h - top - bottom)


def fit(bounds: list, frame: Rect) -> View:
    """The centre and scale at which the frame just holds `bounds` (degrees), with a little air.

    The engine fits a frame to a layer or to the map view, not to an extent, so it is worked out
    here. Distances use a sphere, within a percent at the sizes drawn.
    """
    west, south, east, north = bounds
    center = [(west + east) / 2, (south + north) / 2]
    per_lon, per_lat = tm.metres_per_degree(center[1])
    scale = max((east - west) * per_lon / (frame.w / 1000), (north - south) * per_lat / (frame.h / 1000))
    return View([round(center[0], 6), round(center[1], 6)], max(1000, round(scale * FIT_MARGIN)))


def visible_rect(view: View, frame: Rect, inset: float = 0.94) -> tuple:
    """The longitudes and latitudes a frame shows at a view, pulled in a little so names clear its edge.

    The map is drawn in a transverse Mercator projection and this uses a sphere, so the rectangle is
    approximate: good to a percent or two, which the inset covers.
    """
    per_lon, per_lat = tm.metres_per_degree(view.center[1])
    half_w = frame.w / 1000 * view.scale / 2 * inset / per_lon
    half_h = frame.h / 1000 * view.scale / 2 * inset / per_lat
    return view.center[0] - half_w, view.center[1] - half_h, view.center[0] + half_w, view.center[1] + half_h


def to_page(view: View, frame: Rect):
    """A function from longitude and latitude to millimetres on the sheet, for a map of Taiwan at this view in
    this frame. The map is drawn in TWD97 TM2, which `tm` converts to exactly: the view's centre is the frame's."""
    east0, north0 = tm.from_lon_lat(*view.center)
    per_metre = 1000 / view.scale
    middle_x, middle_y = frame.x + frame.w / 2, frame.y + frame.h / 2

    def place(lon: float, lat: float) -> tuple:
        east, north = tm.from_lon_lat(lon, lat)
        return middle_x + (east - east0) * per_metre, middle_y - (north - north0) * per_metre
    return place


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


def inset_side(frame: Rect, count: int) -> float:
    """The side of each square inset frame, so `count` of them fit down the frame's right edge."""
    return min(42.0, frame.w * 0.24, (frame.h - 40) / max(count, 1) - INSET_GAP)


def fit_beside_insets(bounds: list, frame: Rect, has_insets: bool) -> View:
    """Like `fit`, but keeps the area clear of the column of inset frames on the right."""
    if not has_insets:
        return fit(bounds, frame)
    column = inset_side(frame, 4) + 8
    view = fit(bounds, Rect(frame.x, frame.y, frame.w - column, frame.h))
    per_lon, _ = tm.metres_per_degree(view.center[1])
    shift = (column / 2 / 1000) * view.scale / per_lon           # the frame's centre lies east of the area's
    return View([round(view.center[0] + shift, 6), view.center[1]], view.scale)


def locator_bounds(home: list, shown: tuple) -> list:
    """What a locator map shows, in degrees: all of `home` (Taiwan) and what the main map shows, wherever that lies."""
    return [min(home[0], shown[0]), min(home[1], shown[1]), max(home[2], shown[2]), max(home[3], shown[3])]


def locator_size(bounds: list, size: str, frame: Rect) -> tuple:
    """A locator map's width and height in millimetres: the width its size asks for, the height as tall as what it
    shows is (with the air `fit` leaves), at most a share of the frame's height."""
    west, south, east, north = bounds
    per_lon, per_lat = tm.metres_per_degree((south + north) / 2)
    tall = (north - south) * per_lat / max((east - west) * per_lon, 1.0)
    width = min(LOCATOR_WIDTHS[size], frame.w * 0.4)
    height = min(width * tall, frame.h * LOCATOR_MOST_H)
    return round(width, 2), round(height, 2)


def overlap(a: Rect, b: Rect) -> bool:
    return a.x < b.x + b.w and b.x < a.x + a.w and a.y < b.y + b.h and b.y < a.y + a.h


def inside(rect: Rect, frame: Rect) -> bool:
    return rect.x >= frame.x and rect.y >= frame.y and rect.x + rect.w <= frame.x + frame.w and rect.y + rect.h <= frame.y + frame.h


def in_corner(frame: Rect, corner: str, width: float, height: float, taken: list) -> Rect | None:
    """A box of that size in a corner of the frame, moved along the frame's side past whatever of `taken`
    is already there (down from a top corner, up from a bottom one). None when it cannot be kept inside the frame."""
    x = frame.x + frame.w - CORNER_INSET - width if corner.endswith("right") else frame.x + CORNER_INSET
    top = corner.startswith("top")
    y = frame.y + CORNER_INSET if top else frame.y + frame.h - CORNER_INSET - height
    for _ in range(len(taken) + 1):
        rect = Rect(x, y, width, height)
        hit = next((other for other in taken if overlap(rect, other)), None)
        if hit is None:
            return rect if inside(rect, frame) else None
        y = hit.y + hit.h + STACK_GAP if top else hit.y - STACK_GAP - height
    return None


def place(frame: Rect, corner: str, width: float, height: float, taken: list) -> Rect:
    """Where a box of that size goes: the corner asked for, else the nearest corner with room (the other
    one on the same side of the map first), clear of `taken`. With no room anywhere it goes to the corner
    asked for all the same: over something is better than not drawn. Never wider or taller than the frame allows."""
    width, height = min(width, frame.w - 2 * CORNER_INSET), min(height, frame.h - 2 * CORNER_INSET)
    side, other = corner.split("-")[1], {"left": "right", "right": "left"}
    level, turned = corner.split("-")[0], {"top": "bottom", "bottom": "top"}
    for choice in (corner, f"{level}-{other[side]}", f"{turned[level]}-{side}", f"{turned[level]}-{other[side]}"):
        rect = in_corner(frame, choice, width, height, taken)
        if rect:
            return rect
    return in_corner(frame, corner, width, height, []) or Rect(frame.x, frame.y, width, height)


LEGEND_COLUMNS = 4
LEGEND_NOTE_SIZE = 6.5         # points


def legend_item_width(row: tuple) -> float:
    """The millimetres one legend entry takes when entries sit side by side: its mark, a gap, its label."""
    return SWATCH_W + LEGEND_MARK_GAP + text_width(row[-1], LEGEND_SIZE) + 1.0       # a little air: the width is an estimate


NOTE_ROW = 3.4                 # millimetres a line of the legend's note takes


def legend_cells(rows: list, layout: str, columns: int, room: float) -> tuple:
    """Where each row of a legend goes: ([(row, x from the inner left, line, its room or None for the whole width)],
    the width they take, how many lines). Side by side they fill lines no wider than `room`; one under
    another they run down `columns` columns, each as wide as its widest row."""
    if layout == "horizontal":
        cells, widest = [], 0.0
        for line, items in enumerate(legend_lines(rows, room)):
            x = 0.0
            for row in items:
                cells.append((row, x, line, legend_item_width(row)))
                x += legend_item_width(row) + LEGEND_ITEM_GAP
            widest = max(widest, x - LEGEND_ITEM_GAP)
        return cells, widest, len(legend_lines(rows, room))
    columns = max(1, min(columns, len(rows)))
    down = -(-len(rows) // columns)
    stacks = [rows[at:at + down] for at in range(0, len(rows), down)]
    if len(stacks) == 1:
        return [(row, 0.0, line, None) for line, row in enumerate(rows)], max(legend_item_width(row) for row in rows), len(rows)
    cells, x = [], 0.0
    for stack in stacks:
        span = max(legend_item_width(row) for row in stack)
        cells += [(row, x, line, span) for line, row in enumerate(stack)]
        x += span + LEGEND_ITEM_GAP
    return cells, x - LEGEND_ITEM_GAP, down


def wrapped(text: str, size: float, width: float) -> list:
    """`text` broken into lines no wider than `width` millimetres, between characters (Chinese has no spaces to break at)."""
    lines, line = [], ""
    for char in text:
        if line and text_width(line + char, size) > width:
            lines.append(line.rstrip())
            line = char.lstrip()
        else:
            line += char
    return [*lines, line.rstrip()] if line.strip() else lines


def legend_lines(rows: list, width: float) -> list:
    """`rows` set side by side in lines no wider than `width` millimetres. A row is never split."""
    lines, used = [], 0.0
    for row in rows:
        need = legend_item_width(row)
        if lines and used + LEGEND_ITEM_GAP + need <= width:
            lines[-1].append(row)
            used += LEGEND_ITEM_GAP + need
        else:
            lines.append([row])
            used = need
    return lines


class Sheet:
    """Collects layout commands and numbers the elements they create, as the engine will."""

    def __init__(self, font: str, width: float, height: float):
        self.font, self.width, self.height, self.count = font, width, height, 0
        # Without an orientation the engine lays a custom size on its side (210 x 297 comes out 297 x 210).
        orientation = "landscape" if width > height else "portrait"
        self.commands = cmd("layout.new", {"name": "sheet", "width": width, "height": height,
                                           "orientation": orientation, "template": "blank"})

    def _add(self, command: str, params: dict) -> int:
        self.commands += cmd(command, params)
        self.count += 1
        return self.count

    def text(self, text: str, rect: Rect, **style) -> int:
        return self._add("layout.addElement", {"kind": "text", "text": text, "font": self.font,
                                               "x": rect.x, "y": rect.y, "w": rect.w, "h": rect.h, **style})

    def box(self, rect: Rect, fill: str, outline: str, width: float = 0.4) -> int:
        return self._add("layout.addElement", {"kind": "rectangle", "fill": fill, "color": outline, "width": width,
                                               "x": rect.x, "y": rect.y, "w": rect.w, "h": rect.h})

    def line(self, rect: Rect, colour: str, width: float) -> int:
        return self._add("layout.addElement", {"kind": "line", "dir": "horizontal", "color": colour, "width": width,
                                               "x": rect.x, "y": rect.y, "w": rect.w, "h": rect.h})

    def dashes(self, rect: Rect, colour: str, width: float, dash: list) -> None:
        """A dashed line across `rect`: a short line for each dash. `dash` is (dash, gap, ...) in points, as for a layer."""
        if not dash or sum(dash) <= 0:            # a pattern that would never advance: drawn solid
            self.line(rect, colour, width)
            return
        x, end, at = rect.x, rect.x + rect.w, 0
        scale = POINT_MM * LEGEND_DASH_SCALE
        while x < end:
            length = dash[at % len(dash)] * scale
            if at % 2 == 0:
                self.line(Rect(x, rect.y, min(length, end - x), rect.h), colour, width)
            x += length
            at += 1

    def shape(self, kind: str, rect: Rect, **look) -> int:
        """A line, rectangle or ellipse in its box, looking as the engine takes it for that kind."""
        return self._add("layout.addElement", {"kind": kind, "x": rect.x, "y": rect.y, "w": rect.w, "h": rect.h, **look})

    def note_text(self, text: str, rect: Rect, size: float, bold: bool, colour: str) -> int:
        """A note's text, centred in its box."""
        return self.text(text, rect, size=size, bold=bold, align="center", color=colour)

    def note_line(self, rect: Rect, start: list, end: list, colour: str, width: float, arrow: bool) -> int:
        """A line from `start` to `end` (millimetres) across its box, with a head at `end` if it is an arrow."""
        return self.shape("line", rect, color=colour, width=width, **line_look(start, end, arrow))

    def note_shape(self, kind: str, rect: Rect, colour: str, width: float, fill: str) -> int:
        """A "box" or an "ellipse" filling its box."""
        return self.shape("rectangle" if kind == "box" else "ellipse", rect, fill=fill, color=colour, width=width)

    def frame(self, rect: Rect, view: View, graticule: bool = False, map_name: str | None = None) -> int:
        """A map frame at a view. `graticule` asks the engine for labelled latitude and longitude lines,
        spaced as it sees fit; it draws them only in projections with straight meridians and parallels.
        `map_name` shows another of the engine's maps than the one being made (the locator's)."""
        where = {"x": rect.x, "y": rect.y, "w": rect.w, "h": rect.h}
        element = self._add("layout.addFrame", {**where, "map": map_name} if map_name else where)
        grid = {"type": "graticule", "step": 0} if graticule else False
        self.commands += cmd("layout.update", {"element": element, "grid": grid,
                                               "center": view.center, "scale": view.scale})
        return element

    def furniture(self, kind: str, frame: int, rect: Rect, **look) -> int:
        """A north arrow or scale bar tied to a map frame. `look` is what the engine takes for that kind (style, colours...)."""
        return self._add("layout.addElement", {"kind": kind, "frame": frame,
                                               "x": rect.x, "y": rect.y, "w": rect.w, "h": rect.h, **look})

    def legend(self, frame: Rect, title: str, rows: list, ink: str, position: str = "bottom-left",
               layout: str = "vertical", keep_right: float = 0.0, columns: int = 1, note: str = "") -> Rect | None:
        """A boxed legend in a corner of the frame; returns its box, or None when there is nothing to list.

        A row is ("swatch", colour, label) or ("line", colour, width, label). `layout` sets the rows one
        under another or side by side; one under another they may run down `columns` columns. `note` is a
        line of small words under the rows, wrapped to the box. `keep_right` is how many millimetres at the
        frame's right edge are taken (the inset maps), which a legend on that side stays clear of.
        """
        if not rows:
            return None
        room = frame.w - 2 * LEGEND_INSET - 2 * LEGEND_PAD - keep_right
        cells, widest, count = legend_cells(rows, layout, columns, room)
        # One under another the box keeps its usual width unless the title or a label needs more.
        inner = max(widest, text_width(title, LEGEND_TITLE_SIZE), 0 if layout == "horizontal" else LEGEND_W - 2 * LEGEND_PAD)
        noted = wrapped(note, LEGEND_NOTE_SIZE, max(inner, min(room, LEGEND_W * 1.5))) if note else []
        inner = max([inner, *(text_width(line, LEGEND_NOTE_SIZE) for line in noted)])
        width = inner + 2 * LEGEND_PAD
        height = LEGEND_PAD * 2 + LEGEND_ROW * (count + (1 if title else 0)) + NOTE_ROW * len(noted)
        x = frame.x + frame.w - LEGEND_INSET - keep_right - width if position.endswith("right") else frame.x + LEGEND_INSET
        y = frame.y + LEGEND_INSET if position.startswith("top") else frame.y + frame.h - LEGEND_INSET - height
        # One too wide or too tall for the frame starts at the frame's edge: what does not fit runs off the far side.
        box = Rect(max(x, frame.x + LEGEND_INSET), max(y, frame.y + LEGEND_INSET), width, height)
        self.box(box, "#fffffff0", ink + "88", 0.3)
        top = box.y + LEGEND_PAD
        if title:
            self.text(title, Rect(box.x + LEGEND_PAD, top, inner, LEGEND_ROW - 1), size=LEGEND_TITLE_SIZE, bold=True)
            top += LEGEND_ROW
        for row, dx, line, span in cells:
            self._legend_row(row, box.x + LEGEND_PAD + dx, top + line * LEGEND_ROW, inner if span is None else span, ink)
        top += count * LEGEND_ROW
        for line in noted:
            self.text(line, Rect(box.x + LEGEND_PAD, top, inner, NOTE_ROW), size=LEGEND_NOTE_SIZE)
            top += NOTE_ROW
        return box

    def _legend_row(self, row: tuple, x: float, y: float, room: float, ink: str) -> None:
        mark = Rect(x, y + 0.6, SWATCH_W, LEGEND_ROW - 2)
        if row[0] == "swatch":
            self.box(mark, row[1] + "ff", ink + "aa", 0.3)
        elif len(row) == 5 and row[3]:            # ("line", colour, width, dash, label): the dashes drawn one by one
            self.dashes(Rect(mark.x, y + LEGEND_ROW / 2 - 0.8, SWATCH_W, 1), row[1], max(row[2] * 1.4, 0.7), row[3])
        else:
            self.line(Rect(mark.x, y + LEGEND_ROW / 2 - 0.8, SWATCH_W, 1), row[1], max(row[2] * 1.4, 0.7))
        self.text(row[-1], Rect(mark.x + SWATCH_W + LEGEND_MARK_GAP, y, room - SWATCH_W - LEGEND_MARK_GAP, LEGEND_ROW - 1), size=LEGEND_SIZE)

    def insets(self, frame: Rect, insets: list, ink: str) -> list:
        """Small framed maps down the frame's right side, each (caption, centre, scale). Returns their boxes."""
        side = inset_side(frame, max(len(insets), 4))
        boxes = []
        for row, (caption, center, scale) in enumerate(insets):
            rect = Rect(frame.x + frame.w - side - 4, frame.y + 22 + row * (side + INSET_GAP), side, side)
            self.box(rect, "#ffffffff", ink, 0.5)
            self.frame(rect, View(center, scale))
            self.box(rect, "#ffffff00", ink, 0.5)
            self.text(caption, Rect(rect.x + 1.5, rect.y + 1.2, side - 3, 5), size=7)
            boxes.append(rect)
        return boxes

    def locator(self, rect: Rect, bounds: list, of: int, ink: str, mark: str) -> None:
        """A small map of the engine's locator map, framed on white, showing `bounds`, with a box round what
        the map frame `of` shows."""
        self.box(rect, "#ffffffff", ink, 0.4)
        inner = self.frame(rect, fit(bounds, rect), map_name=LOCATOR_MAP)
        self._add("layout.addElement", {"kind": "extentIndicator", "frame": inner, "of": of, "color": mark, "width": 1.2})
        self.box(rect, "#ffffff00", ink, 0.4)
