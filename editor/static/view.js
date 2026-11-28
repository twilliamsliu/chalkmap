// Moving the map: dragging and zooming on the preview become a new view (centre and scale) in the recipe.
import { remember } from "./history.js";
import { $, dom, s, clone } from "./state.js";
import { showScale } from "./status.js";
import { syncActions, allowed } from "./actions.js";
import { set, tell } from "./store.js";
import { placePage } from "./page.js";
import { dropOutlines } from "./ring.js";
import { measuring } from "./measure.js";

const onCanvas = () => s.mode === "map";            // mode.js: the canvas keeps its own view (mode.js imports this module)

const VIEW_SETTLE_MS = 450;

const ZOOM_STEP = 1.5;

const WHEEL_ZOOM = 0.0015;

const WHEEL_LINE_PX = 16;      // Firefox reports wheel movement in lines

const KEY_PAN_PX = 40;

const EARTH_RADIUS = 6371000;

const SCALE_LIMITS = [1000, 400000000];

const HINT_SEEN = "hintSeen";

// While the view moves, the frame shows the last drawing shifted and scaled, so the hand has
// something to follow until the engine catches up.
function showGesture() {
  const perMm = Number(dom.page.dataset.perMm);
  const f = s.meta.frame;
  const [w, h] = [s.meta.page.width * perMm, s.meta.page.height * perMm];
  const [cx, cy] = [f.w * perMm / 2, f.h * perMm / 2];
  const z = s.gesture.zoom;
  dom.frame.dataset.moving = "true";
  dom.frame.style.backgroundImage = `url(${dom.preview.src})`;
  dom.frame.style.backgroundSize = `${w * z}px ${h * z}px`;
  dom.frame.style.backgroundPosition = `${cx - (f.x * perMm + cx) * z + s.gesture.dx}px ${cy - (f.y * perMm + cy) * z + s.gesture.dy}px`;
}

// Turns the gesture into a centre and scale. A pixel is 1/perMm millimetres of paper, which is
// scale/1000 times that in metres on the ground.
function commitGesture() {
  if (!s.gesture) return;
  const perMm = Number(dom.page.dataset.perMm);
  const { center, scale } = s.meta.view;
  const newScale = Math.min(SCALE_LIMITS[1], Math.max(SCALE_LIMITS[0], Math.round(scale / s.gesture.zoom)));
  const metresPerPx = newScale / 1000 / perMm;
  // The server says how many metres a degree is on this map: it differs between Taiwan's projection and the world's.
  const [perLon, perLat] = s.meta.metresPerDegree || [Math.PI / 180 * EARTH_RADIUS * Math.cos(center[1] * Math.PI / 180), Math.PI / 180 * EARTH_RADIUS];
  const latitude = Math.max(-85, Math.min(85, center[1] + s.gesture.dy * metresPerPx / perLat));
  const view = { center: [center[0] - s.gesture.dx * metresPerPx / perLon, latitude], scale: newScale };
  s.gesture = null;
  const key = onCanvas() ? "canvas" : "view";
  const held = s.recipe[key] ? { center: s.recipe[key].center, scale: s.recipe[key].scale } : null;
  if (JSON.stringify(view) === JSON.stringify(held)) { clearGesture(); syncActions(); return; }     // a move that came to nothing
  s.meta = { ...s.meta, view };
  showScale();
  s.history = remember(s.history, s.recipe);
  // The canvas's view keeps the canvas's size: a sheet with no view of its own shows the same ground.
  s.recipe = { ...clone(s.recipe), [key]: onCanvas() ? { ...view, width: s.meta.page.width, height: s.meta.page.height } : view };
  tell("view");
}

export function clearGesture() {
  delete dom.frame.dataset.moving;
  dom.frame.style.backgroundImage = "";
}

export function nudge(change) {
  if (!allowed().view) return;
  if (!dom.hint.hidden) {              // the hint has done its work once the map has been moved
    dom.hint.hidden = true;
    try { localStorage.setItem(HINT_SEEN, "1"); } catch { /* not remembered */ }
  }
  if (!s.gesture) dropOutlines();        // the picture is about to slide from under the outlines
  s.gesture = s.gesture || { dx: 0, dy: 0, zoom: 1 };
  s.gesture = { dx: s.gesture.dx + (change.dx || 0), dy: s.gesture.dy + (change.dy || 0), zoom: s.gesture.zoom * (change.zoom || 1) };
  showGesture();
  syncActions();
  clearTimeout(s.settle);
  s.settle = setTimeout(commitGesture, VIEW_SETTLE_MS);
}

export function bindView() {
  try { dom.hint.hidden = localStorage.getItem(HINT_SEEN) === "1"; } catch { /* storage is off: the hint shows */ }
  let last = null;
  dom.frame.addEventListener("pointerdown", (event) => {
    if (event.button !== 0 || !allowed().view || measuring()) return;      // a click while measuring is a point
    dom.frame.setPointerCapture(event.pointerId);
    last = { x: event.clientX, y: event.clientY };
    clearTimeout(s.settle);
  });
  dom.frame.addEventListener("pointermove", (event) => {
    if (!last) return;
    nudge({ dx: event.clientX - last.x, dy: event.clientY - last.y });
    clearTimeout(s.settle);
    last = { x: event.clientX, y: event.clientY };
  });
  const release = () => { if (last) { last = null; commitGesture(); } };
  dom.frame.addEventListener("pointerup", release);
  dom.frame.addEventListener("pointercancel", release);
  dom.frame.addEventListener("lostpointercapture", release);     // a sheet or another window took the pointer mid-drag
  window.addEventListener("blur", release);
  dom.page.addEventListener("wheel", (event) => {
    if (event.target !== dom.frame && !event.target.closest(".spot-inside, .note-handle")) return;     // over the map, or something drawn on it
    event.preventDefault();
    const pixels = event.deltaY * (event.deltaMode === WheelEvent.DOM_DELTA_LINE ? WHEEL_LINE_PX : 1);
    nudge({ zoom: Math.exp(-pixels * WHEEL_ZOOM) });
  }, { passive: false });
  dom.frame.addEventListener("keydown", (event) => {
    const moves = { ArrowLeft: { dx: KEY_PAN_PX }, ArrowRight: { dx: -KEY_PAN_PX }, ArrowUp: { dy: KEY_PAN_PX }, ArrowDown: { dy: -KEY_PAN_PX },
      "+": { zoom: ZOOM_STEP }, "=": { zoom: ZOOM_STEP }, "-": { zoom: 1 / ZOOM_STEP } };
    if (!moves[event.key]) return;
    event.preventDefault();
    nudge(moves[event.key]);
  });
  $("zoom-in").addEventListener("click", () => nudge({ zoom: ZOOM_STEP }));
  $("zoom-out").addEventListener("click", () => nudge({ zoom: 1 / ZOOM_STEP }));
  $("zoom-fit").addEventListener("click", () => { s.gesture = null; clearGesture(); set({ [onCanvas() ? "canvas" : "view"]: null }); });
  window.addEventListener("resize", placePage);
}
