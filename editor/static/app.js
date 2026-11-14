// The editor: holds the recipe, asks the server to draw it, and turns dragging and zooming on the
// preview into a new view (centre and scale) in the recipe.
import { buildControls, baseChanges } from "./controls.js";
import { buildStart } from "./start.js";

const RENDER_DELAY_MS = 250;
const VIEW_SETTLE_MS = 450;
const ZOOM_STEP = 1.5;
const WHEEL_ZOOM = 0.0015;
const WHEEL_LINE_PX = 16;      // Firefox reports wheel movement in lines
const KEY_PAN_PX = 40;
const EARTH_RADIUS = 6371000;
const SCALE_LIMITS = [1000, 400000000];

const $ = (id) => document.getElementById(id);
const dom = { form: $("controls"), page: $("page"), preview: $("preview"), frame: $("frame"), desk: $("desk"),
  status: $("status"), message: $("message"), start: $("start"), intro: $("intro"), tools: $("view-tools"),
  auto: $("auto-update"), refresh: $("refresh"), hint: $("hint"), previewDpi: $("preview-dpi"), exportDpi: $("export-dpi") };

let options = null;
let recipe = null;
let meta = {};
let timer = null;
let running = false;
let queued = false;
let gesture = null;          // {dx, dy, zoom} in screen pixels and a zoom factor, while the view is being moved
let lastGood = null;         // the last recipe the server drew
let started = false;         // false while the start card is up: nothing is drawn until the user asks

// True while the user is in a text box of the rail: rebuilding it then would throw away what they typed.
const typing = () => dom.form.contains(document.activeElement) && document.activeElement.matches("input[type=text], input[type=number], textarea");

const clone = (value) => JSON.parse(JSON.stringify(value));

function assign(target, path, value) {
  const keys = path.split(".");
  const last = keys.pop();
  keys.reduce((node, key) => node[key], target)[last] = value;
}

// Applies {path: value, ...} to a copy of the recipe and redraws the controls. Once the user has
// started, it also draws, unless they turned automatic updating off.
function set(changes) {
  const next = clone(recipe);
  for (const [path, value] of Object.entries(changes)) assign(next, path, value);
  recipe = next;
  if (!started) { buildStart(dom.start, recipe, options, set, begin); return; }
  buildControls(dom.form, recipe, options, meta, set);
  if (dom.auto.checked) schedule();
  else showStatus("設定已變更，按「更新預覽」重新出圖");
}

// Shows the start card (nothing drawn) or the workbench (settings rail and preview).
function showStage() {
  dom.start.hidden = started;
  dom.intro.hidden = started;
  dom.form.hidden = !started;
  dom.page.hidden = !started;
  dom.tools.hidden = !started;
  dom.hint.hidden = !started;
}

function begin() {
  started = true;
  showStage();
  buildControls(dom.form, recipe, options, meta, set);
  draw();
}

function startOver() {
  started = false;
  recipe = clone(options.default);
  meta = {};
  gesture = null;
  showMessage("");
  showStage();
  buildStart(dom.start, recipe, options, set, begin);
  showStatus("選好大方向後按「出圖預覽」");
}

function schedule(delay = RENDER_DELAY_MS) {
  clearTimeout(timer);
  timer = setTimeout(draw, delay);
}

function showStatus(textContent, busy = false) {
  dom.status.textContent = textContent;
  dom.status.dataset.busy = String(busy);
  dom.page.dataset.busy = String(busy);
}

function showMessage(textContent) {
  dom.message.textContent = textContent || "";
  dom.message.hidden = !textContent;
}

async function post(path, body) {
  const response = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (response.ok) return response;
  let reason = `伺服器回應 ${response.status}`;
  try { reason = (await response.json()).error || reason; } catch { /* not JSON: keep the status */ }
  throw new Error(reason);
}

async function draw() {
  if (running) { queued = true; return; }
  running = true;
  showStatus("出圖中…", true);
  const started = performance.now();
  const sent = recipe;
  try {
    const result = await (await post("/api/render", { recipe: sent, dpi: Number(dom.previewDpi.value) })).json();
    // Edits made while this drawing was on its way stay: only an unchanged recipe takes the server's
    // completed copy. The drawing still shows, and the queued one replaces it.
    const current = recipe === sent;
    if (current) recipe = result.recipe;
    meta = current ? result.meta : { ...result.meta, view: meta.view || result.meta.view };
    lastGood = result.recipe;
    dom.preview.src = result.image;
    await dom.preview.decode().catch(() => {});
    if (current) clearGesture();
    placePage();
    if (!typing()) buildControls(dom.form, recipe, options, meta, set);
    showMessage("");
    const seconds = ((performance.now() - started) / 1000).toFixed(1);
    showStatus(`比例尺 1:${meta.view.scale.toLocaleString("zh-TW")}　紙張 ${meta.page.width} × ${meta.page.height} 公釐　出圖 ${seconds} 秒`);
  } catch (error) {
    // A view the engine could not draw would fail every later drawing too: go back to the last one that worked.
    if (recipe === sent && lastGood) recipe = { ...clone(recipe), view: lastGood.view };
    gesture = null;
    clearGesture();
    showMessage(error.message);
    showStatus("沒有出圖");
  } finally {
    running = false;
    if (queued) { queued = false; draw(); }
  }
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
  meta = { ...meta, view };
  recipe = { ...clone(recipe), view };
  schedule(0);
}

function clearGesture() {
  delete dom.frame.dataset.moving;
  dom.frame.style.backgroundImage = "";
}

let settle = null;
function nudge(change) {
  if (!meta.view) return;
  gesture = gesture || { dx: 0, dy: 0, zoom: 1 };
  gesture = { dx: gesture.dx + (change.dx || 0), dy: gesture.dy + (change.dy || 0), zoom: gesture.zoom * (change.zoom || 1) };
  showGesture();
  clearTimeout(settle);
  settle = setTimeout(commitGesture, VIEW_SETTLE_MS);
}

function bindView() {
  let last = null;
  dom.frame.addEventListener("pointerdown", (event) => {
    if (event.button !== 0 || !meta.view) return;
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
  dom.frame.addEventListener("wheel", (event) => {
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
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

const fileName = (extension) => `${(recipe.title || "地圖").replace(/[\\/:*?"<>|\s]+/g, "_")}.${extension}`;

async function exportAs(format, button) {
  button.disabled = true;
  showStatus(`匯出 ${format.toUpperCase()} 中…`, true);
  try {
    download(await (await post("/api/export", { recipe, format, dpi: Number(dom.exportDpi.value) })).blob(), fileName(format));
    showStatus(`已匯出 ${fileName(format)}`);
  } catch (error) {
    showMessage(error.message);
    showStatus("匯出失敗");
  } finally {
    button.disabled = false;
  }
}

async function openRecipe(file) {
  try {
    const loaded = JSON.parse(await file.text());
    if (typeof loaded !== "object" || loaded === null || Array.isArray(loaded)) throw new Error("不是出圖配方");
    // The server completes and checks the file; the page only ever holds a recipe it has returned.
    const result = await (await post("/api/render", { recipe: loaded, dpi: Number(dom.previewDpi.value) })).json();
    recipe = result.recipe;
    meta = result.meta;
    lastGood = result.recipe;
    dom.preview.src = result.image;
    await dom.preview.decode().catch(() => {});
    started = true;
    showStage();
    placePage();
    buildControls(dom.form, recipe, options, meta, set);
    showMessage("");
    showStatus(`已開啟 ${file.name}`);
  } catch (error) {
    showMessage(`這個檔案打不開：${error.message}`);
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

// Stops the program behind this page. The page itself stays open, so say what happened.
async function quit() {
  try {
    await post("/api/quit", {});
    showStatus("程式已結束");
    showMessage("地理出圖已經結束，可以關掉這個分頁。要再使用時，請重新打開「地理出圖」。");
  } catch (error) {
    showMessage(`結束時發生問題：${error.message}`);
  }
}

function bindFiles() {
  fillResolution(dom.previewDpi, options.previewDpi, "previewDpi");
  fillResolution(dom.exportDpi, options.exportDpi, "exportDpi");
  dom.previewDpi.addEventListener("change", () => { if (started) schedule(0); });
  $("new-recipe").addEventListener("click", startOver);
  dom.refresh.addEventListener("click", () => schedule(0));
  dom.auto.addEventListener("change", () => { if (dom.auto.checked) schedule(0); });
  $("save-recipe").addEventListener("click", () => download(new Blob([JSON.stringify(recipe, null, 2)], { type: "application/json" }), fileName("map.json")));
  $("open-recipe").addEventListener("change", (event) => { const [file] = event.target.files; if (file) openRecipe(file); event.target.value = ""; });
  $("export-png").addEventListener("click", (event) => exportAs("png", event.currentTarget));
  $("export-pdf").addEventListener("click", (event) => exportAs("pdf", event.currentTarget));
}

async function start() {
  try {
    const response = await fetch("/api/options");
    if (!response.ok) throw new Error(`伺服器回應 ${response.status}`);
    options = await response.json();
  } catch (error) {
    showMessage(`連不上出圖伺服器：${error.message}`);
    showStatus("無法啟動");
    return;
  }
  $("version").textContent = `．版本 ${options.version}`;
  $("quit").hidden = !options.installed;
  // An installed copy stops by itself some minutes after its page goes quiet; this says the page is still open.
  setInterval(() => { fetch("/api/version").catch(() => {}); }, 60000);
  $("quit").addEventListener("click", quit);
  bindView();
  bindFiles();
  startOver();
  // A link can skip the start card: #taiwan or #world opens straight into that map.
  const direct = { "#taiwan": "taiwan", "#world": "world" }[location.hash];
  if (direct && (direct === "taiwan" || options.worldAvailable)) {
    if (direct === "world") set(baseChanges("world", options));
    begin();
  }
}

start();
