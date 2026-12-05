"""The data sets beyond the core: the elevation model, which a user adds, the rivers, which come with the
program, and the active faults, which this version does not offer.

The program does not download anything. A user downloads the elevation model from the agency (the
data set's name and number are below, and shown in the program) and gives the program the zip, the .tif
or the unpacked folder. It is read (`geomaps.intake`), checked, converted where needed, and kept in the
packs folder, one folder for each part, with a manifest saying what it came from.

The active faults are withheld (`WITHHELD_PACKS`): their layer file is only what the agency's web map reads
(there is no download), and no licence clearly covers passing it on. The code that reads it stays, for the
day the agency publishes the lines; until then a map that asks for them is drawn without them and says so,
and a file of them is not taken.

The rivers are put in the same way when the application is built, into a folder of its own inside it
(`carried`), and read like an added pack: installed already, as it were. The user may still remove them
(a mark in the user's folder sets the carried copy aside; the application itself is never written to),
add them again or a newer edition (the user's copy is read before the carried one), and go back to the
carried copy. Without a carried folder (in development) they are added like the elevation model.

Adding is all or nothing: the files are put together in a staging folder beside the real one and take
its place only when every check has passed, so a run that is called off, fails or is cut short by the
computer stopping leaves what was there before. `tidy` clears what such a run left behind.

A pack is what a layer needs: the contours need the elevation model, the rivers need both their parts,
the fault overlays the faults.
"""
from __future__ import annotations

import codecs
import contextlib
import errno
try:                                           # the lock on the packs folder: fcntl on macOS and Linux, msvcrt on Windows
    import fcntl
except ImportError:                            # pragma: no cover - Windows
    fcntl = None
    import msvcrt
import hashlib
import json
import math
import os
import shutil
import struct
import tempfile
import threading
import time
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import elevation, faults, intake, paths
from .elevation import sha256_of                # noqa: F401  also this module's: the manifests' checksums
from .intake import IntakeError

FORMAT = 1                                     # of the manifest; another number is not read
MANIFEST = "manifest.json"
STAGING, OLD = ".staging-", ".old-"
COPY_BLOCK = 8 << 20
MARGIN_BYTES = 100 << 20                       # left free on the disk beyond what adding needs
MAIN_ISLAND = (153_000.0, 2_422_000.0, 352_000.0, 2_799_000.0)     # TWD97 TM2 metres: west, south, east, north
TM2_AROUND_TAIWAN = (-200_000.0, 2_000_000.0, 700_000.0, 3_200_000.0)
ELEVATION_COVERS = 0.95                        # of the main island, or contours would stop at a county's edge
RIVERS_COVER = 0.5
PIXEL_RANGE = (5.0, 100.0)                     # metres a cell of an elevation model may be
DBF_READ_BYTES = 64 << 20                      # of a table's records read to see that its names are UTF-8
UTF8_NAMES = ("utf-8", "utf8")
SMALL_FILES = {intake.SOURCE_TFW, "prj", "cpg"}     # a few lines of text: a large one is not the agency's
SMALL_LIMIT = 1 << 20
EARLIEST_YEAR = 1995                           # a file dated before this has no real date (a zip's empty date is 1980)
LOCK = ".lock"
GB = 1 << 30


class Busy(IntakeError):
    """Another copy of the program is adding or removing data in the same folder."""


@dataclass(frozen=True)
class Part:
    id: str                                    # also the name of its folder
    kind: str                                  # what `intake` calls it
    title: str                                 # what a user calls it
    dataset: str                               # the agency's name for the data set
    number: str                                # its number on data.gov.tw; "" for one that is not there
    agency: str
    download: str                              # which of the data set's files to download
    files: tuple                               # its files in its folder, from `intake`'s names; the first is read
    limit: int                                 # bytes its largest file may be
    known: dict                                # checksum of the downloaded file that says the edition -> the edition
    note: str = ""                             # said with where to get it, when there is more to say
    # The file's own address, for a data set whose page offers only a list of addresses (a CSV): shown to be copied,
    # never as a link, with the edition it is. When the agency moves it, the guide to finding it (pack-guide.js) is left.
    direct: str = ""
    direct_edition: str = ""


@dataclass(frozen=True)
class Pack:
    id: str
    name: str
    used_for: str
    parts: tuple
    source: str                                # the source line, before the edition
    default_edition: str                       # printed when nothing is added (a test, or a map not drawn)


def _files(at: tuple, extensions: tuple) -> tuple:
    """A part's files: the one the program reads (geomaps.paths says which), and those beside it."""
    stem = Path(at[1]).stem
    return tuple(f"{stem}.{ext}" for ext in extensions)


SHAPEFILE = ("shp", "shx", "dbf", "prj", "cpg")
PARTS = {p.id: p for p in (
    Part(paths.ELEVATION_AT[0], "elevation", "數值地形模型", "全臺灣20公尺網格數值地形模型DTM資料", "178729", "內政部地政司",
         "「不分幅」全臺的 GeoTIFF（zip，約 250 MB）", _files(paths.ELEVATION_AT, ("tif", "tfw")), 2 * GB,
         {"f05912e2233b40497c1b9d7f469893f668823f72005a949e9634ce69303d0e3f": "2026 年版"},
         direct="https://www.tgos.tw/MDE/VirtualDir_TC/Product/915aa7e9-d952-4cec-8bf3-aca264254e9b/不分幅_全台20MDEM(2026).zip",
         direct_edition="2026 年版"),
    Part(paths.CHANNELS_AT[0], "channels", "河道", "河川河道", "25781", "經濟部水利署", "SHP 格式（zip，約 20 MB）",
         _files(paths.CHANNELS_AT, SHAPEFILE), 512 << 20,
         {"15b0393ec4d565b53de68538ec2a7842cb187bab856129f015902c3120e9497d": "2020 年 10 月檔"}),
    Part(paths.TRIBUTARIES_AT[0], "tributaries", "支流", "河川支流", "25780", "經濟部水利署", "SHP 格式（zip，約 20 MB）",
         _files(paths.TRIBUTARIES_AT, SHAPEFILE), 512 << 20,
         {"67f1f329a330516ad5cda4d1d895516927dbcf5c3b41efec8a1d30e0032fb743": "2020 年 10 月檔"}),
    Part(paths.FAULTS_AT[0], "faults", "活動斷層", "臺灣活動斷層 GIS 查詢系統", "", "經濟部地質調查及礦業管理中心",
         "活動斷層的圖層檔 fault_4326_v2.json（約 0.4 MB，直接拖進來或放在 zip 裡都可以）", (paths.FAULTS_AT[1],), intake.GEOJSON_LIMIT,
         {"96cb0c03186b6cd7c6d874181f6436671e2c5b52d9ed12490a9ff0b9cbb4a86a": "2021 年版"},
         "這份資料的授權沒有明確開放再散布，所以程式不內附，要自己取得後加裝。"),
)}
PART_OF_KIND = {p.kind: p for p in PARTS.values()}
PACKS = {p.id: p for p in (
    Pack("elevation", "地形", "等高線", ("elevation",), "高程：內政部地政司 20 公尺網格數值地形模型", "2026 年版"),
    Pack("rivers", "河川", "河川與河名", ("river-channels", "river-tributaries"), "河川：經濟部水利署", "2020 年 10 月檔"),
    Pack("faults", "活動斷層", "活動斷層圖層", ("faults",), "活動斷層：經濟部地質調查及礦業管理中心 臺灣活動斷層 GIS 查詢系統", "2021 年版"),
)}
LAYER_PACKS = (("contours", "elevation"), ("relief", "elevation"), ("rivers", "rivers"))      # a recipe's section -> the pack it needs
OVERLAY_PACKS = (("fault", "faults"),)         # an overlay (catalog.OVERLAYS, with those it brings along) -> the pack it needs
PACK_OF_PART = {part_id: pack.id for pack in PACKS.values() for part_id in pack.parts}
# The packs the application comes with. The Water Resources Agency answered on 27 November 2026 (case
# 11511017) that its river data sets are under the open licence, whatever their description said.
CARRIED_PACKS = ("rivers",)
# The packs this version does not offer: never drawn, never added, not shown where data is added (module docstring).
WITHHELD_PACKS = ("faults",)

_verified: dict = {}                           # (part, what its files look like on disk) -> whether their checksums match
_verified_lock = threading.Lock()


# --- What is there -------------------------------------------------------------------------------

def manifest_of(folder: Path, part_id: str) -> dict | None:
    """The part's manifest, or None when it is not added or the manifest cannot be read."""
    try:
        manifest = json.loads((folder / part_id / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    ok = isinstance(manifest, dict) and manifest.get("format") == FORMAT and manifest.get("part") == part_id \
        and isinstance(manifest.get("files"), dict) and isinstance(manifest.get("source"), dict)
    return manifest if ok else None


def _looks(folder: Path, part_id: str, manifest: dict) -> tuple | None:
    """(name, size, time) of each file the manifest lists, or None when one is gone or another size."""
    looks = []
    for name, entry in sorted(manifest["files"].items()):
        try:
            stat = (folder / part_id / name).stat()
        except OSError:
            return None
        if not isinstance(entry, dict) or stat.st_size != entry.get("size"):
            return None
        looks.append((name, stat.st_size, stat.st_mtime_ns))
    return tuple(looks)


def is_carried(pack_id: str, carried: Path | None) -> bool:
    """Whether the application comes with the pack: it is one it carries, and there is a carried folder."""
    return carried is not None and pack_id in CARRIED_PACKS


SET_ASIDE = ".set-aside-{pack}"                # in the user's folder: the carried copy of that pack is not used


def is_set_aside(folder: Path, pack_id: str) -> bool:
    return (folder / SET_ASIDE.format(pack=pack_id)).exists()


def shelf_of(folder: Path, part_id: str, carried: Path | None = None) -> Path:
    """The folder a part is read from: the user's when the user added it; else the application's own for a part it
    carries, unless the user set that aside; else the user's (where it is missing)."""
    pack_id = PACK_OF_PART[part_id]
    if (folder / part_id).exists() or not is_carried(pack_id, carried) or is_set_aside(folder, pack_id):
        return folder
    return carried


def part_status(folder: Path, part_id: str, carried: Path | None = None) -> dict:
    """{"id", "state": "missing" | "ok" | "broken", "carried", "edition", "verified", "added", "problem"} of one part."""
    part = PARTS[part_id]
    shelf = shelf_of(folder, part_id, carried)
    from_carried = carried is not None and shelf == carried
    folder = shelf
    here = folder / part_id
    base = {"id": part_id, "title": part.title, "dataset": part.dataset, "number": part.number, "agency": part.agency,
            "download": part.download, "note": part.note, "carried": from_carried,
            "direct": part.direct, "directEdition": part.direct_edition}
    if not here.exists():
        return {**base, "state": "missing"}
    manifest = manifest_of(folder, part_id)
    if manifest is None:
        return {**base, "state": "broken", "problem": "加裝紀錄讀不出來"}
    if not set(part.files) <= set(manifest["files"]):
        return {**base, "state": "broken", "problem": "加裝紀錄不完整"}
    looks = _looks(folder, part_id, manifest)
    if looks is None:
        return {**base, "state": "broken", "problem": "有檔案不見了或被改過"}
    with _verified_lock:
        checked = _verified.get((part_id, looks))
    if checked is False:
        return {**base, "state": "broken", "problem": "檔案內容和加裝時不一樣"}
    return {**base, "state": "ok", "edition": manifest.get("edition", ""), "verified": manifest.get("verified") is True,
            "added": manifest.get("added", "")}


def verify(folder: Path, part_id: str) -> bool:
    """Reads every file of an added part and compares its checksum with the manifest's. Remembered until
    the files change, so `part_status` can say a part is broken without reading it again."""
    manifest = manifest_of(folder, part_id)
    looks = manifest and _looks(folder, part_id, manifest)
    if not looks:
        return False
    try:
        ok = all(sha256_of(folder / part_id / name) == entry.get("sha256") for name, entry in manifest["files"].items())
    except OSError:                            # replaced or removed while being read: the next look will tell
        return False
    with _verified_lock:
        _verified[(part_id, looks)] = ok
    return ok


def verify_all(folder: Path) -> None:
    for part_id in PARTS:
        if (folder / part_id).exists():
            verify(folder, part_id)


def is_withheld(pack_id: str) -> bool:
    return pack_id in WITHHELD_PACKS


def pack_status(folder: Path, pack_id: str, carried: Path | None = None) -> dict:
    """What the program says of a pack. A withheld one is not available, whatever its folder holds."""
    pack = PACKS[pack_id]
    parts = [part_status(folder, part_id, carried) for part_id in pack.parts]
    offered = not is_withheld(pack_id)
    comes = is_carried(pack_id, carried)
    return {"id": pack_id, "name": pack.name, "usedFor": pack.used_for, "offered": offered,
            "available": offered and all(p["state"] == "ok" for p in parts),
            "carried": comes and all(p["carried"] for p in parts),           # what is read is the application's own
            "comesWith": comes,                                             # the application has a copy to go back to
            "setAside": comes and is_set_aside(folder, pack_id),
            "own": any((folder / part_id).exists() for part_id in pack.parts),   # the user added some of it
            "parts": parts}


def statuses(folder: Path, carried: Path | None = None) -> list:
    return [pack_status(folder, pack_id, carried) for pack_id in PACKS]


def available(folder: Path, pack_id: str, carried: Path | None = None) -> bool:
    return not is_withheld(pack_id) and all(part_status(folder, part_id, carried)["state"] == "ok" for part_id in PACKS[pack_id].parts)


def source_line(folder: Path, pack_id: str, carried: Path | None = None) -> str:
    """What a map credits for a pack: the agency, and the edition of what was added or carried."""
    pack = PACKS[pack_id]
    editions = [(PARTS[p].title, (manifest_of(shelf_of(folder, p, carried), p) or {}).get("edition")) for p in pack.parts]
    labels = [label for _, label in editions if label]
    if not labels:
        return f"{pack.source}（{pack.default_edition}）"
    if len(set(labels)) == 1:
        return f"{pack.source}（{labels[0]}）"
    return f"{pack.source}（{'、'.join(f'{title} {label}' for title, label in editions if label)}）"


def needs(recipe: dict) -> list:
    """The packs a recipe's layers need, whether or not they are added."""
    if recipe.get("base") == "world":
        return []
    overlays = recipe.get("overlays") or []
    return list(dict.fromkeys([*(pack for layer, pack in LAYER_PACKS if recipe.get(layer, {}).get("show")),
                               *(pack for key, pack in OVERLAY_PACKS if key in overlays)]))


def drawable(recipe: dict, folder: Path, carried: Path | None = None) -> tuple:
    """(the recipe as it can be drawn here, the packs it needs that are not added). A layer whose pack is
    missing is left out of the drawing; the recipe itself keeps it, so it comes back once the pack is added."""
    missing = [pack for pack in needs(recipe) if not available(folder, pack, carried)]
    drawn = dict(recipe)
    for layer, pack in LAYER_PACKS:
        if pack in missing:
            drawn[layer] = {**recipe[layer], "show": False}
    left_out = {key for key, pack in OVERLAY_PACKS if pack in missing}
    if left_out:
        drawn["overlays"] = [key for key in recipe["overlays"] if key not in left_out]
    return drawn, missing


# --- Adding ----------------------------------------------------------------------------------------

@dataclass
class Outcome:
    """What a run of `add` did, source by source. Shown to the user; `changed` says which parts to forget prepared files of."""
    added: list = field(default_factory=list)        # [{"part", "title", "edition", "verified", "source"}]
    already: list = field(default_factory=list)      # [{"part", "title", "edition", "source"}]
    unverified: list = field(default_factory=list)   # [{"part", "title", "edition", "source"}]: asked before using
    problems: list = field(default_factory=list)     # [{"source", "error"}]

    @property
    def changed(self) -> list:
        return [entry["part"] for entry in self.added]

    def as_json(self) -> dict:
        return {"added": self.added, "already": self.already, "unverified": self.unverified, "problems": self.problems}


def _free_bytes(folder: Path) -> int:
    probe = folder
    while not probe.exists():
        probe = probe.parent
    return shutil.disk_usage(probe).free


def _gb(size: int) -> str:
    return f"{max(size / GB, 0.1):.1f} GB"


def _read_error(error: Exception, what: str) -> IntakeError:
    if isinstance(error, OSError) and not isinstance(error, (zipfile.BadZipFile, EOFError)):
        if error.errno == errno.ENOSPC:
            return IntakeError("磁碟空間不夠，沒辦法加裝。")
        return IntakeError(f"讀不到{what}的檔案：{error.strerror or error}")
    if isinstance(error, NotImplementedError):
        return IntakeError(f"{what}的壓縮檔用了程式不支援的壓縮方式。請用機關網站上原本的檔案，不要重新壓縮。")
    return IntakeError(f"{what}的檔案不完整或損壞，請重新下載。")


READ_ERRORS = (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, OSError)
KEY_FILES = {"elevation": intake.SOURCE_TIF, "faults": intake.SOURCE_JSON}     # the file that says the edition; a shapefile's is its .shp


def _copy(member: intake.Member, target: Path, limit: int, step: Callable[[str], None], what: str) -> str:
    """Copies one file out of a source, and gives its checksum. Stops at `limit` bytes. `step` is called
    outside the reading, so what it raises (a call to stop) is never taken for a fault of the file."""
    digest, done = hashlib.sha256(), 0
    try:
        source, out = member.open(), open(target, "wb")
    except READ_ERRORS as error:
        raise _read_error(error, what) from error
    with source, out:
        while True:
            try:
                block = source.read(COPY_BLOCK)
                if block:
                    out.write(block)
            except READ_ERRORS as error:
                raise _read_error(error, what) from error
            if not block:
                break
            done += len(block)
            if done > limit:
                raise IntakeError(f"{what}的檔案比機關提供的大很多，不像是原本的資料。")
            digest.update(block)
            step(f"讀取{what}" + (f" {min(99, 100 * done // member.size)}%" if member.size else ""))
    return digest.hexdigest()


def _covered(bounds: tuple, area: tuple) -> float:
    """How much of `area` (west, south, east, north) the box `bounds` covers, 0 to 1."""
    west, south = max(bounds[0], area[0]), max(bounds[1], area[1])
    east, north = min(bounds[2], area[2]), min(bounds[3], area[3])
    if east <= west or north <= south:
        return 0.0
    return (east - west) * (north - south) / ((area[2] - area[0]) * (area[3] - area[1]))


def _inside(bounds: tuple, area: tuple) -> bool:
    return area[0] <= bounds[0] < bounds[2] <= area[2] and area[1] <= bounds[1] < bounds[3] <= area[3]


def _check_elevation(staging: Path) -> None:
    try:
        with open(staging / intake.SOURCE_TIF, "rb") as f:
            width, height, _ = elevation.source_layout(f, intake.SOURCE_TIF)
    except (elevation.SourceError, OSError) as error:
        raise IntakeError("這個 .tif 不是程式能用的高程檔：要的是內政部「不分幅」全臺、32 位元浮點數的 GeoTIFF。") from error
    try:
        a, _, _, e, west, north = (float(v) for v in (staging / intake.SOURCE_TFW).read_text(encoding="ascii").split())
    except (ValueError, UnicodeDecodeError, OSError) as error:
        raise IntakeError("高程檔的 .tfw（記錄位置用的）讀不出來，請重新下載。") from error
    if not all(math.isfinite(v) for v in (a, e, west, north)):
        raise IntakeError("高程檔的 .tfw（記錄位置用的）內容不對，請重新下載。")
    if not (PIXEL_RANGE[0] <= a <= PIXEL_RANGE[1] and abs(e + a) < 1e-6):
        raise IntakeError("這個高程檔的網格大小不對（要正方形的網格，例如內政部的 20 公尺網格）。")
    bounds = (west, north - height * a, west + width * a, north)
    if not _covered(bounds, MAIN_ISLAND) >= ELEVATION_COVERS:
        raise IntakeError("這個高程檔只涵蓋一部分的臺灣（例如單一縣市或圖幅）。請下載「不分幅」全臺的那一個。")


def _check_shapefile(found: intake.Found, staging: Path, title: str) -> None:
    prj = (staging / "prj").read_text(encoding="utf-8", errors="replace").upper()
    twd97 = "TWD97" in prj or "TWD_1997" in prj or "TWD 1997" in prj           # not TWD67, about 800 m off
    if not twd97 or "TRANSVERSE_MERCATOR" not in prj or "121" not in prj:
        raise IntakeError(f"{title}的坐標系統不是 TWD97 二度分帶（TM2），程式畫不了。")
    header = found.shapefile
    if header.records <= 0:
        raise IntakeError(f"{title}的檔案裡沒有任何資料。")
    if not _inside(header.bounds, TM2_AROUND_TAIWAN) or not _covered(header.bounds, MAIN_ISLAND) >= RIVERS_COVER:
        raise IntakeError(f"{title}的範圍不在臺灣本島，或只有一小部分。")
    cpg = staging / "cpg"
    if cpg.exists():
        encoding = cpg.read_text(encoding="ascii", errors="replace").strip().casefold()
        if encoding not in UTF8_NAMES:
            raise IntakeError(f"{title}的文字編碼是「{encoding}」，程式只讀得懂 UTF-8 的河名。")
    else:
        _check_utf8(staging / "dbf", header, title)
        cpg.write_text("UTF-8", encoding="ascii")


def _check_utf8(dbf: Path, header: intake.Shapefile, title: str) -> None:
    """Without a .cpg, the names are taken for UTF-8 only if every text column of every record (up to a
    limit) reads as UTF-8. A name the table cut short in the middle of a character is not held against it."""
    texts = [(sum(c[2] for c in header.columns[:i]) + 1, c[2]) for i, c in enumerate(header.columns) if c[1] == "C"]
    length = header.record_length
    if length <= 1 or header.header_length <= 0 or sum(c[2] for c in header.columns) + 1 != length:
        raise IntakeError(f"{title}的屬性表讀不出來，可能是檔案損壞，請重新下載。")
    with open(dbf, "rb") as f:
        f.seek(header.header_length)
        records = f.read(min(DBF_READ_BYTES // length, max(header.records, 1)) * length)
    if not records:
        raise IntakeError(f"{title}的屬性表沒有資料。")
    for at in range(0, len(records) - length + 1, length):
        for start, width in texts:
            value = records[at + start:at + start + width].rstrip(b" \0")
            decoder = codecs.getincrementaldecoder("utf-8")("strict")
            try:
                decoder.decode(value, final=False)      # an unfinished last character is the table's cut, not another encoding
            except UnicodeDecodeError as error:
                raise IntakeError(f"{title}的河名不是 UTF-8 編碼，程式讀不懂。") from error


def _read_faults(staging: Path) -> dict:
    """The fault overlay's file made from the layer file copied in. Refused, in words a user can act on,
    when it is not the agency's layer or cannot all be read."""
    try:
        layer = json.loads((staging / intake.SOURCE_JSON).read_text(encoding="utf-8-sig"))      # as intake read it
    except (ValueError, UnicodeDecodeError, RecursionError) as error:
        raise IntakeError("活動斷層的檔案讀不出來，可能是下載不完整，請重新取得 fault_4326_v2.json。") from error
    if not faults.is_fault_layer(layer):
        raise IntakeError(intake.NOT_FAULTS)
    try:
        return faults.convert(layer)
    except faults.NotFaults as error:
        raise IntakeError("活動斷層的檔案內容不完整，或坐標不是經緯度。請用「臺灣活動斷層 GIS 查詢系統」原本的 "
                          "fault_4326_v2.json，不要另存或轉換。") from error


def _date_label(date: tuple | None) -> str:
    return f"{date[0]} 年 {date[1]} 月檔" if date and date[0] >= EARLIEST_YEAR else "版次不明"


def _write_manifest(staging: Path, part: Part, source: intake.Source, found: intake.Found, digests: dict, sha: str,
                    edition: str, verified: bool, app_version: str) -> None:
    files = {name: {"size": (staging / name).stat().st_size, "sha256": sha256_of(staging / name)}
             for name in part.files if (staging / name).exists()}
    manifest = {"format": FORMAT, "part": part.id, "edition": edition, "verified": verified,
                "source": {"name": source.label, "file": found.key.name, "sha256": sha, "date": found.key.date, "files": digests},
                "files": files, "added": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "appVersion": app_version}
    (staging / MANIFEST).write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")


def _swap(staging: Path, final: Path) -> None:
    """Puts the staging folder in the part's place; what was there is kept aside until the new one is in."""
    for file in staging.iterdir():            # on the disk before the folder takes the part's place
        with open(file, "rb") as f:
            os.fsync(f.fileno())
    old = final.with_name(OLD + final.name)
    shutil.rmtree(old, ignore_errors=True)
    if final.exists():
        final.rename(old)
    try:
        staging.rename(final)
    except OSError:
        if old.exists() and not final.exists():
            old.rename(final)
        raise
    shutil.rmtree(old, ignore_errors=True)


def tidy(folder: Path) -> None:
    """Clears what a run cut short left behind: staging folders, and a part set aside but not replaced."""
    if not folder.exists():
        return
    for child in folder.iterdir():
        if child.name.startswith(STAGING):
            shutil.rmtree(child, ignore_errors=True)
        elif child.name.startswith(OLD):
            final = folder / child.name[len(OLD):]
            if final.exists():
                shutil.rmtree(child, ignore_errors=True)
            else:
                with contextlib.suppress(OSError):
                    child.rename(final)


def _add_part(part: Part, found: intake.Found, source: intake.Source, folder: Path, accept_unverified: bool,
              step: Callable[[str], None], app_version: str) -> tuple:
    """("added" | "already" | "unverified", entry) for one part. Raises IntakeError when it cannot be used."""
    if found.key.size > part.limit:
        raise IntakeError(f"{part.title}的檔案比機關提供的大很多，不像是原本的資料。")
    if any(m.size > SMALL_LIMIT for name, m in found.files.items() if name in SMALL_FILES):
        raise IntakeError(f"{part.title}的說明檔大得不正常，不像是機關提供的資料。")
    needed = sum(m.size for m in found.files.values()) * (2 if part.kind == "elevation" else 1) + MARGIN_BYTES
    if _free_bytes(folder) < needed:
        raise IntakeError(f"磁碟空間不夠：加裝{part.title}需要約 {_gb(needed)}，目前只剩 {_gb(_free_bytes(folder))}。")
    folder.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f"{STAGING}{part.id}-", dir=folder))
    try:
        digests = {name: _copy(member, staging / name, SMALL_LIMIT if name in SMALL_FILES else part.limit, step, part.title)
                   for name, member in found.files.items()}
        sha = digests[KEY_FILES.get(part.kind, "shp")]
        step(f"檢查{part.title}")
        lines = None
        if part.kind == "elevation":
            _check_elevation(staging)
        elif part.kind == "faults":
            lines = _read_faults(staging)
        else:
            _check_shapefile(found, staging, part.title)
        edition = part.known.get(sha)
        verified = edition is not None
        edition = edition or _date_label(found.key.date)
        entry = {"part": part.id, "title": part.title, "edition": edition, "source": source.label}
        current = manifest_of(folder, part.id)
        # The same download again: every file the same, not only the one that names the edition.
        if current and current["source"].get("files") == digests and part_status(folder, part.id)["state"] == "ok":
            return "already", entry
        if not verified and not accept_unverified:
            return "unverified", entry
        if part.kind == "elevation":
            _convert_elevation(staging, part, step)
        elif part.kind == "faults":
            _write_faults(staging, part, lines)
        else:
            stem = Path(part.files[0]).stem
            for ext in digests.keys() | ({"cpg"} if (staging / "cpg").exists() else set()):
                (staging / ext).rename(staging / f"{stem}.{ext}")
        _write_manifest(staging, part, source, found, digests, sha, edition, verified, app_version)
        step(f"放好{part.title}")
        _swap(staging, folder / part.id)
        return "added", {**entry, "verified": verified}
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def _convert_elevation(staging: Path, part: Part, step: Callable[[str], None]) -> None:
    def progress(done: int, rows: int) -> None:
        step(f"轉換{part.title} {100 * done // rows}%")
    try:
        elevation.convert(staging / intake.SOURCE_TIF, staging / part.files[0], progress, hash_source=False)
    except (elevation.SourceError, ArithmeticError) as error:      # a height no number could be made of: the file is not as read
        raise IntakeError("高程檔讀不完整或格式不對，請重新下載「不分幅」全臺的檔案。") from error
    except OSError as error:
        if error.errno == errno.ENOSPC:
            raise IntakeError("磁碟空間不夠，沒辦法加裝。") from error
        raise IntakeError(f"轉換{part.title}時寫入失敗：{error.strerror or error}") from error
    (staging / intake.SOURCE_TIF).unlink()
    (staging / intake.SOURCE_TFW).unlink()


def _write_faults(staging: Path, part: Part, lines: dict) -> None:
    try:
        faults.write(lines, staging / part.files[0])
    except OSError as error:
        if error.errno == errno.ENOSPC:
            raise IntakeError("磁碟空間不夠，沒辦法加裝。") from error
        raise IntakeError(f"轉換{part.title}時寫入失敗：{error.strerror or error}") from error
    (staging / intake.SOURCE_JSON).unlink()


def _hold(lock) -> None:
    """Takes the lock file without waiting; OSError when another process holds it."""
    if fcntl:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    else:                                      # pragma: no cover - Windows: its first byte, taken whether or not it exists
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)


def _let_go(lock) -> None:
    if fcntl:
        fcntl.flock(lock, fcntl.LOCK_UN)
    else:                                      # pragma: no cover - Windows
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


@contextlib.contextmanager
def _locked(folder: Path):
    """Holds the packs folder for this process: another copy of the program (or prep/packs.py) adding at
    the same time would clear this one's staging folder as left behind."""
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / LOCK, "a+b") as lock:
        try:
            _hold(lock)
        except OSError as error:
            raise Busy("另一個「地理出圖」正在加裝或移除圖資，請等它完成。") from error
        try:
            yield
        finally:
            _let_go(lock)


# Faults of a source's files that the checks above do not name: told as a problem with that source.
SOURCE_FAULTS = (OSError, zlib.error, NotImplementedError, struct.error, ValueError, MemoryError, EOFError)


def add(sources: list, folder: Path, step: Callable[[str], None], app_version: str,
        accept_unverified: bool = False, carried: Path | None = None) -> Outcome:
    """Adds the data sets found in `sources` (paths to zips, .tifs or folders), each source on its own:
    one that cannot be used is a problem in the outcome and does not stop the others.

    `step(what is being done)` is called often; whatever it raises (a call to stop) ends the run, and
    nothing half-done is left. Parts finished before then stay added: the error raised carries the outcome
    so far as `partial`, so the caller can say so and forget what those parts replaced. Editions the program
    does not know are not added unless `accept_unverified`: they come back in `unverified`, for the user to be asked.
    A part of a pack the application carries (`carried`) is not added: the user is told it is there already.
    """
    outcome, taken = Outcome(), set()
    try:
        with _locked(folder):
            tidy(folder)
            for path in sources:
                _add_source(Path(path), folder, step, app_version, accept_unverified, outcome, taken, carried)
    except Busy as error:
        outcome.problems.append({"source": "", "error": str(error)})
    except BaseException as error:
        error.partial = outcome
        raise
    return outcome


def _add_source(path: Path, folder: Path, step: Callable[[str], None], app_version: str, accept_unverified: bool,
                outcome: Outcome, taken: set, carried: Path | None = None) -> None:
    lists = {"added": outcome.added, "already": outcome.already, "unverified": outcome.unverified}
    try:
        with intake.open_source(path) as source:
            step(f"讀取「{source.label}」")
            for found in intake.recognise(source):
                part = PART_OF_KIND[found.kind]
                if is_withheld(PACK_OF_PART[part.id]):
                    outcome.problems.append({"source": path.name, "error": f"這個版本不提供{part.title}的圖資，沒有加裝。"})
                    continue
                if part.id in taken:            # the other parts in this source still go in
                    outcome.problems.append({"source": path.name, "error": f"{part.title}這次給了兩份，只用了第一份。"})
                    continue
                try:
                    what, entry = _add_part(part, found, source, folder, accept_unverified, step, app_version)
                except IntakeError as error:
                    outcome.problems.append({"source": path.name, "error": str(error)})
                    continue
                taken.add(part.id)
                lists[what].append(entry)
    except IntakeError as error:
        outcome.problems.append({"source": path.name, "error": str(error)})
    except SOURCE_FAULTS as error:
        outcome.problems.append({"source": path.name, "error": f"讀「{path.name}」時出了問題，可能是檔案損壞，請重新下載。（{type(error).__name__}）"})


def _remove_own(folder: Path, pack_id: str) -> list:
    """The user's own parts of a pack, gone. Gives which were there. Under the lock."""
    removed = []
    for part_id in PACKS[pack_id].parts:
        here = folder / part_id
        if here.exists():
            aside = Path(tempfile.mkdtemp(prefix=f"{STAGING}{part_id}-", dir=folder))
            here.rename(aside / part_id)       # out of the way at once; a stopped run's leftover is a staging folder
            shutil.rmtree(aside, ignore_errors=True)
            removed.append(part_id)
    return removed


def remove(folder: Path, pack_id: str, carried: Path | None = None) -> list:
    """Removes a pack: the user's own parts, and for one the application carries, its copy is set aside too, so the
    pack is as if never added. Gives the parts no longer read as they were. Raises Busy when another copy is adding."""
    comes = is_carried(pack_id, carried)
    if not comes and not folder.exists():
        return []
    folder.mkdir(parents=True, exist_ok=True)
    with _locked(folder):
        removed = _remove_own(folder, pack_id)
        if comes and not is_set_aside(folder, pack_id):
            (folder / SET_ASIDE.format(pack=pack_id)).write_text("", encoding="utf-8")
            removed = list(PACKS[pack_id].parts)
    return removed


def restore(folder: Path, pack_id: str, carried: Path | None = None) -> list:
    """Back to the copy the application comes with: the user's own parts removed, the carried copy no longer set
    aside. Gives the parts read anew. Raises IntakeError for a pack the application does not carry, Busy as `remove`."""
    if not is_carried(pack_id, carried):
        raise IntakeError(f"{PACKS[pack_id].name}沒有程式附上的版本可以恢復。")
    folder.mkdir(parents=True, exist_ok=True)
    with _locked(folder):
        _remove_own(folder, pack_id)
        (folder / SET_ASIDE.format(pack=pack_id)).unlink(missing_ok=True)
    return list(PACKS[pack_id].parts)


def tidy_if_free(folder: Path) -> None:
    """`tidy`, unless another copy of the program is adding: then what looks left behind is its work."""
    try:
        with _locked(folder):
            tidy(folder)
    except Busy:
        pass
