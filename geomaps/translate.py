"""Turns a normalized recipe into engine commands: the map of Taiwan here, the world in `translate_world`,
and what every sheet holds in `layout`. These, with `engine` and `sheet`, are the only modules that know
rustgis-cli's command ids: swapping the engine means rewriting them; recipes stay as they are.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from . import catalog, classify, climographs, contours, groups, numbers, prepare, relief, sheet, tm, translate_world
from .engine import cmd, gp
from .layout import (COLOURS, HEIGHTS, NAMES, POINT_PLACEMENT, RIVER_NAMES, SHAPE_RANK, WHITE, Job, Legend, Locator, add_files,
                     add_name_points, compose, compose_canvas, frame_of, label_commands, on_paper, sql_list, view_from_canvas)
from .recipe import RecipeError

PROJECTION = f"EPSG:{tm.EPSG}"                # TWD97 TM2 zone 121
LOCATOR_HOME = [catalog.MAIN_ISLAND, "澎湖"]   # what a locator map always shows; more when the map is of another island
WIDTHS = {"contour": 0.35, "index": 0.9, "supplementary": 0.3, "tributary": 0.45, "channel": 1.8}
CONTOUR_KINDS = [(contours.SUPPLEMENTARY, "supplementary", "助曲線"), (contours.REGULAR, "contour", "首曲線"),
                 (contours.INDEX, "index", "計曲線")]
EXTRA_LEVELS = {20: [10], 50: [10, 20], 100: [20, 50]}      # for basins and plains below the first contour
LAND, COUNTIES, HIGHLIGHT, CHANNELS, TRIBUTARIES, NAMED = "land", "counties", "highlight", "channels", "tributaries", "named"
TOWNS = "towns"
TOWN_BORDER = 0.5                             # a township border's share of the county border's width
LABEL_SIZE = {"county": 10, "town": 7}        # points
TEMPLATED = "templated"                        # the layer of the counties' template labels
CLASS_LAYER, NO_DATA_LAYER = "class", "nodata"        # the fills of a map coloured by figures: "class0" is the lowest class
NO_DATA = "#e4e4e4"                                   # a county the figures say nothing about
HEIGHT_GAP = 0.09                             # contour heights closer than this share of the view's diagonal are thinned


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


def figure_title(data: dict) -> str:
    """The legend's title for figures that come with the program; a factory count says which industry it counts."""
    if data["source"] == "factories" and data.get("industry"):
        return f"{catalog.factories()['industries'][data['industry']]}工廠家數（家）"
    return catalog.FIGURES[data["source"]][1] if data["source"] in catalog.FIGURES else catalog.VALUES_TITLE


def figures_of(recipe: dict, drawn: list) -> tuple:
    """(the names of the counties or townships drawn, {name: its figure} for those that have one)."""
    data, field = recipe["data"], catalog.NAME_FIELD[recipe["counties"]["level"]]
    names = list(dict.fromkeys(f["properties"][field] for f in drawn))
    if data["source"] == "custom":
        figures = {name: data["values"][name] for name in names if name in data["values"]}
    elif data["source"] == "factories":
        counts = catalog.factories()["towns" if recipe["counties"]["level"] == "town" else "counties"]
        key = data.get("industry") or "total"
        figures = {name: counts.get(name, {}).get(key, 0) for name in names}
    else:
        own = {f["properties"][field]: f["properties"].get(data["source"]) for f in drawn}
        figures = {name: value for name, value in own.items() if value is not None}
    return names, figures


def class_labels(data: dict, bounds: list) -> tuple:
    """The legend's words for the classes: the figures as the format writes them, or the user's own words for a class."""
    written = numbers.labels(bounds, data.get("format", numbers.PLAIN))
    own = data.get("labels", [])
    return tuple(own[i] if i < len(own) and own[i] else words for i, words in enumerate(written))


def classes_of(recipe: dict, cat: catalog.Catalog, drawn: list) -> Classes:
    """Sorts the counties (or townships) of the features drawn into classes by the recipe's data, method and breaks."""
    data = recipe["data"]
    names, figures = figures_of(recipe, drawn)
    title = data["title"] or figure_title(data)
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
                   class_labels(data, bounds), no_data)


def county_commands(recipe: dict, area_stem: str, colours: dict, classes: Classes | None) -> tuple:
    """Land, county fills, borders and names. Returns (commands, the layers of the fills, lowest first); the
    other layers end up LAND and COUNTIES.

    A map coloured by figures (`classes`) gets a layer for each class that has counties, filled with its
    colour, and one for counties without a figure. The engine's own graduated colouring is not used: it
    makes no class above the largest value in the layer, and then refuses the colours of those it did not make.
    """
    layer, font = recipe["counties"], recipe["font"]
    towns = layer["level"] == "town"
    out = gp("dissolve", input=area_stem, output=LAND)
    # A map of townships draws the county borders over them, merged from the townships so the lines meet.
    out += (cmd("layer.rename", {"layer": area_stem, "name": TOWNS}) + gp("dissolve", input=TOWNS, field="COUNTYNAME", output=COUNTIES)
            if towns else cmd("layer.rename", {"layer": area_stem, "name": COUNTIES}))
    parts, field = (TOWNS, "NAME") if towns else (COUNTIES, "COUNTYNAME")
    # "none" is the bare outline, for fill-in maps; a climate map is multiplied over white, so its colours are its own.
    land = WHITE if layer["fill"] == "none" or recipe.get("climate", {}).get("show") else colours["land"]
    out += cmd("layer.color", {"layer": LAND, "color": land + "ff"})
    out += cmd("layer.outline", {"layer": LAND, "color": colours["ink"], "width": 0.8})
    fills = []
    if classes:
        groups = [(f"{CLASS_LAYER}{index}", colour, names) for index, (colour, names) in enumerate(zip(classes.colours, classes.members))]
        for name, colour, counties in [*groups, (NO_DATA_LAYER, classes.no_data, classes.missing)]:
            if not counties:
                continue
            out += gp("exportFeatures", input=parts, where=f"{field} IN ({sql_list(counties)})", output=name)
            out += cmd("layer.color", {"layer": name, "color": colour + "ff"})
            out += cmd("layer.outline", {"layer": name, "color": colours["ink"] + "00", "width": 0})
            fills.append(name)
    if layer["fill"] == "groups":            # coloured by hand: each group's townships too, by their county
        drawn, fills, _ = group_commands(recipe, parts)
        out += drawn
    out += cmd("layer.noFill", {"layer": COUNTIES})
    out += cmd("layer.outline", {"layer": COUNTIES, "color": colours["ink"] + ("ff" if layer["borders"] else "00"), "width": layer["borderWidth"]})
    if towns:
        width = max(round(layer["borderWidth"] * TOWN_BORDER, 2), 0.1)
        out += cmd("layer.noFill", {"layer": TOWNS})
        out += cmd("layer.outline", {"layer": TOWNS, "color": colours["ink"] + ("ff" if layer["borders"] else "00"), "width": width})
    if layer["highlight"]:
        out += gp("exportFeatures", input=COUNTIES, where=f"COUNTYNAME IN ({sql_list(layer['highlight'])})", output=HIGHLIGHT)
        out += cmd("layer.color", {"layer": HIGHLIGHT, "color": colours["highlight"] + "ff"})
        out += cmd("layer.outline", {"layer": HIGHLIGHT, "color": colours["ink"], "width": 0.8})
    if layer["labels"] not in ("none", "template") and recipe["view"] is None:       # a template's words are a layer of their own
        out += county_label_commands(recipe, parts, colours, {"position": "auto", "callout": not towns})
    return out, fills


def group_commands(recipe: dict, parts: str = COUNTIES) -> tuple:
    """The counties' groups coloured by hand (geomaps/groups.py): (commands, layers, legend rows)."""
    layer = recipe["counties"]
    shades = groups.shades(layer["groups"], groups.GREYS if recipe["colour"] == "grey" else None)
    return groups.commands(layer["groups"], shades, parts, "COUNTYNAME", sql_list)


def template_labels(recipe: dict, area_file: Path, drawn: list) -> Path:
    """The area with each county's (or township's) LABEL its template filled in: its name and figure."""
    field = catalog.NAME_FIELD[recipe["counties"]["level"]]
    _, figures = figures_of(recipe, drawn)
    template, fmt = recipe["counties"]["template"], recipe["data"]["format"]
    texts = {}
    for feature in prepare.features_of(area_file):
        props = feature["properties"]
        texts[props[field]] = numbers.filled(template, props.get("LABEL") or props[field], figures.get(props[field]), fmt)
    return prepare.relabelled(area_file, texts, field)


def add_template_labels(job: Job, recipe: dict, labelled: Path, colours: dict, top: int) -> None:
    """The template's words over the map unzoomed, the engine placing them on each county as it does names."""
    job.data.append(labelled)
    job.commands += cmd("layer.rename", {"layer": labelled.stem, "name": TEMPLATED})
    job.commands += cmd("layer.noFill", {"layer": TEMPLATED}) + cmd("layer.outline", {"layer": TEMPLATED, "color": "#00000000", "width": 0})
    towns = recipe["counties"]["level"] == "town"
    job.commands += county_label_commands(recipe, TEMPLATED, colours, {"position": "auto", "callout": not towns})
    job.commands += cmd("layer.priority", {"layer": TEMPLATED, "value": top})


def county_label_commands(recipe: dict, layer: str, colours: dict, placement: dict) -> list:
    numbered = recipe["counties"]["labels"] == "number"
    size = 11 if numbered else LABEL_SIZE[recipe["counties"]["level"]]
    return label_commands(layer, "NUM" if numbered else "LABEL", recipe["font"], colours["text"], size,
                          bold=numbered, haloWidth=2 if size >= 10 else 1.5, placement=placement)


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


on_white = on_paper                            # a see-through colour as it shows on white paper


def owner_of(key: str, recipe: dict) -> str:
    """The layer the user listed that an overlay is drawn for: itself, or the one that brought it along."""
    return key if key in recipe["layers"] else next((o.key for o in catalog.OVERLAYS if key in o.also), key)


def overlay_commands(recipe: dict, lines: dict, colours: dict) -> tuple:
    """The overlays the recipe asks for, from their files cut to the area (`lines`: file name to its stem).
    Gives (commands, legend rows, layers, lowest first)."""
    mode = "grey" if recipe["colour"] == "grey" else "colour"
    shown = [catalog.OVERLAY_OF[key] for key in recipe["overlays"]]
    out, rows, layers = [], [], []
    omit = set(recipe.get("legend", {}).get("omit", []))
    for overlay in shown:
        listed = not omit or owner_of(overlay.key, recipe) not in omit          # in the legend, unless its layer was left out of it
        source = lines[overlay.file]
        if overlay.key == "stations":
            kinds = [key for key in catalog.STATION_KINDS if key in recipe["overlays"]]
            if not kinds:
                continue
            where = f"KIND IN ({sql_list(kinds)})"
        else:
            where = f"KIND = '{overlay.key}'"
        out += gp("exportFeatures", input=source, where=where, output=overlay.key)
        look = overlay.look[mode]
        if overlay.shape == "line":
            colour, width, dash = look
            out += cmd("layer.lineStrokes", {"layer": overlay.key, "strokes": [{"color": colour, "width": width, "cap": "round", "join": "round",
                                                                               **({"dash": dash} if dash else {})}]})
            if listed:
                rows.append(("line", colour, width, dash, overlay.legend or overlay.label) if dash else ("line", colour, width, overlay.legend or overlay.label))
        elif overlay.shape == "area":
            fill, edge = look
            out += cmd("layer.color", {"layer": overlay.key, "color": fill}) + cmd("layer.outline", {"layer": overlay.key, "color": edge, "width": 0.8})
            if listed:
                rows.append(("swatch", on_white(fill), overlay.legend or overlay.label))
        else:
            fill, edge, *size = look
            out += cmd("layer.marker", {"layer": overlay.key, "shape": "circle", "size": size[0] if size else 5})
            out += cmd("layer.color", {"layer": overlay.key, "color": fill + "ff"}) + cmd("layer.outline", {"layer": overlay.key, "color": edge, "width": 0.6 if size else 1})
            if overlay.legend and listed:
                rows.append(("swatch", fill, overlay.legend))
        if overlay.names:
            out += label_commands(overlay.key, overlay.names, recipe["font"], colours["text"], 7, haloWidth=1.5, placement={"position": "auto"})
        layers.append(overlay.key)
    used = dict.fromkeys(lines.values())
    return out + [c for stem in used for c in cmd("layer.remove", {"layer": stem})], rows, layers


def add_overlays(job: Job, recipe: dict, area_file: Path, colours: dict) -> tuple:
    """The overlays of the area, cut and added to the job. Gives (their legend rows, their engine layers)."""
    recipe = {**recipe, "overlays": catalog.drawn_overlays(recipe["overlays"])}
    files = dict.fromkeys(catalog.OVERLAY_OF[key].file for key in recipe["overlays"])
    whole = {name for name in files if not any(o.file == name and o.clip for o in catalog.OVERLAYS)}
    cut = {name: catalog.overlay_file(name) if name in whole else prepare.clipped_overlay(name, area_file) for name in files}
    # A file with nothing in the area comes back as a layer without fields, which the engine cannot pick from.
    cut = {name: path for name, path in cut.items() if prepare.features_of(path)}
    shown = {**recipe, "overlays": [key for key in recipe["overlays"] if catalog.OVERLAY_OF[key].file in cut]}
    commands, rows, layers = overlay_commands(shown, {name: path.stem for name, path in cut.items()}, colours)
    job.data += list(cut.values())
    job.commands += commands
    return rows, layers


RELIEF_LAYER = "relief"
RELIEF_SEE_THROUGH = {"colour": 45, "grey": 55}     # percent: the shading darkens what is under it, not hides it


MM_PER_INCH = 25.4
SEE_THROUGH_RANGE = (0, 90)                          # percent: never solid, never gone


def ground_per_pixel(view: sheet.View, dpi: int) -> float:
    """Metres of land a pixel of the output covers, at the view's scale: the finest the relief can show there."""
    return view.scale * MM_PER_INCH / dpi / 1000


def add_relief(job: Job, recipe: dict, area_file: Path, bounds: list, ground: float) -> str:
    """The shaded relief of the area, multiplied over the land and fills, lit and as fine as the recipe says. Says in
    the meta how fine each detail would be here, and how long this computer has taken a million cells. Gives its layer."""
    shade = recipe["relief"]
    steps = relief.steps(bounds, ground)
    file = prepare.relief_window(area_file, bounds, steps[shade["detail"]])
    job.data.append(file)
    altitude, lighter = relief.STRENGTHS[shade["strength"]]
    see_through = min(SEE_THROUGH_RANGE[1], max(SEE_THROUGH_RANGE[0], RELIEF_SEE_THROUGH[recipe["colour"]] + lighter))
    job.commands += cmd("layer.rename", {"layer": file.stem, "name": RELIEF_LAYER})
    job.commands += cmd("raster.symbology", {"layer": RELIEF_LAYER, "type": "shadedRelief", "grey": True,
                                             "azimuth": relief.LIGHTS[shade["light"]], "altitude": altitude, "zFactor": shade["exaggeration"]})
    job.commands += cmd("layer.blend", {"layer": RELIEF_LAYER, "mode": "multiply"})
    job.commands += cmd("layer.transparency", {"layer": RELIEF_LAYER, "value": see_through})
    job.meta["relief"] = {"detail": shade["detail"], "rate": prepare.relief_rate(),
                          "choices": {detail: {"spacing": round(step * relief.PIXEL), "cells": relief.cells(bounds, step)}
                                      for detail, step in steps.items()}}
    return RELIEF_LAYER


CLIMATE_LAYER = "climate"


def climate_colours(recipe: dict) -> list:
    """The climate map's class colours: its own, or greys on a black-and-white map."""
    _, _, breaks, colours = catalog.CLIMATE[recipe["climate"]["element"]]
    return grey_ramp(5, 75, len(colours)) if recipe["colour"] == "grey" else list(colours)


def add_climate(job: Job, recipe: dict, area_file: Path, bounds: list) -> tuple:
    """The climate map of the area, multiplied over the land (white in it is nothing). Gives (its layer, its legend's title and rows)."""
    _, title, breaks, _ = catalog.CLIMATE[recipe["climate"]["element"]]
    colours = climate_colours(recipe)
    file = prepare.climate_window(area_file, bounds, recipe["climate"]["element"], colours)
    job.data.append(file)
    job.commands += cmd("layer.rename", {"layer": file.stem, "name": CLIMATE_LAYER})
    job.commands += cmd("raster.symbology", {"layer": CLIMATE_LAYER, "type": "rgb"})
    job.commands += cmd("layer.blend", {"layer": CLIMATE_LAYER, "mode": "multiply"})
    rows = [("swatch", colour, label) for colour, label in zip(colours, numbers.labels(breaks))]
    return CLIMATE_LAYER, title, rows


def with_view(recipe: dict, canvas: tuple | None) -> dict:
    """The recipe with the view it is drawn at: on the canvas, the canvas's own; on a sheet with none of its own,
    what the canvas showed (`view_from_canvas`); else as it is. What follows reads only `view`."""
    if canvas:
        own = recipe.get("canvas")
        return {**recipe, "view": {"center": own["center"], "scale": own["scale"]} if own else None}
    shown = view_from_canvas(recipe, frame_of(recipe))
    return {**recipe, "view": {"center": shown.center, "scale": shown.scale}} if shown else recipe


def build(recipe: dict, cat: catalog.Catalog, out: Path, dpi: int, canvas: tuple | None = None) -> Job:
    """Everything needed to draw `recipe` (already normalized) to `out` (.png or .pdf): the sheet, or with `canvas`
    (width, height in millimetres) the map alone filling a canvas that size."""
    recipe = with_view(recipe, canvas)
    if recipe["base"] == "world":
        return translate_world.build(recipe, out, dpi, canvas)
    return build_taiwan(recipe, cat, out, dpi, canvas)


def taiwan_view(recipe: dict, cat: catalog.Catalog, canvas: tuple | None = None) -> tuple:
    """(the map frame, the view in it) of a map of Taiwan: the recipe's own view, or the one that fits its area.
    On a canvas the frame is the whole canvas and there are no inset maps beside it."""
    area = recipe["area"]
    frame = sheet.Rect(0, 0, *canvas) if canvas else frame_of(recipe)
    if recipe["view"]:
        return frame, sheet.View(**recipe["view"])
    return frame, sheet.fit_beside_insets(cat.extent(area["counties"], area["regions"]), frame, bool(area["insets"]) and not canvas)


def add_contours(job: Job, recipe: dict, area_file: Path, bounds: list, colours: dict) -> tuple:
    """The contours of the area, cut and added to the job. Gives (their file, their legend rows, their layers)."""
    interval, extra = contour_plan(recipe, bounds)
    file = prepare.clipped_contours(area_file, bounds, interval, extra)
    commands, contour_rows, layers = contour_commands(recipe, file.stem, colours, bool(extra))
    job.data.append(file)
    job.commands += commands
    labels = {"index": f"計曲線（每 {contours.INDEX_EVERY[interval]:,} 公尺）", "contour": f"首曲線（每 {interval} 公尺）",
              "supplementary": f"助曲線（{'、'.join(str(e) for e in extra)} 公尺）"}
    job.meta["contourInterval"] = interval
    return file, [(*row[:3], labels[kind]) for row, kind in zip(contour_rows, reversed(layers))], layers


def add_rivers(job: Job, recipe: dict, area_file: Path, colours: dict) -> tuple:
    """The rivers of the area, cut and added to the job. Gives (the channels' file, their legend rows, their layers)."""
    channels, tributaries = prepare.clipped_rivers(area_file)
    commands, river_rows, layers = river_commands(recipe, channels.stem, tributaries.stem, colours)
    job.data += [channels, tributaries]
    job.commands += commands
    job.meta["riverNames"] = prepare.river_names(channels)
    return channels, river_rows, layers


def add_zoomed_names(job: Job, recipe: dict, colours: dict, visible: tuple, files: tuple, top: int, labelled: Path | None = None) -> None:
    """On a zoomed map, the names as points inside what shows: the engine would put each at a point of the
    whole feature, often off the sheet. `files` are the area's, the contours' and the channels' (None if not drawn);
    `top` is the priority above the map's layers."""
    area_file, contour_file, channels = files
    if recipe["counties"]["labels"] != "none":
        source = catalog.TOWNS_FILE if recipe["counties"]["level"] == "town" else catalog.COUNTIES_FILE
        named = labelled or area_file                    # a template's words, or the names
        points = prepare.name_points(source, prepare.features_of(named), ("LABEL", "NUM"), visible, named.name)
        add_name_points(job, points, NAMES, county_label_commands(recipe, NAMES, colours, POINT_PLACEMENT), top)
    if contour_file and recipe["contours"]["labels"]:
        lines = [f for f in prepare.features_of(contour_file) if f["properties"].get("KIND") != contours.REGULAR]
        points = prepare.name_points(contour_file, lines, ("LABEL",), visible, gap=HEIGHT_GAP)
        add_name_points(job, points, HEIGHTS, height_label_commands(recipe, HEIGHTS, colours, POINT_PLACEMENT), top + 2)
    if channels and recipe["rivers"]["names"]:
        wanted = set(recipe["rivers"]["names"])
        rivers = [f for f in prepare.features_of(channels) if f["properties"].get("RIVER_NAME") in wanted]
        points = prepare.name_points(channels, rivers, ("RIVER_NAME",), visible, sorted(wanted))
        add_name_points(job, points, RIVER_NAMES, river_label_commands(recipe, RIVER_NAMES, colours, POINT_PLACEMENT), top + 1)


def stacked(recipe: dict, base: list, under: list, borders: list, over: list) -> list:
    """The layers from the bottom: `base` as given (land, fills, shaded relief and climate: what covers the land
    always lies under the rest), then `under` and `over` ordered as the user listed them within each kind of
    shape (areas, lines, points), with the county borders between them. Each of `under` and `over` is
    [(engine layer, recipe layer, shape)]."""
    position = {item: index for index, item in enumerate(recipe["layers"])}

    def ordered(entries: list) -> list:
        return [name for name, item, shape in sorted(entries, key=lambda e: (SHAPE_RANK[e[2]], position.get(e[1], 0)))]
    return [*base, *ordered(under), *borders, *ordered(over)]


def build_taiwan(recipe: dict, cat: catalog.Catalog, out: Path, dpi: int, canvas: tuple | None = None) -> Job:
    """A map of Taiwan: counties, with contours, rivers, the overlays and the user's own layers over them as listed."""
    if not recipe["counties"]["show"]:           # the counties hidden: the land is left, plain and unnamed
        recipe = {**recipe, "counties": {**recipe["counties"], "fill": "plain", "borders": False, "labels": "none", "highlight": []}}
    area, colours = recipe["area"], COLOURS[recipe["colour"]]
    bounds = cat.extent(area["counties"], area["regions"])
    towns = recipe["counties"]["level"] == "town"
    regions = [*area["regions"], *area["insets"]]
    area_file = (prepare.town_area if towns else prepare.area)(cat, area["counties"], regions)
    drawn = (cat.select_towns if towns else cat.select)(area["counties"], regions)
    # A climate map takes the place of the counties' colours: one map, one legend.
    classes = classes_of(recipe, cat, drawn) if recipe["counties"]["fill"] == "density" and not recipe["climate"]["show"] else None
    commands, fills = county_commands(recipe, area_file.stem, colours, classes)
    job = Job(data=[area_file], commands=commands)
    rows, legend_title, shading = [], "", []
    if recipe["climate"]["show"]:
        layer, legend_title, rows = add_climate(job, recipe, area_file, bounds)
        shading.append(layer)
    if recipe["relief"]["show"]:
        _, relief_view = taiwan_view(recipe, cat, canvas)
        shading.append(add_relief(job, recipe, area_file, bounds, ground_per_pixel(relief_view, dpi)))
    omit = set(recipe["legend"]["omit"])
    if "climate" in omit:
        rows, legend_title = [], ""
    if recipe["counties"]["fill"] == "groups" and "counties" not in omit:
        rows += group_commands(recipe)[2]
    if classes and "counties" not in omit:
        rows += classes.rows
        legend_title = classes.title
    if classes:
        job.meta["classes"] = {"breaks": list(classes.breaks), "counts": [len(m) for m in classes.members], "missing": list(classes.missing),
                               "written": numbers.labels(list(classes.breaks), recipe["data"]["format"])}     # each class's figures, before the user's words
    file = channels = None
    drawn_lines = [(HIGHLIGHT, "counties", "area")] if recipe["counties"]["highlight"] else []
    if recipe["contours"]["show"]:
        file, contour_rows, layers = add_contours(job, recipe, area_file, bounds, colours)
        rows = [*rows, *([] if "contours" in omit else contour_rows)]
        drawn_lines += [(name, "contours", "line") for name in layers]
    if recipe["rivers"]["show"]:
        channels, river_rows, layers = add_rivers(job, recipe, area_file, colours)
        rows = [*rows, *([] if "rivers" in omit else river_rows)]
        drawn_lines += [(name, "rivers", "line") for name in layers]
    on_top = []
    if recipe["overlays"]:
        overlay_rows, overlays = add_overlays(job, recipe, area_file, colours)
        rows = [*rows, *overlay_rows]
        on_top += [(key, owner_of(key, recipe), catalog.OVERLAY_OF[key].shape) for key in overlays]
    file_rows, files = add_files(job, recipe, colours)
    rows, on_top = [*rows, *file_rows], [*on_top, *files]
    # County borders and names go over the contours and rivers unless the counties are filled; roads, railways
    # and the user's layers go over everything. Within each, the user's order, areas under lines under points.
    borders = [*([TOWNS] if towns else []), COUNTIES]
    if recipe["counties"]["fill"] not in ("density", "groups"):
        stack = stacked(recipe, [LAND, *shading], drawn_lines, borders, on_top)
    else:
        stack = stacked(recipe, [LAND, *fills, *shading], [], borders, [*drawn_lines, *on_top])
    for priority, name in enumerate(stack):
        job.commands += cmd("layer.priority", {"layer": name, "value": priority})
    job.commands += cmd("map.basemap", {"name": "blank"}) + cmd("map.projection", {"type": PROJECTION})

    frame, view = taiwan_view(recipe, cat, canvas)
    insets = [] if canvas else [catalog.INSETS[name] for name in area["insets"]]
    labelled = template_labels(recipe, area_file, drawn) if recipe["counties"]["labels"] == "template" else None
    if recipe["view"]:
        add_zoomed_names(job, recipe, colours, sheet.visible_rect(view, frame), (area_file, file, channels), len(stack), labelled)
    elif labelled:
        add_template_labels(job, recipe, labelled, colours, len(stack))
    charts = None
    if recipe["stations"]["show"] and recipe["stations"]["names"]:
        known = climographs.load(catalog.STATIONS_FILE)
        chosen = [known[name] for name in recipe["stations"]["names"]]
        grey = recipe["colour"] == "grey"
        rows = [*rows, *climographs.legend_rows(grey)]
        place = sheet.to_page(view, frame)
        charts = lambda paper: climographs.draw(paper, chosen, place, frame, colours["ink"], grey)   # noqa: E731
    if canvas:
        compose_canvas(recipe, job, colours, canvas, view, Legend(legend_title, rows), out, dpi, to_page=sheet.to_page(view, frame), charts=charts)
    else:
        compose(recipe, job, colours, frame, view, Legend(legend_title, rows), out, dpi, insets, to_page=sheet.to_page(view, frame),
                charts=charts, locator=Locator(catalog.COUNTIES_FILE, cat.extent(cat.counties, LOCATOR_HOME), PROJECTION))
    job.meta["metresPerDegree"] = list(contours.tm.metres_per_degree(view.center[1]))
    return job
