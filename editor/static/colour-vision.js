// How colours look to the colour-blind, and whether a palette's classes stay apart for them. The simulation is
// Machado, Oliveira & Fernandes (2009) at full severity, in linear RGB; differences are CIE76 ΔE in Lab.
// index.html carries the same matrices as SVG filters, for the preview on screen.

export const VISIONS = {
  protan: [0.152286, 1.052583, -0.204868, 0.114503, 0.786281, 0.099216, -0.003882, -0.048116, 1.051998],
  deutan: [0.367322, 0.860646, -0.227968, 0.280085, 0.672501, 0.047413, -0.011820, 0.042940, 0.968881],
  tritan: [1.255528, -0.076749, -0.178779, -0.078411, 0.930809, 0.147602, 0.004733, 0.691367, 0.303900],
};
export const APART = 10;         // ΔE between neighbouring classes below which they are taken for one another

const linear = (c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
const rgbOf = (hex) => [1, 3, 5].map((at) => linear(parseInt(hex.slice(at, at + 2), 16) / 255));

/** A colour (#rrggbb) as seen with one of `VISIONS`, or as it is: linear RGB. */
export function seen(hex, vision = null) {
  const rgb = rgbOf(hex);
  if (!vision) return rgb;
  const m = VISIONS[vision];
  return [0, 3, 6].map((row) => Math.min(1, Math.max(0, m[row] * rgb[0] + m[row + 1] * rgb[1] + m[row + 2] * rgb[2])));
}

function lab([r, g, b]) {
  const xyz = [0.4124 * r + 0.3576 * g + 0.1805 * b, 0.2126 * r + 0.7152 * g + 0.0722 * b, 0.0193 * r + 0.1192 * g + 0.9505 * b];
  const [x, y, z] = [xyz[0] / 0.95047, xyz[1], xyz[2] / 1.08883].map((t) => (t > 216 / 24389 ? Math.cbrt(t) : (24389 / 27 * t + 16) / 116));
  return [116 * y - 16, 500 * (x - y), 200 * (y - z)];
}

/** How far apart two colours (#rrggbb) look, with one of `VISIONS` or as they are. */
export function difference(a, b, vision = null) {
  const [p, q] = [lab(seen(a, vision)), lab(seen(b, vision))];
  return Math.hypot(p[0] - q[0], p[1] - q[1], p[2] - q[2]);
}

/** The neighbouring classes of a palette (lightest first) that red-green colour-blind eyes take for one another:
 * [[class, class + 1, vision]], numbered from 1. None means the palette is safe for them. */
export function confused(colours) {
  const out = [];
  for (const vision of ["protan", "deutan"]) {
    colours.slice(1).forEach((colour, at) => {
      if (difference(colours[at], colour, vision) < APART && !out.some(([a]) => a === at + 1)) out.push([at + 1, at + 2, vision]);
    });
  }
  return out.sort((x, y) => x[0] - y[0]);
}
