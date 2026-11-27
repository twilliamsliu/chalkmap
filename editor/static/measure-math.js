// The sums of measuring on a map of Taiwan: points of the sheet as metres on the ground, the length of a line
// through them and the area inside a ring of them, and how each is said. Nothing here touches the page.
//
// The map is drawn in TWD97 TM2 (EPSG:3826), whose metres are the ground's to within a thousandth across
// Taiwan (the scale factor is 0.9999 on the central meridian and grows away from it): good enough for a
// first estimate in class, which is all this is offered as.

/** A point of the sheet (millimetres) as TM2 metres. `on` is notes.js `ground`: {frame, scale, east, north}.
 * @param {number[]} point @param {{frame: object, scale: number, east: number, north: number}} on
 * @returns {[number, number]} */
export function toGround([x, y], on) {
  const perMm = on.scale / 1000;
  return [on.east + (x - on.frame.x - on.frame.w / 2) * perMm, on.north - (y - on.frame.y - on.frame.h / 2) * perMm];
}

/** TM2 metres as a point of the sheet, in millimetres. */
export function toSheet([east, north], on) {
  const perMm = on.scale / 1000;
  return [on.frame.x + on.frame.w / 2 + (east - on.east) / perMm, on.frame.y + on.frame.h / 2 - (north - on.north) / perMm];
}

/** Metres along a line through the points, in order. */
export function pathLength(points) {
  let total = 0;
  for (let at = 1; at < points.length; at += 1) total += Math.hypot(points[at][0] - points[at - 1][0], points[at][1] - points[at - 1][1]);
  return total;
}

/** Square metres inside the ring the points make, closed back to the first (the shoelace formula). A ring that
 * crosses itself counts its loops against each other: the page draws what was clicked, so that can be seen. */
export function ringArea(points) {
  if (points.length < 3) return 0;
  let twice = 0;
  for (let at = 0; at < points.length; at += 1) {
    const [x1, y1] = points[at];
    const [x2, y2] = points[(at + 1) % points.length];
    twice += x1 * y2 - x2 * y1;
  }
  return Math.abs(twice) / 2;
}

const fixed = (value, places) => value.toLocaleString("zh-TW", { minimumFractionDigits: places, maximumFractionDigits: places });

/** A length as it is said: metres under a kilometre, else kilometres to a tenth (whole ones from a hundred). */
export function sayLength(metres) {
  if (metres < 1000) return `${fixed(Math.round(metres), 0)} 公尺`;
  const km = metres / 1000;
  return `${fixed(km, km >= 100 ? 0 : 1)} 公里`;
}

/** An area as it is said: hectares under a square kilometre, else square kilometres. */
export function sayArea(squareMetres) {
  const km2 = squareMetres / 1e6;
  if (km2 < 1) return `${fixed(squareMetres / 1e4, 1)} 公頃`;
  return `${fixed(km2, km2 >= 100 ? 0 : 1)} 平方公里`;
}
