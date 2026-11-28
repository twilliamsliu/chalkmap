import { test } from "node:test";
import assert from "node:assert/strict";
import { radiusOf, withRadius } from "../../editor/static/notes.js";
import { fromLonLat } from "../../editor/static/tm.js";

const ellipse = { type: "ellipse", anchor: "map", from: [120.9, 23.8], to: [121.1, 23.6], colour: "#000", width: 1, filled: false };

test("a circle by its radius keeps its middle and spans twice the radius on the ground", () => {
  const circle = withRadius(ellipse, 30);
  const [[x1, y1], [x2, y2]] = [fromLonLat(...circle.from), fromLonLat(...circle.to)];
  assert.ok(Math.abs(Math.abs(x2 - x1) - 60000) < 2 && Math.abs(Math.abs(y2 - y1) - 60000) < 2);
  const [[a1, b1], [a2, b2]] = [fromLonLat(...ellipse.from), fromLonLat(...ellipse.to)];
  assert.ok(Math.abs((x1 + x2) / 2 - (a1 + a2) / 2) < 1 && Math.abs((y1 + y2) / 2 - (b1 + b2) / 2) < 1);
  assert.equal(radiusOf(circle), 30);
});

test("only an ellipse held on the map has a radius, and it is kept within bounds", () => {
  assert.equal(radiusOf({ ...ellipse, anchor: "page" }), null);
  assert.equal(radiusOf({ ...ellipse, type: "box" }), null);
  assert.equal(radiusOf(withRadius(ellipse, 9999)), 500);
});
