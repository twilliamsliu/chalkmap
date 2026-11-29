"""What the tool can draw with: data files, fonts, palettes, and the counties and regions of Taiwan."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from functools import cached_property, lru_cache
from pathlib import Path

from . import packs, paths

PATHS = paths.resolve(dict(os.environ), Path.home(), Path(__file__).resolve().parents[2])
CLI = PATHS.engine
FONT_HOME = PATHS.font_home                   # the engine scans $HOME/Library/Fonts
CACHE = PATHS.cache
VERSION = (Path(__file__).resolve().parents[1] / "VERSION").read_text(encoding="utf-8").strip()
WORLD_FILE = PATHS.world
COUNTIES_FILE = PATHS.counties
TOWNS_FILE = PATHS.towns
FACTORIES_FILE = PATHS.counties.parent / "factories.json"   # prep/factories.py: counts only, no factory of the list
ELEVATION_FILE = PATHS.elevation
RIVER_CHANNELS_FILE = PATHS.river_channels
RIVER_TRIBUTARIES_FILE = PATHS.river_tributaries
PACKS_FOLDER = PATHS.packs                    # the data sets the user has added (geomaps.packs)
CARRIED_FOLDER = PATHS.carried               # the data sets the application comes with, laid out the same way
OVERLAYS_FOLDER = PATHS.overlays
FAULTS_FILE = PATHS.faults                    # the active faults' pack: withheld in this version (geomaps.packs), never carried
CLIMATE_FILE = PATHS.overlays.parent / "climate" / "climate_normals.json"   # prep/climate.py
STATIONS_FILE = PATHS.overlays.parent / "stations" / "station_normals.json"  # prep/stations.py
SOURCE_STATIONS = "測站氣候：中央氣象署（各站 1991–2020 年月平均，部分測站較晚設站）"


def station_names() -> list:
    """The weather stations a map may chart, north to south as the file lists them; none without the file."""
    from . import climographs
    return list(climographs.load(STATIONS_FILE)) if STATIONS_FILE.exists() else []

# The engine's family name, and what the editor calls it.
FONTS = {"Noto Sans TC": "思源黑體", "Noto Serif TC": "思源宋體", "LXGW WenKai TC": "霞鶩文楷",
         "jf-openhuninn-2.1": "粉圓", "Iansui": "芫荽"}

# Light to dark. ColorBrewer 2.0 five-class schemes (Apache-2.0, colorbrewer2.org) and viridis (CC0).
PALETTES = {
    "橘紅": ["#fef0d9", "#fdcc8a", "#fc8d59", "#e34a33", "#b30000"],
    "黃褐": ["#ffffd4", "#fed98e", "#fe9929", "#d95f0e", "#993404"],
    "藍": ["#eff3ff", "#bdd7e7", "#6baed6", "#3182bd", "#08519c"],
    "綠": ["#edf8e9", "#bae4b3", "#74c476", "#31a354", "#006d2c"],
    "紫": ["#f2f0f7", "#cbc9e2", "#9e9ac8", "#756bb1", "#54278f"],
    "黃綠藍": ["#ffffcc", "#a1dab4", "#41b6c4", "#2c7fb8", "#253494"],
    "色盲友善": ["#fde725", "#5dc863", "#21908d", "#3b528b", "#440154"],
}
CUSTOM_PALETTE = "自訂"                        # the user's own colours, carried in the recipe
GREY_PALETTE = "灰階"                          # not a fixed ramp: its ends are set in the recipe
DENSITY_BREAKS = [200, 500, 1000, 2000]
# What a map of Taiwan is divided into, and the property that names each part in the boundary files.
LEVELS = {"county": "縣市", "town": "鄉鎮市區"}
NAME_FIELD = {"county": "COUNTYNAME", "town": "NAME"}       # a township's NAME is its county's and its own: 臺北市中正區
# The figures that come with the program, by the property that carries them: what the editor calls them,
# the legend's title, and the breaks a map of each level starts with.
FIGURES = {
    "density": ("人口密度", "人口密度（人／平方公里）", {"county": DENSITY_BREAKS, "town": [100, 500, 2000, 10000]}),
    "aging": ("老化指數", "老化指數（65 歲以上人口 ÷ 0–14 歲人口 × 100）",
              {"county": [120, 160, 200, 240], "town": [100, 150, 200, 300]}),
    "dependency": ("扶養比", "扶養比（%）", {"county": [42, 44, 46, 48], "town": [40, 43, 46, 50]}),
    "factories": ("工廠家數", "登記工廠家數（家）", {"county": [2000, 4000, 8000, 12000], "town": [50, 200, 500, 1000]}),
}
RAMP_STEPS = ["最淺", "淺", "中間", "深", "最深"]       # a palette's five colours, by name; other numbers of classes are worked out between them

MAIN_ISLAND = "臺灣本島"
REGIONS = [MAIN_ISLAND, "澎湖", "金門", "烏坵", "馬祖", "東沙群島", "南沙群島", "釣魚臺列嶼"]
# Regions that can be drawn in a small frame of their own: caption, centre [lon, lat], scale denominator.
INSETS = {
    "馬祖": ("馬祖", [120.21, 26.165], 2_300_000),
    "金門": ("金門", [118.36, 24.44], 900_000),
    "東沙群島": ("東沙群島", [116.72, 20.70], 250_000),
    "南沙群島": ("南沙群島（太平島）", [114.366, 10.377], 60_000),
}
MAIN_RIVERS = ["淡水河", "基隆河", "新店溪", "大漢溪", "景美溪", "頭前溪", "大安溪", "大甲溪", "烏溪", "濁水溪",
               "北港溪", "八掌溪", "曾文溪", "高屏溪", "蘭陽溪", "花蓮溪", "秀姑巒溪", "卑南溪"]

SOURCE_BOUNDARY = "行政界線：內政部國土測繪中心（2025 年 3 月版）"
DENSITY_TITLE, VALUES_TITLE = FIGURES["density"][1], "數值"       # a legend's title when the recipe gives none
SOURCE_POPULATION = "人口：內政部、國家發展委員會（2024 年底）"
SOURCE_POPULATION_TOWNS = "人口、面積：內政部戶政司（2024 年底）"
SOURCE_FACTORIES = "工廠：經濟部產業發展署 登記工廠名錄（115 年 10 月；一家登記多種產業時各算一次）"


@lru_cache(maxsize=1)
def factories() -> dict:
    """The factory counts by county and township, and the industries' names; empty without the file."""
    if not FACTORIES_FILE.exists():
        return {"industries": {}, "towns": {}, "counties": {}}
    return json.loads(FACTORIES_FILE.read_text(encoding="utf-8"))


def source_elevation() -> str:
    """The elevation model's source line, with the edition of the one the user added."""
    return packs.source_line(PACKS_FOLDER, "elevation", CARRIED_FOLDER)


def source_rivers() -> str:
    """The rivers' source line. The agency gives the river files no edition and no year of survey: the date
    is that of the files it serves."""
    return packs.source_line(PACKS_FOLDER, "rivers", CARRIED_FOLDER)


def source_faults() -> str:
    """The active faults' source line, with the edition of the layer file added. Withheld in this version: never drawn."""
    return packs.source_line(PACKS_FOLDER, "faults", CARRIED_FOLDER)


# Layers drawn over a map of Taiwan, each from a file in the overlays folder that the program carries
# (prep/transport.py and the like make them), picked from it by its KIND; or, for one with a `pack`, from
# that data set's folder once the user has added it (`overlay_file`). `look` is how it is drawn in colour
# and in grey: a line's (colour, width in points, dash), an area's (fill, outline), a point's (fill, outline).
@dataclass(frozen=True)
class Overlay:
    key: str
    group: str                                # the editor's heading it is listed under
    label: str                                # in the editor and the legend
    file: str                                 # in the overlays folder, or its pack's
    shape: str                                # "line", "area" or "point"
    look: dict                                # {"colour": ..., "grey": ...}
    credit: str                               # the line of sources it adds; for one with a pack, the pack's says it
    names: str = ""                           # the property it is labelled with, if any
    also: tuple = ()                          # overlays drawn whenever this one is: listed nowhere themselves
    listed: bool = True                       # offered in the editor; one drawn only along with another is not
    legend: str = ""                          # its row in the legend, when that is not its label; a point's only with one
    clip: bool = True                         # cut to the map's area; epicentres at sea are not
    pack: str = ""                            # the data set the user adds that it is drawn from (geomaps.packs)

    @property
    def source(self) -> str:
        """The line of sources it adds: one drawn from an added data set names the edition added."""
        return packs.source_line(PACKS_FOLDER, self.pack, CARRIED_FOLDER) if self.pack else self.credit


SOURCE_TRANSPORT = "道路、軌道：內政部國土測繪中心（2024–2026 年版）"
TRANSPORT_LINES, TRANSPORT_STATIONS = "transport_lines.geojson", "transport_stations.geojson"
NATURE_AREAS, HAZARD_AREAS, HAZARD_LINES = "nature_areas.geojson", "hazard_areas.geojson", "hazard_lines.geojson"
SOURCE_PARKS = "國家公園、重要濕地：內政部國家公園署（各園區最新計畫圖；濕地 2026 年 1 月版）"
SOURCE_RESERVES = "保護區：農業部林業及自然保育署（2025–2026 年版）"
FAULT_LINES = paths.FAULTS_AT[1]                # in the faults pack (geomaps.faults makes it from the agency's layer file)
SOURCE_QUAKES = "地震：交通部中央氣象署 地震目錄（1990–2025 年，規模 5 以上）"
EARTHQUAKES = "earthquakes.geojson"
SOURCE_HAZARDS = "土石流、大規模崩塌潛勢：農業部農村發展及水土保持署（115 年度）"
NATURE, HAZARDS = "自然保育", "災害潛勢"
# In the order they are drawn, the last on top: areas under lines, the railway's dashes over the high-speed line
# it shares a tunnel with, stations over all. An area's fill is see-through, so what is under it still shows.
OVERLAYS = [
    Overlay("national_park", NATURE, "國家公園", NATURE_AREAS, "area", {"colour": ("#2f9e4433", "#2b8a3e"), "grey": ("#00000012", "#333333")},
            SOURCE_PARKS, names="NAME"),
    Overlay("reserve", NATURE, "自然保留區、自然保護區", NATURE_AREAS, "area", {"colour": ("#0ca67840", "#087f5b"), "grey": ("#00000020", "#222222")},
            SOURCE_RESERVES),
    Overlay("wildlife", NATURE, "野生動物保護區、重要棲息環境", NATURE_AREAS, "area", {"colour": ("#f59f0033", "#d9480f"), "grey": ("#00000018", "#555555")},
            SOURCE_RESERVES),
    Overlay("wetland", NATURE, "重要濕地", NATURE_AREAS, "area", {"colour": ("#1c7ed640", "#1864ab"), "grey": ("#00000020", "#444444")}, SOURCE_PARKS),
    Overlay("debris_area", HAZARDS, "土石流影響範圍", HAZARD_AREAS, "area", {"colour": ("#e6497740", "#c2255c"), "grey": ("#00000025", "#333333")},
            SOURCE_HAZARDS),
    Overlay("landslide", HAZARDS, "大規模崩塌潛勢區", HAZARD_AREAS, "area", {"colour": ("#f7670750", "#d9480f"),
                                                                         "grey": ("#00000030", "#111111")}, SOURCE_HAZARDS),
    Overlay("fault", HAZARDS, "活動斷層", FAULT_LINES, "line",
            {"colour": ("#e03131", 1.6, None), "grey": ("#111111", 1.6, None)}, "", names="NAME", also=("fault_inferred",),
            legend="活動斷層（觀察到的）", pack="faults"),
    Overlay("fault_inferred", HAZARDS, "活動斷層（推測或隱伏）", FAULT_LINES, "line",
            {"colour": ("#e03131", 1.6, [5, 3]), "grey": ("#111111", 1.6, [5, 3])}, "", names="NAME", listed=False, pack="faults"),
    Overlay("earthquake", HAZARDS, "地震震央（1990–2025，規模 5 以上）", EARTHQUAKES, "point",
            {"colour": ("#ffd43b", "#a07a00", 3), "grey": ("#dddddd", "#444444", 3)}, SOURCE_QUAKES,
            also=("quake_m6", "quake_m7"), legend="地震震央，規模 5–5.9", clip=False),
    Overlay("quake_m6", HAZARDS, "地震震央（規模 6–6.9）", EARTHQUAKES, "point",
            {"colour": ("#fd7e14", "#9c3d00", 5.5), "grey": ("#999999", "#222222", 5.5)}, SOURCE_QUAKES,
            listed=False, legend="規模 6–6.9", clip=False),
    Overlay("quake_m7", HAZARDS, "地震震央（規模 7 以上）", EARTHQUAKES, "point",
            {"colour": ("#e03131", "#7a0000", 9), "grey": ("#333333", "#000000", 9)}, SOURCE_QUAKES,
            listed=False, legend="規模 7 以上", clip=False),
    Overlay("debris_stream", HAZARDS, "土石流潛勢溪流", HAZARD_LINES, "line", {"colour": ("#a61e4d", 0.9, None), "grey": ("#222222", 0.9, [3, 1])},
            SOURCE_HAZARDS),
    Overlay("highway", "交通", "國道", TRANSPORT_LINES, "line", {"colour": ("#2b8a3e", 1.8, None), "grey": ("#222222", 1.8, None)}, SOURCE_TRANSPORT),
    Overlay("expressway", "交通", "快速公路", TRANSPORT_LINES, "line", {"colour": ("#74b816", 1.3, None), "grey": ("#555555", 1.3, None)}, SOURCE_TRANSPORT),
    Overlay("provincial", "交通", "省道", TRANSPORT_LINES, "line", {"colour": ("#e8590c", 0.8, None), "grey": ("#888888", 0.8, None)}, SOURCE_TRANSPORT),
    Overlay("hsr", "交通", "高鐵", TRANSPORT_LINES, "line", {"colour": ("#c2255c", 1.7, None), "grey": ("#333333", 1.7, [8, 2])}, SOURCE_TRANSPORT),
    Overlay("railway", "交通", "鐵路（臺鐵、林鐵）", TRANSPORT_LINES, "line", {"colour": ("#222222", 1.5, [4, 3]), "grey": ("#111111", 1.5, [4, 3])}, SOURCE_TRANSPORT),
    Overlay("metro", "交通", "捷運、輕軌", TRANSPORT_LINES, "line", {"colour": ("#5f3dc4", 1.3, None), "grey": ("#444444", 1.3, [2, 2])}, SOURCE_TRANSPORT),
    Overlay("stations", "交通", "車站（只畫已顯示路線的站）", TRANSPORT_STATIONS, "point", {"colour": ("#ffffff", "#222222"), "grey": ("#ffffff", "#111111")},
            SOURCE_TRANSPORT, names="NAME"),
]
OVERLAY_KEYS = [overlay.key for overlay in OVERLAYS if overlay.listed]
OVERLAY_OF = {overlay.key: overlay for overlay in OVERLAYS}
STATION_KINDS = ("railway", "hsr", "metro")     # the lines whose stations are drawn with them


def overlay_file(name: str) -> Path:
    """Where an overlay's file is: the faults' in their pack's folder, the rest in the overlays folder the program carries."""
    return FAULTS_FILE if name == FAULT_LINES else OVERLAYS_FOLDER / name


def carried_overlay_files() -> list:
    """The overlay files the program comes with: those of the overlays drawn from no pack."""
    return list(dict.fromkeys(overlay.file for overlay in OVERLAYS if not overlay.pack))


def drawn_overlays(keys: list) -> list:
    """The overlays drawn for those asked for: each with those it brings along, in the order they are drawn."""
    wanted = {key for key in keys} | {extra for key in keys for extra in OVERLAY_OF[key].also}
    return [overlay.key for overlay in OVERLAYS if overlay.key in wanted]

# Climate maps: what each shows, its legend title, its breaks and its colours, low to high (ColorBrewer Blues
# and RdYlBu, reversed). The grid has no temperature for 金門 and 連江.
CLIMATE = {
    "rain": ("年雨量", "年雨量（公釐，1991–2020 年平均）", [1500, 2000, 2500, 3000, 3500, 4000],
             ["#eff3ff", "#c6dbef", "#9ecae1", "#6baed6", "#4292c6", "#2171b5", "#084594"]),
    "temp": ("年均溫", "年平均氣溫（°C，1991–2020 年平均）", [10, 14, 18, 20, 22, 24],
             ["#4575b4", "#91bfdb", "#e0f3f8", "#ffffbf", "#fee090", "#fc8d59", "#d73027"]),
}
CLIMATE_INDEX = {"temp": 0, "rain": 1}        # the place of each in a grid cell
SOURCE_CLIMATE = "氣候：國家科學及技術委員會 TCCIP 網格化觀測資料（5 公里網格，1991–2020 年平均）"

SOURCE_WORLD_BORDERS = "國界：Natural Earth 5.1.2 版（公有領域）"
SOURCE_WORLD_NAMES = "國名：外交部（2026 年）"
# Printed after the sources that are government open data: the licence asks that what is made from them say so.
SOURCE_OPEN_LICENCE = "（以上為政府開放資料，依政府資料開放授權條款第 1 版利用，data.gov.tw/license）"

# Continents in the order the editor lists them, each with the box [west, south, east, north] a map of it
# shows and a fill colour. Boxes are chosen by hand: a continent's true extent runs to remote islands and,
# for Asia and North America, across the 180th meridian.
CONTINENTS = {
    "亞洲": ([25, -12, 150, 56], "#f4c7a1"), "歐洲": ([-25, 34, 45, 72], "#cbbcdf"), "非洲": ([-20, -36, 53, 38], "#f3e0a0"),
    "北美洲": ([-170, 7, -50, 75], "#b9d8b2"), "南美洲": ([-82, -56, -34, 13], "#a9d6d1"),
    "大洋洲": ([110, -48, 180, 2], "#f2b8c2"), "南極洲": ([-180, -90, 180, -60], "#e8e8e8"),
}
OTHER_CONTINENT, OTHER_COLOUR = "大洋島嶼", "#dddddd"       # scattered ocean islands: drawn with whichever continents are shown
WORLD_BOX = [-180, -58, 180, 84]                           # the whole world, without most of Antarctica
WHOLE_WORLD_SPAN = 200                                     # degrees of longitude beyond which a map is of the world
PROJECTIONS = {"robinson": "羅賓森", "equalEarth": "Equal Earth（等積）", "naturalEarth": "Natural Earth",
               "winkelTripel": "溫克爾三重", "mollweide": "摩爾威德（等積）", "mercator": "麥卡托"}
CENTRES = {"pacific": ("以太平洋為中心", 150), "atlantic": ("以大西洋為中心", 0)}

# Millimetres, portrait. "slide" is a 16:9 slide as PowerPoint and Keynote make it (13.33 × 7.5 inches).
PAGES = {"a4": (210, 297), "a5": (148, 210), "b5": (176, 250), "slide": (190.5, 338.7)}


def ring_bounds(polygons: list) -> list:
    xs = [x for polygon in polygons for x, _ in polygon[0]]
    ys = [y for polygon in polygons for _, y in polygon[0]]
    return [min(xs), min(ys), max(xs), max(ys)]


def union(bounds: list) -> list:
    return [min(b[0] for b in bounds), min(b[1] for b in bounds), max(b[2] for b in bounds), max(b[3] for b in bounds)]


class Catalog:
    """The county polygons, read once: one feature per (county, region). The townships' are read the first
    time they are asked for."""

    def __init__(self, path: Path = COUNTIES_FILE, towns_path: Path = TOWNS_FILE):
        self.features = json.loads(path.read_text(encoding="utf-8"))["features"]
        self._towns_path = towns_path
        self.bounds = {(f["properties"]["COUNTYNAME"], f["properties"]["REGION"]): ring_bounds(f["geometry"]["coordinates"])
                       for f in self.features}
        numbered = {f["properties"]["COUNTYNAME"]: int(f["properties"]["NUM"]) for f in self.features if f["properties"]["NUM"]}
        self.counties = sorted(numbered, key=numbered.get)

    @cached_property
    def town_features(self) -> list:
        """One feature per (township, region), in the order of their codes."""
        return json.loads(self._towns_path.read_text(encoding="utf-8"))["features"]

    @cached_property
    def towns(self) -> list:
        """Every township's full name (臺北市中正區), in the order of their codes."""
        return list(dict.fromkeys(f["properties"]["NAME"] for f in self.town_features))

    def select_towns(self, counties: list, regions: list) -> list:
        return [f for f in self.town_features
                if f["properties"]["COUNTYNAME"] in counties and f["properties"]["REGION"] in regions]

    def regions_of(self, county: str) -> list:
        return [region for name, region in self.bounds if name == county]

    def select(self, counties: list, regions: list) -> list:
        return [f for f in self.features
                if f["properties"]["COUNTYNAME"] in counties and f["properties"]["REGION"] in regions]

    def extent(self, counties: list, regions: list) -> list | None:
        found = [b for (county, region), b in self.bounds.items() if county in counties and region in regions]
        return union(found) if found else None


@lru_cache(maxsize=1)
def load() -> Catalog:
    return Catalog()


class World:
    """The world's countries and territories, read once."""

    def __init__(self, path: Path = WORLD_FILE):
        self.features = json.loads(path.read_text(encoding="utf-8"))["features"]
        self.countries = sorted(({"iso": f["properties"]["ISO"], "zh": f["properties"]["NAME_ZH"],
                                  "en": f["properties"]["NAME_EN"], "continent": f["properties"]["CONTINENT"]}
                                 for f in self.features), key=lambda c: (c["continent"], c["zh"]))
        self.codes = [c["iso"] for c in self.countries]

    def select(self, continents: list) -> list:
        shown = {*continents, OTHER_CONTINENT}
        return [f for f in self.features if f["properties"]["CONTINENT"] in shown]


@lru_cache(maxsize=1)
def load_world() -> World:
    return World()
