// The first screen and the workbench: which of them shows, picking a template, starting a map, and
// going between the templates and the map held.
import { buildStart } from "./start.js";
import { askPicturesAgain, buildGallery, buildRecent } from "./gallery.js";
import { emptyHistory } from "./history.js";
import { cancelJob } from "./wait.js";
import { pictureOf } from "./thumbs.js";
import { $, dom, storage, s, clone, typing } from "./state.js";
import { mayLeave, tellHost } from "./shell.js";
import { showStatus, showMessage, showScale } from "./status.js";
import { syncActions } from "./actions.js";
import { set, on, tell } from "./store.js";
import { placePage } from "./page.js";
import { clearGesture } from "./view.js";
import { pointer } from "./ring.js";
import { lockedOf, missingOf, namesOf, openPacks } from "./packs.js";

const START_WORDS = "開始";
const ADD_FIRST_WORDS = "安裝圖資⋯";

// The template picked, when it draws a data set that is not added: then Start says where to add it.
const lockedChoice = () => (s.customising ? [] : lockedOf(s.options.templates.find((t) => t.id === s.chosen)));

// The first screen as it stands: the wall of templates, or the step-by-step form.
export function showStart() {
  dom.templatesView.hidden = s.customising;
  dom.customView.hidden = !s.customising;
  $("show-templates").setAttribute("aria-current", String(!s.customising));
  dom.backToMap.hidden = !s.started;         // with a map held, this screen was only come to for a look
  if (s.customising) buildStart(dom.start, s.draft, s.options, set, begin);
  else buildGallery(dom, { chosen: s.chosen, recipe: s.draft }, s.options, { choose, start: (id) => { choose(id); begin(); }, custom, set },
    (template) => namesOf(lockedOf(template)));
  const locked = lockedChoice();
  dom.startTemplate.textContent = locked.length ? ADD_FIRST_WORDS : START_WORDS;
  // Said under the wall while a locked template is picked; cleared only if it was this that said it.
  if (locked.length) {
    dom.galleryStatus.textContent = `這張範本要畫${namesOf(locked)}，要先安裝${namesOf(locked)}的圖資。按「${ADD_FIRST_WORDS}」看要去哪裡下載。`;
    dom.galleryStatus.dataset.locked = "true";
  } else if (dom.galleryStatus.dataset.locked) {
    dom.galleryStatus.textContent = "";
    delete dom.galleryStatus.dataset.locked;
  }
  buildRecent(dom.recentHolder, dom.recentList, (s.options.hosted ? s.recent : []).map(({ name, key }) => ({ name, picture: pictureOf(storage, key) })),
    (index) => tellHost("openRecent", { index, ask: ++s.asks }, true));
}

// Picks a template: its recipe, on the size of paper already chosen.
export function choose(id) {
  const template = s.options.templates.find((t) => t.id === id);
  if (!template || !s.browsing) return;
  s.chosen = id;
  s.customising = false;
  s.draft = { ...clone(template.recipe), page: { ...template.recipe.page, ...s.paper } };
  showStart();
}

function custom() {
  s.customising = true;
  s.draft = { ...clone(s.options.default), page: { ...s.options.default.page, ...s.paper } };
  showStart();
}

// Shows the first screen (nothing drawn) or the workbench (toolbar, sheet, inspector).
export function showStage() {
  if (s.browsing) s.focused = false;
  dom.gallery.hidden = !s.browsing;
  dom.work.hidden = s.browsing;
  dom.work.dataset.focus = s.focused ? "on" : "off";
  dom.leaveFocus.hidden = !s.focused;
  dom.focusDock.hidden = !s.focused;
  if (!s.focused) pointer.leave();
  dom.print.hidden = !s.options.hosted;      // printing is the shell's: a browser has its own
  dom.exportMenu.open = false;
  dom.displayMenu.open = false;
  syncActions();
}

// Makes the recipe picked on the first screen the map. With a map already held, that one is replaced:
// asked about first if it has unsaved changes.
export function begin() {
  // A map of data not added would be drawn without it: the user is shown where to get it instead.
  const needed = s.browsing ? (s.customising ? missingOf(s.draft) : lockedChoice()) : [];
  if (needed.length) return openPacks(needed);
  const replace = () => {
    if (!s.browsing) return;     // a second press of the button, or the answer to a question asked before something else happened
    resetMap();
    s.recipe = s.draft;
    s.started = true;
    s.browsing = false;
    showStage();
    tell("started");
  };
  if (s.browsing && (!s.started || mayLeave(replace))) replace();
}

// Forgets the map held: what was drawn, its file, its history.
export function resetMap() {
  if (s.drawing) cancelJob(s.drawing);     // nobody waits for a picture of the map being replaced, and the next one would wait behind it
  s.mapNumber += 1;
  s.mode = "map";                          // a map taken up is first seen on the canvas (mode.js)
  s.meta = {};
  s.gesture = null;
  s.lastGood = null;
  s.shownView = null;
  s.stale = false;
  s.failed = false;
  s.queued = false;
  clearTimeout(s.timer);
  s.timer = null;
  dom.page.dataset.due = "false";
  s.baseline = null;
  s.documentName = null;
  s.pendingSave = null;
  s.history = emptyHistory();
  dom.form.replaceChildren();          // the next map starts with every group of settings closed again
  dom.preview.removeAttribute("src");
  clearGesture();
  showMessage("");
  showScale();
}

// Shows the first screen. A map held stays as it is behind it, to come back to.
export function browse() {
  if (typing()) document.activeElement.blur();     // what was typed goes to the map, not to the screen that is coming up
  s.browsing = true;
  s.customising = false;
  s.paper = {};
  s.chosen = s.options.templates[0]?.id ?? null;
  s.draft = clone(s.options.templates[0]?.recipe ?? s.options.default);
  showStage();
  showStart();
  askPicturesAgain();
  if (!s.started) showStatus("");
  else dom.backToMap.focus();          // the button pressed to get here is hidden now
}

// Leaves the first screen for the map held, untouched since it was left.
export function backToMap() {
  if (!s.started || !s.browsing) return;
  s.browsing = false;
  showStage();
  placePage();
  dom.fresh.focus();
}

// What the modules under this one tell of that the first screen shows.
on("draft", showStart);
on("packs", () => { if (s.browsing) showStart(); });
