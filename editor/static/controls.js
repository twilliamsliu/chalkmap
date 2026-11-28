// Builds the settings rail from the recipe. Every control reads its value from the recipe and
// reports a change as (path, value); it never keeps state of its own.


import { el } from "./elements.js";
import { group, editorOf, field, check, select, colourField, widthField, text, chips } from "./fields.js";
import { plain, countiesGroup } from "./counties-controls.js";
import { notesPanel } from "./note-controls.js";

export const PRESETS = {
  "北部": ["臺北市", "新北市", "基隆市", "桃園市", "新竹市", "新竹縣", "宜蘭縣"],
  "中部": ["苗栗縣", "臺中市", "彰化縣", "南投縣", "雲林縣"],
  "南部": ["嘉義市", "嘉義縣", "臺南市", "高雄市", "屏東縣"],
  "東部": ["花蓮縣", "臺東縣"],
  "離島": ["澎湖縣", "金門縣", "連江縣"],
};
const NAME_SEPARATORS = /[、,，\s]+/;
// The inspector's tabs, and the one showing. Which tab is open is how the user is working, not part of the map.
const TABS = [["area", "範圍"], ["layers", "圖層"], ["text", "文字"], ["notes", "標註"], ["page", "紙張"]];
let shownTab = "layers";
export const currentTab = () => shownTab;
// Brings one tab of the inspector forward. The tabs' buttons are the rail beside the form; the page marks them.
export function showTab(form, key) {
  if (!TABS.some(([name]) => name === key)) return;
  shownTab = key;
  for (const panel of form.querySelectorAll(".tab-panel")) panel.hidden = panel.dataset.tab !== key;
}
// What is drawn on the sheet around the map, whatever the map is of: switches for each, and for black and white.
const SHOWN = [["title", "標題"], ["subtitle", "副標題"], ["legend", "圖例"], ["northArrow", "指北針"], ["scaleBar", "比例尺"],
  ["graticule", "經緯線"]];       // the sources are always printed: the data's licence asks it of every map made from it
// Fills the Display menu. Built once and then only re-marked, so the switch in use keeps the focus.
export function buildDisplay(holder, recipe, set) {
  if (!holder.childElementCount) {
    const row = (key, label, onChange) => {
      const box = check(label, false, onChange);
      box.dataset.target = key;
      return box;
    };
    holder.replaceChildren(
      el("p", { class: "menu-title", text: "圖上要顯示" }),
      ...SHOWN.map(([key, label]) => row(key, label, (on) => set({ [`show.${key}`]: on }))),
      el("hr", { class: "menu-rule" }),
      row("grey", "黑白（影印用）", (on) => set({ colour: on ? "grey" : "colour" })));
  }
  for (const box of holder.querySelectorAll("[data-target]")) {
    const key = box.dataset.target;
    box.querySelector("input").checked = key === "grey" ? recipe.colour === "grey" : Boolean(recipe.show[key]);
  }
}
function areaGroup(recipe, options, set) {
  const all = options.taiwanCounties.map((c) => c.name);
  const drawn = recipe.area.counties;
  const pick = (names) => set({ "area.counties": names.length ? all.filter((n) => names.includes(n)) : all,
    "counties.highlight": recipe.counties.highlight.filter((n) => !names.length || names.includes(n)), view: null });
  const quick = [el("button", { type: "button", class: "chip chip-quiet", text: "全部", onclick: () => pick(all) }),
    ...Object.entries(PRESETS).map(([name, list]) =>
      el("button", { type: "button", class: "chip chip-quiet", text: name, onclick: () => pick(list) }))];
  return group("縣市與區域", `${drawn.length} 個縣市`, [
    el("div", { class: "field" }, [el("span", { class: "field-label", text: "快速選取" }), el("div", { class: "chips" }, quick)]),
    el("div", { class: "field" }, [el("span", { class: "field-label", text: "要畫的縣市（點一下切換）" }),
      el("div", { class: "chips" }, chips(all, drawn, (names) => names.length && pick(names)))]),
    el("div", { class: "field" }, [el("span", { class: "field-label", text: "主圖顯示的區域" }),
      el("div", { class: "checks" }, options.regions.map((region) => check(region, recipe.area.regions.includes(region),
        (on) => set({ "area.regions": on ? [...recipe.area.regions, region] : recipe.area.regions.filter((r) => r !== region), view: null }))))]),
    editorOf("insets", el("div", { class: "field" }, [el("span", { class: "field-label", text: "另外用插圖框顯示" }),
      el("div", { class: "checks" }, options.insets.map((region) => check(region, recipe.area.insets.includes(region),
        (on) => set({ "area.insets": on ? [...recipe.area.insets, region] : recipe.area.insets.filter((r) => r !== region), view: null }))))])),
  ]);
}
// Whether a data set the teacher adds (geomaps/packs.py) is there. Options from before there were any say nothing: then it is.
export const packAdded = (options, id) => options.packs?.find((pack) => pack.id === id)?.available ?? true;
// A layer whose data set is not added: why it is not drawn, and the way to add it. A recipe that asks for it keeps asking.
function notAdded(layer, what, packName, onAdd, turnOff) {
  return [
    // A map that asks for the layer may be told to stop asking; one that does not cannot ask without the data.
    ...(layer.show ? [check(`顯示${what}`, true, (v) => { if (!v) turnOff(); })] : []),
    el("p", { class: "group-note", text: layer.show
      ? `這張圖要畫${what}，但還沒加裝${packName}的圖資，所以暫時不會畫出來。加裝之後就會出現。`
      : `要畫${what}，先加裝${packName}的圖資（自己從機關網站下載，程式會說明去哪裡下載）。` }),
    el("button", { type: "button", class: "plain-button group-action", text: "圖資管理⋯", onclick: onAdd }),
  ];
}
function contoursGroup(recipe, options, meta, set, actions) {
  const layer = recipe.contours;
  if (!packAdded(options, "elevation")) return group("等高線", "未加裝圖資", notAdded(layer, "等高線", "地形", () => actions.openPacks?.(["elevation"]), () => set({ "contours.show": false })));
  const intervals = [["0", "自動"], ...options.intervals.map((i) => [String(i), `${i} 公尺`])];
  const body = [check("顯示等高線", layer.show, (v) => set({ "contours.show": v }))];
  if (layer.show) {
    body.push(field("等高距", select(intervals, layer.interval, (v) => set({ "contours.interval": Number(v) }))));
    body.push(check("標示高度", layer.labels, (v) => set({ "contours.labels": v })));
  }
  body.push(check("地形陰影（光從西北照來，印出來有立體感）", recipe.relief.show, (v) => set({ "relief.show": v })));
  const shown = [layer.show && (meta.contourInterval ? `每 ${meta.contourInterval} 公尺` : "開"), recipe.relief.show && "陰影"].filter(Boolean);
  const hint = shown.length ? shown.join("、") : "關";
  return group("等高線", hint, body);
}
// A climate map over the land: annual rainfall or mean temperature. It takes the place of the counties' colours.
function climateGroup(recipe, options, set) {
  const layer = recipe.climate;
  const body = [check("顯示氣候分布圖", layer.show, (v) => set({ "climate.show": v }))];
  if (layer.show) {
    body.push(field("畫什麼", select(Object.entries(options.climate).map(([key, c]) => [key, c.name]), layer.element, (v) => set({ "climate.element": v }))));
    body.push(el("p", { class: "group-note", text: "1991–2020 年的平均，5 公里網格；畫氣候圖時，縣市不再依數值上色。金門、連江沒有氣溫資料。" }));
  }
  return group("氣候", layer.show ? options.climate[layer.element].name : "關", body);
}

// Climate charts beside the weather stations: which stations, chosen as chips.
function stationsGroup(recipe, options, set) {
  const layer = recipe.stations;
  const body = [check("顯示測站氣候圖", layer.show, (v) => set({ "stations.show": v }))];
  if (layer.show) {
    body.push(el("div", { class: "field" }, [el("span", { class: "field-label", text: "畫哪些測站" }),
      el("div", { class: "chips chips-scroll" }, chips(options.stations, layer.names, (names) => set({ "stations.names": names })))]));
    body.push(el("p", { class: "group-note", text: "中央氣象署有人站 1991–2020 年的月平均：長條是雨量、折線是氣溫，每張圖的刻度都一樣，可以互相比較。" }));
  }
  return group("測站氣候圖", layer.show ? `${layer.names.length} 站` : "關", body);
}

// The layers drawn over the map (roads, railways, ...), a group of switches for each heading they are listed under.
function overlayGroups(recipe, options, set) {
  const headings = [...new Set(options.overlays.map((overlay) => overlay.group))];
  return headings.map((heading) => {
    const mine = options.overlays.filter((overlay) => overlay.group === heading);
    const shown = mine.filter((overlay) => recipe.overlays.includes(overlay.key));
    const toggle = (key, on) => set({ overlays: options.overlays.map((o) => o.key).filter((k) => (k === key ? on : recipe.overlays.includes(k))) });
    const body = mine.map((overlay) => check(overlay.label, recipe.overlays.includes(overlay.key), (v) => toggle(overlay.key, v)));
    return group(heading, shown.length ? `${shown.length} 項` : "不顯示", body);
  });
}

function riversGroup(recipe, options, meta, set, actions) {
  const layer = recipe.rivers;
  if (!packAdded(options, "rivers")) return group("河川", "未加裝圖資", notAdded(layer, "河川", "河川", () => actions.openPacks?.(["rivers"]), () => set({ "rivers.show": false })));
  const body = [check("顯示河川", layer.show, (v) => set({ "rivers.show": v }))];
  if (layer.show) {
    body.push(check("顯示支流", layer.tributaries, (v) => set({ "rivers.tributaries": v })));
    const names = el("textarea", { rows: 2, onchange: () => set({ "rivers.names": names.value.split(NAME_SEPARATORS).filter(Boolean) }) });
    names.value = layer.names.join("、");
    body.push(field("要標名稱的河川（用頓號分開，留空就不標）", names));
    if (meta.riverNames?.length) {
      body.push(el("div", { class: "field" }, [el("span", { class: "field-label", text: `這個範圍裡的河川（${meta.riverNames.length} 條，點一下切換）` }),
        el("div", { class: "chips chips-scroll" }, chips(meta.riverNames, layer.names, (list) => set({ "rivers.names": list })))]));
    }
  }
  return group("河川", layer.show ? "開" : "關", body);
}
// What changes with the kind of map: a world map lies on its side and has no single scale or north.
export function baseChanges(base, options) {
  const d = options.default;
  return base === "world"
    ? { base, view: null, "page.orientation": "landscape", "show.northArrow": false, "show.scaleBar": false, title: "世界各國", subtitle: "" }
    : { base, view: null, "page.orientation": "portrait", "show.northArrow": true, "show.scaleBar": true, title: d.title, subtitle: d.subtitle };
}
function baseGroup(recipe, options, set) {
  const bases = [["taiwan", "臺灣"], ...(options.worldAvailable ? [["world", "世界"]] : [])];
  return group("地圖", recipe.base === "world" ? "世界" : "臺灣", [
    field("地圖的範圍", select(bases, recipe.base, (v) => set(baseChanges(v, options)))),
  ]);
}
function worldAreaGroup(recipe, options, set) {
  const layer = recipe.world;
  const all = options.continents;
  const pick = (names) => set({ "world.continents": names.length ? all.filter((n) => names.includes(n)) : all, view: null });
  const whole = layer.continents.length >= all.length - 1;
  const body = [
    el("div", { class: "field" }, [el("span", { class: "field-label", text: "要畫的洲（點一下切換）" }),
      el("div", { class: "chips" }, [el("button", { type: "button", class: "chip chip-quiet", text: "全世界", onclick: () => pick(all) }),
        ...chips(all, whole ? [] : layer.continents, pick)])]),
    field("投影", select(Object.entries(options.projections), layer.projection, (v) => set({ "world.projection": v, view: null }))),
  ];
  if (whole) body.push(field("世界地圖的中心", select(Object.entries(options.centres), layer.centre, (v) => set({ "world.centre": v, view: null }))));
  return group("世界", whole ? "全世界" : layer.continents.join("、"), body);
}
function worldLayerGroup(recipe, options, set) {
  const layer = recipe.world;
  const inView = options.countries.filter((c) => layer.continents.includes(c.continent));
  const byName = new Map(inView.map((c) => [c.zh, c.iso]));
  const marked = inView.filter((c) => layer.highlight.includes(c.iso)).map((c) => c.zh);
  return group("國家", { continent: "依洲別上色", plain: "單一底色", none: "空白填充圖" }[layer.fill], [
    editorOf("legend", field("底色", select([["continent", "依洲別上色"], ["plain", "單一底色"], ["none", "空白（填充圖）"]], layer.fill, (v) => set({ "world.fill": v })))),
    field("國名", select([["zh", "中文"], ["en", "英文"], ["none", "不顯示"]], layer.labels, (v) => set({ "world.labels": v }))),
    check("顯示國界", layer.borders, (v) => set({ "world.borders": v })),
    ...(layer.borders ? [widthField("國界粗細", layer.borderWidth, WORLD_WIDTHS, (v) => set({ "world.borderWidth": v }))] : []),
    el("div", { class: "field" }, [el("span", { class: "field-label", text: `塗深的國家（考題用，${inView.length} 個可選）` }),
      el("div", { class: "chips chips-scroll" }, chips(inView.map((c) => c.zh).filter(Boolean), marked,
        (names) => set({ "world.highlight": names.map((n) => byName.get(n)) }), "chip-mark"))]),
  ]);
}
function styleGroup(recipe, options, set) {
  return group("文字與樣式", recipe.colour === "grey" ? "黑白" : "彩色", [
    field("色彩", select([["colour", "彩色"], ["grey", "黑白（影印用）"]], recipe.colour, (v) => set({ colour: v }))),
    field("字型", select(Object.entries(options.fonts), recipe.font, (v) => set({ font: v }))),
    editorOf("title", field("標題", text(recipe.title, (v) => set({ title: v })))),
    editorOf("subtitle", field("副標題", text(recipe.subtitle, (v) => set({ subtitle: v })))),
    el("p", { class: "group-note", text: "標題、圖例、指北針等要不要顯示，在工具列的「顯示」。點圖上的標題、副標題也可以直接改。" }),
  ]);
}
const WORLD_WIDTHS = [[0.2, "細"], [0.4, "標準"], [0.8, "粗"], [1.2, "特粗"]];
const SIZES = [["small", "小"], ["medium", "中"], ["large", "大"]];
const ARROW_STYLES = [["classic", "經典"], ["compass", "羅盤"], ["triangle", "三角"], ["star", "星形"]];
const BAR_STYLES = [["alternating", "黑白交替"], ["stepped", "階梯"], ["line", "單線"]];
const BAR_UNITS = [["auto", "自動"], ["kilometers", "公里"], ["meters", "公尺"], ["miles", "英里"]];
const BAR_DIVISIONS = [["0", "自動"], ["2", "2 段"], ["3", "3 段"], ["4", "4 段"], ["5", "5 段"]];
const USUAL_COLOUR = "#222222";
const LEGEND_POSITIONS = [["bottom-left", "左下"], ["bottom-right", "右下"], ["top-left", "左上"], ["top-right", "右上"]];
const LEGEND_LAYOUTS = [["vertical", "直排"], ["horizontal", "橫排"]];
// What a group about something on the sheet says when that thing is switched off, or the map is black and white.
function furnitureNotes(recipe, key, name) {
  const notes = [];
  if (!recipe.show[key]) notes.push(`目前沒有顯示${name}。要顯示，到工具列的「顯示」打開。`);
  if (recipe.colour === "grey") notes.push("黑白模式下一律用黑色，換回彩色後才會用這裡選的顏色。");
  return notes.map((note) => el("p", { class: "group-note", text: note }));
}
function northArrowGroup(recipe, set) {
  const arrow = recipe.northArrow;
  const corner = Object.fromEntries(LEGEND_POSITIONS)[arrow.position];
  return editorOf("northArrow", group("指北針", recipe.show.northArrow ? `${corner}．${Object.fromEntries(ARROW_STYLES)[arrow.style]}` : "不顯示", [
    field("位置", select(LEGEND_POSITIONS, arrow.position, (v) => set({ "northArrow.position": v }))),
    field("樣式", select(ARROW_STYLES, arrow.style, (v) => set({ "northArrow.style": v }))),
    field("大小", select(SIZES, arrow.size, (v) => set({ "northArrow.size": v }))),
    colourField("顏色", arrow.colour, USUAL_COLOUR, (v) => set({ "northArrow.colour": v })),
    ...furnitureNotes(recipe, "northArrow", "指北針"),
  ]));
}
function scaleBarGroup(recipe, set) {
  const bar = recipe.scaleBar;
  const corner = Object.fromEntries(LEGEND_POSITIONS)[bar.position];
  return editorOf("scaleBar", group("比例尺", recipe.show.scaleBar ? `${corner}．${Object.fromEntries(BAR_STYLES)[bar.style]}` : "不顯示", [
    field("位置", select(LEGEND_POSITIONS, bar.position, (v) => set({ "scaleBar.position": v }))),
    field("樣式", select(BAR_STYLES, bar.style, (v) => set({ "scaleBar.style": v }))),
    field("長度", select(SIZES, bar.size, (v) => set({ "scaleBar.size": v }))),
    field("單位", select(BAR_UNITS, bar.units, (v) => set({ "scaleBar.units": v }))),
    field("分段", select(BAR_DIVISIONS, bar.divisions, (v) => set({ "scaleBar.divisions": Number(v) }))),
    colourField("顏色", bar.colour, USUAL_COLOUR, (v) => set({ "scaleBar.colour": v })),
    el("p", { class: "group-note", text: "位置和圖例、插圖框撞在一起時，會自動排到旁邊或換到有空位的角落。" }),
    ...furnitureNotes(recipe, "scaleBar", "比例尺"),
  ]));
}
function legendGroup(recipe, set) {
  const place = Object.fromEntries(LEGEND_POSITIONS)[recipe.legend.position];
  return group("圖例", recipe.show.legend ? `${place}．${Object.fromEntries(LEGEND_LAYOUTS)[recipe.legend.layout]}` : "不顯示", [
    field("位置", select(LEGEND_POSITIONS, recipe.legend.position, (v) => set({ "legend.position": v }))),
    field("排法", select(LEGEND_LAYOUTS, recipe.legend.layout, (v) => set({ "legend.layout": v }))),
    el("p", { class: "group-note", text: "圖例擋到地圖時換個角落；指北針與比例尺會自動讓開。" }),
  ]);
}
function pageGroup(recipe, options, set) {
  const page = recipe.page;
  const sizes = [...Object.keys(options.pages).map((key) => [key, key.toUpperCase()]), ["custom", "自訂"]];
  const side = (key) => {
    const input = el("input", { type: "number", min: 50, max: 1200, step: 1, onchange: () => set({ [`page.${key}`]: Number(input.value), view: null }) });
    input.value = page[key];
    return input;
  };
  const body = [field("紙張", select(sizes, page.size, (v) => set({ "page.size": v, view: null })))];
  if (page.size === "custom") {
    body.push(el("div", { class: "field" }, [el("span", { class: "field-label", text: "寬 × 高（公釐）" }),
      el("div", { class: "field-row" }, [side("width"), el("span", { text: "×" }), side("height")])]));
  } else {
    body.push(field("方向", select([["portrait", "直式"], ["landscape", "橫式"]], page.orientation, (v) => set({ "page.orientation": v, view: null }))));
  }
  return group("紙張", `${page.width} × ${page.height} 公釐`, body);
}
// Rebuilds the inspector, keeping which tab is showing. `set` takes {path: value, ...}.
// `actions` is what the inspector asks of the page beyond changing the recipe: {importData(), addNote(kind), centreNote(index), noteShown(index), refresh()}.
export function buildControls(form, recipe, options, meta, set, actions) {
  // The rebuild replaces every control, so the one in use is found again by its place in the inspector.
  const focusable = "input, select, textarea, button";
  const held = [...form.querySelectorAll(focusable)].indexOf(document.activeElement);
  const heldTag = document.activeElement?.tagName;
  const world = recipe.base === "world";
  const panels = {
    area: [baseGroup(recipe, options, set), world ? worldAreaGroup(recipe, options, set) : areaGroup(recipe, options, set)],
    layers: world ? [worldLayerGroup(recipe, options, set)]
      : [countiesGroup(recipe, options, meta, set, actions), contoursGroup(recipe, options, meta, set, actions), riversGroup(recipe, options, meta, set, actions),
        climateGroup(recipe, options, set), stationsGroup(recipe, options, set), ...overlayGroups(recipe, options, set)],
    text: [styleGroup(recipe, options, set), legendGroup(recipe, set), northArrowGroup(recipe, set), scaleBarGroup(recipe, set)],
    notes: notesPanel(recipe, meta, set, actions),
    page: [pageGroup(recipe, options, set)],
  };
  form.replaceChildren(...TABS.map(([key, label]) =>
    el("div", { class: "tab-panel", "data-tab": key }, [el("h2", { class: "panel-title", text: label }), ...panels[key]])));
  showTab(form, shownTab);
  const again = held >= 0 ? form.querySelectorAll(focusable)[held] : null;
  if (again && again.tagName === heldTag) again.focus({ preventScroll: true });
}
