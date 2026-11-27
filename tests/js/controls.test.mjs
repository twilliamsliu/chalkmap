import test from "node:test";
import assert from "node:assert/strict";
import { typedBreaks } from "../../editor/static/counties-controls.js";

test("breaks typed with commas, spaces or 、 between them come out sorted, once each", () => {
  assert.deepEqual(typedBreaks("200, 500 1000、2000"), [200, 500, 1000, 2000]);
  assert.deepEqual(typedBreaks("1000， 300 、300"), [300, 1000]);
  assert.deepEqual(typedBreaks("-5; 0.5"), [-5, 0.5]);
});

test("a number written with thousands separated, as the legend writes it, is one number", () => {
  assert.deepEqual(typedBreaks("1,000, 2,000"), [1000, 2000]);
  assert.deepEqual(typedBreaks("1,000"), [1000]);
  assert.deepEqual(typedBreaks("2,000, 1,000"), [1000, 2000]);
  assert.deepEqual(typedBreaks("600、1,900、3,000、12,500"), [600, 1900, 3000, 12500]);
});

test("commas with numbers that rise between them are between numbers, however they are spaced", () => {
  assert.deepEqual(typedBreaks("100,200,300"), [100, 200, 300]);
  assert.deepEqual(typedBreaks("1,5"), [1, 5]);
  assert.deepEqual(typedBreaks("10,20,30"), [10, 20, 30]);
  assert.deepEqual(typedBreaks("1,234,567"), [1, 234, 567]);
});

test("what is not a short list of numbers is refused", () => {
  for (const bad of ["", "很多", "1, 二", "1 2 3 4 5 6 7", "1e999"]) assert.equal(typedBreaks(bad), null, bad);
});
