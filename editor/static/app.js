// The editor: holds the recipe, asks the server to draw it, and turns dragging and zooming on the
// preview into a new view (centre and scale) in the recipe.
import { buildControls, buildDisplay, showTab, currentTab, baseChanges, el } from "./controls.js";
import { buildStart } from "./start.js";
import { buildGallery, buildRecent, segments } from "./gallery.js";
import { OFFERED, readPrefs, withPref, shownTheme, readLook, withLook, LOOK_DEFAULTS, LOOK_RANGES } from "./prefs.js";
import { emptyHistory, remember, stepBack, stepForward } from "./history.js";
import { newJob, cancelJob, waiting } from "./wait.js";
import { editInPlace, placeInPlace } from "./inline.js";
import { keepPicture, pictureOf, forgetOthers } from "./thumbs.js";
import { createPointer } from "./pointer.js";

const RENDER_DELAY_MS = 250;
const VIEW_SETTLE_MS = 450;
const ZOOM_STEP = 1.5;
const WHEEL_ZOOM = 0.0015;
const WHEEL_LINE_PX = 16;      // Firefox reports wheel movement in lines
const KEY_PAN_PX = 40;
const EARTH_RADIUS = 6371000;
const SCALE_LIMITS = [1000, 400000000];
const RECIPE_EXTENSION = "geomap";   // a recipe file: JSON inside, under an extension of its own rather than .json
const DOWNLOAD_KEPT_MS = 1000;       // how long a browser needs the download's address
const HOSTED_DOWNLOAD_KEPT_MS = 600000;   // a shell reads it only after the user has chosen where to save
const RENDER_PATIENCE_MS = 120000;   // how long a drawing may take before the page gives up on it
const EXPORT_PATIENCE_MS = 300000;
const EXPORT_DPI_TITLE = "匯出 PNG 的解析度";
// The things on the sheet that can be clicked in the preview, by the server's names for them.
const SPOT_NAMES = { title: "標題", subtitle: "副標題", legend: "圖例", northArrow: "指北針", scaleBar: "比例尺", sources: "資料來源", insets: "插圖框" };
const FLASH_MS = 1700;               // how long a setting stays marked after its element was clicked (style.css .flash)

const $ = (id) => document.getElementById(id);
const dom = { form: $("controls"), page: $("page"), preview: $("preview"), frame: $("frame"), desk: $("desk"),
  status: $("status"), message: $("message"), start: $("start"), spots: $("spots"), gallery: $("gallery"), work: $("work"),
  grid: $("template-grid"), paperSize: $("paper-size"), paperTurn: $("paper-turn"), templatesView: $("templates-view"),
  customView: $("custom-view"), galleryStatus: $("gallery-status"), recentHolder: $("recent"), recentList: $("recent-list"),
  openFromGallery: $("open-from-gallery"), openFromWork: $("open-from-work"), scale: $("scale"), exportMenu: $("export-menu"),
  exportNote: $("export-note"), displayMenu: $("display-menu"), display: $("display-list"), rail: $("rail"),
  settings: $("settings"), prefTheme: $("pref-theme"), prefSide: $("pref-side"), togglePanel: $("toggle-panel"),
  togglePanelLabel: $("toggle-panel-label"), prefText: $("pref-text"), prefPointer: $("pref-pointer"), focusBar: $("focus-bar"), focusPointer: $("focus-pointer"), focusColour: $("focus-colour"),
  focusSize: $("focus-size"), focusStrength: $("focus-strength"), focusReset: $("focus-reset"), focusMode: $("focus-mode"), leaveFocus: $("leave-focus"), pointer: $("pointer"),
  auto: $("auto-update"), refresh: $("refresh"), hint: $("hint"), previewDpi: $("preview-dpi"), exportDpi: $("export-dpi"),
  exportPng: $("export-png"), exportPdf: $("export-pdf"), save: $("save-recipe"), fresh: $("new-recipe"), open: $("open-recipe"),
  undo: $("undo"), redo: $("redo"), print: $("print-map"), statusAction: $("status-action"), backToMap: $("back-to-map") };
const waitHolders = { card: $("busy"), dialog: $("wait") };
const pointer = createPointer({ page: dom.page, desk: dom.desk, ring: dom.pointer });
const OUTLINES_PATIENCE_MS = 15000;

const HINT_SEEN = "hintSeen";
// The browser's storage, or a stand-in that keeps nothing when storage is turned off.
const storage = (() => { try { return window.localStorage; } catch { return { getItem: () => null, setItem: () => {} }; } })();
// Everything that changes while the page is up, in one place.
const s = {
  outlinesAsked: 0,   // counts the requests for county outlines, so only the answer to the latest is used
  options: null,
  recipe: null,
  meta: {},
  timer: null,
  running: false,
  queued: false,
  gesture: null,   // {dx, dy, zoom} in screen pixels and a zoom factor, while the view is being moved
  lastGood: null,   // the last recipe the server drew
  started: false,   // a map is held: drawn, or on its way to being drawn
  browsing: true,   // the first screen is up, over the map if one is held
  draft: null,   // on the first screen: the recipe being picked there, not yet a map
  mapNumber: 0,   // goes up when the map held is replaced, so a drawing of the old one is dropped when it arrives
  shownView: null,   // the view of the drawing on screen
  drawing: null,   // the name of the preview being drawn, to call it off by
  exporting: false,   // a file is being made for export
  opening: false,   // a recipe file is being read and drawn
  stale: false,   // settings changed with automatic updating off: the preview is not this recipe
  failed: false,   // the last drawing did not succeed
  baseline: null,   // the recipe, as text, when it was last opened, saved or first drawn; null before that
  documentName: null,   // the file this map was opened from or saved to, if any
  pendingSave: null,   // the recipe text handed to a shell to save, until it says the file is written
  history: emptyHistory(),   // the recipes before each change made since this map was started or opened
  recent: [],   // in a shell: the files opened or saved lately, newest first, each {name, key}
  focused: false,   // focus mode: only the sheet shows
  chosen: null,   // on the first screen: the template picked, by its id
  customising: false,   // on the first screen: setting a map up from scratch, not picking a template
  paper: {},   // on the first screen: the paper size and turn the user picked, kept from one template to the next
  prefs: readPrefs(storage),   // the look and layout this user likes: prefs.js
  look: readLook(storage),   // how the pointer of focus mode looks: prefs.js
  visiting: false,   // preferences came with the link, for this visit only (see start)
  afterLeaving: null,   // in a shell: what to do once it has asked about the unsaved changes and they are saved or given up
  asks: 0,
  settle: null,
};
const systemDark = window.matchMedia("(prefers-color-scheme: dark)");
const THEMES = [["system", "跟隨系統"], ["light", "淺色"], ["dark", "深色"]];
const SIDES = [["left", "靠左"], ["right", "靠右"]];
const POINTERS = [["both", "光圈＋縣市"], ["ring", "光圈"], ["county", "縣市"], ["none", "關閉"]];
const TEXT_SIZES = [["small", "小"], ["normal", "標準"], ["large", "大"], ["xlarge", "特大"], ["xxlarge", "超大"], ["huge", "最大"]];
// The sheet's texts that can be typed where they stand: their sizes in points, as translate.py sets them (wide page, narrow page).
const TYPED_IN_PLACE = { title: { points: [20, 15], bold: true }, subtitle: { points: [10.5, 9], bold: false } };
const WIDE_PAGE_MM = 190;
const DISCARD_QUESTION = "這張圖有還沒儲存的更動。要放棄這些更動嗎？";

// Whether closing this map now would lose work: it differs from what was opened, saved or first drawn.
const edited = () => s.started && s.baseline !== null && JSON.stringify(s.recipe) !== s.baseline;

// Whether `action`, which replaces this map, may go ahead now. With unsaved changes a browser asks
// whether to throw them away; a shell asks whether to save them first, and answers later through
// `geomapsEditor.proceed` (then `action` runs) or `geomapsEditor.stay`.
function mayLeave(action) {
  if (!edited()) return true;
  if (!s.options.hosted) return window.confirm(DISCARD_QUESTION);
  if (s.afterLeaving) return false;      // the shell's question is already up
  s.afterLeaving = action;
  tellHost("unsaved", { ask: ++s.asks });
  return false;
}

// True while the user is in a text box of the rail: rebuilding it then would throw away what they typed.
const typing = () => (dom.form.contains(document.activeElement) || document.activeElement?.classList.contains("inline-edit"))
  && document.activeElement.matches("input[type=text], input[type=number], textarea");

const clone = (value) => JSON.parse(JSON.stringify(value));

function assign(target, path, value) {
  const keys = path.split(".");
  const last = keys.pop();
  keys.reduce((node, key) => node[key], target)[last] = value;
}

// Applies {path: value, ...} to a copy of the recipe and redraws the controls. Once the user has
// started, it also draws, unless they turned automatic updating off.
function set(changes) {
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

// Changes one preference and makes the page follow.
function prefer(key, value) {
  // Putting the panel away takes the control in use with it: the focus goes to the button that brings it back.
  const leaving = key === "panelOpen" && !value && dom.form.contains(document.activeElement);
  s.prefs = withPref(storage, s.prefs, key, value);
  applyPrefs();
  if (key === "pointer") syncOutlines();
  if (leaving) dom.togglePanel.focus();
}

// Marks, on the rail, the tab whose panel is showing; none while the panel is put away.
function markRail() {
  for (const tab of dom.rail.querySelectorAll("[data-tab]")) {
    tab.setAttribute("aria-pressed", String(s.prefs.panelOpen && tab.dataset.tab === currentTab()));
  }
}

// Makes the page look and lie as the preferences say, and tells a shell the theme so its window matches.
function applyPrefs() {
  const root = document.documentElement;
  root.dataset.theme = shownTheme(s.prefs.theme, systemDark.matches);
  root.dataset.text = s.prefs.textSize;
  segments(dom.prefText, TEXT_SIZES, s.prefs.textSize, (value) => prefer("textSize", value));
  segments(dom.prefPointer, POINTERS, s.prefs.pointer, (value) => prefer("pointer", value));
  segments(dom.focusPointer, POINTERS, s.prefs.pointer, (value) => prefer("pointer", value));
  showLook();
  dom.work.dataset.side = s.prefs.panelSide;
  dom.work.dataset.panel = s.prefs.panelOpen ? "open" : "closed";
  dom.togglePanelLabel.textContent = s.prefs.panelOpen ? "收起" : "展開";
  dom.togglePanel.setAttribute("aria-expanded", String(s.prefs.panelOpen));
  segments(dom.prefTheme, THEMES, s.prefs.theme, (value) => prefer("theme", value));
  segments(dom.prefSide, SIDES, s.prefs.panelSide, (value) => prefer("panelSide", value));
  markRail();
  if (!s.visiting) tellHost("theme", { theme: s.prefs.theme });      // a shell keeps it for its next launch: not a look tried for one visit
  placePage();           // the desk is wider or narrower than it was
}

// A press on the rail: the tab comes forward; pressed again while showing, the panel is put away.
function pickTab(key) {
  if (s.prefs.panelOpen && currentTab() === key) return prefer("panelOpen", false);
  showTab(dom.form, key);
  if (!s.prefs.panelOpen) prefer("panelOpen", true);
  markRail();
}

// Everything that shows the recipe's settings: the inspector, and the Display menu.
function showSettings() {
  buildControls(dom.form, s.recipe, s.options, s.meta, set);
  buildDisplay(dom.display, s.recipe, set);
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
function travel(step) {
  if (typing()) { document.execCommand(step === stepBack ? "undo" : "redo"); return; }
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

// The first screen as it stands: the wall of templates, or the step-by-step form.
function openSettings() {
  if (!dom.settings.open) dom.settings.showModal();
  syncActions();           // menus and keys stand down while it is up
}

function showStart() {
  dom.templatesView.hidden = s.customising;
  dom.customView.hidden = !s.customising;
  $("show-templates").setAttribute("aria-current", String(!s.customising));
  dom.backToMap.hidden = !s.started;         // with a map held, this screen was only come to for a look
  if (s.customising) buildStart(dom.start, s.draft, s.options, set, begin);
  else buildGallery(dom, { chosen: s.chosen, recipe: s.draft }, s.options, { choose, start: (id) => { choose(id); begin(); }, custom, set });
  buildRecent(dom.recentHolder, dom.recentList, (s.options.hosted ? s.recent : []).map(({ name, key }) => ({ name, picture: pictureOf(storage, key) })),
    (index) => tellHost("openRecent", { index, ask: ++s.asks }, true));
}

// Picks a template: its recipe, on the size of paper already chosen.
function choose(id) {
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

// Why the picture cannot be exported now, or "" when it can. The file must be the picture on screen,
// so anything still on its way to the preview blocks it.
function exportBlocked() {
  if (!s.started) return "還沒有出圖";
  if (s.browsing) return "先回到地圖";
  if (s.exporting) return "正在匯出";
  if (s.opening) return "正在打開地圖檔";
  if (s.running || s.queued || s.timer !== null || s.gesture) return "正在出圖，完成後才能匯出";
  if (s.stale) return "設定改過了，先按「更新預覽」";
  if (s.failed || !s.lastGood) return "這張圖沒有畫成功，沒有東西可以匯出";
  return "";
}

// Turns the file and view buttons on and off to match what is going on. One request to the engine
// at a time: while it draws, exports or opens a file, nothing else can be started.
function syncActions() {
  const can = allowed();
  const blocked = exportBlocked();
  for (const control of [dom.exportPng, dom.exportPdf, dom.exportDpi]) control.disabled = !can.export;
  dom.exportPng.title = blocked;
  dom.exportPdf.title = blocked;
  dom.exportDpi.title = blocked || EXPORT_DPI_TITLE;
  dom.save.disabled = !can.save;
  dom.fresh.disabled = !can.fresh;
  dom.open.disabled = !can.open;
  dom.openFromGallery.disabled = !can.open;
  dom.openFromWork.disabled = !can.open;
  dom.exportNote.textContent = blocked;
  dom.exportNote.hidden = !blocked;
  dom.refresh.disabled = !can.refresh;
  dom.undo.disabled = !can.undo;
  dom.redo.disabled = !can.redo;
  dom.print.disabled = !can.export;
  dom.print.title = blocked;
  dom.form.inert = s.opening;    // the settings belong to the map being replaced
  tellHost("actions", { can });
  tellHost("document", { name: s.started ? s.documentName : null, edited: edited(), started: s.started });
}

// What may be done at this moment. The buttons, a shell's menus and its commands all follow this.
function allowed() {
  // The settings dialog is in front: nothing behind it may be changed from a menu or a key.
  if (dom.settings.open) return { settings: true };
  const working = s.running || s.queued || s.exporting || s.opening;
  const steady = s.started && !s.browsing && !s.opening && !s.exporting;            // the recipe may be changed now
  return { fresh: s.started && !s.browsing && !working, open: !working, save: s.started && !working, export: !exportBlocked(),
    refresh: steady && !working, view: steady && Boolean(s.meta.view), settings: true, panel: s.started && !s.browsing && !s.focused,
    focus: s.started && !s.browsing,
    undo: steady && (typing() || s.history.past.length > 0), redo: steady && (typing() || s.history.future.length > 0) };
}

// Sends news to an application shell, if there is one. A report of how things stand is sent only when it
// differs from the last of its kind; a request (`request` true) is sent every time.
const told = new Map();
function tellHost(kind, detail, request = false) {
  const handler = window.webkit?.messageHandlers?.geomaps;
  const body = JSON.stringify({ kind, ...detail });
  if (!handler || (!request && told.get(kind) === body)) return;
  if (!request) told.set(kind, body);
  handler.postMessage(body);
}

// Shows the first screen (nothing drawn) or the workbench (toolbar, sheet, inspector).
function showStage() {
  if (s.browsing) s.focused = false;
  dom.gallery.hidden = !s.browsing;
  dom.work.hidden = s.browsing;
  dom.work.dataset.focus = s.focused ? "on" : "off";
  dom.leaveFocus.hidden = !s.focused;
  dom.focusBar.hidden = !s.focused;
  if (!s.focused) pointer.leave();
  dom.print.hidden = !s.options.hosted;      // printing is the shell's: a browser has its own
  dom.exportMenu.open = false;
  dom.displayMenu.open = false;
  syncActions();
}

// Makes the recipe picked on the first screen the map. With a map already held, that one is replaced:
// asked about first if it has unsaved changes.
function begin() {
  const replace = () => {
    if (!s.browsing) return;     // a second press of the button, or the answer to a question asked before something else happened
    resetMap();
    s.recipe = s.draft;
    s.started = true;
    s.browsing = false;
    showStage();
    showSettings();
    draw();
  };
  if (s.browsing && (!s.started || mayLeave(replace))) replace();
}

// Forgets the map held: what was drawn, its file, its history.
function resetMap() {
  if (s.drawing) cancelJob(s.drawing);     // nobody waits for a picture of the map being replaced, and the next one would wait behind it
  s.mapNumber += 1;
  s.meta = {};
  s.gesture = null;
  s.lastGood = null;
  s.shownView = null;
  s.stale = false;
  s.failed = false;
  s.queued = false;
  clearTimeout(s.timer);
  s.timer = null;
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
function browse() {
  if (typing()) document.activeElement.blur();     // what was typed goes to the map, not to the screen that is coming up
  s.browsing = true;
  s.customising = false;
  s.paper = {};
  s.chosen = s.options.templates[0]?.id ?? null;
  s.draft = clone(s.options.templates[0]?.recipe ?? s.options.default);
  showStage();
  showStart();
  if (!s.started) showStatus("");
  else dom.backToMap.focus();          // the button pressed to get here is hidden now
}

// Leaves the first screen for the map held, untouched since it was left.
function backToMap() {
  if (!s.started || !s.browsing) return;
  s.browsing = false;
  showStage();
  placePage();
  dom.fresh.focus();
}

function schedule(delay = RENDER_DELAY_MS) {
  clearTimeout(s.timer);
  s.timer = setTimeout(() => { s.timer = null; draw(); }, delay);
  syncActions();
}

// `action`, when given, is what the button beside the words does (a shell showing a saved file in the Finder).
function showStatus(textContent, busy = false, action = null) {
  for (const line of [dom.status, dom.galleryStatus]) {       // the workbench's status bar, and the first screen's line
    line.textContent = textContent;
    line.dataset.busy = String(busy);
  }
  dom.status.title = textContent;      // in a narrow window the line is cut short: the whole of it on hover
  dom.page.dataset.busy = String(busy);
  dom.statusAction.hidden = !action;
  dom.statusAction.onclick = action;
}

// An error, over the sheet. On the first screen there is no sheet: it goes on that screen's status line.
function showMessage(textContent) {
  dom.message.textContent = textContent || "";
  dom.message.hidden = !textContent;
  if (textContent && s.browsing) showStatus(textContent);
}

// The scale in the toolbar, between the zoom buttons.
function showScale() {
  dom.scale.textContent = s.meta.view ? `1 : ${s.meta.view.scale.toLocaleString("zh-TW")}` : "—";
}

// Sends a request and waits at most `patienceMs` for it, so a drawing that never ends cannot leave
// the page waiting, with its buttons off, for ever. Meanwhile `title` shows with a way to call it off:
// over the sheet, or with `modal` in front of everything. Called off, the error thrown has `cancelled` set.
async function post(path, body, patienceMs, title, modal = false, job = newJob()) {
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

async function draw() {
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
    showMessage("");
    const seconds = ((performance.now() - began) / 1000).toFixed(1);
    showScale();
    showStatus(`已更新　紙張 ${s.meta.page.width} × ${s.meta.page.height} 公釐　出圖 ${seconds} 秒`);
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

// Sizes the sheet to fit the desk and lays the draggable frame over the map.
function placePage() {
  if (!s.meta.page) return;
  const room = dom.desk.getBoundingClientRect();
  const pad = 48;
  const perMm = Math.max(0.5, Math.min((room.width - pad) / s.meta.page.width, (room.height - pad) / s.meta.page.height));
  dom.page.style.width = `${s.meta.page.width * perMm}px`;
  dom.page.style.height = `${s.meta.page.height * perMm}px`;
  dom.page.dataset.perMm = String(perMm);
  const f = s.meta.frame;
  Object.assign(dom.frame.style, { left: `${f.x * perMm}px`, top: `${f.y * perMm}px`, width: `${f.w * perMm}px`, height: `${f.h * perMm}px` });
  placeSpots(perMm);
  placeInPlace(dom.page, perMm);
}

// Lays a button over each element of the sheet (title, legend, north arrow...), where the server says
// it was drawn. The preview is one picture; these are what make its parts something to click.
function placeSpots(perMm) {
  const f = s.meta.frame;
  const inFrame = (e) => e.x >= f.x && e.y >= f.y && e.x + e.w <= f.x + f.w && e.y + e.h <= f.y + f.h;
  const spots = (s.meta.elements || []).filter((e) => Object.hasOwn(SPOT_NAMES, e.key)).map((e) => {
    const name = SPOT_NAMES[e.key];
    const spot = el("button", { type: "button", class: inFrame(e) ? "spot spot-inside" : "spot", "aria-label": `${name}：跳到它的設定`,
      title: Object.hasOwn(TYPED_IN_PLACE, e.key) ? `點一下，直接改${name}` : `點一下，跳到「${name}」的設定`,
      onclick: () => (Object.hasOwn(TYPED_IN_PLACE, e.key) ? typeInPlace(e) : reveal(e.key)) });
    Object.assign(spot.style, { left: `${e.x * perMm}px`, top: `${e.y * perMm}px`, width: `${e.w * perMm}px`, height: `${e.h * perMm}px` });
    return spot;
  });
  dom.spots.replaceChildren(...spots);
}

// The title or subtitle, typed where it stands on the sheet. `e` is the element as the server placed it.
function typeInPlace(e) {
  if (s.opening || s.exporting) return;    // the map is being replaced, or a file made of it
  const { points, bold } = TYPED_IN_PLACE[e.key];
  editInPlace(dom.page, e, { value: s.recipe[e.key], points: points[s.meta.page.width >= WIDE_PAGE_MM ? 0 : 1], bold,
    perMm: Number(dom.page.dataset.perMm), label: SPOT_NAMES[e.key], font: s.recipe.font }, (value) => set({ [e.key]: value }),
  () => { if (s.started && !typing()) showSettings(); });     // a drawing that ended meanwhile left the inspector as it was
}

// Makes the pointer of focus mode look as `look` says, and the bar's controls show it. With the ring off its size
// has nothing to set; with ring and county both off, nothing has.
function showLook() {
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
// Whether the picture on screen is standing still: nothing on its way to replace it, and it is not being moved.
const settled = () => !s.running && !s.queued && s.timer === null && !s.gesture;

// What is drawn over the map, where no county is lit: the legend, the north arrow, the scale bar, the inset maps.
const OVER_THE_MAP = ["legend", "northArrow", "scaleBar", "insets"];
const onTheMap = () => (s.meta.elements || []).filter((element) => OVER_THE_MAP.includes(element.key));

// Takes the county outlines away, and drops any answer still on its way: the picture is changing.
function dropOutlines() {
  s.outlinesAsked += 1;
  pointer.clear();
}

// Fetches where the counties of the drawing on screen lie, when they are to be lit; else takes them away.
// Failing only means no county lights up: the ring still follows the pointer.
async function syncOutlines() {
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
function focus(on) {
  if (on === s.focused || (on && !allowed().focus)) return;
  s.focused = on;
  showStage();
  placePage();
  syncOutlines();
  (on ? dom.leaveFocus : dom.focusMode).focus();
}

// Keeps the picture on screen as the picture of the file a shell names by `key`: the one just opened or
// saved. Only while the two are the same thing: nothing changed since, and the drawing is of these settings.
function rememberPicture(key) {
  if (!s.started || edited() || s.stale || s.failed || !s.lastGood || s.running || s.queued || s.timer !== null) return;
  keepPicture(storage, key, dom.preview);
  if (s.browsing) showStart();
}

// Opens the group of settings that edits one element of the sheet, brings its control into view and
// marks it for a moment, so the eye lands on what was just clicked.
function reveal(key) {
  if (s.focused) return;         // nothing to bring forward: the inspector and the toolbar are put away
  const control = dom.form.querySelector(`[data-target="${key}"]`) || dom.display.querySelector(`[data-target="${key}"]`);
  if (!control) return;
  const panel = control.closest(".tab-panel");
  if (panel) {
    showTab(dom.form, panel.dataset.tab);
    if (!s.prefs.panelOpen) prefer("panelOpen", true);
    markRail();
  } else {
    // An element with nothing to set but whether it is drawn: its switch is in the Display menu. Opened once
    // this click is over, or the rule that a click outside a menu closes it would shut it again at once.
    return setTimeout(() => { dom.displayMenu.open = true; mark(control, key); });
  }
  mark(control, key);
}

// Brings a setting into view and marks it for a moment, so the eye lands on it.
function mark(control, key) {
  control.scrollIntoView({ block: "center" });
  control.querySelector("input[type=text], textarea, select, input")?.focus({ preventScroll: true });
  control.classList.remove("flash");
  void control.offsetWidth;            // the mark plays again on a second click
  control.classList.add("flash");
  setTimeout(() => control.classList.remove("flash"), FLASH_MS);
  showStatus(`已經打開「${SPOT_NAMES[key]}」的設定`);
}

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
  if (JSON.stringify(view) === JSON.stringify(s.recipe.view)) { clearGesture(); syncActions(); return; }     // a move that came to nothing
  s.meta = { ...s.meta, view };
  showScale();
  s.history = remember(s.history, s.recipe);
  s.recipe = { ...clone(s.recipe), view };
  schedule(0);
}

function clearGesture() {
  delete dom.frame.dataset.moving;
  dom.frame.style.backgroundImage = "";
}

function nudge(change) {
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

function bindView() {
  let last = null;
  dom.frame.addEventListener("pointerdown", (event) => {
    if (event.button !== 0 || !allowed().view) return;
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
    if (event.target !== dom.frame && !event.target.closest(".spot-inside")) return;     // over the map, or something drawn on it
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
  $("zoom-fit").addEventListener("click", () => { s.gesture = null; clearGesture(); set({ view: null }); });
  window.addEventListener("resize", placePage);
}

function download(blob, name) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), s.options.hosted ? HOSTED_DOWNLOAD_KEPT_MS : DOWNLOAD_KEPT_MS);
}

const fileName = (extension) => `${(s.recipe.title || "地圖").replace(/[\\/:*?"<>|\s]+/g, "_")}.${extension}`;

// A browser saves a download by itself. An application shell asks where first and reports the outcome
// through `geomapsEditor.say`, so until then the page only knows the question is on screen.
const saving = (name) => (s.options.hosted ? `請選擇「${name}」要存在哪裡` : `已存成 ${name}`);
// A shell writes over the file this map came from without asking, when it knows the file (it may not: then its panel says the rest).
const savingRecipe = (name, elsewhere) => (s.options.hosted && !elsewhere && s.documentName === name ? "儲存中…" : saving(name));

// `elsewhere` is Save As: a shell that knows this map's file writes over it unless told to ask where.
function saveRecipe(elsewhere = false) {
  const name = s.documentName?.endsWith(`.${RECIPE_EXTENSION}`) ? s.documentName : fileName(RECIPE_EXTENSION);
  tellHost("saving", { elsewhere, ask: ++s.asks }, true);
  download(new Blob([JSON.stringify(s.recipe, null, 2)], { type: "application/json" }), name);
  s.pendingSave = JSON.stringify(s.recipe);
  showStatus(savingRecipe(name, elsewhere));
  if (!s.options.hosted) recipeSaved(name);          // a browser gives no word back: take it as written
}

// The file is written (a shell says so, with the name the user gave it): these changes are no longer at risk.
function recipeSaved(name) {
  if (s.pendingSave !== null) { s.baseline = s.pendingSave; s.documentName = name; s.pendingSave = null; }
  syncActions();
}

async function exportAs(format) {
  if (exportBlocked()) return;
  s.exporting = true;
  syncActions();
  showStatus(`匯出 ${format.toUpperCase()} 中…`, true);
  try {
    const made = await post("/api/export", { recipe: s.recipe, format, dpi: Number(dom.exportDpi.value) }, EXPORT_PATIENCE_MS, `匯出 ${format.toUpperCase()} 中`, true);
    download(await made.blob(), fileName(format));
    showStatus(saving(fileName(format)));
  } catch (error) {
    if (!error.cancelled) showMessage(error.message);
    showStatus(error.cancelled ? "已取消匯出" : "匯出失敗");
  } finally {
    s.exporting = false;
    dom.page.dataset.busy = "false";
    if (s.queued) { s.queued = false; draw(); }
    syncActions();
  }
}

const base64Of = (blob) => new Promise((resolve, reject) => {
  const reader = new FileReader();
  reader.onload = () => resolve(String(reader.result).split(",")[1]);
  reader.onerror = () => reject(new Error("讀不到要列印的檔案"));
  reader.readAsDataURL(blob);
});

// Printing is the shell's work: the page has the map made as a PDF, the same one Export gives, and hands it over.
async function printMap() {
  if (!s.options.hosted || exportBlocked()) return;
  s.exporting = true;
  syncActions();
  showStatus("準備列印中…", true);
  try {
    const sheet = await (await post("/api/export", { recipe: s.recipe, format: "pdf", dpi: Number(dom.exportDpi.value) }, EXPORT_PATIENCE_MS, "準備列印中", true)).blob();
    tellHost("print", { pdf: await base64Of(sheet), title: s.recipe.title || "地圖", ask: ++s.asks }, true);
    showStatus("請在列印視窗選擇印表機");
  } catch (error) {
    if (!error.cancelled) showMessage(error.message);
    showStatus(error.cancelled ? "已取消列印" : "沒有列印");
  } finally {
    s.exporting = false;
    dom.page.dataset.busy = "false";
    if (s.queued) { s.queued = false; draw(); }
    syncActions();
  }
}

// Opens a recipe from its text. `name` is the file's name, for the messages. `offer` is the number a shell
// gave with a file it handed over, returned to it once that file is the map on screen.
async function openRecipe(name, text, offer = null) {
  if (!allowed().open) return;
  s.opening = true;
  syncActions();
  showStatus(`打開 ${name} 中…`, true);
  try {
    const loaded = JSON.parse(await text);
    if (typeof loaded !== "object" || loaded === null || Array.isArray(loaded)) throw new Error("不是「地理出圖」的地圖檔");
    // The server completes and checks the file; the page only ever holds a recipe it has returned.
    const result = await (await post("/api/render", { recipe: loaded, dpi: Number(dom.previewDpi.value) }, RENDER_PATIENCE_MS, `打開 ${name} 中`, true)).json();
    s.mapNumber += 1;
    clearTimeout(s.timer);
    s.timer = null;
    s.queued = false;            // a drawing waiting for the map this one replaces
    s.gesture = null;
    clearGesture();
    s.recipe = result.recipe;
    s.meta = result.meta;
    s.lastGood = result.recipe;
    s.shownView = result.meta.view;
    s.stale = false;
    s.failed = false;
    s.baseline = JSON.stringify(s.recipe);
    s.documentName = name;
    s.pendingSave = null;
    s.history = emptyHistory();
    dom.preview.src = result.image;
    await dom.preview.decode().catch(() => {});
    s.started = true;
    s.browsing = false;
    showStage();
    placePage();
    showSettings();
    showMessage("");
    showScale();
    showStatus(`已打開 ${name}`);
    tellHost("opened", { name, offer, ask: ++s.asks }, true);
  } catch (error) {
    if (error.cancelled) showStatus(`已取消，沒有打開 ${name}`);
    else {
      showMessage(`這個檔案打不開：${error.message}`);
      showStatus(s.started ? "沒有打開，原來那張圖還在" : `「${name}」打不開：${error.message}`);
    }
  } finally {
    s.opening = false;
    dom.page.dataset.busy = "false";
    if (s.queued) { s.queued = false; draw(); }
    syncActions();
  }
}

// Fills a resolution menu and remembers the choice on this computer: it is how the user likes to
// work, not part of the map, so it is not in the recipe.
function fillResolution(menu, offered, key) {
  for (const [dpi, label] of Object.entries(offered.choices)) menu.append(new Option(label, dpi));
  let saved = null;
  try { saved = localStorage.getItem(key); } catch { /* storage is off: use the default */ }
  menu.value = saved in offered.choices ? saved : String(offered.default);
  menu.addEventListener("change", () => { try { localStorage.setItem(key, menu.value); } catch { /* not remembered */ } });
}

function bindFiles() {
  fillResolution(dom.previewDpi, s.options.previewDpi, "previewDpi");
  fillResolution(dom.exportDpi, s.options.exportDpi, "exportDpi");
  dom.previewDpi.addEventListener("change", () => { if (s.started) schedule(0); });
  dom.fresh.addEventListener("click", () => { if (allowed().fresh) browse(); });      // the map stays behind it: nothing to ask
  dom.backToMap.addEventListener("click", backToMap);
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || document.querySelector("dialog[open]") || menus.some((menu) => menu.open)) return;
    if (s.browsing && s.started) backToMap();
    else if (s.focused) focus(false);
  });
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
  for (const button of [dom.openFromGallery, dom.openFromWork]) button.addEventListener("click", () => dom.open.click());
  $("start-template").addEventListener("click", begin);
  $("back-to-templates").addEventListener("click", () => choose(s.chosen ?? s.options.templates[0]?.id));
  $("show-templates").addEventListener("click", () => choose(s.chosen ?? s.options.templates[0]?.id));
  // A menu closes on a click elsewhere and on Escape; the export menu also once something in it is chosen.
  const menus = [dom.exportMenu, dom.displayMenu];
  dom.exportMenu.addEventListener("click", (event) => { if (event.target.closest("button")) dom.exportMenu.open = false; });
  document.addEventListener("click", (event) => { for (const menu of menus) if (!menu.contains(event.target)) menu.open = false; });
  document.addEventListener("keydown", (event) => {
    const open = menus.find((menu) => menu.open);
    if (event.key !== "Escape" || !open) return;
    open.open = false;
    open.querySelector("summary").focus();
  });
  for (const tab of dom.rail.querySelectorAll("[data-tab]")) tab.addEventListener("click", () => pickTab(tab.dataset.tab));
  dom.togglePanel.addEventListener("click", () => prefer("panelOpen", !s.prefs.panelOpen));
  for (const id of ["open-settings", "open-settings-gallery"]) $(id).addEventListener("click", openSettings);
  $("close-settings").addEventListener("click", () => dom.settings.close());
  dom.settings.addEventListener("click", (event) => {       // a click on the dimmed surround, outside the dialog's own box
    const box = dom.settings.getBoundingClientRect();
    const inside = event.clientX >= box.left && event.clientX <= box.right && event.clientY >= box.top && event.clientY <= box.bottom;
    if (event.target === dom.settings && !inside) dom.settings.close();
  });
  for (const type of ["close", "cancel"]) dom.settings.addEventListener(type, () => setTimeout(syncActions));
  dom.settings.addEventListener("toggle", syncActions);
  systemDark.addEventListener("change", applyPrefs);
  try { dom.hint.hidden = localStorage.getItem(HINT_SEEN) === "1"; } catch { /* storage is off: the hint shows */ }
  // Asked before the file chooser comes up, so nothing is chosen only to be refused. Once a shell has
  // asked, the chooser is brought up again with the question already settled.
  let settled = false;
  dom.open.addEventListener("click", (event) => {
    if (settled) { settled = false; return; }
    if (!mayLeave(() => { settled = true; dom.open.click(); })) event.preventDefault();
  });
  // A browser tab can be closed or reloaded with changes in it; a shell asks at its own window instead.
  if (!s.options.hosted) window.addEventListener("beforeunload", (event) => { if (edited()) event.preventDefault(); });
  dom.refresh.addEventListener("click", () => schedule(0));
  dom.auto.addEventListener("change", () => { if (dom.auto.checked) schedule(0); });
  dom.save.addEventListener("click", () => saveRecipe());
  dom.undo.addEventListener("click", () => travel(stepBack));
  dom.redo.addEventListener("click", () => travel(stepForward));
  dom.print.addEventListener("click", printMap);
  // Undo is offered while a text box is in use (it undoes the typing), so the buttons follow where the cursor is.
  dom.form.addEventListener("focusin", syncActions);
  dom.form.addEventListener("focusout", () => setTimeout(syncActions));
  // A shell's Edit menu has these keys; in a browser the page listens for them itself.
  if (!s.options.hosted) window.addEventListener("keydown", (event) => {
    if (!(event.metaKey || event.ctrlKey) || event.key.toLowerCase() !== "z" || typing()) return;
    event.preventDefault();
    travel(event.shiftKey ? stepForward : stepBack);
  });
  dom.open.addEventListener("change", (event) => { const [file] = event.target.files; if (file) openRecipe(file.name, file.text()); event.target.value = ""; });
  dom.exportPng.addEventListener("click", () => exportAs("png"));
  dom.exportPdf.addEventListener("click", () => exportAs("pdf"));
}

// What an application shell around this page may ask of it. A browser never calls these.
function bindHost() {
  if (s.options.hosted) document.documentElement.dataset.hosted = "true";    // style.css: behave like a program, not a web page
  // A menu command does what the control on the page does, when that is allowed now: [what, the permission it needs].
  const press = (control) => () => control.click();
  const commands = { new: [press(dom.fresh), "fresh"], open: [press(dom.open), "open"],
    save: [() => saveRecipe(), "save"], saveAs: [() => saveRecipe(true), "save"],
    exportPng: [press(dom.exportPng), "export"], exportPdf: [press(dom.exportPdf), "export"], print: [printMap, "export"],
    refresh: [press(dom.refresh), "refresh"], zoomIn: [press($("zoom-in")), "view"], zoomOut: [press($("zoom-out")), "view"],
    zoomFit: [press($("zoom-fit")), "view"], settings: [openSettings, "settings"],
    togglePanel: [() => prefer("panelOpen", !s.prefs.panelOpen), "panel"], focus: [() => focus(!s.focused), "focus"], undo: [() => travel(stepBack), "undo"], redo: [() => travel(stepForward), "redo"] };
  window.geomapsEditor = Object.freeze({
    zoomBy: (factor) => { if (allowed().view && Number.isFinite(factor) && factor > 0) nudge({ zoom: factor }); },
    say: (text) => showStatus(String(text)),
    run: (command) => {
      if (!Object.hasOwn(commands, command)) return;
      // A text box hands over what was typed only when it is left; a menu key does not leave it. Undo and
      // Redo stay in the box: there they are about the typing.
      if (typing() && command !== "undo" && command !== "redo") document.activeElement.blur();
      const [act, need] = commands[command];
      if (allowed()[need]) act();
      else if (need === "export") showStatus(exportBlocked());
    },
    openRecipe: (name, text, offer) => {
      if (!allowed().open) return showStatus(`正在忙，沒有打開 ${name}。等這一步完成後再開一次。`);
      const open = () => openRecipe(String(name), String(text), Number.isInteger(offer) ? offer : null);
      if (mayLeave(open)) open();
    },
    // The shell's answer to "unsaved": the changes are saved or given up, so do what was waiting; or it was cancelled.
    proceed: () => { const action = s.afterLeaving; s.afterLeaving = null; if (action) action(); },
    stay: () => { s.afterLeaving = null; },
    // The window is about to close: take in what is being typed, then say whether there are changes to lose.
    leaving: () => { if (typing()) document.activeElement.blur(); return edited(); },
    saved: (name) => { recipeSaved(String(name)); showStatus(`已儲存 ${name}`); },
    // The file this map was just opened from or saved to, by the key the list of recent files knows it by.
    pictured: (key) => rememberPicture(String(key)),
    // A picture or PDF is written: say so, with a way to find it.
    exported: (name) => showStatus(`已存成 ${name}`, false, () => tellHost("reveal", { ask: ++s.asks }, true)),
    // The files opened or saved lately, newest first, for the start card.
    // `keys` name each file by where it is, so two of the same name keep their own pictures.
    recent: (names, keys) => {
      s.recent = Array.isArray(names) ? names.map((name, index) => ({ name: String(name), key: String(keys?.[index] ?? "") })) : [];
      forgetOthers(storage, s.recent.map((file) => file.key));
      if (s.browsing) showStart();
    },
  });
}

async function start() {
  try {
    const response = await fetch("/api/options");
    if (!response.ok) throw new Error(`伺服器回應 ${response.status}`);
    s.options = await response.json();
  } catch (error) {
    showStatus(`連不上出圖伺服器，無法啟動：${error.message}`);
    return;
  }
  $("version").textContent = `Version ${s.options.version}`;
  bindHost();
  bindView();
  bindFiles();
  browse();
  showScale();
  applyPrefs();
  // A link can skip the first screen: #taiwan or #world opens straight into that map. For looking at a
  // build, preferences can follow for that visit only, unsaved: #taiwan&theme=dark&panelSide=left.
  const [place, ...wishes] = location.hash.slice(1).split("&");
  for (const [key, value] of wishes.map((wish) => wish.split("="))) {
    const offered = OFFERED[key]?.find((choice) => String(choice) === value);
    if (offered !== undefined) { s.prefs = { ...s.prefs, [key]: offered }; s.visiting = true; }
  }
  if (s.visiting) applyPrefs();
  const direct = { taiwan: "taiwan", world: "world" }[place];
  if (direct && (direct === "taiwan" || s.options.worldAvailable)) {
    if (direct === "world") set(baseChanges("world", s.options));
    begin();
  }
}

start();
