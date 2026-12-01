"""What a sheet holds whatever its base: the frame, the legend, the furniture, the notes, the titles and
the sources, and the names drawn as points. Used by `translate` (Taiwan) and `translate_world`.

Part of turning a recipe into engine commands, with `translate`; recipes stay as they are.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from . import catalog, notes, prepare, sheet, years
from .engine import cmd
from .recipe import FRAME_MIN, RecipeError

COLOURS = {
    "colour": {"land": "#f6f1e4", "ink": "#444444", "text": "#1f2a44", "highlight": "#c0392b",
               "contour": "#a0703c", "index": "#6b4423", "supplementary": "#c9a77c",
               "channel": "#1b5fa8", "tributary": "#8ec5ea"},
    "grey": {"land": "#ffffff", "ink": "#222222", "text": "#111111", "highlight": "#666666",
             "contour": "#8a8a8a", "index": "#222222", "supplementary": "#b5b5b5",
             "channel": "#333333", "tributary": "#a8a8a8"},
}
NAMES, RIVER_NAMES, HEIGHTS = "names", "river_names", "heights"
SOURCES_LEAD = "資料來源\u3000"                  # what the first line of sources starts with
POINT_PLACEMENT = {"position": "center", "showAll": True}
WHITE = "#ffffff"


@dataclass
class Job:
    """What one drawing needs: data files to load, commands to run, and what the editor wants to know."""
    data: list = field(default_factory=list)
    commands: list = field(default_factory=list)
    meta: dict = field(default_factory=dict)


def sql_list(values: list) -> str:
    return ", ".join("'" + v.replace("'", "''") + "'" for v in values)


def label_commands(layer: str, field_name: str, font: str, colour: str, size: float, **style) -> list:
    out = cmd("labels.field", {"layer": layer, "field": field_name}) + cmd("labels.enable", {"layer": layer, "on": True})
    out += cmd("labels.style", {"layer": layer, "size": size, "color": colour, "halo": True, "font": font,
                                **{k: v for k, v in style.items() if k != "placement"}})
    return out + cmd("labels.placement", {"layer": layer, **style.get("placement", {"position": "auto"})})


def add_name_points(job, points: Path, layer: str, labelling: list, priority: int) -> None:
    """Names on points of our choosing, for a zoomed or cropped map (see `labels`): an unseen marker per name.

    Nothing is added when no name falls in view: the engine makes no layer from a file without features.
    """
    if not prepare.features_of(points):
        return
    job.data.append(points)
    job.commands += cmd("layer.rename", {"layer": points.stem, "name": layer})
    job.commands += cmd("layer.marker", {"layer": layer, "shape": "circle", "size": 1})
    job.commands += cmd("layer.color", {"layer": layer, "color": "#00000000"})
    job.commands += labelling + cmd("layer.priority", {"layer": layer, "value": priority})


@dataclass(frozen=True)
class Legend:
    title: str
    rows: list


@dataclass(frozen=True)
class Locator:
    """What a locator map is drawn from: the land's file, the bounds it always shows (degrees), the projection."""
    file: Path
    home: list
    projection: str


MAIN_MAP = "main"
LOCATOR_LAND = {"colour": ("#ddd5c3", "#d4d4d4"), "outline": WHITE, "width": 0.3}   # the land, colour and grey; county lines in white


def locator_map(locator: Locator, grey: bool) -> list:
    """Commands that make the engine's second map, the locator's: the land in one plain tone, the counties
    parted by thin white lines. The map being made is named first, to be made active again after."""
    land = "locator_land"
    out = cmd("map.rename", {"name": MAIN_MAP}) + cmd("map.new", {"name": sheet.LOCATOR_MAP})
    out += cmd("layer.addData", {"path": str(locator.file), "name": land})
    out += cmd("layer.color", {"layer": land, "color": LOCATOR_LAND["colour"][grey] + "ff"})
    out += cmd("layer.outline", {"layer": land, "color": LOCATOR_LAND["outline"], "width": LOCATOR_LAND["width"]})
    out += cmd("map.basemap", {"name": "blank"}) + cmd("map.projection", {"type": locator.projection})
    return out + cmd("map.activate", {"name": MAIN_MAP})


SHAPE_RANK = {"area": 0, "line": 1, "point": 2}      # what lies under what among the layers the user orders


def add_files(job, recipe: dict, colours: dict) -> tuple:
    """The user's own layers that are drawn, each from a file of its own in its own look, named on the map by the
    property chosen. Gives (their legend rows, [(engine layer, recipe layer, shape)])."""
    drawn = [item for item in recipe.get("layers", []) if item.startswith("file:") and item not in recipe.get("hidden", [])]
    by_id = {f"file:{layer['id']}": layer for layer in recipe.get("files", [])}
    rows, placed = [], []
    for item in drawn:
        layer = by_id[item]
        path = prepare.user_file(layer)
        name = f"file_{layer['id']}"
        job.data.append(path)
        job.commands += cmd("layer.rename", {"layer": path.stem, "name": name})
        colour = layer["colour"]
        if layer["shape"] == "point":
            job.commands += cmd("layer.marker", {"layer": name, "shape": "circle", "size": layer["size"]})
            job.commands += cmd("layer.color", {"layer": name, "color": colour + "ff"})
            job.commands += cmd("layer.outline", {"layer": name, "color": WHITE, "width": 0.8})
            rows.append(("swatch", colour, layer["name"]))
        elif layer["shape"] == "line":
            job.commands += cmd("layer.lineStrokes", {"layer": name, "strokes": [{"color": colour, "width": layer["width"], "cap": "round", "join": "round"}]})
            rows.append(("line", colour, layer["width"], layer["name"]))
        else:
            job.commands += cmd("layer.color", {"layer": name, "color": colour + "40"})
            job.commands += cmd("layer.outline", {"layer": name, "color": colour, "width": layer["width"]})
            rows.append(("swatch", on_paper(colour + "40"), layer["name"]))
        if layer["labels"]:
            job.commands += label_commands(name, layer["labels"], recipe["font"], colours["text"], 7, haloWidth=1.5, placement={"position": "auto"})
        placed.append((name, item, layer["shape"]))
    omit = set(recipe.get("legend", {}).get("omit", []))
    return [row for row, (_, item, _) in zip(rows, placed) if item not in omit], placed


def on_paper(colour: str) -> str:
    """A see-through colour (#rrggbbaa) as it shows on white paper: what a legend's swatch is filled with."""
    alpha = int(colour[7:9], 16) / 255 if len(colour) == 9 else 1
    channels = [int(colour[n:n + 2], 16) for n in (1, 3, 5)]
    return "#" + "".join(f"{round(255 - (255 - c) * alpha):02x}" for c in channels)


def sources_of(recipe: dict) -> list:
    """The source to credit for each data set the recipe draws, its years written as the recipe asks
    (geomaps.years). What the user wrote of their own figures is printed as they wrote it."""
    choice = recipe.get("years", years.WESTERN)
    written = [years.written(line, choice) for line in program_sources(recipe)]
    if recipe["base"] == "world" or (coloured_by_figures(recipe) and recipe["data"]["source"] in catalog.FIGURES):
        return written
    return written + data_sources(recipe)


def program_sources(recipe: dict) -> list:
    """The program's own sources for what the recipe draws; the user's own figures are credited after them."""
    # The government's open data first, then the word on its licence, then what is not under it.
    if recipe["base"] == "world":
        return [catalog.SOURCE_WORLD_NAMES, catalog.SOURCE_OPEN_LICENCE, catalog.SOURCE_WORLD_BORDERS]
    own = coloured_by_figures(recipe) and recipe["data"]["source"] in catalog.FIGURES
    return [catalog.SOURCE_BOUNDARY,
            *([population_source(recipe)] if own else []),
            *([catalog.source_elevation()] if recipe["contours"]["show"] or recipe.get("relief", {}).get("show") else []),
            *([catalog.source_rivers()] if recipe["rivers"]["show"] else []),
            *overlay_sources(recipe, added=False),
            *([catalog.SOURCE_CLIMATE] if recipe.get("climate", {}).get("show") else []),
            *([catalog.SOURCE_STATIONS] if recipe.get("stations", {}).get("show") and recipe["stations"]["names"] else []),
            catalog.SOURCE_OPEN_LICENCE,
            *overlay_sources(recipe, added=True)]


def overlay_sources(recipe: dict, added: bool) -> list:
    """Whom to credit for the overlays drawn: those that come with the program, or those the user added.
    An added overlay is not open data the program hands on, so its credit goes after the licence line."""
    keys = [key for key in recipe.get("overlays", []) if bool(catalog.OVERLAY_OF[key].pack) == added]
    return list(dict.fromkeys(catalog.OVERLAY_OF[key].source for key in keys))


def coloured_by_figures(recipe: dict) -> bool:
    """Whether the counties are coloured by figures: a climate map takes their place when it is drawn."""
    return recipe["counties"]["fill"] == "density" and not recipe.get("climate", {}).get("show")


def data_sources(recipe: dict) -> list:
    """Whom to credit for the figures the counties are coloured by: the program's own, or as the user says of theirs."""
    if not coloured_by_figures(recipe):
        return []
    if recipe["data"]["source"] in catalog.FIGURES:
        return [population_source(recipe)]
    return [f"資料：{recipe['data']['credit']}"] if recipe["data"]["credit"] else []


def population_source(recipe: dict) -> str:
    """Whom to credit for the figures that come with the program: the factories', or the counties' or townships' population."""
    if recipe["data"]["source"] == "factories":
        return catalog.SOURCE_FACTORIES
    return catalog.SOURCE_POPULATION_TOWNS if recipe["counties"]["level"] == "town" else catalog.SOURCE_POPULATION


def source_lines(recipe: dict) -> list:
    """The sources as the lines printed under the map. They are always printed: the open data's licence
    holds only while what is made from the data names where it came from."""
    return sheet.wrap(sources_of(recipe), SOURCES_LEAD, recipe["page"]["width"] - 2 * sheet.MARGIN, sheet.SOURCE_SIZE)


def frame_of(recipe: dict) -> sheet.Rect:
    """The map frame on the recipe's page, given which elements are shown."""
    page, show = recipe["page"], recipe["show"]
    frame = sheet.frame_rect(page["width"], page["height"], show["title"] and bool(recipe["title"]),
                             show["subtitle"] and bool(recipe["subtitle"]), len(source_lines(recipe)))
    # On a narrow sheet the sources take several lines, and the room is the map's: checked here, where the lines are known.
    if min(frame.w, frame.h) < FRAME_MIN:
        raise RecipeError("紙張太小，放不下地圖和資料來源；請加大紙張，或關掉標題、副標題")
    return frame


def furniture_look(recipe: dict, kind: str) -> dict:
    """What the engine is told about a north arrow's or a scale bar's look, beyond where it goes.

    Only what differs from the engine's own look is said. A black-and-white map keeps its furniture
    black whatever colour the recipe has: a pale colour would not survive a photocopier.
    """
    chosen = recipe[kind]
    coloured = recipe["colour"] != "grey" and chosen["colour"] != sheet.FURNITURE_COLOUR
    look = {"style": chosen["style"]}
    if kind == "northArrow":
        return {**look, **({"fill": chosen["colour"] + "ff", "outline": chosen["colour"]} if coloured else {})}
    if chosen["units"] != "auto":
        look["units"] = chosen["units"]
    if chosen["divisions"]:
        look["divisions"] = chosen["divisions"]
    return {**look, **({"color": chosen["colour"]} if coloured else {})}


def _titles(paper: sheet.Sheet, recipe: dict, ink: str, place) -> None:
    """The title and the subtitle across the top, when shown and written."""
    show, width = recipe["show"], recipe["page"]["width"]
    title, subtitle = show["title"] and bool(recipe["title"]), show["subtitle"] and bool(recipe["subtitle"])
    inner, big = width - 2 * sheet.MARGIN, width >= sheet.WIDE_PAGE
    if title:
        paper.text(recipe["title"], place("title", sheet.Rect(sheet.MARGIN, sheet.MARGIN, inner, sheet.TITLE_H)),
                   size=20 if big else 15, bold=True, align="center", color=ink)
    if subtitle:
        top = sheet.MARGIN + (sheet.TITLE_H if title else 0)
        paper.text(recipe["subtitle"], place("subtitle", sheet.Rect(sheet.MARGIN, top, inner, sheet.SUBTITLE_H)),
                   size=10.5 if big else 9, align="center", color=ink)


def _arrow_and_bar(paper: sheet.Sheet, recipe: dict, frame: sheet.Rect, element: int, taken: list, place) -> None:
    """The north arrow and the scale bar, in the corners the recipe names, each clear of what is already
    there (`taken`: the legend, the inset maps) and of the one placed before it."""
    taken = list(taken)
    for kind, sizes in (("northArrow", sheet.ARROW_SIZES), ("scaleBar", sheet.BAR_SIZES)):
        if not recipe["show"][kind]:
            continue
        spot = sheet.place(frame, recipe[kind]["position"], *sizes[recipe[kind]["size"]], taken)
        paper.furniture(kind, element, place(kind, spot), **furniture_look(recipe, kind))
        taken.append(spot)


def _locator(paper: sheet.Sheet, job: Job, recipe: dict, frame: sheet.Rect, view: sheet.View, element: int, locator: Locator | None,
             colours: dict, taken: list, place) -> sheet.Rect | None:
    """The locator map, in the corner the recipe names, clear of what is already there (`taken`). Gives its box."""
    if not (locator and recipe["show"].get("locator")):
        return None
    bounds = sheet.locator_bounds(locator.home, sheet.visible_rect(view, frame, inset=1.0))
    spot = sheet.place(frame, recipe["locator"]["position"], *sheet.locator_size(bounds, recipe["locator"]["size"], frame), taken)
    job.commands += locator_map(locator, recipe["colour"] == "grey")
    paper.locator(place("locator", spot), bounds, element, colours["ink"], colours["highlight"])
    return spot


def _sources(paper: sheet.Sheet, recipe: dict, frame: sheet.Rect, ink: str, place) -> None:
    """The lines of sources under the map frame."""
    lines = source_lines(recipe)
    if not lines:
        return
    inner = recipe["page"]["width"] - 2 * sheet.MARGIN
    block = place("sources", sheet.Rect(sheet.MARGIN, frame.y + frame.h + 2, inner, sheet.footer_height(len(lines)) - 2))
    for row, line in enumerate(lines):
        paper.text(line, sheet.Rect(block.x, block.y + row * sheet.SOURCE_LINE_H, block.w, sheet.FOOTER_H - 2),
                   size=sheet.SOURCE_SIZE, color=ink)


def compose_canvas(recipe: dict, job: Job, colours: dict, size: tuple, view: sheet.View, legend: Legend, out: Path, dpi: int,
                   to_page=None, charts=None) -> None:
    """The map alone, filling a canvas of `size` millimetres: no title, legend, furniture or sources, which belong
    to the sheet. The notes held on the map are drawn, those on the paper are not. The legend's title and rows go
    in the meta, for the page to show beside the canvas, and the sources as the sheet prints them: a map shown on a
    screen (in class, in focus mode) is made from the open data too, and credits it as a printed one does."""
    width, height = size
    frame = sheet.Rect(0, 0, width, height)
    paper = sheet.Sheet(recipe["font"], width, height)
    paper.frame(frame, view, False)
    if charts:
        charts(paper)
    places = [place for place in notes.placed(recipe["notes"], frame, to_page, frame) if recipe["notes"][place["index"]]["anchor"] == "map"]
    notes.draw(paper, recipe["notes"], places)
    job.commands += paper.commands + cmd("layout.export", {"path": str(out), "dpi": dpi})
    job.meta.update({"page": {"width": width, "height": height}, "frame": {"x": 0, "y": 0, "w": width, "h": height},
                     "view": {"center": view.center, "scale": view.scale}, "fitted": recipe.get("canvas") is None,
                     "elements": [], "notes": places, "canvas": True, "legend": {"title": legend.title, "rows": legend.rows},
                     "sources": SOURCES_LEAD + "\u3000".join(sources_of(recipe))})


def view_from_canvas(recipe: dict, frame: sheet.Rect) -> sheet.View | None:
    """A sheet's view that shows what the canvas showed, when the sheet has none of its own: the same centre, the
    scale such that the canvas's whole width and height fit the frame."""
    canvas = recipe.get("canvas")
    if recipe.get("view") or not canvas:
        return None
    return sheet.View(canvas["center"], round(canvas["scale"] * max(canvas["width"] / frame.w, canvas["height"] / frame.h)))


def compose(recipe: dict, job: Job, colours: dict, frame: sheet.Rect, view: sheet.View, legend: Legend,
            out: Path, dpi: int, insets: list, engine_graticule: bool = True, to_page=None, charts=None,
            locator: Locator | None = None) -> None:
    """Adds the sheet (title, map frame, furniture, legend, sources) and the export to a job whose layers are ready.

    The job's meta gets `elements`: where each thing on the sheet lies, in millimetres from the page's top
    left, so the editor can tell which one a click on the preview lands on.
    """
    page, show = recipe["page"], recipe["show"]
    paper = sheet.Sheet(recipe["font"], page["width"], page["height"])
    placed = []

    def place(key: str, rect: sheet.Rect) -> sheet.Rect:
        placed.append({"key": key, "x": rect.x, "y": rect.y, "w": rect.w, "h": rect.h})
        return rect

    _titles(paper, recipe, colours["text"], place)
    element = paper.frame(frame, view, show["graticule"] and engine_graticule)
    inset_boxes = paper.insets(frame, insets, colours["ink"]) if insets else []
    for inset in inset_boxes:
        place("insets", inset)
    box = None
    if show["legend"]:
        keep_right = sheet.inset_side(frame, max(len(insets), 4)) + sheet.INSET_GAP if insets else 0.0
        box = paper.legend(frame, legend.title, legend.rows, colours["ink"], recipe["legend"]["position"], recipe["legend"]["layout"], keep_right,
                           recipe["legend"].get("columns", 1), recipe["legend"].get("note", ""))
        if box:
            place("legend", box)
    taken = [rect for rect in [box, *inset_boxes] if rect]
    located = _locator(paper, job, recipe, frame, view, element, locator, colours, taken, place)
    _arrow_and_bar(paper, recipe, frame, element, [*taken, *([located] if located else [])], place)
    _sources(paper, recipe, frame, colours["text"], place)
    if charts:                                 # the stations' climate charts, over the map and under the user's notes
        charts(paper)
    # The user's notes go on last, over everything. `to_page` places those held on the map; a world map has none.
    places = notes.placed(recipe["notes"], frame, to_page, sheet.Rect(0, 0, page["width"], page["height"]))
    notes.draw(paper, recipe["notes"], places)
    job.meta["notes"] = places
    job.commands += paper.commands + cmd("layout.export", {"path": str(out), "dpi": dpi})
    job.meta.update({"page": {"width": page["width"], "height": page["height"]},
                     "frame": {"x": frame.x, "y": frame.y, "w": frame.w, "h": frame.h},
                     "view": {"center": view.center, "scale": view.scale}, "fitted": recipe["view"] is None,
                     "elements": placed})
