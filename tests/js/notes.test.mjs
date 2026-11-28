import test from "node:test";
import assert from "node:assert/strict";
import { fromLonLat, toLonLat } from "../../editor/static/tm.js";
import { ground, toMap, held, newNote, dragged, withNote, inFrame, under } from "../../editor/static/notes.js";

// The same places as geomaps/tm.py gives them.
const PLACES = [[121.0, 24.0, 250000.0, 2655023.124963877], [120.957, 23.47, 245607.38082230266, 2596329.8122008666],
  [119.58, 23.57, 105040.7845885879, 2608121.5714590605], [121.56, 25.03, 306513.2459442381, 2769217.2750943485],
  [118.3, 24.45, -23805.744400903874, 2707532.364655281]];
const FRAME = { x: 10, y: 20, w: 100, h: 200 };
const META = { frame: FRAME, view: { center: [121.0, 24.0], scale: 1000000 } };
const ON = ground({ base: "taiwan" }, META);

test("the projection agrees with the server's, both ways", () => {
  for (const [lon, lat, east, north] of PLACES) {
    const [e, n] = fromLonLat(lon, lat);
    assert.ok(Math.abs(e - east) < 1e-6 && Math.abs(n - north) < 1e-6, `${lon},${lat}: ${e},${n}`);
    assert.deepEqual(toLonLat(east, north), [lon, lat]);
  }
});

test("the middle of the frame is the view's centre, east is right and north is up", () => {
  assert.deepEqual(toMap([60, 120], ON), [121.0, 24.0]);
  const [east] = toMap([70, 120], ON);
  const [, north] = toMap([60, 110], ON);
  assert.ok(east > 121.0 && north > 24.0);
  // 10 mm at 1 : 1,000,000 is 10 km
  assert.ok(Math.abs(fromLonLat(east, 24.0)[0] - 260000) < 1);
});

test("only a map of Taiwan that has been drawn can say where a point is", () => {
  assert.equal(ground({ base: "world" }, META), null);
  assert.equal(ground({ base: "taiwan" }, {}), null);
  assert.equal(ground(null, META), null);
});

test("a note inside the map is held on the map, one that reaches outside it on the page", () => {
  assert.deepEqual(held([[60, 120]], ON), { anchor: "map", points: [[121.0, 24.0]] });
  assert.deepEqual(held([[60, 120], [5, 5]], ON), { anchor: "page", points: [[60, 120], [5, 5]] });
  assert.deepEqual(held([[60.123456, 120]], null), { anchor: "page", points: [[60.12, 120]] });
  assert.equal(inFrame([10, 20], FRAME) && inFrame([110, 220], FRAME) && !inFrame([110.1, 220], FRAME), true);
});

test("a new note lies about the middle of the map, and the next a little off from it", () => {
  const first = newNote("text", FRAME, ON, 0);
  assert.deepEqual([first.type, first.anchor, first.at, first.text], ["text", "map", [121.0, 24.0], "文字"]);
  const second = newNote("text", FRAME, ON, 1);
  assert.notDeepEqual(second.at, first.at);
  const arrow = newNote("arrow", FRAME, null, 0);
  assert.deepEqual([arrow.anchor, arrow.to], ["page", [60, 120]]);
  assert.ok(arrow.from[0] < arrow.to[0] && arrow.from[1] > arrow.to[1], "it points up and to the right");
  for (const kind of ["line", "box", "ellipse"]) {
    const note = newNote(kind, FRAME, null, 0);
    assert.deepEqual([(note.from[0] + note.to[0]) / 2, (note.from[1] + note.to[1]) / 2], [60, 120], kind);
  }
  assert.equal(newNote("box", FRAME, null, 0).filled, false);
});

test("dragging the whole note moves every point, dragging one end only that end", () => {
  const arrow = { type: "arrow", anchor: "page", from: [20, 80], to: [60, 40], colour: "#c0392b", width: "medium" };
  const points = [[20, 80], [60, 40]];
  const all = dragged(arrow, points, "all", 5, -5, null);
  assert.deepEqual([all.from, all.to, all.colour], [[25, 75], [65, 35], "#c0392b"]);
  const end = dragged(arrow, points, 1, 5, -5, null);
  assert.deepEqual([end.from, end.to], [[20, 80], [65, 35]]);
});

test("dragged out of the map a note is held on the page, and dragged back in on the map", () => {
  const text = { type: "text", anchor: "map", at: [121.0, 24.0], text: "玉山" };
  const out = dragged(text, [[60, 120]], "all", -55, 0, ON);
  assert.deepEqual([out.anchor, out.at], ["page", [5, 120]]);
  const back = dragged(out, [[5, 120]], "all", 55, 0, ON);
  assert.deepEqual([back.anchor, back.at], ["map", [121.0, 24.0]]);
});

test("a box cannot be dragged down to nothing", () => {
  const box = { type: "box", anchor: "page", from: [20, 40], to: [60, 80] };
  const small = dragged(box, [[20, 40], [60, 80]], 1, -40, -39.5, null);
  assert.deepEqual(small.to, [22, 42]);
  const through = dragged(box, [[20, 40], [60, 80]], 1, -60, 0, null);       // past the other corner: it turns over, and that is fine
  assert.deepEqual(through.to, [0, 80]);
});

test("either corner of a box can be dragged, and the other stays", () => {
  const box = { type: "box", anchor: "page", from: [20, 40], to: [60, 80] };
  const first = dragged(box, [[20, 40], [60, 80]], 0, 39.5, 10, null);
  assert.deepEqual([first.from, first.to], [[58, 50], [60, 80]]);
});

test("an arrow or line pulled down to nothing stays as it was", () => {
  const arrow = { type: "arrow", anchor: "page", from: [20, 80], to: [60, 40] };
  assert.equal(dragged(arrow, [[20, 80], [60, 40]], 1, -40, 40, null), arrow);
  assert.equal(dragged(arrow, [[20, 80], [60, 40]], 1, -39, 39.5, null), arrow);
  assert.notEqual(dragged(arrow, [[20, 80], [60, 40]], 1, -30, 30, null), arrow);
});

test("a point on the very edge of the frame is in it", () => {
  assert.equal(held([[10, 20]], ON).anchor, "map");
  assert.equal(held([[9.99, 20]], ON).anchor, "page");
});

test("a note is replaced or left out of the list without touching the others", () => {
  const notes = [{ a: 1 }, { b: 2 }, { c: 3 }];
  assert.deepEqual(withNote(notes, 1, { z: 9 }), [{ a: 1 }, { z: 9 }, { c: 3 }]);
  assert.deepEqual(withNote(notes, 1, null), [{ a: 1 }, { c: 3 }]);
  assert.deepEqual(notes.length, 3);
});

test("a point is under the smallest box or ellipse the drawing shows there, and under none of the other kinds", () => {
  const place = (index, type, x, y, w, h, drawn = true) => ({ index, type, drawn, box: { x, y, w, h } });
  const places = [place(0, "box", 0, 0, 100, 100), place(1, "box", 40, 40, 20, 20), place(2, "ellipse", 60, 0, 40, 20),
    place(3, "text", 0, 0, 100, 100), place(4, "box", 45, 45, 4, 4, false), { index: 5, type: "box", drawn: false, box: null }];
  assert.equal(under(places, [50, 50]), 1);          // inside both boxes: the smaller, and not the one that is not drawn
  assert.equal(under(places, [10, 90]), 0);
  assert.equal(under(places, [80, 10]), 2);          // the middle of the ellipse, which is smaller than the box around it
  assert.equal(under(places, [61, 1]), 0);           // the corner of the ellipse's box is not in the ellipse
  assert.equal(under(places, [150, 50]), null);
  assert.equal(under([place(0, "text", 0, 0, 10, 10), place(1, "arrow", 0, 0, 10, 10)], [5, 5]), null);
});

test("a new note has sizes the bars can show", () => {
  const text = newNote("text", FRAME, ON, 0);
  assert.deepEqual([text.size, text.pad, text.shade, text.backed], [11, 1.2, 85, true]);
  assert.equal(newNote("box", FRAME, ON, 0).width, 1.2);
});

test("a text is held on the map only while all of its words are inside the frame, not just the point they are set about", () => {
  const text = { type: "text", anchor: "map", at: [121.0, 24.0], text: "玉山國家公園" };
  const box = { x: 40, y: 117, w: 40, h: 6 };           // its words about [60, 120]
  assert.equal(dragged(text, [[60, 120]], "all", -25, 0, ON, box).anchor, "map");         // the words reach to 15: inside the frame, which begins at 10
  const over = dragged(text, [[60, 120]], "all", -35, 0, ON, box);                        // the point is at 25, inside; the words begin at 5
  assert.deepEqual([over.anchor, over.at], ["page", [25, 120]]);
  assert.equal(dragged(text, [[60, 120]], "all", -35, 0, ON).anchor, "map");              // with no word on how large it is, its point decides
  assert.equal(held([[60, 120]], ON, [[5, 117], [45, 123]]).anchor, "page");
  assert.equal(held([[60, 120]], null, [[40, 117], [80, 123]]).anchor, "page");           // a world map holds everything on the page
});

test("on the canvas a note is held on the map even reaching out of the frame: the canvas has no paper", () => {
  const canvas = { ...ON, canvas: true };
  assert.equal(held([[60, 120], [5, 5]], canvas).anchor, "map");
  assert.deepEqual(held([[60, 120]], canvas), { anchor: "map", points: [[121.0, 24.0]] });
});
