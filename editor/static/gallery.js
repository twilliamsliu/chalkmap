// The first screen: a wall of ready-made maps. Picking one and pressing Start draws it; everything
// about it can then be changed in the inspector. The last card leads to the same choices one by one.
import { apiAddress } from "./api.js";
import { pageName, pageChoice } from "./papers.js";
import { el } from "./elements.js";

const TURNS = [["portrait", "直式"], ["landscape", "橫式"]];
const RETRY_MS = 8000;

// A template whose data sets are not added has no picture (none of the agencies' data comes with the
// program): its card says what to add instead, and its picture is drawn once they are.
function lockedPicture(template, missing) {
  const wide = template.recipe.page.width > template.recipe.page.height;
  return el("span", { class: "template-picture template-locked", "data-wide": wide }, [
    el("span", { class: "template-sheet", "aria-hidden": "true" }, [mountains()]),
    el("span", { class: "template-needs", text: `需要安裝${missing}圖資` })]);
}

// The same mark as the side bar's 圖資管理: a range of hills.
function mountains() {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 16 16");
  for (const d of ["M1.8 12.5 5.6 6l2.6 4 1.7-2.4 4.3 4.9z", "M2 14.2h12"]) {
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", d);
    svg.append(path);
  }
  return svg;
}

function picture(template) {
  // An <img> sends no header of its own: the token goes in the picture's address (api.js).
  const path = `/api/thumbnail/${encodeURIComponent(template.id)}`;
  const image = el("img", { src: apiAddress(path), alt: "", loading: "lazy", draggable: "false" });
  // The first launch draws each picture as it is asked for: until then the card shows a blank sheet.
  image.addEventListener("load", () => { image.dataset.loaded = "true"; });
  // A picture not drawn now (it gave way to a map, or the engine was busy) is asked for once more, then left
  // until the wall is shown again (askPicturesAgain).
  image.addEventListener("error", () => {
    if (image.dataset.again) { image.hidden = true; image.dataset.unfinished = "true"; return; }
    image.dataset.again = "true";
    setTimeout(() => { image.src = apiAddress(path, { again: String(Date.now()) }); }, RETRY_MS);
  });
  const wide = template.recipe.page.width > template.recipe.page.height;
  return el("span", { class: "template-picture", "data-wide": wide }, [image]);
}

/** The wall is shown again: the pictures left unfinished (they gave way to the maps drawn meanwhile) are asked for anew. */
export function askPicturesAgain() {
  for (const image of document.querySelectorAll(".template-picture img[data-unfinished]")) {
    delete image.dataset.unfinished;
    delete image.dataset.again;
    image.hidden = false;
    image.src = apiAddress(new URL(image.src).pathname, { again: String(Date.now()) });
  }
}

function card(key, name, note, inside, actions) {
  return el("button", { type: "button", class: "template", "data-template": key, "aria-pressed": "false",
    onclick: () => actions.choose(key), ondblclick: () => actions.start(key) },
  [inside, el("span", { class: "template-name", text: name }), el("span", { class: "template-note", text: note })]);
}

// A row of buttons of which one is pressed. Built once and then only re-marked, so the button in use keeps the focus.
export function segments(holder, choices, value, onPick) {
  if (!holder.childElementCount) {
    holder.replaceChildren(...choices.map(([key, label]) =>
      el("button", { type: "button", class: "segment", text: label, "data-choice": key, onclick: () => onPick(key) })));
  }
  for (const button of holder.children) button.setAttribute("aria-pressed", String(button.dataset.choice === value));
}

// Fills the wall. `state` is {chosen, recipe}; `actions` is {choose(id), start(id), custom(), set(changes)};
// `missing(template)` is the names of the data sets it needs that are not added, or "".
// The cards are built once, so their pictures are not fetched again each time a choice changes; a card
// whose data sets were added or removed since gets its picture or its note anew.
export function buildGallery(dom, state, options, actions, missing = () => "") {
  if (!dom.grid.childElementCount) {
    dom.grid.replaceChildren(
      ...options.templates.map((t) => card(t.id, t.name, t.note, missing(t) ? lockedPicture(t, missing(t)) : picture(t), actions)),
      el("button", { type: "button", class: "template", onclick: actions.custom },
        [el("span", { class: "template-picture" }, [el("span", { class: "template-plus", text: "＋", "aria-hidden": "true" })]),
          el("span", { class: "template-name", text: "從頭自己設定" }), el("span", { class: "template-note", text: "一步一步選範圍與內容" })]));
  }
  for (const button of dom.grid.querySelectorAll("[data-template]")) {
    button.setAttribute("aria-pressed", String(button.dataset.template === state.chosen));
    const template = options.templates.find((t) => t.id === button.dataset.template);
    const needs = template ? missing(template) : "";
    if (button.dataset.locked !== String(Boolean(needs))) {
      if (button.dataset.locked !== undefined) button.firstElementChild.replaceWith(needs ? lockedPicture(template, needs) : picture(template));
      button.dataset.locked = String(Boolean(needs));
    } else if (needs) {
      button.querySelector(".template-needs").textContent = `需要安裝${needs}圖資`;
    }
  }
  const page = state.recipe.page;
  segments(dom.paperSize, Object.keys(options.pages).map((key) => [key, pageName(key, true)]), page.size, (v) => actions.set(pageChoice(v)));
  segments(dom.paperTurn, TURNS, page.orientation, (v) => actions.set({ "page.orientation": v }));
}

// The files opened or saved lately, in the side bar. `open(index)` asks the shell for one.
// `files` is [{name, picture}]: `picture` the address of a small picture of the map, or null when none was kept.
export function buildRecent(holder, list, files, open) {
  holder.hidden = !files.length;
  list.replaceChildren(...files.map(({ name, picture }, index) =>
    el("button", { type: "button", class: "side-item recent-item", title: name, onclick: () => open(index) },
      [picture ? el("img", { class: "recent-picture", src: picture, alt: "", draggable: "false" }) : el("span", { class: "recent-picture recent-blank", "aria-hidden": "true" }),
        el("span", { class: "recent-name", text: name.replace(/\.(chalkmap|geomap)$/, "") })])));
}
