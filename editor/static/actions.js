// What may be done at this moment. The buttons, a shell's menus and its commands all follow this.
import { dom, s, edited, typing, typingAnywhere } from "./state.js";
import { tellHost } from "./shell.js";

const EXPORT_DPI_TITLE = "匯出 PNG 的解析度";

// Why the picture cannot be exported now, or "" when it can. The file must be the picture on screen,
// so anything still on its way to the preview blocks it.
export function exportBlocked() {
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
export function syncActions() {
  const can = allowed();
  const blocked = exportBlocked();
  for (const control of [dom.exportPng, dom.exportPdf, dom.exportCopy, dom.exportDpi]) control.disabled = !can.export;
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
export function allowed() {
  // The terms are not yet agreed to, or the tour is showing the page round: nothing may be done from a menu or a key.
  if (dom.welcome.open || !dom.tour.hidden) return {};
  // The settings dialog is in front: nothing behind it may be changed from a menu or a key.
  if (dom.settings.open) return { settings: true };
  // The figures being brought in are settled first; meanwhile Undo and Redo are only about the typing in its boxes.
  if (document.querySelector("dialog.importer[open]")) return typingAnywhere() ? { undo: true, redo: true } : {};
  // The library is in front: a layer is picked or a file read first.
  if (document.querySelector("dialog.library[open]")) return {};
  // More data may be added from the menu while the data dialog is up. Not while a file is exported or opened:
  // that waits in the same card in front of everything, and the two would take it from each other.
  // An install goes on in the background: the dialog opens again meanwhile, to see it or call it off.
  if (dom.packs.open) return { packs: !s.exporting && !s.opening };
  const working = s.running || s.queued || s.exporting || s.opening;
  const steady = s.started && !s.browsing && !s.opening && !s.exporting;            // the recipe may be changed now
  // The map is moved only on the screen it is drawn for: between the canvas and the sheet, the picture is the other one's.
  const placed = Boolean(s.meta.view) && Boolean(s.meta.canvas) === (s.mode === "map");
  return { fresh: s.started && !s.browsing && !working, open: !working, save: s.started && !working, export: !exportBlocked(),
    refresh: steady && !working, view: steady && placed, settings: true, panel: s.started && !s.browsing && !s.focused,
    focus: s.started && !s.browsing, tour: !working, packs: !s.exporting && !s.opening,
    undo: steady && (typing() || s.history.past.length > 0), redo: steady && (typing() || s.history.future.length > 0) };
}
