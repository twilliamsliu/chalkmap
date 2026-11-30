// Bringing in the user's own figures for the counties, or for the townships when the map is drawn by them:
// from a CSV file, or cells pasted out of a spreadsheet. The dialog shows what was read and what could not be
// used before anything is put on the map.
import { el } from "./elements.js";
import { decode, parseTable, readTable, figures, blankTable, joinPlaces } from "./csv.js";
import { $, s } from "./state.js";
import { tellHost } from "./shell.js";
import { syncActions } from "./actions.js";
import { set } from "./store.js";
import { download } from "./files.js";
import { reclassed, figureChanges } from "./counties-controls.js";
import { wireDialog } from "./dialogs.js";

const LARGEST_FILE_BYTES = 2_000_000;      // a table of 368 townships is a few kilobytes
const LISTED = 8;                          // names listed in a line before it says "and so on"

const part = { dialog: $("importer"), text: $("import-text"), input: $("import-input"), summary: $("import-summary"),
  result: $("import-result"), column: $("import-column"), columnField: $("import-column-field"), title: $("import-title"),
  credit: $("import-credit"), problems: $("import-problems"), apply: $("import-apply") };
let found = null;              // what the table gives for the column chosen: csv.js `figures`
let rows = [];
let table = null;              // csv.js `readTable`
let suggested = "";            // the title this dialog last put in the box itself

const level = () => s.recipe.counties.level;
const what = () => s.options.levels[level()];                  // 縣市, 鄉鎮市區
const countyNames = () => s.options.taiwanCounties.map((county) => county.name);
const counties = () => (level() === "town" ? s.options.towns : countyNames());
const listed = (names) => (names.length > LISTED ? `${names.slice(0, LISTED).join("、")}⋯等 ${names.length} 個` : names.join("、"));

function say(text, kind = "", extra = []) {
  part.summary.replaceChildren(text, ...extra);
  part.summary.dataset.kind = kind;
}

// The level a table names, when it is not the map's: a table of townships pasted while the map is drawn by county,
// or the other way round. Null when it names neither.
function otherLevel(text) {
  const other = level() === "town" ? "county" : "town";
  const parsed = parseTable(text);
  const names = other === "town" ? s.options.towns : countyNames();
  const read = readTable(other === "town" ? joinPlaces(parsed, countyNames(), s.options.towns) : parsed, names);
  return read.nameColumn >= 0 ? other : null;
}

// Draws the map by the table's level, as "畫到哪一層" would, and reads the table again for it.
function switchLevel(other) {
  set(figureChanges(s.recipe, s.options, other, s.recipe.data.source));
  showNote();
  read();
}

function showNote() {
  $("import-note").textContent = level() === "town"
    ? "每一列一個鄉鎮市區：名稱寫成「臺北市中正區」，或縣市、鄉鎮市區分成相鄰兩欄；另一欄是數字。可以選 CSV 檔，或把試算表裡選好的儲存格直接貼進來。"
    : "每一列一個縣市：一欄是縣市名稱，一欄是數字。可以選 CSV 檔，或把試算表裡選好的儲存格直接貼進來。";
  $("import-blank").title = `每個${what()}一列的空白表格，用試算表打開填好再匯入`;
}

// Shows what the column chosen gives: how many counties have a figure, and what was left out and why.
function showColumn() {
  found = figures(rows, table.nameColumn, Number(part.column.value), counties());
  const count = Object.keys(found.values).length;
  say(count ? `讀到 ${count} 個${what()}的數值。` : "這一欄沒有可以用的數字。", count ? "good" : "bad");
  const problems = [
    found.blank.length ? `有名稱、但那一格不是數字：${listed(found.blank)}` : "",
    found.missing.length && count ? `沒有數值、圖上會標成「沒有資料」：${listed(found.missing)}` : "",
    found.unknown.length ? `不是${what()}名稱、沒有用到：${listed(found.unknown)}` : "",
    found.repeated.length ? `出現不只一次、只用第一個：${listed(found.repeated)}` : "",
  ].filter(Boolean);
  part.problems.replaceChildren(...problems.map((text) => el("li", { text })));
  part.apply.disabled = !count;
}

// Offers a column's heading as the legend's title, unless the user has typed one of their own.
function suggestTitle(heading) {
  if (!heading || (part.title.value && part.title.value !== suggested)) return;
  part.title.value = heading;
  suggested = heading;
}

// Reads the text in the box as a table and shows what it holds.
function read() {
  rows = parseTable(part.text.value);
  if (level() === "town") rows = joinPlaces(rows, countyNames(), s.options.towns);
  table = readTable(rows, counties());
  found = null;
  part.apply.disabled = true;
  part.result.hidden = !table.valueColumns.length;
  part.problems.replaceChildren();
  if (!rows.length) return say("");
  if (table.nameColumn < 0) {
    const other = otherLevel(part.text.value);
    if (other) {
      const theirs = s.options.levels[other];
      return say(`這是${theirs}的資料，地圖現在是依${what()}畫。`, "bad", [
        el("button", { type: "button", class: "small import-switch", text: `改成依${theirs}畫`, onclick: () => switchLevel(other) })]);
    }
    const example = level() === "town" ? "「臺北市中正區」（或縣市、鄉鎮市區分成兩欄）" : "「臺北市」「新北市」";
    return say(`找不到${what()}名稱。請確認有一欄是${example}這樣的名稱。`, "bad");
  }
  if (!table.valueColumns.length) return say(`找到${what()}名稱了，但沒有一欄是數字。`, "bad");
  const heading = (column) => column.header || `第 ${column.index + 1} 欄`;
  const kept = table.valueColumns.find((column) => String(column.index) === part.column.value) ?? table.valueColumns[0];
  part.column.replaceChildren(...table.valueColumns.map((column) => new Option(`${heading(column)}（${column.count} 個數值）`, column.index)));
  part.column.value = String(kept.index);
  part.columnField.hidden = table.valueColumns.length === 1;
  suggestTitle(kept.header);
  showColumn();
}

async function readFile(file) {
  if (file.size > LARGEST_FILE_BYTES) return say(`這個檔案太大，不像是${what()}的資料表。`, "bad");
  try {
    part.text.value = decode(await file.arrayBuffer());
  } catch {
    return say("這個檔案讀不出來。請在試算表裡另存成 CSV 再試一次。", "bad");
  }
  read();
}

// Puts the figures on the map, beside those of the other level the map may hold. The breaks that suit the
// figures that come with the program mean nothing for others, so a map still on those goes over to natural
// breaks; a method or breaks the user chose are kept.
function apply() {
  if (!found || !Object.keys(found.values).length) return;
  const data = s.recipe.data;
  const theirs = Object.values(s.options.figures).map((figure) => figure.breaks[level()].join());
  const untouched = data.method === "manual" && theirs.includes(data.breaks.join());
  const breaks = untouched ? reclassed(data, { "data.method": "natural", "data.classes": 5 }) : {};
  const kept = Object.fromEntries(Object.entries(data.values).filter(([name]) => !counties().includes(name)));
  set({ "counties.fill": "density", "data.source": "custom", "data.values": { ...kept, ...found.values }, "data.title": part.title.value.trim(),
    "data.credit": part.credit.value.trim(), ...breaks });
  part.dialog.close();
}

/** Brings the dialog up, with the title and credit the map already has. */
export function openImporter() {
  if (part.dialog.open) return;
  part.text.value = "";
  suggested = "";
  showNote();
  part.title.value = s.recipe.data.source === "custom" ? s.recipe.data.title : "";
  part.credit.value = s.recipe.data.source === "custom" ? s.recipe.data.credit : "";
  read();
  part.dialog.showModal();
  syncActions();           // menus and keys stand down while it is up
  part.text.focus();
}

export function bindImporter() {
  $("import-file").addEventListener("click", () => {
    tellHost("choosing", { what: "table", ask: ++s.asks }, true);      // a shell's file panel then offers tables, not maps
    part.input.click();
  });
  part.input.addEventListener("change", () => { const [file] = part.input.files; if (file) readFile(file); part.input.value = ""; });
  $("import-blank").addEventListener("click", () =>
    download(new Blob([blankTable(counties(), what())], { type: "text/csv" }), `${what()}資料表.csv`));
  part.text.addEventListener("input", read);
  part.column.addEventListener("change", () => {
    suggestTitle(table.valueColumns.find((one) => one.index === Number(part.column.value))?.header);
    showColumn();
  });
  part.apply.addEventListener("click", apply);
  wireDialog(part.dialog, { closers: [$("import-cancel")] });
}
