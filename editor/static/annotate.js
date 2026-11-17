// Notes on the sheet as things to take hold of: over each note the drawing shows, handles to drag it by.
// The drawing is one picture; a handle dragged moves alone, and the note follows when the map is drawn again.
import { el, showTab } from "./controls.js";
import { ground, dragged, newNote, withNote, POINTS_OF, MOST } from "./notes.js";
import { dom, s } from "./state.js";
import { showStatus } from "./status.js";
import { set } from "./draw.js";
import { prefer, markRail } from "./looks.js";

const CLICK_PX = 3;            // a press that moves less than this is a click, not a drag
const FLASH_MS = 1700;
const layer = el("div", { class: "notes-layer" });
dom.page.append(layer);

let holding = false;           // a handle is being dragged: the handles are not rebuilt under the hand

// Whether the note at `index` in the recipe is still the one the drawing on screen shows there.
export const shown = (index) => Boolean(s.lastGood) && JSON.stringify(s.recipe.notes[index]) === JSON.stringify(s.lastGood.notes[index]);
// What tells points of the drawing on screen as places on the ground: by the view it was drawn at, which
// `s.meta.view` runs ahead of once the map has been moved or a change undone.
const drawnGround = () => ground(s.lastGood, { ...s.meta, view: s.shownView });

// Brings a note's settings forward and marks them, so the eye lands on what was just clicked.
function select(index) {
  showTab(dom.form, "notes");
  if (!s.prefs.panelOpen) prefer("panelOpen", true);
  markRail();
  const row = dom.form.querySelector(`[data-note="${index}"]`);
  if (!row) return;
  row.scrollIntoView({ block: "center" });
  row.querySelector("input[type=text]")?.focus({ preventScroll: true });
  row.classList.remove("flash");
  void row.offsetWidth;        // the mark plays again on a second click
  row.classList.add("flash");
  setTimeout(() => row.classList.remove("flash"), FLASH_MS);
}

// Makes a handle follow the pointer while it is held, and on release moves the note (or, not moved, selects it).
function hold(handle, place, which) {
  let from = null;
  const partners = () => (which === "all" ? [...layer.querySelectorAll(`[data-index="${place.index}"]`)] : [handle]);
  handle.addEventListener("pointerdown", (event) => {
    if (event.button !== 0) return;
    event.preventDefault();
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur();      // what was being typed in the panel is taken in first
    if (!shown(place.index)) return showStatus("這個標註剛改過，等圖重畫好再拖。");
    holding = true;
    try { handle.setPointerCapture(event.pointerId); } catch { /* a pointer the browser does not know: the drag still works over the handle */ }
    from = { x: event.clientX, y: event.clientY };
  });
  handle.addEventListener("pointermove", (event) => {
    if (!from) return;
    for (const one of partners()) one.style.transform = `translate(${event.clientX - from.x}px, ${event.clientY - from.y}px)`;
  });
  const release = (event) => {
    if (!from) return;
    const [dx, dy] = [event.clientX - from.x, event.clientY - from.y];
    from = null;
    holding = false;
    for (const one of partners()) one.style.transform = "";
    const perMm = Number(dom.page.dataset.perMm);
    if (event.type !== "pointerup" || !shown(place.index)) return placeNotes(perMm);         // the pointer was taken away, or the map has changed under it
    if (Math.abs(dx) + Math.abs(dy) < CLICK_PX) return select(place.index);
    const note = dragged(s.recipe.notes[place.index], place.points, which, dx / perMm, dy / perMm, drawnGround());
    set({ notes: withNote(s.recipe.notes, place.index, note) });
  };
  handle.addEventListener("pointerup", release);
  handle.addEventListener("pointercancel", release);
}

function handle(kind, place, which, box, perMm, label) {
  const node = el("div", { class: `note-handle note-${kind}`, "data-index": place.index, title: label });
  Object.assign(node.style, { left: `${box.x * perMm}px`, top: `${box.y * perMm}px`, width: `${box.w * perMm}px`, height: `${box.h * perMm}px` });
  hold(node, place, which);
  return node;
}

/** Lays handles over the notes of the drawing on screen. `perMm` is screen pixels to a millimetre of paper. */
export function placeNotes(perMm) {
  if (holding) return;         // the drawing that arrived is of the notes as they were: the handles are laid again on release
  const handles = [];
  for (const place of s.meta.notes || []) {
    if (!place.drawn) continue;
    const name = `標註 ${place.index + 1}：拖曳移動，點一下看設定`;
    const point = ([x, y]) => ({ x, y, w: 0, h: 0 });
    if (place.type === "text") {
      handles.push(handle("body", place, "all", place.box, perMm, name));
    } else if (place.type === "box" || place.type === "ellipse") {
      // Taken hold of at the middle of its upper edge, not by its inside: the map inside it stays there to be moved and read.
      handles.push(handle("middle", place, "all", point([place.box.x + place.box.w / 2, place.box.y]), perMm, name));
      place.points.forEach((at, which) => handles.push(handle("end", place, which, point(at), perMm, "拖曳改大小")));
    } else {
      const [[x1, y1], [x2, y2]] = place.points;
      handles.push(handle("middle", place, "all", point([(x1 + x2) / 2, (y1 + y2) / 2]), perMm, name));
      place.points.forEach((at, which) => handles.push(handle("end", place, which, point(at), perMm, "拖曳這一端")));
    }
  }
  layer.replaceChildren(...handles);
}

/** Puts a new note of a kind in the middle of the map. Nothing can be placed before a map is drawn. */
export function addNote(kind) {
  if (!s.meta.frame) return;
  if (s.recipe.notes.length >= MOST) return showStatus(`標註最多 ${MOST} 個`);
  const note = newNote(kind, s.meta.frame, drawnGround(), s.recipe.notes.length);
  set({ notes: [...s.recipe.notes, note] });
}

/** Brings a note that the map no longer shows back to the middle of the map, keeping its look. */
export function centreNote(index) {
  const note = s.recipe.notes[index];
  if (!note || !s.meta.frame) return;
  const fresh = newNote(note.type, s.meta.frame, drawnGround(), index);
  set({ notes: withNote(s.recipe.notes, index, { ...note, anchor: fresh.anchor, ...Object.fromEntries(POINTS_OF[note.type].map((name) => [name, fresh[name]])) }) });
}
