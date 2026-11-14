"""Latitude and longitude lines as map data, for projections the engine draws no graticule in.

The engine's own graticule only appears where meridians and parallels are straight. On a world map in
Robinson or Equal Earth they curve, so the lines are made here as ordinary line features and the engine
projects them like any other layer.
"""
from __future__ import annotations

STEPS = [1, 2, 5, 10, 15, 30]                 # degrees between lines
MAX_LINES = 12                                # across the width of the view
VERTEX_STEP = 2                               # degrees between a line's points, so it follows the projection's curves
POLAR_LIMIT = 85                              # meridians stop short of the poles, where they would bunch
SEAM_GAP = 0.01                               # degrees kept clear of the map's edge


def step_for(span: float) -> int:
    """The spacing that puts at most MAX_LINES meridians across `span` degrees of longitude."""
    return next((s for s in STEPS if span / s <= MAX_LINES), STEPS[-1])


def wrap(lon: float) -> float:
    return (lon + 180) % 360 - 180


def meridians(step: int, seam: float) -> list:
    """Lines of longitude, leaving out one that would lie on the map's seam."""
    lats = list(range(-POLAR_LIMIT, POLAR_LIMIT + 1, VERTEX_STEP)) + [POLAR_LIMIT]
    return [[[lon, lat] for lat in sorted(set(lats))] for lon in range(-180, 180, step) if abs(wrap(lon - seam)) > SEAM_GAP]


def parallels(step: int, seam: float) -> list:
    """Lines of latitude, each running from the seam round to the seam and broken where longitude wraps."""
    lines = []
    for lat in range(-90 + step, 90, step):
        if abs(lat) > POLAR_LIMIT:
            continue
        run = []
        lon = seam + SEAM_GAP
        while lon <= seam + 360 - SEAM_GAP:
            point = [round(wrap(lon), 4), lat]
            if run and abs(point[0] - run[-1][0]) > 180:    # crossed the 180th meridian: start a new piece
                lines.append(run)
                run = []
            run.append(point)
            lon += VERTEX_STEP
        if len(run) > 1:
            lines.append(run)
    return lines


def collection(step: int, middle: float) -> dict:
    """A GeoJSON collection of graticule lines for a map centred on longitude `middle`."""
    seam = wrap(middle + 180)
    features = [{"type": "Feature", "properties": {"KIND": kind}, "geometry": {"type": "LineString", "coordinates": line}}
                for kind, lines in (("meridian", meridians(step, seam)), ("parallel", parallels(step, seam))) for line in lines]
    return {"type": "FeatureCollection", "features": features}
