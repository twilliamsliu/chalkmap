"""Where the tool finds what it ships with and where it may write.

Two layouts. In development the repo sits in a workspace beside `tools/`, `fonts/` and `data/`. An
installed copy carries everything under one resources folder, which may be read-only (inside a Mac
app), and writes only to the user's application-data folder. The installed layout is chosen by the
CHALKMAP_RESOURCES environment variable, which the launcher sets.

Nothing here is the user's work: recipes and exported pictures are saved by the browser wherever the
user chooses, so replacing the application never touches them.

The data sets beyond the core (the elevation model, the rivers) do not come with the application: the user
installs them (`geomaps.packs`), from the agency's download or a Chalkmap data pack, and may remove them. They
live in the packs folder, one folder for each data set, under the fixed names below whichever way they came;
CHALKMAP_PACKS puts that folder elsewhere. The active faults are withheld in this version (geomaps.packs).
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

RESOURCES_VARIABLE, CACHE_VARIABLE, STATE_VARIABLE = "CHALKMAP_RESOURCES", "CHALKMAP_CACHE", "CHALKMAP_STATE"
PACKS_VARIABLE = "CHALKMAP_PACKS"
# Where each added data set's files are, inside the packs folder: (folder, file the program reads).
ELEVATION_AT = ("elevation", "dem_20m.tif")
CHANNELS_AT = ("river-channels", "riverpoly.shp")
TRIBUTARIES_AT = ("river-tributaries", "riverlin.shp")
FAULTS_AT = ("faults", "fault_lines.geojson")
APP_FOLDER = "Chalkmap"
DEVELOPMENT_ENGINE = "tools/rustgis-cli-0.6.0-macos-aarch64/rustgis-cli"
# Where, under the font home, the engine looks for a user's own fonts (geomaps.engine.environment).
FONT_FOLDERS = {"darwin": ("Library", "Fonts"), "win32": ("Microsoft", "Windows", "Fonts")}


@dataclass(frozen=True)
class Paths:
    engine: Path                              # the rustgis-cli executable
    font_home: Path                           # holds the fonts where the engine looks (FONT_FOLDERS); given to it as HOME, and LOCALAPPDATA on Windows
    cache: Path                               # prepared layers; safe to delete
    counties: Path
    towns: Path                               # the townships, split by region like the counties
    world: Path
    overlays: Path                            # the layers drawn over the map (roads, railways, ...), one GeoJSON file each
    elevation: Path
    river_channels: Path
    river_tributaries: Path
    installed: bool
    thumbnails: Path | None = None            # pictures of the templates drawn when the application was built
    prepared: Path | None = None              # layers cut for the templates when the application was built
    state: Path | None = None                 # what the user has said once and for all (agreeing to the terms); not safe to delete
    packs: Path | None = None                 # the data sets the user has added; not safe to delete
    faults: Path | None = None                # the active faults' pack (withheld in this version): never in the overlays folder


def user_data(platform: str, env: dict, home: Path) -> Path:
    """The per-user folder an application keeps its own files in on this system."""
    if platform == "darwin":
        return home / "Library" / "Application Support" / APP_FOLDER
    if platform.startswith("win"):
        return Path(env.get("LOCALAPPDATA") or home / "AppData" / "Local") / APP_FOLDER
    return Path(env.get("XDG_DATA_HOME") or home / ".local" / "share") / APP_FOLDER


def resolve(env: dict, home: Path, workspace: Path, platform: str = sys.platform) -> Paths:
    """The paths for this run: installed when CHALKMAP_RESOURCES is set, else the development workspace."""
    resources = env.get(RESOURCES_VARIABLE)
    if resources:
        root = Path(resources)
        data = root / "data"
        own = user_data(platform, env, home)
        cache = Path(env.get(CACHE_VARIABLE) or own / "cache")
        state = Path(env.get(STATE_VARIABLE) or own)
        packs = Path(env.get(PACKS_VARIABLE) or own / "packs")
        engine = root / "engine" / ("rustgis-cli.exe" if platform.startswith("win") else "rustgis-cli")
        return Paths(engine, root / "fonts", cache, data / "territory" / "county_regions.geojson",
                     data / "territory" / "town_regions.geojson", data / "world" / "countries.geojson", data / "overlays", packs.joinpath(*ELEVATION_AT),
                     packs.joinpath(*CHANNELS_AT), packs.joinpath(*TRIBUTARIES_AT), True, data / "thumbnails",
                     data / "prepared", state, packs, packs.joinpath(*FAULTS_AT))
    work = workspace / "data" / "work"
    packs = Path(env.get(PACKS_VARIABLE) or workspace / "data" / "packs")
    return Paths(workspace / DEVELOPMENT_ENGINE, workspace / "fonts" / "home",
                 Path(env.get(CACHE_VARIABLE) or workspace / "data" / "cache"),
                 work / "territory" / "county_regions.geojson", work / "territory" / "town_regions.geojson",
                 work / "world" / "countries.geojson", work / "overlays",
                 packs.joinpath(*ELEVATION_AT), packs.joinpath(*CHANNELS_AT), packs.joinpath(*TRIBUTARIES_AT), False,
                 state=Path(env.get(STATE_VARIABLE) or workspace / "data" / "state"), packs=packs,
                 faults=packs.joinpath(*FAULTS_AT))
