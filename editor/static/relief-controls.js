// The shaded relief's card in the layers tab: where the light comes from, how strong and how stretched the shading
// is, and how fine (geomaps/relief.py has the choices; the meta of the last drawing says how fine each is here).
import { el } from "./elements.js";
import { group, field, select } from "./fields.js";

const LIGHTS = [["nw", "西北（地圖慣例）"], ["n", "北"], ["w", "西"], ["ne", "東北"]];
const STRENGTHS = [["light", "淡"], ["normal", "標準"], ["strong", "濃"]];
const EXAGGERATIONS = [[1, "1 倍（實際起伏）"], [2, "2 倍"], [3, "3 倍"], [5, "5 倍"]];
const DETAILS = { auto: "自動", fast: "較快", fine: "較細" };
const SAY_SECONDS_FROM = 3;          // a detail estimated to take at least this long the first time says so

// "較細（60 公尺，第一次約 5 秒）": how fine, and how long it would take here when that is worth saying.
function detailLabel(key, choice, rate) {
  if (!choice) return DETAILS[key];
  const seconds = rate ? Math.round((choice.cells / 1e6) * rate) : 0;
  const time = seconds >= SAY_SECONDS_FROM ? `，第一次約 ${seconds} 秒` : "";
  return `${DETAILS[key]}（${choice.spacing.toLocaleString()} 公尺${time}）`;
}

/** The card. `meta.relief` (from the last drawing) gives how fine each detail is for this area; before the first drawing,
 * the details are named alone.
 * @param {{relief: {light: string, strength: string, exaggeration: number, detail: string}}} recipe
 * @param {{relief?: {choices: Object<string, {spacing: number, cells: number}>, rate: number|null}}} meta
 * @param {(changes: object) => void} set */
export function reliefCard(recipe, meta, set) {
  const shade = recipe.relief;
  const choices = meta.relief?.choices ?? {};
  const rate = meta.relief?.rate ?? null;
  const details = Object.keys(DETAILS).map((key) => [key, detailLabel(key, choices[key], rate)]);
  const fine = choices.fine?.spacing;
  const light = LIGHTS.find(([key]) => key === shade.light)?.[1].replace(/（.*/, "");
  return group("地形暈渲", light ? `${light}光` : "", [
    field("光源方向", select(LIGHTS, shade.light, (v) => set({ "relief.light": v }))),
    field("陰影強度", select(STRENGTHS, shade.strength, (v) => set({ "relief.strength": v }))),
    field("垂直誇大", select(EXAGGERATIONS, shade.exaggeration, (v) => set({ "relief.exaggeration": Number(v) }))),
    field("精細度", select(details, shade.detail, (v) => set({ "relief.detail": v }))),
    el("p", { class: "group-note", text: "自動：預覽時算粗一點比較快，匯出時算到紙上看得出的最細。"
      + (fine === undefined || fine === 20 ? "最細是機關資料的 20 公尺。" : `這個範圍最細到 ${fine.toLocaleString()} 公尺：範圍很大時，為了不讓電腦記憶體不夠，會停在較粗一點。`)
      + "永遠畫在線與點的下面。" }),
  ]);
}
