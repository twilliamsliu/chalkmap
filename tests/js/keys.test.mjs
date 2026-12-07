// The menu keys as each system writes them (editor/static/keys.js).
import { test } from "node:test";
import assert from "node:assert/strict";

const system = (name) => { globalThis.document = { documentElement: { dataset: name ? { system: name } : {} } }; };
const { keyLabel, helpMenu } = await import("../../editor/static/keys.js");

test("on a Mac the keys stay as its menus write them", () => {
  system(undefined);
  assert.equal(keyLabel("⇧⌘S"), "⇧⌘S");
  assert.equal(helpMenu(), "輔助說明");
});

test("on Windows ⌘ is Ctrl and ⇧ Shift, and its own keys are its own", () => {
  system("windows");
  assert.equal(keyLabel("⌘S"), "Ctrl+S");
  assert.equal(keyLabel("⇧⌘E"), "Ctrl+Shift+E");
  assert.equal(keyLabel("⌘R"), "F5");
  assert.equal(keyLabel("⌥⌘I"), "Ctrl+\\");
  assert.equal(keyLabel("⌘,"), "Ctrl+,");
  assert.equal(helpMenu(), "說明");
});
