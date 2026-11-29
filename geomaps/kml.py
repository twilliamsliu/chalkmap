"""KML (and KMZ) and GPX as GeoJSON, read here: placemarks with their points, lines and polygons, their names and
descriptions and extended data. Google My Maps exports KML or KMZ; a GPS keeps tracks and waypoints in GPX.
Styles, ground overlays and network links are not read: the map draws the layer in its own look.
"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree
from xml.parsers import expat

TAG = re.compile(r"^\{[^}]*\}")
MOST_BYTES = 20_000_000


class KmlError(ValueError):
    pass


def local(element) -> str:
    return TAG.sub("", element.tag)


def children(element, name: str) -> list:
    return [child for child in element if local(child) == name]


def descendants(element, name: str) -> list:
    return [node for node in element.iter() if local(node) == name]


def coordinates(text: str) -> list:
    points = []
    for chunk in (text or "").split():
        parts = chunk.split(",")
        try:
            points.append([float(parts[0]), float(parts[1])])
        except (IndexError, ValueError):
            continue
    return points


def text_of(element, name: str) -> str:
    found = children(element, name)
    return (found[0].text or "").strip() if found else ""


def geometries(element) -> list:
    """The GeoJSON geometries of a KML geometry element, MultiGeometry flattened."""
    kind = local(element)
    if kind == "Point":
        points = coordinates(" ".join(n.text or "" for n in descendants(element, "coordinates")))
        return [{"type": "Point", "coordinates": points[0]}] if points else []
    if kind == "LineString":
        points = coordinates(" ".join(n.text or "" for n in descendants(element, "coordinates")))
        return [{"type": "LineString", "coordinates": points}] if len(points) >= 2 else []
    if kind == "Polygon":
        rings = []
        for boundary in [*children(element, "outerBoundaryIs"), *children(element, "innerBoundaryIs")]:
            ring = coordinates(" ".join(n.text or "" for n in descendants(boundary, "coordinates")))
            if len(ring) >= 4:
                rings.append(ring)
        return [{"type": "Polygon", "coordinates": rings}] if rings else []
    if kind == "MultiGeometry":
        return [g for child in element for g in geometries(child)]
    return []


def properties(placemark) -> dict:
    out = {}
    if text_of(placemark, "name"):
        out["名稱"] = text_of(placemark, "name")
    description = re.sub(r"<[^>]+>", " ", text_of(placemark, "description")).strip()
    if description:
        out["說明"] = re.sub(r"\s+", " ", description)
    for data in descendants(placemark, "Data"):
        value = text_of(data, "value")
        if data.get("name") and value:
            out[data.get("name")] = value
    for item in descendants(placemark, "SimpleData"):
        if item.get("name") and (item.text or "").strip():
            out[item.get("name")] = item.text.strip()
    return out


REFUSED = "這個檔案裡有文件型別宣告（DOCTYPE），為了安全不讀"


class _Declared(Exception):
    """A document type, or an entity, met while reading the prolog."""


class _Begun(Exception):
    """The first element has begun: no document type can follow it."""


def refuse_declarations(data: bytes) -> None:
    """A KML or GPX has no need of a document type: one can declare entities that expand to gigabytes when read.

    Looked for by the same reader ElementTree uses (expat), so in whatever encoding the file is written (UTF-16
    with or without a byte order mark, an encoding named in the XML declaration): a search of the bytes for
    `<!DOCTYPE` would miss one spelt in two bytes a letter. Reading stops at the first element, where a
    document type can no longer be; a file that does not read is left for the parse to say so.
    """
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise KmlError(REFUSED)

    def declared(*_) -> None:
        raise _Declared()

    def begun(*_) -> None:
        raise _Begun()
    reader = expat.ParserCreate(None, "}")             # as ElementTree makes it, so it reads the file as the parse will
    reader.StartDoctypeDeclHandler = declared
    reader.EntityDeclHandler = declared
    reader.UnparsedEntityDeclHandler = declared
    reader.NotationDeclHandler = declared
    reader.ElementDeclHandler = declared
    reader.AttlistDeclHandler = declared
    reader.ExternalEntityRefHandler = declared
    reader.StartElementHandler = begun
    try:
        reader.Parse(data, True)
    except _Declared:
        raise KmlError(REFUSED) from None
    except (_Begun, expat.ExpatError):
        return


def parse(data: bytes) -> dict:
    refuse_declarations(data)
    try:
        root = ElementTree.fromstring(data)
    except ElementTree.ParseError as error:
        raise KmlError(f"KML 讀不出來：{error}") from error
    features = []
    for placemark in descendants(root, "Placemark"):
        props = properties(placemark)
        for child in placemark:
            for geometry in geometries(child):
                features.append({"type": "Feature", "properties": dict(props), "geometry": geometry})
    return {"type": "FeatureCollection", "features": features}


def read(path: Path) -> dict:
    """A .kml, or the main .kml inside a .kmz, as a GeoJSON FeatureCollection."""
    if path.suffix.lower() == ".kmz":
        try:
            with zipfile.ZipFile(path) as archive:
                names = [n for n in archive.namelist() if n.lower().endswith(".kml")]
                if not names:
                    raise KmlError("KMZ 裡沒有 KML")
                main = "doc.kml" if "doc.kml" in names else names[0]
                if archive.getinfo(main).file_size > MOST_BYTES:
                    raise KmlError("KMZ 裡的 KML 太大")
                with archive.open(main) as member:
                    data = member.read(MOST_BYTES + 1)       # read no more than allowed, whatever the entry claims
                if len(data) > MOST_BYTES:
                    raise KmlError("KMZ 裡的 KML 太大")
                return parse(data)
        except zipfile.BadZipFile as error:
            raise KmlError("KMZ 打不開") from error
    return parse(path.read_bytes())


def read_gpx(path: Path) -> dict:
    """Waypoints as points; tracks and routes as lines."""
    data = path.read_bytes()
    refuse_declarations(data)
    try:
        root = ElementTree.fromstring(data)
    except ElementTree.ParseError as error:
        raise KmlError(f"GPX 讀不出來：{error}") from error

    def point(node) -> list | None:
        try:
            return [float(node.get("lon")), float(node.get("lat"))]
        except (TypeError, ValueError):
            return None
    features = []
    for waypoint in descendants(root, "wpt"):
        where = point(waypoint)
        if where:
            features.append({"type": "Feature", "properties": {"名稱": text_of(waypoint, "name")} if text_of(waypoint, "name") else {},
                             "geometry": {"type": "Point", "coordinates": where}})
    for kind, point_name in (("trk", "trkpt"), ("rte", "rtept")):
        for track in descendants(root, kind):
            line = [p for p in (point(n) for n in descendants(track, point_name)) if p]
            if len(line) >= 2:
                features.append({"type": "Feature", "properties": {"名稱": text_of(track, "name")} if text_of(track, "name") else {},
                                 "geometry": {"type": "LineString", "coordinates": line}})
    return {"type": "FeatureCollection", "features": features}
