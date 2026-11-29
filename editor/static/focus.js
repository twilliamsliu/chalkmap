// Focus mode: only the sheet shows, a ring follows the pointer and the county under it lights up.
import { postJson } from "./api.js";
import { withLook, LOOK_DEFAULTS, LOOK_RANGES } from "./prefs.js";
import { dom, storage, s, settled } from "./state.js";
import { on } from "./store.js";
import { pointer, dropOutlines } from "./ring.js";
import { allowed } from "./actions.js";
import { showStage } from "./stage.js";
import { placePage } from "./page.js";
import { bindMeasure, resetMeasure } from "./measure.js";
import { showStops } from "./stops.js";

const OUTLINES_PATIENCE_MS = 15000;
const DOCK_PEEK_MS = 2000;           // the bar shows this long on coming into focus mode, so it is seen to be there
const DOCK_LINGER_MS = 600;          // and stays this long after the hand leaves it: slipping off it for a moment does not hide it

// The bar of the pointer's settings is out of sight, with only its handle at the foot of the desk, unless the hand is
// near it, a control in it has the keys, its handle was pressed, or focus mode has only just begun. (style.css .focus-dock)
const dock = { near: false, pinned: false, peek: null, linger: null };

function syncDock() {
  const keys = dom.focusDock.contains(document.activeElement) && document.activeElement !== dom.focusHandle;
  dom.focusDock.dataset.open = String(dock.near || dock.pinned || keys || dock.peek !== null);
  dom.focusHandle.setAttribute("aria-expanded", String(dock.pinned));
}

// Coming into focus mode the bar shows for a moment; leaving it, the bar is put away for next time.
function resetDock(on) {
  clearTimeout(dock.peek);
  clearTimeout(dock.linger);
  Object.assign(dock, { near: false, pinned: false, linger: null, peek: on ? setTimeout(() => { dock.peek = null; syncDock(); }, DOCK_PEEK_MS) : null });
  syncDock();
}

function bindDock() {
  dom.focusDock.addEventListener("pointerenter", () => { clearTimeout(dock.linger); dock.near = true; syncDock(); });
  dom.focusDock.addEventListener("pointerleave", () => {
    clearTimeout(dock.linger);
    dock.linger = setTimeout(() => { dock.near = false; syncDock(); }, DOCK_LINGER_MS);
  });
  dom.focusDock.addEventListener("focusin", syncDock);
  dom.focusDock.addEventListener("focusout", () => setTimeout(syncDock));     // the keys have gone somewhere by then
  dom.focusHandle.addEventListener("click", () => { dock.pinned = !dock.pinned; syncDock(); });
}

// Makes the pointer of focus mode look as `look` says, and the bar's controls show it. With the ring off its size
// has nothing to set; with ring and county both off, nothing has.
export function showLook() {
  const root = document.documentElement.style;
  root.setProperty("--pointer-colour", s.look.colour);
  root.setProperty("--pointer-size", `${s.look.size}px`);
  root.setProperty("--pointer-strength", String(s.look.strength / 100));
  dom.focusColour.value = s.look.colour;
  dom.focusSize.value = String(s.look.size);
  dom.focusStrength.value = String(s.look.strength);
  dom.focusSize.disabled = !["both", "ring"].includes(s.prefs.pointer);
  dom.focusColour.disabled = s.prefs.pointer === "none";
  dom.focusStrength.disabled = s.prefs.pointer === "none";
  dom.focusReset.hidden = Object.keys(LOOK_DEFAULTS).every((key) => s.look[key] === LOOK_DEFAULTS[key]);
}

// Changes one setting of the pointer's look.
function setLook(key, value) {
  s.look = withLook(storage, s.look, key, value);
  showLook();
}

// Whether the county under the pointer is to be lit: asked for, in focus mode, on a map of Taiwan that
// shows its counties somehow. One with neither borders nor fill would have its boundaries given away.
const lightsCounties = () => s.focused && ["both", "county"].includes(s.prefs.pointer) && s.lastGood?.base === "taiwan"
  && (s.lastGood.counties.borders || s.lastGood.counties.fill !== "none");

// What is drawn over the map, where no county is lit: the legend, the north arrow, the scale bar, the inset maps, the locator.
const OVER_THE_MAP = ["legend", "northArrow", "scaleBar", "insets", "locator"];

const onTheMap = () => (s.meta.elements || []).filter((element) => OVER_THE_MAP.includes(element.key));

// Fetches where the counties of the drawing on screen lie, when they are to be lit; else takes them away.
// Failing only means no county lights up: the ring still follows the pointer.
export async function syncOutlines() {
  dropOutlines();
  const asked = s.outlinesAsked;
  if (!lightsCounties() || !settled()) return;       // when a drawing ends, it asks again
  const drawn = s.lastGood;
  try {
    // On the canvas the outlines are laid on the canvas the picture was drawn at, not on the sheet.
    const canvas = s.meta.canvas ? [s.meta.page.width, s.meta.page.height] : undefined;
    const response = await postJson("/api/outlines", { recipe: drawn, canvas }, AbortSignal.timeout(OUTLINES_PATIENCE_MS));
    if (!response.ok) return;
    const { counties } = await response.json();
    if (asked === s.outlinesAsked && lightsCounties() && settled() && s.lastGood === drawn && Array.isArray(counties)) {
      pointer.outline(counties, s.meta.page, s.meta.frame, onTheMap());
    }
  } catch { /* no outlines this time */ }
}

// Focus mode on or off: with it on, only the sheet shows.
export function focus(on) {
  if (on === s.focused || (on && !allowed().focus)) return;
  s.focused = on;
  resetDock(on);
  resetMeasure();
  s.stopAt = -1;                 // a lesson starts from its first stop
  showStops();
  showStage();
  placePage();
  syncOutlines();
  (on ? dom.leaveFocus : dom.focusMode).focus();
}

// The pointer of focus mode, its bar, and the buttons into and out of the mode.
export function bindFocus() {
  // In focus mode a ring follows the pointer over the desk: what the presenter points at shows from the back of the room.
  // The county under it lights up too, with its name only on a map that prints the names: a fill-in map keeps its answers.
  dom.desk.addEventListener("pointermove", (event) => {
    if (!s.focused) return;
    if (event.target.closest?.("#focus-dock, #leave-focus")) return pointer.leave();      // over the controls the pointer is just a pointer
    const want = { ring: ["both", "ring"].includes(s.prefs.pointer), county: lightsCounties(), names: s.lastGood?.counties.labels === "name" };
    pointer.move(event, want, Number(dom.page.dataset.perMm), s.meta.frame, onTheMap());
  });
  dom.desk.addEventListener("pointerleave", () => pointer.leave());
  for (const [control, key] of [[dom.focusSize, "size"], [dom.focusStrength, "strength"]]) {
    [control.min, control.max] = LOOK_RANGES[key].map(String);
    control.addEventListener("input", () => setLook(key, control.value));
  }
  dom.focusColour.addEventListener("input", () => setLook("colour", dom.focusColour.value));
  dom.focusReset.addEventListener("click", () => { for (const [key, value] of Object.entries(LOOK_DEFAULTS)) setLook(key, value); });
  dom.focusBar.addEventListener("submit", (event) => event.preventDefault());
  bindDock();
  bindMeasure();
  dom.focusMode.addEventListener("click", () => focus(true));
  dom.leaveFocus.addEventListener("click", () => focus(false));
}

// The preferences were applied: the pointer looks as they say, and a change to what it lights is taken up at once.
on("prefs", (changed) => {
  showLook();
  if (changed === "pointer") syncOutlines();
});
