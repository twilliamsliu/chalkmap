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
let outlinesAsked = 0;         // counts the requests for county outlines, so only the answer to the latest is used

let options = null;
let recipe = null;
let meta = {};
let timer = null;
let running = false;
let queued = false;
let gesture = null;          // {dx, dy, zoom} in screen pixels and a zoom factor, while the view is being moved
let lastGood = null;         // the last recipe the server drew
let started = false;         // a map is held: drawn, or on its way to being drawn
let browsing = true;         // the first screen is up, over the map if one is held
let draft = null;            // on the first screen: the recipe being picked there, not yet a map
let mapNumber = 0;           // goes up when the map held is replaced, so a drawing of the old one is dropped when it arrives
let shownView = null;        // the view of the drawing on screen
let drawing = null;          // the name of the preview being drawn, to call it off by
let exporting = false;       // a file is being made for export
let opening = false;         // a recipe file is being read and drawn
let stale = false;           // settings changed with automatic updating off: the preview is not this recipe
let failed = false;          // the last drawing did not succeed
let baseline = null;         // the recipe, as text, when it was last opened, saved or first drawn; null before that
let documentName = null;     // the file this map was opened from or saved to, if any
let pendingSave = null;      // the recipe text handed to a shell to save, until it says the file is written
let history = emptyHistory();   // the recipes before each change made since this map was started or opened
let recent = [];             // in a shell: the files opened or saved lately, newest first, each {name, key}
let focused = false;         // focus mode: only the sheet shows
let chosen = null;           // on the first screen: the template picked, by its id
let customising = false;     // on the first screen: setting a map up from scratch, not picking a template
let paper = {};              // on the first screen: the paper size and turn the user picked, kept from one template to the next
const HINT_SEEN = "hintSeen";
// The browser's storage, or a stand-in that keeps nothing when storage is turned off.
const storage = (() => { try { return window.localStorage; } catch { return { getItem: () => null, setItem: () => {} }; } })();
let prefs = readPrefs(storage);            // the look and layout this user likes: prefs.js
let look = readLook(storage);              // how the pointer of focus mode looks: prefs.js
let visiting = false;                      // preferences came with the link, for this visit only (see start)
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
const edited = () => started && baseline !== null && JSON.stringify(recipe) !== baseline;
let afterLeaving = null;     // in a shell: what to do once it has asked about the unsaved changes and they are saved or given up
let asks = 0;

// Whether `action`, which replaces this map, may go ahead now. With unsaved changes a browser asks
// whether to throw them away; a shell asks whether to save them first, and answers later through
// `geomapsEditor.proceed` (then `action` runs) or `geomapsEditor.stay`.
function mayLeave(action) {
  if (!edited()) return true;
  if (!options.hosted) return window.confirm(DISCARD_QUESTION);
  if (afterLeaving) return false;      // the shell's question is already up
  afterLeaving = action;
  tellHost("unsaved", { ask: ++asks });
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
  if (opening) return;         // the recipe on screen is about to be replaced: a change now would be lost unasked
  const next = clone(browsing ? draft : recipe);
  for (const [path, value] of Object.entries(changes)) assign(next, path, value);
  if (browsing) {
    for (const key of ["size", "orientation"]) if (`page.${key}` in changes) paper = { ...paper, [key]: changes[`page.${key}`] };
    draft = next;
    showStart();
    return;
  }
  if (JSON.stringify(next) === JSON.stringify(recipe)) return;
  history = remember(history, recipe);
  show(next);
}

// Changes one preference and makes the page follow.
function prefer(key, value) {
  // Putting the panel away takes the control in use with it: the focus goes to the button that brings it back.
  const leaving = key === "panelOpen" && !value && dom.form.contains(document.activeElement);
  prefs = withPref(storage, prefs, key, value);
  applyPrefs();
  if (key === "pointer") syncOutlines();
  if (leaving) dom.togglePanel.focus();
}

// Marks, on the rail, the tab whose panel is showing; none while the panel is put away.
function markRail() {
  for (const tab of dom.rail.querySelectorAll("[data-tab]")) {
    tab.setAttribute("aria-pressed", String(prefs.panelOpen && tab.dataset.tab === currentTab()));
  }
}

// Makes the page look and lie as the preferences say, and tells a shell the theme so its window matches.
function applyPrefs() {
  const root = document.documentElement;
  root.dataset.theme = shownTheme(prefs.theme, systemDark.matches);
  root.dataset.text = prefs.textSize;
  segments(dom.prefText, TEXT_SIZES, prefs.textSize, (value) => prefer("textSize", value));
  segments(dom.prefPointer, POINTERS, prefs.pointer, (value) => prefer("pointer", value));
  segments(dom.focusPointer, POINTERS, prefs.pointer, (value) => prefer("pointer", value));
  showLook();
  dom.work.dataset.side = prefs.panelSide;
  dom.work.dataset.panel = prefs.panelOpen ? "open" : "closed";
  dom.togglePanelLabel.textContent = prefs.panelOpen ? "收起" : "展開";
  dom.togglePanel.setAttribute("aria-expanded", String(prefs.panelOpen));
  segments(dom.prefTheme, THEMES, prefs.theme, (value) => prefer("theme", value));
  segments(dom.prefSide, SIDES, prefs.panelSide, (value) => prefer("panelSide", value));
  markRail();
  if (!visiting) tellHost("theme", { theme: prefs.theme });      // a shell keeps it for its next launch: not a look tried for one visit
  placePage();           // the desk is wider or narrower than it was
}

// A press on the rail: the tab comes forward; pressed again while showing, the panel is put away.
function pickTab(key) {
  if (prefs.panelOpen && currentTab() === key) return prefer("panelOpen", false);
  showTab(dom.form, key);
  if (!prefs.panelOpen) prefer("panelOpen", true);
  markRail();
}

// Everything that shows the recipe's settings: the inspector, and the Display menu.
function showSettings() {
  buildControls(dom.form, recipe, options, meta, set);
  buildDisplay(dom.display, recipe, set);
  markRail();
}

// Puts `next` in place of the recipe: the settings follow, and so does the drawing unless automatic updating is off.
function show(next) {
  recipe = next;
  showSettings();
  if (dom.auto.checked) return schedule();
  stale = true;
  showStatus("設定已變更，按「更新預覽」重新出圖");
  syncActions();
}

// Undo (`step` is stepBack) or Redo (stepForward). In a text box it is the typing that is undone.
function travel(step) {
  if (typing()) { document.execCommand(step === stepBack ? "undo" : "redo"); return; }
  if (!allowed()[step === stepBack ? "undo" : "redo"]) return;
  const moved = step(history, recipe);
  if (!moved) return;
  history = moved.history;
  clearTimeout(settle);
  gesture = null;
  clearGesture();
  // The view on screen is no longer the recipe's: until the next drawing says what a fitted view is, there is none to move.
  meta = { ...meta, view: moved.state.view };
  show(moved.state);
}

// The first screen as it stands: the wall of templates, or the step-by-step form.
function openSettings() {
  if (!dom.settings.open) dom.settings.showModal();
  syncActions();           // menus and keys stand down while it is up
}

function showStart() {
  dom.templatesView.hidden = customising;
  dom.customView.hidden = !customising;
  $("show-templates").setAttribute("aria-current", String(!customising));
  dom.backToMap.hidden = !started;         // with a map held, this screen was only come to for a look
  if (customising) buildStart(dom.start, draft, options, set, begin);
  else buildGallery(dom, { chosen, recipe: draft }, options, { choose, start: (id) => { choose(id); begin(); }, custom, set });
  buildRecent(dom.recentHolder, dom.recentList, (options.hosted ? recent : []).map(({ name, key }) => ({ name, picture: pictureOf(storage, key) })),
    (index) => tellHost("openRecent", { index, ask: ++asks }, true));
}

// Picks a template: its recipe, on the size of paper already chosen.
function choose(id) {
  const template = options.templates.find((t) => t.id === id);
  if (!template || !browsing) return;
  chosen = id;
  customising = false;
  draft = { ...clone(template.recipe), page: { ...template.recipe.page, ...paper } };
  showStart();
}

function custom() {
  customising = true;
  draft = { ...clone(options.default), page: { ...options.default.page, ...paper } };
  showStart();
}

// Why the picture cannot be exported now, or "" when it can. The file must be the picture on screen,
// so anything still on its way to the preview blocks it.
function exportBlocked() {
  if (!started) return "還沒有出圖";
  if (browsing) return "先回到地圖";
  if (exporting) return "正在匯出";
  if (opening) return "正在打開地圖檔";
  if (running || queued || timer !== null || gesture) return "正在出圖，完成後才能匯出";
  if (stale) return "設定改過了，先按「更新預覽」";
  if (failed || !lastGood) return "這張圖沒有畫成功，沒有東西可以匯出";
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
  dom.form.inert = opening;    // the settings belong to the map being replaced
  tellHost("actions", { can });
  tellHost("document", { name: started ? documentName : null, edited: edited(), started });
}

// What may be done at this moment. The buttons, a shell's menus and its commands all follow this.
function allowed() {
  // The settings dialog is in front: nothing behind it may be changed from a menu or a key.
  if (dom.settings.open) return { settings: true };
  const working = running || queued || exporting || opening;
  const steady = started && !browsing && !opening && !exporting;            // the recipe may be changed now
  return { fresh: started && !browsing && !working, open: !working, save: started && !working, export: !exportBlocked(),
    refresh: steady && !working, view: steady && Boolean(meta.view), settings: true, panel: started && !browsing && !focused,
    focus: started && !browsing,
    undo: steady && (typing() || history.past.length > 0), redo: steady && (typing() || history.future.length > 0) };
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
  if (browsing) focused = false;
  dom.gallery.hidden = !browsing;
  dom.work.hidden = browsing;
  dom.work.dataset.focus = focused ? "on" : "off";
  dom.leaveFocus.hidden = !focused;
  dom.focusBar.hidden = !focused;
  if (!focused) pointer.leave();
  dom.print.hidden = !options.hosted;      // printing is the shell's: a browser has its own
  dom.exportMenu.open = false;
  dom.displayMenu.open = false;
  syncActions();
}

// Makes the recipe picked on the first screen the map. With a map already held, that one is replaced:
// asked about first if it has unsaved changes.
function begin() {
  const replace = () => {
    if (!browsing) return;     // a second press of the button, or the answer to a question asked before something else happened
    resetMap();
    recipe = draft;
    started = true;
    browsing = false;
    showStage();
    showSettings();
    draw();
  };
  if (browsing && (!started || mayLeave(replace))) replace();
}

// Forgets the map held: what was drawn, its file, its history.
function resetMap() {
  if (drawing) cancelJob(drawing);     // nobody waits for a picture of the map being replaced, and the next one would wait behind it
  mapNumber += 1;
  meta = {};
  gesture = null;
  lastGood = null;
  shownView = null;
  stale = false;
  failed = false;
  queued = false;
  clearTimeout(timer);
  timer = null;
  baseline = null;
  documentName = null;
  pendingSave = null;
  history = emptyHistory();
  dom.form.replaceChildren();          // the next map starts with every group of settings closed again
  dom.preview.removeAttribute("src");
  clearGesture();
  showMessage("");
  showScale();
}

// Shows the first screen. A map held stays as it is behind it, to come back to.
function browse() {
  if (typing()) document.activeElement.blur();     // what was typed goes to the map, not to the screen that is coming up
  browsing = true;
  customising = false;
  paper = {};
  chosen = options.templates[0]?.id ?? null;
  draft = clone(options.templates[0]?.recipe ?? options.default);
  showStage();
  showStart();
  if (!started) showStatus("");
  else dom.backToMap.focus();          // the button pressed to get here is hidden now
}

// Leaves the first screen for the map held, untouched since it was left.
function backToMap() {
  if (!started || !browsing) return;
  browsing = false;
  showStage();
  placePage();
  dom.fresh.focus();
}

function schedule(delay = RENDER_DELAY_MS) {
  clearTimeout(timer);
  timer = setTimeout(() => { timer = null; draw(); }, delay);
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
  if (textContent && browsing) showStatus(textContent);
}

// The scale in the toolbar, between the zoom buttons.
function showScale() {
  dom.scale.textContent = meta.view ? `1 : ${meta.view.scale.toLocaleString("zh-TW")}` : "—";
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
  if (running || exporting || opening) { queued = true; syncActions(); return; }
  running = true;
  syncActions();
  showStatus("出圖中…", true);
  const began = performance.now();
  const sent = recipe;
  const map = mapNumber;
  drawing = newJob();
  try {
    const result = await (await post("/api/render", { recipe: sent, dpi: Number(dom.previewDpi.value) }, RENDER_PATIENCE_MS, "出圖中", false, drawing)).json();
    if (map !== mapNumber) return;       // the map was replaced meanwhile: this is a picture of the old one
    // Edits made while this drawing was on its way stay: only an unchanged recipe takes the server's
    // completed copy. The drawing still shows, and the queued one replaces it.
    const current = recipe === sent;
    if (current) { recipe = result.recipe; stale = false; }
    if (current && baseline === null) baseline = JSON.stringify(recipe);     // a new map as first drawn: nothing to lose yet
    failed = false;
    meta = current ? result.meta : { ...result.meta, view: meta.view || result.meta.view };
    lastGood = result.recipe;
    shownView = result.meta.view;
    dom.preview.src = result.image;
    await dom.preview.decode().catch(() => {});
    if (current) clearGesture();
    placePage();
    if (!typing()) showSettings();
    showMessage("");
    const seconds = ((performance.now() - began) / 1000).toFixed(1);
    showScale();
    showStatus(`已更新　紙張 ${meta.page.width} × ${meta.page.height} 公釐　出圖 ${seconds} 秒`);
  } catch (error) {
    if (map !== mapNumber) return;
    if (error.cancelled && !lastGood) return abandon();
    // The picture on screen is the last one that worked: the view goes back to it. (A view the engine
    // could not draw would also fail every later drawing.)
    if (recipe === sent && lastGood) recipe = { ...clone(recipe), view: lastGood.view };
    if (lastGood) meta = { ...meta, view: shownView };
    gesture = null;
    clearGesture();
    showScale();
    if (baseline === null) baseline = JSON.stringify(sent);      // never drawn, but the settings chosen since are still work
    if (error.cancelled) return calledOff();
    failed = true;
    showMessage(error.message);
    showStatus("沒有出圖");
  } finally {
    running = false;
    drawing = null;
    if (queued) { queued = false; draw(); }
    syncActions();
    syncOutlines();            // the picture on screen, new or the one before, has its counties to light again
  }
}

// A drawing was called off with an earlier one on screen: that one stays, and the settings may be ahead of it.
function calledOff() {
  queued = false;              // what waited behind it would be as slow
  stale = JSON.stringify(recipe) !== JSON.stringify(lastGood);
  if (!typing()) showSettings();
  showStatus(stale ? "已取消出圖。畫面還是上一張，按「更新預覽」可以重畫" : "已取消出圖");
}

// The first drawing of a map was called off: there is nothing to show, so back to the first screen.
function abandon() {
  started = false;
  resetMap();
  if (browsing) showStart();   // already there, picking the next: what was picked stays
  else browse();
  showStatus("已取消出圖");
}

// Sizes the sheet to fit the desk and lays the draggable frame over the map.
function placePage() {
  if (!meta.page) return;
  const room = dom.desk.getBoundingClientRect();
  const pad = 48;
  const perMm = Math.max(0.5, Math.min((room.width - pad) / meta.page.width, (room.height - pad) / meta.page.height));
  dom.page.style.width = `${meta.page.width * perMm}px`;
  dom.page.style.height = `${meta.page.height * perMm}px`;
  dom.page.dataset.perMm = String(perMm);
  const f = meta.frame;
  Object.assign(dom.frame.style, { left: `${f.x * perMm}px`, top: `${f.y * perMm}px`, width: `${f.w * perMm}px`, height: `${f.h * perMm}px` });
  placeSpots(perMm);
  placeInPlace(dom.page, perMm);
}

// Lays a button over each element of the sheet (title, legend, north arrow...), where the server says
// it was drawn. The preview is one picture; these are what make its parts something to click.
function placeSpots(perMm) {
  const f = meta.frame;
  const inFrame = (e) => e.x >= f.x && e.y >= f.y && e.x + e.w <= f.x + f.w && e.y + e.h <= f.y + f.h;
  const spots = (meta.elements || []).filter((e) => Object.hasOwn(SPOT_NAMES, e.key)).map((e) => {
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
  if (opening || exporting) return;    // the map is being replaced, or a file made of it
  const { points, bold } = TYPED_IN_PLACE[e.key];
  editInPlace(dom.page, e, { value: recipe[e.key], points: points[meta.page.width >= WIDE_PAGE_MM ? 0 : 1], bold,
    perMm: Number(dom.page.dataset.perMm), label: SPOT_NAMES[e.key], font: recipe.font }, (value) => set({ [e.key]: value }),
  () => { if (started && !typing()) showSettings(); });     // a drawing that ended meanwhile left the inspector as it was
}

// Makes the pointer of focus mode look as `look` says, and the bar's controls show it. With the ring off its size
// has nothing to set; with ring and county both off, nothing has.
function showLook() {
  const root = document.documentElement.style;
  root.setProperty("--pointer-colour", look.colour);
  root.setProperty("--pointer-size", `${look.size}px`);
  root.setProperty("--pointer-strength", String(look.strength / 100));
  dom.focusColour.value = look.colour;
  dom.focusSize.value = String(look.size);
  dom.focusStrength.value = String(look.strength);
  dom.focusSize.disabled = !["both", "ring"].includes(prefs.pointer);
  dom.focusColour.disabled = prefs.pointer === "none";
  dom.focusStrength.disabled = prefs.pointer === "none";
  dom.focusReset.hidden = Object.keys(LOOK_DEFAULTS).every((key) => look[key] === LOOK_DEFAULTS[key]);
}

// Changes one setting of the pointer's look.
function setLook(key, value) {
  look = withLook(storage, look, key, value);
  showLook();
}

// Whether the county under the pointer is to be lit: asked for, in focus mode, on a map of Taiwan that
// shows its counties somehow. One with neither borders nor fill would have its boundaries given away.
const lightsCounties = () => focused && ["both", "county"].includes(prefs.pointer) && lastGood?.base === "taiwan"
  && (lastGood.counties.borders || lastGood.counties.fill !== "none");
// Whether the picture on screen is standing still: nothing on its way to replace it, and it is not being moved.
const settled = () => !running && !queued && timer === null && !gesture;

// What is drawn over the map, where no county is lit: the legend, the north arrow, the scale bar, the inset maps.
const OVER_THE_MAP = ["legend", "northArrow", "scaleBar", "insets"];
const onTheMap = () => (meta.elements || []).filter((element) => OVER_THE_MAP.includes(element.key));

// Takes the county outlines away, and drops any answer still on its way: the picture is changing.
function dropOutlines() {
  outlinesAsked += 1;
  pointer.clear();
}

// Fetches where the counties of the drawing on screen lie, when they are to be lit; else takes them away.
// Failing only means no county lights up: the ring still follows the pointer.
async function syncOutlines() {
  dropOutlines();
  const asked = outlinesAsked;
  if (!lightsCounties() || !settled()) return;       // when a drawing ends, it asks again
  const drawn = lastGood;
  try {
    const response = await fetch("/api/outlines", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ recipe: drawn }), signal: AbortSignal.timeout(OUTLINES_PATIENCE_MS) });
    if (!response.ok) return;
    const { counties } = await response.json();
    if (asked === outlinesAsked && lightsCounties() && settled() && lastGood === drawn && Array.isArray(counties)) {
      pointer.outline(counties, meta.page, meta.frame, onTheMap());
    }
  } catch { /* no outlines this time */ }
}

// Focus mode on or off: with it on, only the sheet shows.
function focus(on) {
  if (on === focused || (on && !allowed().focus)) return;
  focused = on;
  showStage();
  placePage();
  syncOutlines();
  (on ? dom.leaveFocus : dom.focusMode).focus();
}

// Keeps the picture on screen as the picture of the file a shell names by `key`: the one just opened or
// saved. Only while the two are the same thing: nothing changed since, and the drawing is of these settings.
function rememberPicture(key) {
  if (!started || edited() || stale || failed || !lastGood || running || queued || timer !== null) return;
  keepPicture(storage, key, dom.preview);
  if (browsing) showStart();
}

// Opens the group of settings that edits one element of the sheet, brings its control into view and
// marks it for a moment, so the eye lands on what was just clicked.
function reveal(key) {
  if (focused) return;         // nothing to bring forward: the inspector and the toolbar are put away
  const control = dom.form.querySelector(`[data-target="${key}"]`) || dom.display.querySelector(`[data-target="${key}"]`);
  if (!control) return;
  const panel = control.closest(".tab-panel");
  if (panel) {
    showTab(dom.form, panel.dataset.tab);
    if (!prefs.panelOpen) prefer("panelOpen", true);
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
  const f = meta.frame;
  const [w, h] = [meta.page.width * perMm, meta.page.height * perMm];
  const [cx, cy] = [f.w * perMm / 2, f.h * perMm / 2];
  const z = gesture.zoom;
  dom.frame.dataset.moving = "true";
  dom.frame.style.backgroundImage = `url(${dom.preview.src})`;
  dom.frame.style.backgroundSize = `${w * z}px ${h * z}px`;
  dom.frame.style.backgroundPosition = `${cx - (f.x * perMm + cx) * z + gesture.dx}px ${cy - (f.y * perMm + cy) * z + gesture.dy}px`;
}

// Turns the gesture into a centre and scale. A pixel is 1/perMm millimetres of paper, which is
// scale/1000 times that in metres on the ground.
function commitGesture() {
  if (!gesture) return;
  const perMm = Number(dom.page.dataset.perMm);
  const { center, scale } = meta.view;
  const newScale = Math.min(SCALE_LIMITS[1], Math.max(SCALE_LIMITS[0], Math.round(scale / gesture.zoom)));
  const metresPerPx = newScale / 1000 / perMm;
  // The server says how many metres a degree is on this map: it differs between Taiwan's projection and the world's.
  const [perLon, perLat] = meta.metresPerDegree || [Math.PI / 180 * EARTH_RADIUS * Math.cos(center[1] * Math.PI / 180), Math.PI / 180 * EARTH_RADIUS];
  const latitude = Math.max(-85, Math.min(85, center[1] + gesture.dy * metresPerPx / perLat));
  const view = { center: [center[0] - gesture.dx * metresPerPx / perLon, latitude], scale: newScale };
  gesture = null;
  if (JSON.stringify(view) === JSON.stringify(recipe.view)) { clearGesture(); syncActions(); return; }     // a move that came to nothing
  meta = { ...meta, view };
  showScale();
  history = remember(history, recipe);
  recipe = { ...clone(recipe), view };
  schedule(0);
}

function clearGesture() {
  delete dom.frame.dataset.moving;
  dom.frame.style.backgroundImage = "";
}

let settle = null;
function nudge(change) {
  if (!allowed().view) return;
  if (!dom.hint.hidden) {              // the hint has done its work once the map has been moved
    dom.hint.hidden = true;
    try { localStorage.setItem(HINT_SEEN, "1"); } catch { /* not remembered */ }
  }
  if (!gesture) dropOutlines();        // the picture is about to slide from under the outlines
  gesture = gesture || { dx: 0, dy: 0, zoom: 1 };
  gesture = { dx: gesture.dx + (change.dx || 0), dy: gesture.dy + (change.dy || 0), zoom: gesture.zoom * (change.zoom || 1) };
  showGesture();
  syncActions();
  clearTimeout(settle);
  settle = setTimeout(commitGesture, VIEW_SETTLE_MS);
}

function bindView() {
  let last = null;
  dom.frame.addEventListener("pointerdown", (event) => {
    if (event.button !== 0 || !allowed().view) return;
    dom.frame.setPointerCapture(event.pointerId);
    last = { x: event.clientX, y: event.clientY };
    clearTimeout(settle);
  });
  dom.frame.addEventListener("pointermove", (event) => {
    if (!last) return;
    nudge({ dx: event.clientX - last.x, dy: event.clientY - last.y });
    clearTimeout(settle);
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
  $("zoom-fit").addEventListener("click", () => { gesture = null; clearGesture(); set({ view: null }); });
  window.addEventListener("resize", placePage);
}

function download(blob, name) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), options.hosted ? HOSTED_DOWNLOAD_KEPT_MS : DOWNLOAD_KEPT_MS);
}

const fileName = (extension) => `${(recipe.title || "地圖").replace(/[\\/:*?"<>|\s]+/g, "_")}.${extension}`;

// A browser saves a download by itself. An application shell asks where first and reports the outcome
// through `geomapsEditor.say`, so until then the page only knows the question is on screen.
const saving = (name) => (options.hosted ? `請選擇「${name}」要存在哪裡` : `已存成 ${name}`);
// A shell writes over the file this map came from without asking, when it knows the file (it may not: then its panel says the rest).
const savingRecipe = (name, elsewhere) => (options.hosted && !elsewhere && documentName === name ? "儲存中…" : saving(name));

// `elsewhere` is Save As: a shell that knows this map's file writes over it unless told to ask where.
function saveRecipe(elsewhere = false) {
  const name = documentName?.endsWith(`.${RECIPE_EXTENSION}`) ? documentName : fileName(RECIPE_EXTENSION);
  tellHost("saving", { elsewhere, ask: ++asks }, true);
  download(new Blob([JSON.stringify(recipe, null, 2)], { type: "application/json" }), name);
  pendingSave = JSON.stringify(recipe);
  showStatus(savingRecipe(name, elsewhere));
  if (!options.hosted) recipeSaved(name);          // a browser gives no word back: take it as written
}

// The file is written (a shell says so, with the name the user gave it): these changes are no longer at risk.
function recipeSaved(name) {
  if (pendingSave !== null) { baseline = pendingSave; documentName = name; pendingSave = null; }
  syncActions();
}

async function exportAs(format) {
  if (exportBlocked()) return;
  exporting = true;
  syncActions();
  showStatus(`匯出 ${format.toUpperCase()} 中…`, true);
  try {
    const made = await post("/api/export", { recipe, format, dpi: Number(dom.exportDpi.value) }, EXPORT_PATIENCE_MS, `匯出 ${format.toUpperCase()} 中`, true);
    download(await made.blob(), fileName(format));
    showStatus(saving(fileName(format)));
  } catch (error) {
    if (!error.cancelled) showMessage(error.message);
    showStatus(error.cancelled ? "已取消匯出" : "匯出失敗");
  } finally {
    exporting = false;
    dom.page.dataset.busy = "false";
    if (queued) { queued = false; draw(); }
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
  if (!options.hosted || exportBlocked()) return;
  exporting = true;
  syncActions();
  showStatus("準備列印中…", true);
  try {
    const sheet = await (await post("/api/export", { recipe, format: "pdf", dpi: Number(dom.exportDpi.value) }, EXPORT_PATIENCE_MS, "準備列印中", true)).blob();
    tellHost("print", { pdf: await base64Of(sheet), title: recipe.title || "地圖", ask: ++asks }, true);
    showStatus("請在列印視窗選擇印表機");
  } catch (error) {
    if (!error.cancelled) showMessage(error.message);
    showStatus(error.cancelled ? "已取消列印" : "沒有列印");
  } finally {
    exporting = false;
    dom.page.dataset.busy = "false";
    if (queued) { queued = false; draw(); }
    syncActions();
  }
}

// Opens a recipe from its text. `name` is the file's name, for the messages. `offer` is the number a shell
// gave with a file it handed over, returned to it once that file is the map on screen.
async function openRecipe(name, text, offer = null) {
  if (!allowed().open) return;
  opening = true;
  syncActions();
  showStatus(`打開 ${name} 中…`, true);
  try {
    const loaded = JSON.parse(await text);
    if (typeof loaded !== "object" || loaded === null || Array.isArray(loaded)) throw new Error("不是「地理出圖」的地圖檔");
    // The server completes and checks the file; the page only ever holds a recipe it has returned.
    const result = await (await post("/api/render", { recipe: loaded, dpi: Number(dom.previewDpi.value) }, RENDER_PATIENCE_MS, `打開 ${name} 中`, true)).json();
    mapNumber += 1;
    clearTimeout(timer);
    timer = null;
    queued = false;            // a drawing waiting for the map this one replaces
    gesture = null;
    clearGesture();
    recipe = result.recipe;
    meta = result.meta;
    lastGood = result.recipe;
    shownView = result.meta.view;
    stale = false;
    failed = false;
    baseline = JSON.stringify(recipe);
    documentName = name;
    pendingSave = null;
    history = emptyHistory();
    dom.preview.src = result.image;
    await dom.preview.decode().catch(() => {});
    started = true;
    browsing = false;
    showStage();
    placePage();
    showSettings();
    showMessage("");
    showScale();
    showStatus(`已打開 ${name}`);
    tellHost("opened", { name, offer, ask: ++asks }, true);
  } catch (error) {
    if (error.cancelled) showStatus(`已取消，沒有打開 ${name}`);
    else {
      showMessage(`這個檔案打不開：${error.message}`);
      showStatus(started ? "沒有打開，原來那張圖還在" : `「${name}」打不開：${error.message}`);
    }
  } finally {
    opening = false;
    dom.page.dataset.busy = "false";
    if (queued) { queued = false; draw(); }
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
  fillResolution(dom.previewDpi, options.previewDpi, "previewDpi");
  fillResolution(dom.exportDpi, options.exportDpi, "exportDpi");
  dom.previewDpi.addEventListener("change", () => { if (started) schedule(0); });
  dom.fresh.addEventListener("click", () => { if (allowed().fresh) browse(); });      // the map stays behind it: nothing to ask
  dom.backToMap.addEventListener("click", backToMap);
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || document.querySelector("dialog[open]") || menus.some((menu) => menu.open)) return;
    if (browsing && started) backToMap();
    else if (focused) focus(false);
  });
  // In focus mode a ring follows the pointer over the desk: what the teacher points at shows from the back of the room.
  // The county under it lights up too, with its name only on a map that prints the names: a fill-in map keeps its answers.
  dom.desk.addEventListener("pointermove", (event) => {
    if (!focused) return;
    if (event.target.closest?.("#focus-bar, #leave-focus")) return pointer.leave();      // over the controls the pointer is just a pointer
    const want = { ring: ["both", "ring"].includes(prefs.pointer), county: lightsCounties(), names: lastGood?.counties.labels === "name" };
    pointer.move(event, want, Number(dom.page.dataset.perMm), meta.frame, onTheMap());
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
  $("back-to-templates").addEventListener("click", () => choose(chosen ?? options.templates[0]?.id));
  $("show-templates").addEventListener("click", () => choose(chosen ?? options.templates[0]?.id));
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
  dom.togglePanel.addEventListener("click", () => prefer("panelOpen", !prefs.panelOpen));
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
  if (!options.hosted) window.addEventListener("beforeunload", (event) => { if (edited()) event.preventDefault(); });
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
  if (!options.hosted) window.addEventListener("keydown", (event) => {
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
  if (options.hosted) document.documentElement.dataset.hosted = "true";    // style.css: behave like a program, not a web page
  // A menu command does what the control on the page does, when that is allowed now: [what, the permission it needs].
  const press = (control) => () => control.click();
  const commands = { new: [press(dom.fresh), "fresh"], open: [press(dom.open), "open"],
    save: [() => saveRecipe(), "save"], saveAs: [() => saveRecipe(true), "save"],
    exportPng: [press(dom.exportPng), "export"], exportPdf: [press(dom.exportPdf), "export"], print: [printMap, "export"],
    refresh: [press(dom.refresh), "refresh"], zoomIn: [press($("zoom-in")), "view"], zoomOut: [press($("zoom-out")), "view"],
    zoomFit: [press($("zoom-fit")), "view"], settings: [openSettings, "settings"],
    togglePanel: [() => prefer("panelOpen", !prefs.panelOpen), "panel"], focus: [() => focus(!focused), "focus"], undo: [() => travel(stepBack), "undo"], redo: [() => travel(stepForward), "redo"] };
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
    proceed: () => { const action = afterLeaving; afterLeaving = null; if (action) action(); },
    stay: () => { afterLeaving = null; },
    // The window is about to close: take in what is being typed, then say whether there are changes to lose.
    leaving: () => { if (typing()) document.activeElement.blur(); return edited(); },
    saved: (name) => { recipeSaved(String(name)); showStatus(`已儲存 ${name}`); },
    // The file this map was just opened from or saved to, by the key the list of recent files knows it by.
    pictured: (key) => rememberPicture(String(key)),
    // A picture or PDF is written: say so, with a way to find it.
    exported: (name) => showStatus(`已存成 ${name}`, false, () => tellHost("reveal", { ask: ++asks }, true)),
    // The files opened or saved lately, newest first, for the start card.
    // `keys` name each file by where it is, so two of the same name keep their own pictures.
    recent: (names, keys) => {
      recent = Array.isArray(names) ? names.map((name, index) => ({ name: String(name), key: String(keys?.[index] ?? "") })) : [];
      forgetOthers(storage, recent.map((file) => file.key));
      if (browsing) showStart();
    },
  });
}

async function start() {
  try {
    const response = await fetch("/api/options");
    if (!response.ok) throw new Error(`伺服器回應 ${response.status}`);
    options = await response.json();
  } catch (error) {
    showStatus(`連不上出圖伺服器，無法啟動：${error.message}`);
    return;
  }
  $("version").textContent = `Version ${options.version}`;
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
    if (offered !== undefined) { prefs = { ...prefs, [key]: offered }; visiting = true; }
  }
  if (visiting) applyPrefs();
  const direct = { taiwan: "taiwan", world: "world" }[place];
  if (direct && (direct === "taiwan" || options.worldAvailable)) {
    if (direct === "world") set(baseChanges("world", options));
    begin();
  }
}

start();
