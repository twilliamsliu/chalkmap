// Builds the settings rail from the recipe. Every control reads its value from the recipe and
// reports a change as (path, value); it never keeps state of its own.

import { KINDS as NOTE_KINDS, withNote } from "./notes.js";
import { blend, browserStore, keepSaved, lastPalette, rememberLast, savedPalettes, withSaved, withoutSaved } from "./palettes.js";

export const PRESETS = {
  "北部": ["臺北市", "新北市", "基隆市", "桃園市", "新竹市", "新竹縣", "宜蘭縣"],
  "中部": ["苗栗縣", "臺中市", "彰化縣", "南投縣", "雲林縣"],
  "南部": ["嘉義市", "嘉義縣", "臺南市", "高雄市", "屏東縣"],
  "東部": ["花蓮縣", "臺東縣"],
  "離島": ["澎湖縣", "金門縣", "連江縣"],
};
const NAME_SEPARATORS = /[、,，\s]+/;

export function el(tag, props = {}, children = []) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value === true) node.setAttribute(key, "");
    else if (value !== false && value != null) node.setAttribute(key, value);
  }
  node.append(...children);
  return node;
}

// A group of settings under a heading, with a word after the heading saying what is set inside.
function group(title, hint, children) {
  return el("section", { class: "group" }, [
    el("h3", { class: "group-title" }, [el("span", { text: title }), el("span", { class: "group-hint", text: hint })]),
    el("div", { class: "group-body" }, children),
  ]);
}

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

// Marks the control that edits one element of the sheet (title, legend, north arrow...), so a click on
// that element in the preview can find it. The names are the server's, from the drawing's `elements`.
function editorOf(key, node) {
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
function colourField(label, value, usual, onChange) {
  const picker = el("input", { type: "color", value, "aria-label": label, onchange: () => onChange(picker.value) });
  const back = el("button", { type: "button", class: "small", text: "回到黑色", onclick: () => onChange(usual) });
  back.hidden = value === usual;
  return el("div", { class: "field" }, [el("span", { class: "field-label", text: label }), el("div", { class: "colour-row colour-pick" }, [picker, back])]);
}

// A line's width in points, from a few named ones. A width from a file that is none of them is listed as it is, so it is not lost.
function widthField(label, value, widths, onChange) {
  const known = widths.some(([width]) => width === value);
  const choices = known ? widths : [...widths, [value, `${value} 點（檔案裡的設定）`]];
  return field(label, select(choices.map(([width, name]) => [String(width), name]), value, (v) => onChange(Number(v))));
}

function text(value, onChange, props = {}) {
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
function range(label, value, min, max, onChange, step = 5, unit = "%") {
  const output = el("span", { class: "range-value", text: `${value}${unit}` });
  const input = el("input", { type: "range", min, max, step, oninput: () => { output.textContent = `${input.value}${unit}`; },
    onchange: () => onChange(Number(input.value)) });
  input.value = value;
  return field(label, el("div", { class: "field-row" }, [input, output]));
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

// A strip of a palette's colours, light to dark.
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

const plain = (value) => value.toLocaleString("zh-TW", { maximumFractionDigits: 6 });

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

// What the counties are coloured by and how the figures are divided into classes: the program's own population
// density or the user's figures, the method, the number of classes, and where the classes divide.
function dataFields(recipe, options, meta, set, actions) {
  const data = recipe.data;
  const own = data.source === "custom";
  const count = Object.keys(data.values).length;
  const drawn = meta.classes;                // what the drawing on screen made of it: {breaks, counts, missing}
  // Asking for one's own figures before there are any brings up the import; until it is done the map stays as it is.
  const source = select([["density", "內建：人口密度"], ["custom", "自己的資料"]], data.source, (v) => {
    if (v !== "custom" || count) return set({ "data.source": v });
    source.value = data.source;
    actions.importData();
  });
  const fields = [field("用什麼資料上色", source)];
  if (own) {
    fields.push(el("div", { class: "data-line" }, [el("span", { text: `已匯入 ${count} 個縣市的數值` }),
      el("button", { type: "button", class: "small", text: "重新匯入⋯", onclick: actions.importData })]));
    fields.push(field("資料來源（印在圖的下方）", text(data.credit, (v) => set({ "data.credit": v }))));
  }
  fields.push(field("圖例標題", text(data.title, (v) => set({ "data.title": v }), { placeholder: own ? "數值" : options.densityTitle })));
  // Going over to breaks of one's own starts from the ones on screen, which a method worked out.
  const toManual = () => ({ "data.method": "manual", ...(drawn?.breaks.length ? { "data.breaks": drawn.breaks } : {}) });
  fields.push(field("分級方法", select(METHODS, data.method, (v) => set(v === "manual" ? toManual() : { "data.method": v }))));
  if (data.method === "manual") {
    const problem = el("p", { class: "field-problem", text: `請輸入 1 到 ${MOST_BREAKS} 個數字，用逗號或空白分開`, hidden: true });
    const box = text(data.breaks.map(String).join(", "), (v) => {
      const breaks = typedBreaks(v);
      problem.hidden = Boolean(breaks);
      if (breaks) set({ "data.breaks": breaks });
    });
    fields.push(field(`分界值（分成 ${data.breaks.length + 1} 級）`, box), problem);
  } else {
    const [fewest, most] = options.classLimits;
    const choices = Array.from({ length: most - fewest + 1 }, (_, at) => [String(fewest + at), `${fewest + at} 級`]);
    fields.push(field("分成幾級", select(choices, data.classes, (v) => set({ "data.classes": Number(v) }))));
    if (drawn) {
      const fewer = drawn.breaks.length + 1 < data.classes ? `（數值不夠分 ${data.classes} 級，實際 ${drawn.breaks.length + 1} 級）` : "";
      fields.push(el("p", { class: "breaks-shown", text: drawn.breaks.length ? `分界值：${drawn.breaks.map(plain).join("、")}${fewer}` : "數值都一樣，只有一級" }));
    }
  }
  if (drawn?.missing.length) fields.push(el("p", { class: "group-note", text: `沒有資料：${drawn.missing.join("、")}` }));
  return fields;
}

function countiesGroup(recipe, options, meta, set, actions) {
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
  }, [el("span", { text: name }), ramp(colours)]));
  // A map that has colours of its own goes back to them. One that never had any starts from the colours
  // used last on this computer, or else from the palette in use.
  const untouched = layer.custom.join() === options.default.counties.custom.join();
  const pickCustom = () => {
    if (custom) return;
    if (!untouched) return set({ "counties.palette": options.customPalette });
    applyCustom(lastPalette(browserStore(), options.rampSteps.length) ?? options.palettes[layer.palette] ?? layer.custom);
  };
  palettes.push(el("button", { type: "button", class: "palette", "aria-pressed": String(custom), onclick: pickCustom },
  [el("span", { text: options.customPalette }), ramp(layer.custom)]));
  const body = [
    editorOf("legend", field("底色", select([["density", "依數值分級設色"], ["plain", "單一底色"], ["none", "空白（填充圖）"]], layer.fill, (v) => set({ "counties.fill": v })))),
    ...(layer.fill === "density" ? dataFields(recipe, options, meta, set, actions) : []),
    field("縣市名稱", select([["name", "顯示名稱"], ["number", "顯示編號"], ["none", "不顯示"]], layer.labels, (v) => set({ "counties.labels": v }))),
    check("顯示縣市界線", layer.borders, (v) => set({ "counties.borders": v })),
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
  if (layer.fill === "density" && greys) {
    body.push(range("灰階最淺（愈大愈深）", layer.grey[0], 0, 60, (v) => set({ "counties.grey": [v, Math.max(layer.grey[1], v + 10)] })));
    body.push(range("灰階最深", layer.grey[1], 30, 100, (v) => set({ "counties.grey": [Math.min(layer.grey[0], v - 10), v] })));
  }
  body.push(el("div", { class: "field" }, [el("span", { class: "field-label", text: "塗深的縣市（考題用）" }),
    el("div", { class: "chips" }, chips(recipe.area.counties, layer.highlight, (names) => set({ "counties.highlight": names }), "chip-mark"))]));
  const coloured = recipe.data.source === "custom" ? (recipe.data.title || "自己的資料") : "人口密度";
  return group("縣市", layer.fill === "density" ? coloured : layer.fill === "plain" ? "單一底色" : "空白填充圖", body);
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
  const hint = !layer.show ? "關" : meta.contourInterval ? `每 ${meta.contourInterval} 公尺` : "開";
  return group("等高線", hint, body);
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

const COUNTY_WIDTHS = [[0.3, "細"], [0.6, "標準"], [1, "粗"], [1.5, "特粗"]];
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
// The notes tab lists one kind of note at a time, each folded to a line until it is opened. Which kind is
// listed and which note is open are how the user is working, not part of the map.
const NOTE_TYPE = [6, 72, 1];        // points, as geomaps/notes.py takes them: least, most, the step of the bar
const NOTE_LINE = [0.3, 12, 0.1];
const NOTE_PAD = [0, 8, 0.1];        // millimetres
const NOTE_SHADE = [10, 100, 5];     // per cent
let noteKind = "text";
let openNote = null;

/** Lists the kind of the note at `index` and unfolds its settings, at the next rebuild. */
export function openNoteRow(kind, index) {
  noteKind = kind;
  openNote = index;
}

// A colour to pick, on a line with a word beside it.
function colourPick(label, value, onChange) {
  const picker = el("input", { type: "color", value, "aria-label": label, onchange: () => onChange(picker.value) });
  return el("label", { class: "colour-pick" }, [picker, el("span", { text: label })]);
}

/** What is wrong with where a note lies, if anything: "empty", "gone" (the map does not show it) or "outside"
 * (it is drawn, and reaches past the map frame or the sheet). `place` is the server's word on it, or null when not known yet. */
export function noteTrouble(note, place) {
  if (note.type === "text" && !note.text) return "empty";
  if (!place) return "";
  if (!place.drawn) return "gone";
  return place.outside ? "outside" : "";
}

const TROUBLE_FLAG = { empty: "沒有文字", gone: "不在畫面裡", outside: "超出範圍" };

function noteFields(note, place, index, change, actions, base) {
  const fields = [];
  if (note.type === "text") {
    fields.push(field("文字", text(note.text, (v) => change({ text: v }), { maxlength: 120 })),
      range("大小", note.size, NOTE_TYPE[0], NOTE_TYPE[1], (v) => change({ size: v }), NOTE_TYPE[2], " 點"),
      check("粗體", note.bold, (v) => change({ bold: v })),
      check("文字後面墊白底", note.backed, (v) => change({ backed: v })));
    if (note.backed) {
      fields.push(range("白底留邊", note.pad, NOTE_PAD[0], NOTE_PAD[1], (v) => change({ pad: v }), NOTE_PAD[2], " 公釐"),
        range("白底深淺（愈大愈不透明）", note.shade, NOTE_SHADE[0], NOTE_SHADE[1], (v) => change({ shade: v }), NOTE_SHADE[2], "%"));
    }
  } else {
    fields.push(range("粗細", note.width, NOTE_LINE[0], NOTE_LINE[1], (v) => change({ width: v }), NOTE_LINE[2], " 點"));
    if (note.type === "box" || note.type === "ellipse") fields.push(check("裡面塗上淡淡的顏色", note.filled, (v) => change({ filled: v })));
  }
  fields.push(colourPick("顏色", note.colour, (v) => change({ colour: v })));
  if (base === "taiwan") {
    const reaching = note.anchor === "map" && noteTrouble(note, place) === "outside";
    fields.push(el("p", { class: "note-held", "data-anchor": note.anchor, text: reaching ? "跟著地圖：平移縮放時指著同一個地方。現在有一部分超出地圖框。"
      : note.anchor === "map" ? "跟著地圖：整個在地圖框內，平移縮放時指著同一個地方。" : "固定在紙上：不跟著地圖移動。整個拖進地圖框內就會跟著地圖。" }));
  }
  const trouble = noteTrouble(note, place);
  if (trouble === "empty") fields.push(el("p", { class: "note-warning", text: "還沒有文字，圖上不會出現。" }));
  if (trouble === "gone") {
    fields.push(el("div", { class: "data-line note-warning" }, [
      el("span", { text: note.anchor === "map" && !place.points.length ? "世界地圖上不會出現：它是釘在臺灣地圖的位置上的。" : "不在目前的畫面裡，圖上不會出現。" }),
      el("button", { type: "button", class: "small", text: "移到畫面中央", onclick: () => actions.centreNote(index) })]));
  }
  if (trouble === "outside") {
    fields.push(el("div", { class: "data-line note-warning" }, [
      el("span", { text: note.anchor === "map" ? "有一部分超出地圖的圖框。把它拖進來，或改小一點。" : "有一部分超出紙張，超出的部分印不出來。" }),
      el("button", { type: "button", class: "small", text: "移到畫面中央", onclick: () => actions.centreNote(index) })]));
  }
  return fields;
}

// One note: a line with its name, which unfolds into its settings.
function noteRow(recipe, place, index, nth, set, actions) {
  const note = recipe.notes[index];
  const change = (changes) => set({ notes: withNote(recipe.notes, index, { ...note, ...changes }) });
  const kind = Object.fromEntries(NOTE_KINDS)[note.type];
  const open = openNote === index;
  const trouble = noteTrouble(note, place);
  const name = note.type === "text" ? note.text || "（還沒有文字）" : `${kind} ${nth}`;
  const swatch = el("span", { class: "note-swatch", "aria-hidden": "true" });
  swatch.style.background = note.colour;       // through the style object: the page's policy refuses a style written as an attribute
  const head = el("button", { type: "button", class: "note-head", "aria-expanded": String(open), title: open ? "收起來" : "打開設定",
    onclick: () => { openNote = open ? null : index; actions.refresh(); } }, [
    el("span", { class: "note-fold", "aria-hidden": "true" }),
    swatch,
    el("span", { class: "note-name", text: name }),
    ...(trouble ? [el("span", { class: "note-flag", text: TROUBLE_FLAG[trouble] })] : [])]);
  const remove = el("button", { type: "button", class: "note-remove", title: "刪掉這個標註", "aria-label": `刪掉${name}`,
    onclick: () => {
      openNote = openNote === index ? null : openNote !== null && openNote > index ? openNote - 1 : openNote;
      set({ notes: withNote(recipe.notes, index, null) });
    } }, [el("span", { text: "×", "aria-hidden": "true" })]);
  return el("section", { class: "note-row", "data-note": index, "data-open": String(open) }, [
    el("div", { class: "note-bar" }, [head, remove]),
    ...(open ? [el("div", { class: "note-fields" }, noteFields(note, place, index, change, actions, recipe.base))] : [])]);
}

// The notes tab: the kinds of note side by side, and under them the notes of the kind chosen, with a button for one more.
function notesPanel(recipe, meta, set, actions) {
  const places = Object.fromEntries((meta.notes || []).map((place) => [place.index, place]));
  // Where a note lies is known only of the notes the drawing on screen shows: one changed since has no place yet.
  const placeOf = (index) => (actions.noteShown(index) ? places[index] : null);
  const of = (kind) => recipe.notes.map((note, index) => ({ note, index })).filter(({ note }) => note.type === kind);
  // The note unfolded is known by its place in the list, which Undo can give to another: then nothing is unfolded.
  if (openNote !== null && recipe.notes[openNote]?.type !== noteKind) openNote = null;
  const kinds = el("div", { class: "note-kinds", role: "group", "aria-label": "標註的種類" }, NOTE_KINDS.map(([kind, label]) => {
    const mine = of(kind);
    const flagged = mine.some(({ note, index }) => ["gone", "outside"].includes(noteTrouble(note, placeOf(index))));
    return el("button", { type: "button", class: "note-kind", "data-kind": kind, "aria-pressed": String(kind === noteKind),
      "aria-label": `${label}${mine.length ? `，${mine.length} 個` : ""}${flagged ? "，有的不在畫面裡或超出範圍" : ""}`,
      title: flagged ? `${label}：有的不在畫面裡或超出範圍` : label, onclick: () => { noteKind = kind; actions.refresh(); } },
    [el("span", { text: label }), ...(mine.length ? [el("span", { class: "note-count", "data-flagged": String(flagged), text: String(mine.length) })] : [])]);
  }));
  const label = Object.fromEntries(NOTE_KINDS)[noteKind];
  const listed = of(noteKind);
  const add = el("button", { type: "button", class: "note-new", text: `＋ 新增${label}`, onclick: () => actions.addNote(noteKind) });
  const hint = listed.length ? "點一列打開它的設定。在圖上拖曳可以移動，拖圓點改方向與大小；點圖上的標註也會跳到這裡。"
    : `還沒有${label}。按「新增${label}」，它會出現在圖的中央，再拖到要的地方。`;
  const held = recipe.base === "taiwan" ? "整個在地圖框內的標註會跟著地圖走：平移、縮放之後還是指著同一個地方。有任何一部分在框外的固定在紙上。拖曳時游標旁會說放開後是哪一種。"
    : "世界地圖上的標註固定在紙上：平移或縮放之後要自己再拖。";
  return [kinds, add, el("div", { class: "note-list" }, listed.map(({ index }, nth) => noteRow(recipe, placeOf(index), index, nth + 1, set, actions))),
    el("p", { class: "group-note", text: hint }), el("p", { class: "group-note", text: held })];
}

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
      : [countiesGroup(recipe, options, meta, set, actions), contoursGroup(recipe, options, meta, set, actions), riversGroup(recipe, options, meta, set, actions)],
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
