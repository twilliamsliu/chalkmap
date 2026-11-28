"""Draws a recipe to a file."""
from __future__ import annotations

from pathlib import Path

from . import catalog, engine, packs, recipe as recipes, translate

PREVIEW_DPI, EXPORT_DPI = 150, 300
# What the editor offers: dots per inch, and what to call each.
PREVIEW_CHOICES = {80: "草稿（最快）", 110: "標準", 150: "清楚", 200: "精細（較慢）"}
EXPORT_CHOICES = {150: "150 dpi（螢幕、投影片）", 300: "300 dpi（一般印刷）", 600: "600 dpi（精細印刷）"}
MAX_PIXELS = 60_000_000                        # a larger picture can exhaust the engine's memory
MM_PER_INCH = 25.4
STAGE_DRAWING = "繪圖中"


class ResolutionError(ValueError):
    """The resolution asked for is not offered, or makes too large a picture for the page."""


def check_resolution(dpi, choices: dict, page: dict, vector: bool = False) -> int:
    """`dpi` if it is one of `choices` and the page drawn at it stays within MAX_PIXELS.

    A PDF is vector: its resolution only applies to pictures inside it, so its size is not checked.
    """
    if not isinstance(dpi, int) or isinstance(dpi, bool) or dpi not in choices:     # a list or object from the page cannot be looked up
        raise ResolutionError(f"解析度要是 {'、'.join(str(c) for c in choices)} 其中之一")
    pixels = (page["width"] / MM_PER_INCH * dpi) * (page["height"] / MM_PER_INCH * dpi)
    if not vector and pixels > MAX_PIXELS:
        raise ResolutionError(f"這個紙張大小用 {dpi} dpi 會超過 {MAX_PIXELS // 1_000_000} 百萬像素，請選低一點的解析度，或改匯出 PDF")
    return dpi


def render(given: dict, out: Path, dpi: int, cat: catalog.Catalog | None = None, canvas: tuple | None = None) -> dict:
    """Draws the recipe to `out` (.png or .pdf). Returns {"recipe": normalized, "meta": ..., "notes": [...]}.

    A layer whose data set the teacher has not added is left out of the drawing, and named in the meta's
    "missingPacks"; the recipe given back keeps it, so it is drawn again once the data set is added.
    Raises RecipeError for a recipe that cannot be drawn and EngineError when the engine fails.
    """
    cat = cat or catalog.load()
    normalized = recipes.normalize(given, cat, catalog.load_world().codes if catalog.WORLD_FILE.exists() else [])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.unlink(missing_ok=True)
    drawn, missing = packs.drawable(normalized, catalog.PACKS_FOLDER, catalog.CARRIED_FOLDER)
    job = translate.build(drawn, cat, out, dpi, canvas)
    job.meta["missingPacks"] = missing
    engine.stage(STAGE_DRAWING)
    notes = engine.run(job.data, job.commands)
    if not out.exists():
        raise engine.EngineError("引擎沒有產生圖檔")
    return {"recipe": normalized, "meta": job.meta, "notes": notes}
