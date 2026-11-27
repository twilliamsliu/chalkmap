// Typing a text of the sheet (the title, the subtitle) where it stands on the map, instead of in the inspector.
import { el } from "./elements.js";

const POINT_MM = 0.3528;
const MAX_LENGTH = 200;
const COMPOSING_KEY = 229;

/** Puts a text box over one text of the sheet. Enter or leaving the box keeps what was typed; Escape drops it.
 * @param {HTMLElement} page the sheet, which the box is laid on
 * @param {{x: number, y: number, w: number, h: number}} place the text's rectangle, in millimetres of paper
 * @param {{value: string, points: number, bold: boolean, perMm: number, label: string, font: string}} look
 * @param {(value: string) => void} keep called with the new text, only when it differs
 * @param {() => void} after called once the box is gone, kept or not
 * @returns {HTMLInputElement} */
export function editInPlace(page, place, { value, points, bold, perMm, label, font }, keep, after) {
  page.querySelector(".inline-edit")?.remove();
  let settled = false;
  const finish = (take) => {
    if (settled) return;
    settled = true;
    const typed = box.value.trim();
    box.remove();
    if (take && typed !== value) keep(typed);
    after();
  };
  const box = el("input", { type: "text", class: "inline-edit", value, maxlength: MAX_LENGTH, "aria-label": label,
    onblur: () => finish(true),
    onkeydown: (event) => {
      // Choosing a character in an input method also sends Enter and Escape (as key code 229 once it has ended): those are not ours.
      if (event.isComposing || event.keyCode === COMPOSING_KEY) return;
      if (event.key === "Enter") { event.preventDefault(); finish(true); }
      if (event.key === "Escape") { event.preventDefault(); event.stopPropagation(); finish(false); }
    } });
  Object.assign(box.dataset, { x: place.x, y: place.y, w: place.w, h: place.h, points });
  Object.assign(box.style, { fontWeight: bold ? "700" : "400", fontFamily: `"${font}", var(--font-ui)` });
  page.append(box);
  placeInPlace(page, perMm);
  box.focus();
  box.select();
  return box;
}

/** Lays the box, if one is open, where its text stands at this size of sheet: the window was resized, or the sheet redrawn.
 * @param {HTMLElement} page @param {number} perMm screen pixels to a millimetre of paper */
export function placeInPlace(page, perMm) {
  const box = page.querySelector(".inline-edit");
  if (!box) return;
  const { x, y, w, h, points } = box.dataset;
  Object.assign(box.style, { left: `${x * perMm}px`, top: `${y * perMm}px`, width: `${w * perMm}px`, height: `${h * perMm}px`,
    fontSize: `${points * POINT_MM * perMm}px` });
}
