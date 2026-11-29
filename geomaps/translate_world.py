"""A map of the world or of continents: countries from Natural Earth, in a projection of the user's choice."""
from __future__ import annotations

import math
from pathlib import Path

from . import catalog, graticule, groups, prepare, sheet
from .engine import cmd, gp
from .layout import (COLOURS, NAMES, POINT_PLACEMENT, SHAPE_RANK, WHITE, Job, Legend, add_files, compose, compose_canvas, frame_of, label_commands,
                        add_name_points, sql_list)

DEGREE_METRES = 111_319.49                    # the engine's world projections: a degree on the equator, both ways
MERCATOR_LIMIT = 80                           # degrees of latitude a Mercator map is cut off at
FIT_MARGIN = 1.04
LAND, COUNTRIES, HIGHLIGHT, GRATICULE = "world_land", "countries", "world_highlight", "graticule"
PLAIN = {"colour": "#efe6d2", "grey": "#eeeeee"}
LABEL_FIELDS = {"zh": "NAME_ZH", "en": "NAME_EN"}
# How much these projections narrow a parallel, by latitude in steps of 5° (Robinson's table; the other
# pseudo-cylindrical ones are close enough for deciding which names are in view), and their overall
# east-west and north-south shrink against a plain grid of degrees.
PARALLEL_LENGTH = [1.0, 0.9986, 0.9954, 0.99, 0.9822, 0.973, 0.96, 0.9427, 0.9216, 0.8962, 0.8679, 0.835, 0.7986,
                   0.7597, 0.7186, 0.6732, 0.6213, 0.5722, 0.5322]
EAST_WEST_SHRINK, NORTH_SOUTH_SHRINK = 0.8487, 0.86
NAME_GAP = 0.035                              # country names closer than this share of the view's diagonal are thinned


def box_of(continents: list) -> list:
    """The box a map of these continents shows; the whole world when they span most of it."""
    if len(continents) >= len(catalog.CONTINENTS) - 1:
        return list(catalog.WORLD_BOX)
    boxes = [catalog.CONTINENTS[name][0] for name in continents]
    box = catalog.union(boxes)
    return list(catalog.WORLD_BOX) if box[2] - box[0] > catalog.WHOLE_WORLD_SPAN else box


def mercator_y(lat: float) -> float:
    """Degrees of latitude as Mercator stretches them."""
    lat = max(-MERCATOR_LIMIT, min(MERCATOR_LIMIT, lat))
    return math.degrees(math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)))


def fit(box: list, frame: sheet.Rect, projection: str, centre_lon: float | None) -> sheet.View:
    """The centre and scale at which the frame holds the box.

    In the engine's world projections a scale counts a degree as its length on the equator, east-west
    and north-south alike; Mercator stretches the latitudes. `centre_lon` is set for a map of the whole
    world, which is centred where the user chose rather than on the box.
    """
    west, south, east, north = box
    height = mercator_y(north) - mercator_y(south) if projection == "mercator" else north - south
    scale = max((east - west) * DEGREE_METRES / (frame.w / 1000), height * DEGREE_METRES / (frame.h / 1000))
    lon, lat = centre_lon if centre_lon is not None else (west + east) / 2, (south + north) / 2
    if projection == "mercator":
        scale *= math.cos(math.radians(lat))               # the engine's Mercator scale is true at the centre's latitude
    return sheet.View([round(lon, 4), round(lat, 4)], round(scale * FIT_MARGIN))


def projection_of(recipe: dict, whole_world: bool, view: sheet.View) -> str:
    """The engine's projection string. A world map is centred on the chosen meridian, a regional one on itself."""
    name = recipe["world"]["projection"]
    if name == "mercator":
        return name
    return f"{name} +lon_0={round(view.center[0])}" if not whole_world or view.center[0] else name


def inverse_mercator_y(y: float) -> float:
    return math.degrees(2 * math.atan(math.exp(math.radians(y))) - math.pi / 2)


def parallel_length(lat: float) -> float:
    """The length of a parallel against the equator's, interpolated from the table."""
    position = min(abs(lat), 90) / 5
    low = min(int(position), len(PARALLEL_LENGTH) - 2)
    return PARALLEL_LENGTH[low] + (PARALLEL_LENGTH[low + 1] - PARALLEL_LENGTH[low]) * (position - low)


def visible_rect(view: sheet.View, frame: sheet.Rect, projection: str, middle: float, inset: float = 0.92) -> tuple:
    """The longitudes and latitudes a frame shows, in longitudes of `middle` ± 180 (the map's own span).

    Approximate, as these projections curve the meridians: right near the middle of the map, a little
    narrow towards its sides, which the inset allows for.
    """
    half_w = frame.w / 1000 * view.scale / 2 * inset / DEGREE_METRES
    half_h = frame.h / 1000 * view.scale / 2 * inset / DEGREE_METRES
    lon = (view.center[0] - middle + 180) % 360 - 180 + middle
    if projection == "mercator":
        stretch = math.cos(math.radians(view.center[1]))    # its scale is true at the centre's latitude
        y, half_w, half_h = mercator_y(view.center[1]), half_w / stretch, half_h / stretch
        return (max(lon - half_w, middle - 180), inverse_mercator_y(y - half_h),
                min(lon + half_w, middle + 180), inverse_mercator_y(y + half_h))
    half_w /= EAST_WEST_SHRINK * parallel_length(view.center[1])      # a frame holds more degrees where parallels are short
    half_h /= NORTH_SOUTH_SHRINK
    return (max(lon - half_w, middle - 180), max(view.center[1] - half_h, -90.0),
            min(lon + half_w, middle + 180), min(view.center[1] + half_h, 90.0))


def metres_per_degree(projection: str, lat: float) -> list:
    """Metres of map (at the map's scale) in a degree east-west and north-south near a latitude, for dragging."""
    if projection == "mercator":
        both = DEGREE_METRES * math.cos(math.radians(lat))
        return [both, both]
    return [DEGREE_METRES * EAST_WEST_SHRINK * parallel_length(lat), DEGREE_METRES * NORTH_SOUTH_SHRINK]


def country_label_commands(recipe: dict, layer: str, colours: dict, placement: dict) -> list:
    return label_commands(layer, LABEL_FIELDS[recipe["world"]["labels"]], recipe["font"], colours["text"], 7,
                          haloWidth=1.5, placement=placement)


def add_fills(job: Job, recipe: dict, colours: dict) -> tuple:
    """The countries' fill, borders and highlight. Gives (the legend's rows, the layers from the bottom up)."""
    layer = recipe["world"]
    rows, stack = [], [COUNTRIES]
    if layer["fill"] == "continent" and recipe["colour"] != "grey":
        shown = [*layer["continents"], catalog.OTHER_CONTINENT]
        for name in shown:
            colour = catalog.CONTINENTS[name][1] if name in catalog.CONTINENTS else catalog.OTHER_COLOUR
            part = f"continent_{shown.index(name)}"
            job.commands += gp("exportFeatures", input=COUNTRIES, where=f"CONTINENT = '{name}'", output=part)
            job.commands += cmd("layer.color", {"layer": part, "color": colour + "ff"})
            job.commands += cmd("layer.outline", {"layer": part, "color": colours["ink"] + "00", "width": 0})
            stack.insert(0, part)
            if name in catalog.CONTINENTS:
                rows.append(("swatch", colour, name))
        job.commands += cmd("layer.noFill", {"layer": COUNTRIES})
    elif layer["fill"] == "groups":            # coloured by hand, the rest plain
        shades = groups.shades(layer["groups"], groups.GREYS if recipe["colour"] == "grey" else None)
        # Over the countries, so each keeps its border: drawn round it, as the countries' own are under it.
        border = (colours["ink"] + ("ff" if layer["borders"] else "00"), layer["borderWidth"])
        drawn, layers, rows = groups.commands(layer["groups"], shades, COUNTRIES, "ISO", sql_list, border)
        job.commands += cmd("layer.color", {"layer": COUNTRIES, "color": PLAIN[recipe["colour"]] + "ff"}) + drawn
        stack = [COUNTRIES, *layers]
    elif layer["fill"] == "none":
        job.commands += cmd("layer.color", {"layer": COUNTRIES, "color": WHITE + "ff"})
    else:
        job.commands += cmd("layer.color", {"layer": COUNTRIES, "color": PLAIN[recipe["colour"]] + "ff"})
    job.commands += cmd("layer.outline", {"layer": COUNTRIES, "color": colours["ink"] + ("ff" if layer["borders"] else "00"), "width": layer["borderWidth"]})
    if layer["highlight"]:
        job.commands += gp("exportFeatures", input=COUNTRIES, where=f"ISO IN ({sql_list(layer['highlight'])})", output=HIGHLIGHT)
        job.commands += cmd("layer.color", {"layer": HIGHLIGHT, "color": colours["highlight"] + "ff"})
        job.commands += cmd("layer.outline", {"layer": HIGHLIGHT, "color": colours["ink"], "width": 0.6})
        stack.append(HIGHLIGHT)
    return rows, stack


def add_graticule(job: Job, view: sheet.View, frame: sheet.Rect, projection: str, middle: float, ink: str) -> None:
    """Our own lines of latitude and longitude: the engine's do not appear in these projections."""
    west, _, east, _ = visible_rect(view, frame, projection, middle, inset=1.0)
    lines = prepare.graticule_lines(graticule.step_for(east - west), middle)
    job.data.append(lines)
    job.commands += cmd("layer.rename", {"layer": lines.stem, "name": GRATICULE})
    job.commands += cmd("layer.lineStrokes", {"layer": GRATICULE, "strokes": [{"color": ink + "55", "width": 0.25}]})
    job.commands += cmd("layer.priority", {"layer": GRATICULE, "value": -1})      # under the land: it shows over the sea


def build(recipe: dict, out: Path, dpi: int, canvas: tuple | None = None) -> Job:
    """Everything needed to draw a normalized world recipe to `out`."""
    if "world" in recipe.get("hidden", []):     # the countries hidden: nothing of them is drawn
        recipe = {**recipe, "world": {**recipe["world"], "fill": "none", "borders": False, "labels": "none", "highlight": []}}
    layer, colours = recipe["world"], COLOURS[recipe["colour"]]
    world = catalog.load_world()
    file = prepare.world(world, layer["continents"])
    job = Job(data=[file])
    job.commands += cmd("layer.rename", {"layer": file.stem, "name": COUNTRIES})
    # A group's countries off the continents drawn are left out: a group with none drawn has no row in the legend.
    drawn = {f["properties"]["ISO"] for f in world.select(layer["continents"])}
    on_map = [{**g, "members": [m for m in g["members"] if m in drawn]} for g in layer["groups"]]
    rows, stack = add_fills(job, {**recipe, "world": {**layer, "groups": on_map}}, colours)
    if "world" in recipe["legend"]["omit"]:
        rows = []
    box = box_of(layer["continents"])
    whole_world = box == catalog.WORLD_BOX
    # Only a map of the whole world shows every country whole. Any other, a continent as much as a zoomed
    # view, cuts some off (Russia on a map of Europe), and their names go on points we choose.
    own_names = layer["labels"] != "none" and (recipe["view"] is not None or not whole_world)
    if layer["labels"] != "none" and not own_names:
        job.commands += country_label_commands(recipe, COUNTRIES, colours, {"position": "auto"})
    file_rows, files = add_files(job, recipe, colours)
    rows = [*rows, *file_rows]
    position = {item: index for index, item in enumerate(recipe.get("layers", []))}
    stack = [*stack, *(name for name, item, shape in sorted(files, key=lambda f: (SHAPE_RANK[f[2]], position.get(f[1], 0))))]
    for priority, name in enumerate(stack):
        job.commands += cmd("layer.priority", {"layer": name, "value": priority})

    frame = sheet.Rect(0, 0, *canvas) if canvas else frame_of(recipe)
    centre_lon = catalog.CENTRES[layer["centre"]][1] if whole_world else None
    view = sheet.View(**recipe["view"]) if recipe["view"] else fit(box, frame, layer["projection"], centre_lon)
    fitted = fit(box, frame, layer["projection"], centre_lon)
    projection = projection_of(recipe, whole_world, fitted)
    middle = 0.0 if layer["projection"] == "mercator" else float(round(fitted.center[0]))    # the map's central meridian
    if recipe["show"]["graticule"]:
        add_graticule(job, view, frame, layer["projection"], middle, colours["ink"])
    if own_names:
        points = prepare.name_points(catalog.WORLD_FILE, prepare.features_of(file), tuple(LABEL_FIELDS.values()),
                                     visible_rect(view, frame, layer["projection"], middle), file.name, gap=NAME_GAP, centre=middle)
        add_name_points(job, points, NAMES, country_label_commands(recipe, NAMES, colours, POINT_PLACEMENT), len(stack))
    job.commands += cmd("map.basemap", {"name": "blank"}) + cmd("map.projection", {"type": projection})
    # The engine's own graticule does not appear in these projections; the lines above are ours.
    if canvas:
        compose_canvas(recipe, job, colours, canvas, view, Legend("", rows), out, dpi)
    else:
        compose(recipe, job, colours, frame, view, Legend("", rows), out, dpi, [], engine_graticule=False)
    job.meta["metresPerDegree"] = metres_per_degree(layer["projection"], view.center[1])
    return job
