// The layers added in the batch of 2026-11-28: townships, the figures that come with the program, importing
// figures by township, the overlays, shaded relief's switch and the climate maps.

const dataField = (label) => fieldOf(group("縣市"), label);
HTMLInputElement.prototype.click = function click() { if (this.type !== "file") HTMLElement.prototype.click.call(this); };      // no file panel in a test

test("a map by township takes the township breaks, and its title follows while it is the one given", async () => {
  await start("density");
  choose(dataField("畫到哪一層"), "town");
  await drawn();
  const recipe = await recipeNow();
  equal([recipe.counties.level, recipe.title, recipe.data.breaks], ["town", "臺灣各鄉鎮市區人口密度", [100, 500, 2000, 10000]], "the recipe");
  check(group("縣市").querySelector(".group-title").textContent.includes("鄉鎮市區"), "the group says so");
  check(![...dataField("鄉鎮市區名稱").options].some((o) => o.value === "number"), "townships are not numbered");
});

test("the aging index is a figure of its own, with its own breaks and title", async () => {
  choose(dataField("用什麼資料上色"), "aging");
  await drawn();
  const recipe = await recipeNow();
  equal([recipe.data.source, recipe.title, recipe.data.breaks], ["aging", "臺灣各鄉鎮市區老化指數", [100, 150, 200, 300]], "the recipe");
  equal(dataField("圖例標題").placeholder, "老化指數（65 歲以上人口 ÷ 0–14 歲人口 × 100）", "the legend's title");
  choose(dataField("畫到哪一層"), "county");
  await drawn();
  equal((await recipeNow()).data.breaks, [120, 160, 200, 240], "back by county, the county breaks");
  choose(dataField("畫到哪一層"), "town");
  await drawn();
});

test("breaks the user typed stay when the map changes level", async () => {
  choose(dataField("分界值（分成 5 級）"), "150, 250");
  await drawn();
  choose(dataField("畫到哪一層"), "county");
  await drawn();
  equal((await recipeNow()).data.breaks, [150, 250], "the user's own");
  choose(dataField("畫到哪一層"), "town");
  await drawn();
});

test("figures by township are read from a county and a township in two cells", async () => {
  choose(dataField("用什麼資料上色"), "custom");
  check($("importer").open, "the import dialog");
  check($("import-note").textContent.includes("鄉鎮市區"), "it asks for townships");
  choose($("import-text"), "縣市\t鄉鎮市區\t人數\n台北市\t中正區\t5\n基隆市\t中正區\t7\n\t板橋區\t9", "input");
  check($("import-summary").textContent.startsWith("讀到 3 個鄉鎮市區的數值"), $("import-summary").textContent);
  $("import-apply").click();
  await drawn();
  const recipe = await recipeNow();
  equal(recipe.data.values, { "臺北市中正區": 5, "基隆市中正區": 7, "新北市板橋區": 9 }, "the figures, by full name");
  choose(dataField("用什麼資料上色"), "density");
  await drawn();
});

test("overlays are switched on in their groups and credited under the map", async () => {
  $("rail").querySelector('[data-tab="layers"]').click();
  labelled("國道", group("交通")).click();
  labelled("國家公園", group("自然保育")).click();
  await drawn();
  const recipe = await recipeNow();
  equal(recipe.overlays, ["national_park", "highway"], "in the catalogue's order");
  check(group("交通").querySelector(".group-title").textContent.includes("1 項"), "the group counts them");
});

test("a climate map takes the place of the figures, and shaded relief waits for the elevation model", async () => {
  labelled("顯示氣候分布圖", group("氣候")).click();
  await drawn();
  choose(fieldOf(group("氣候"), "畫什麼"), "temp");
  await drawn();
  const recipe = await recipeNow();
  equal(recipe.climate, { show: true, element: "temp" }, "the recipe");
  check(labelled("地形陰影（光從西北照來，印出來有立體感）", group("等高線")), "the relief switch is beside the contours");
});

test("climate charts are drawn beside the stations chosen", async () => {
  labelled("顯示測站氣候圖", group("測站氣候圖")).click();
  await drawn();
  equal((await recipeNow()).stations.show, true, "on");
  check(group("測站氣候圖").querySelector(".group-title").textContent.includes("8 站"), "eight stations to start with");
});
