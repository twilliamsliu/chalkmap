"""Small stand-ins for the agencies' downloads, for the tests of `geomaps.intake` and `geomaps.packs`.

The real files are hundreds of megabytes; these have the same layout and only a few bytes of content.
The elevation model covers a small box that the tests give `packs.MAIN_ISLAND` in place of the island.
The fault layer has three traces of two faults, as the agency's file has them (with its odd spacing in a name).
"""
from __future__ import annotations

import json
import struct
import zipfile
from pathlib import Path

from tests.test_elevation import float_tiff

TM2_PRJ = ('PROJCS["TWD97_TM2_zone_121",GEOGCS["GCS_TWD97",DATUM["D_TWD_1997",SPHEROID["GRS_1980",6378137,298.257222101]],'
           'PRIMEM["Greenwich",0],UNIT["Degree",0.017453292519943295]],PROJECTION["Transverse_Mercator"],'
           'PARAMETER["False_Easting",250000],PARAMETER["Central_Meridian",121],PARAMETER["Scale_Factor",0.9999],UNIT["Meter",1]]')
LONLAT_PRJ = 'GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",SPHEROID["WGS_1984",6378137,298.257223563]],PRIMEM["Greenwich",0]]'
RIVER_BOUNDS = (153837.4, 2422957.3, 351450.0, 2798615.1)
SMALL_ISLAND = (250000.0, 2699940.0, 250060.0, 2700000.0)      # what the elevation stand-in covers: 3 x 3 cells of 20 m
POLYGON, POLYLINE = 5, 3


def shp_header(shape_type: int, bounds: tuple = RIVER_BOUNDS, code: int = 9994) -> bytes:
    return (struct.pack(">i", code) + b"\0" * 20 + struct.pack(">i", 50) + struct.pack("<ii", 1000, shape_type)
            + struct.pack("<4d", *bounds) + b"\0" * 32)


def dbf(fields: list, rows: list) -> bytes:
    """A dBASE table of character fields: `fields` is [(name, width)], `rows` lists of str."""
    record_length = 1 + sum(width for _, width in fields)
    header_length = 32 + 32 * len(fields) + 1
    head = struct.pack("<BBBBIHH", 3, 124, 1, 1, len(rows), header_length, record_length) + b"\0" * 20
    columns = b"".join(name.encode().ljust(11, b"\0") + b"C" + b"\0" * 4 + bytes([width]) + b"\0" * 15 for name, width in fields)
    body = b"".join(b" " + b"".join(value.encode("utf-8").ljust(width, b" ")[:width] for value, (_, width) in zip(row, fields))
                    for row in rows)
    return head + columns + b"\x0d" + body + b"\x1a"


def shapefile(folder: Path, stem: str, kind: str, prj: str = TM2_PRJ, cpg: str | None = "UTF-8", skip: tuple = (),
              bounds: tuple = RIVER_BOUNDS, names: tuple = ("淡水河", "基隆河"), encoding: str = "utf-8") -> Path:
    """The files of a river shapefile, as the agency's zip unpacks: `kind` is "channels" or "tributaries"."""
    folder.mkdir(parents=True, exist_ok=True)
    shape_type, fields = (POLYGON, [("RIVER_NAME", 44), ("RIVER_CODE", 13)]) if kind == "channels" else (POLYLINE, [("NAME", 35), ("FROM", 20)])
    table = dbf(fields, [[name, "1"] for name in names])
    if encoding != "utf-8":
        table = table.replace("淡水河".encode("utf-8").ljust(9, b" "), "淡水河".encode(encoding).ljust(9, b" "))
    contents = {".shp": shp_header(shape_type, bounds), ".shx": shp_header(shape_type, bounds), ".dbf": table,
                ".prj": prj.encode(), **({".cpg": cpg.encode()} if cpg is not None else {})}
    for ext, data in contents.items():
        if ext not in skip:
            (folder / f"{stem}{ext}").write_bytes(data)
    return folder


def zipped(folder: Path, target: Path, inside: str = "") -> Path:
    """`folder`'s files in a zip, under `inside/` as the agencies' river zips have them."""
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        if inside:
            archive.writestr(f"{inside}/", "")
        for file in sorted(folder.iterdir()):
            archive.write(file, f"{inside}/{file.name}" if inside else file.name)
    return target


def elevation_tif(path: Path, rows: list | None = None, **layout) -> Path:
    """A 3 x 3 float elevation model whose world file puts it on SMALL_ISLAND."""
    path.parent.mkdir(parents=True, exist_ok=True)
    float_tiff(path, rows or [[10.4, 20.0, 30.0], [5.0, 6.0, 7.0], [1.0, 2.0, 3.0]], **layout)
    return path


def encrypted(zip_path: Path) -> Path:
    """The same zip marked as having a password, as the central directory says it."""
    data = bytearray(zip_path.read_bytes())
    at = data.find(b"PK\x01\x02")
    while at != -1:
        data[at + 8] |= 0x1
        at = data.find(b"PK\x01\x02", at + 4)
    zip_path.write_bytes(bytes(data))
    return zip_path


FAULT_FEATURES = [
    {"type": "Feature", "properties": {"FAULT_TYPE": "第一類", "Fault_No_3": "1", "FAULT_NAME": "車籠埔斷層", "PatternTyp": "第一類觀察"},
     "geometry": {"type": "MultiLineString", "coordinates": [[[120.7012345678, 24.1], [120.71, 24.2, 0.0]]]}},
    {"type": "Feature", "properties": {"FAULT_TYPE": "第一類", "Fault_No_3": "1", "FAULT_NAME": "車籠埔斷層", "PatternTyp": "第一類推測或隱伏"},
     "geometry": {"type": "LineString", "coordinates": [[120.72, 24.3], [120.73, 24.4]]}},
    {"type": "Feature", "properties": {"FAULT_TYPE": "第二類", "Fault_No_3": "2", "FAULT_NAME": "大茅埔- 雙冬斷層", "PatternTyp": "第二類觀察"},
     "geometry": {"type": "MultiLineString", "coordinates": [[[120.8, 24.1], [120.81, 24.15]], [[120.82, 24.2], [120.83, 24.25]]]}},
]


def fault_layer(path: Path, features: list | None = None, **extra) -> Path:
    """A stand-in for the agency's fault_4326_v2.json."""
    path.parent.mkdir(parents=True, exist_ok=True)
    collection = {"type": "FeatureCollection", "name": "fault_4326_v2",
                  "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"}},
                  "features": FAULT_FEATURES if features is None else features, **extra}
    path.write_text(json.dumps(collection, ensure_ascii=False), encoding="utf-8")
    return path
