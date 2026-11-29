// The library of layers: what can be added to the map, by subject, and the user's own files. A layer already on
// the map is marked so; one whose data set is not added still comes, and its settings say how to add the data.
import { el } from "./elements.js";
import { $, s } from "./state.js";
import { postJson } from "./api.js";
import { tellHost } from "./shell.js";
import { syncActions } from "./actions.js";
import { set } from "./store.js";
import { addedFirst } from "./layers-controls.js";

const part = { dialog: $("library"), sections: $("library-sections"), input: $("library-input"), status: $("library-status") };
// What comes with the program, by subject; the overlays join them under their own headings (catalog.OVERLAYS).
// One drawn from a data set the teacher adds says so until it is added (`addedFirst`).
const BUILT_IN = [
  ["地形", [["contours", "等高線", "要先加裝地形"], ["relief", "地形陰影", "印出來有立體感；要先加裝地形"]]],
  ["水文", [["rivers", "河川", "主要河道與支流，可標河名"]]],
  ["氣候", [["climate", "氣候分布圖", "年雨量或年平均氣溫，1991–2020"], ["stations", "測站氣候圖", "各測站的月雨量與月均溫"]]],
];
// The colours the user's own layers take in turn, so two of them are told apart before any is set.
const OWN_COLOURS = ["#d6336c", "#1c7ed6", "#2b8a3e", "#f08c00", "#7048e8", "#0c8599"];

function say(text, kind = "") {
  part.status.textContent = text;
  part.status.dataset.kind = kind;
}

function add(id) {
  set({ layers: [...s.recipe.layers, id], hidden: s.recipe.hidden.filter((item) => item !== id) });
  part.dialog.close();
}

function item(id, name, note, taken) {
  return el("button", { type: "button", class: "library-item", "data-layer": id, disabled: taken, onclick: () => add(id) },
    [el("span", { class: "library-name", text: name }), el("span", { class: "library-note", text: taken ? "已在地圖上" : note })]);
}

function build() {
  const listed = new Set(s.recipe.layers);
  const overlaid = (heading) => [heading, s.options.overlays.filter((o) => o.group === heading).map((o) => [o.key, o.label, addedFirst(o.key, s.options)])];
  const headings = [...new Set(s.options.overlays.map((o) => o.group))];
  const [terrain, water, climate] = BUILT_IN;
  // Land and water first, then what people built, then what is protected or at risk; climate last.
  const subjects = [terrain, water, ...headings.filter((h) => h === "交通").map(overlaid),
    ...headings.filter((h) => h !== "交通").map(overlaid), climate];
  const world = s.recipe.base === "world";
  part.sections.replaceChildren(...(world ? [el("p", { class: "settings-note", text: "世界地圖可以加自己的檔案；其他圖層只有臺灣地圖有。" })]
    : subjects.map(([heading, items]) => el("section", { class: "library-section" }, [
      el("h3", { class: "library-heading", text: heading }),
      el("div", { class: "library-items" }, items.map(([id, name, note]) => item(id, name, note, listed.has(id)))),
    ]))));
}

const newId = () => Math.random().toString(36).slice(2, 8).replace(/[^a-z0-9]/g, "x").padEnd(6, "0");

// A file of the user's own, read by the server into layers (geomaps/userdata.py) and put on the map, each over the rest.
async function readFile(file) {
  if (file.size > 20_000_000) return say("檔案太大：自己的圖層最大 20 MB。", "bad");
  say(`讀取「${file.name}」中⋯`);
  const bytes = new Uint8Array(await file.arrayBuffer());
  let binary = "";
  for (let at = 0; at < bytes.length; at += 0x8000) binary += String.fromCharCode(...bytes.subarray(at, at + 0x8000));
  let answer;
  try {
    const response = await postJson("/api/layer-file", { name: file.name, data: btoa(binary) });
    answer = await response.json();
    if (!response.ok) return say(answer.error || "這個檔案讀不出來。", "bad");
  } catch {
    return say("這個檔案讀不出來。", "bad");
  }
  const taken = s.recipe.files.length;
  const layers = answer.layers.map((layer, at) => ({ ...layer, id: newId(), colour: OWN_COLOURS[(taken + at) % OWN_COLOURS.length] }));
  set({ files: [...s.recipe.files, ...layers], layers: [...s.recipe.layers, ...layers.map((l) => `file:${l.id}`)] });
  part.dialog.close();
}

/** Which way the list has more out of sight, "above", "below", both or neither: the list fades on that side (style.css). */
export function moreOf({ scrollTop, scrollHeight, clientHeight }) {
  const slack = 2;
  return [scrollTop > slack && "above", scrollTop + clientHeight < scrollHeight - slack && "below"].filter(Boolean).join(" ");
}

const showMore = () => { part.sections.dataset.more = moreOf(part.sections); };

/** Brings the library up. The list, not its first card, takes the focus: a ring round 等高線 looked like a choice
 * made, and the arrow keys and Page Down scroll the list from there, Tab goes on to the cards. */
export function openLibrary() {
  if (part.dialog.open) return;
  build();
  say("");
  part.dialog.showModal();
  part.sections.scrollTop = 0;
  part.sections.focus();
  showMore();
  syncActions();           // menus and keys stand down while it is up
}

/** `importTable` brings up the import of figures by county or township (import.js). */
export function bindLibrary(importTable) {
  $("library-file").addEventListener("click", () => {
    tellHost("choosing", { what: "layer", ask: ++s.asks }, true);      // a shell's file panel then offers layer files
    part.input.click();
  });
  part.input.addEventListener("change", () => { const [file] = part.input.files; if (file) readFile(file); part.input.value = ""; });
  $("library-table").addEventListener("click", () => { part.dialog.close(); importTable(); });
  $("library-close").addEventListener("click", () => part.dialog.close());
  part.sections.addEventListener("scroll", showMore, { passive: true });
  new ResizeObserver(showMore).observe(part.sections);
  for (const type of ["close", "cancel"]) part.dialog.addEventListener(type, () => setTimeout(syncActions));
}
