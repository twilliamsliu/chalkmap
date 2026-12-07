"""What a user hands the program to add a data set: a zip, a .tif, a .json or a folder, as downloaded.

Nothing here writes anything. A source is opened, its files listed, and the files that make up one of
the data sets the program knows (`geomaps.packs`) are picked out by what they are, not by their names:
a GeoTIFF with its world file, a shapefile whose shape type and fields are those of the rivers, or a
GeoJSON whose features are the active faults' lines (`geomaps.faults`; recognised, then refused while withheld).
Problems are told in words a user can act on, in Traditional Chinese.

A zip is read in place and its files are only ever copied to names the program chooses, so a name
inside it cannot reach outside the folder it is copied to. Lists and sizes are capped, so a damaged or
hostile archive is refused instead of filling the disk.
"""
from __future__ import annotations

import json
import os
import struct
import time
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import BinaryIO, Callable

from . import faults

# The names a part's downloaded files take in the staging folder (geomaps.packs reads them by these).
SOURCE_TIF, SOURCE_TFW, SOURCE_JSON = "source.tif", "source.tfw", "source.json"
MAX_MEMBERS = 2000                             # files in one zip or folder: the agencies' downloads have about ten
MAX_DEPTH = 4                                  # folders inside folders looked into
ELEVATION_EXTENSIONS = (".tif", ".tiff")
GEOJSON_EXTENSIONS = (".json", ".geojson")
GEOJSON_LIMIT = 20 << 20                       # bytes a layer file may be: the agency's fault layer is about 0.4 MB
GEOJSON_READ = 10                              # .json files in one source read to tell what they are; the rest are left alone
NOT_FAULTS = "{}不是活動斷層的圖層檔。要的是經濟部地質調查及礦業管理中心「臺灣活動斷層 GIS 查詢系統」的 fault_4326_v2.json。"
SHAPEFILE_NEEDS = (".shp", ".shx", ".dbf", ".prj")
SHAPEFILE_EXTENSIONS = (*SHAPEFILE_NEEDS, ".cpg")
TILE_EXTENSIONS = (".grd", ".hdr")             # the ministry's elevation sheets, one per map sheet
SHAPE_FILE_CODE, SHAPE_VERSION = 9994, 1000
SHAPE_POLYLINE, SHAPE_POLYGON = 3, 5
SHP_HEADER, DBF_HEADER = 100, 32
DBF_FIELD, DBF_END = 32, 0x0D
MAX_DBF_FIELDS = 255
IGNORED_NAMES = ("__MACOSX", ".DS_Store")


class IntakeError(Exception):
    """What the user gave cannot be used; the message says why, for the user."""


@dataclass(frozen=True)
class Member:
    """One file inside what was given."""
    name: str                                  # where it is inside the source, for messages
    size: int
    date: tuple | None                         # (year, month) the file carries, if any
    open: Callable[[], BinaryIO]

    @property
    def stem(self) -> str:
        return PurePosixPath(self.name).with_suffix("").as_posix().casefold()

    @property
    def suffix(self) -> str:
        return PurePosixPath(self.name).suffix.casefold()


@dataclass(frozen=True)
class Shapefile:
    """What a shapefile's headers say: enough to tell which data set it is."""
    shape_type: int
    bounds: tuple                              # (west, south, east, north) in the file's own coordinates
    fields: tuple                              # names of the attribute columns
    records: int
    length: int = 0                            # bytes the .shp says it has
    columns: tuple = ()                        # (name, type, width) of each column, in order
    header_length: int = 0                     # bytes of the .dbf before its first record
    record_length: int = 0


@dataclass(frozen=True)
class Found:
    """The files of one data set, picked out of a source. `files` maps the program's name for each to its member."""
    kind: str                                  # "elevation", "channels", "tributaries" or "faults"
    files: dict
    key: Member                                # the file whose checksum says which edition this is
    shapefile: Shapefile | None = None


@dataclass
class Source:
    """A zip, a folder or a .tif, opened. Use as a context manager: a zip stays open while it is read."""
    path: Path
    members: list = field(default_factory=list)
    _archive: zipfile.ZipFile | None = None

    @property
    def label(self) -> str:
        return self.path.name

    def __enter__(self) -> "Source":
        return self

    def __exit__(self, *_) -> None:
        if self._archive:
            self._archive.close()


def _ignored(parts: tuple) -> bool:
    return any(part in IGNORED_NAMES or part.startswith("._") for part in parts)


def _zip_members(path: Path) -> tuple:
    try:
        archive = zipfile.ZipFile(path)
        infos = archive.infolist()
    except (zipfile.BadZipFile, OSError, EOFError) as error:
        raise IntakeError(f"「{path.name}」打不開，可能是下載不完整，請重新下載。") from error
    if len(infos) > MAX_MEMBERS:
        archive.close()
        raise IntakeError(f"「{path.name}」裡面的檔案太多（{len(infos)} 個），不是機關提供的那種壓縮檔。")
    members = []
    for info in infos:
        parts = PurePosixPath(info.filename.replace("\\", "/")).parts
        if info.is_dir() or not parts or _ignored(parts):
            continue
        if info.flag_bits & 0x1:
            archive.close()
            raise IntakeError(f"「{path.name}」有密碼保護，程式打不開。請用機關網站上原本的檔案。")
        members.append(Member("/".join(parts), info.file_size, info.date_time[:2],
                              lambda info=info: archive.open(info)))
    return members, archive


def _unreadable(error: OSError) -> None:
    raise IntakeError(f"「{Path(error.filename or '').name}」這個資料夾沒有權限讀取。") from error


def _folder_members(root: Path) -> list:
    members = []
    for folder, folders, files in os.walk(root, onerror=_unreadable):
        depth = len(Path(folder).relative_to(root).parts)
        folders[:] = [] if depth >= MAX_DEPTH else sorted(f for f in folders if not _ignored((f,)))
        for name in sorted(files):
            if _ignored((name,)):
                continue
            file = Path(folder) / name
            if file.is_symlink() or not file.is_file():         # a link could lead anywhere: only the download's own files
                continue
            if len(members) >= MAX_MEMBERS:
                raise IntakeError(f"「{root.name}」裡面的檔案太多，請只拖進下載後解開的那個資料夾。")
            members.append(_file_member(file, file.relative_to(root).as_posix()))
    return members


def _file_member(file: Path, name: str) -> Member:
    stat = file.stat()
    when = _month_of(stat.st_mtime)
    return Member(name, stat.st_size, when, lambda file=file: open(file, "rb"))


def _month_of(timestamp: float) -> tuple:
    moment = time.localtime(timestamp)
    return (moment.tm_year, moment.tm_mon)


def _tif_members(path: Path) -> list:
    """A .tif given by itself: the world file beside it, of the same name, goes with it."""
    members = [_file_member(path, path.name)]
    for sibling in sorted(path.parent.iterdir()):
        if sibling.stem.casefold() == path.stem.casefold() and sibling.suffix.casefold() == ".tfw" and sibling.is_file():
            members.append(_file_member(sibling, sibling.name))
    return members


def open_source(path: Path) -> Source:
    """Lists what was given. Raises IntakeError when it is not something a data set can come in."""
    try:
        return _open_source(path)
    except PermissionError as error:
        raise IntakeError(f"「{path.name}」沒有權限讀取。") from error
    except OSError as error:
        raise IntakeError(f"讀不到「{path.name}」：{error.strerror or error}") from error


# A data set's page on data.gov.tw may offer only a CSV listing its files and their addresses (the elevation model's
# does): what a user downloads first. Said for what it is, and what to do with it.
ADDRESS_LIST_COLUMNS = ("圖資名稱", "連結網址")
ADDRESS_LIST_PEEK = 4096                        # bytes read to tell: the header row is all it takes
ADDRESS_LIST = ("「{name}」是政府資料開放平臺上的下載清單，不是圖資本身。用 Excel 或記事本打開它，"
                "複製「不分幅」那一列的「連結網址」，貼到瀏覽器的網址列下載 zip，再把那個 zip 安裝進來。")


def _is_address_list(path: Path) -> bool:
    try:
        with open(path, "rb") as f:
            head = f.read(ADDRESS_LIST_PEEK)
    except OSError:
        return False
    for encoding in ("utf-8-sig", "cp950"):    # as the platform serves it, or saved again by Excel on a Windows in Taiwan
        lines = head.decode(encoding, errors="replace").splitlines()
        if lines and all(column in lines[0] for column in ADDRESS_LIST_COLUMNS):
            return True
    return False


def _open_source(path: Path) -> Source:
    if not path.exists():
        raise IntakeError(f"找不到「{path.name}」，可能已經被移走或刪除。")
    if path.is_dir():
        return Source(path, _folder_members(path))
    suffix = path.suffix.casefold()
    if suffix == ".zip":
        members, archive = _zip_members(path)
        return Source(path, members, archive)
    if suffix in ELEVATION_EXTENSIONS:
        return Source(path, _tif_members(path))
    if suffix in GEOJSON_EXTENSIONS:
        return Source(path, [_file_member(path, path.name)])
    if suffix == ".csv" and _is_address_list(path):
        raise IntakeError(ADDRESS_LIST.format(name=path.name))
    if suffix in SHAPEFILE_EXTENSIONS:
        raise IntakeError(f"「{path.name}」是一組檔案中的一個。請把下載的 zip，或解壓縮後的整個資料夾拖進來。")
    raise IntakeError(f"「{path.name}」不是能安裝的圖資。可以安裝的是機關網站下載的 zip、.tif、.json，或解壓縮後的資料夾。")


def read_shapefile_header(shp: bytes, dbf: bytes) -> Shapefile:
    """The headers of a shapefile: `shp` is the first 100 bytes of the .shp, `dbf` the start of the .dbf
    (its field list). Raises IntakeError when either is not what a shapefile has."""
    if len(shp) < SHP_HEADER or struct.unpack(">i", shp[:4])[0] != SHAPE_FILE_CODE:
        raise IntakeError("not a shapefile")
    version, shape_type = struct.unpack("<ii", shp[28:36])
    if version != SHAPE_VERSION:
        raise IntakeError("not a shapefile")
    bounds = struct.unpack("<4d", shp[36:68])
    length = 2 * struct.unpack(">i", shp[24:28])[0]
    if len(dbf) < DBF_HEADER + 1:
        raise IntakeError("the attribute table is too short")
    records, header_length, record_length = struct.unpack("<IHH", dbf[4:12])
    columns, at = [], DBF_HEADER
    while at + DBF_FIELD <= min(len(dbf), header_length) and dbf[at] != DBF_END and len(columns) < MAX_DBF_FIELDS:
        name = dbf[at:at + 11].split(b"\0", 1)[0].decode("ascii", "replace")
        columns.append((name, chr(dbf[at + 11]), dbf[at + 16]))
        at += DBF_FIELD
    return Shapefile(shape_type, bounds, tuple(c[0] for c in columns), records, length, tuple(columns), header_length, record_length)


def _head(member: Member, size: int) -> bytes:
    with member.open() as f:
        return f.read(size)


def _groups(members: list) -> dict:
    """Files by name without extension (the parts of a shapefile share one), then by extension."""
    groups: dict = {}
    for member in members:
        groups.setdefault(member.stem, {})[member.suffix] = member
    return groups


def _elevation(groups: dict, label: str, incomplete: list) -> list:
    found = []
    for stem, files in groups.items():
        tif = next((files[s] for s in ELEVATION_EXTENSIONS if s in files), None)
        if tif is None:
            continue
        if ".tfw" not in files:
            incomplete.append(f"「{label}」裡的 {PurePosixPath(tif.name).name} 少了同名的 .tfw 檔（記錄位置用的），"
                              "請把整個 zip 或資料夾拖進來。")
            continue
        found.append(Found("elevation", {SOURCE_TIF: tif, SOURCE_TFW: files[".tfw"]}, tif))
    if len(found) > 1:
        raise IntakeError(f"「{label}」裡有 {len(found)} 個高程檔。請下載「不分幅」的全臺檔案，一次只安裝一個。")
    return found


def _river_kind(header: Shapefile) -> str | None:
    if header.shape_type == SHAPE_POLYGON and "RIVER_NAME" in header.fields:
        return "channels"
    if header.shape_type == SHAPE_POLYLINE and "NAME" in header.fields:
        return "tributaries"
    return None


def _shapefiles(groups: dict, label: str, incomplete: list) -> list:
    """The rivers among the shapefiles. One that cannot be told (a part missing) is noted in `incomplete`;
    one that can and is not the rivers is someone else's, and left alone."""
    found = []
    for stem, files in groups.items():
        if not any(s in files for s in (".shp", ".dbf")):
            continue
        name = PurePosixPath(stem).name
        missing = [s for s in SHAPEFILE_NEEDS if s not in files]
        if ".shp" not in files or ".dbf" not in files:
            incomplete.append(f"「{label}」裡的 {name} 少了 {'、'.join(missing)} 檔。"
                              "這組檔案要一起才能用，請重新下載或把整個資料夾拖進來。")
            continue
        try:
            header = read_shapefile_header(_head(files[".shp"], SHP_HEADER),
                                           _head(files[".dbf"], DBF_HEADER + DBF_FIELD * MAX_DBF_FIELDS + 1))
        except (IntakeError, OSError, zipfile.BadZipFile, zlib.error, NotImplementedError, struct.error, EOFError):
            incomplete.append(f"「{label}」裡的 {name} 讀不出來，可能是檔案損壞，請重新下載。")
            continue
        kind = _river_kind(header)
        if kind is None:
            continue
        if missing:
            raise IntakeError(f"「{label}」裡的 {name} 少了 {'、'.join(missing)} 檔。"
                              "這組檔案要一起才能用，請重新下載或把整個資料夾拖進來。")
        if header.length != files[".shp"].size:
            raise IntakeError(f"「{label}」裡的 {name}.shp 不完整（檔案大小和它記載的不同），請重新下載。")
        ext = {".shp": "shp", ".shx": "shx", ".dbf": "dbf", ".prj": "prj", ".cpg": "cpg"}
        found.append(Found(kind, {ext[s]: m for s, m in files.items() if s in ext}, files[".shp"], header))
    return found


def _read_json(member: Member) -> object:
    """A GeoJSON file's content. Raises IntakeError when it is too large, ValueError when it is not JSON."""
    if member.size > GEOJSON_LIMIT:
        raise IntakeError("too large")
    with member.open() as f:
        data = f.read(GEOJSON_LIMIT + 1)
    if len(data) > GEOJSON_LIMIT:
        raise IntakeError("too large")
    return json.loads(data.decode("utf-8-sig"))


def _geojson(members: list, label: str, incomplete: list) -> list:
    """The fault layer among the GeoJSON files. One that is not it is noted in `incomplete`: said only when
    nothing else in the source is a data set the program knows."""
    found = []
    for member in [m for m in members if m.suffix in GEOJSON_EXTENSIONS][:GEOJSON_READ]:
        name = PurePosixPath(member.name).name
        where = f"「{label}」" if name == label else f"「{label}」裡的 {name} "
        try:
            layer = _read_json(member)
        except IntakeError:
            incomplete.append(f"{where}太大了，{NOT_FAULTS.format('')}")
            continue
        except (ValueError, UnicodeDecodeError, RecursionError, OSError, zipfile.BadZipFile, zlib.error, NotImplementedError, EOFError):
            incomplete.append(f"{where}讀不出來，可能是下載不完整或檔案損壞，請重新取得。")
            continue
        if faults.is_fault_layer(layer):
            found.append(Found("faults", {SOURCE_JSON: member}, member))
        else:
            incomplete.append(NOT_FAULTS.format(where))
    return found


def recognise(source: Source) -> list:
    """The data sets in a source, each once. Raises IntakeError when there is none, or one is incomplete."""
    groups = _groups(source.members)
    incomplete: list = []
    found = [*_elevation(groups, source.label, incomplete), *_shapefiles(groups, source.label, incomplete),
             *_geojson(source.members, source.label, incomplete)]
    kinds = [f.kind for f in found]
    for kind in set(kinds):
        if kinds.count(kind) > 1:
            raise IntakeError(f"「{source.label}」裡有兩份以上同一種資料，請一次只安裝一份。")
    if found:
        return found
    if incomplete:
        raise IntakeError(incomplete[0])
    if any(member.suffix in TILE_EXTENSIONS for member in source.members):
        raise IntakeError(f"「{source.label}」是分幅的高程檔（.grd）。請改下載「不分幅」的全臺 GeoTIFF 那一個 zip。")
    raise IntakeError(f"認不出「{source.label}」是哪一份圖資。程式能安裝的是地形（數值地形模型）、河川（河道、支流）和活動斷層，"
                      "請看「圖資管理」裡寫的資料集名稱。")
