// What follows the pointer in focus mode, so a room can see where the presenter points: a ring around it,
// and the county under it lit up. The preview is one picture; the counties' outlines come from the server,
// in millimetres of the sheet, and lie over it unseen until the pointer is on one.
import { el } from "./elements.js";

const SVG = "http://www.w3.org/2000/svg";
const CLIP_ID = "outline-window";
const NAME_GAP_PX = 22;        // the county's name sits this far below and right of the pointer

const shape = (name, attributes = {}) => {
  const node = document.createElementNS(SVG, name);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  return node;
};

const pathOf = (rings) => rings.map((ring) => `M${ring.map(([x, y]) => `${x} ${y}`).join("L")}Z`).join("");

// The map's rectangle, less what is drawn over it: a lit county is cut away there. In mm.
function clipTo(frame, covered) {
  const box = (r) => `M${r.x} ${r.y}h${r.w}v${r.h}h${-r.w}Z`;
  const window = shape("clipPath", { id: CLIP_ID });
  window.append(shape("path", { d: [frame, ...covered].map(box).join(""), "clip-rule": "evenodd" }));
  return window;
}

// Where the pointer is on the sheet, in mm from its top left.
function millimetresOn(page, event, perMm) {
  const pageBox = page.getBoundingClientRect();
  return [(event.clientX - pageBox.left) / perMm, (event.clientY - pageBox.top) / perMm];
}

// The county of `paths` under the point [x, y] (mm), if it is on the map and not in a rectangle of `skip`.
function countyAt(paths, [x, y], frame, skip) {
  const within = (r) => x >= r.x && x <= r.x + r.w && y >= r.y && y <= r.y + r.h;
  if (!within(frame) || skip.some(within)) return null;
  return paths.find((entry) => entry.path.isPointInFill(new DOMPoint(x, y))) ?? null;
}

/** @param {{page: HTMLElement, desk: HTMLElement, ring: HTMLElement}} dom the sheet, the desk it lies on, the ring
 * @returns {{outline: Function, clear: Function, move: Function, leave: Function}} */
export function createPointer({ page, desk, ring }) {
  const layer = shape("svg", { class: "outlines", "aria-hidden": "true" });
  const name = el("span", { class: "pointer-name", "aria-hidden": "true", hidden: true });
  page.append(layer);
  desk.append(name);
  let paths = [];              // [{name, path}] of the drawing on screen
  let lit = null;

  const light = (found) => {
    if (found === lit) return;
    lit?.path.classList.remove("on");
    found?.path.classList.add("on");
    lit = found;
  };

  return {
    /** Lays the counties of the drawing on screen over it. `sheet` is {width, height} of the page and `frame` the
     * map's rectangle, in mm. `covered` are the rectangles of what is drawn over the map (legend, north arrow, scale
     * bar, inset maps): a lit county is cut away there, so it never paints over them. They must not overlap one another. */
    outline(counties, sheet, frame, covered = []) {
      const [window, group] = [clipTo(frame, covered), shape("g", { "clip-path": `url(#${CLIP_ID})` })];
      paths = counties.map((county) => ({ name: county.name, path: shape("path", { d: pathOf(county.rings), "fill-rule": "evenodd" }) }));
      group.append(...paths.map((entry) => entry.path));
      layer.setAttribute("viewBox", `0 0 ${sheet.width} ${sheet.height}`);
      layer.replaceChildren(window, group);
      lit = null;
    },
    /** Takes the outlines away: the drawing they belong to is no longer the one on screen. */
    clear() {
      paths = [];
      lit = null;
      layer.replaceChildren();
      name.hidden = true;
    },
    /** The pointer moved over the desk. `want` is {ring, county, names}; `skip` are rectangles in mm where no county is lit (the inset maps). */
    move(event, want, perMm, frame, skip = []) {
      const deskBox = desk.getBoundingClientRect();
      const [left, top] = [event.clientX - deskBox.left + desk.scrollLeft, event.clientY - deskBox.top + desk.scrollTop];
      ring.hidden = !want.ring;
      if (want.ring) ring.style.transform = `translate(${left}px, ${top}px)`;
      const found = want.county && frame ? countyAt(paths, millimetresOn(page, event, perMm), frame, skip) : null;
      light(found);
      name.hidden = !(found && want.names);
      if (!name.hidden) {
        name.textContent = found.name;
        name.style.transform = `translate(${left + NAME_GAP_PX}px, ${top + NAME_GAP_PX}px)`;
      }
    },
    /** The pointer left the desk, or focus mode ended. */
    leave() {
      ring.hidden = true;
      name.hidden = true;
      light(null);
    },
  };
}
