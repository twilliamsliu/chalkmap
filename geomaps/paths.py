"""Where the tool finds what it ships with and where it may write.

Two layouts. In development the repo sits in a workspace beside `tools/`, `fonts/` and `data/`. An
installed copy carries everything under one resources folder, which may be read-only (inside a Mac
app), and writes only to the user's application-data folder. The installed layout is chosen by the
GEOMAPS_RESOURCES environment variable, which the launcher sets.

Nothing here is the user's work: recipes and exported pictures are saved by the browser wherever the
user chooses, so replacing the application never touches them.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

RESOURCES_VARIABLE, CACHE_VARIABLE, STATE_VARIABLE = "GEOMAPS_RESOURCES", "GEOMAPS_CACHE", "GEOMAPS_STATE"
APP_FOLDER = "GeoTeacherMaps"
DEVELOPMENT_ENGINE = "tools/rustgis-cli-0.6.0-macos-aarch64/rustgis-cli"


@dataclass(frozen=True)
class Paths:
    engine: Path                              # the rustgis-cli executable
    font_home: Path                           # holds Library/Fonts; given to the engine as HOME
    cache: Path                               # prepared layers; safe to delete
    counties: Path
    world: Path
    elevation: Path
    river_channels: Path
    river_tributaries: Path
    installed: bool
    thumbnails: Path | None = None            # pictures of the templates drawn when the application was built
    prepared: Path | None = None              # layers cut for the templates when the application was built
    state: Path | None = None                 # what the user has said once and for all (agreeing to the terms); not safe to delete


def user_data(platform: str, env: dict, home: Path) -> Path:
    """The per-user folder an application keeps its own files in on this system."""
    if platform == "darwin":
        return home / "Library" / "Application Support" / APP_FOLDER
    if platform.startswith("win"):
        return Path(env.get("LOCALAPPDATA") or home / "AppData" / "Local") / APP_FOLDER
    return Path(env.get("XDG_DATA_HOME") or home / ".local" / "share") / APP_FOLDER


def resolve(env: dict, home: Path, workspace: Path, platform: str = sys.platform) -> Paths:
    """The paths for this run: installed when GEOMAPS_RESOURCES is set, else the development workspace."""
    resources = env.get(RESOURCES_VARIABLE)
    if resources:
        root = Path(resources)
        data = root / "data"
        cache = Path(env.get(CACHE_VARIABLE) or user_data(platform, env, home) / "cache")
        state = Path(env.get(STATE_VARIABLE) or user_data(platform, env, home))
        engine = root / "engine" / ("rustgis-cli.exe" if platform.startswith("win") else "rustgis-cli")
        return Paths(engine, root / "fonts", cache, data / "territory" / "county_regions.geojson",
                     data / "world" / "countries.geojson", data / "dem" / "dem_20m.tif",
                     data / "rivers" / "riverpoly.shp", data / "rivers" / "riverlin.shp", True, data / "thumbnails", data / "prepared", state)
    work = workspace / "data" / "work"
    return Paths(workspace / DEVELOPMENT_ENGINE, workspace / "fonts" / "home",
                 Path(env.get(CACHE_VARIABLE) or workspace / "data" / "cache"),
                 work / "territory" / "county_regions.geojson", work / "world" / "countries.geojson",
                 work / "dem" / "taiwan" / "dem_20m.tif", work / "rivers" / "riverpoly.shp",
                 work / "rivers" / "riverlin.shp", False, state=Path(env.get(STATE_VARIABLE) or workspace / "data" / "state"))
