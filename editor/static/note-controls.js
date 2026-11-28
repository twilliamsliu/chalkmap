// The notes tab of the inspector: the kinds of note, one folded line for each note, and its settings.
// Which kind is listed and which note is open are how the user is working, not part of the map.

import { el } from "./elements.js";
import { KINDS as NOTE_KINDS, withNote, radiusOf, withRadius, RADIUS_KM } from "./notes.js";
import { group, field, check, text, range } from "./fields.js";

// The notes tab lists one kind of note at a time, each folded to a line until it is opened. Which kind is
// listed and which note is open are how the user is working, not part of the map.
const NOTE_TYPE = [6, 72, 1];        // points, as geomaps/notes.py takes them: least, most, the step of the bar
const NOTE_LINE = [0.3, 12, 0.1];
const NOTE_PAD = [0, 8, 0.1];        // millimetres
const NOTE_SHADE = [10, 100, 5];     // per cent
let noteKind = "text";
let openNote = null;
/** Lists the kind of the note at `index` and unfolds its settings, at the next rebuild. */
export function openNoteRow(kind, index) {
  noteKind = kind;
  openNote = index;
}
// A colour to pick, on a line with a word beside it.
function colourPick(label, value, onChange) {
  const picker = el("input", { type: "color", value, "aria-label": label, onchange: () => onChange(picker.value) });
  return el("label", { class: "colour-pick" }, [picker, el("span", { text: label })]);
}
/** What is wrong with where a note lies, if anything: "empty", "gone" (the map does not show it) or "outside"
 * (it is drawn, and reaches past the map frame or the sheet). `place` is the server's word on it, or null when not known yet. */
export function noteTrouble(note, place) {
  if (note.type === "text" && !note.text) return "empty";
  if (!place) return "";
  if (!place.drawn) return "gone";
  return place.outside ? "outside" : "";
}
const TROUBLE_FLAG = { empty: "沒有文字", gone: "不在畫面裡", outside: "超出範圍" };
function noteFields(note, place, index, change, actions, base) {
  const fields = [];
  if (note.type === "text") {
    fields.push(field("文字", text(note.text, (v) => change({ text: v }), { maxlength: 120 })),
      range("大小", note.size, NOTE_TYPE[0], NOTE_TYPE[1], (v) => change({ size: v }), NOTE_TYPE[2], " 點"),
      check("粗體", note.bold, (v) => change({ bold: v })),
      check("文字後面墊白底", note.backed, (v) => change({ backed: v })));
    if (note.backed) {
      fields.push(range("白底留邊", note.pad, NOTE_PAD[0], NOTE_PAD[1], (v) => change({ pad: v }), NOTE_PAD[2], " 公釐"),
        range("白底深淺（愈大愈不透明）", note.shade, NOTE_SHADE[0], NOTE_SHADE[1], (v) => change({ shade: v }), NOTE_SHADE[2], "%"));
    }
  } else {
    fields.push(range("粗細", note.width, NOTE_LINE[0], NOTE_LINE[1], (v) => change({ width: v }), NOTE_LINE[2], " 點"));
    if (note.type === "box" || note.type === "ellipse") fields.push(check("裡面塗上淡淡的顏色", note.filled, (v) => change({ filled: v })));
    const km = radiusOf(note);
    if (km !== null) {
      // A circle of so many kilometres about the place it is on: a reach from a station, a town, an epicentre.
      const input = el("input", { type: "number", min: RADIUS_KM[0], max: RADIUS_KM[1], step: 0.1, value: String(km), "aria-label": "半徑（公里）",
        onchange: () => { const v = Number(input.value); if (v > 0) change(withRadius(note, v)); } });
      fields.push(field("半徑（公里，在地上量）", input),
        el("p", { class: "note-held", text: "輸入半徑會變成正圓，圓心不動。例如「離震央 30 公里」。" }));
    }
  }
  fields.push(colourPick("顏色", note.colour, (v) => change({ colour: v })));
  if (base === "taiwan") {
    const reaching = note.anchor === "map" && noteTrouble(note, place) === "outside";
    fields.push(el("p", { class: "note-held", "data-anchor": note.anchor, text: reaching ? "跟著地圖：平移縮放時指著同一個地方。現在有一部分超出地圖框。"
      : note.anchor === "map" ? "跟著地圖：整個在地圖框內，平移縮放時指著同一個地方。" : "固定在紙上：不跟著地圖移動。整個拖進地圖框內就會跟著地圖。" }));
  }
  const trouble = noteTrouble(note, place);
  if (trouble === "empty") fields.push(el("p", { class: "note-warning", text: "還沒有文字，圖上不會出現。" }));
  if (trouble === "gone") {
    fields.push(el("div", { class: "data-line note-warning" }, [
      el("span", { text: note.anchor === "map" && !place.points.length ? "世界地圖上不會出現：它是釘在臺灣地圖的位置上的。" : "不在目前的畫面裡，圖上不會出現。" }),
      el("button", { type: "button", class: "small", text: "移到畫面中央", onclick: () => actions.centreNote(index) })]));
  }
  if (trouble === "outside") {
    fields.push(el("div", { class: "data-line note-warning" }, [
      el("span", { text: note.anchor === "map" ? "有一部分超出地圖的圖框。把它拖進來，或改小一點。" : "有一部分超出紙張，超出的部分印不出來。" }),
      el("button", { type: "button", class: "small", text: "移到畫面中央", onclick: () => actions.centreNote(index) })]));
  }
  return fields;
}
// One note: a line with its name, which unfolds into its settings.
function noteRow(recipe, place, index, nth, set, actions) {
  const note = recipe.notes[index];
  const change = (changes) => set({ notes: withNote(recipe.notes, index, { ...note, ...changes }) });
  const kind = Object.fromEntries(NOTE_KINDS)[note.type];
  const open = openNote === index;
  const trouble = noteTrouble(note, place);
  const name = note.type === "text" ? note.text || "（還沒有文字）" : `${kind} ${nth}`;
  const swatch = el("span", { class: "note-swatch", "aria-hidden": "true" });
  swatch.style.background = note.colour;       // through the style object: the page's policy refuses a style written as an attribute
  const head = el("button", { type: "button", class: "note-head", "aria-expanded": String(open), title: open ? "收起來" : "打開設定",
    onclick: () => { openNote = open ? null : index; actions.refresh(); } }, [
    el("span", { class: "note-fold", "aria-hidden": "true" }),
    swatch,
    el("span", { class: "note-name", text: name }),
    ...(trouble ? [el("span", { class: "note-flag", text: TROUBLE_FLAG[trouble] })] : [])]);
  const remove = el("button", { type: "button", class: "note-remove", title: "刪掉這個標註", "aria-label": `刪掉${name}`,
    onclick: () => {
      openNote = openNote === index ? null : openNote !== null && openNote > index ? openNote - 1 : openNote;
      set({ notes: withNote(recipe.notes, index, null) });
    } }, [el("span", { text: "×", "aria-hidden": "true" })]);
  return el("section", { class: "note-row", "data-note": index, "data-open": String(open) }, [
    el("div", { class: "note-bar" }, [head, remove]),
    ...(open ? [el("div", { class: "note-fields" }, noteFields(note, place, index, change, actions, recipe.base))] : [])]);
}
// The notes tab: the kinds of note side by side, and under them the notes of the kind chosen, with a button for one more.
export function notesPanel(recipe, meta, set, actions) {
  const places = Object.fromEntries((meta.notes || []).map((place) => [place.index, place]));
  // Where a note lies is known only of the notes the drawing on screen shows: one changed since has no place yet.
  const placeOf = (index) => (actions.noteShown(index) ? places[index] : null);
  const of = (kind) => recipe.notes.map((note, index) => ({ note, index })).filter(({ note }) => note.type === kind);
  // The note unfolded is known by its place in the list, which Undo can give to another: then nothing is unfolded.
  if (openNote !== null && recipe.notes[openNote]?.type !== noteKind) openNote = null;
  const kinds = el("div", { class: "note-kinds", role: "group", "aria-label": "標註的種類" }, NOTE_KINDS.map(([kind, label]) => {
    const mine = of(kind);
    const flagged = mine.some(({ note, index }) => ["gone", "outside"].includes(noteTrouble(note, placeOf(index))));
    return el("button", { type: "button", class: "note-kind", "data-kind": kind, "aria-pressed": String(kind === noteKind),
      "aria-label": `${label}${mine.length ? `，${mine.length} 個` : ""}${flagged ? "，有的不在畫面裡或超出範圍" : ""}`,
      title: flagged ? `${label}：有的不在畫面裡或超出範圍` : label, onclick: () => { noteKind = kind; actions.refresh(); } },
    [el("span", { text: label }), ...(mine.length ? [el("span", { class: "note-count", "data-flagged": String(flagged), text: String(mine.length) })] : [])]);
  }));
  const label = Object.fromEntries(NOTE_KINDS)[noteKind];
  const listed = of(noteKind);
  const add = el("button", { type: "button", class: "note-new", text: `＋ 新增${label}`, onclick: () => actions.addNote(noteKind) });
  const hint = listed.length ? "點一列打開它的設定。在圖上拖曳可以移動，拖圓點改方向與大小；點圖上的標註也會跳到這裡。"
    : `還沒有${label}。按「新增${label}」，它會出現在圖的中央，再拖到要的地方。`;
  const held = recipe.base === "taiwan" ? "整個在地圖框內的標註會跟著地圖走：平移、縮放之後還是指著同一個地方。有任何一部分在框外的固定在紙上。拖曳時游標旁會說放開後是哪一種。"
    : "世界地圖上的標註固定在紙上：平移或縮放之後要自己再拖。";
  return [kinds, add, el("div", { class: "note-list" }, listed.map(({ index }, nth) => noteRow(recipe, placeOf(index), index, nth + 1, set, actions))),
    el("p", { class: "group-note", text: hint }), el("p", { class: "group-note", text: held })];
}