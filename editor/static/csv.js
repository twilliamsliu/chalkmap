// Figures for the counties (or townships) out of a table someone else made: a CSV file saved from a spreadsheet, or cells
// copied out of one. Nothing here touches the page; import.js shows what these find.

const BOM = "﻿";
const FULL_WIDTH_DIGITS = /[０-９．－，]/g;
const LARGEST = 1e15;                          // as the server takes it (geomaps/recipe.py VALUE_MAX)
const OLD_NAMES = { "桃園縣": "桃園市" };       // a table made before 2014

/** The text of a file's bytes. Spreadsheets on Windows still save CSV in Big5 unless told otherwise.
 * @param {ArrayBuffer} bytes
 * @returns {string} */
export function decode(bytes) {
  const [first, second] = new Uint8Array(bytes, 0, Math.min(2, bytes.byteLength));
  if (first === 0xFF && second === 0xFE) return new TextDecoder("utf-16le").decode(bytes).replace(BOM, "");      // "Unicode Text" from a spreadsheet
  if (first === 0xFE && second === 0xFF) return new TextDecoder("utf-16be").decode(bytes).replace(BOM, "");
  try {
    return new TextDecoder("utf-8", { fatal: true }).decode(bytes).replace(BOM, "");
  } catch {
    return new TextDecoder("big5").decode(bytes);
  }
}

/** The rows of a table written as text: cells apart by tabs (copied cells) or commas (a CSV file), with
 * quotes around a cell that holds the separator or a line break. Rows with nothing in them are left out.
 * @param {string} text
 * @returns {string[][]} */
export function parseTable(text) {
  const clean = text.replace(BOM, "").replace(/\r\n?/g, "\n");
  const separator = clean.includes("\t") ? "\t" : clean.split("\n", 1)[0].includes(";") && !clean.split("\n", 1)[0].includes(",") ? ";" : ",";
  const rows = [];
  let row = [];
  let cell = "";
  let quoted = false;
  for (let at = 0; at < clean.length; at += 1) {
    const char = clean[at];
    if (quoted) {
      if (char === '"' && clean[at + 1] === '"') { cell += '"'; at += 1; }
      else if (char === '"') quoted = false;
      else cell += char;
    } else if (char === '"' && cell === "") quoted = true;
    else if (char === separator) { row.push(cell); cell = ""; }
    else if (char === "\n") { row.push(cell); rows.push(row); row = []; cell = ""; }
    else cell += char;
  }
  if (cell !== "" || row.length) { row.push(cell); rows.push(row); }
  return rows.map((cells) => cells.map((value) => value.trim())).filter((cells) => cells.some((value) => value !== ""));
}

/** A cell as a number: "1,234.5", "12%", "１２３" and " 7 " are numbers; "", "—" and "約 30" are not. Commas are
 * taken only where thousands are separated: "1,5" could be one and a half or fifteen, so it is no number
 * here, and the dialog says the cell could not be used. Nor is anything too large for a map to be drawn from.
 * @param {string} cell
 * @returns {number | null} */
export function toNumber(cell) {
  const plain = String(cell).replace(FULL_WIDTH_DIGITS, (char) => String.fromCharCode(char.charCodeAt(0) - 0xFEE0)).trim().replace(/\s*%$/, "");
  const grouped = /^[-+]?\d{1,3}(,\d{3})+(\.\d*)?$/.test(plain);
  const digits = grouped ? plain.replace(/,/g, "") : plain;
  if (!/^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$/.test(digits)) return null;
  const value = Number(digits);
  return Number.isFinite(value) && Math.abs(value) <= LARGEST ? value : null;
}

/** The county (or township) a name in a table means: "台北市", "臺北" and " 臺北市 " are all 臺北市, and
 * "台北市 中正區" and "臺北市中正區" are the same township. A name that ends only one of them stands for it
 * ("板橋區" is 新北市板橋區, "南市" 臺南市). A name that could be two ("新竹", "中正區") is none.
 * @param {string} name
 * @param {string[]} counties every county's (or township's) full name
 * @returns {string | null} */
export function matchCounty(name, counties) {
  const plain = String(name).replace(/[\s　]/g, "").replace(/台/g, "臺");
  if (!plain) return null;
  if (counties.includes(plain)) return plain;
  if (Object.hasOwn(OLD_NAMES, plain) && counties.includes(OLD_NAMES[plain])) return OLD_NAMES[plain];
  const begun = counties.filter((county) => county.length === plain.length + 1 && county.startsWith(plain));
  if (begun.length === 1) return begun[0];
  const ended = plain.length >= 2 ? counties.filter((county) => county.endsWith(plain)) : [];
  return ended.length === 1 ? ended[0] : null;
}

/** A table that names a township in two cells, its county's and its own, with the two put in one cell, so
 * the township is found by its full name. Other tables come back as they are.
 * @param {string[][]} rows
 * @param {string[]} counties every county's name
 * @param {string[]} towns every township's full name
 * @returns {string[][]} */
export function joinPlaces(rows, counties, towns) {
  const width = Math.max(0, ...rows.map((row) => row.length));
  const pairs = Array.from({ length: Math.max(width - 1, 0) }, (_, column) =>
    rows.filter((row) => matchCounty(row[column] ?? "", counties) && matchCounty(`${row[column]}${row[column + 1] ?? ""}`, towns)).length);
  const most = Math.max(0, ...pairs);
  if (!most) return rows;
  const column = pairs.indexOf(most);
  return rows.map((row) => [...row.slice(0, column), `${row[column] ?? ""}${row[column + 1] ?? ""}`, ...row.slice(column + 2)]);
}

/** What a table holds: which column names the counties, and which columns hold figures for them.
 * @param {string[][]} rows
 * @param {string[]} counties
 * @returns {{nameColumn: number, valueColumns: {index: number, header: string, count: number}[]}} nameColumn is -1 when no column names counties */
export function readTable(rows, counties) {
  const width = Math.max(0, ...rows.map((row) => row.length));
  const named = Array.from({ length: width }, (_, column) => rows.filter((row) => matchCounty(row[column] ?? "", counties)).length);
  const most = Math.max(0, ...named);
  if (!most) return { nameColumn: -1, valueColumns: [] };
  const nameColumn = named.indexOf(most);
  const body = rows.filter((row) => matchCounty(row[nameColumn] ?? "", counties));
  const header = rows[rows.indexOf(body[0]) - 1];          // the row just above the first county: a title line may stand above that
  const valueColumns = [];
  for (let column = 0; column < width; column += 1) {
    if (column === nameColumn) continue;
    const count = body.filter((row) => toNumber(row[column] ?? "") !== null).length;
    if (count) valueColumns.push({ index: column, header: header?.[column] ?? "", count });
  }
  return { nameColumn, valueColumns };
}

/** The figures of one column, by county, and what could not be used.
 * @param {string[][]} rows
 * @param {number} nameColumn
 * @param {number} valueColumn
 * @param {string[]} counties
 * @returns {{values: Record<string, number>, unknown: string[], blank: string[], repeated: string[], missing: string[]}}
 *   unknown: names that are no county; blank: counties whose cell is not a number; repeated: counties named more
 *   than once (the first figure is kept); missing: counties the table does not name or gives no number for */
export function figures(rows, nameColumn, valueColumn, counties) {
  const values = {};
  const [unknown, blank, repeated] = [[], [], []];
  const begins = rows.findIndex((row) => matchCounty(row[nameColumn] ?? "", counties));
  rows.forEach((row, at) => {
    const name = row[nameColumn] ?? "";
    const county = matchCounty(name, counties);
    if (!county) {
      if (name && at > begins && toNumber(row[valueColumn] ?? "") !== null) unknown.push(name);      // above the first county is the heading
      return;
    }
    const value = toNumber(row[valueColumn] ?? "");
    if (value === null) blank.push(county);
    else if (Object.hasOwn(values, county)) repeated.push(county);
    else values[county] = value;
  });
  return { values, unknown, blank, repeated, missing: counties.filter((county) => !Object.hasOwn(values, county)) };
}

/** A table with every county's (or township's) name and an empty column, for filling in a spreadsheet. With
 * the mark a spreadsheet needs to read it as UTF-8.
 * @param {string[]} counties
 * @param {string} heading what the names are: 縣市, 鄉鎮市區
 * @returns {string} */
export const blankTable = (counties, heading = "縣市") => `${BOM}${heading},數值\r\n${counties.map((county) => `${county},`).join("\r\n")}\r\n`;
