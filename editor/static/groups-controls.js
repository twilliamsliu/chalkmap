// Regions coloured by hand (geomaps/groups.py): a few named groups of counties, or of countries on a world map,
// each a colour of its own. The pure helpers say what the groups become; `groupFields` builds their controls.
import { el } from "./elements.js";
import { field, select } from "./fields.js";

export const GROUPS_MAX = 8;
// Light enough for names to be read over them, and told apart by most colour-blind eyes.
export const GROUP_COLOURS = ["#8ecae6", "#f4a261", "#a7c957", "#cdb4db", "#ffd166", "#f28482", "#90be6d", "#bde0fe"];
// Groups to start from, by name: [[group name, [members]], ...]. A county map's are the regions in the area tab.
export const TAIWAN_PRESETS = [
  ["北、中、南、東、離島", [
    ["北部", ["臺北市", "新北市", "基隆市", "桃園市", "新竹市", "新竹縣", "宜蘭縣"]],
    ["中部", ["苗栗縣", "臺中市", "彰化縣", "南投縣", "雲林縣"]],
    ["南部", ["嘉義市", "嘉義縣", "臺南市", "高雄市", "屏東縣"]],
    ["東部", ["花蓮縣", "臺東縣"]],
    ["離島", ["澎湖縣", "金門縣", "連江縣"]]]],
  ["六都與其他縣市", [
    ["直轄市", ["臺北市", "新北市", "桃園市", "臺中市", "臺南市", "高雄市"]]]],
];
// ASEAN with Timor-Leste, its eleventh member since October 2025; the 27 of the European Union.
export const WORLD_PRESETS = [
  ["東協（11 國）", [["東協", ["BRN", "KHM", "IDN", "LAO", "MYS", "MMR", "PHL", "SGP", "THA", "VNM", "TLS"]]]],
  ["歐盟（27 國）", [["歐盟", ["AUT", "BEL", "BGR", "HRV", "CYP", "CZE", "DNK", "EST", "FIN", "FRA", "DEU", "GRC", "HUN", "IRL",
    "ITA", "LVA", "LTU", "LUX", "MLT", "NLD", "POL", "PRT", "ROU", "SVK", "SVN", "ESP", "SWE"]]]],
  ["東協與歐盟", [["東協", []], ["歐盟", []]]],
];

/** The groups with one more, empty, in the first colour none of them has. Unchanged when there are as many as may be. */
export function withGroup(groups) {
  if (groups.length >= GROUPS_MAX) return groups;
  const colour = GROUP_COLOURS.find((c) => !groups.some((g) => g.colour === c)) ?? GROUP_COLOURS[groups.length % GROUP_COLOURS.length];
  return [...groups, { name: `第 ${groups.length + 1} 組`, colour, members: [] }];
}

/** The groups with group `index` holding `members`: one taken from another group leaves it, a county being in one group at most. */
export function withMembers(groups, index, members) {
  return groups.map((group, at) => (at === index ? { ...group, members: [...members] }
    : { ...group, members: group.members.filter((m) => !members.includes(m)) }));
}

/** The groups with group `index` changed as `change` says ({name} or {colour}), or taken away when `change` is null. */
export function withChange(groups, index, change) {
  return change === null ? groups.filter((_, at) => at !== index) : groups.map((group, at) => (at === index ? { ...group, ...change } : group));
}

/** A preset's groups, in the colours in turn, keeping only the members `shown` has. A group of a combined preset
 * with no members of its own takes them from the preset of that name. */
export function presetGroups(preset, presets, shown) {
  const own = (name) => presets.flatMap(([, groups]) => groups).find(([groupName, members]) => groupName === name && members.length)?.[1] ?? [];
  return preset.map(([name, members], at) => ({ name, colour: GROUP_COLOURS[at % GROUP_COLOURS.length],
    members: (members.length ? members : own(name)).filter((m) => shown.includes(m)) }));
}

/**
 * The groups' controls. `names` are [[value, label]] of what may be put in a group (the counties of the area, the
 * countries in view); `path` the recipe's key ("counties.groups", "world.groups"); `presets` the groups to start from.
 */
export function groupFields(groups, names, path, presets, set) {
  const labelOf = new Map(names);
  const owner = new Map(groups.flatMap((g, at) => g.members.map((m) => [m, at])));
  const put = (next) => set({ [path]: next });
  const card = (group, index) => {
    const colour = el("input", { type: "color", value: group.colour, "aria-label": `第 ${index + 1} 組的顏色`,
      onchange: () => put(withChange(groups, index, { colour: colour.value })) });
    const name = el("input", { type: "text", value: group.name, maxlength: 30, "aria-label": `第 ${index + 1} 組的名稱（圖例上的字）`,
      onchange: () => put(withChange(groups, index, { name: name.value })) });
    const drop = el("button", { type: "button", class: "small", text: "拿掉", "aria-label": `拿掉「${group.name}」`,
      onclick: () => put(withChange(groups, index, null)) });
    const chips = names.map(([value, label]) => {
      const elsewhere = owner.has(value) && owner.get(value) !== index;
      const mine = owner.get(value) === index;
      const chip = el("button", { type: "button", class: `chip chip-group${elsewhere ? " chip-elsewhere" : ""}`, text: label, "aria-pressed": String(mine),
        title: elsewhere ? `目前在「${groups[owner.get(value)].name}」，點一下移到這組` : null,
        onclick: () => put(withMembers(groups, index, mine ? group.members.filter((m) => m !== value) : [...group.members, value])) });
      if (mine) chip.style.setProperty("--group", group.colour);        // set from script: the page's policy allows no style attribute
      return chip;
    });
    return el("div", { class: "group-card", "data-group": String(index) }, [
      el("div", { class: "group-card-head" }, [colour, name, drop]),
      el("div", { class: `chips${names.length > 30 ? " chips-scroll" : ""}` }, chips),
      el("p", { class: "group-note", text: group.members.length ? `${group.members.length} 個：${group.members.map((m) => labelOf.get(m) ?? m).join("、")}` : "還沒有選，點上面的名稱加進這組" }),
    ]);
  };
  const shown = names.map(([value]) => value);
  const choices = [["", "套用預設分區⋯"], ...presets.map(([label], at) => [String(at), label])];
  return [
    field("預設分區（會取代下面的分組，可以還原）", select(choices, "", (v) => { if (v !== "") put(presetGroups(presets[Number(v)][1], presets, shown)); })),
    ...groups.map(card),
    el("button", { type: "button", class: "small add-group", text: "＋ 加一組", disabled: groups.length >= GROUPS_MAX, onclick: () => put(withGroup(groups)) }),
    el("p", { class: "group-note", text: `一個${path.startsWith("world") ? "國家" : "縣市"}只能在一組；沒選到的維持底色。每組的名稱會列在圖例上，最多 ${GROUPS_MAX} 組。` }),
  ];
}
