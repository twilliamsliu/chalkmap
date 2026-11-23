"""Turns a normalized recipe into engine commands. The one place that knows rustgis-cli's command ids.

Swapping the engine means rewriting this module (and `engine`, `sheet`); recipes stay as they are.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from . import catalog, classify, contours, notes, prepare, sheet
from .engine import cmd, gp
from .recipe import FRAME_MIN, RecipeError

PROJECTION = "EPSG:3826"                      # TWD97 TM2 zone 121
COLOURS = {
    "colour": {"land": "#f6f1e4", "ink": "#444444", "text": "#1f2a44", "highlight": "#c0392b",
               "contour": "#a0703c", "index": "#6b4423", "supplementary": "#c9a77c",
               "channel": "#1b5fa8", "tributary": "#8ec5ea"},
    "grey": {"land": "#ffffff", "ink": "#222222", "text": "#111111", "highlight": "#666666",
             "contour": "#8a8a8a", "index": "#222222", "supplementary": "#b5b5b5",
             "channel": "#333333", "tributary": "#a8a8a8"},
}
WIDTHS = {"contour": 0.35, "index": 0.9, "supplementary": 0.3, "tributary": 0.45, "channel": 1.8}
CONTOUR_KINDS = [(contours.SUPPLEMENTARY, "supplementary", "助曲線"), (contours.REGULAR, "contour", "首曲線"),
                 (contours.INDEX, "index", "計曲線")]
EXTRA_LEVELS = {20: [10], 50: [10, 20], 100: [20, 50]}      # for basins and plains below the first contour
LAND, COUNTIES, HIGHLIGHT, CHANNELS, TRIBUTARIES, NAMED = "land", "counties", "highlight", "channels", "tributaries", "named"
CLASS_LAYER, NO_DATA_LAYER = "class", "nodata"        # the fills of a map coloured by figures: "class0" is the lowest class
NO_DATA = "#e4e4e4"                                   # a county the figures say nothing about
NAMES, RIVER_NAMES, HEIGHTS = "names", "river_names", "heights"
SOURCES_LEAD = "資料來源\u3000"                  # what the first line of sources starts with
HEIGHT_GAP = 0.09                             # contour heights closer than this share of the view's diagonal are thinned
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


def grey_ramp(lightest: float, darkest: float, classes: int) -> list:
    """Evenly spaced greys, each end a percentage of black."""
    step = (darkest - lightest) / max(classes - 1, 1)
    levels = [round(255 * (1 - (lightest + i * step) / 100)) for i in range(classes)]
    return [f"#{v:02x}{v:02x}{v:02x}" for v in levels]


def auto_interval(bounds: list) -> int:
    """A contour interval that reads well for an area this tall or wide."""
    _, per_lat = contours.tm.metres_per_degree(bounds[1])
    span_km = max(bounds[3] - bounds[1], bounds[2] - bounds[0]) * per_lat / 1000
    wanted = 500 if span_km > 200 else 100 if span_km > 60 else 50 if span_km > 25 else 20
    return max(wanted, contours.smallest_interval(contours.step_for(bounds)))


def contour_plan(recipe: dict, bounds: list) -> tuple:
    """The interval and supplementary levels to draw, refusing an interval finer than the data supports."""
    finest = contours.smallest_interval(contours.step_for(bounds))
    interval = recipe["contours"]["interval"] or auto_interval(bounds)
    if interval < finest:
        raise RecipeError(f"這個範圍太大，等高距最小只能到 {finest} 公尺；請選大一點的等高距或縮小範圍")
    return interval, (EXTRA_LEVELS.get(interval, []) if contours.step_for(bounds) <= 3 else [])


def label_commands(layer: str, field_name: str, font: str, colour: str, size: float, **style) -> list:
    out = cmd("labels.field", {"layer": layer, "field": field_name}) + cmd("labels.enable", {"layer": layer, "on": True})
    out += cmd("labels.style", {"layer": layer, "size": size, "color": colour, "halo": True, "font": font,
                                **{k: v for k, v in style.items() if k != "placement"}})
    return out + cmd("labels.placement", {"layer": layer, **style.get("placement", {"position": "auto"})})


def resample(colours: list, count: int) -> list:
    """`count` colours along a ramp given by a few: the same colours when there are as many, else points between them."""
    if count == len(colours):
        return list(colours)
    if count == 1:
        return [colours[len(colours) // 2]]
    out = []
    for step in range(count):
        at = step * (len(colours) - 1) / (count - 1)
        low = min(int(at), len(colours) - 2)
        part = at - low
        a, b = (tuple(int(colours[k][n:n + 2], 16) for n in (1, 3, 5)) for k in (low, low + 1))
        out.append("#" + "".join(f"{round(x + (y - x) * part):02x}" for x, y in zip(a, b)))
    return out


def ramp_of(recipe: dict, count: int) -> list:
    """The colours of `count` classes, lightest first, as the recipe's palette gives them."""
    counties = recipe["counties"]
    if recipe["colour"] == "grey" or counties["palette"] == catalog.GREY_PALETTE:
        return grey_ramp(*counties["grey"], count)
    chosen = counties["custom"] if counties["palette"] == catalog.CUSTOM_PALETTE else catalog.PALETTES[counties["palette"]]
    return resample(chosen, count)


@dataclass(frozen=True)
class Classes:
    """How the counties drawn divide into classes by the recipe's figures."""
    title: str                                 # the legend's
    breaks: tuple                              # where the classes divide, lowest first
    colours: tuple                             # one for each class, lightest first; none when no county has a figure
    members: tuple                             # for each class, the names of its counties
    missing: tuple                             # counties drawn that have no figure
    labels: tuple                              # what the legend calls each class
    no_data: str                               # the colour of a county without a figure

    @property
    def rows(self) -> list:
        """The legend's rows: one for each class, and one for counties without a figure when there are any."""
        rows = [("swatch", colour, label) for colour, label in zip(self.colours, self.labels)]
        return rows + ([("swatch", self.no_data, "沒有資料")] if self.missing else [])


def classes_of(recipe: dict, cat: catalog.Catalog, drawn: list) -> Classes:
    """Sorts the counties of the features drawn into classes by the recipe's data, method and breaks."""
    data = recipe["data"]
    names = list(dict.fromkeys(f["properties"]["COUNTYNAME"] for f in drawn))
    if data["source"] == "custom":
        figures = {name: data["values"][name] for name in names if name in data["values"]}
    else:
        own = {f["properties"]["COUNTYNAME"]: f["properties"].get("density") for f in drawn}
        figures = {name: value for name, value in own.items() if value is not None}
    title = data["title"] or (catalog.DENSITY_TITLE if data["source"] == "density" else catalog.VALUES_TITLE)
    missing = tuple(name for name in names if name not in figures)
    # On a black-and-white map the classes are greys: a county without a figure is left white, which none of them is.
    no_data = WHITE if recipe["colour"] == "grey" or recipe["counties"]["palette"] == catalog.GREY_PALETTE else NO_DATA
    if not figures:                            # nothing to divide: no classes, and the legend says only that
        return Classes(title, (), (), (), missing, (), no_data)
    bounds = classify.breaks(list(figures.values()), data["method"], data["classes"], data["breaks"])
    members = [[] for _ in range(len(bounds) + 1)]
    for name, value in figures.items():
        members[classify.class_of(value, bounds)].append(name)
    return Classes(title, tuple(bounds), tuple(ramp_of(recipe, len(bounds) + 1)), tuple(tuple(m) for m in members), missing,
                   tuple(classify.labels(bounds)), no_data)


def county_commands(recipe: dict, area_stem: str, colours: dict, classes: Classes | None) -> tuple:
    """Land, county fills, borders and names. Returns (commands, the layers of the fills, lowest first); the
    other layers end up LAND and COUNTIES.

    A map coloured by figures (`classes`) gets a layer for each class that has counties, filled with its
    colour, and one for counties without a figure. The engine's own graduated colouring is not used: it
    makes no class above the largest value in the layer, and then refuses the colours of those it did not make.
    """
    layer, font = recipe["counties"], recipe["font"]
    out = gp("dissolve", input=area_stem, output=LAND) + cmd("layer.rename", {"layer": area_stem, "name": COUNTIES})
    land = WHITE if layer["fill"] == "none" else colours["land"]      # "none" is the bare outline, for fill-in maps
    out += cmd("layer.color", {"layer": LAND, "color": land + "ff"})
    out += cmd("layer.outline", {"layer": LAND, "color": colours["ink"], "width": 0.8})
    fills = []
    if classes:
        groups = [(f"{CLASS_LAYER}{index}", colour, names) for index, (colour, names) in enumerate(zip(classes.colours, classes.members))]
        for name, colour, counties in [*groups, (NO_DATA_LAYER, classes.no_data, classes.missing)]:
            if not counties:
                continue
            out += gp("exportFeatures", input=COUNTIES, where=f"COUNTYNAME IN ({sql_list(counties)})", output=name)
            out += cmd("layer.color", {"layer": name, "color": colour + "ff"})
            out += cmd("layer.outline", {"layer": name, "color": colours["ink"] + "00", "width": 0})
            fills.append(name)
    out += cmd("layer.noFill", {"layer": COUNTIES})
    out += cmd("layer.outline", {"layer": COUNTIES, "color": colours["ink"] + ("ff" if layer["borders"] else "00"), "width": layer["borderWidth"]})
    if layer["highlight"]:
        out += gp("exportFeatures", input=COUNTIES, where=f"COUNTYNAME IN ({sql_list(layer['highlight'])})", output=HIGHLIGHT)
        out += cmd("layer.color", {"layer": HIGHLIGHT, "color": colours["highlight"] + "ff"})
        out += cmd("layer.outline", {"layer": HIGHLIGHT, "color": colours["ink"], "width": 0.8})
    if layer["labels"] != "none" and recipe["view"] is None:
        out += county_label_commands(recipe, COUNTIES, colours, {"position": "auto", "callout": True})
    return out, fills


def county_label_commands(recipe: dict, layer: str, colours: dict, placement: dict) -> list:
    numbered = recipe["counties"]["labels"] == "number"
    return label_commands(layer, "NUM" if numbered else "LABEL", recipe["font"], colours["text"], 11 if numbered else 10,
                          bold=numbered, haloWidth=2, placement=placement)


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


def river_label_commands(recipe: dict, layer: str, colours: dict, placement: dict) -> list:
    return label_commands(layer, "RIVER_NAME", recipe["font"], colours["channel"], 9, bold=True, haloWidth=2, placement=placement)


def contour_commands(recipe: dict, stem: str, colours: dict, supplementary: bool) -> tuple:
    """Contour layers by kind, and the legend rows for them."""
    out, rows, layers = [], [], []
    for value, kind, name in CONTOUR_KINDS:
        if kind == "supplementary" and not supplementary:
            continue
        out += gp("exportFeatures", input=stem, where=f"KIND = {value}", output=kind)
        stroke = {"color": colours[kind], "width": WIDTHS[kind], **({"dash": [3, 2]} if kind == "supplementary" else {})}
        out += cmd("layer.lineStrokes", {"layer": kind, "strokes": [stroke]})
        if recipe["contours"]["labels"] and kind != "contour" and recipe["view"] is None:   # zoomed: heights go on points
            out += height_label_commands(recipe, kind, colours, {"position": "parallel"})
        rows.append(("line", colours[kind], WIDTHS[kind], name))
        layers.append(kind)
    return out + cmd("layer.remove", {"layer": stem}), list(reversed(rows)), layers


def height_label_commands(recipe: dict, layer: str, colours: dict, placement: dict) -> list:
    return label_commands(layer, "LABEL", recipe["font"], colours["index"], 7, placement=placement)


def river_commands(recipe: dict, channels: str, tributaries: str, colours: dict) -> tuple:
    """Main channels dark and heavy over tributaries light and thin; named rivers labelled once each."""
    layer = recipe["rivers"]
    out = cmd("layer.rename", {"layer": channels, "name": CHANNELS}) + cmd("layer.rename", {"layer": tributaries, "name": TRIBUTARIES})
    out += cmd("layer.color", {"layer": CHANNELS, "color": colours["channel"] + "ff"})
    out += cmd("layer.outline", {"layer": CHANNELS, "color": colours["channel"], "width": 0.5})
    rows, layers = [("line", colours["channel"], WIDTHS["channel"], "主要河道")], [CHANNELS]
    if layer["tributaries"]:
        out += cmd("layer.lineStrokes", {"layer": TRIBUTARIES, "strokes": [{"color": colours["tributary"], "width": WIDTHS["tributary"]}]})
        rows.append(("line", colours["tributary"], WIDTHS["tributary"], "支流"))
        layers.insert(0, TRIBUTARIES)
    else:
        out += cmd("layer.remove", {"layer": TRIBUTARIES})
    if layer["names"] and recipe["view"] is None:        # a zoomed map names rivers on points instead
        out += gp("exportFeatures", input=CHANNELS, where=f"RIVER_NAME IN ({sql_list(layer['names'])})", output=NAMED)
        out += cmd("layer.noFill", {"layer": NAMED}) + cmd("layer.outline", {"layer": NAMED, "color": colours["channel"] + "00", "width": 0})
        out += river_label_commands(recipe, NAMED, colours, {"showAll": True})
        layers.append(NAMED)
    return out, rows, layers


@dataclass(frozen=True)
class Legend:
    title: str
    rows: list


def sources_of(recipe: dict) -> list:
    """The source to credit for each data set the recipe draws."""
    # The government's open data first, then the word on its licence, then what is not under it.
    if recipe["base"] == "world":
        return [catalog.SOURCE_WORLD_NAMES, catalog.SOURCE_OPEN_LICENCE, catalog.SOURCE_WORLD_BORDERS]
    own = recipe["counties"]["fill"] == "density" and recipe["data"]["source"] == "density"
    return [catalog.SOURCE_BOUNDARY,
            *([catalog.SOURCE_POPULATION] if own else []),
            *([catalog.source_elevation()] if recipe["contours"]["show"] else []),
            *([catalog.source_rivers()] if recipe["rivers"]["show"] else []),
            catalog.SOURCE_OPEN_LICENCE,
            *([] if own else data_sources(recipe))]


def data_sources(recipe: dict) -> list:
    """Whom to credit for the figures the counties are coloured by: the program's own, or as the user says of theirs."""
    if recipe["counties"]["fill"] != "density":
        return []
    if recipe["data"]["source"] == "density":
        return [catalog.SOURCE_POPULATION]
    return [f"資料：{recipe['data']['credit']}"] if recipe["data"]["credit"] else []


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


def compose(recipe: dict, job: Job, colours: dict, frame: sheet.Rect, view: sheet.View, legend: Legend,
            out: Path, dpi: int, insets: list, engine_graticule: bool = True, to_page=None) -> None:
    """Adds the sheet (title, map frame, furniture, legend, sources) and the export to a job whose layers are ready.

    The job's meta gets `elements`: where each thing on the sheet lies, in millimetres from the page's top
    left, so the editor can tell which one a click on the preview lands on.
    """
    page, show = recipe["page"], recipe["show"]
    title, subtitle = show["title"] and bool(recipe["title"]), show["subtitle"] and bool(recipe["subtitle"])
    paper = sheet.Sheet(recipe["font"], page["width"], page["height"])
    inner, big = page["width"] - 2 * sheet.MARGIN, page["width"] >= sheet.WIDE_PAGE
    placed = []

    def place(key: str, rect: sheet.Rect) -> sheet.Rect:
        placed.append({"key": key, "x": rect.x, "y": rect.y, "w": rect.w, "h": rect.h})
        return rect

    if title:
        paper.text(recipe["title"], place("title", sheet.Rect(sheet.MARGIN, sheet.MARGIN, inner, sheet.TITLE_H)),
                   size=20 if big else 15, bold=True, align="center", color=colours["text"])
    if subtitle:
        top = sheet.MARGIN + (sheet.TITLE_H if title else 0)
        paper.text(recipe["subtitle"], place("subtitle", sheet.Rect(sheet.MARGIN, top, inner, sheet.SUBTITLE_H)),
                   size=10.5 if big else 9, align="center", color=colours["text"])
    element = paper.frame(frame, view, show["graticule"] and engine_graticule)
    inset_boxes = paper.insets(frame, insets, colours["ink"]) if insets else []
    for inset in inset_boxes:
        place("insets", inset)
    box = None
    if show["legend"]:
        keep_right = sheet.inset_side(frame, max(len(insets), 4)) + sheet.INSET_GAP if insets else 0.0
        box = paper.legend(frame, legend.title, legend.rows, colours["ink"], recipe["legend"]["position"], recipe["legend"]["layout"], keep_right)
        if box:
            place("legend", box)
    # The north arrow and the scale bar go to the corners the recipe names, each clear of what is already
    # there: the legend, the inset maps, and the one placed before it.
    taken = [rect for rect in [box, *inset_boxes] if rect]
    for kind, sizes in (("northArrow", sheet.ARROW_SIZES), ("scaleBar", sheet.BAR_SIZES)):
        if not show[kind]:
            continue
        spot = sheet.place(frame, recipe[kind]["position"], *sizes[recipe[kind]["size"]], taken)
        paper.furniture(kind, element, place(kind, spot), **furniture_look(recipe, kind))
        taken.append(spot)
    lines = source_lines(recipe)
    if lines:
        block = place("sources", sheet.Rect(sheet.MARGIN, frame.y + frame.h + 2, inner, sheet.footer_height(len(lines)) - 2))
        for row, line in enumerate(lines):
            paper.text(line, sheet.Rect(block.x, block.y + row * sheet.SOURCE_LINE_H, block.w, sheet.FOOTER_H - 2),
                       size=sheet.SOURCE_SIZE, color=colours["text"])
    # The user's notes go on last, over everything. `to_page` places those held on the map; a world map has none.
    places = notes.placed(recipe["notes"], frame, to_page, sheet.Rect(0, 0, page["width"], page["height"]))
    notes.draw(paper, recipe["notes"], places)
    job.meta["notes"] = places
    job.commands += paper.commands + cmd("layout.export", {"path": str(out), "dpi": dpi})
    job.meta.update({"page": {"width": page["width"], "height": page["height"]},
                     "frame": {"x": frame.x, "y": frame.y, "w": frame.w, "h": frame.h},
                     "view": {"center": view.center, "scale": view.scale}, "fitted": recipe["view"] is None,
                     "elements": placed})


def build(recipe: dict, cat: catalog.Catalog, out: Path, dpi: int) -> Job:
    """Everything needed to draw `recipe` (already normalized) to `out` (.png or .pdf)."""
    if recipe["base"] == "world":
        from . import translate_world          # imported here: it builds on this module
        return translate_world.build(recipe, out, dpi)
    return build_taiwan(recipe, cat, out, dpi)


def taiwan_view(recipe: dict, cat: catalog.Catalog) -> tuple:
    """(the map frame, the view in it) of a map of Taiwan: the recipe's own view, or the one that fits its area."""
    area, frame = recipe["area"], frame_of(recipe)
    if recipe["view"]:
        return frame, sheet.View(**recipe["view"])
    return frame, sheet.fit_beside_insets(cat.extent(area["counties"], area["regions"]), frame, bool(area["insets"]))


def build_taiwan(recipe: dict, cat: catalog.Catalog, out: Path, dpi: int) -> Job:
    """A map of Taiwan: counties, with contours and rivers over them when asked for."""
    area, colours = recipe["area"], COLOURS[recipe["colour"]]
    bounds = cat.extent(area["counties"], area["regions"])
    area_file = prepare.area(cat, area["counties"], [*area["regions"], *area["insets"]])
    drawn = cat.select(area["counties"], [*area["regions"], *area["insets"]])
    classes = classes_of(recipe, cat, drawn) if recipe["counties"]["fill"] == "density" else None
    commands, fills = county_commands(recipe, area_file.stem, colours, classes)
    job = Job(data=[area_file], commands=commands)
    order, rows = [LAND, COUNTIES], []
    legend_title = ""
    if classes:
        rows += classes.rows
        legend_title = classes.title
        job.meta["classes"] = {"breaks": list(classes.breaks), "counts": [len(m) for m in classes.members], "missing": list(classes.missing)}
    if recipe["counties"]["highlight"]:
        order.append(HIGHLIGHT)
    if recipe["contours"]["show"]:
        interval, extra = contour_plan(recipe, bounds)
        file = prepare.clipped_contours(area_file, bounds, interval, extra)
        commands, contour_rows, layers = contour_commands(recipe, file.stem, colours, bool(extra))
        job.data.append(file)
        job.commands += commands
        labels = {"index": f"計曲線（每 {contours.INDEX_EVERY[interval]:,} 公尺）", "contour": f"首曲線（每 {interval} 公尺）",
                  "supplementary": f"助曲線（{'、'.join(str(e) for e in extra)} 公尺）"}
        rows += [(*row[:3], labels[kind]) for row, kind in zip(contour_rows, reversed(layers))]
        order = [*order, *layers]
        job.meta["contourInterval"] = interval
    if recipe["rivers"]["show"]:
        channels, tributaries = prepare.clipped_rivers(area_file)
        commands, river_rows, layers = river_commands(recipe, channels.stem, tributaries.stem, colours)
        job.data += [channels, tributaries]
        job.commands += commands
        rows, order = [*rows, *river_rows], [*order, *layers]
        job.meta["riverNames"] = prepare.river_names(channels)
    # County borders and names go over the lines unless the counties are filled; a higher priority draws on top.
    stack = [LAND, *[name for name in order if name not in (LAND, COUNTIES)], COUNTIES] if recipe["counties"]["fill"] != "density" \
        else [LAND, *fills, COUNTIES, *[name for name in order if name not in (LAND, COUNTIES)]]
    for priority, name in enumerate(stack):
        job.commands += cmd("layer.priority", {"layer": name, "value": priority})
    job.commands += cmd("map.basemap", {"name": "blank"}) + cmd("map.projection", {"type": PROJECTION})

    frame, view = taiwan_view(recipe, cat)
    insets = [catalog.INSETS[name] for name in area["insets"]]
    if recipe["view"]:
        # A zoomed map: the engine would put each name at a point of the whole feature, often off the sheet.
        visible = sheet.visible_rect(view, frame)
        if recipe["counties"]["labels"] != "none":
            points = prepare.name_points(catalog.COUNTIES_FILE, prepare.features_of(area_file), ("LABEL", "NUM"), visible, area_file.name)
            add_name_points(job, points, NAMES, county_label_commands(recipe, NAMES, colours, POINT_PLACEMENT), len(stack))
        if recipe["contours"]["show"] and recipe["contours"]["labels"]:
            lines = [f for f in prepare.features_of(file) if f["properties"].get("KIND") != contours.REGULAR]
            points = prepare.name_points(file, lines, ("LABEL",), visible, gap=HEIGHT_GAP)
            add_name_points(job, points, HEIGHTS, height_label_commands(recipe, HEIGHTS, colours, POINT_PLACEMENT), len(stack) + 2)
        if recipe["rivers"]["show"] and recipe["rivers"]["names"]:
            wanted = set(recipe["rivers"]["names"])
            rivers = [f for f in prepare.features_of(channels) if f["properties"].get("RIVER_NAME") in wanted]
            points = prepare.name_points(channels, rivers, ("RIVER_NAME",), visible, sorted(wanted))
            add_name_points(job, points, RIVER_NAMES, river_label_commands(recipe, RIVER_NAMES, colours, POINT_PLACEMENT), len(stack) + 1)
    compose(recipe, job, colours, frame, view, Legend(legend_title, rows), out, dpi, insets, to_page=sheet.to_page(view, frame))
    job.meta["metresPerDegree"] = list(contours.tm.metres_per_degree(view.center[1]))
    return job
