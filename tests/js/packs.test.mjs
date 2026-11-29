import test from "node:test";
import assert from "node:assert/strict";
import { addedFirst, packAdded, packOf, packsDrawn } from "../../editor/static/layers-controls.js";

const options = (available) => ({ packs: [{ id: "elevation", name: "地形", available: true }, { id: "faults", name: "活動斷層", available }] });

test("the fault overlay is drawn from the faults, the roads from nothing the teacher adds", () => {
  assert.equal(packOf("fault"), "faults");
  assert.equal(packOf("contours"), "elevation");
  assert.equal(packOf("highway"), undefined);
});

test("a recipe draws the faults when its overlays have them, and a world map draws none", () => {
  const recipe = { base: "taiwan", contours: { show: true }, rivers: { show: false }, overlays: ["highway", "fault"] };
  assert.deepEqual(packsDrawn(recipe), ["elevation", "faults"]);
  assert.deepEqual(packsDrawn({ ...recipe, overlays: ["highway"] }), ["elevation"]);
  assert.deepEqual(packsDrawn({ ...recipe, base: "world" }), []);
  assert.deepEqual(packsDrawn(null), []);
});

test("the library says the faults must be added first, until they are", () => {
  assert.equal(addedFirst("fault", options(false)), "要先加裝活動斷層");
  assert.equal(addedFirst("fault", options(true)), "");
  assert.equal(addedFirst("highway", options(false)), "");
  assert.equal(packAdded(options(false), "faults"), false);
  assert.equal(addedFirst("fault", {}), "");          // options from before there were data sets: as if added
});
