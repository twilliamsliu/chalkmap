// Notes on the sheet as things to take hold of: over each note the drawing shows, handles to drag it by.
// The drawing is one picture; a handle dragged moves alone, and the note follows when the map is drawn again.
import { el, showTab, openNoteRow, noteTrouble } from "./controls.js";
import { ground, dragged, newNote, withNote, under, POINTS_OF, MOST } from "./notes.js";
import { dom, s } from "./state.js";
import { showStatus } from "./status.js";
import { set, showSettings } from "./draw.js";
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
function select(index, takeFocus = true) {
  const note = s.recipe.notes[index];
  if (!note) return;
  openNoteRow(note.type, index);
  showSettings();
  showTab(dom.form, "notes");
  if (!s.prefs.panelOpen) prefer("panelOpen", true);
  markRail();
  const row = dom.form.querySelector(`[data-note="${index}"]`);
  if (!row) return;
  row.scrollIntoView({ block: "center" });
  if (takeFocus) (row.querySelector("input[type=text]") ?? row.querySelector(".note-head")).focus({ preventScroll: true });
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
  openNoteRow(kind, s.recipe.notes.length);      // the new one's settings are what is wanted next
  set({ notes: [...s.recipe.notes, note] });
}

// A click inside a box or ellipse (its inside has no handle: the map there is still to be moved) brings its settings forward.
let pressed = null;
dom.frame.addEventListener("pointerdown", (event) => { pressed = event.button === 0 ? { x: event.clientX, y: event.clientY } : null; });
dom.frame.addEventListener("pointerup", (event) => {
  const from = pressed;
  pressed = null;
  if (!from || s.focused || Math.abs(event.clientX - from.x) + Math.abs(event.clientY - from.y) >= CLICK_PX) return;
  const [sheet, perMm] = [dom.page.getBoundingClientRect(), Number(dom.page.dataset.perMm)];
  const index = under(s.meta.notes || [], [(event.clientX - sheet.left) / perMm, (event.clientY - sheet.top) / perMm]);
  if (index !== null && shown(index)) select(index, false);       // the map keeps the keys: it was the map that was clicked
});

// What was last said of each note that is out of place, so that it is said once and not at every drawing.
let warned = new Set();

/** Another map is held: what was said of the last one's notes says nothing of this one's. */
export function forgetWarnings() { warned = new Set(); }

/** What to tell the user of notes that the drawing just made has put out of place: ones the map no longer shows,
 * and ones that reach past the map frame or the sheet. Empty when there is nothing new to say. */
export function noteWarning() {
  const places = Object.fromEntries((s.meta.notes || []).map((place) => [place.index, place]));
  const found = s.recipe.notes.map((note, index) => ({ note, place: places[index], trouble: shown(index) ? noteTrouble(note, places[index]) : "" }))
    .filter(({ trouble }) => trouble === "gone" || trouble === "outside");
  const keys = new Set(found.map(({ note, trouble }) => `${trouble} ${JSON.stringify(note)}`));
  const fresh = found.filter(({ note, trouble }) => !warned.has(`${trouble} ${JSON.stringify(note)}`));
  warned = keys;
  if (!fresh.length) return "";
  if (fresh.length > 1) return `有 ${fresh.length} 個標註不在畫面裡或超出範圍。到「標註」看數字變紅的種類。`;
  const [{ note, place, trouble }] = fresh;
  const name = note.type === "text" ? `「${note.text}」` : "有一個標註";
  // A world map cannot show what is held on Taiwan's map: there is no bringing it back to the middle either.
  if (trouble === "gone" && !place.points.length) return `${name}是釘在臺灣地圖上的，世界地圖上不會出現。`;
  if (trouble === "gone") return `${name}不在目前的畫面裡，圖上不會出現。到「標註」可以把它移回畫面中央。`;
  return note.anchor === "map" ? `${name}有一部分超出地圖的圖框。` : `${name}有一部分超出紙張，超出的部分印不出來。`;
}

/** Brings a note that the map no longer shows back to the middle of the map, keeping its look. */
export function centreNote(index) {
  const note = s.recipe.notes[index];
  if (!note || !s.meta.frame) return;
  const fresh = newNote(note.type, s.meta.frame, drawnGround(), index);
  set({ notes: withNote(s.recipe.notes, index, { ...note, anchor: fresh.anchor, ...Object.fromEntries(POINTS_OF[note.type].map((name) => [name, fresh[name]])) }) });
}
