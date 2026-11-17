// TWD97 TM2 zone 121 (EPSG:3826) to and from longitude and latitude, after Snyder (1987): the same sums as
// geomaps/tm.py. The map of Taiwan is drawn in this projection, so with these the page can tell which place
// on the ground a point of the sheet is, and the other way about.
const A = 6378137.0;
const F = 1 / 298.257222101;                  // GRS 80
const K0 = 0.9999;
const LON0 = 121 * Math.PI / 180;
const FALSE_EASTING = 250000.0;
const E2 = F * (2 - F);
const E1 = (1 - Math.sqrt(1 - E2)) / (1 + Math.sqrt(1 - E2));
const EP2 = E2 / (1 - E2);

/** Forward projection (Snyder eq. 8-9, 8-10).
 * @param {number} lon @param {number} lat degrees
 * @returns {[number, number]} easting and northing, metres */
export function fromLonLat(lon, lat) {
  const [phi, lam] = [lat * Math.PI / 180, lon * Math.PI / 180];
  const [sin, cos, tan] = [Math.sin(phi), Math.cos(phi), Math.tan(phi)];
  const n = A / Math.sqrt(1 - E2 * sin ** 2);
  const [t, c, a] = [tan ** 2, EP2 * cos ** 2, (lam - LON0) * cos];
  const m = A * ((1 - E2 / 4 - 3 * E2 ** 2 / 64 - 5 * E2 ** 3 / 256) * phi
    - (3 * E2 / 8 + 3 * E2 ** 2 / 32 + 45 * E2 ** 3 / 1024) * Math.sin(2 * phi)
    + (15 * E2 ** 2 / 256 + 45 * E2 ** 3 / 1024) * Math.sin(4 * phi)
    - (35 * E2 ** 3 / 3072) * Math.sin(6 * phi));
  const x = K0 * n * (a + (1 - t + c) * a ** 3 / 6 + (5 - 18 * t + t ** 2 + 72 * c - 58 * EP2) * a ** 5 / 120);
  const y = K0 * (m + n * tan * (a ** 2 / 2 + (5 - t + 9 * c + 4 * c ** 2) * a ** 4 / 24
    + (61 - 58 * t + t ** 2 + 600 * c - 330 * EP2) * a ** 6 / 720));
  return [x + FALSE_EASTING, y];
}

/** Inverse projection (Snyder eq. 8-17 to 8-25), degrees rounded to about 0.1 m.
 * @param {number} x easting @param {number} y northing, metres
 * @returns {[number, number]} longitude and latitude, degrees */
export function toLonLat(x, y) {
  const mu = (y / K0) / (A * (1 - E2 / 4 - 3 * E2 ** 2 / 64 - 5 * E2 ** 3 / 256));
  const phi1 = mu + (3 * E1 / 2 - 27 * E1 ** 3 / 32) * Math.sin(2 * mu)
    + (21 * E1 ** 2 / 16 - 55 * E1 ** 4 / 32) * Math.sin(4 * mu)
    + (151 * E1 ** 3 / 96) * Math.sin(6 * mu) + (1097 * E1 ** 4 / 512) * Math.sin(8 * mu);
  const [sin1, cos1, tan1] = [Math.sin(phi1), Math.cos(phi1), Math.tan(phi1)];
  const [c1, t1] = [EP2 * cos1 ** 2, tan1 ** 2];
  const n1 = A / Math.sqrt(1 - E2 * sin1 ** 2);
  const r1 = A * (1 - E2) / (1 - E2 * sin1 ** 2) ** 1.5;
  const d = (x - FALSE_EASTING) / (n1 * K0);
  const lat = phi1 - (n1 * tan1 / r1) * (d ** 2 / 2 - (5 + 3 * t1 + 10 * c1 - 4 * c1 ** 2 - 9 * EP2) * d ** 4 / 24
    + (61 + 90 * t1 + 298 * c1 + 45 * t1 ** 2 - 252 * EP2 - 3 * c1 ** 2) * d ** 6 / 720);
  const lon = LON0 + (d - (1 + 2 * t1 + c1) * d ** 3 / 6
    + (5 - 2 * c1 + 28 * t1 - 3 * c1 ** 2 + 8 * EP2 + 24 * t1 ** 2) * d ** 5 / 120) / cos1;
  const round = (degrees) => Math.round(degrees * 1e6) / 1e6;
  return [round(lon * 180 / Math.PI), round(lat * 180 / Math.PI)];
}
