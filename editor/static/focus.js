// Focus mode: only the sheet shows, a ring follows the pointer and the county under it lights up.
import { withLook, LOOK_DEFAULTS, LOOK_RANGES } from "./prefs.js";
import { createPointer } from "./pointer.js";
import { dom, storage, s, settled } from "./state.js";
import { allowed } from "./actions.js";
import { showStage } from "./stage.js";
import { placePage } from "./page.js";

export const pointer = createPointer({ page: dom.page, desk: dom.desk, ring: dom.pointer });

const OUTLINES_PATIENCE_MS = 15000;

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

// What is drawn over the map, where no county is lit: the legend, the north arrow, the scale bar, the inset maps.
const OVER_THE_MAP = ["legend", "northArrow", "scaleBar", "insets"];

const onTheMap = () => (s.meta.elements || []).filter((element) => OVER_THE_MAP.includes(element.key));

// Takes the county outlines away, and drops any answer still on its way: the picture is changing.
export function dropOutlines() {
  s.outlinesAsked += 1;
  pointer.clear();
}

// Fetches where the counties of the drawing on screen lie, when they are to be lit; else takes them away.
// Failing only means no county lights up: the ring still follows the pointer.
export async function syncOutlines() {
  dropOutlines();
  const asked = s.outlinesAsked;
  if (!lightsCounties() || !settled()) return;       // when a drawing ends, it asks again
  const drawn = s.lastGood;
  try {
    const response = await fetch("/api/outlines", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ recipe: drawn }), signal: AbortSignal.timeout(OUTLINES_PATIENCE_MS) });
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
  showStage();
  placePage();
  syncOutlines();
  (on ? dom.leaveFocus : dom.focusMode).focus();
}

// The pointer of focus mode, its bar, and the buttons into and out of the mode.
export function bindFocus() {
  // In focus mode a ring follows the pointer over the desk: what the teacher points at shows from the back of the room.
  // The county under it lights up too, with its name only on a map that prints the names: a fill-in map keeps its answers.
  dom.desk.addEventListener("pointermove", (event) => {
    if (!s.focused) return;
    if (event.target.closest?.("#focus-bar, #leave-focus")) return pointer.leave();      // over the controls the pointer is just a pointer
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
  dom.focusMode.addEventListener("click", () => focus(true));
  dom.leaveFocus.addEventListener("click", () => focus(false));
}
