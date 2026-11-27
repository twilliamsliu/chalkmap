// Changing the recipe, and word of what has changed. The modules that show things change the state here
// and say what changed; the ones above them (draw.js most of all) listen and follow. So a module calls only
// downwards: nothing under draw.js imports it. tests/js/layers.test.mjs holds the page to that.
import { createEvents } from "./events.js";
import { remember } from "./history.js";
import { s, clone } from "./state.js";

// What can be told, and what it means. Whoever listens follows; whoever tells need not know who that is.
const TOPICS = [
  "recipe",      // the map's recipe was changed by the user: its settings are shown again, and it is drawn
  "draft",       // the recipe being picked on the first screen changed: that screen is built again
  "view",        // the map was moved or zoomed: s.recipe.view is new, and it is drawn at once
  "started",     // the recipe picked on the first screen is now the map: its settings are shown, and it is drawn
  "inspector",   // what the inspector shows changed outside the recipe (a note picked, a file opened): it is built again
  "free",        // an export or an opening is over: a drawing that waited for it goes
  "prefs",       // the preferences were applied (detail: the one changed, if one was): the sheet and the pointer follow
  "packs",       // the data sets added changed (detail: {redraw}, whether the map on screen can now draw more or less)
];

export const { on, tell } = createEvents(TOPICS);

function assign(target, path, value) {
  const keys = path.split(".");
  const last = keys.pop();
  keys.reduce((node, key) => node[key], target)[last] = value;
}

// Applies {path: value, ...} to a copy of the recipe: the map's, or the one being picked on the first screen.
export function set(changes) {
  if (s.opening) return;         // the recipe on screen is about to be replaced: a change now would be lost unasked
  const next = clone(s.browsing ? s.draft : s.recipe);
  for (const [path, value] of Object.entries(changes)) assign(next, path, value);
  if (s.browsing) {
    for (const key of ["size", "orientation"]) if (`page.${key}` in changes) s.paper = { ...s.paper, [key]: changes[`page.${key}`] };
    s.draft = next;
    return tell("draft");
  }
  if (JSON.stringify(next) === JSON.stringify(s.recipe)) return;
  s.history = remember(s.history, s.recipe);
  s.recipe = next;
  tell("recipe");
}
