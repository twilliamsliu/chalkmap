// Regions coloured by hand: what the groups become as they are added to, changed, taken from and started from a preset.
import test from "node:test";
import assert from "node:assert/strict";
import { withGroup, withMembers, withChange, presetGroups, GROUPS_MAX, GROUP_COLOURS, TAIWAN_PRESETS, WORLD_PRESETS } from "../../editor/static/groups-controls.js";

const north = { name: "北部", colour: GROUP_COLOURS[0], members: ["臺北市", "新北市"] };

test("a group added is empty, named by its place, in a colour none has, and no more than the most", () => {
  const two = withGroup([north]);
  assert.deepEqual(two[1], { name: "第 2 組", colour: GROUP_COLOURS[1], members: [] });
  assert.equal(two[0], north);
  const full = Array.from({ length: GROUPS_MAX }, (_, at) => ({ name: String(at), colour: "#000000", members: [] }));
  assert.equal(withGroup(full), full);
});

test("a member put in one group leaves any other", () => {
  const groups = withMembers([north, { name: "中部", colour: "#a7c957", members: ["臺中市"] }], 1, ["臺中市", "臺北市"]);
  assert.deepEqual(groups.map((g) => g.members), [["新北市"], ["臺中市", "臺北市"]]);
  assert.deepEqual(north.members, ["臺北市", "新北市"], "the old groups are left as they were");
});

test("a group is renamed, recoloured or taken away", () => {
  assert.equal(withChange([north], 0, { name: "北台灣" })[0].name, "北台灣");
  assert.equal(withChange([north], 0, { colour: "#ffffff" })[0].colour, "#ffffff");
  assert.deepEqual(withChange([north, north], 0, null), [north]);
});

test("a preset gives its groups in the colours in turn, with only the members on the map", () => {
  const regions = presetGroups(TAIWAN_PRESETS[0][1], TAIWAN_PRESETS, ["臺北市", "臺中市", "花蓮縣"]);
  assert.deepEqual(regions.map((g) => [g.name, g.colour, g.members]), [
    ["北部", GROUP_COLOURS[0], ["臺北市"]], ["中部", GROUP_COLOURS[1], ["臺中市"]], ["南部", GROUP_COLOURS[2], []],
    ["東部", GROUP_COLOURS[3], ["花蓮縣"]], ["離島", GROUP_COLOURS[4], []]]);
  const all = TAIWAN_PRESETS[0][1].flatMap(([, members]) => members);
  assert.equal(new Set(all).size, 22, "the five regions take each county once");
});

test("a combined preset takes each group's members from the preset of its name", () => {
  const codes = ["THA", "VNM", "FRA", "DEU", "USA"];
  const both = presetGroups(WORLD_PRESETS[2][1], WORLD_PRESETS, codes);
  assert.deepEqual(both.map((g) => g.members), [["THA", "VNM"], ["FRA", "DEU"]]);
  assert.equal(WORLD_PRESETS[0][1][0][1].length, 11);
  assert.equal(WORLD_PRESETS[1][1][0][1].length, 27);
});
