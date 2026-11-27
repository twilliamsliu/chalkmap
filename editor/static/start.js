// Setting a map up from scratch (the last card of the gallery): a few coarse choices, then one button to
// draw. Nothing is drawn until then, so the first picture already looks like what the user had in mind.
import { el } from "./elements.js";
import { chips, check, select, field } from "./fields.js";
import { PRESETS, baseChanges, packAdded } from "./controls.js";
import { figureChanges } from "./counties-controls.js";

const CONTENTS = [["density", "人口密度"], ["plain", "只要底圖"], ["none", "空白填充圖"]];

function choice(label, note, pressed, onClick) {
  return el("button", { type: "button", class: "choice", "aria-pressed": String(pressed), onclick: onClick },
    [el("span", { class: "choice-label", text: label }), el("span", { class: "choice-note", text: note })]);
}

function step(number, title, children) {
  return el("section", { class: "start-step" }, [
    el("h3", { class: "start-step-title" }, [el("span", { class: "start-step-number", text: number }), el("span", { text: title })]),
    ...children,
  ]);
}

// A layer to tick, or, when its data set is not added, a switch that cannot be turned on and says why.
function layerCheck(label, packName, pack, checked, options, onChange) {
  const box = check(label, checked && packAdded(options, pack), onChange);
  if (packAdded(options, pack)) return box;
  box.querySelector("input").disabled = true;
  box.title = `要先在「圖資管理」加裝${packName}的圖資`;
  box.append(el("span", { class: "check-note", text: `（要先加裝${packName}圖資）` }));
  return box;
}

function taiwanSteps(recipe, options, set) {
  const all = options.taiwanCounties.map((c) => c.name);
  const drawn = recipe.area.counties;
  const pick = (names) => set({ "area.counties": names.length ? all.filter((n) => names.includes(n)) : all, "counties.highlight": [] });
  const isPreset = (list) => list.length === drawn.length && list.every((n) => drawn.includes(n));
  const presets = [["全臺灣", all], ...Object.entries(PRESETS)].map(([name, list]) =>
    el("button", { type: "button", class: "chip", text: name, "aria-pressed": String(isPreset(list)), onclick: () => pick(list) }));
  return [
    step("2", "哪些縣市", [el("div", { class: "chips" }, presets),
      el("p", { class: "start-note", text: `目前選了 ${drawn.length} 個縣市；出圖後可以再一個一個調整。` })]),
    step("3", "圖上要有什麼", [
      field("畫到哪一層", select(Object.entries(options.levels), recipe.counties.level,
        (v) => set(figureChanges(recipe, options, v, recipe.data.source)))),
      field("底色", select(CONTENTS, recipe.counties.fill, (v) => set({ "counties.fill": v }))),
      el("div", { class: "checks" }, [
        layerCheck("等高線", "地形", "elevation", recipe.contours.show, options, (v) => set({ "contours.show": v })),
        layerCheck("河川", "河川", "rivers", recipe.rivers.show, options, (v) => set({ "rivers.show": v })),
        check(`${options.levels[recipe.counties.level]}名稱`, recipe.counties.labels !== "none", (v) => set({ "counties.labels": v ? "name" : "none" })),
      ]),
    ]),
  ];
}

function worldSteps(recipe, options, set) {
  const all = options.continents;
  const layer = recipe.world;
  const whole = layer.continents.length >= all.length - 1;
  const pick = (names) => set({ "world.continents": names.length ? all.filter((n) => names.includes(n)) : all });
  return [
    step("2", "哪些洲", [el("div", { class: "chips" }, [
      el("button", { type: "button", class: "chip", text: "全世界", "aria-pressed": String(whole), onclick: () => pick(all) }),
      ...chips(all, whole ? [] : layer.continents, pick)])]),
    step("3", "怎麼畫", [
      field("投影", select(Object.entries(options.projections), layer.projection, (v) => set({ "world.projection": v }))),
      ...(whole ? [field("世界地圖的中心", select(Object.entries(options.centres), layer.centre, (v) => set({ "world.centre": v })))] : []),
      field("底色", select([["continent", "依洲別上色"], ["plain", "單一底色"], ["none", "空白填充圖"]], layer.fill, (v) => set({ "world.fill": v }))),
      el("div", { class: "checks" }, [check("國名", layer.labels !== "none", (v) => set({ "world.labels": v ? "zh" : "none" }))]),
    ]),
  ];
}

// Fills the start card. `set` changes the recipe without drawing; `begin` draws and opens the fine settings.
export function buildStart(card, recipe, options, set, begin) {
  const world = recipe.base === "world";
  const bases = [choice("臺灣", "縣市、鄉鎮市區、等高線、河川", !world, () => set(baseChanges("taiwan", options)))];
  if (options.worldAvailable) bases.push(choice("世界", "各國、各洲、可選投影", world, () => set(baseChanges("world", options))));
  const page = recipe.page;
  card.replaceChildren(
    el("h2", { class: "start-title", text: "從頭自己設定" }),
    el("p", { class: "start-lead", text: "選好下面幾項再出圖。細部的設定（顏色、字型、標題、裁切範圍）等看到圖以後再調。" }),
    step("1", "畫哪裡", [el("div", { class: "choices" }, bases)]),
    ...(world ? worldSteps(recipe, options, set) : taiwanSteps(recipe, options, set)),
    step("4", "紙張", [el("div", { class: "field-row" }, [
      select(Object.keys(options.pages).map((key) => [key, key.toUpperCase()]), page.size === "custom" ? "a4" : page.size, (v) => set({ "page.size": v })),
      select([["portrait", "直式"], ["landscape", "橫式"]], page.orientation, (v) => set({ "page.orientation": v })),
      check("黑白（影印用）", recipe.colour === "grey", (v) => set({ colour: v ? "grey" : "colour" })),
      check("經緯線", recipe.show.graticule, (v) => set({ "show.graticule": v })),
    ])]),
    el("button", { type: "button", class: "primary start-go", text: "開始", onclick: begin }),
  );
}
