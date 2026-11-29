// Focus mode's tour: a bar at the top of the desk says which stop of the map's tour (recipe.stops) the map is at, and
// its buttons, or PageDown and PageUp (what a presenter's remote sends), go to the next or the one before.
import { $, s, clone, typingAnywhere } from "./state.js";
import { on, tell } from "./store.js";
import { remember } from "./history.js";
import { allowed } from "./actions.js";
import { clearGesture } from "./view.js";
import { stopChanges, stepped } from "./stops-math.js";

const part = () => ({ bar: $("stops-bar"), back: $("stop-back"), next: $("stop-next"), name: $("stop-name") });

/** Shows the bar in focus mode when the map has stops, saying which one it is at. */
export function showStops() {
  const { bar, back, next, name } = part();
  const stops = s.focused && !s.browsing ? s.recipe?.stops ?? [] : [];
  bar.hidden = !stops.length;
  if (!stops.length) return;
  s.stopAt = Math.min(s.stopAt, stops.length - 1);
  const at = stops[s.stopAt];
  name.textContent = at ? `第 ${s.stopAt + 1}／${stops.length} 站${at.name ? `：${at.name}` : ""}` : `專注模式導覽 ${stops.length} 站：按 ▶ 開始`;
  back.disabled = s.stopAt <= 0;
  next.disabled = s.stopAt >= stops.length - 1;
}

/** Goes to stop `index` of the map's stops, on the screen shown: as a move of the map is (view.js commitGesture), drawn
 * at once whether or not settings redraw by themselves, and over any move still settling. */
export function goToStop(index) {
  const stops = s.recipe?.stops ?? [];
  if (!stops[index] || !allowed().view || !s.meta.frame) return;
  clearTimeout(s.settle);
  s.gesture = null;
  clearGesture();
  s.stopAt = index;
  const [[key, value]] = Object.entries(stopChanges(stops[index], s.meta));
  s.meta = { ...s.meta, view: { center: value.center, scale: value.scale } };       // a move made before it is drawn starts here
  s.history = remember(s.history, s.recipe);
  s.recipe = { ...clone(s.recipe), [key]: value };
  showStops();
  tell("view");
}

const step = (by) => goToStop(stepped(s.stopAt, by, (s.recipe?.stops ?? []).length));

// Controls that take PageDown and PageUp for themselves: a slider of the pointer's bar, a list.
const ownKeys = () => document.activeElement?.matches?.('input[type="range"], select');

export function bindStops() {
  const { back, next } = part();
  back.addEventListener("click", () => step(-1));
  next.addEventListener("click", () => step(1));
  document.addEventListener("keydown", (event) => {
    const by = { PageDown: 1, PageUp: -1 }[event.key];
    if (!by || event.metaKey || event.ctrlKey || event.altKey || !s.focused || !(s.recipe?.stops ?? []).length) return;
    if (typingAnywhere() || ownKeys() || document.querySelector("dialog[open]")) return;
    event.preventDefault();
    step(by);
  });
}

// The recipe changed under the bar (Undo, a file opened): the bar says what is there now.
on("recipe", showStops);
on("started", () => { s.stopAt = -1; showStops(); });
