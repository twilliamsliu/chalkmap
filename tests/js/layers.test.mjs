import test from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

// The editor's modules call downwards only: a module never imports, directly or through others, one that
// imports it. (A new theme's settings take store.js and what is under it, never draw.js.)
const FOLDER = fileURLToPath(new URL("../../editor/static/", import.meta.url));
const IMPORT = /^\s*(?:import|export)\b[^;]*?from\s+"\.\/([\w-]+)\.js"|^\s*import\s+"\.\/([\w-]+)\.js"/gm;

function importsOf(text) {
  return [...text.matchAll(IMPORT)].map((m) => m[1] ?? m[2]);
}

function graph() {
  const found = new Map();
  for (const file of readdirSync(FOLDER).filter((name) => name.endsWith(".js"))) {
    found.set(file.slice(0, -3), importsOf(readFileSync(FOLDER + file, "utf8")));
  }
  return found;
}

// The groups of modules that reach each other (Tarjan): each group of more than one, or one importing itself, is a cycle.
function cycles(imports) {
  const index = new Map(), low = new Map(), onStack = new Set(), stack = [], found = [];
  let next = 0;
  const visit = (name) => {
    index.set(name, next); low.set(name, next); next += 1;
    stack.push(name); onStack.add(name);
    for (const other of imports.get(name) ?? []) {
      if (!imports.has(other)) continue;
      if (!index.has(other)) { visit(other); low.set(name, Math.min(low.get(name), low.get(other))); }
      else if (onStack.has(other)) low.set(name, Math.min(low.get(name), index.get(other)));
    }
    if (low.get(name) !== index.get(name)) return;
    const group = [];
    let member;
    do { member = stack.pop(); onStack.delete(member); group.push(member); } while (member !== name);
    if (group.length > 1 || (imports.get(name) ?? []).includes(name)) found.push(group.sort());
  };
  for (const name of imports.keys()) if (!index.has(name)) visit(name);
  return found;
}

test("the reading of imports takes every form the editor uses", () => {
  const text = 'import { a, b } from "./one.js";\nimport {\n  c,\n} from "./two-parts.js";\nexport { d } from "./three.js";\nimport "./four.js";\nconst x = "from \\"./not.js\\"";';
  assert.deepEqual(importsOf(text), ["one", "two-parts", "three", "four"]);
});

test("cycles are found, and only cycles", () => {
  const imports = new Map([["a", ["b"]], ["b", ["c"]], ["c", ["a"]], ["d", ["a"]], ["e", ["e"]], ["f", []]]);
  assert.deepEqual(cycles(imports), [["a", "b", "c"], ["e"]]);
});

// Marked todo until the page is taken apart into layers (store.js): it then has to pass.
test("no module of the editor imports, through any others, one that imports it", { todo: "the page is being taken apart into layers" }, () => {
  const found = cycles(graph());
  assert.deepEqual(found, [], `modules that import each other: ${found.map((group) => group.join(", ")).join(" | ")}`);
});
