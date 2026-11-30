// Colouring the counties by figures: the program's own or the user's, and how they are divided into classes.

const TABLE = "縣市\t國小校數\t國中校數\n台北市\t152\t61\n新北市\t215\t65\n桃園\t190\t60\n臺中市\t236\t73\n高雄市\t242\t80\n新竹\t33\t13\n東京都\t99\t9\n臺南市\t—\t59";
const dataField = (label) => fieldOf(group("縣市"), label);
HTMLInputElement.prototype.click = function click() { if (this.type !== "file") HTMLElement.prototype.click.call(this); };      // no file panel in a test

test("the density map starts on the breaks it always had", async () => {
  await start("density");
  const recipe = await recipeNow();
  equal([recipe.data.source, recipe.data.method, recipe.data.breaks], ["density", "manual", [200, 500, 1000, 2000]], "the recipe");
  equal(dataField("分界值（分成 5 級）").value, "200, 500, 1000, 2000", "the breaks shown");
});

test("a method works the breaks out, and says what they are", async () => {
  choose(dataField("分級方法"), "natural");
  await drawn();
  const shown = await until(() => group("縣市").querySelector(".breaks-shown")?.textContent, "the breaks to be shown");
  check(/^分界值：[\d,、.]+$/.test(shown), shown);
  choose(dataField("分成幾級"), "7");
  await drawn();
  const recipe = await recipeNow();
  equal([recipe.data.method, recipe.data.classes], ["natural", 7], "the recipe");
  equal(group("縣市").querySelector(".breaks-shown").textContent.split("、").length, 6, "seven classes have six breaks");
  for (const method of ["quantile", "equal"]) {
    choose(dataField("分級方法"), method);
    await drawn();
    check(group("縣市").querySelector(".breaks-shown"), `${method} shows its breaks`);
  }
});

test("going over to breaks of one's own starts from the ones on screen, and they can be typed", async () => {
  const before = group("縣市").querySelector(".breaks-shown").textContent.replace("分界值：", "").split("、").map((text) => Number(text.replace(/,/g, "")));
  choose(dataField("分級方法"), "manual");
  await drawn();
  equal((await recipeNow()).data.breaks, before, "the breaks the method had worked out");
  const box = fieldOf(group("縣市"), `分界值（分成 ${before.length + 1} 級）`);
  choose(box, "1000， 300 、300");
  await drawn();
  const recipe = await recipeNow();
  equal([recipe.data.breaks, recipe.data.classes], [[300, 1000], 3], "sorted, once each, and three classes");
  choose(fieldOf(group("縣市"), "分界值（分成 3 級）"), "很多");
  await sleep(400);
  check(!group("縣市").querySelector(".field-problem").hidden, "nonsense is pointed out");
  equal((await recipeNow()).data.breaks, [300, 1000], "and changes nothing");
});

test("asking for one's own figures before there are any brings up the import, and backing out changes nothing", async () => {
  choose(dataField("用什麼資料上色"), "custom");
  check($("importer").open, "the import dialog");
  equal(dataField("用什麼資料上色").value, "density", "the choice waits for the figures");
  // The table's box has the cursor: Undo is there for the typing, and nothing else may be done meanwhile.
  await canBe({ save: false, undo: true, settings: false });
  $("import-cancel").click();
  check(!$("importer").open, "closed");
  await canBe({ save: true });
  equal((await recipeNow()).data.source, "density", "the map is as it was");
});

test("a table pasted in is read, with what cannot be used pointed out", async () => {
  choose(dataField("用什麼資料上色"), "custom");
  choose($("import-text"), "這不是表格", "input");
  check($("import-summary").textContent.includes("找不到縣市名稱") && $("import-apply").disabled, "no counties, nothing to apply");
  choose($("import-text"), TABLE, "input");
  equal($("import-summary").textContent, "讀到 5 個縣市的數值。", "what was read");
  check(!$("import-column-field").hidden && $("import-column").options.length === 2, "two columns of figures to choose from");
  equal($("import-title").value, "國小校數", "the heading becomes the legend's title");
  const problems = $("import-problems").textContent;
  check(problems.includes("東京都") && problems.includes("新竹"), `names that are no county: ${problems}`);
  check(problems.includes("有名稱、但那一格不是數字：臺南市"), `a county whose cell is no number is named: ${problems}`);
  choose($("import-column"), "2");
  equal([$("import-summary").textContent, $("import-title").value], ["讀到 6 個縣市的數值。", "國中校數"], "the other column");
  choose($("import-column"), "1");
});

// The Edit menu's Undo is the only way to take back typing in the shell: it was off while the import was up.
test("Undo in the import takes back the typing", async () => {
  const box = $("import-title");
  box.focus();
  box.select();
  document.execCommand("insertText", false, "打錯的標題");
  equal(box.value, "打錯的標題", "typed");
  await canBe({ undo: true });
  window.chalkmapEditor.run("undo");
  equal(box.value, "國小校數", "the typing is undone");
  check($("importer").open, "the import is still up");
});

test("applied, the figures are the map's, with their title and credit, on the breaks the user had set", async () => {
  $("import-title").value = "國小校數（所）";
  $("import-credit").value = "教育部統計處";
  $("import-apply").click();
  check(!$("importer").open, "the dialog closes");
  await drawn();
  const recipe = await recipeNow();
  equal(recipe.data.values, { "臺北市": 152, "新北市": 215, "桃園市": 190, "臺中市": 236, "高雄市": 242 }, "the figures by county");
  equal([recipe.data.source, recipe.data.title, recipe.data.credit, recipe.data.method, recipe.counties.fill], ["custom", "國小校數（所）", "教育部統計處", "manual", "density"], "the rest");
  check(group("縣市").textContent.includes("已匯入 5 個縣市的數值"), "the inspector says how many");
  check(group("縣市").textContent.includes("沒有資料：") && group("縣市").textContent.includes("臺南市"), "and which counties have none");
  await canBe({ undo: true });
});

test("a map still on the density breaks goes over to natural breaks when new figures come in", async () => {
  // The map above was on breaks of the user's own (300 and 1,000), so it kept them. Back on the density breaks, new figures change the method.
  choose(fieldOf(group("縣市"), "分界值（分成 3 級）"), "200, 500, 1000, 2000");
  await drawn();
  group("縣市").querySelector(".data-line button").click();
  check($("importer").open, "the import again");
  equal([$("import-title").value, $("import-credit").value], ["國小校數（所）", "教育部統計處"], "with the title and credit the map has");
  choose($("import-text"), "臺北市,1\n新北市,2\n基隆市,3\n宜蘭縣,4", "input");
  $("import-apply").click();
  await drawn();
  const recipe = await recipeNow();
  equal([recipe.data.method, recipe.data.classes, Object.keys(recipe.data.values).length], ["natural", 5, 4], "the density breaks give way to natural breaks");
});

test("a CSV file saved in Big5 is read", async () => {
  group("縣市").querySelector(".data-line button").click();
  const big5 = new Uint8Array([0xBB, 0x4F, 0xA5, 0x5F, 0xA5, 0xAB, 0x2C, 0x37, 0x37]);      // 臺北市,77
  const files = new DataTransfer();
  files.items.add(new File([big5], "big5.csv", { type: "text/csv" }));
  $("import-input").files = files.files;
  $("import-input").dispatchEvent(new Event("change", { bubbles: true }));
  await until(() => $("import-summary").textContent === "讀到 1 個縣市的數值。", "the file to be read");
  equal($("import-text").value, "臺北市,77", "decoded");
  const asked = heard.filter((news) => news.kind === "choosing").length;
  $("import-file").click();
  await until(() => heard.filter((news) => news.kind === "choosing").length === asked + 1, "the shell to be told a table is wanted");
  equal(heard.filter((news) => news.kind === "choosing").slice(-1)[0].what, "table", "what kind of file");
  $("import-cancel").click();
});

test("the blank table names every county", async () => {
  group("縣市").querySelector(".data-line button").click();
  const before = saved.length;
  $("import-blank").click();
  equal([saved.length, saved[before].name, saved[before].type], [before + 1, "縣市資料表.csv", "text/csv"], "handed over as a CSV");
  $("import-cancel").click();
});

test("back on the program's own figures, the user's are kept for another time", async () => {
  choose(dataField("用什麼資料上色"), "density");
  await drawn();
  const recipe = await recipeNow();
  equal([recipe.data.source, Object.keys(recipe.data.values).length], ["density", 4], "the source, and the figures still held");
  choose(dataField("用什麼資料上色"), "custom");
  await drawn();
  check(!$("importer").open, "with figures already there, no import is asked for");
});

// A table of townships pasted while the map is drawn by county (or the other way round) is recognised, and the
// map can be drawn by its level from the import itself.
test("townships pasted into a map drawn by county are recognised, and the map can go over to them there", async () => {
  equal(dataField("畫到哪一層").value, "county", "drawn by county");
  $("rail").querySelector('[data-tab="layers"]').click();
  $("add-layer").click();
  $("library-table").click();
  check($("importer").open, "the import");
  choose($("import-text"), "新北市八里區,157\n新北市平溪區,471\n臺北市中正區,346", "input");
  check($("import-summary").textContent.includes("這是鄉鎮市區的資料"), `said what the table is: ${$("import-summary").textContent}`);
  $("import-summary").querySelector(".import-switch").click();
  await until(() => dataField("畫到哪一層")?.value === "town", "the map to be drawn by township");
  equal($("import-summary").textContent, "讀到 3 個鄉鎮市區的數值。", "and the table read for it");
  check($("import-note").textContent.startsWith("每一列一個鄉鎮市區"), "the note follows");
  $("import-cancel").click();
  choose(dataField("畫到哪一層"), "county");
  await drawn();
});
