"""The map recipe: what map is wanted, with no engine commands in it.

A recipe is plain JSON, so it can be saved, reopened and edited. `normalize` fills in what is
missing and rejects what makes no sense, so everything after it can trust the recipe.
"""
from __future__ import annotations

import copy
import re

from . import catalog, classify, contours, groups, notes, numbers, relief, sheet, userdata, years
from .checks import is_number

VERSION = 1
PAGE_MM = (60, 900)                           # the smallest and largest page side accepted
PAGE_AREA_MAX = 420 * 594                     # square millimetres (A2): larger sheets at 300 dpi exhaust memory
FRAME_MIN = 30                                # millimetres left for the map once the other elements are placed
SCALE = (1_000, 400_000_000)                  # a street map to the whole world on a postcard
TEXT_MAX = 200
LABEL_MAX = 30                  # characters of a class's own words in the legend
NOTE_MAX = 80                   # of the line under the legend
COLOUR = re.compile(r"#[0-9a-fA-F]{6}")
BORDER_WIDTH = (0.1, 3.0)                     # points
VALUE_MAX = 1e15                              # a figure larger than this is a mistake, and awkward to print

DEFAULT = {
    "version": VERSION,
    "base": "taiwan",                         # or "world"
    "page": {"size": "a4", "orientation": "portrait", "width": 210, "height": 297},
    "area": {"counties": [], "regions": [catalog.MAIN_ISLAND, "澎湖"], "insets": []},
    "view": None,                             # None fits the area; else {"center": [lon, lat], "scale": n}
    # Where the map stands on the canvas, the screen the map is first worked on before any paper is chosen:
    # None fits the area; else its centre and scale, and the canvas's size in millimetres when they were set.
    # A sheet with no view of its own shows what the canvas showed.
    "canvas": None,
    "colour": "colour",                       # or "grey", for photocopying
    "years": "western",                       # how the sources write years: 西元, or "minguo" for 民國 (geomaps.years)
    "font": "Noto Sans TC",
    "title": "臺灣各縣市人口密度",
    "subtitle": "2024 年底",
    "show": {"title": True, "subtitle": True, "northArrow": True, "scaleBar": True, "legend": True, "sources": True,
             "graticule": False, "locator": False},
    # Which corner of the map; rows stacked or side by side; in how many columns when stacked; a line of words
    # under the rows; the layers (keys of `layers`) left out of it.
    "legend": {"position": "bottom-left", "layout": "vertical", "columns": 1, "note": "", "omit": []},
    "northArrow": {"position": "top-right", "style": "classic", "size": "medium", "colour": sheet.FURNITURE_COLOUR},
    "scaleBar": {"position": "bottom-right", "style": "alternating", "size": "medium", "units": "auto", "divisions": 0,
                 "colour": sheet.FURNITURE_COLOUR},
    # A small map of all Taiwan in a corner of the sheet, with a box round what the map shows: where a map of a
    # part of it lies. Drawn only on a map of Taiwan's sheet.
    "locator": {"position": "top-left", "size": "medium"},
    # level: what the map is divided into, the counties or their townships ("county" or "town").
    # labels "template" writes `template` on each: {名稱} its name, {數值} its figure (geomaps/numbers.py).
    "counties": {"level": "county", "fill": "density", "palette": "橘紅", "grey": [5, 75], "borders": True, "labels": "name",
                 "template": "{名稱} {數值}",
                 "highlight": [], "custom": list(catalog.PALETTES["橘紅"]),       # custom: the colours of the palette "自訂"
                 "groups": [],                 # fill "groups": counties coloured by hand, [{name, colour, members}] (geomaps/groups.py)
                 "borderWidth": 0.6},                                              # points
    # What the counties (or townships) are coloured by when fill is "density": figures that come with the
    # program (population density, the aging index, the dependency ratio), or the user's own ({name: number},
    # a township by its full name, 臺北市中正區). `breaks` are used by the method "manual".
    # `format` is how its figures are written (geomaps/numbers.py); `labels` what the legend calls each class
    # in place of its figures, "" where the figures stay.
    "data": {"source": "density", "industry": "", "values": {}, "title": "", "credit": "", "method": "manual", "classes": 5,
             "breaks": list(catalog.DENSITY_BREAKS), "format": dict(numbers.PLAIN), "labels": []},
    "notes": [],                              # words and shapes put on the map: see `notes`
    # Views to go through in order in focus mode, as a lesson does: each its name, centre and scale, and the size in
    # millimetres of the frame it was taken in, so the same ground shows in a frame of another size. Never drawn.
    "stops": [],
    "contours": {"show": False, "interval": 0, "labels": True},      # interval 0 picks one for the area
    # The land shaded as lit from `light`: how strong, how stretched, and how fine (geomaps.relief).
    "relief": {"show": False, "light": "nw", "strength": "normal", "exaggeration": 2, "detail": "auto"},
    "climate": {"show": False, "element": "rain"},   # a climate map (catalog.CLIMATE) laid over the land
    "stations": {"show": False, "names": ["臺北", "臺中", "高雄", "花蓮", "臺東", "恆春", "阿里山", "澎湖"]},   # climate charts beside them
    "rivers": {"show": False, "tributaries": True, "names": list(catalog.MAIN_RIVERS)},
    "overlays": [],                           # the layers drawn over a map of Taiwan: keys of catalog.OVERLAYS
    # The map's layers, bottom to top, as the editor lists them: a section of this recipe (counties, contours,
    # relief, climate, rivers, stations; world), an overlay's key, or "file:ID" for one of `files`. A layer
    # is drawn when it is listed and not `hidden`; its section's "show" and the list of overlays follow from
    # these. A recipe from before them has its layers worked out from what it shows.
    "layers": ["counties"],
    "hidden": [],
    "files": [],                              # the user's own layers (geomaps.userdata), kept in the recipe
    # Used when base is "world". No continents means all of them.
    "world": {"continents": [], "centre": "pacific", "projection": "robinson", "fill": "continent",
              "labels": "zh", "borders": True, "highlight": [], "borderWidth": 0.4, "groups": []},
}


class RecipeError(ValueError):
    """The recipe asks for something that cannot be drawn; the message is fit to show to the user."""


def _choice(value, allowed, what: str):
    # Of the same type as well as equal: True and 1.0 are equal to 1, and would reach the drawing as no number it can use.
    if not any(type(value) is type(one) and value == one for one in allowed):
        raise RecipeError(f"{what}：不認得「{value}」")
    return value


def _colours(value, count: int, what: str) -> list:
    """`count` colours written #rrggbb, in lower case. They go into engine commands, so nothing else is let through."""
    if not isinstance(value, list) or len(value) != count or any(not isinstance(v, str) or not COLOUR.fullmatch(v) for v in value):
        raise RecipeError(f"{what}：要是 {count} 個顏色，寫成 #rrggbb")
    return [v.lower() for v in value]


def _notes(given) -> list:
    try:
        return notes.normalize(given)
    except notes.NoteError as error:
        raise RecipeError(str(error)) from error


def _figure(value) -> bool:
    """Whether a value is a number a map can be drawn from: a real one, not too large to classify."""
    return is_number(value) and abs(value) <= VALUE_MAX


def _data(data: dict, counties: list) -> dict:
    """What the counties are coloured by. `counties` are all the names there are, counties and townships: a
    figure under any other name is left out. Figures for those the map does not show now are kept, for when
    it shows them again (at the other level, too)."""
    values = data["values"]
    if not isinstance(values, dict):
        raise RecipeError("資料：格式不對")
    kept = {}
    for name, value in values.items():
        if not _figure(value):
            raise RecipeError(f"資料：「{name}」的數值不對")
        if name in counties:
            kept[name] = value
    bounds = data["breaks"]
    if (not isinstance(bounds, list) or not 1 <= len(bounds) <= classify.MAX_CLASSES - 1
            or not all(_figure(b) for b in bounds)
            or any(low >= high for low, high in zip(bounds, bounds[1:]))):
        raise RecipeError(f"分界值：要是 1 到 {classify.MAX_CLASSES - 1} 個數字，由小到大")
    method = _choice(data["method"], list(classify.METHODS), "分級方法")
    classes = data["classes"]
    if isinstance(classes, bool) or not isinstance(classes, int) or not classify.MIN_CLASSES <= classes <= classify.MAX_CLASSES:
        raise RecipeError(f"級數：要是 {classify.MIN_CLASSES} 到 {classify.MAX_CLASSES}")
    industry = data.get("industry", "")
    if industry and industry not in catalog.factories()["industries"]:
        raise RecipeError(f"產業：不認得「{industry}」")
    return {"source": _choice(data["source"], [*catalog.FIGURES, "custom"], "資料"), "industry": industry, "values": kept,
            "title": _text(data["title"], "圖例標題"), "credit": _text(data["credit"], "資料來源說明"),
            "method": method, "classes": len(bounds) + 1 if method == "manual" else classes, "breaks": bounds,
            "format": _format(data["format"]), "labels": _class_labels(data["labels"])}


def _format(fmt) -> dict:
    """How the figures are written: what is missing from an older map is as it was then."""
    if not isinstance(fmt, dict):
        raise RecipeError("數字格式：格式不對")
    fmt = {**numbers.PLAIN, **fmt}
    unit = _text(fmt["unit"], "單位")
    if len(unit) > numbers.UNIT_MAX:
        raise RecipeError(f"單位：最多 {numbers.UNIT_MAX} 個字")
    return {"decimals": _choice(fmt["decimals"], list(numbers.DECIMALS), "小數位數"), "grouping": bool(fmt["grouping"]),
            "scale": _choice(fmt["scale"], list(numbers.SCALES), "數字單位"), "unit": unit}


def _class_labels(value) -> list:
    """The legend's own words for the classes, lowest first; "" keeps a class's figures."""
    if not isinstance(value, list) or len(value) > classify.MAX_CLASSES + 1:
        raise RecipeError("圖例文字：格式不對")
    return [_text(v, "圖例文字")[:LABEL_MAX] for v in value]


def _custom(layer: dict) -> list:
    """The colours of the palette "自訂". Where another palette is in use, colours that are not right are
    replaced by the usual ones and do not stop the map from opening: they are not what it is drawn with."""
    count = len(catalog.RAMP_STEPS)
    try:
        return _colours(layer["custom"], count, "自訂色票")
    except RecipeError:
        if layer["palette"] == catalog.CUSTOM_PALETTE:
            raise
        return list(DEFAULT["counties"]["custom"])


def _names(value, allowed, what: str) -> list:
    if not isinstance(value, list) or any(not isinstance(v, str) for v in value):
        raise RecipeError(f"{what}：格式不對")
    unknown = [v for v in value if v not in allowed]
    if unknown:
        raise RecipeError(f"{what}：不認得「{'、'.join(unknown[:5])}」")
    return [v for v in allowed if v in value]            # in the catalogue's order, without repeats


def _text(value, what: str) -> str:
    if not isinstance(value, str):
        raise RecipeError(f"{what}：要是文字")
    printable = "".join(c for c in value if not 0xD800 <= ord(c) <= 0xDFFF and (c.isprintable() or c == " "))
    return printable.strip()[:TEXT_MAX]


def _number(value, low: float, high: float, what: str) -> float:
    if not is_number(value) or not low <= value <= high:
        raise RecipeError(f"{what}：要在 {low} 到 {high} 之間")
    return value


def _merged(given: dict) -> dict:
    """The defaults with the given recipe's values over them, one level into each section."""
    out = copy.deepcopy(DEFAULT)
    for key, value in given.items():
        if key not in out:
            continue
        if isinstance(out[key], dict) and not isinstance(value, dict):
            raise RecipeError(f"配方的「{key}」格式不對")
        if isinstance(out[key], dict):
            out[key].update({k: v for k, v in value.items() if k in out[key]})
        else:
            out[key] = value
    return out


def _page(page: dict) -> dict:
    size = _choice(page["size"], [*catalog.PAGES, "custom"], "紙張")
    orientation = _choice(page["orientation"], ["portrait", "landscape"], "方向")
    if size == "custom":
        width = _number(page["width"], *PAGE_MM, "紙張寬度（公釐）")
        height = _number(page["height"], *PAGE_MM, "紙張高度（公釐）")
    else:
        short, long = catalog.PAGES[size]
        width, height = (long, short) if orientation == "landscape" else (short, long)
    if width * height > PAGE_AREA_MAX:
        raise RecipeError("紙張太大：最大到 A2（420 × 594 公釐）")
    return {"size": size, "orientation": orientation, "width": width, "height": height}


def _area(area: dict, cat: catalog.Catalog) -> dict:
    counties = _names(area["counties"], cat.counties, "縣市") or list(cat.counties)
    regions = _names(area["regions"], catalog.REGIONS, "區域")
    insets = [r for r in _names(area["insets"], list(catalog.INSETS), "附圖") if r not in regions]
    if cat.extent(counties, regions) is None:
        raise RecipeError("選的縣市在勾選的區域裡沒有任何範圍，請多勾一個區域（例如臺灣本島）")
    return {"counties": counties, "regions": regions,
            "insets": [r for r in insets if cat.extent(counties, [r])]}


VIEW_LIMITS = {"taiwan": ((100, 135), (5, 35)), "world": ((-540, 540), (-90, 90))}   # longitudes, latitudes


def _view(view, base: str) -> dict | None:
    """The map's centre and scale. A world map may be dragged past the 180th meridian; its longitude wraps."""
    if view is None:
        return None
    if not isinstance(view, dict) or not isinstance(view.get("center"), list) or len(view["center"]) != 2:
        raise RecipeError("排版出圖的範圍：格式不對")
    lons, lats = VIEW_LIMITS[base]
    lon, lat = _number(view["center"][0], *lons, "經度"), _number(view["center"][1], *lats, "緯度")
    if base == "world":
        lon = (lon + 180) % 360 - 180
    return {"center": [lon, lat], "scale": round(_number(view.get("scale"), *SCALE, "比例尺"))}


CANVAS_MM = (20, 3000)
STOPS_MAX, STOP_NAME_MAX = 20, 30


def _stops(value, base: str) -> list:
    """The lesson's stops: each a view (as `_view` checks it), a name, and the size of the frame it was taken in."""
    if not isinstance(value, list) or len(value) > STOPS_MAX:
        raise RecipeError(f"專注模式導覽：格式不對，或超過 {STOPS_MAX} 站")
    out = []
    for index, stop in enumerate(value, 1):
        if not isinstance(stop, dict):
            raise RecipeError(f"專注模式導覽第 {index} 站：格式不對")
        view = _view({"center": stop.get("center"), "scale": stop.get("scale")}, base)
        name = _text(stop.get("name", ""), f"專注模式導覽第 {index} 站的名稱")[:STOP_NAME_MAX]
        out.append({"name": name, **view, "width": _number(stop.get("width"), *CANVAS_MM, "專注模式導覽的畫面寬度"),
                    "height": _number(stop.get("height"), *CANVAS_MM, "專注模式導覽的畫面高度")})
    return out


def _canvas(canvas, base: str) -> dict | None:
    if canvas is None:
        return None
    if not isinstance(canvas, dict):
        raise RecipeError("地圖畫面的範圍：格式不對")
    view = _view({"center": canvas.get("center"), "scale": canvas.get("scale")}, base)
    return {**view, "width": _number(canvas.get("width"), *CANVAS_MM, "地圖畫面的寬度"), "height": _number(canvas.get("height"), *CANVAS_MM, "地圖畫面的高度")}


def _world(world: dict, codes: list) -> dict:
    continents = _names(world["continents"], list(catalog.CONTINENTS), "洲") or list(catalog.CONTINENTS)
    return {
        "continents": continents,
        "centre": _choice(world["centre"], list(catalog.CENTRES), "世界地圖的中心"),
        "projection": _choice(world["projection"], list(catalog.PROJECTIONS), "投影"),
        "fill": _choice(world["fill"], ["continent", "plain", "none", "groups"], "國家底色"),
        "labels": _choice(world["labels"], ["zh", "en", "none"], "國名"),
        "borders": bool(world["borders"]),
        "highlight": _names(world["highlight"], codes, "塗深的國家"),
        "borderWidth": _number(world["borderWidth"], BORDER_WIDTH[0], BORDER_WIDTH[1], "國界粗細"),
        "groups": _groups(world["groups"], codes, codes, "分組上色的國家"),
    }


def _groups(value, known: list, shown: list, what: str) -> list:
    try:
        return groups.normalize(value, known, shown, what)
    except groups.GroupError as error:
        raise RecipeError(str(error)) from error


def _room(page: dict, show: dict, title: str, subtitle: str, area: dict) -> None:
    """Refuses a sheet with too little room for the map and its sources, or for the inset maps asked for."""
    frame = sheet.frame_rect(page["width"], page["height"], bool(show["title"]) and bool(title),
                             bool(show["subtitle"]) and bool(subtitle), True)       # one line of sources at the least: translate checks the lines there are
    if min(frame.w, frame.h) < FRAME_MIN:
        raise RecipeError("紙張太小，放不下地圖和資料來源；請加大紙張，或關掉標題、副標題")
    if area["insets"] and sheet.inset_side(frame, max(len(area["insets"]), 4)) < sheet.INSET_MIN:
        raise RecipeError("紙張太矮，放不下離島附圖；請把紙張加高，或拿掉附圖")


def _furniture(r: dict) -> dict:
    """The legend, the north arrow, the scale bar and the locator map."""
    arrow, bar, locator = r["northArrow"], r["scaleBar"], r["locator"]
    return {
        "legend": {"position": _choice(r["legend"]["position"], list(sheet.LEGEND_POSITIONS), "圖例位置"),
                   "layout": _choice(r["legend"]["layout"], list(sheet.LEGEND_LAYOUTS), "圖例排法"),
                   "columns": _choice(r["legend"]["columns"], list(range(1, sheet.LEGEND_COLUMNS + 1)), "圖例欄數"),
                   "note": _text(r["legend"]["note"], "圖例說明")[:NOTE_MAX],
                   "omit": _omitted(r["legend"]["omit"])},
        "northArrow": {"position": _choice(arrow["position"], list(sheet.CORNERS), "指北針位置"),
                       "style": _choice(arrow["style"], list(sheet.ARROW_STYLES), "指北針樣式"),
                       "size": _choice(arrow["size"], list(sheet.SIZES), "指北針大小"),
                       "colour": _colours([arrow["colour"]], 1, "指北針顏色")[0]},
        "scaleBar": {"position": _choice(bar["position"], list(sheet.CORNERS), "比例尺位置"),
                     "style": _choice(bar["style"], list(sheet.BAR_STYLES), "比例尺樣式"),
                     "size": _choice(bar["size"], list(sheet.SIZES), "比例尺大小"),
                     "units": _choice(bar["units"], list(sheet.BAR_UNITS), "比例尺單位"),
                     "divisions": _choice(bar["divisions"], list(sheet.BAR_DIVISIONS), "比例尺分段"),
                     "colour": _colours([bar["colour"]], 1, "比例尺顏色")[0]},
        "locator": {"position": _choice(locator["position"], list(sheet.CORNERS), "定位圖位置"),
                    "size": _choice(locator["size"], list(sheet.SIZES), "定位圖大小")},
    }


def _omitted(value) -> list:
    """The layers kept out of the legend, by their keys."""
    if not isinstance(value, list) or len(value) > 64 or any(not isinstance(v, str) or len(v) > 80 for v in value):
        raise RecipeError("圖例不列的圖層：格式不對")
    return list(dict.fromkeys(value))


def _counties(layer: dict, area: dict, known: list) -> dict:
    grey = [_number(v, 0, 100, "灰階深淺") for v in layer["grey"]] if isinstance(layer["grey"], list) else []
    if len(grey) != 2 or grey[0] >= grey[1]:
        raise RecipeError("灰階深淺：最淺要比最深小")
    level = _choice(layer["level"], list(catalog.LEVELS), "行政區層級")
    labels = _choice(layer["labels"], ["none", "name", "number", "template"], "縣市名稱")
    template = _text(layer["template"], "標籤文字")[:numbers.TEMPLATE_MAX]
    if labels == "template" and not template:
        raise RecipeError("標籤文字：還沒有寫，可以用 {名稱} 和 {數值}")
    if level == "town" and labels == "number":
        raise RecipeError("鄉鎮市區圖不能標編號，請改標名稱或不標")
    return {
        "show": bool(layer.get("show", True)),
        "level": level,
        "fill": _choice(layer["fill"], ["none", "plain", "density", "groups"], "縣市底色"),
        "palette": _choice(layer["palette"], [*catalog.PALETTES, catalog.GREY_PALETTE, catalog.CUSTOM_PALETTE], "色票"),
        "custom": _custom(layer),
        "borderWidth": _number(layer["borderWidth"], BORDER_WIDTH[0], BORDER_WIDTH[1], "縣市界線粗細"),
        "grey": grey,
        "borders": bool(layer["borders"]),
        "labels": labels,
        "template": template,
        "highlight": _names(layer["highlight"], area["counties"], "塗深的縣市"),
        "groups": _groups(layer["groups"], known, area["counties"], "分組上色的縣市"),
    }


def _rivers(layer: dict) -> dict:
    if not isinstance(layer["names"], list):
        raise RecipeError("河川名稱：格式不對")
    return {
        "show": bool(layer["show"]),
        "tributaries": bool(layer["tributaries"]),
        "names": [_text(n, "河川名稱") for n in layer["names"] if isinstance(n, str) and n.strip()][:60],
    }


SECTIONS = ["counties", "climate", "relief", "contours", "rivers", "stations"]     # a map of Taiwan's, in their old order
BASES = {"taiwan": "counties", "world": "world"}       # the layer every map of a base has: it may be hidden, not taken away


def _layers(given: dict, r: dict, base: str, files: list) -> tuple:
    """(the layers listed, bottom to top; those hidden). A recipe from before the list has it made from what it shows."""
    allowed = {*SECTIONS, "world", *catalog.OVERLAY_KEYS, *(f"file:{f['id']}" for f in files)}
    if "layers" in given:
        listed = r["layers"]
        if not isinstance(listed, list) or any(not isinstance(item, str) for item in listed):
            raise RecipeError("圖層清單：格式不對")
        unknown = [item for item in listed if item not in allowed]
        if unknown:
            raise RecipeError(f"圖層清單：不認得「{unknown[0]}」")
        layers = list(dict.fromkeys(listed))
    else:
        overlays = _names(r["overlays"], catalog.OVERLAY_KEYS, "疊加圖層")
        layers = [BASES[base], *(s for s in SECTIONS[1:] if base == "taiwan" and r[s]["show"]),
                  *(k for k in overlays if base == "taiwan"), *(f"file:{f['id']}" for f in files)]
    if BASES[base] not in layers:
        layers.insert(0, BASES[base])
    hidden = r["hidden"] if isinstance(r["hidden"], list) else []
    return layers, [item for item in layers if item in hidden]


def normalize(given: dict, cat: catalog.Catalog, world_codes: list | None = None) -> dict:
    """A complete, valid recipe from a partial or untrusted one. Raises RecipeError.

    `world_codes` are the country codes a world map may highlight; without them none are accepted.
    """
    if not isinstance(given, dict):
        raise RecipeError("配方格式不對")
    if given.get("version", VERSION) != VERSION:
        raise RecipeError(f"這份配方是第 {given.get('version')} 版，這個程式只讀第 {VERSION} 版")
    r = _merged(given)
    base = _choice(r["base"], ["taiwan", "world"], "地圖範圍")
    try:
        files = userdata.normalize(r["files"])
    except userdata.DataError as error:
        raise RecipeError(str(error)) from error
    layers, hidden = _layers(given, r, base, files)
    drawn = [item for item in layers if item not in hidden]
    for section in SECTIONS[1:]:
        r[section] = {**r[section], "show": section in drawn}
    r["overlays"] = [key for key in catalog.OVERLAY_KEYS if key in drawn]
    area, show = _area(r["area"], cat), r["show"]
    counties, rivers = {**_counties(r["counties"], area, cat.counties), "show": BASES["taiwan"] in drawn}, _rivers(r["rivers"])
    page, title, subtitle = _page(r["page"]), _text(r["title"], "標題"), _text(r["subtitle"], "副標題")
    _room(page, show, title, subtitle, area)
    return {
        "version": VERSION,
        "base": base,
        "world": _world(r["world"], world_codes or []),
        "page": page,
        "area": area,
        "view": _view(r["view"], base),
        "canvas": _canvas(r["canvas"], base),
        "colour": _choice(r["colour"], ["colour", "grey"], "色彩"),
        "years": _choice(r["years"], list(years.CHOICES), "年份寫法"),
        "font": _choice(r["font"], list(catalog.FONTS), "字型"),
        "title": title,
        "subtitle": subtitle,
        # The sources are always shown, whatever a file from before says: the data's licence asks it of every map made from it.
        "show": {**{key: bool(show[key]) for key in DEFAULT["show"]}, "sources": True},
        **_furniture(r),
        "counties": counties,
        "data": _data(r["data"], [*cat.counties, *cat.towns]),
        "notes": _notes(r["notes"]),
        "stops": _stops(r["stops"], base),
        "contours": {
            "show": bool(r["contours"]["show"]),
            "interval": _choice(r["contours"]["interval"], [0, *contours.INTERVALS], "等高距"),
            "labels": bool(r["contours"]["labels"]),
        },
        "rivers": rivers,
        "relief": {"show": bool(r["relief"]["show"]), "light": _choice(r["relief"]["light"], list(relief.LIGHTS), "光源方向"),
                   "strength": _choice(r["relief"]["strength"], list(relief.STRENGTHS), "陰影強度"),
                   "exaggeration": _choice(r["relief"]["exaggeration"], relief.EXAGGERATIONS, "垂直誇大"),
                   "detail": _choice(r["relief"]["detail"], relief.DETAILS, "精細度")},
        "climate": {"show": bool(r["climate"]["show"]), "element": _choice(r["climate"]["element"], list(catalog.CLIMATE), "氣候圖")},
        "stations": {"show": bool(r["stations"]["show"]), "names": _names(r["stations"]["names"], catalog.station_names(), "測站")},
        "overlays": _names(r["overlays"], catalog.OVERLAY_KEYS, "疊加圖層"),
        "layers": layers,
        "hidden": hidden,
        "files": files,
    }
