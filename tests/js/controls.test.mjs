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

test("a layer dropped above another goes directly above it, in one change; the base stays at the bottom", async () => {
  const { droppedAbove } = await import("../../editor/static/layers-drag.js");
  const recipe = { layers: ["counties", "rivers", "highway", "railway", "fault"] };       // bottom first
  assert.deepEqual(droppedAbove(recipe, "fault", "counties"), { layers: ["counties", "fault", "rivers", "highway", "railway"] }, "top to bottom at once");
  assert.deepEqual(droppedAbove(recipe, "rivers", "fault"), { layers: ["counties", "highway", "railway", "fault", "rivers"] }, "bottom to top");
  assert.deepEqual(droppedAbove(recipe, "rivers", "railway"), { layers: ["counties", "highway", "railway", "rivers", "fault"] });
  assert.equal(droppedAbove(recipe, "highway", "rivers"), null, "where it is already");
  assert.equal(droppedAbove(recipe, "highway", "highway"), null);
  assert.equal(droppedAbove(recipe, "counties", "fault"), null, "the base is not moved");
  assert.equal(droppedAbove(recipe, "nothing", "rivers"), null);
});

test("the place a card is dragged to is above the first card whose middle is under the pointer, else above the base", async () => {
  const { belowOf } = await import("../../editor/static/layers-drag.js");
  const boxes = [{ id: "fault", top: 0, height: 40 }, { id: "railway", top: 40, height: 40 }, { id: "counties", top: 80, height: 100 }];
  assert.equal(belowOf(-50, boxes), "fault", "above the list: at the top");
  assert.equal(belowOf(19, boxes), "fault");
  assert.equal(belowOf(21, boxes), "railway");
  assert.equal(belowOf(129, boxes), "counties");
  assert.equal(belowOf(999, boxes), "counties", "below the base: just above it");
  assert.equal(belowOf(10, []), null);
});

test("switching the map's years rewrites the years in its title and subtitle both ways, and nothing else", async () => {
  const { yearsWritten, switchedYears } = await import("../../editor/static/years.js");
  assert.equal(yearsWritten("臺灣各縣市人口密度（2024 年底）", "minguo"), "臺灣各縣市人口密度（民國 113 年底）");
  assert.equal(yearsWritten("1991–2020 年平均", "minguo"), "民國 80–109 年平均");
  assert.equal(yearsWritten("民國 113 年底", "western"), "2024 年底");
  assert.equal(yearsWritten("民國80–109年平均", "western"), "1991–2020年平均");
  assert.equal(yearsWritten("1140318 版，20 公尺", "minguo"), "1140318 版，20 公尺", "codes and other numbers stay");
  assert.equal(yearsWritten("1900 年", "minguo"), "1900 年", "before 民國元年");
  for (const text of ["2026 年 10 月", "1990–2025 年", "人口密度"]) {
    assert.equal(yearsWritten(yearsWritten(text, "minguo"), "western"), text, `back again: ${text}`);
  }
  assert.deepEqual(switchedYears({ title: "工廠（2026 年）", subtitle: "" }, "minguo"), { years: "minguo", title: "工廠（民國 115 年）", subtitle: "" });
});
