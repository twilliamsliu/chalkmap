import { test } from "node:test";
import assert from "node:assert/strict";
import { confused, difference, seen } from "../../editor/static/colour-vision.js";

test("the palettes that come with the program stay apart for red-green colour-blind eyes", () => {
  const palettes = [["#fef0d9", "#fdcc8a", "#fc8d59", "#e34a33", "#b30000"], ["#eff3ff", "#bdd7e7", "#6baed6", "#3182bd", "#08519c"],
    ["#fde725", "#5dc863", "#21908d", "#3b528b", "#440154"]];
  for (const colours of palettes) assert.deepEqual(confused(colours), []);
});

test("orange beside a light green of its lightness is taken for it", () => {
  assert.ok(difference("#fc8d59", "#91cf60") > 50, "plainly apart to most eyes");
  assert.deepEqual(confused(["#ffffff", "#fc8d59", "#91cf60", "#000000"]), [[2, 3, "deutan"]]);
});

test("grey is grey to every eye", () => {
  for (const vision of ["protan", "deutan", "tritan"]) {
    const [r, g, b] = seen("#808080", vision);
    assert.ok(Math.abs(r - g) < 0.01 && Math.abs(g - b) < 0.01);
  }
});
