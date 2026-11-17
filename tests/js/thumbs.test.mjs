import test from "node:test";
import assert from "node:assert/strict";
import { pictureOf, forgetOthers } from "../../editor/static/thumbs.js";
import { OFFERED, readPrefs, withPref } from "../../editor/static/prefs.js";

// A storage like the browser's: its keys are its own properties, as `forgetOthers` reads them.
function store(entries = {}) {
  const kept = { ...entries };
  Object.defineProperties(kept, {
    getItem: { value: (key) => (key in kept ? kept[key] : null) },
    setItem: { value: (key, value) => { kept[key] = String(value); } },
    removeItem: { value: (key) => { delete kept[key]; } },
  });
  return kept;
}
const PICTURE = "data:image/jpeg;base64,AAAA";

test("a kept picture is found by its key, and nothing else passes for one", () => {
  const kept = store({ "recentPicture.a": PICTURE, "recentPicture.b": "javascript:alert(1)", "recentPicture.c": "data:text/html,x" });
  assert.equal(pictureOf(kept, "a"), PICTURE);
  assert.equal(pictureOf(kept, "b"), null);
  assert.equal(pictureOf(kept, "c"), null);
  assert.equal(pictureOf(kept, "missing"), null);
});

test("pictures of files no longer listed are dropped, and nothing else", () => {
  const kept = store({ "recentPicture.a": PICTURE, "recentPicture.b": PICTURE, "pref.theme": "dark" });
  forgetOthers(kept, ["a"]);
  assert.deepEqual(Object.keys(kept).sort(), ["pref.theme", "recentPicture.a"]);
});

test("a stand-in storage that keeps nothing is no trouble", () => {
  const nothing = { getItem: () => null, setItem: () => {} };
  forgetOthers(nothing, ["a"]);
  assert.equal(pictureOf(nothing, "a"), null);
  const broken = { getItem: () => { throw new Error("off"); } };
  assert.equal(pictureOf(broken, "a"), null);
});

test("the size of the interface's text is a preference like the others", () => {
  const kept = store();
  assert.equal(readPrefs(kept).textSize, "normal");
  const larger = withPref(kept, readPrefs(kept), "textSize", "large");
  assert.equal(larger.textSize, "large");
  assert.equal(readPrefs(kept).textSize, "large");
  assert.equal(withPref(kept, larger, "textSize", "enormous").textSize, "large");
  assert.deepEqual(OFFERED.textSize, ["normal", "small", "large", "xlarge", "xxlarge", "huge"]);
});
