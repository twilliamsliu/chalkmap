"""County outlines as the page sees them: where each county lies on the sheet, in millimetres.

The preview is one picture, so the page cannot tell which county the pointer is over. Given these it can.
The map of Taiwan is drawn in TWD97 TM2, which `tm` converts to exactly, so the outlines land on the
picture's own borders. World maps are drawn in projections this module does not know: they get none.
"""
from __future__ import annotations

from . import sheet, tm

TOLERANCE = 0.0002                             # degrees, about 20 m: finer than a pixel until a map is zoomed far in
VERSION = 2                                    # raise when what is kept of a county changes: holes are kept since 2
MIN_POINTS = 4                                 # a ring: three corners and the first again


def simplify(points: list, tolerance: float) -> list:
    """`points` with those left out that lie within `tolerance` of the line through their kept neighbours (Douglas-Peucker)."""
    if len(points) < 3:
        return list(points)
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    spans = [(0, len(points) - 1)]
    while spans:
        first, last = spans.pop()
        (ax, ay), (bx, by) = points[first], points[last]
        dx, dy = bx - ax, by - ay
        length = (dx * dx + dy * dy) ** 0.5
        far, at = 0.0, None
        for index in range(first + 1, last):
            px, py = points[index]
            off = abs(dx * (ay - py) - dy * (ax - px)) / length if length else ((px - ax) ** 2 + (py - ay) ** 2) ** 0.5
            if off > far:
                far, at = off, index
        if at is not None and far > tolerance:
            keep[at] = True
            spans += [(first, at), (at, last)]
    return [point for point, kept in zip(points, keep) if kept]


def rings_of(geometry: dict) -> list:
    """Every ring of a Polygon or MultiPolygon, holes included: the page fills by the even-odd rule, so a
    hole (another county enclosed by this one, as 臺北市 is by 新北市) is not this county."""
    polygons = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"] if geometry["type"] == "MultiPolygon" else []
    return [ring for polygon in polygons for ring in polygon]


def simplified(features: list, tolerance: float = TOLERANCE) -> list:
    """Each county once, as {"name", "label", "rings"}: its rings in longitude and latitude, thinned out."""
    found = {}
    for feature in features:
        properties = feature["properties"]
        entry = found.setdefault(properties["COUNTYNAME"], {"name": properties["COUNTYNAME"], "rings": []})
        for ring in rings_of(feature["geometry"]):
            thin = simplify([[point[0], point[1]] for point in ring], tolerance)
            if len(thin) >= MIN_POINTS:
                entry["rings"].append(thin)
    return [entry for entry in found.values() if entry["rings"]]


def on_page(counties: list, view: sheet.View, frame: sheet.Rect) -> list:
    """The counties' rings in millimetres from the page's top left, at this view in this frame.

    Rings wholly outside the frame are left out, and counties with none left.
    """
    east0, north0 = tm.from_lon_lat(*view.center)
    per_metre = 1000 / view.scale
    middle_x, middle_y = frame.x + frame.w / 2, frame.y + frame.h / 2
    out = []
    for county in counties:
        rings = []
        for ring in county["rings"]:
            placed = []
            for lon, lat in ring:
                east, north = tm.from_lon_lat(lon, lat)
                placed.append([round(middle_x + (east - east0) * per_metre, 2), round(middle_y - (north - north0) * per_metre, 2)])
            xs, ys = [p[0] for p in placed], [p[1] for p in placed]
            if max(xs) >= frame.x and min(xs) <= frame.x + frame.w and max(ys) >= frame.y and min(ys) <= frame.y + frame.h:
                rings.append(placed)
        if rings:
            out.append({"name": county["name"], "rings": rings})
    return out
