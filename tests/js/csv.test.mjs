import test from "node:test";
import assert from "node:assert/strict";
import { decode, parseTable, toNumber, matchCounty, readTable, figures, blankTable, joinPlaces } from "../../editor/static/csv.js";

const COUNTIES = ["臺北市", "新北市", "桃園市", "新竹市", "新竹縣", "嘉義市", "嘉義縣", "高雄市", "連江縣"];

test("a CSV file's rows and cells come apart, with quotes, line ends and empty rows handled", () => {
  assert.deepEqual(parseTable('縣市,人口\r\n臺北市,"2,500,000"\r\n\r\n"新北市","4,000,000"\n'), [["縣市", "人口"], ["臺北市", "2,500,000"], ["新北市", "4,000,000"]]);
  assert.deepEqual(parseTable('a,"he said ""hi""",c'), [["a", 'he said "hi"', "c"]]);
  assert.deepEqual(parseTable('a,"two\nlines",c'), [["a", "two\nlines", "c"]]);
  assert.deepEqual(parseTable("﻿縣市,數值\n臺北市,1"), [["縣市", "數值"], ["臺北市", "1"]]);
  assert.deepEqual(parseTable(""), []);
});

test("cells copied from a spreadsheet are apart by tabs, and may hold commas", () => {
  assert.deepEqual(parseTable("臺北市\t2,500,000\n新北市\t4,000,000"), [["臺北市", "2,500,000"], ["新北市", "4,000,000"]]);
});

test("a table with semicolons between its cells is read too", () => {
  assert.deepEqual(parseTable("縣市;數值\n臺北市;12"), [["縣市", "數值"], ["臺北市", "12"]]);
});

test("numbers are read as people write them, and what is not a number is not one", () => {
  assert.deepEqual(["1,234.5", " 7 ", "12%", "12 %", "-3.5", "１，２３４", "1e3", ".5", "0", "+5", "12.", "1,234,567"].map(toNumber),
    [1234.5, 7, 12, 12, -3.5, 1234, 1000, 0.5, 0, 5, 12, 1234567]);
  assert.deepEqual(["", "—", "約 30", "12人", "N/A", "1.2.3", "Infinity", "(12)"].map(toNumber), [null, null, null, null, null, null, null, null]);
});

test("a comma that is not between thousands, or a space inside, makes a cell no number rather than a wrong one", () => {
  assert.deepEqual(["1,5", "1,23", "1.234,5", "1,2,3", "3 5", "1 234", "12,34.5", ",5"].map(toNumber), [null, null, null, null, null, null, null, null]);
});

test("a figure too large for a map to be drawn from is no number here either", () => {
  assert.equal(toNumber("12345678901234567"), null);
  assert.equal(toNumber("1000000000000000"), 1e15);
});

test("the headings are the row just above the counties, whatever stands above that", () => {
  const rows = parseTable("各縣市人口\n縣市,2020,2021\n臺北市,5,6\n新北市,7,8");
  assert.deepEqual(readTable(rows, COUNTIES).valueColumns.map((column) => column.header), ["2020", "2021"]);
});

test("a table saved as Unicode text is read", () => {
  const text = "臺北市\t9";
  const le = new Uint8Array(2 + text.length * 2);
  le.set([0xFF, 0xFE]);
  for (let at = 0; at < text.length; at += 1) { le[2 + at * 2] = text.charCodeAt(at) & 255; le[3 + at * 2] = text.charCodeAt(at) >> 8; }
  assert.equal(decode(le.buffer), text);
});

test("a county is known by its usual spellings, and a name that could be two is not guessed", () => {
  assert.equal(matchCounty("台北市", COUNTIES), "臺北市");
  assert.equal(matchCounty(" 臺北 ", COUNTIES), "臺北市");
  assert.equal(matchCounty("高雄", COUNTIES), "高雄市");
  assert.equal(matchCounty("桃園縣", COUNTIES), "桃園市");
  assert.equal(matchCounty("新竹", COUNTIES), null);
  assert.equal(matchCounty("嘉義", COUNTIES), null);
  assert.equal(matchCounty("新竹縣", COUNTIES), "新竹縣");
  assert.equal(matchCounty("東京都", COUNTIES), null);
  assert.equal(matchCounty("", COUNTIES), null);
  assert.equal(matchCounty("臺", COUNTIES), null);
});

test("the column of names and the columns of figures are found, with their headings", () => {
  const rows = parseTable("編號,縣市,人口,面積,備註\n1,台北市,2500000,271.8,首都\n2,新北市,4000000,2052.6,\n3,高雄市,2700000,2951.9,");
  assert.deepEqual(readTable(rows, COUNTIES), { nameColumn: 1, valueColumns: [
    { index: 0, header: "編號", count: 3 }, { index: 2, header: "人口", count: 3 }, { index: 3, header: "面積", count: 3 }] });
});

test("a table without a heading row, or without any county, is said to be so", () => {
  assert.deepEqual(readTable(parseTable("臺北市,5\n新北市,7"), COUNTIES), { nameColumn: 0, valueColumns: [{ index: 1, header: "", count: 2 }] });
  assert.deepEqual(readTable(parseTable("a,b\n1,2"), COUNTIES), { nameColumn: -1, valueColumns: [] });
  assert.deepEqual(readTable([], COUNTIES), { nameColumn: -1, valueColumns: [] });
});

test("the figures come out by county, and everything that could not be used is named", () => {
  const rows = parseTable("縣市,數值\n台北市,10\n新北市,—\n高雄,30\n東京都,99\n總計,139\n臺北市,11\n新竹,5");
  const found = figures(rows, 0, 1, COUNTIES);
  assert.deepEqual(found.values, { "臺北市": 10, "高雄市": 30 });
  assert.deepEqual(found.unknown, ["東京都", "總計", "新竹"]);
  assert.deepEqual(found.blank, ["新北市"]);
  assert.deepEqual(found.repeated, ["臺北市"]);
  assert.deepEqual(found.missing, ["新北市", "桃園市", "新竹市", "新竹縣", "嘉義市", "嘉義縣", "連江縣"]);
});

test("a file saved in Big5 is read as well as one in UTF-8", () => {
  const utf8 = new TextEncoder().encode("﻿臺北市,1").buffer;
  assert.equal(decode(utf8), "臺北市,1");
  const big5 = new Uint8Array([0xBB, 0x4F, 0xA5, 0x5F, 0xA5, 0xAB, 0x2C, 0x31]).buffer;      // 臺北市,1
  assert.equal(decode(big5), "臺北市,1");
});

test("the blank table names every county and opens properly in a spreadsheet", () => {
  const table = blankTable(COUNTIES);
  assert.ok(table.startsWith("﻿縣市,數值\r\n臺北市,\r\n"));
  assert.equal(parseTable(table).length, COUNTIES.length + 1);
});

const TOWNS = ["臺北市中正區", "臺北市大安區", "基隆市中正區", "新北市板橋區", "新北市永和區"];

test("a township is known by its full name, with 台 or a space in it, or by its own name where only one has it", () => {
  assert.equal(matchCounty("台北市 大安區", TOWNS), "臺北市大安區");
  assert.equal(matchCounty("板橋區", TOWNS), "新北市板橋區");
  assert.equal(matchCounty("中正區", TOWNS), null);          // 臺北市 and 基隆市 both have one
  assert.equal(matchCounty("區", TOWNS), null);
});

test("a township named in two cells, its county's and its own, is read as one name", () => {
  const rows = [["縣市", "鄉鎮市區", "人數"], ["臺北市", "中正區", "10"], ["基隆市", "中正區", "20"], ["新北市", "板橋區", "30"]];
  const joined = joinPlaces(rows, COUNTIES.concat(["基隆市"]), TOWNS);
  assert.deepEqual(joined[1], ["臺北市中正區", "10"]);
  const table = readTable(joined, TOWNS);
  assert.deepEqual(figures(joined, table.nameColumn, 1, TOWNS).values, { "臺北市中正區": 10, "基隆市中正區": 20, "新北市板橋區": 30 });
  const whole = [["鄉鎮市區", "人數"], ["臺北市大安區", "5"]];
  assert.deepEqual(joinPlaces(whole, COUNTIES, TOWNS), whole);
});

test("the blank table for townships names them under their own heading", () => {
  assert.ok(blankTable(TOWNS, "鄉鎮市區").startsWith("\ufeff鄉鎮市區,數值\r\n臺北市中正區,\r\n"));
});

test("a township named as before the 2010 and 2014 mergers, or before it was renamed, is found by its name now", async () => {
  const { matchCounty, currentName, joinPlaces } = await import("../../editor/static/csv.js");
  const towns = ["新北市板橋區", "桃園市中壢區", "臺中市豐原區", "臺南市新營區", "高雄市鳳山區", "高雄市三民區", "高雄市那瑪夏區",
    "苗栗縣頭份市", "彰化縣員林市", "臺北市中正區"];
  const counties = ["新北市", "桃園市", "臺中市", "臺南市", "高雄市", "苗栗縣", "彰化縣", "臺北市"];
  const cases = { "臺北縣板橋市": "新北市板橋區", "台北縣 板橋市": "新北市板橋區", "桃園縣中壢市": "桃園市中壢區", "臺中縣豐原市": "臺中市豐原區",
    "臺南縣新營市": "臺南市新營區", "高雄縣鳳山市": "高雄市鳳山區", "高雄縣三民鄉": "高雄市那瑪夏區", "高雄市三民鄉": "高雄市那瑪夏區",
    "苗栗縣頭份鎮": "苗栗縣頭份市", "彰化縣員林鎮": "彰化縣員林市" };
  for (const [old, now] of Object.entries(cases)) assert.equal(matchCounty(old, towns), now, old);
  assert.equal(matchCounty("高雄市三民區", towns), "高雄市三民區", "三民區 is another place, and stays itself");
  assert.equal(currentName("臺北市中正區"), "臺北市中正區", "a name of today is left alone");
  assert.equal(matchCounty("臺中縣", counties), null, "at county level 臺中縣 is not taken for 臺中市");
  const joined = joinPlaces([["縣市", "鄉鎮", "數量"], ["臺北縣", "板橋市", "1"], ["高雄縣", "三民鄉", "2"]], counties, towns);
  assert.deepEqual(joined.slice(1).map((row) => matchCounty(row[0], towns)), ["新北市板橋區", "高雄市那瑪夏區"], "in two cells too");
});
