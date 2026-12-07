// The layers tab: the map's layers as a list, top of the map first, each with its settings, a switch to show
// or hide it, a way up and down, and (but for the base) a way out; and a button to add more from the library
// (library.js). The recipe lists them bottom to top (geomaps/recipe.py); what is drawn follows from that list.
import { el } from "./elements.js";
import { pressGrip, cancelDrag } from "./layers-drag.js";
import { group, field, check, select, text, chips } from "./fields.js";
import { countiesGroup } from "./counties-controls.js";
import { reliefCard } from "./relief-controls.js";

const NAME_SEPARATORS = /[、,，\s]+/;
const SHAPE_WORDS = { point: "點", line: "線", area: "面" };
const SIZES = [[3, "小"], [6, "標準"], [9, "大"], [13, "特大"]];
const WIDTHS = [[0.6, "細"], [1.2, "標準"], [2, "粗"], [3.5, "特粗"]];
export const BASES = { taiwan: "counties", world: "world" };

// Whether a data set beyond the core (geomaps/packs.py) is there. Options from before there were any say nothing: then it is.
export const packAdded = (options, id) => options.packs?.find((pack) => pack.id === id)?.available ?? true;
/** Whether this version offers a data set at all: one withheld (the active faults) cannot be added, and is not drawn. */
export const packOffered = (options, id) => options.packs?.find((pack) => pack.id === id)?.offered ?? true;
const nameOfPack = (options, id) => options.packs?.find((pack) => pack.id === id)?.name ?? id;

// The layers drawn from a data set beyond the core, as geomaps/packs.py has them: a recipe's sections, and the overlays.
// The faults are withheld in this version, but a map made earlier may still ask for them: its card says so.
export const LAYER_PACKS = [["contours", "elevation"], ["relief", "elevation"], ["rivers", "rivers"]];
export const OVERLAY_PACKS = [["fault", "faults"]];
/** The data set a layer of the list is drawn from, or undefined for one that comes with the program. */
export const packOf = (id) => [...LAYER_PACKS, ...OVERLAY_PACKS].find(([layer]) => layer === id)?.[1];
/** What a layer drawn from a data set not yet added says in the library ("要先安裝地形"), or "" for one that can be drawn. */
export function addedFirst(id, options) {
  const pack = packOf(id);
  return pack && !packAdded(options, pack) ? `要先安裝${nameOfPack(options, pack)}` : "";
}
/** The data sets a recipe draws, added or not. A world map draws none. */
export function packsDrawn(recipe) {
  if (!recipe || recipe.base === "world") return [];
  const shown = [...LAYER_PACKS.filter(([layer]) => recipe[layer]?.show), ...OVERLAY_PACKS.filter(([key]) => recipe.overlays?.includes(key))];
  return [...new Set(shown.map(([, pack]) => pack))];
}

// A layer whose data set is not here: why nothing is drawn, and the way to add it, or, for one this version does not
// offer, that it may be kept or taken away. The card (`card`) is greyed, cannot be shown or hidden, and keeps its place.
const MISSING_WORDS = { missing: "未安裝圖資", withheld: "未提供圖資" };
function missingGroup(title, pack, options, actions) {
  const packName = nameOfPack(options, pack);
  const withheld = !packOffered(options, pack);
  const body = withheld
    ? [el("p", { class: "group-note", text: `這個版本不提供${packName}的圖資，這一層不會畫出來。可以留著（地圖檔會記得它），或從地圖拿掉。` })]
    : [el("p", { class: "group-note", text: `還沒安裝${packName}的圖資，這一層不會畫出來。到「圖資管理」看要去哪裡取得、怎麼安裝；安裝後就會出現。` }),
      el("button", { type: "button", class: "plain-button group-action", text: "圖資管理⋯", onclick: () => actions.openPacks?.([pack]) })];
  const node = group(title, MISSING_WORDS[withheld ? "withheld" : "missing"], body);
  node.dataset.missing = withheld ? "withheld" : "missing";
  return node;
}

function contoursGroup(recipe, options, meta, set, actions) {
  const layer = recipe.contours;
  if (!packAdded(options, "elevation")) return missingGroup("等高線", "elevation", options, actions);
  const intervals = [["0", "自動"], ...options.intervals.map((i) => [String(i), `${i} 公尺`])];
  return group("等高線", meta.contourInterval ? `每 ${meta.contourInterval} 公尺` : "", [
    field("等高距", select(intervals, layer.interval, (v) => set({ "contours.interval": Number(v) }))),
    check("標示高度", layer.labels, (v) => set({ "contours.labels": v })),
  ]);
}

function reliefGroup(recipe, options, meta, set, actions) {
  if (!packAdded(options, "elevation")) return missingGroup("地形暈渲", "elevation", options, actions);
  return reliefCard(recipe, meta, set);
}

function riversGroup(recipe, options, meta, set, actions) {
  const layer = recipe.rivers;
  if (!packAdded(options, "rivers")) return missingGroup("河川", "rivers", options, actions);
  const names = el("textarea", { rows: 2, onchange: () => set({ "rivers.names": names.value.split(NAME_SEPARATORS).filter(Boolean) }) });
  names.value = layer.names.join("、");
  const body = [check("顯示支流", layer.tributaries, (v) => set({ "rivers.tributaries": v })),
    field("要標名稱的河川（用頓號分開，留空就不標）", names)];
  if (meta.riverNames?.length) {
    body.push(el("div", { class: "field" }, [el("span", { class: "field-label", text: `這個範圍裡的河川（${meta.riverNames.length} 條，點一下切換）` }),
      el("div", { class: "chips chips-scroll" }, chips(meta.riverNames, layer.names, (list) => set({ "rivers.names": list })))]));
  }
  return group("河川", "", body);
}

// A climate map over the land: annual rainfall or mean temperature. It takes the place of the counties' colours.
function climateGroup(recipe, options, set) {
  const layer = recipe.climate;
  return group("氣候分布圖", options.climate[layer.element].name, [
    field("畫什麼", select(Object.entries(options.climate).map(([key, c]) => [key, c.name]), layer.element, (v) => set({ "climate.element": v }))),
    el("p", { class: "group-note", text: "1991–2020 年的平均，5 公里網格；畫氣候圖時，縣市不再依數值上色。金門、連江沒有氣溫資料。" }),
  ]);
}

// Climate charts beside the weather stations: which stations, chosen as chips.
function stationsGroup(recipe, options, set) {
  const layer = recipe.stations;
  return group("測站氣候圖", `${layer.names.length} 站`, [
    el("div", { class: "field" }, [el("span", { class: "field-label", text: "畫哪些測站" }),
      el("div", { class: "chips chips-scroll" }, chips(options.stations, layer.names, (names) => set({ "stations.names": names })))]),
    el("p", { class: "group-note", text: "中央氣象署有人站 1991–2020 年的月平均：長條是雨量、折線是氣溫，每張圖的刻度都一樣，可以互相比較。" }),
  ]);
}

// One of the layers drawn over the map (roads, parks...): nothing to set but where it lies. One drawn from a data set
// not here (the faults, withheld, on a map made earlier) says why nothing is drawn.
function overlayGroup(overlay, options, actions) {
  const pack = packOf(overlay.key);
  if (pack && !packAdded(options, pack)) return missingGroup(overlay.label, pack, options, actions);
  return group(overlay.label, overlay.group, []);
}

// One of the user's own layers: its name, colour, the size of its points or the width of its lines, and the
// property its features are named by on the map.
function fileGroup(layer, recipe, set) {
  const index = recipe.files.findIndex((f) => f.id === layer.id);
  const change = (key, value) => set({ files: recipe.files.map((f, at) => (at === index ? { ...f, [key]: value } : f)) });
  const picker = el("input", { type: "color", value: layer.colour, "aria-label": `${layer.name}的顏色`, onchange: () => change("colour", picker.value) });
  const count = layer.geojson.features.length;
  const body = [
    field("名稱（也是圖例上的字）", text(layer.name, (v) => change("name", v || layer.name))),
    el("div", { class: "field" }, [el("span", { class: "field-label", text: "顏色" }), el("div", { class: "colour-row colour-pick" }, [picker])]),
    layer.shape === "point"
      ? field("點的大小", select(SIZES.map(([v, l]) => [String(v), l]), String(layer.size), (v) => change("size", Number(v))))
      : field(layer.shape === "line" ? "線的粗細" : "邊框粗細", select(WIDTHS.map(([v, l]) => [String(v), l]), String(layer.width), (v) => change("width", Number(v)))),
  ];
  if (layer.fields.length) {
    body.push(field("在圖上標示", select([["", "不標"], ...layer.fields.map((f) => [f, f])], layer.labels, (v) => change("labels", v))));
  }
  return group(layer.name, `${count} 個${SHAPE_WORDS[layer.shape]}`, body);
}

// The settings of one layer of the list, by its id.
function groupOf(id, recipe, options, meta, set, actions, world) {
  if (id === "counties") return countiesGroup(recipe, options, meta, set, actions);
  if (id === "world") return world;
  if (id === "contours") return contoursGroup(recipe, options, meta, set, actions);
  if (id === "relief") return reliefGroup(recipe, options, meta, set, actions);
  if (id === "rivers") return riversGroup(recipe, options, meta, set, actions);
  if (id === "climate") return climateGroup(recipe, options, set);
  if (id === "stations") return stationsGroup(recipe, options, set);
  if (id.startsWith("file:")) {
    const layer = recipe.files.find((f) => `file:${f.id}` === id);
    return layer ? fileGroup(layer, recipe, set) : null;
  }
  const overlay = options.overlays.find((o) => o.key === id);
  return overlay ? overlayGroup(overlay, options, actions) : null;
}

/** The recipe changes that move a layer one place up (toward the top of the map) or down, or take it away.
 * The base stays at the bottom and in the list. */
export function moved(recipe, id, step) {
  const layers = [...recipe.layers];
  const at = layers.indexOf(id);
  const to = at + step;
  if (at <= 0 || to <= 0 || to >= layers.length) return null;
  [layers[at], layers[to]] = [layers[to], layers[at]];
  return { layers };
}
export function removed(recipe, id) {
  if (id === BASES[recipe.base]) return null;
  const changes = { layers: recipe.layers.filter((item) => item !== id), hidden: recipe.hidden.filter((item) => item !== id) };
  if (id.startsWith("file:")) changes.files = recipe.files.filter((f) => `file:${f.id}` !== id);
  // Left out of the legend goes with it: added again, a layer is listed as any new one is.
  if (recipe.legend?.omit.includes(id)) changes["legend.omit"] = recipe.legend.omit.filter((item) => item !== id);
  return changes;
}
export function toggled(recipe, id) {
  return { hidden: recipe.hidden.includes(id) ? recipe.hidden.filter((item) => item !== id) : [...recipe.hidden, id] };
}

// A layer's group with its tools in its heading: shown or hidden, up, down, away.
const UNLISTED = new Set(["relief", "stations"]);       // layers with no row in the legend

// Which layers' settings are unfolded, which layers the list has shown, and the layer whose taking away waits for a
// yes. How the user is working, not part of the map: kept across the rebuilds of the inspector, let go with the map.
const cards = { open: new Set(), seen: new Set(), confirming: null };

/** Another map: its layers start folded, but for the base. */
export function forgetLayerCards() {
  cards.open.clear();
  cards.seen.clear();
  cards.confirming = null;
}

/** Which of `layers` are unfolded once the list shows them: on a map just taken up only the base, its settings
 * the map's own; a layer added later unfolds, for its settings to be set; the others stay as the user left them. */
export function unfolded(layers, base, open, seen) {
  const fresh = seen.size === 0;
  const nowOpen = new Set(open);
  const nowSeen = new Set(seen);
  for (const id of layers) {
    if (nowSeen.has(id)) continue;
    nowSeen.add(id);
    if (!fresh || id === base) nowOpen.add(id);
  }
  return { open: nowOpen, seen: nowSeen };
}

// The heading becomes a button that folds the layer's settings away or out, keeping its name and its hint.
function foldable(id, node) {
  const title = node.querySelector(".group-title");
  const body = node.querySelector(".group-body");
  const fold = el("button", { type: "button", class: "layer-fold" }, [...title.childNodes]);
  const show = (open) => {
    fold.setAttribute("aria-expanded", String(open));
    fold.title = open ? "收合這一層的設定" : "展開這一層的設定";
    body.hidden = !open;
  };
  fold.addEventListener("click", () => {
    const open = !cards.open.has(id);
    if (open) cards.open.add(id); else cards.open.delete(id);
    show(open);
  });
  title.prepend(fold);
  show(cards.open.has(id));
}

// Taking a layer away loses its settings: asked first, in the card, with Undo to fall back on.
function confirmRow(id, name, changes, set, node) {
  const cancel = () => { cards.confirming = null; row.remove(); node.querySelector('[data-tool="remove"]')?.focus(); };
  const yes = el("button", { type: "button", class: "small danger", text: "拿掉", "data-confirm": "remove", onclick: () => {
    cards.confirming = null;
    cards.open.delete(id);
    cards.seen.delete(id);
    set(changes);
  } });
  const row = el("div", { class: "layer-confirm", role: "alertdialog", "aria-label": `拿掉「${name}」？` }, [
    el("p", { text: `要把「${name}」從地圖拿掉嗎？這一層的設定會一起刪掉；拿錯了可以按「還原」。只是暫時不要看，按 ● 隱藏就好。` }),
    el("div", { class: "layer-confirm-actions" }, [el("button", { type: "button", class: "small", text: "取消", "data-confirm": "cancel", onclick: cancel }), yes]),
  ]);
  row.addEventListener("keydown", (event) => { if (event.key === "Escape") { event.stopPropagation(); cancel(); } });
  node.querySelector(".group-title").after(row);
  return yes;
}

function card(id, node, recipe, set) {
  const missing = node.dataset.missing;   // its data set is not here: nothing to show or hide, nothing to list
  const hidden = recipe.hidden.includes(id);
  const base = id === BASES[recipe.base];
  const at = recipe.layers.indexOf(id);
  const name = node.querySelector(".group-title span")?.textContent ?? "";
  const tool = (label, glyph, changes, extra = {}) => el("button", {
    type: "button", class: "layer-tool", title: label, "aria-label": `${label}：${name}`, text: glyph, disabled: !changes,
    onclick: () => changes && set(changes), ...extra,
  });
  const tools = el("span", { class: "layer-tools" }, [
    missing
      ? tool("沒有圖資，不能顯示或隱藏", "○", null, { "data-tool": "eye" })
      : tool(hidden ? "顯示這一層" : "隱藏這一層", hidden ? "○" : "●", toggled(recipe, id), { "aria-pressed": String(!hidden), "data-tool": "eye" }),
    tool("往上移（蓋在上面）", "↑", base ? null : moved(recipe, id, 1), { "data-tool": "up" }),
    tool("往下移", "↓", base ? null : moved(recipe, id, -1), { "data-tool": "down" }),
    ...(base ? [] : [el("button", { type: "button", class: "layer-tool", title: "從地圖拿掉", "aria-label": `從地圖拿掉：${name}`, text: "×",
      "data-tool": "remove", onclick: () => {
        if (cards.confirming === id) return;
        node.querySelector(".layer-confirm")?.remove();
        cards.confirming = id;
        confirmRow(id, name, removed(recipe, id), set, node).focus();
      } })]),
  ]);
  foldable(id, node);                  // the name becomes the fold's button first: the tools sit beside it, not in it
  node.querySelector(".group-title").append(tools);
  // The grip to drag the layer elsewhere in the list (layers-drag.js); the base has none, and stays at the bottom.
  const grip = base
    ? el("span", { class: "layer-grip layer-grip-none", "aria-hidden": "true" })
    : el("span", { class: "layer-grip", title: "拖曳調整順序", "aria-hidden": "true", text: "⋮⋮" });
  if (!base) grip.addEventListener("pointerdown", (event) => pressGrip(event, node, id, recipe, set));
  node.querySelector(".group-title").append(grip);        // last, so `.group-title span` is still the name; shown first (style.css)
  // Drawn, but not listed: a layer the map makes plain enough, or one that would make the legend too long.
  if (!UNLISTED.has(id) && !missing) {
    const listed = !recipe.legend.omit.includes(id);
    node.querySelector(".group-body").append(check("列在圖例上", listed, (on) => set({ "legend.omit": on ? recipe.legend.omit.filter((k) => k !== id) : [...recipe.legend.omit, id] })));
  }
  if (cards.confirming === id) confirmRow(id, name, removed(recipe, id), set, node);
  node.dataset.layer = id;
  node.classList.add("layer-card");
  node.classList.toggle("layer-hidden", hidden && !missing);
  node.classList.toggle("layer-missing", Boolean(missing));
  node.querySelector(".group-hint")?.classList.toggle("missing-tag", Boolean(missing));
  if (at === recipe.layers.length - 1) node.classList.add("layer-top");
  return node;
}

/** The layers tab: the button that opens the library, and the map's layers, top of the map first. `world` is the
 * world map's own group, when the map is of the world. */
export function layersPanel(recipe, options, meta, set, actions, world = null) {
  cancelDrag();                                       // the cards a drag was over are about to be replaced
  const add = el("button", { type: "button", id: "add-layer", class: "primary add-layer", text: "＋ 加入圖層", onclick: () => actions.openLibrary?.() });
  const seenBefore = new Set(cards.seen);
  Object.assign(cards, unfolded(recipe.layers, BASES[recipe.base], cards.open, cards.seen));
  if (!recipe.layers.includes(cards.confirming)) cards.confirming = null;
  const groups = [...recipe.layers].reverse()
    .map((id) => [id, groupOf(id, recipe, options, meta, set, actions, world)])
    .filter(([, node]) => node);
  // A layer without its data shows why, unfolded, the first time it is listed.
  for (const [id, node] of groups) if (node.dataset.missing && !seenBefore.has(id)) cards.open.add(id);
  const listed = groups.map(([id, node]) => card(id, node, recipe, set));
  const note = el("p", { class: "layers-note", text: "上面的圖層蓋在下面的上面。地形暈渲和氣候分布圖永遠鋪在最底下。點圖層名稱可以展開或收合它的設定。" });
  return [add, ...listed, note];
}
