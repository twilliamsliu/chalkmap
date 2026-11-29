// The counties' group of the inspector: their fill, what they are coloured by, the classes, the palette
// (and the user's own colours), their borders and names.

import { el } from "./elements.js";
import { confused } from "./colour-vision.js";
import { blend, browserStore, keepSaved, lastPalette, rememberLast, savedPalettes, withSaved, withoutSaved } from "./palettes.js";
import { group, editorOf, field, check, select, widthField, text, chips, range } from "./fields.js";
import { groupFields, withGroup, TAIWAN_PRESETS } from "./groups-controls.js";

// A strip of a palette's colours, light to dark.
// Whether red-green colour-blind eyes still tell a palette's classes apart: a mark beside its name.
function safeMark(colours) {
  const mixed = confused(colours);
  return el("span", { class: "palette-safe", "data-safe": String(!mixed.length),
    title: mixed.length ? `紅綠色盲可能分不出：${mixed.map(([a, b]) => `第 ${a}、${b} 級`).join("；")}` : "紅綠色盲也分得出每一級",
    text: mixed.length ? "色盲難分" : "色盲可分" });
}
function ramp(colours) {
  return el("span", { class: "palette-ramp" }, colours.map((colour) => {
    const swatch = el("span");
    swatch.style.background = colour;
    return swatch;
  }));
}
// The colours of the palette "自訂": one picker for each class, ways to make a ramp quickly, and the
// palettes saved on this computer. `apply(colours)` makes them the map's.
function customPalette(layer, options, apply) {
  const store = browserStore();
  const count = options.rampSteps.length;
  const pickers = options.rampSteps.map((label, at) => {
    const picker = el("input", { type: "color", value: layer.custom[at], "aria-label": `${label} 的顏色`,
      onchange: () => apply(layer.custom.map((colour, index) => (index === at ? picker.value : colour))) });
    return el("label", { class: "colour-pick" }, [picker, el("span", { text: label })]);
  });
  const saved = el("div", { class: "palettes" });
  const showSaved = () => {
    const kept = savedPalettes(store, count);
    saved.replaceChildren(...kept.map((colours, index) => el("div", { class: "saved-palette" }, [
      el("button", { type: "button", class: "palette palette-saved", title: "套用這組顏色", "aria-label": `套用我的色票 ${index + 1}`,
        onclick: () => apply(colours) }, [ramp(colours)]),
      el("button", { type: "button", class: "saved-remove", title: "從我的色票移除", "aria-label": `移除我的色票 ${index + 1}`,
        onclick: () => { keepSaved(store, withoutSaved(savedPalettes(store, count), index)); showSaved(); } }, [el("span", { text: "×", "aria-hidden": "true" })]),
    ])));
    savedTitle.hidden = !kept.length;
  };
  const savedTitle = el("span", { class: "field-label", text: "我的色票（記在這台電腦）" });
  showSaved();
  return [
    el("div", { class: "field" }, [el("span", { class: "field-label", text: "各級的顏色（點色塊改）" }), el("div", { class: "colour-picks" }, pickers)]),
    el("div", { class: "palette-actions" }, [
      el("button", { type: "button", class: "small", text: "用頭尾兩色做漸層", title: "中間三級由最淺與最深的顏色平均補出來",
        onclick: () => apply(blend(layer.custom[0], layer.custom[count - 1], count)) }),
      el("button", { type: "button", class: "small", text: "反轉", onclick: () => apply([...layer.custom].reverse()) }),
      el("button", { type: "button", class: "small", text: "存成我的色票",
        onclick: () => { keepSaved(store, withSaved(savedPalettes(store, count), layer.custom)); showSaved(); } }),
    ]),
    el("div", { class: "field" }, [savedTitle, saved]),
  ];
}
const METHODS = [["manual", "自訂分界"], ["natural", "自然分界"], ["quantile", "等量（分位數）"], ["equal", "等距"]];
const BREAK_SEPARATORS = /[、,，;；\s]+/;
const MOST_BREAKS = 6;
export const plain = (value) => value.toLocaleString("zh-TW", { maximumFractionDigits: 6 });
// The breaks a user typed: numbers apart by commas or spaces, put in rising order. Null when they are not that.
export function typedBreaks(text) {
  // A comma may stand between two numbers or between a number's thousands, as the legend writes them. Read as
  // between numbers when that gives numbers that rise ("100,200,300"); else as within one ("1,000, 2,000").
  const numbers = (list) => list.split(BREAK_SEPARATORS).filter(Boolean).map(Number);
  const apart = numbers(text);
  const rising = apart.length > 1 && apart.every((value, at) => Number.isFinite(value) && (at === 0 || value > apart[at - 1]));
  const parts = rising ? apart : numbers(text.replace(/(\d),(?=\d{3}(?!\d))/g, "$1"));
  const sorted = [...new Set(parts)].sort((a, b) => a - b);
  return parts.length && parts.every(Number.isFinite) && sorted.length <= MOST_BREAKS ? sorted : null;
}
// The title a map is given for figures that come with the program: 臺灣各鄉鎮市區老化指數.
export const autoTitle = (options, level, source) =>
  (options.figures[source] ? `臺灣各${options.levels[level]}${options.figures[source].name}` : null);
/** Changes to how the figures are divided, with the legend's own words for the classes taken away: those are
 * kept by the class's place (data.labels), which another method, number of classes or breaks gives to another class. */
export function reclassed(data, changes) {
  return data.labels.length ? { ...changes, "data.labels": [] } : changes;
}
// The changes that go with drawing other parts or other figures: the breaks those figures start with, unless
// the user has typed breaks of their own; a title that was the one given for the old ones follows; and
// townships, which have no numbers, get their names.
export function figureChanges(recipe, options, level, source) {
  const changes = { "counties.level": level, "data.source": source };
  const figure = options.figures[source];
  const given = Object.values(options.figures).some((one) => one.breaks[recipe.counties.level].join() === recipe.data.breaks.join());
  if (figure && recipe.data.method === "manual" && given) changes["data.breaks"] = figure.breaks[level];
  const before = autoTitle(options, recipe.counties.level, recipe.data.source);
  const after = autoTitle(options, level, source);
  if (after && before === recipe.title) changes.title = after;
  if (level === "town" && recipe.counties.labels === "number") changes["counties.labels"] = "name";
  return "data.breaks" in changes ? reclassed(recipe.data, changes) : changes;
}
// How many of the user's figures belong to the parts of this level.
const figuresOf = (values, options, level) => {
  const names = new Set(level === "town" ? options.towns : options.taiwanCounties.map((county) => county.name));
  return Object.keys(values).filter((name) => names.has(name)).length;
};
// What the counties are coloured by and how the figures are divided into classes: figures that come with the
// program or the user's own, the method, the number of classes, and where the classes divide.
function dataFields(recipe, options, meta, set, actions) {
  const data = recipe.data;
  const level = recipe.counties.level;
  const own = data.source === "custom";
  const count = figuresOf(data.values, options, level);
  const drawn = meta.classes;                // what the drawing on screen made of it: {breaks, counts, missing}
  // Asking for one's own figures before there are any brings up the import; until it is done the map stays as it is.
  const builtIn = Object.entries(options.figures).map(([key, figure]) => [key, `內建：${figure.name}`]);
  const source = select([...builtIn, ["custom", "自己的資料"]], data.source, (v) => {
    if (v !== "custom" || count) return set(figureChanges(recipe, options, level, v));
    source.value = data.source;
    actions.importData();
  });
  const fields = [field("用什麼資料上色", source)];
  if (data.source === "factories") {
    // One industry's counts are far smaller than all of them: breaks the program gave go over to natural breaks.
    const given = Object.values(options.figures).some((one) => one.breaks[level].join() === data.breaks.join());
    const industries = [["", "全部製造業"], ...Object.entries(options.industries).map(([code, name]) => [code, `${code} ${name}`])];
    fields.push(field("哪一種產業", select(industries, data.industry, (v) =>
      set(data.method === "manual" && given && v ? reclassed(data, { "data.industry": v, "data.method": "natural", "data.classes": 5 }) : { "data.industry": v }))));
    fields.push(el("p", { class: "group-note", text: "經濟部登記工廠名錄（生產中的工廠，不含未登記工廠）。一家工廠登記好幾種產業時，每一種各算一次。" }));
  }
  if (own) {
    fields.push(el("div", { class: "data-line" }, [el("span", { text: `已匯入 ${count} 個${options.levels[level]}的數值` }),
      el("button", { type: "button", class: "small", text: "重新匯入⋯", onclick: actions.importData })]));
    fields.push(field("資料來源（印在圖的下方）", text(data.credit, (v) => set({ "data.credit": v }))));
  }
  fields.push(field("圖例標題", text(data.title, (v) => set({ "data.title": v }), { placeholder: own ? "數值" : options.figures[data.source].title })));
  // Going over to breaks of one's own starts from the ones on screen, which a method worked out.
  const toManual = () => ({ "data.method": "manual", ...(drawn?.breaks.length ? { "data.breaks": drawn.breaks } : {}) });
  fields.push(field("分級方法", select(METHODS, data.method, (v) => set(reclassed(data, v === "manual" ? toManual() : { "data.method": v })))));
  if (data.method === "manual") {
    const problem = el("p", { class: "field-problem", text: `請輸入 1 到 ${MOST_BREAKS} 個數字，用逗號或空白分開`, hidden: true });
    const box = text(data.breaks.map(String).join(", "), (v) => {
      const breaks = typedBreaks(v);
      problem.hidden = Boolean(breaks);
      if (breaks && breaks.join() !== data.breaks.join()) set(reclassed(data, { "data.breaks": breaks }));
    });
    fields.push(field(`分界值（分成 ${data.breaks.length + 1} 級）`, box), problem);
  } else {
    const [fewest, most] = options.classLimits;
    const choices = Array.from({ length: most - fewest + 1 }, (_, at) => [String(fewest + at), `${fewest + at} 級`]);
    fields.push(field("分成幾級", select(choices, data.classes, (v) => set(reclassed(data, { "data.classes": Number(v) })))));
    if (drawn) {
      const fewer = drawn.breaks.length + 1 < data.classes ? `（數值不夠分 ${data.classes} 級，實際 ${drawn.breaks.length + 1} 級）` : "";
      fields.push(el("p", { class: "breaks-shown", text: drawn.breaks.length ? `分界值：${drawn.breaks.map(plain).join("、")}${fewer}` : "數值都一樣，只有一級" }));
    }
  }
  if (drawn?.missing.length) fields.push(el("p", { class: "group-note", text: `沒有資料：${drawn.missing.join("、")}` }));
  fields.push(formatFields(data.format, set));
  if (drawn?.written) fields.push(classWords(data.labels, drawn.written, set));
  return fields;
}
const TEMPLATES = [["{名稱} {數值}", "名稱 數值"], ["{數值}", "只有數值"], ["{名稱}（{數值}）", "名稱（數值）"]];
// How the figures are written, in the legend and in labels: "23.5 萬人", "12.5%".
const DECIMALS = [["-1", "照原本的"], ["0", "整數"], ["1", "1 位小數"], ["2", "2 位小數"], ["3", "3 位小數"]];
const SCALES = [["", "原本的數字"], ["萬", "以「萬」為單位"], ["億", "以「億」為單位"]];
function formatFields(fmt, set) {
  return el("details", { class: "sub-fields" }, [
    el("summary", { text: `數字格式：${sample(fmt)}` }),
    field("小數", select(DECIMALS, String(fmt.decimals), (v) => set({ "data.format": { ...fmt, decimals: Number(v) } }))),
    field("大數字", select(SCALES, fmt.scale, (v) => set({ "data.format": { ...fmt, scale: v } }))),
    field("單位（接在數字後面，例如 人、%、元）", text(fmt.unit, (v) => set({ "data.format": { ...fmt, unit: v } }), { maxlength: 8 })),
    check("千分位逗號（12,345）", fmt.grouping, (v) => set({ "data.format": { ...fmt, grouping: v } })),
  ]);
}
// 123456.789 as the format writes it, for the folded line.
function sample(fmt) {
  const value = 123456.789 / ({ "": 1, 萬: 1e4, 億: 1e8 })[fmt.scale];
  const digits = fmt.decimals < 0 ? { maximumFractionDigits: 6 } : { minimumFractionDigits: fmt.decimals, maximumFractionDigits: fmt.decimals };
  const words = `${fmt.scale}${fmt.unit}`;
  return `${value.toLocaleString("en-US", { useGrouping: fmt.grouping, ...digits })}${words && !"%‰％".includes(words[0]) ? " " : ""}${words}`;
}
// The legend's words for each class: empty keeps its figures.
function classWords(own, written, set) {
  const boxes = written.map((words, at) => text(own[at] ?? "", (v) => {
    const next = written.map((_, i) => (i === at ? v : own[i] ?? ""));
    set({ "data.labels": next.some(Boolean) ? next : [] });
  }, { placeholder: words, maxlength: 30, "aria-label": `第 ${at + 1} 級的圖例文字` }));
  return el("details", { class: "sub-fields", ...(own.some(Boolean) ? { open: true } : {}) }, [
    el("summary", { text: own.some(Boolean) ? "圖例文字：有自己改的" : "圖例文字：照數字" }),
    el("p", { class: "group-note", text: "想寫「人口稠密」「10 萬人以上」就填在這裡；留空的照數字。" }),
    ...boxes.map((box, at) => field(`第 ${at + 1} 級`, box)),
  ]);
}
export function countiesGroup(recipe, options, meta, set, actions) {
  const layer = recipe.counties;
  const grey = recipe.colour === "grey";
  const custom = !grey && layer.palette === options.customPalette;
  // The user's colours become the map's, and are remembered here as the ones used last.
  const applyCustom = (colours) => {
    rememberLast(browserStore(), colours);
    set({ "counties.palette": options.customPalette, "counties.custom": colours });
  };
  const palettes = Object.entries(options.palettes).map(([name, colours]) => el("button", {
    type: "button", class: "palette", "aria-pressed": String(!grey && layer.palette === name), onclick: () => set({ "counties.palette": name }),
  }, [el("span", { text: name }), ramp(colours), safeMark(colours)]));
  // A map that has colours of its own goes back to them. One that never had any starts from the colours
  // used last on this computer, or else from the palette in use.
  const untouched = layer.custom.join() === options.default.counties.custom.join();
  const pickCustom = () => {
    if (custom) return;
    if (!untouched) return set({ "counties.palette": options.customPalette });
    applyCustom(lastPalette(browserStore(), options.rampSteps.length) ?? options.palettes[layer.palette] ?? layer.custom);
  };
  palettes.push(el("button", { type: "button", class: "palette", "aria-pressed": String(custom), onclick: pickCustom },
  [el("span", { text: options.customPalette }), ramp(layer.custom), safeMark(layer.custom)]));
  const level = layer.level;
  const labels = [["name", "顯示名稱"], ...(level === "town" ? [] : [["number", "顯示編號"]]), ["template", "名稱加數值（自訂）"], ["none", "不顯示"]];
  const body = [
    field("畫到哪一層", select(Object.entries(options.levels), level,
      (v) => set(figureChanges(recipe, options, v, recipe.data.source)))),
    editorOf("legend", field("底色", select([["density", "依數值分級設色"], ["groups", "自己分組上色"], ["plain", "單一底色"], ["none", "空白（填充圖）"]],
      layer.fill, (v) => set(v === "groups" && !layer.groups.length ? { "counties.fill": v, "counties.groups": withGroup([]) } : { "counties.fill": v })))),
    ...(layer.fill === "density" ? dataFields(recipe, options, meta, set, actions) : []),
    ...(layer.fill === "groups" ? groupFields(layer.groups, recipe.area.counties.map((n) => [n, n]), "counties.groups", TAIWAN_PRESETS, set) : []),
    field(`${options.levels[level]}名稱`, select(labels, layer.labels, (v) => set({ "counties.labels": v }))),
    ...(layer.labels === "template" ? [
      field("標籤文字（{名稱}、{數值} 會換成每一區的）", text(layer.template, (v) => set({ "counties.template": v || "{名稱} {數值}" }), { maxlength: 40 })),
      el("div", { class: "chips" }, TEMPLATES.map(([words, label]) => el("button", { type: "button", class: "chip", "aria-pressed": String(layer.template === words),
        text: label, onclick: () => set({ "counties.template": words }) })))] : []),
    check(level === "town" ? "顯示縣市與鄉鎮市區界線" : "顯示縣市界線", layer.borders, (v) => set({ "counties.borders": v })),
    ...(layer.borders ? [widthField("界線粗細", layer.borderWidth, COUNTY_WIDTHS, (v) => set({ "counties.borderWidth": v }))] : []),
  ];
  // Grey is a palette like the others, except its two ends are the user's: light to dark, as percent black.
  const greys = grey || layer.palette === options.greyPalette;
  const shade = (percent) => `hsl(0 0% ${100 - percent}%)`;
  const steps = [0, 1, 2, 3, 4].map((i) => shade(layer.grey[0] + (layer.grey[1] - layer.grey[0]) * i / 4));
  palettes.push(el("button", { type: "button", class: "palette", "aria-pressed": String(greys),
    onclick: () => set({ "counties.palette": options.greyPalette }) },
  [el("span", { text: options.greyPalette }), ramp(steps)]));
  if (layer.fill === "density") {
    const note = grey ? "色票（整張圖設成黑白時固定用灰階）" : "色票";
    body.push(el("div", { class: "field" }, [el("span", { class: "field-label", text: note }), el("div", { class: "palettes" }, palettes)]));
  }
  if (layer.fill === "density" && custom) body.push(...customPalette(layer, options, applyCustom));
  if ((layer.fill === "density" && greys) || (layer.fill === "groups" && grey)) {       // a black-and-white map's groups run between these greys
    body.push(range("灰階最淺（愈大愈深）", layer.grey[0], 0, 60, (v) => set({ "counties.grey": [v, Math.max(layer.grey[1], v + 10)] })));
    body.push(range("灰階最深", layer.grey[1], 30, 100, (v) => set({ "counties.grey": [Math.min(layer.grey[0], v - 10), v] })));
  }
  body.push(el("div", { class: "field" }, [el("span", { class: "field-label", text: "塗深的縣市（考題用）" }),
    el("div", { class: "chips" }, chips(recipe.area.counties, layer.highlight, (names) => set({ "counties.highlight": names }), "chip-mark"))]));
  const coloured = recipe.data.source === "custom" ? (recipe.data.title || "自己的資料") : options.figures[recipe.data.source].name;
  const summary = { density: coloured, groups: `分組上色．${layer.groups.length} 組`, plain: "單一底色", none: "空白填充圖" }[layer.fill];
  return group("縣市", level === "town" ? `鄉鎮市區・${summary}` : summary, body);
}
const COUNTY_WIDTHS = [[0.3, "細"], [0.6, "標準"], [1, "粗"], [1.5, "特粗"]];