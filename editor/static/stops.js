// Going through the lesson's stops in focus mode: a bar at the top of the desk says which stop the map is at, and
// its buttons, or PageDown and PageUp (what a presenter's remote sends), go to the next or the one before.
import { $, s, typingAnywhere } from "./state.js";
import { set } from "./store.js";
import { allowed } from "./actions.js";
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
  name.textContent = at ? `第 ${s.stopAt + 1}／${stops.length} 站${at.name ? `：${at.name}` : ""}` : `上課路線 ${stops.length} 站：按 ▶ 開始`;
  back.disabled = s.stopAt <= 0;
  next.disabled = s.stopAt >= stops.length - 1;
}

/** Goes to stop `index` of the map's stops, on the screen shown. */
export function goToStop(index) {
  const stops = s.recipe?.stops ?? [];
  if (!stops[index] || !allowed().view || !s.meta.frame) return;
  s.stopAt = index;
  set(stopChanges(stops[index], s.meta));
  showStops();
}

const step = (by) => goToStop(stepped(s.stopAt, by, (s.recipe?.stops ?? []).length));

export function bindStops() {
  const { back, next } = part();
  back.addEventListener("click", () => step(-1));
  next.addEventListener("click", () => step(1));
  document.addEventListener("keydown", (event) => {
    const by = { PageDown: 1, PageUp: -1 }[event.key];
    if (!by || !s.focused || !(s.recipe?.stops ?? []).length || typingAnywhere() || document.querySelector("dialog[open]")) return;
    event.preventDefault();
    step(by);
  });
}
