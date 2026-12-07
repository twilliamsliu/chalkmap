// Map files and pictures going out and coming in: saving, exporting, printing, opening.
import { keepPicture } from "./thumbs.js";
import { dom, storage, s, edited } from "./state.js";
import { tellHost } from "./shell.js";
import { showStatus, showMessage, showScale } from "./status.js";
import { exportBlocked, syncActions, allowed } from "./actions.js";
import { post, RENDER_PATIENCE_MS } from "./wait.js";
import { tell } from "./store.js";
import { resetMap, showStage, showStart } from "./stage.js";
import { placePage } from "./page.js";
import { deskCanvas, showMode } from "./mode.js";
import { base64Of } from "./bytes.js";

const RECIPE_EXTENSION = "chalkmap";   // a recipe file: JSON inside, under an extension of its own rather than .json
const OLD_EXTENSION = "geomap";        // what recipe files were saved as until 0.18.0: still opened, saved anew as .chalkmap

const DOWNLOAD_KEPT_MS = 1000;            // how long a browser needs the download's address
const HOSTED_DOWNLOAD_KEPT_MS = 600000;   // a shell reads it only after the user has chosen where to save
const EXPORT_PATIENCE_MS = 300000;        // a large PNG at print resolution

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
// through `chalkmapEditor.say`, so until then the page only knows the question is on screen.
const saving = (name) => (s.options.hosted ? `請選擇「${name}」要存在哪裡` : `已存成 ${name}`);

// A shell writes over the file this map came from without asking, when it knows the file (it may not: then its panel says the rest).
const savingRecipe = (name, elsewhere) => (s.options.hosted && !elsewhere && s.documentName === name ? "儲存中⋯" : saving(name));

// The name to save this map's file under: the one it was opened by, as a .chalkmap file; nothing for a map never saved.
export function recipeName(documentName) {
  if (documentName?.endsWith(`.${RECIPE_EXTENSION}`)) return documentName;
  if (documentName?.endsWith(`.${OLD_EXTENSION}`)) return `${documentName.slice(0, -OLD_EXTENSION.length)}${RECIPE_EXTENSION}`;
  return "";
}

// `elsewhere` is Save As: a shell that knows this map's file writes over it unless told to ask where.
export function saveRecipe(elsewhere = false) {
  const name = recipeName(s.documentName) || fileName(RECIPE_EXTENSION);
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

// Has the map made as a file by the server (`format`, at the export resolution) and hands the blob to `use`, saying
// `working` meanwhile. Called off or failed, it says so (`cancelled`, `failed`); `explain` turns an error into words.
async function exported(format, { working, cancelled, failed, explain = (error) => error.message }, use) {
  if (exportBlocked()) return;
  s.exporting = true;
  syncActions();
  showStatus(`${working}⋯`, true);
  try {
    const made = await post("/api/export", { recipe: s.recipe, format, dpi: Number(dom.exportDpi.value) }, EXPORT_PATIENCE_MS, working, true);
    await use(await made.blob());
  } catch (error) {
    if (!error.cancelled) showMessage(explain(error));
    showStatus(error.cancelled ? cancelled : failed);
  } finally {
    s.exporting = false;
    dom.page.dataset.busy = "false";
    tell("free");
    syncActions();
  }
}

export function exportAs(format) {
  const kind = format.toUpperCase();
  return exported(format, { working: `匯出 ${kind} 中`, cancelled: "已取消匯出", failed: "匯出失敗" }, (blob) => {
    download(blob, fileName(format));
    showStatus(saving(fileName(format)));
  });
}

// The map as a PNG on the clipboard, to paste into slides: a shell puts it there; a browser does, where it allows.
export function copyPicture() {
  return exported("png", { working: "複製圖片中", cancelled: "已取消複製", failed: "沒有複製",
    explain: (error) => (error.name === "NotAllowedError" ? "瀏覽器不讓網頁放圖片到剪貼簿，請改用「PNG 圖片」匯出" : error.message) }, async (picture) => {
    if (s.options.hosted) {
      tellHost("copy", { png: await base64Of(picture) }, true);
    } else {
      await navigator.clipboard.write([new ClipboardItem({ "image/png": picture })]);
      showStatus("已複製圖片，可以直接貼進簡報或講義");
    }
  });
}

// Printing is the shell's work: the page has the map made as a PDF, the same one Export gives, and hands it over.
export function printMap() {
  if (!s.options.hosted) return undefined;
  if (window.chrome?.webview) return printOnWindows();
  return exported("pdf", { working: "準備列印中", cancelled: "已取消列印", failed: "沒有列印" }, async (sheet) => {
    tellHost("print", { pdf: await base64Of(sheet), title: s.recipe.title || "地圖", ask: ++s.asks }, true);
    showStatus("請在列印視窗選擇印表機");
  });
}

// On Windows the page prints itself: Edge's print dialog shows a page, not a PDF in a viewer (it printed the viewer's
// blank frame). The sheet, as a picture at the export resolution, is the one thing on the printed page, on paper of the
// map's size with no margins of the browser's own (no date or address at the top). Let go once the dialog closes.
let releasePrint = null;              // what the last print on Windows left: its picture and its paper, let go once

function printOnWindows() {
  if (releasePrint) return undefined;  // a print is under way: its dialog is up
  return exported("png", { working: "準備列印中", cancelled: "已取消列印", failed: "沒有列印" }, async (sheet) => {
    const image = dom.printSheet;
    const address = URL.createObjectURL(sheet);
    const paper = new CSSStyleSheet();
    paper.replaceSync(`@page { size: ${s.recipe.page.width}mm ${s.recipe.page.height}mm; margin: 0; }`);
    const printing = matchMedia("print");
    const release = () => {
      if (releasePrint !== release) return;
      releasePrint = null;
      window.removeEventListener("afterprint", release);
      printing.removeEventListener("change", leftPrint);
      document.adoptedStyleSheets = document.adoptedStyleSheets.filter((one) => one !== paper);
      image.removeAttribute("src");
      URL.revokeObjectURL(address);
    };
    const leftPrint = (event) => { if (!event.matches) release(); };
    releasePrint = release;
    try {
      document.adoptedStyleSheets = [...document.adoptedStyleSheets, paper];
      image.src = address;
      await image.decode();            // a picture that cannot be read is a failed print, not a blank page
      window.addEventListener("afterprint", release);
      printing.addEventListener("change", leftPrint);     // the other sign the dialog has closed
      showStatus("請在列印視窗選擇印表機");
      window.print();
    } catch (error) {
      release();
      throw error;
    }
  });
}

// Opens a recipe from its text. `name` is the file's name, for the messages. `offer` is the number a shell
// gave with a file it handed over, returned to it once that file is the map on screen.
export async function openRecipe(name, text, offer = null) {
  if (!allowed().open) return;
  s.opening = true;
  syncActions();
  showStatus(`打開 ${name} 中⋯`, true);
  try {
    const loaded = JSON.parse(await text);
    if (typeof loaded !== "object" || loaded === null || Array.isArray(loaded)) throw new Error("不是「地理出圖」的地圖檔");
    // The server completes and checks the file; the page only ever holds a recipe it has returned. A map opened
    // is first seen on the canvas, as any map taken up is (stage.js resetMap).
    const result = await (await post("/api/render", { recipe: loaded, dpi: Number(dom.previewDpi.value), canvas: deskCanvas() },
      RENDER_PATIENCE_MS, `打開 ${name} 中`, true)).json();
    resetMap();                  // as for any map that replaces the one held: then the file's own
    s.recipe = result.recipe;
    s.meta = result.meta;
    s.lastGood = result.recipe;
    s.shownView = result.meta.view;
    s.baseline = JSON.stringify(s.recipe);
    s.documentName = name;
    dom.preview.src = result.image;
    await dom.preview.decode().catch(() => {});
    s.started = true;
    s.browsing = false;
    showStage();
    placePage();
    showMode();
    tell("inspector");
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
    tell("free");
    syncActions();
  }
}

// Fills a resolution menu and remembers the choice on this computer: it is how the user likes to
// work, not part of the map, so it is not in the recipe.
export function fillResolution(menu, offered, key) {
  for (const [dpi, label] of Object.entries(offered.choices)) menu.append(new Option(label, dpi));
  let saved = null;
  try { saved = storage.getItem(key); } catch { /* storage is off: use the default */ }
  menu.value = saved in offered.choices ? saved : String(offered.default);
  menu.addEventListener("change", () => { try { storage.setItem(key, menu.value); } catch { /* not remembered */ } });
}
