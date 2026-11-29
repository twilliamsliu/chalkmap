// Focus mode's tour in the area tab: the view on screen taken as a stop, each named, gone to, moved or taken away.
// In focus mode they are gone through in order (stops.js).
import { el } from "./elements.js";
import { group } from "./fields.js";
import { STOPS_MAX, stopOf, stopChanges, withMoved } from "./stops-math.js";

// `screen()` is what is on screen when a button is pressed: the map may have moved since the inspector was built.
export function stopsGroup(recipe, screen, set) {
  const stops = recipe.stops ?? [];
  const put = (next) => set({ stops: next });
  const ready = Boolean(screen()?.view && screen()?.frame);
  const row = (stop, index) => {
    const name = el("input", { type: "text", value: stop.name, maxlength: 30, "aria-label": `第 ${index + 1} 站的名稱`,
      onchange: () => put(stops.map((one, at) => (at === index ? { ...one, name: name.value } : one))) });
    const tool = (text, label, act, disabled = false) => el("button", { type: "button", class: "layer-tool", text, "aria-label": label, title: label, disabled, onclick: act });
    return el("li", { class: "stop-row", "data-stop": String(index) }, [
      el("span", { class: "stop-number", text: String(index + 1) }), name,
      tool("前往", `到第 ${index + 1} 站`, () => set(stopChanges(stop, screen())), !ready),
      tool("↑", "往前移", () => put(withMoved(stops, index, -1)), index === 0),
      tool("↓", "往後移", () => put(withMoved(stops, index, 1)), index === stops.length - 1),
      tool("✕", `拿掉第 ${index + 1} 站`, () => put(stops.filter((_, at) => at !== index))),
    ]);
  };
  return group("專注模式導覽", stops.length ? `${stops.length} 站` : "還沒有", [
    el("button", { type: "button", class: "small add-stop", text: "＋ 把現在的畫面加成一站", disabled: !ready || stops.length >= STOPS_MAX,
      onclick: () => put([...stops, stopOf(screen(), `第 ${stops.length + 1} 站`)]) }),
    ...(stops.length ? [el("ol", { class: "stop-list" }, stops.map(row))] : []),
    el("p", { class: "group-note", text: "先把地圖移到要講的地方，再按上面的按鈕。上課時進入專注模式，按畫面上方的 ▶、或簡報筆的 PageDown 到下一站，PageUp 回上一站。" }),
  ]);
}
