import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

// Names and values that the Swift shell, the page, the Python server and the stylesheet each write down
// themselves (each language its own file, read before the others can be): they must say the same.
const REPO = fileURLToPath(new URL("../../", import.meta.url));
const read = (path) => readFileSync(REPO + path, "utf8");
const pythonString = (text, name) => text.match(new RegExp(`^${name} = "([^"]*)"`, "m"))?.[1];

test("the server's ready line, token header and token parameter are the shell's and the page's", () => {
  const host = read("editor/host.py");
  const ready = pythonString(host, "READY");
  assert.ok(ready);
  assert.match(read("shell/mac/EditorServer.swift"), new RegExp(`readyPrefix = "${ready} "`));
  const header = pythonString(host, "TOKEN_HEADER");
  const parameter = pythonString(host, "TOKEN_PARAMETER");
  const api = read("editor/static/api.js");
  assert.match(api, new RegExp(`TOKEN_HEADER = "${header}"`));
  assert.match(api, new RegExp(`TOKEN_PARAMETER = "${parameter}"`));
  assert.match(read("shell/mac/EditorWindow.swift"), new RegExp(`URLQueryItem\\(name: "${parameter}"`));
});

test("the shell's message name is the one the page posts to", () => {
  const name = read("shell/mac/EditorWindow.swift").match(/static let messageName = "([^"]+)"/)?.[1];
  assert.ok(name);
  assert.match(read("editor/static/shell.js"), new RegExp(`messageHandlers\\?\\.${name}\\b`));
  assert.match(read("editor/static/host.js"), new RegExp(`messageHandlers\\.${name}\\b`));
});

test("the script that paints before the modules reads the preferences under the names prefs.js keeps them", async () => {
  const prefs = read("editor/static/prefs.js");
  const prefix = prefs.match(/const PREFIX = "([^"]+)"/)?.[1];
  const host = read("editor/static/host.js");
  for (const key of ["theme", "textSize"]) assert.match(host, new RegExp(`"${prefix}${key}"`), key);
});

test("the pointer's look before any is chosen is the stylesheet's own", async () => {
  const { LOOK_DEFAULTS } = await import("../../editor/static/prefs.js");
  const css = read("editor/static/style.css");
  assert.match(css, new RegExp(`--pointer-colour: ${LOOK_DEFAULTS.colour};`));
  assert.match(css, new RegExp(`--pointer-size: ${LOOK_DEFAULTS.size}px;`));
});
