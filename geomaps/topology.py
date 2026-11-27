"""Polygons thinned out without opening gaps between neighbours.

Thinning each polygon on its own moves a border two neighbours share differently on each side, and leaves
slivers and gaps along it. Here every ring is cut where the set of polygons on its edges changes (where
three meet, or a shared border meets the coast), each piece is thinned once (Douglas–Peucker, keeping its
ends), and both neighbours take the same thinned piece. Used when the data is prepared, not when drawing.

Shared borders must be made of the same points on both sides, as the agencies' boundary files are.
"""
from __future__ import annotations

PRECISION = 7                                 # decimal places a point is known by (about a centimetre in degrees)


def _key(point: list) -> tuple:
    return round(point[0], PRECISION), round(point[1], PRECISION)


def _edge(a: tuple, b: tuple) -> tuple:
    return (a, b) if a < b else (b, a)


def _perpendicular(point: tuple, start: tuple, end: tuple) -> float:
    """The distance of `point` from the line through `start` and `end` (from `start` when they are the same)."""
    (x, y), (x1, y1), (x2, y2) = point, start, end
    dx, dy = x2 - x1, y2 - y1
    if dx == 0 and dy == 0:
        return ((x - x1) ** 2 + (y - y1) ** 2) ** 0.5
    return abs(dy * x - dx * y + x2 * y1 - y2 * x1) / (dx * dx + dy * dy) ** 0.5


def douglas_peucker(points: list, tolerance: float) -> list:
    """The points kept of an open line: its ends, and those further than `tolerance` from the line kept."""
    if len(points) < 3:
        return list(points)
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        first, last = stack.pop()
        far, at = 0.0, None
        for index in range(first + 1, last):
            distance = _perpendicular(points[index], points[first], points[last])
            if distance > far:
                far, at = distance, index
        if at is not None and far > tolerance:
            keep[at] = True
            stack += [(first, at), (at, last)]
    return [p for p, kept in zip(points, keep) if kept]


def _rings(geometry: dict) -> list:
    polygons = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
    return [[[_key(p) for p in ring] for ring in polygon] for polygon in polygons]


def _users(features: list) -> dict:
    """For each edge, the rings that run along it."""
    users: dict = {}
    for f_index, feature in enumerate(features):
        for p_index, polygon in enumerate(_rings(feature["geometry"])):
            for r_index, ring in enumerate(polygon):
                for a, b in zip(ring, ring[1:]):
                    users.setdefault(_edge(a, b), set()).add((f_index, p_index, r_index))
    return users


def _nodes(ring: list, users: dict) -> list:
    """The places along a closed ring (indices, first point = last) where the rings beside it change."""
    edges = [frozenset(users[_edge(a, b)]) for a, b in zip(ring, ring[1:])]
    return [i for i in range(len(edges)) if edges[i] != edges[i - 1]]


def _thin_closed(ring: list, tolerance: float) -> list:
    """A whole closed ring thinned: cut at its first point and at the point furthest from it."""
    far = max(range(len(ring) - 1), key=lambda i: (ring[i][0] - ring[0][0]) ** 2 + (ring[i][1] - ring[0][1]) ** 2)
    if far == 0:
        return ring
    first = douglas_peucker(ring[:far + 1], tolerance)
    second = douglas_peucker(ring[far:], tolerance)
    return first + second[1:]


def _thin_alone(ring: list, done: dict, tolerance: float) -> list:
    """A ring with the same neighbours all round (an island, or an enclave and the hole it fills): started at
    its lowest point, so the enclave and the hole are thinned alike, whichever way each runs."""
    start = min(range(len(ring) - 1), key=lambda i: ring[i])
    opened = tuple(ring[start:-1] + ring[:start + 1])
    turned = (opened[0], *opened[-2:0:-1], opened[0])
    if turned in done:
        thinned = done[turned]
        return [thinned[0], *thinned[-2:0:-1], thinned[0]]
    done[opened] = done.get(opened) or _thin_closed(list(opened), tolerance)
    return done[opened]


def _thin_ring(ring: list, users: dict, done: dict, tolerance: float) -> list:
    """One closed ring thinned, its pieces shared with its neighbours taken from (or put in) `done`."""
    nodes = _nodes(ring, users)
    if not nodes:
        return _thin_alone(ring, done, tolerance)
    opened = ring[nodes[0]:-1] + ring[:nodes[0] + 1]        # starts and ends at the first node
    cuts = [n - nodes[0] for n in nodes] + [len(ring) - 1]
    out = [opened[0]]
    for start, end in zip(cuts, cuts[1:]):
        piece = opened[start:end + 1]
        forward = tuple(piece)
        if forward in done:
            thinned = done[forward]
        elif forward[::-1] in done:
            thinned = done[forward[::-1]][::-1]
        else:
            thinned = douglas_peucker(piece, tolerance)
            done[forward] = thinned
        out += thinned[1:]
    return out


def _area(ring: list) -> float:
    return abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(ring, ring[1:]))) / 2


def _kept(ring: list, smallest: float) -> bool:
    return len(ring) >= 4 and _area(ring) > smallest


def simplify(features: list, tolerance: float, smallest: float = 0.0) -> list:
    """The features with their polygons thinned to `tolerance` (in the coordinates' units). A ring left with
    fewer than four points, or enclosing less than `smallest` (square units), is dropped; a polygon whose
    outer ring is dropped goes with it, and a feature with no polygon left is dropped."""
    users, done, out = _users(features), {}, []
    for feature in features:
        polygons = []
        for polygon in _rings(feature["geometry"]):
            rings = [_thin_ring(ring, users, done, tolerance) for ring in polygon]
            if not _kept(rings[0], smallest):
                continue
            polygons.append([[list(p) for p in r] for r in rings if _kept(r, smallest)])
        if polygons:
            out.append({**feature, "geometry": {"type": "MultiPolygon", "coordinates": polygons}})
    return out
