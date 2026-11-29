// The lesson's stops: what a stop is taken as, and the view that shows its ground again in another frame.
import test from "node:test";
import assert from "node:assert/strict";
import { stopOf, scaleIn, stopChanges, stepped, withMoved } from "../../editor/static/stops-math.js";

const meta = { view: { center: [120.5, 23.8], scale: 500000 }, frame: { w: 186, h: 244 }, page: { width: 210, height: 297 } };

test("a stop is the view on screen and the size of the frame it is seen in", () => {
  assert.deepEqual(stopOf(meta, "濁水溪"), { name: "濁水溪", center: [120.5, 23.8], scale: 500000, width: 186, height: 244 });
});

test("a frame half as large shows the same ground at a scale twice as small, and limits hold", () => {
  const stop = stopOf(meta, "");
  assert.equal(scaleIn(stop, { w: 186, h: 244 }), 500000);
  assert.equal(scaleIn(stop, { w: 93, h: 200 }), 1000000);
  assert.equal(scaleIn({ ...stop, scale: 1000 }, { w: 1000, h: 1000 }), 1000);
});

test("on the canvas a stop moves the canvas, keeping its size; on the sheet the sheet's view", () => {
  const stop = stopOf(meta, "");
  assert.deepEqual(stopChanges(stop, meta), { view: { center: [120.5, 23.8], scale: 500000 } });
  const canvas = { ...meta, canvas: true, frame: { w: 372, h: 244 }, page: { width: 372, height: 244 } };
  assert.deepEqual(stopChanges(stop, canvas), { canvas: { center: [120.5, 23.8], scale: 500000, width: 372, height: 244 } });
});

test("steps stay within the stops, and a stop moves up or down but not past an end", () => {
  assert.deepEqual([stepped(-1, 1, 3), stepped(2, 1, 3), stepped(0, -1, 3), stepped(-1, -1, 3)], [0, 2, 0, 0]);
  const stops = ["a", "b", "c"];
  assert.deepEqual(withMoved(stops, 1, -1), ["b", "a", "c"]);
  assert.equal(withMoved(stops, 0, -1), stops);
  assert.deepEqual(stops, ["a", "b", "c"]);
});

test("changing the kind of map lets the tour's stops go: a place on one is out of the other's bounds", async () => {
  const { baseChanges } = await import("../../editor/static/controls.js");
  const options = { default: { title: "臺灣", subtitle: "" } };
  assert.deepEqual(baseChanges("world", options).stops, []);
  assert.deepEqual(baseChanges("taiwan", options).stops, []);
});
