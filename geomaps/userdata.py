"""The user's own layers: points, lines or areas from a file of their own (a KML or KMZ, such as Google My
Maps exports; GeoJSON; a zipped shapefile; GPX; a CSV of places with their coordinates), kept inside the map's
file so it opens on any computer.

`read` turns a file into layers, one for each kind of shape in it, as GeoJSON in longitude and latitude; the
engine reads the formats Python cannot. `normalize` checks a layer as a recipe carries it.
"""
from __future__ import annotations

import csv
import io
import json
import re
import tempfile
import zipfile
from pathlib import Path

from . import engine, kml, tm
from .checks import is_number

SHAPES = {"Point": "point", "MultiPoint": "point", "LineString": "line", "MultiLineString": "line",
          "Polygon": "area", "MultiPolygon": "area"}
SHAPE_NAMES = {"point": "點", "line": "線", "area": "面"}
MOST_LAYERS, MOST_FEATURES, MOST_POINTS, MOST_ALL_POINTS = 20, 5000, 200_000, 500_000
MOST_UNZIPPED = 200_000_000                   # bytes a zipped shapefile may unpack to
DEPTH = {"Point": 0, "MultiPoint": 1, "LineString": 1, "MultiLineString": 2, "Polygon": 2, "MultiPolygon": 3}
MOST_PROPERTIES, LONGEST_VALUE = 20, 200
READ_BY_ENGINE = {".zip"}                     # a zipped shapefile
READ_HERE = {".geojson", ".json", ".csv", ".txt", ".tsv", ".kml", ".kmz", ".gpx"}
MOST_BYTES = 20_000_000                       # a file larger than this is no class's own layer
COLOUR = re.compile(r"#[0-9a-fA-F]{6}")
DEFAULT_LOOK = {"colour": "#d6336c", "width": 1.2, "size": 6, "labels": ""}
LON_NAMES = ("經度", "lon", "lng", "long", "longitude", "x", "e", "東距", "twd97x", "x坐標", "x座標")
LAT_NAMES = ("緯度", "lat", "latitude", "y", "n", "北距", "twd97y", "y坐標", "y座標")
NAME_NAMES = ("名稱", "name", "地點", "title", "標題", "地名")


class DataError(ValueError):
    """The file cannot be read as layers, or a layer is not right; the message is fit to show to the user."""


# --- Reading a file ---------------------------------------------------------------------------------

def read(path: Path, name: str) -> list:
    """The layers a file holds: [{"name", "shape", "geojson", "fields"}], one for each kind of shape."""
    suffix = path.suffix.lower()
    if path.stat().st_size > MOST_BYTES:
        raise DataError("檔案太大：自己的圖層最大 20 MB")
    if suffix in (".kml", ".kmz", ".gpx"):
        try:
            collection = kml.read_gpx(path) if suffix == ".gpx" else kml.read(path)
        except kml.KmlError as error:
            raise DataError(str(error)) from error
    elif suffix in READ_HERE:
        text = path.read_bytes().decode("utf-8-sig", errors="replace")
        try:
            collection = json.loads(text) if suffix in (".geojson", ".json") else points_of_table(text)
        except json.JSONDecodeError as error:
            raise DataError("這個 GeoJSON 讀不出來") from error
    elif suffix in READ_BY_ENGINE:
        collection = through_engine(path)
    else:
        raise DataError("認不得這種檔案：請用 KML／KMZ（Google 我的地圖可匯出）、GeoJSON、壓縮的 SHP、GPX，或有經緯度的 CSV")
    features = [f for f in collection.get("features", []) if isinstance(f, dict) and isinstance(f.get("geometry"), dict)]
    if not features:
        raise DataError("檔案裡找不到任何點、線或面")
    by_shape: dict = {}
    for feature in features:
        shape = SHAPES.get(feature["geometry"].get("type"))
        if shape:
            by_shape.setdefault(shape, []).append(lon_lat(feature))
    if not by_shape:
        raise DataError("檔案裡的圖形都不是點、線或面")
    stem = Path(name).stem
    out = []
    for shape, found in by_shape.items():
        layer = {"name": stem if len(by_shape) == 1 else f"{stem}（{SHAPE_NAMES[shape]}）", "shape": shape,
                 "geojson": {"type": "FeatureCollection", "features": [clean(f) for f in found]}}
        layer["fields"] = fields_of(layer["geojson"])
        checked = normalize_layer({**layer, **DEFAULT_LOOK, "id": "check"})
        checked.pop("points")
        out.append(checked)
    return out


def through_engine(path: Path) -> dict:
    """A zipped shapefile as GeoJSON in longitude and latitude, by the engine, which names the layer after the
    shapefile inside."""
    try:
        with zipfile.ZipFile(path) as archive:
            shapefiles = [Path(n).stem for n in archive.namelist() if n.lower().endswith(".shp") and not n.startswith("__MACOSX")]
            if sum(info.file_size for info in archive.infolist()) > MOST_UNZIPPED:
                raise DataError("壓縮檔解開後太大")
    except zipfile.BadZipFile as error:
        raise DataError("這個壓縮檔打不開") from error
    if len(shapefiles) != 1:
        raise DataError("壓縮檔裡要剛好有一個 SHP（連同 .shx、.dbf，最好也有 .prj）")
    with tempfile.TemporaryDirectory(prefix="chalkmap-import-") as folder:
        out = Path(folder) / "layer.geojson"
        try:
            engine.run([path], engine.cmd("share.exportLayer", {"layer": shapefiles[0], "path": str(out)}))
        except engine.EngineError as error:
            raise DataError(f"這個檔案讀不出來：{error}") from error
        if not out.exists():
            raise DataError("這個檔案讀不出來")
        return json.loads(out.read_text(encoding="utf-8"))


def column(header: list, names: tuple) -> int | None:
    plain = [re.sub(r"[\s_()（）]", "", h).lower() for h in header]
    return next((i for i, h in enumerate(plain) if h in names), None)


def points_of_table(text: str) -> dict:
    """The rows of a CSV with longitude and latitude (or TWD97 TM2 metres) as points, the other columns as their properties."""
    first = text.split("\n", 1)[0]
    rows = list(csv.reader(io.StringIO(text), delimiter="\t" if "\t" in first else ","))
    if len(rows) < 2:
        raise DataError("表格是空的")
    header = [h.strip() for h in rows[0]]
    x, y = column(header, LON_NAMES), column(header, LAT_NAMES)
    if x is None or y is None:
        raise DataError("找不到經緯度欄：請有一欄叫「經度」（或 lon、x）、一欄叫「緯度」（或 lat、y）")
    features = []
    for row in rows[1:]:
        try:
            lon, lat = float(row[x]), float(row[y])
        except (IndexError, ValueError):
            continue
        if abs(lon) > 180 or abs(lat) > 90:                    # metres: TWD97 TM2, as Taiwan's agencies give them
            lon, lat = tm.to_lon_lat(lon, lat)
        properties = {h: v.strip() for h, v in zip(header, row) if h and h not in (header[x], header[y])}
        features.append({"type": "Feature", "properties": properties, "geometry": {"type": "Point", "coordinates": [lon, lat]}})
    if not features:
        raise DataError("經緯度欄裡沒有讀得出來的數字")
    return {"type": "FeatureCollection", "features": features}


def lon_lat(feature: dict) -> dict:
    """The feature in longitude and latitude: TWD97 TM2 metres, as some GeoJSON from Taiwan's agencies is, converted."""
    sample = first_point(feature["geometry"]["coordinates"])
    if sample is None or (abs(sample[0]) <= 180 and abs(sample[1]) <= 90):
        return feature

    def convert(node, depth: int):
        if depth == 0:
            return list(tm.to_lon_lat(node[0], node[1])) if isinstance(node, list) and len(node) >= 2 and all(is_number(v) for v in node[:2]) else node
        return [convert(part, depth - 1) for part in node] if isinstance(node, list) else node
    kind = feature["geometry"]["type"]
    return {**feature, "geometry": {**feature["geometry"], "coordinates": convert(feature["geometry"]["coordinates"], DEPTH.get(kind, 0))}}


def first_point(node):
    for _ in range(4):                        # a multipolygon's first position is three lists down
        if not (isinstance(node, list) and node and isinstance(node[0], list)):
            break
        node = node[0]
    return node if isinstance(node, list) and len(node) >= 2 and all(is_number(v) for v in node[:2]) else None


def plain_properties(given: dict) -> dict:
    """A few plain properties, names and texts cut short: what a label or the recipe needs, nothing else."""
    properties = {}
    for key, value in list(given.items())[:MOST_PROPERTIES]:
        if isinstance(value, str) and value.strip():
            properties[str(key)[:60]] = value.strip()[:LONGEST_VALUE]
        elif is_number(value):
            properties[str(key)[:60]] = value
    return properties


def clean(feature: dict) -> dict:
    """The feature with what a map needs: its shape, rounded to about a decimetre, and a few plain properties."""
    def rounded(node, depth: int):
        if depth == 0:
            return [round(node[0], 6), round(node[1], 6)] if isinstance(node, list) and len(node) >= 2 and all(is_number(v) for v in node[:2]) else node
        return [rounded(part, depth - 1) for part in node] if isinstance(node, list) else node
    kind = feature["geometry"]["type"]
    return {"type": "Feature", "properties": plain_properties(feature.get("properties") or {}),
            "geometry": {"type": kind, "coordinates": rounded(feature["geometry"]["coordinates"], DEPTH.get(kind, 0))}}


def fields_of(collection: dict) -> list:
    """The properties a layer's features have, the likeliest name first, to label by."""
    seen = list(dict.fromkeys(k for f in collection["features"] for k in f["properties"]))
    named = [k for k in seen if re.sub(r"\s", "", k).lower() in NAME_NAMES]
    return named + [k for k in seen if k not in named]


# --- Checking a layer as a recipe carries it --------------------------------------------------------

def positions(coordinates, depth: int) -> int:
    """How many positions a geometry's coordinates hold, checked as its type has them nested (`DEPTH`): a point is
    a pair, a line a list of pairs, a polygon a list of lists of them. Walked without recursion. Raises DataError."""
    level, count = [coordinates], 0
    for _ in range(depth):
        if any(not isinstance(node, list) or not node for node in level):
            raise DataError("自己的圖層：圖形格式不對")
        level = [part for node in level for part in node]
    for point in level:
        if not (isinstance(point, list) and len(point) >= 2 and is_number(point[0]) and is_number(point[1])
                and -540 <= point[0] <= 540 and -90 <= point[1] <= 90):
            raise DataError("自己的圖層：有座標不在經緯度範圍內，或格式不對")
        count += 1
    return count


def normalize_layer(layer: dict) -> dict:
    """One of the user's layers, checked: its id, name, shape, look and features. Raises DataError."""
    if not isinstance(layer, dict) or not isinstance(layer.get("geojson"), dict):
        raise DataError("自己的圖層：格式不對")
    shape = layer.get("shape")
    if shape not in SHAPE_NAMES:
        raise DataError("自己的圖層：不認得圖形種類")
    features = layer["geojson"].get("features")
    if not isinstance(features, list) or not features or len(features) > MOST_FEATURES:
        raise DataError(f"自己的圖層：要有 1 到 {MOST_FEATURES:,} 個圖形")
    points, kept = 0, []
    for feature in features:
        geometry = feature.get("geometry") if isinstance(feature, dict) else None
        kind = geometry.get("type") if isinstance(geometry, dict) else None
        if not isinstance(kind, str) or SHAPES.get(kind) != shape:
            raise DataError("自己的圖層：一個圖層只能有一種圖形（點、線或面）")
        points += positions(geometry.get("coordinates"), DEPTH[kind])
        if not isinstance(feature.get("properties") or {}, dict):
            raise DataError("自己的圖層：屬性格式不對")
        kept.append({"type": "Feature", "properties": plain_properties(feature.get("properties") or {}),
                     "geometry": {"type": kind, "coordinates": geometry["coordinates"]}})
    if points > MOST_POINTS:
        raise DataError(f"自己的圖層太大：最多 {MOST_POINTS:,} 個點")
    colour = layer.get("colour", DEFAULT_LOOK["colour"])
    if not isinstance(colour, str) or not COLOUR.fullmatch(colour):
        raise DataError("自己的圖層：顏色要寫成 #rrggbb")
    width, size = layer.get("width", DEFAULT_LOOK["width"]), layer.get("size", DEFAULT_LOOK["size"])
    if not (is_number(width) and 0.2 <= width <= 6) or not (is_number(size) and 2 <= size <= 20):
        raise DataError("自己的圖層：線寬或點的大小不對")
    fields = [f for f in (layer.get("fields") if isinstance(layer.get("fields"), list) else []) if isinstance(f, str)][:MOST_PROPERTIES]
    labels = layer.get("labels", "")
    if labels and labels not in fields:
        labels = ""
    identity = str(layer.get("id", ""))
    if not re.fullmatch(r"[a-z0-9]{1,12}", identity):
        raise DataError("自己的圖層：編號不對")
    name = str(layer.get("name", ""))[:60].strip() or "我的圖層"
    return {"id": identity, "name": name, "shape": shape, "colour": colour.lower(), "width": width, "size": size,
            "labels": labels, "fields": fields, "geojson": {"type": "FeatureCollection", "features": kept}, "points": points}


def normalize(given) -> list:
    """The user's layers of a recipe, checked, each id once. Raises DataError."""
    if not isinstance(given, list) or len(given) > MOST_LAYERS:
        raise DataError(f"自己的圖層：最多 {MOST_LAYERS} 個")
    out, ids, points = [], set(), 0
    for layer in given:
        checked = normalize_layer(layer)
        if checked["id"] in ids:
            raise DataError("自己的圖層：編號重複")
        ids.add(checked["id"])
        points += checked.pop("points")
        out.append(checked)
    if points > MOST_ALL_POINTS:
        raise DataError(f"自己的圖層合起來太大：最多 {MOST_ALL_POINTS:,} 個點")
    return out

