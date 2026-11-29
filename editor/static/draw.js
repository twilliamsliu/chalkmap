// The recipe changing and being drawn: settings applied, Undo and Redo, the request to the server and
// what comes of it.
import { buildControls, buildDisplay, forgetLayerCards } from "./controls.js";
import { openNoteRow } from "./note-controls.js";
import { stepBack } from "./history.js";
import { newJob, post, RENDER_PATIENCE_MS } from "./wait.js";
import { dom, s, clone, typing, typingAnywhere } from "./state.js";
import { showStatus, showMessage, showScale } from "./status.js";
import { syncActions, allowed } from "./actions.js";
import { set, on } from "./store.js";
import { showStart, resetMap, browse } from "./stage.js";
import { placePage } from "./page.js";
import { canvasSize, viewKey, showCanvasLegend, withCanvasSize, backToShown } from "./mode.js";
import { clearGesture } from "./view.js";
import { syncOutlines } from "./focus.js";
import { markRail } from "./looks.js";
import { openImporter } from "./import.js";
import { openLibrary } from "./library.js";
import { addNote, centreNote, shown, noteWarning, forgetWarnings, showAlert } from "./annotate.js";
import { checkDrawn, openPacks, showPackAlert } from "./packs.js";

const RENDER_DELAY_MS = 250;

let mapShown = -1;             // the map the inspector was last built for

// Everything that shows the recipe's settings: the inspector, and the Display menu.
export function showSettings() {
  if (mapShown !== s.mapNumber) {           // another map: which note was unfolded, and what was said of the notes, were about the last one
    mapShown = s.mapNumber;
    openNoteRow("text", null);
    forgetWarnings();
    forgetLayerCards();
  }
  buildControls(dom.form, s.recipe, s.options, s.meta, set, { importData: openImporter, addNote, centreNote, noteShown: shown, refresh: showSettings, openPacks, openLibrary, screen: () => s.meta });
  buildDisplay(dom.display, s.recipe, set);
  showAlert();
  showPackAlert();
  markRail();
}

// The recipe changed: the settings follow, and so does the drawing unless automatic updating is off.
function changed() {
  showSettings();
  if (dom.auto.checked) return schedule();
  s.stale = true;
  showStatus("設定已變更，按「更新預覽」重新出圖");
  syncActions();
}

// Puts `next` in place of the recipe, as Undo and Redo do.
function show(next) {
  s.recipe = next;
  changed();
}

// Undo (`step` is stepBack) or Redo (stepForward). In a text box it is the typing that is undone.
export function travel(step) {
  if (typingAnywhere()) { document.execCommand(step === stepBack ? "undo" : "redo"); return; }
  if (!allowed()[step === stepBack ? "undo" : "redo"]) return;
  const moved = step(s.history, s.recipe);
  if (!moved) return;
  s.history = moved.history;
  clearTimeout(s.settle);
  s.gesture = null;
  clearGesture();
  // The view on screen is no longer the recipe's: until the next drawing says what a fitted view is, there is none to move.
  const kept = moved.state[viewKey()];
  s.meta = { ...s.meta, view: kept ? { center: kept.center, scale: kept.scale } : null };
  show(moved.state);
}

export function schedule(delay = RENDER_DELAY_MS) {
  clearTimeout(s.timer);
  dom.page.dataset.due = "true";                 // a drawing is coming: the page tests wait for it as for one under way
  s.timer = setTimeout(() => { s.timer = null; dom.page.dataset.due = "false"; draw(); }, delay);
  syncActions();
}

// A drawing came back for the map on screen. Edits made while it was on its way stay: only an unchanged
// recipe takes the server's completed copy. The drawing still shows, and the queued one replaces it.
async function showDrawn(result, sent, began) {
  const current = s.recipe === sent;
  // The canvas's size is kept as drawn, which is no change of the user's: a map not changed stays so, and Undo does not hear of it.
  const fitted = withCanvasSize(result.recipe, result.meta);
  if (current && fitted !== result.recipe && s.baseline === JSON.stringify(result.recipe)) s.baseline = JSON.stringify(fitted);
  if (current) { s.recipe = fitted; s.stale = false; }
  if (current && s.baseline === null) s.baseline = JSON.stringify(s.recipe);     // a new map as first drawn: nothing to lose yet
  s.failed = false;
  s.meta = current ? result.meta : { ...result.meta, view: s.meta.view || result.meta.view };
  s.lastGood = fitted;
  s.shownView = result.meta.view;
  dom.preview.src = result.image;
  await dom.preview.decode().catch(() => {});
  if (current) clearGesture();
  placePage();
  showCanvasLegend();
  if (!typing()) showSettings();
  checkDrawn(result.meta);
  showMessage("");
  const seconds = ((performance.now() - began) / 1000).toFixed(1);
  showScale();
  // A note the new drawing has put out of place is said in place of the sheet's size, which is known by now.
  showStatus(`已更新　${noteWarning() || `${s.meta.canvas ? "地圖畫面" : `紙張 ${s.meta.page.width} × ${s.meta.page.height} 公釐`}　出圖 ${seconds} 秒`}`);
  dom.page.dataset.drawn = String(Number(dom.page.dataset.drawn ?? 0) + 1);      // how many drawings have come back: for the page tests
}

// A drawing failed or was called off, for the map on screen.
function drawFailed(error, sent) {
  if (error.cancelled && !s.lastGood) return abandon();
  backToShown();
  // The picture on screen is the last one that worked: the view goes back to it. (A view the engine
  // could not draw would also fail every later drawing.)
  if (s.recipe === sent && s.lastGood) s.recipe = { ...clone(s.recipe), [viewKey()]: s.lastGood[viewKey()] };
  if (s.lastGood) s.meta = { ...s.meta, view: s.shownView };
  s.gesture = null;
  clearGesture();
  showScale();
  if (s.baseline === null) s.baseline = JSON.stringify(sent);      // never drawn, but the settings chosen since are still work
  if (error.cancelled) return calledOff();
  s.failed = true;
  showMessage(error.message);
  showStatus("沒有出圖");
}

export async function draw() {
  // One request to the engine at a time: a drawing asked for during another, an export or an opening waits its turn.
  if (s.running || s.exporting || s.opening) { s.queued = true; syncActions(); return; }
  s.running = true;
  syncActions();
  showStatus("出圖中⋯", true);
  const began = performance.now();
  const sent = s.recipe;
  const map = s.mapNumber;
  s.drawing = newJob();
  try {
    const result = await (await post("/api/render", { recipe: sent, dpi: Number(dom.previewDpi.value), canvas: canvasSize() },
      RENDER_PATIENCE_MS, "出圖中", false, s.drawing)).json();
    if (map !== s.mapNumber) return;       // the map was replaced meanwhile: this is a picture of the old one
    await showDrawn(result, sent, began);
  } catch (error) {
    if (map !== s.mapNumber) return;
    return drawFailed(error, sent);
  } finally {
    s.running = false;
    s.drawing = null;
    if (s.queued) { s.queued = false; draw(); }
    syncActions();
    syncOutlines();            // the picture on screen, new or the one before, has its counties to light again
  }
}

// A drawing was called off with an earlier one on screen: that one stays, and the settings may be ahead of it.
function calledOff() {
  s.queued = false;              // what waited behind it would be as slow
  s.stale = JSON.stringify(s.recipe) !== JSON.stringify(s.lastGood);
  if (!typing()) showSettings();
  showStatus(s.stale ? "已取消出圖。畫面還是上一張，按「更新預覽」可以重畫" : "已取消出圖");
}

// The first drawing of a map was called off: there is nothing to show, so back to the first screen.
function abandon() {
  s.started = false;
  resetMap();
  if (s.browsing) showStart();   // already there, picking the next: what was picked stays
  else browse();
  showStatus("已取消出圖");
}

// What the modules under this one tell of: the recipe, the map and the engine.
on("recipe", changed);
on("view", () => schedule(0));
on("started", () => { showSettings(); draw(); });
on("inspector", showSettings);
on("free", () => { if (s.queued) { s.queued = false; draw(); } });
on("packs", ({ redraw }) => {
  if (s.started && !typing()) showSettings();     // which shows the alert too
  else showPackAlert();
  if (redraw) schedule(0);
});
