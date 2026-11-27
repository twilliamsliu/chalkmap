// Map files and pictures going out and coming in: saving, exporting, printing, opening.
import { emptyHistory } from "./history.js";
import { keepPicture } from "./thumbs.js";
import { dom, storage, s, edited } from "./state.js";
import { tellHost } from "./shell.js";
import { showStatus, showMessage, showScale } from "./status.js";
import { exportBlocked, syncActions, allowed } from "./actions.js";
import { RENDER_PATIENCE_MS, showSettings, draw } from "./draw.js";
import { post } from "./wait.js";
import { showStage, showStart } from "./stage.js";
import { placePage } from "./page.js";
import { clearGesture } from "./view.js";

const RECIPE_EXTENSION = "geomap";   // a recipe file: JSON inside, under an extension of its own rather than .json

const DOWNLOAD_KEPT_MS = 1000;       // how long a browser needs the download's address

const HOSTED_DOWNLOAD_KEPT_MS = 600000;   // a shell reads it only after the user has chosen where to save

const EXPORT_PATIENCE_MS = 300000;

// Keeps the picture on screen as the picture of the file a shell names by `key`: the one just opened or
// saved. Only while the two are the same thing: nothing changed since, and the drawing is of these settings.
export function rememberPicture(key) {
  if (!s.started || edited() || s.stale || s.failed || !s.lastGood || s.running || s.queued || s.timer !== null) return;
  keepPicture(storage, key, dom.preview);
  if (s.browsing) showStart();
}

export function download(blob, name) {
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
export function saveRecipe(elsewhere = false) {
  const name = s.documentName?.endsWith(`.${RECIPE_EXTENSION}`) ? s.documentName : fileName(RECIPE_EXTENSION);
  tellHost("saving", { elsewhere, ask: ++s.asks }, true);
  download(new Blob([JSON.stringify(s.recipe, null, 2)], { type: "application/json" }), name);
  s.pendingSave = JSON.stringify(s.recipe);
  showStatus(savingRecipe(name, elsewhere));
  if (!s.options.hosted) recipeSaved(name);          // a browser gives no word back: take it as written
}

// The file is written (a shell says so, with the name the user gave it): these changes are no longer at risk.
export function recipeSaved(name) {
  if (s.pendingSave !== null) { s.baseline = s.pendingSave; s.documentName = name; s.pendingSave = null; }
  syncActions();
}

export async function exportAs(format) {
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
export async function printMap() {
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
export async function openRecipe(name, text, offer = null) {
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
export function fillResolution(menu, offered, key) {
  for (const [dpi, label] of Object.entries(offered.choices)) menu.append(new Option(label, dpi));
  let saved = null;
  try { saved = localStorage.getItem(key); } catch { /* storage is off: use the default */ }
  menu.value = saved in offered.choices ? saved : String(offered.default);
  menu.addEventListener("change", () => { try { localStorage.setItem(key, menu.value); } catch { /* not remembered */ } });
}
