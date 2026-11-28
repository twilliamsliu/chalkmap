// Measuring in focus mode, for a first estimate in class: click points on a map of Taiwan for the distance
// along them, or round an area for its size. What is measured shows on the screen only; it is not part of the
// map and is not saved. The points are kept as places on the ground, so they stay on them as the map is zoomed.
import { el } from "./elements.js";
import { dom, s } from "./state.js";
import { ground } from "./notes.js";
import { segments } from "./gallery.js";
import { toGround, toSheet, pathLength, ringArea, sayLength, sayArea } from "./measure-math.js";
import { toLonLat } from "./tm.js";
import { MOST } from "./notes.js";
import { set } from "./store.js";
import { showStatus } from "./status.js";

const SVG = "http://www.w3.org/2000/svg";
const TOOLS = [["none", "不量"], ["distance", "量距離"], ["area", "量面積"]];
const DOT_MM = 0.9;                            // a clicked point's radius on the sheet
const LABEL_GAP_PX = 14;
const SAME_POINT_PX = 4;
const KEPT_COLOUR = "#d6336c";                       // a click this close to the last point is the same one (the second of a double click)

const layer = document.createElementNS(SVG, "svg");
layer.setAttribute("class", "measures");
layer.setAttribute("aria-hidden", "true");
const label = el("span", { class: "measure-label", role: "status", hidden: true });
let hover = null;                              // where the pointer is, in TM2 metres, while a measurement is open

const shape = (name, attributes) => {
  const node = document.createElementNS(SVG, name);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  return node;
};

// What the map on screen needs for its points to be told as places, or null (a world map, nothing drawn).
const here = () => (s.focused ? ground(s.lastGood, s.meta) : null);

/** Whether measuring is on: in focus mode, a tool picked, on a map of Taiwan. Dragging the map stands aside then. */
export const measuring = () => s.measure.tool !== "none" && Boolean(here());

// What the points come to, as it is printed when kept on the map: "約 12.3 公里", "約 35.2 公頃".
function result(points) {
  if (s.measure.tool === "distance") return points.length > 1 ? `約 ${sayLength(pathLength(points))}` : null;
  return points.length > 2 ? `約 ${sayArea(ringArea(points))}` : null;
}

/** Keeps what was measured on the map: its line or ring as lines, and what it comes to as a word beside it,
 * held on the map like any note, so it is printed and saved and can be moved or changed in 標註. */
export function keepOnMap() {
  const points = s.measure.points;
  const words = result(points);
  if (!words) return;
  const ring = s.measure.tool === "area";
  const corners = (ring ? [...points, points[0]] : points).map(([x, y]) => toLonLat(x, y));
  const lines = corners.slice(1).map((to, at) => ({ type: "line", anchor: "map", from: corners[at], to, colour: KEPT_COLOUR, width: 1.6 }));
  const [x, y] = ring ? [points.reduce((a, p) => a + p[0], 0) / points.length, points.reduce((a, p) => a + p[1], 0) / points.length]
    : points[points.length - 1];
  const label = { type: "text", anchor: "map", at: toLonLat(x, y), text: words, size: 11, colour: "#222222", bold: true, backed: true, pad: 1.2, shade: 85 };
  if (s.recipe.notes.length + lines.length + 1 > MOST) {
    showStatus(`標註最多 ${MOST} 個，這次量的放不下；可以先刪掉一些標註，或少點幾個點`);
    return;
  }
  set({ notes: [...s.recipe.notes, ...lines, label] });
  clearMeasure();
  showStatus(`已把「${words}」放到圖上，可以在「標註」分頁調整或刪掉`);
}

// What the points measure, as said beside the last one.
function said(points) {
  if (s.measure.tool === "distance") return points.length > 1 ? `距離約 ${sayLength(pathLength(points))}` : "再點下一個點";
  if (points.length < 3) return "再點幾個點圍出範圍";
  return `面積約 ${sayArea(ringArea(points))}（周長約 ${sayLength(pathLength([...points, points[0]]))}）`;
}

/** Draws what is being measured over the sheet: the points, the line or ring through them, and what it comes to. */
export function placeMeasure() {
  const on = here();
  const points = s.measure.points;
  if (!on || s.measure.tool === "none" || !points.length || !s.meta.page) {
    layer.replaceChildren();
    label.hidden = true;
    return;
  }
  const shown = s.measure.open && hover ? [...points, hover] : points;
  const marks = shown.map((point) => toSheet(point, on));
  const line = marks.map(([x, y]) => `${x},${y}`).join(" ");
  const closed = s.measure.tool === "area";
  layer.setAttribute("viewBox", `0 0 ${s.meta.page.width} ${s.meta.page.height}`);
  layer.replaceChildren(
    shape(closed ? "polygon" : "polyline", { points: line, class: closed ? "measure-area" : "measure-line" }),
    ...marks.slice(0, points.length).map(([cx, cy]) => shape("circle", { cx, cy, r: DOT_MM, class: "measure-dot" })),
  );
  const perMm = Number(dom.page.dataset.perMm);
  const [x, y] = marks[marks.length - 1];
  label.textContent = said(shown);
  label.style.transform = `translate(${x * perMm + LABEL_GAP_PX}px, ${y * perMm + LABEL_GAP_PX}px)`;
  label.hidden = false;
}

function showTools() {
  const can = Boolean(ground(s.lastGood, s.meta));
  segments(dom.focusMeasure, TOOLS, s.measure.tool, pick);
  for (const button of dom.focusMeasure.children) {
    button.disabled = !can && button.dataset.choice !== "none";
    button.title = can ? "" : "世界地圖的投影會讓距離與面積變形，只有臺灣的地圖能量";
  }
  dom.focusMeasureClear.hidden = !s.measure.points.length;
  dom.focusMeasureKeep.hidden = !result(s.measure.points);
}

function pick(tool) {
  s.measure = { tool, points: [], open: true };
  hover = null;
  showTools();
  placeMeasure();
}

/** Takes away what was measured, keeping the tool. */
export function clearMeasure() {
  s.measure = { ...s.measure, points: [], open: true };
  hover = null;
  showTools();
  placeMeasure();
}

/** Focus mode began or ended: measuring starts afresh with no tool, and ends with it. */
export function resetMeasure() {
  pick("none");
}

function add(event) {
  const on = here();
  const perMm = Number(dom.page.dataset.perMm);
  const box = dom.page.getBoundingClientRect();
  const point = toGround([(event.clientX - box.left) / perMm, (event.clientY - box.top) / perMm], on);
  const points = s.measure.open ? s.measure.points : [];
  const last = points[points.length - 1];
  if (last && Math.hypot(point[0] - last[0], point[1] - last[1]) < SAME_POINT_PX / perMm * on.scale / 1000) return;
  s.measure = { ...s.measure, points: [...points, point], open: true };
  showTools();
  placeMeasure();
}

function finish() {
  if (!s.measure.points.length || !s.measure.open) return;
  s.measure = { ...s.measure, open: false };
  hover = null;
  placeMeasure();
}

function back() {
  s.measure = { ...s.measure, points: s.measure.points.slice(0, -1), open: true };
  showTools();
  placeMeasure();
}

export function bindMeasure() {
  dom.page.append(layer);
  dom.desk.append(label);
  // Caught before the map's own dragging (view.js), which stands aside while measuring.
  dom.frame.addEventListener("pointerdown", (event) => {
    if (event.button !== 0 || !measuring()) return;
    event.preventDefault();
    add(event);
  });
  dom.frame.addEventListener("dblclick", (event) => { if (measuring()) { event.preventDefault(); finish(); } });
  dom.frame.addEventListener("pointermove", (event) => {
    if (!measuring() || !s.measure.open || !s.measure.points.length) return;
    const perMm = Number(dom.page.dataset.perMm);
    const box = dom.page.getBoundingClientRect();
    hover = toGround([(event.clientX - box.left) / perMm, (event.clientY - box.top) / perMm], here());
    placeMeasure();
  });
  dom.frame.addEventListener("pointerleave", () => { hover = null; placeMeasure(); });
  // Enter ends a measurement, Backspace takes its last point back, and Escape takes it away before it ends focus mode.
  window.addEventListener("keydown", (event) => {
    if (!measuring() || !s.measure.points.length || document.querySelector("dialog[open]")) return;
    if (event.target.closest?.("input, select, textarea, button, a, [role=button]")) return;     // keys on a control are the control's
    const act = { Enter: finish, Backspace: back, Escape: clearMeasure }[event.key];
    if (!act) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    act();
  }, true);
  dom.focusMeasureClear.addEventListener("click", clearMeasure);
  dom.focusMeasureKeep.addEventListener("click", keepOnMap);
  showTools();
}

/** A new drawing is on screen: the tools say whether it can be measured, and what was measured lies on it again. */
export function measureDrawn() {
  showTools();
  placeMeasure();
}
