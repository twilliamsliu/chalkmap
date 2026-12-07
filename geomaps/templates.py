"""Ready-made maps to start from: each is a recipe, and has a small picture of itself."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import catalog, packs, recipe as recipes, render
from .geojson_io import replaced

THUMBNAIL_DPI = 40                             # an A4 sheet comes out about 330 pixels wide
PLAIN = {"fill": "plain"}
NO_SUBTITLE = {"subtitle": ""}
# (id, name, what it is for, what differs from the default recipe). Quick ones first: their pictures are drawn in this order,
# and the first is the one most often opened first (the blank map, then the grey one).
TEMPLATES = [
    ("blank", "臺灣空白地圖", "空白底圖，縣市編號，考卷用",
     {"title": "臺灣縣市空白地圖", **NO_SUBTITLE, "counties": {"fill": "none", "labels": "number"}, "show": {"legend": False}}),
    ("grey", "黑白影印圖", "灰階，適合講義", {"colour": "grey"}),
    ("density", "臺灣人口密度", "縣市分級設色", {}),
    ("towns", "鄉鎮市區人口密度", "368 個鄉鎮市區分級設色",
     {"title": "臺灣各鄉鎮市區人口密度", "counties": {"level": "town", "labels": "none"},
      "data": {"breaks": catalog.FIGURES["density"][2]["town"]}}),
    ("aging", "鄉鎮市區老化指數", "高齡化的地區差異",
     {"title": "臺灣各鄉鎮市區老化指數", "counties": {"level": "town", "labels": "none", "palette": "紫"},
      "data": {"source": "aging", "breaks": catalog.FIGURES["aging"][2]["town"]}}),
    ("factories", "工廠分布圖", "各鄉鎮市區的登記工廠家數",
     {"title": "臺灣各鄉鎮市區的工廠", "subtitle": "2026 年 10 月", "counties": {"level": "town", "labels": "none", "palette": "黃褐"},
      "data": {"source": "factories", "breaks": catalog.FIGURES["factories"][2]["town"]}}),
    ("transport", "交通路網圖", "國道、快速公路、高鐵、鐵路、捷運",
     {"title": "臺灣的交通", **NO_SUBTITLE, "counties": {"fill": "plain"},
      "overlays": ["highway", "expressway", "hsr", "railway", "metro"]}),
    ("nature", "國家公園與保護區", "國家公園、自然保留區、野生動物保護區、重要濕地",
     {"title": "臺灣的國家公園與保護區", **NO_SUBTITLE, "counties": {"fill": "plain", "labels": "none"},
      "overlays": ["national_park", "reserve", "wildlife", "wetland"]}),
    ("rain", "年雨量分布圖", "1991–2020 年平均，5 公里網格",
     {"title": "臺灣年雨量分布", "subtitle": "1991–2020 年平均", "counties": {"labels": "none"}, "climate": {"show": True, "element": "rain"}}),
    ("stations", "測站氣候圖", "各地雨量與氣溫的季節變化",
     {"title": "臺灣各地的氣候", "subtitle": "1991–2020 年平均", "counties": {"fill": "plain", "labels": "none"}, "stations": {"show": True}}),
    ("world", "世界各國", "依洲別上色，可選投影",
     {"base": "world", "title": "世界各國", **NO_SUBTITLE, "page": {"orientation": "landscape"},
      "show": {"northArrow": False, "scaleBar": False}}),
    ("rivers", "河川水系圖", "空白底圖上的主要河川與河名",
     {"title": "臺灣主要河川", **NO_SUBTITLE, "counties": {"fill": "none", "labels": "none"}, "show": {"legend": False},
      "rivers": {"show": True, "tributaries": False}}),
    ("region", "區域綜合圖", "幾個縣市，疊上地形與河川",
     {"title": "臺北盆地", **NO_SUBTITLE, "area": {"counties": ["臺北市", "新北市", "基隆市"]}, "counties": PLAIN,
      "contours": {"show": True}, "rivers": {"show": True, "names": ["淡水河", "基隆河", "新店溪", "大漢溪"]}}),
    ("contours", "等高線地形圖", "全臺或單一縣市", {"title": "臺灣地形", **NO_SUBTITLE, "counties": PLAIN, "contours": {"show": True}}),
]


class UnknownTemplate(KeyError):
    """No template has that id."""


class NeedsPacks(Exception):
    """The template draws a data set the user has not added: its picture is not drawn without it."""


def offered(cat: catalog.Catalog, world_codes: list) -> list:
    """The templates that can be drawn here, each with its complete recipe and the data sets it needs
    (`geomaps.packs`), added or not. World maps need the world's data."""
    found = [{"id": key, "name": name, "note": note, "recipe": recipes.normalize(changes, cat, world_codes)}
             for key, name, note, changes in TEMPLATES if changes.get("base") != "world" or world_codes]
    return [{**t, "needs": packs.needs(t["recipe"])} for t in found]


def thumbnail_file(template: dict, folder: Path, version: str) -> Path:
    """Where a template's picture is kept. The name changes with the recipe, the program's version and the
    editions of the data sets it draws, so a picture is never shown for a template that has since changed."""
    editions = [packs.source_line(catalog.PACKS_FOLDER, pack) for pack in template.get("needs", [])]
    mark = hashlib.sha256(json.dumps([version, template["recipe"], *([editions] if editions else [])],
                                     ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]
    return folder / f"{template['id']}-{mark}.png"


def thumbnail(template_id: str, cat: catalog.Catalog, world_codes: list, folder: Path, version: str, draw=render.render,
              shipped: Path | None = None) -> Path:
    """The picture of a template: the one that came with the application (in `shipped`) if there is one, else
    drawn into `folder` the first time it is asked for. Raises UnknownTemplate, and NeedsPacks for a
    template whose data sets are not all added: no picture of the agencies' data comes with the program."""
    template = next((t for t in offered(cat, world_codes) if t["id"] == template_id), None)
    if template is None:
        raise UnknownTemplate(template_id)
    if not all(packs.available(catalog.PACKS_FOLDER, pack) for pack in template["needs"]):
        raise NeedsPacks(template_id)
    if shipped and thumbnail_file(template, shipped, version).exists():
        return thumbnail_file(template, shipped, version)
    file = thumbnail_file(template, folder, version)
    if not file.exists():
        folder.mkdir(parents=True, exist_ok=True)
        # The engine picks the format from the extension: the draft keeps it.
        with replaced(file, file.with_name(file.name + ".part.png")) as draft:
            draw(template["recipe"], draft, THUMBNAIL_DPI, cat)
    return file
