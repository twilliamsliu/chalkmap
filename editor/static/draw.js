// The recipe changing and being drawn: settings applied, Undo and Redo, the request to the server and
// what comes of it.
import { buildControls, buildDisplay, openNoteRow } from "./controls.js";
import { remember, stepBack } from "./history.js";
import { newJob, cancelJob, waiting } from "./wait.js";
import { $, dom, s, clone, typing, typingAnywhere } from "./state.js";
import { showStatus, showMessage, showScale } from "./status.js";
import { syncActions, allowed } from "./actions.js";
import { showStart, resetMap, browse } from "./stage.js";
import { placePage } from "./page.js";
import { clearGesture } from "./view.js";
import { syncOutlines } from "./focus.js";
import { markRail } from "./looks.js";
import { openImporter } from "./import.js";
import { addNote, centreNote, shown, noteWarning, forgetWarnings, showAlert } from "./annotate.js";
import { checkDrawn, openPacks, showPackAlert } from "./packs.js";

const RENDER_DELAY_MS = 250;

export const RENDER_PATIENCE_MS = 120000;   // how long a drawing may take before the page gives up on it

const waitHolders = { card: $("busy"), dialog: $("wait") };

function assign(target, path, value) {
  const keys = path.split(".");
  const last = keys.pop();
  keys.reduce((node, key) => node[key], target)[last] = value;
}

// Applies {path: value, ...} to a copy of the recipe and redraws the controls. Once the user has
// started, it also draws, unless they turned automatic updating off.
export function set(changes) {
  if (s.opening) return;         // the recipe on screen is about to be replaced: a change now would be lost unasked
  const next = clone(s.browsing ? s.draft : s.recipe);
  for (const [path, value] of Object.entries(changes)) assign(next, path, value);
  if (s.browsing) {
    for (const key of ["size", "orientation"]) if (`page.${key}` in changes) s.paper = { ...s.paper, [key]: changes[`page.${key}`] };
    s.draft = next;
    showStart();
    return;
  }
  if (JSON.stringify(next) === JSON.stringify(s.recipe)) return;
  s.history = remember(s.history, s.recipe);
  show(next);
}

let mapShown = -1;             // the map the inspector was last built for

// Everything that shows the recipe's settings: the inspector, and the Display menu.
export function showSettings() {
  if (mapShown !== s.mapNumber) {           // another map: which note was unfolded, and what was said of the notes, were about the last one
    mapShown = s.mapNumber;
    openNoteRow("text", null);
    forgetWarnings();
  }
  buildControls(dom.form, s.recipe, s.options, s.meta, set, { importData: openImporter, addNote, centreNote, noteShown: shown, refresh: showSettings, openPacks });
  buildDisplay(dom.display, s.recipe, set);
  showAlert();
  showPackAlert();
  markRail();
}

// Puts `next` in place of the recipe: the settings follow, and so does the drawing unless automatic updating is off.
function show(next) {
  s.recipe = next;
  showSettings();
  if (dom.auto.checked) return schedule();
  s.stale = true;
  showStatus("設定已變更，按「更新預覽」重新出圖");
  syncActions();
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
  s.meta = { ...s.meta, view: moved.state.view };
  show(moved.state);
}

export function schedule(delay = RENDER_DELAY_MS) {
  clearTimeout(s.timer);
  s.timer = setTimeout(() => { s.timer = null; draw(); }, delay);
  syncActions();
}

// Sends a request and waits at most `patienceMs` for it, so a drawing that never ends cannot leave
// the page waiting, with its buttons off, for ever. Meanwhile `title` shows with a way to call it off:
// over the sheet, or with `modal` in front of everything. Called off, the error thrown has `cancelled` set.
export async function post(path, body, patienceMs, title, modal = false, job = newJob()) {
  const done = waiting(waitHolders, { job, title, modal });
  let response;
  try {
    response = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...body, job }),
      signal: AbortSignal.timeout(patienceMs) });
  } catch (error) {
    if (error.name !== "TimeoutError") throw new Error("連不上出圖程式，請重新打開「地理出圖」。");
    cancelJob(job);            // the server would go on drawing something nobody waits for
    throw new Error(`等了 ${patienceMs / 1000} 秒還沒有結果，這一次先放棄。可以再試一次，或把範圍、解析度調小。`);
  } finally {
    done();
  }
  if (response.ok) return response;
  let answer = {};
  try { answer = await response.json(); } catch { /* not JSON: the status says what there is to say */ }
  throw Object.assign(new Error(answer.error || `伺服器回應 ${response.status}`), { cancelled: answer.cancelled === true });
}

export async function draw() {
  // One request to the engine at a time: a drawing asked for during another, an export or an opening waits its turn.
  if (s.running || s.exporting || s.opening) { s.queued = true; syncActions(); return; }
  s.running = true;
  syncActions();
  showStatus("出圖中…", true);
  const began = performance.now();
  const sent = s.recipe;
  const map = s.mapNumber;
  s.drawing = newJob();
  try {
    const result = await (await post("/api/render", { recipe: sent, dpi: Number(dom.previewDpi.value) }, RENDER_PATIENCE_MS, "出圖中", false, s.drawing)).json();
    if (map !== s.mapNumber) return;       // the map was replaced meanwhile: this is a picture of the old one
    // Edits made while this drawing was on its way stay: only an unchanged recipe takes the server's
    // completed copy. The drawing still shows, and the queued one replaces it.
    const current = s.recipe === sent;
    if (current) { s.recipe = result.recipe; s.stale = false; }
    if (current && s.baseline === null) s.baseline = JSON.stringify(s.recipe);     // a new map as first drawn: nothing to lose yet
    s.failed = false;
    s.meta = current ? result.meta : { ...result.meta, view: s.meta.view || result.meta.view };
    s.lastGood = result.recipe;
    s.shownView = result.meta.view;
    dom.preview.src = result.image;
    await dom.preview.decode().catch(() => {});
    if (current) clearGesture();
    placePage();
    if (!typing()) showSettings();
    checkDrawn(result.meta);
    showMessage("");
    const seconds = ((performance.now() - began) / 1000).toFixed(1);
    showScale();
    // A note the new drawing has put out of place is said in place of the sheet's size, which is known by now.
    showStatus(`已更新　${noteWarning() || `紙張 ${s.meta.page.width} × ${s.meta.page.height} 公釐　出圖 ${seconds} 秒`}`);
  } catch (error) {
    if (map !== s.mapNumber) return;
    if (error.cancelled && !s.lastGood) return abandon();
    // The picture on screen is the last one that worked: the view goes back to it. (A view the engine
    // could not draw would also fail every later drawing.)
    if (s.recipe === sent && s.lastGood) s.recipe = { ...clone(s.recipe), view: s.lastGood.view };
    if (s.lastGood) s.meta = { ...s.meta, view: s.shownView };
    s.gesture = null;
    clearGesture();
    showScale();
    if (s.baseline === null) s.baseline = JSON.stringify(sent);      // never drawn, but the settings chosen since are still work
    if (error.cancelled) return calledOff();
    s.failed = true;
    showMessage(error.message);
    showStatus("沒有出圖");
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
