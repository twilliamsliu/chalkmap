import assert from "node:assert/strict";
import { test } from "node:test";
import { DEFAULTS, readPrefs, withPref, shownTheme } from "../../editor/static/prefs.js";

const store = (items = {}) => ({ getItem: (key) => (key in items ? items[key] : null), setItem: (key, value) => { items[key] = value; }, items });

test("with nothing saved, every preference has its default", () => {
  assert.deepEqual(readPrefs(store()), DEFAULTS);
});

test("a saved preference is read back, and one that is not offered is ignored", () => {
  assert.equal(readPrefs(store({ "pref.theme": "dark" })).theme, "dark");
  assert.equal(readPrefs(store({ "pref.theme": "purple" })).theme, DEFAULTS.theme);
  assert.equal(readPrefs(store({ "pref.panelOpen": "false" })).panelOpen, false);
});

test("a store that refuses to be read gives the defaults", () => {
  const broken = { getItem: () => { throw new Error("off"); } };
  assert.deepEqual(readPrefs(broken), DEFAULTS);
});

test("changing a preference saves it and leaves the old set alone", () => {
  const kept = store();
  const before = readPrefs(kept);
  const after = withPref(kept, before, "panelSide", "left");
  assert.equal(after.panelSide, "left");
  assert.equal(before.panelSide, "right");
  assert.equal(kept.items["pref.panelSide"], "left");
  assert.equal(readPrefs(kept).panelSide, "left");
});

test("a value that is not offered changes nothing", () => {
  const kept = store();
  const before = readPrefs(kept);
  assert.equal(withPref(kept, before, "theme", "purple"), before);
  assert.deepEqual(kept.items, {});
});

test("the theme shown follows the system only when asked to", () => {
  assert.equal(shownTheme("system", true), "dark");
  assert.equal(shownTheme("system", false), "light");
  assert.equal(shownTheme("light", true), "light");
  assert.equal(shownTheme("dark", false), "dark");
});

import { readLook, withLook, LOOK_DEFAULTS } from "../../editor/static/prefs.js";

test("the pointer's look starts as the usual one, and what was saved comes back", () => {
  assert.deepEqual(readLook(store()), LOOK_DEFAULTS);
  const kept = store();
  let look = readLook(kept);
  look = withLook(kept, look, "colour", "#00AAFF");
  look = withLook(kept, look, "size", "96");
  look = withLook(kept, look, "strength", 60);
  assert.deepEqual(look, { colour: "#00aaff", size: 96, strength: 60 });
  assert.deepEqual(readLook(kept), look);
});

test("a size or strength out of range is brought in, and nonsense changes nothing", () => {
  const kept = store();
  const look = readLook(kept);
  assert.equal(withLook(kept, look, "size", 9999).size, 160);
  assert.equal(withLook(kept, look, "size", 1).size, 24);
  assert.equal(withLook(kept, look, "strength", 0).strength, 20);
  for (const [key, bad] of [["colour", "red"], ["colour", "#12345"], ["colour", "url(x)"], ["size", "big"], ["size", ""], ["size", NaN], ["shape", "square"]]) {
    assert.equal(withLook(kept, look, key, bad), look, `${key}=${bad}`);
  }
});

test("what storage holds for the pointer's look is not trusted", () => {
  const kept = store({ "pointer.colour": "javascript:alert(1)", "pointer.size": "1e9", "pointer.strength": "x" });
  assert.deepEqual(readLook(kept), { colour: LOOK_DEFAULTS.colour, size: 160, strength: LOOK_DEFAULTS.strength });
  const broken = { getItem: () => { throw new Error("off"); }, setItem: () => { throw new Error("off"); } };
  assert.deepEqual(readLook(broken), LOOK_DEFAULTS);
  assert.equal(withLook(broken, LOOK_DEFAULTS, "size", 80).size, 80);
});
