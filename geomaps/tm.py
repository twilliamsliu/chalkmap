"""TWD97 TM2 zone 121 (EPSG:3826) to and from longitude and latitude, after Snyder (1987).

The elevation data is in this projection and the engine wants degrees, so contours are converted here.
"""
from __future__ import annotations

import math

A, F = 6378137.0, 1 / 298.257222101           # GRS 80
K0, LON0, FALSE_EASTING = 0.9999, math.radians(121.0), 250000.0
E2 = F * (2 - F)
E1 = (1 - math.sqrt(1 - E2)) / (1 + math.sqrt(1 - E2))
EP2 = E2 / (1 - E2)
EPSG = 3826                                     # this grid's code: TWD97 TM2 zone 121
EARTH_RADIUS = 6371000.0                       # for rough distances on a sphere


def to_lon_lat(x: float, y: float) -> list:
    """Inverse projection (Snyder eq. 8-17 to 8-25), degrees rounded to about 0.1 m."""
    mu = (y / K0) / (A * (1 - E2 / 4 - 3 * E2 ** 2 / 64 - 5 * E2 ** 3 / 256))
    phi1 = (mu + (3 * E1 / 2 - 27 * E1 ** 3 / 32) * math.sin(2 * mu)
            + (21 * E1 ** 2 / 16 - 55 * E1 ** 4 / 32) * math.sin(4 * mu)
            + (151 * E1 ** 3 / 96) * math.sin(6 * mu) + (1097 * E1 ** 4 / 512) * math.sin(8 * mu))
    sin1, cos1, tan1 = math.sin(phi1), math.cos(phi1), math.tan(phi1)
    c1, t1 = EP2 * cos1 ** 2, tan1 ** 2
    n1 = A / math.sqrt(1 - E2 * sin1 ** 2)
    r1 = A * (1 - E2) / (1 - E2 * sin1 ** 2) ** 1.5
    d = (x - FALSE_EASTING) / (n1 * K0)
    lat = phi1 - (n1 * tan1 / r1) * (
        d ** 2 / 2 - (5 + 3 * t1 + 10 * c1 - 4 * c1 ** 2 - 9 * EP2) * d ** 4 / 24
        + (61 + 90 * t1 + 298 * c1 + 45 * t1 ** 2 - 252 * EP2 - 3 * c1 ** 2) * d ** 6 / 720)
    lon = LON0 + (d - (1 + 2 * t1 + c1) * d ** 3 / 6
                  + (5 - 2 * c1 + 28 * t1 - 3 * c1 ** 2 + 8 * EP2 + 24 * t1 ** 2) * d ** 5 / 120) / cos1
    return [round(math.degrees(lon), 6), round(math.degrees(lat), 6)]


def from_lon_lat(lon: float, lat: float) -> tuple:
    """Forward projection (Snyder eq. 8-9, 8-10), metres."""
    phi, lam = math.radians(lat), math.radians(lon)
    sin, cos, tan = math.sin(phi), math.cos(phi), math.tan(phi)
    n = A / math.sqrt(1 - E2 * sin ** 2)
    t, c, a = tan ** 2, EP2 * cos ** 2, (lam - LON0) * cos
    m = A * ((1 - E2 / 4 - 3 * E2 ** 2 / 64 - 5 * E2 ** 3 / 256) * phi
             - (3 * E2 / 8 + 3 * E2 ** 2 / 32 + 45 * E2 ** 3 / 1024) * math.sin(2 * phi)
             + (15 * E2 ** 2 / 256 + 45 * E2 ** 3 / 1024) * math.sin(4 * phi)
             - (35 * E2 ** 3 / 3072) * math.sin(6 * phi))
    x = K0 * n * (a + (1 - t + c) * a ** 3 / 6 + (5 - 18 * t + t ** 2 + 72 * c - 58 * EP2) * a ** 5 / 120)
    y = K0 * (m + n * tan * (a ** 2 / 2 + (5 - t + 9 * c + 4 * c ** 2) * a ** 4 / 24
                             + (61 - 58 * t + t ** 2 + 600 * c - 330 * EP2) * a ** 6 / 720))
    return x + FALSE_EASTING, y


def metres_per_degree(lat: float) -> tuple:
    """Metres in one degree of longitude and of latitude at this latitude, on a sphere."""
    one = math.radians(1) * EARTH_RADIUS
    return one * math.cos(math.radians(lat)), one
