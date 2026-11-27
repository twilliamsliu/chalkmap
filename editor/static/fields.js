// The fields the inspector is built of: a labelled field, a check, a choice, a colour, a width, a line of
// text, chips, a bar to drag, and a group of them under a heading. Each reports a change and keeps no state.

import { el } from "./elements.js";

// A group of settings under a heading, with a word after the heading saying what is set inside.
export function group(title, hint, children) {
  return el("section", { class: "group" }, [
    el("h3", { class: "group-title" }, [el("span", { text: title }), el("span", { class: "group-hint", text: hint })]),
    el("div", { class: "group-body" }, children),
  ]);
}
// Marks the control that edits one element of the sheet (title, legend, north arrow...), so a click on
// that element in the preview can find it. The names are the server's, from the drawing's `elements`.
export function editorOf(key, node) {
  node.dataset.target = key;
  return node;
}
export function field(label, control) {
  return el("label", { class: "field" }, [el("span", { class: "field-label", text: label }), control]);
}
export function check(label, checked, onChange) {
  const input = el("input", { type: "checkbox", onchange: () => onChange(input.checked) });
  input.checked = checked;
  return el("label", { class: "check" }, [input, el("span", { text: label })]);
}
export function select(options, value, onChange) {
  const node = el("select", { onchange: () => onChange(node.value) },
    options.map(([key, label]) => el("option", { value: key, text: label })));
  node.value = String(value);
  return node;
}
// A colour to pick, with a word beside it and a way back to the usual one.
export function colourField(label, value, usual, onChange) {
  const picker = el("input", { type: "color", value, "aria-label": label, onchange: () => onChange(picker.value) });
  const back = el("button", { type: "button", class: "small", text: "回到黑色", onclick: () => onChange(usual) });
  back.hidden = value === usual;
  return el("div", { class: "field" }, [el("span", { class: "field-label", text: label }), el("div", { class: "colour-row colour-pick" }, [picker, back])]);
}
// A line's width in points, from a few named ones. A width from a file that is none of them is listed as it is, so it is not lost.
export function widthField(label, value, widths, onChange) {
  const known = widths.some(([width]) => width === value);
  const choices = known ? widths : [...widths, [value, `${value} 點（檔案裡的設定）`]];
  return field(label, select(choices.map(([width, name]) => [String(width), name]), value, (v) => onChange(Number(v))));
}
export function text(value, onChange, props = {}) {
  const node = el("input", { type: "text", maxlength: 200, ...props, onchange: () => onChange(node.value) });
  node.value = value;
  return node;
}
export function chips(names, pressed, onToggle, variant = "") {
  return names.map((name) => el("button", {
    type: "button", class: `chip ${variant}`, text: name, "aria-pressed": String(pressed.includes(name)),
    onclick: () => onToggle(pressed.includes(name) ? pressed.filter((n) => n !== name) : [...pressed, name]),
  }));
}
// A bar to drag for a number. The figure beside it follows the hand; the map is asked for once the hand lets go.
export function range(label, value, min, max, onChange, step = 5, unit = "%") {
  const output = el("span", { class: "range-value", text: `${value}${unit}` });
  const input = el("input", { type: "range", min, max, step, oninput: () => { output.textContent = `${input.value}${unit}`; },
    onchange: () => onChange(Number(input.value)) });
  input.value = value;
  return field(label, el("div", { class: "field-row" }, [input, output]));
}