"""Where to put a feature's name so it stays inside the part of the map being shown.

The engine labels a feature at a point of the whole feature. Once the map is zoomed or cropped that
point is often outside the frame and the name vanishes. Here the feature is cut to the visible
rectangle first: an area's name goes to the roomiest spot of what is left, a line's name to the
middle of its longest visible stretch. Every named layer goes through `label_points`: counties and
rivers now, railways and the like when they are added.
"""
from __future__ import annotations

MAX_RING_POINTS = 240                         # rings are thinned to about this many points before the search
GRID = 28                                     # candidate points per side of the visible part's bounding box
MIN_SHARE = 0.0004                            # a visible area smaller than this share of the view is not named
MIN_LINE_SHARE = 0.04                         # nor a visible line shorter than this share of the view's diagonal


def thin(ring: list, limit: int = MAX_RING_POINTS) -> list:
    """Every nth point of a ring, keeping its ends, so later work does not grow with the coastline's detail."""
    step = max(1, len(ring) // limit)
    return ring[::step] if step > 1 else ring


def clip(ring: list, rect: tuple) -> list:
    """The part of a ring inside rect (west, south, east, north), by Sutherland-Hodgman."""
    west, south, east, north = rect
    edges = [(0, west, True), (0, east, False), (1, south, True), (1, north, False)]
    points = ring
    for axis, bound, keep_greater in edges:
        if not points:
            return []
        out, previous = [], points[-1]
        for current in points:
            inside_c = current[axis] >= bound if keep_greater else current[axis] <= bound
            inside_p = previous[axis] >= bound if keep_greater else previous[axis] <= bound
            if inside_c != inside_p:
                t = (bound - previous[axis]) / (current[axis] - previous[axis])
                out.append([previous[0] + t * (current[0] - previous[0]), previous[1] + t * (current[1] - previous[1])])
            if inside_c:
                out.append(current)
            previous = current
        points = out
    return points


def area(ring: list) -> float:
    """Unsigned area in square degrees (shoelace); enough to compare parts with each other."""
    total = sum(ring[i - 1][0] * ring[i][1] - ring[i][0] * ring[i - 1][1] for i in range(len(ring)))
    return abs(total) / 2


def contains(ring: list, x: float, y: float) -> bool:
    """Even-odd test of a point against one ring."""
    inside, previous = False, ring[-1]
    for current in ring:
        if (current[1] > y) != (previous[1] > y) and \
                x < (previous[0] - current[0]) * (y - current[1]) / (previous[1] - current[1]) + current[0]:
            inside = not inside
        previous = current
    return inside


def edge_distance_squared(rings: list, x: float, y: float) -> float:
    """Squared distance from a point to the nearest edge of any ring."""
    best = float("inf")
    for ring in rings:
        ax, ay = ring[-1]
        for bx, by in ring:
            dx, dy = bx - ax, by - ay
            length = dx * dx + dy * dy
            t = 0.0 if length == 0 else max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / length))
            px, py = ax + t * dx - x, ay + t * dy - y
            best = min(best, px * px + py * py)
            ax, ay = bx, by
    return best


def roomiest_point(outer: list, holes: list) -> list:
    """The candidate point inside the polygon that is farthest from its edges, so a name has room."""
    xs, ys = [p[0] for p in outer], [p[1] for p in outer]
    west, south, east, north = min(xs), min(ys), max(xs), max(ys)
    rings, best, best_distance = [outer, *holes], None, 0.0
    for i in range(GRID):
        x = west + (i + 0.5) * (east - west) / GRID
        for j in range(GRID):
            y = south + (j + 0.5) * (north - south) / GRID
            if not contains(outer, x, y) or any(contains(hole, x, y) for hole in holes):
                continue
            distance = edge_distance_squared(rings, x, y)
            if distance > best_distance:
                best, best_distance = [x, y], distance
    if best is None:
        # Thinner than the grid, as a river's channel is: the ring's own point nearest its middle is on it.
        cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)
        best = list(min(outer, key=lambda p: (p[0] - cx) ** 2 + (p[1] - cy) ** 2))
    return best


def visible_point(polygons: list, rect: tuple) -> list | None:
    """A point for the name of a multipolygon within rect, or None when too little of it shows."""
    placed = place_area(polygons, rect)
    return placed[0] if placed else None


def place_area(polygons: list, rect: tuple) -> tuple | None:
    """(point, visible share of the view) for a multipolygon's name, or None when too little of it shows.

    `polygons` is GeoJSON MultiPolygon coordinates. The largest visible part carries the name.
    """
    west, south, east, north = rect
    view_area = (east - west) * (north - south)
    largest, largest_area = None, 0.0
    for polygon in polygons:
        outer = clip(thin(polygon[0]), rect)
        size = area(outer) if len(outer) >= 3 else 0.0
        if size > largest_area:
            largest, largest_area = (outer, polygon[1:]), size
    if largest is None or largest_area < view_area * MIN_SHARE:
        return None
    outer, holes = largest
    clipped_holes = [h for h in (clip(thin(hole), rect) for hole in holes) if len(h) >= 3]
    return roomiest_point(outer, clipped_holes), largest_area / view_area


def clip_segment(a: list, b: list, rect: tuple) -> tuple | None:
    """The part of segment a-b inside rect, by Liang-Barsky; None when it misses."""
    west, south, east, north = rect
    dx, dy, t0, t1 = b[0] - a[0], b[1] - a[1], 0.0, 1.0
    for p, q in ((-dx, a[0] - west), (dx, east - a[0]), (-dy, a[1] - south), (dy, north - a[1])):
        if p == 0:
            if q < 0:
                return None
            continue
        t = q / p
        if p < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return None
    return [a[0] + t0 * dx, a[1] + t0 * dy], [a[0] + t1 * dx, a[1] + t1 * dy]


def visible_runs(line: list, rect: tuple) -> list:
    """The stretches of a line inside rect, each a list of points."""
    runs, current = [], []
    for a, b in zip(line, line[1:]):
        piece = clip_segment(a, b, rect)
        if piece is None:
            if current:
                runs.append(current)
            current = []
            continue
        start, end = piece
        if current and current[-1] == start:
            current.append(end)
        else:
            if current:
                runs.append(current)
            current = [start, end]
    return [*runs, current] if current else runs


def length(points: list) -> float:
    return sum(((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5 for a, b in zip(points, points[1:]))


def midpoint(points: list) -> list:
    """The point halfway along a line."""
    remaining = length(points) / 2
    for a, b in zip(points, points[1:]):
        step = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5
        if step >= remaining and step > 0:
            t = remaining / step
            return [a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])]
        remaining -= step
    return list(points[-1])


def visible_line_point(lines: list, rect: tuple) -> list | None:
    """A point for the name of a multi-line within rect: the middle of its longest visible stretch."""
    placed = place_line(lines, rect)
    return placed[0] if placed else None


def place_line(lines: list, rect: tuple) -> tuple | None:
    """(point, visible length as a share of the view's diagonal) for a multi-line's name, or None."""
    west, south, east, north = rect
    diagonal = ((east - west) ** 2 + (north - south) ** 2) ** 0.5
    runs = [run for line in lines for run in visible_runs(line, rect)]
    longest = max(runs, key=length, default=None)
    if longest is None or length(longest) < diagonal * MIN_LINE_SHARE:
        return None
    return midpoint(longest), length(longest) / diagonal


def place(geometry: dict, rect: tuple) -> tuple | None:
    """(point, how much of the feature shows) for a feature's name within rect, by its geometry type."""
    kind, coordinates = geometry["type"], geometry["coordinates"]
    if kind == "Polygon":
        return place_area([coordinates], rect)
    if kind == "MultiPolygon":
        return place_area(coordinates, rect)
    if kind == "LineString":
        return place_line([coordinates], rect)
    if kind == "MultiLineString":
        return place_line(coordinates, rect)
    return None


def feature_point(geometry: dict, rect: tuple) -> list | None:
    """Where a feature's name goes within rect; None when too little of it shows."""
    placed = place(geometry, rect)
    return placed[0] if placed else None


def recentre(features: list, centre: float) -> list:
    """Features with longitudes moved into centre ± 180, for a world map centred away from Greenwich.

    A polygon part or line that would straddle the map's seam (it spans more than 180° once moved) is
    dropped: it is drawn in two pieces on such a map and has no single place for a name.
    """
    def moved(ring: list) -> list:
        return [[(x - centre + 180) % 360 - 180 + centre, y] for x, y in ring]

    def whole(ring: list) -> bool:
        xs = [x for x, _ in ring]
        return max(xs) - min(xs) <= 180

    out = []
    for feature in features:
        kind, coordinates = feature["geometry"]["type"], feature["geometry"]["coordinates"]
        if kind in ("Polygon", "MultiPolygon"):
            polygons = [coordinates] if kind == "Polygon" else coordinates
            parts = [[moved(ring) for ring in polygon] for polygon in polygons]
            parts = [part for part in parts if whole(part[0])]
            geometry = {"type": "MultiPolygon", "coordinates": parts}
        elif kind in ("LineString", "MultiLineString"):
            lines = [moved(line) for line in ([coordinates] if kind == "LineString" else coordinates)]
            geometry = {"type": "MultiLineString", "coordinates": [line for line in lines if whole(line)]}
        else:
            continue
        if geometry["coordinates"]:
            out.append({**feature, "geometry": geometry})
    return out


def label_points(features: list, rect: tuple, fields: tuple = ("LABEL", "NUM"), gap: float = 0.0) -> dict:
    """A GeoJSON collection of points, one per feature with a visible part, carrying the name fields.

    `gap` keeps names apart: a share of the view's diagonal within which a second name is dropped.
    The feature showing more of itself wins, so a long contour keeps its height and a scrap beside
    it does not. Layers with many features of the same name, contours above all, need this.
    """
    west, south, east, north = rect
    reach = (gap * ((east - west) ** 2 + (north - south) ** 2) ** 0.5) ** 2
    candidates = []
    for feature in features:
        placed = place(feature["geometry"], rect)
        if placed:
            candidates.append((placed[1], placed[0], feature["properties"]))
    points, kept = [], []
    for _, point, properties in sorted(candidates, key=lambda c: c[0], reverse=True):
        if reach and any((point[0] - x) ** 2 + (point[1] - y) ** 2 < reach for x, y in kept):
            continue
        kept.append(point)
        longitude = (point[0] + 180) % 360 - 180               # back from a recentred map's longitudes
        points.append({"type": "Feature", "properties": {name: properties.get(name, "") for name in fields},
                       "geometry": {"type": "Point", "coordinates": [round(longitude, 6), round(point[1], 6)]}})
    return {"type": "FeatureCollection", "features": points}
