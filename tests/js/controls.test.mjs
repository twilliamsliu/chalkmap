import test from "node:test";
import assert from "node:assert/strict";
import { typedBreaks, reclassed, figureChanges } from "../../editor/static/counties-controls.js";
import { removed } from "../../editor/static/layers-controls.js";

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

test("the legend's own words for the classes go when the classes are divided another way, and only then", () => {
  const data = { labels: ["稀疏", "", "稠密"] };
  assert.deepEqual(reclassed(data, { "data.classes": 4 }), { "data.classes": 4, "data.labels": [] });
  assert.deepEqual(reclassed({ labels: [] }, { "data.method": "quantile" }), { "data.method": "quantile" });
  const options = { figures: { density: { breaks: { county: [100, 500] }, name: "人口密度" }, other: { breaks: { county: [1, 2, 3] }, name: "其他" } }, levels: { county: "縣市" } };
  const recipe = { title: "", counties: { level: "county", labels: "name" }, data: { source: "density", method: "manual", breaks: [100, 500], labels: ["a"] } };
  assert.deepEqual(figureChanges(recipe, options, "county", "other")["data.labels"], [], "new figures, new breaks: the words go");
  const typed = { ...recipe, data: { ...recipe.data, breaks: [7, 8] } };
  assert.equal("data.labels" in figureChanges(typed, options, "county", "other"), false, "the user's own breaks are kept, and the words with them");
});

test("a layer taken off the map is no longer left out of the legend: added again it is listed", () => {
  const recipe = { base: "taiwan", layers: ["counties", "rivers"], hidden: [], files: [], legend: { omit: ["rivers", "roads"] } };
  assert.deepEqual(removed(recipe, "rivers"), { layers: ["counties"], hidden: [], "legend.omit": ["roads"] });
  assert.equal("legend.omit" in removed({ ...recipe, legend: { omit: [] } }, "rivers"), false);
});

test("on a map just taken up only the base is unfolded; a layer added later unfolds; the rest stay as left", async () => {
  const { unfolded } = await import("../../editor/static/layers-controls.js");
  const first = unfolded(["counties", "highway", "rivers"], "counties", new Set(), new Set());
  assert.deepEqual([...first.open], ["counties"]);
  const later = unfolded(["counties", "highway", "rivers", "railway"], "counties", new Set(["highway"]), first.seen);
  assert.deepEqual([...later.open].sort(), ["highway", "railway"]);
  assert.equal(later.seen.size, 4);
});
