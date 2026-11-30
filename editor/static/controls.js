// Builds the settings rail from the recipe. Every control reads its value from the recipe and
// reports a change as (path, value); it never keeps state of its own.


import { el } from "./elements.js";
import { switchedYears } from "./years.js";
import { pageName, pageChoice } from "./papers.js";
import { group, editorOf, field, check, select, colourField, widthField, text, chips } from "./fields.js";
import { plain } from "./counties-controls.js";
import { layersPanel, packAdded, forgetLayerCards, BASES } from "./layers-controls.js";

export { packAdded, forgetLayerCards };
import { notesPanel } from "./note-controls.js";
import { groupFields, withGroup, WORLD_PRESETS } from "./groups-controls.js";
import { stopsGroup } from "./stops-controls.js";

export const PRESETS = {
  "北部": ["臺北市", "新北市", "基隆市", "桃園市", "新竹市", "新竹縣", "宜蘭縣"],
  "中部": ["苗栗縣", "臺中市", "彰化縣", "南投縣", "雲林縣"],
  "南部": ["嘉義市", "嘉義縣", "臺南市", "高雄市", "屏東縣"],
  "東部": ["花蓮縣", "臺東縣"],
  "離島": ["澎湖縣", "金門縣", "連江縣"],
};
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
  ["graticule", "經緯線"], ["locator", "定位圖"]];       // the sources are always printed: the data's licence asks it of every map made from it
// What the map view leaves out (geomaps/layout.py compose_canvas): these belong to the sheet. A world map draws its own
// graticule on both. On the map view they say so (style.css), so a switch that changes nothing in sight is not a puzzle.
const SHEET_ONLY = new Set(["title", "subtitle", "legend", "northArrow", "scaleBar", "graticule", "locator"]);
const sheetOnly = (key, recipe) => SHEET_ONLY.has(key) && !(key === "graticule" && recipe.base === "world");
// Fills the Display menu. Built once and then only re-marked, so the switch in use keeps the focus.
// The preview as colour-blind eyes see it: on screen only, not part of the map or of what is exported.
const VISION_CHOICES = [["", "一般"], ["protan", "紅色盲（第一型）"], ["deutan", "綠色盲（第二型）"], ["tritan", "藍色盲（第三型）"]];
function visionChoice() {
  const choice = select(VISION_CHOICES, "", (v) => { document.getElementById("preview").dataset.vision = v; });
  choice.id = "vision";
  return el("label", { class: "menu-field" }, [el("span", { text: "模擬色盲看到的樣子（只在畫面上）" }), choice]);
}
// How the map writes years: the sources under it (geomaps/years.py), and the years in its title and subtitle,
// rewritten when switched (years.js). The menu is built once: it switches the recipe it last showed.
const YEAR_CHOICES = [["western", "西元"], ["minguo", "民國"]];
let shownRecipe = null;
function yearsChoice(set) {
  const choice = select(YEAR_CHOICES, "western", (v) => set(switchedYears(shownRecipe, v)));
  choice.id = "years-choice";
  return el("label", { class: "menu-field", "data-sheet-only": "true" }, [
    el("span", {}, ["年份寫法（資料來源、標題）", el("small", { class: "sheet-only-tag", text: "排版出圖才有" })]), choice]);
}
export function buildDisplay(holder, recipe, set) {
  shownRecipe = recipe;
  if (!holder.childElementCount) {
    const row = (key, label, onChange) => {
      const box = check(label, false, onChange);
      box.dataset.target = key;
      box.querySelector("span").append(el("small", { class: "sheet-only-tag", text: "排版出圖才有" }));
      return box;
    };
    holder.replaceChildren(
      el("p", { class: "menu-title", text: "圖上要顯示" }),
      el("p", { class: "menu-note sheet-only-note", text: "地圖畫面只畫地圖；標著「排版出圖才有」的，按「排版出圖」才看得到。" }),
      ...SHOWN.map(([key, label]) => row(key, label, (on) => set({ [`show.${key}`]: on }))),
      el("hr", { class: "menu-rule" }),
      row("grey", "黑白（影印用）", (on) => set({ colour: on ? "grey" : "colour" })),
      yearsChoice(set),
      el("hr", { class: "menu-rule" }),
      visionChoice());
  }
  for (const box of holder.querySelectorAll("[data-target]")) {
    const key = box.dataset.target;
    box.querySelector("input").checked = key === "grey" ? recipe.colour === "grey" : Boolean(recipe.show[key]);
    box.hidden = key === "locator" && recipe.base === "world";         // a locator map is of Taiwan
    box.dataset.sheetOnly = String(sheetOnly(key, recipe));
  }
  holder.querySelector("#years-choice").value = recipe.years ?? "western";
}
function areaGroup(recipe, options, set) {
  const all = options.taiwanCounties.map((c) => c.name);
  const drawn = recipe.area.counties;
  const pick = (names) => set({ "area.counties": names.length ? all.filter((n) => names.includes(n)) : all,
    "counties.highlight": recipe.counties.highlight.filter((n) => !names.length || names.includes(n)), view: null, canvas: null });
  const quick = [el("button", { type: "button", class: "chip chip-quiet", text: "全部", onclick: () => pick(all) }),
    ...Object.entries(PRESETS).map(([name, list]) =>
      el("button", { type: "button", class: "chip chip-quiet", text: name, onclick: () => pick(list) }))];
  return group("縣市與區域", `${drawn.length} 個縣市`, [
    el("div", { class: "field" }, [el("span", { class: "field-label", text: "快速選取" }), el("div", { class: "chips" }, quick)]),
    el("div", { class: "field" }, [el("span", { class: "field-label", text: "要畫的縣市（點一下切換）" }),
      el("div", { class: "chips" }, chips(all, drawn, (names) => names.length && pick(names)))]),
    el("div", { class: "field" }, [el("span", { class: "field-label", text: "主圖顯示的區域" }),
      el("div", { class: "checks" }, options.regions.map((region) => check(region, recipe.area.regions.includes(region),
        (on) => set({ "area.regions": on ? [...recipe.area.regions, region] : recipe.area.regions.filter((r) => r !== region), view: null, canvas: null }))))]),
    editorOf("insets", el("div", { class: "field" }, [el("span", { class: "field-label", text: "另外用附圖顯示" }),
      el("div", { class: "checks" }, options.insets.map((region) => check(region, recipe.area.insets.includes(region),
        (on) => set({ "area.insets": on ? [...recipe.area.insets, region] : recipe.area.insets.filter((r) => r !== region), view: null, canvas: null }))))])),
  ]);
}
// A map of another base starts from that base's own layer alone; the user's own layers, which have their places
// in longitude and latitude, come along. The recipe at hand is read through `current`, set by buildControls.
let current = null;
const layersFor = (base) => {
  const own = (current?.layers ?? []).filter((item) => item.startsWith("file:"));
  return { layers: [BASES[base], ...own], hidden: [] };
};
// What changes with the kind of map: a world map lies on its side and has no single scale or north. The stops of
// focus mode's tour go: a place on one is nowhere on the other, and out of its bounds.
export function baseChanges(base, options) {
  const d = options.default;
  return base === "world"
    ? { base, view: null, canvas: null, stops: [], "page.orientation": "landscape", "show.northArrow": false, "show.scaleBar": false, title: "世界各國", subtitle: "", ...layersFor(base) }
    : { base, view: null, canvas: null, stops: [], "page.orientation": "portrait", "show.northArrow": true, "show.scaleBar": true, title: d.title, subtitle: d.subtitle, ...layersFor(base) };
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
  const pick = (names) => set({ "world.continents": names.length ? all.filter((n) => names.includes(n)) : all, view: null, canvas: null });
  const whole = layer.continents.length >= all.length - 1;
  const body = [
    el("div", { class: "field" }, [el("span", { class: "field-label", text: "要畫的洲（點一下切換）" }),
      el("div", { class: "chips" }, [el("button", { type: "button", class: "chip chip-quiet", text: "全世界", onclick: () => pick(all) }),
        ...chips(all, whole ? [] : layer.continents, pick)])]),
    field("投影", select(Object.entries(options.projections), layer.projection, (v) => set({ "world.projection": v, view: null, canvas: null }))),
  ];
  if (whole) body.push(field("世界地圖的中心", select(Object.entries(options.centres), layer.centre, (v) => set({ "world.centre": v, view: null, canvas: null }))));
  return group("世界", whole ? "全世界" : layer.continents.join("、"), body);
}
function worldLayerGroup(recipe, options, set) {
  const layer = recipe.world;
  const inView = options.countries.filter((c) => layer.continents.includes(c.continent));
  const byName = new Map(inView.map((c) => [c.zh, c.iso]));
  const marked = inView.filter((c) => layer.highlight.includes(c.iso)).map((c) => c.zh);
  const fill = (v) => set(v === "groups" && !layer.groups.length ? { "world.fill": v, "world.groups": withGroup([]) } : { "world.fill": v });
  return group("國家", { continent: "依洲別上色", groups: `分組上色．${layer.groups.length} 組`, plain: "單一底色", none: "空白地圖" }[layer.fill], [
    editorOf("legend", field("底色", select([["continent", "依洲別上色"], ["groups", "自己分組上色"], ["plain", "單一底色"], ["none", "空白地圖"]], layer.fill, fill))),
    ...(layer.fill === "groups" ? groupFields(layer.groups, inView.filter((c) => c.zh).map((c) => [c.iso, c.zh]), "world.groups", WORLD_PRESETS, set) : []),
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
    el("p", { class: "group-note", text: "和圖例、附圖、定位圖重疊時，會自動移到旁邊或換到有空位的角落。" }),
    ...furnitureNotes(recipe, "scaleBar", "比例尺"),
  ]));
}
// A small map of all Taiwan in a corner of the sheet, a box round what this map shows (geomaps/layout.py _locator).
const LOCATOR_SIZES = [["small", "小"], ["medium", "中"], ["large", "大"]];
function locatorGroup(recipe, set) {
  const locator = recipe.locator;
  const corner = Object.fromEntries(LEGEND_POSITIONS)[locator.position];
  return editorOf("locator", group("定位圖", recipe.show.locator ? `${corner}．${Object.fromEntries(LOCATOR_SIZES)[locator.size]}` : "不顯示", [
    check("在角落畫一張全臺小圖", recipe.show.locator, (on) => set({ "show.locator": on })),
    field("位置", select(LEGEND_POSITIONS, locator.position, (v) => set({ "locator.position": v }))),
    field("大小", select(LOCATOR_SIZES, locator.size, (v) => set({ "locator.size": v }))),
    el("p", { class: "group-note", text: "小圖上的框是這張地圖畫到的範圍，放大到局部時讀者一看就知道在哪裡。只畫在紙張上：在地圖畫面看不到，按「排版出圖」才看得到。" }),
  ]));
}
function legendGroup(recipe, set) {
  const place = Object.fromEntries(LEGEND_POSITIONS)[recipe.legend.position];
  return group("圖例", recipe.show.legend ? `${place}．${Object.fromEntries(LEGEND_LAYOUTS)[recipe.legend.layout]}` : "不顯示", [
    field("位置", select(LEGEND_POSITIONS, recipe.legend.position, (v) => set({ "legend.position": v }))),
    field("排法", select(LEGEND_LAYOUTS, recipe.legend.layout, (v) => set({ "legend.layout": v }))),
    ...(recipe.legend.layout === "vertical"
      ? [field("分成幾欄", select([1, 2, 3, 4].map((n) => [String(n), `${n} 欄`]), recipe.legend.columns, (v) => set({ "legend.columns": Number(v) })))] : []),
    field("圖例下方的說明（選填）", text(recipe.legend.note, (v) => set({ "legend.note": v }), { maxlength: 80, placeholder: "例如：人口以 115 年 10 月戶籍登記為準" })),
    el("p", { class: "group-note", text: "圖例擋到地圖時換個角落；指北針與比例尺會自動讓開。哪些圖層列在圖例上，在「圖層」分頁每一層裡勾選。" }),
  ]);
}
function pageGroup(recipe, options, set) {
  const page = recipe.page;
  const sizes = [...Object.keys(options.pages).map((key) => [key, pageName(key)]), ["custom", "自訂"]];
  const side = (key) => {
    const input = el("input", { type: "number", min: 50, max: 1200, step: 1, onchange: () => set({ [`page.${key}`]: Number(input.value), view: null }) });
    input.value = page[key];
    return input;
  };
  const body = [field("紙張", select(sizes, page.size, (v) => set({ ...pageChoice(v), view: null })))];
  if (page.size === "custom") {
    body.push(el("div", { class: "field" }, [el("span", { class: "field-label", text: "寬 × 高（公釐）" }),
      el("div", { class: "field-row" }, [side("width"), el("span", { text: "×" }), side("height")])]));
  } else {
    body.push(field("方向", select([["portrait", "直式"], ["landscape", "橫式"]], page.orientation, (v) => set({ "page.orientation": v, view: null }))));
  }
  return group("紙張", `${page.width} × ${page.height} 公釐`, body);
}
// Rebuilds the inspector, keeping which tab is showing. `set` takes {path: value, ...}.
// `actions` is what the inspector asks of the page beyond changing the recipe: {importData(), addNote(kind), centreNote(index), noteShown(index), refresh(), screen() (the meta of the drawing on screen now)}.
export function buildControls(form, recipe, options, meta, set, actions) {
  // The rebuild replaces every control, so the one in use is found again by its place in the inspector.
  const focusable = "input, select, textarea, button";
  const held = [...form.querySelectorAll(focusable)].indexOf(document.activeElement);
  const heldTag = document.activeElement?.tagName;
  const world = recipe.base === "world";
  current = recipe;
  const panels = {
    area: [baseGroup(recipe, options, set), world ? worldAreaGroup(recipe, options, set) : areaGroup(recipe, options, set), stopsGroup(recipe, actions.screen, set)],
    layers: layersPanel(recipe, options, meta, set, actions, world ? worldLayerGroup(recipe, options, set) : null),
    text: [styleGroup(recipe, options, set), legendGroup(recipe, set), northArrowGroup(recipe, set), scaleBarGroup(recipe, set),
      ...(world ? [] : [locatorGroup(recipe, set)])],
    notes: notesPanel(recipe, meta, set, actions),
    page: [pageGroup(recipe, options, set)],
  };
  form.replaceChildren(...TABS.map(([key, label]) =>
    el("div", { class: "tab-panel", "data-tab": key }, [el("h2", { class: "panel-title", text: label }), ...panels[key]])));
  showTab(form, shownTab);
  const again = held >= 0 ? form.querySelectorAll(focusable)[held] : null;
  if (again && again.tagName === heldTag) again.focus({ preventScroll: true });
}
