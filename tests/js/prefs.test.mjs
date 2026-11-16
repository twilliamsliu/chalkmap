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
