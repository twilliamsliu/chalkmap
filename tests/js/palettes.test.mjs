import test from "node:test";
import assert from "node:assert/strict";
import { blend, isPalette, withSaved, withoutSaved, lastPalette, rememberLast, savedPalettes, keepSaved, SAVED_LIMIT } from "../../editor/static/palettes.js";

const store = () => {
  const kept = new Map();
  return { getItem: (key) => kept.get(key) ?? null, setItem: (key, value) => kept.set(key, value) };
};
const broken = { getItem: () => { throw new Error("off"); }, setItem: () => { throw new Error("off"); } };
const A = ["#ffffff", "#cccccc", "#999999", "#666666", "#000000"];
const B = ["#fef0d9", "#fdcc8a", "#fc8d59", "#e34a33", "#b30000"];

test("a blend runs from the first colour to the last in even steps", () => {
  assert.deepEqual(blend("#000000", "#ffffff", 5), ["#000000", "#404040", "#808080", "#bfbfbf", "#ffffff"]);
  assert.deepEqual(blend("#ff0000", "#0000ff", 3), ["#ff0000", "#800080", "#0000ff"]);
});

test("only the right number of plain lower-case colours is a palette", () => {
  assert.equal(isPalette(A, 5), true);
  for (const bad of [A.slice(1), [...A.slice(1), "#FFFFFF"], [...A.slice(1), "red"], [...A.slice(1), "#fffffff"], [...A.slice(1), 7], "#ffffff", null]) {
    assert.equal(isPalette(bad, 5), false, JSON.stringify(bad));
  }
});

test("saving a palette puts it first, once, and keeps the list short", () => {
  assert.deepEqual(withSaved([B, A], A), [A, B]);
  const many = Array.from({ length: SAVED_LIMIT }, (_, n) => blend("#000000", `#0000${String(n + 10)}`, 5));
  const next = withSaved(many, A);
  assert.equal(next.length, SAVED_LIMIT);
  assert.deepEqual(next[0], A);
});

test("removing a saved palette leaves the others in order", () => {
  assert.deepEqual(withoutSaved([A, B], 0), [B]);
});

test("the last palette and the saved ones come back from storage", () => {
  const kept = store();
  assert.equal(lastPalette(kept, 5), null);
  rememberLast(kept, A);
  keepSaved(kept, [A, B]);
  assert.deepEqual(lastPalette(kept, 5), A);
  assert.deepEqual(savedPalettes(kept, 5), [A, B]);
});

test("what storage holds is not trusted", () => {
  const kept = store();
  kept.setItem("palette.last", "not json");
  kept.setItem("palette.saved", JSON.stringify([A, ["javascript:alert(1)"], "x", B.slice(1)]));
  assert.equal(lastPalette(kept, 5), null);
  assert.deepEqual(savedPalettes(kept, 5), [A]);
});

test("with storage off nothing is remembered and nothing fails", () => {
  rememberLast(broken, A);
  keepSaved(broken, [A]);
  assert.equal(lastPalette(broken, 5), null);
  assert.deepEqual(savedPalettes(broken, 5), []);
});
