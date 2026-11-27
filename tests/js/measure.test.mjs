import test from "node:test";
import assert from "node:assert/strict";
import { toGround, toSheet, pathLength, ringArea, sayLength, sayArea } from "../../editor/static/measure-math.js";

const ON = { frame: { x: 10, y: 20, w: 100, h: 200 }, scale: 100000, east: 250000, north: 2600000 };

test("a point of the sheet and its place on the ground go back and forth", () => {
  assert.deepEqual(toGround([60, 120], ON), [250000, 2600000]);          // the frame's middle is the view's centre
  assert.deepEqual(toGround([70, 110], ON), [251000, 2601000]);          // 10 mm at 1:100,000 is a kilometre; up the sheet is north
  assert.deepEqual(toSheet([251000, 2601000], ON), [70, 110]);
});

test("a line's length runs through its points in order, and a ring's area closes on the first", () => {
  assert.equal(pathLength([[0, 0], [3000, 4000], [3000, 0]]), 9000);
  assert.equal(pathLength([[5, 5]]), 0);
  const square = [[0, 0], [2000, 0], [2000, 2000], [0, 2000]];
  assert.equal(ringArea(square), 4e6);
  assert.equal(ringArea([...square].reverse()), 4e6);                    // whichever way it was clicked round
  assert.equal(ringArea(square.slice(0, 2)), 0);
});

test("lengths and areas are said in the units a class would use", () => {
  assert.equal(sayLength(850.4), "850 公尺");
  assert.equal(sayLength(12345), "12.3 公里");
  assert.equal(sayLength(394000), "394 公里");
  assert.equal(sayArea(352000), "35.2 公頃");
  assert.equal(sayArea(2.71e8), "271 平方公里");
  assert.equal(sayArea(5.25e6), "5.3 平方公里");
});
