// The two screens a map is worked on: the canvas, where the map alone fills the desk and is moved, zoomed and
// layered before any paper is thought of; and the sheet, where the paper is chosen and the title, legend and
// furniture laid out. The canvas keeps its own centre and scale (recipe.canvas), the sheet its own (recipe.view);
// a sheet with none shows what the canvas showed (geomaps/layout.py view_from_canvas).
import { el } from "./elements.js";
import { $, dom, s } from "./state.js";
import { tell, on } from "./store.js";
import { clearGesture } from "./view.js";
import { dropOutlines } from "./ring.js";
import { syncActions } from "./actions.js";

export const PX_PER_MM = 96 / 25.4;         // the canvas is drawn so that a millimetre of it is a CSS pixel's 96th of an inch
const DESK_PAD = 48;                        // as page.js leaves round the sheet
const RESIZE_SETTLE_MS = 400;
const legend = el("div", { id: "canvas-legend", class: "canvas-legend", hidden: true });

/** Whether the map on screen is the canvas. */
export const onCanvas = () => s.mode === "map";

/** The recipe's key for where the map on screen stands: the canvas's or the sheet's. */
export const viewKey = () => (onCanvas() ? "canvas" : "view");

/** The size of the canvas the desk has room for, [width, height] in millimetres, or undefined on the sheet. */
export function canvasSize() {
  if (!onCanvas()) return undefined;
  const room = dom.desk.getBoundingClientRect();
  const mm = (px) => Math.round(Math.max(80, px - DESK_PAD) / PX_PER_MM * 10) / 10;
  return [mm(room.width), mm(room.height)];
}

/** The canvas's centre and scale as the recipe keeps them, with the canvas's size when they were set. */
export const canvasView = (view) => ({ ...view, width: s.meta.page.width, height: s.meta.page.height });

function showButton() {
  const button = $("layout-mode");
  button.textContent = onCanvas() ? "排版出圖" : "回到地圖";
  button.title = onCanvas() ? "選紙張、排標題與圖例，準備印出或匯出" : "回到只有地圖的畫面，自由移動與縮放";
  button.setAttribute("aria-pressed", String(!onCanvas()));
  dom.desk.dataset.mode = s.mode;
}

/** The canvas's own legend, beside it: the map's legend is the sheet's, and not drawn on the canvas. */
export function showCanvasLegend() {
  const rows = s.meta.canvas ? s.meta.legend?.rows ?? [] : [];
  legend.hidden = !onCanvas() || !s.started || s.browsing || !rows.length;
  if (legend.hidden) return;
  const mark = (row) => {
    if (row[0] === "swatch") {
      const swatch = el("span", { class: "canvas-legend-swatch" });
      swatch.style.background = row[1];
      return swatch;
    }
    const line = el("span", { class: "canvas-legend-line" });
    line.style.borderTop = `${Math.max(1.5, row[2] * 1.4)}px ${row.length === 5 && row[3] ? "dashed" : "solid"} ${row[1]}`;
    return line;
  };
  legend.replaceChildren(
    ...(s.meta.legend.title ? [el("p", { class: "canvas-legend-title", text: s.meta.legend.title })] : []),
    ...rows.map((row) => el("p", { class: "canvas-legend-row" }, [mark(row), el("span", { text: row[row.length - 1] })])),
    el("p", { class: "canvas-legend-note", text: "這是畫面上的參考；印出的圖例在「排版出圖」裡調整。" }),
  );
}

/** Goes over to the canvas ("map") or the sheet ("sheet"), and draws the map there. */
export function setMode(mode) {
  if (mode === s.mode) return;
  s.mode = mode;
  clearTimeout(s.settle);
  s.gesture = null;
  clearGesture();
  dropOutlines();
  showButton();
  showCanvasLegend();
  syncActions();
  if (s.started && !s.browsing) tell("view");          // drawn at once, as a move of the map is
}

// A map taken up starts on the canvas (stage.js resetMap): the button says so before its first drawing.
on("started", () => { showButton(); showCanvasLegend(); });

export function bindMode() {
  dom.desk.append(legend);
  $("layout-mode").addEventListener("click", () => setMode(onCanvas() ? "sheet" : "map"));
  // A canvas of another size is another picture: drawn again once the window has settled.
  let resizing = null;
  window.addEventListener("resize", () => {
    if (!onCanvas() || !s.started || s.browsing) return;
    clearTimeout(resizing);
    resizing = setTimeout(() => {
      const [width, height] = canvasSize();
      const page = s.meta.page;
      if (page && (Math.abs(page.width - width) > 2 || Math.abs(page.height - height) > 2)) tell("view");
    }, RESIZE_SETTLE_MS);
  });
  showButton();
}
