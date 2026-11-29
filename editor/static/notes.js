// Notes on the map (words, arrows, lines, boxes, ellipses) as the page handles them: making a new one, and
// working out where one lies once it has been dragged. Nothing here touches the page; annotate.js does that.
// A note is held where it points (geomaps/notes.py): on the map as longitude and latitude, or on the page in millimetres.
import { fromLonLat, toLonLat } from "./tm.js";

export const KINDS = [["text", "文字"], ["arrow", "箭頭"], ["line", "線"], ["box", "方框"], ["ellipse", "圓圈"]];
export const POINTS_OF = { text: ["at"], arrow: ["from", "to"], line: ["from", "to"], box: ["from", "to"], ellipse: ["from", "to"] };
export const MOST = 40;
export const TEXT_COLOUR = "#222222";
// How a text note looks when it is made: here, and for a measurement put on the map (measure.js).
export const TEXT_LOOK = { size: 11, colour: TEXT_COLOUR, backed: true, pad: 1.2, shade: 85 };
const SHAPE_COLOUR = "#c0392b";
const NEW_SPAN = [16, 10];     // millimetres across and down that a new arrow, line, box or ellipse takes
const STAGGER_MM = 4;          // each new note lies this far from where the last new one was put, so they do not hide one another
const SMALLEST_MM = 2;         // a box or ellipse dragged smaller than this stays this large

/** Whether a point of the sheet, in millimetres, is inside the map frame. */
export const inFrame = ([x, y], frame) => x >= frame.x && x <= frame.x + frame.w && y >= frame.y && y <= frame.y + frame.h;

/** What a map of Taiwan needs for points of the sheet to be told as places on the ground, or null when the
 * drawing on screen cannot say (a world map, or nothing drawn yet).
 * @param {{base: string}} recipe the recipe drawn
 * @param {{frame?: object, view?: {center: number[], scale: number}}} meta what the server said of the drawing
 * @returns {{frame: object, scale: number, east: number, north: number} | null} */
export function ground(recipe, meta) {
  if (recipe?.base !== "taiwan" || !meta?.frame || !meta?.view) return null;
  const [east, north] = fromLonLat(...meta.view.center);
  return { frame: meta.frame, scale: meta.view.scale, east, north };
}

/** A point of the sheet as longitude and latitude. */
export function toMap([x, y], on) {
  const perMm = on.scale / 1000;
  return toLonLat(on.east + (x - on.frame.x - on.frame.w / 2) * perMm, on.north - (y - on.frame.y - on.frame.h / 2) * perMm);
}

/** How a note with these points on the sheet is to be held: on the map when the map can say where they are and
 * all of the note is inside its frame, else on the page. One rule for every kind: what can be seen of it decides.
 * @param {number[][]} points millimetres
 * @param {object | null} on `ground`, with `canvas: true` when the drawing is the canvas
 * @param {number[][]} reach the corners of what the note takes of the sheet, when that is more than its points (a text's words about its one point)
 * @returns {{anchor: "map" | "page", points: number[][]}} */
export function held(points, on, reach = points) {
  // On the canvas there is no paper to hold a note to: a note there is held on the map, wherever it is dragged.
  if (on?.canvas || on && [...points, ...reach].every((point) => inFrame(point, on.frame))) return { anchor: "map", points: points.map((point) => toMap(point, on)) };
  return { anchor: "page", points: points.map(([x, y]) => [Math.round(x * 100) / 100, Math.round(y * 100) / 100]) };
}

// A note with its points replaced by these, given in millimetres of the sheet.
function withPoints(note, points, on, reach = points) {
  const kept = held(points, on, reach);
  return { ...note, anchor: kept.anchor, ...Object.fromEntries(POINTS_OF[note.type].map((name, at) => [name, kept.points[at]])) };
}

/** A new note of a kind in the middle of the map frame, a little off from the last so that several do not pile up.
 * @param {string} kind
 * @param {{x: number, y: number, w: number, h: number}} frame
 * @param {object | null} on `ground`
 * @param {number} count how many notes there are already */
export function newNote(kind, frame, on, count) {
  const shift = (count % 6) * STAGGER_MM;
  const [x, y] = [frame.x + frame.w / 2 + shift, frame.y + frame.h / 2 + shift];
  if (kind === "text") return withPoints({ type: "text", text: "文字", ...TEXT_LOOK, bold: false }, [[x, y]], on);
  const look = kind === "box" || kind === "ellipse" ? { filled: false } : {};
  const [across, down] = NEW_SPAN;
  // An arrow starts lower left and points up to the right, at the middle; the others are laid about the middle.
  const points = kind === "arrow" ? [[x - across, y + down], [x, y]] : [[x - across / 2, y - down / 2], [x + across / 2, y + down / 2]];
  return withPoints({ type: kind, colour: SHAPE_COLOUR, width: 1.2, ...look }, points, on);
}

/** A note after a drag. `points` are where it lay on the sheet (millimetres), `which` the part that was dragged:
 * "all" moves the whole note, a number moves that one of its points. A box or ellipse keeps a least size.
 * @param {object} note
 * @param {number[][]} points
 * @param {"all" | number} which
 * @param {number} dx @param {number} dy millimetres
 * @param {object | null} on `ground`
 * @param {{x: number, y: number, w: number, h: number} | null} box what the note took of the sheet before the drag: a text's words and backing */
export function dragged(note, points, which, dx, dy, on, box = null) {
  const moved = points.map(([x, y], at) => (which === "all" || which === at ? [x + dx, y + dy] : [x, y]));
  if ((note.type === "box" || note.type === "ellipse") && which !== "all") {
    const [fixed, free] = [moved[1 - which], moved[which]];
    const apart = (a, b) => (Math.abs(a - b) >= SMALLEST_MM ? a : b + (a >= b ? SMALLEST_MM : -SMALLEST_MM));
    moved[which] = [apart(free[0], fixed[0]), apart(free[1], fixed[1])];
  }
  // An arrow or line pulled down to nothing would be a speck with both handles on one spot: it stays as it was.
  const [[x1, y1], [x2, y2]] = moved.length === 2 ? moved : [[0, 0], [SMALLEST_MM, 0]];
  if (Math.hypot(x2 - x1, y2 - y1) < SMALLEST_MM) return note;
  // A text is all of its words, not the one point they are set about: with any of them over the frame's edge it is held on the page.
  const reach = note.type === "text" && box ? [[box.x + dx, box.y + dy], [box.x + box.w + dx, box.y + box.h + dy]] : moved;
  return withPoints(note, moved, on, reach);
}

/** Which box or ellipse a point of the sheet is in: the index of the smallest one the drawing shows there, or null.
 * Their insides are left to the map (it is moved by dragging there), so a click inside one is told apart here.
 * @param {{index: number, type: string, drawn: boolean, box: {x: number, y: number, w: number, h: number}}[]} places the server's word on the notes
 * @param {number[]} point millimetres */
export function under(places, [x, y]) {
  let found = null;
  for (const place of places) {
    if (!place.drawn || (place.type !== "box" && place.type !== "ellipse")) continue;
    const { x: left, y: top, w, h } = place.box;
    const inside = place.type === "box" ? x >= left && x <= left + w && y >= top && y <= top + h
      : ((x - left - w / 2) / (w / 2)) ** 2 + ((y - top - h / 2) / (h / 2)) ** 2 <= 1;
    if (inside && (!found || w * h < found.box.w * found.box.h)) found = place;
  }
  return found ? found.index : null;
}

/** The notes with the one at `index` replaced, or left out when `note` is null. */
export const withNote = (notes, index, note) => notes.flatMap((one, at) => (at !== index ? [one] : note ? [note] : []));

export const RADIUS_KM = [0.1, 500];     // the least and most a circle drawn by its radius may be

/** The radius on the ground, in kilometres, of an ellipse held on the map: half its larger side; null for any other note. */
export function radiusOf(note) {
  if (note.type !== "ellipse" || note.anchor !== "map") return null;
  const [[x1, y1], [x2, y2]] = [fromLonLat(...note.from), fromLonLat(...note.to)];
  return Math.round(Math.max(Math.abs(x2 - x1), Math.abs(y2 - y1)) / 2 / 10) / 100;
}

/** An ellipse held on the map made a circle of `km` on the ground about its middle (TM2 keeps shapes, so a circle
 * on the ground is a circle on the sheet). */
export function withRadius(note, km) {
  const r = Math.min(RADIUS_KM[1], Math.max(RADIUS_KM[0], km)) * 1000;
  const [[x1, y1], [x2, y2]] = [fromLonLat(...note.from), fromLonLat(...note.to)];
  const [cx, cy] = [(x1 + x2) / 2, (y1 + y2) / 2];
  return { ...note, from: toLonLat(cx - r, cy + r), to: toLonLat(cx + r, cy - r) };
}
