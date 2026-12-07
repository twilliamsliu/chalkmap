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

test("layers come from the library, in the order they are listed, and can be hidden, moved and taken away", async () => {
  $("rail").querySelector('[data-tab="layers"]').click();
  addLayer("highway");
  await drawn();
  addLayer("national_park");
  await drawn();
  let recipe = await recipeNow();
  equal([recipe.layers, recipe.overlays], [["counties", "highway", "national_park"], ["national_park", "highway"]], "listed as added, drawn by the catalogue");
  equal([...document.querySelectorAll("#controls .layer-card")].map((c) => c.dataset.layer), ["national_park", "highway", "counties"], "the top of the map first");
  $("add-layer").click();
  check(document.querySelector('#library [data-layer="highway"]').disabled, "one on the map is not offered again");
  $("library-close").click();
  layerTool("highway", "up").click();
  await drawn();
  equal((await recipeNow()).layers, ["counties", "national_park", "highway"], "moved up");
  layerTool("highway", "eye").click();
  await drawn();
  recipe = await recipeNow();
  equal([recipe.hidden, recipe.overlays], [["highway"], ["national_park"]], "hidden, not drawn, still listed");
  layerTool("highway", "remove").click();
  const ask = document.querySelector('#controls [data-layer="highway"] .layer-confirm');
  check(ask && ask.querySelector('[data-confirm="remove"]') && ask.textContent.includes("還原"), "asked first, saying Undo brings it back");
  ask.querySelector('[data-confirm="cancel"]').click();
  check(!document.querySelector(".layer-confirm"), "Cancel keeps it");
  equal((await recipeNow()).layers.includes("highway"), true, "still on the map");
  layerTool("highway", "remove").click();
  document.querySelector('#controls [data-layer="highway"] [data-confirm="remove"]').click();
  await drawn();
  recipe = await recipeNow();
  equal([recipe.layers, recipe.hidden], [["counties", "national_park"], []], "taken away");
  check(!layerTool("counties", "remove") && layerTool("counties", "up").disabled, "the base stays");
});

// Dragging by the grip: the card goes where it is let go, in one change and one drawing; Escape calls it off.
test("a layer dragged by its grip goes where it is let go, in one change; Escape calls a drag off", async () => {
  addLayer("highway");
  await drawn();
  addLayer("railway");
  await drawn();
  equal((await recipeNow()).layers, ["counties", "national_park", "highway", "railway"], "before");
  const cardOf = (id) => document.querySelector(`#controls .layer-card[data-layer="${id}"]`);
  const pointer = (type, target, y) => target.dispatchEvent(new PointerEvent(type, { bubbles: true, cancelable: true, pointerId: 7, button: 0, clientY: y, clientX: 10 }));
  const drag = (id, belowId, finish = "pointerup") => {
    const grip = cardOf(id).querySelector(".layer-grip");
    const from = grip.getBoundingClientRect();
    const to = cardOf(belowId).getBoundingClientRect();
    pointer("pointerdown", grip, from.top + 2);
    pointer("pointermove", grip, from.top + 12);
    pointer("pointermove", grip, to.top + 3);
    check(cardOf(id).classList.contains("layer-dragging") && document.querySelector(".layer-drop-line"), "the card is on its way, with the line");
    if (finish === "Escape") press("Escape"); else pointer(finish, grip, to.top + 3);
  };
  const before = requests.filter((r) => r.path === "/api/render").length;
  drag("railway", "counties");
  await drawn();
  equal((await recipeNow()).layers, ["counties", "railway", "national_park", "highway"], "the top layer to the bottom, at once");
  equal(requests.filter((r) => r.path === "/api/render").length - before, 1, "drawn once");
  check(!document.querySelector(".layer-drop-line") && !document.querySelector(".layer-dragging"), "nothing of the drag is left");
  $("undo").click();
  await drawn();
  equal((await recipeNow()).layers, ["counties", "national_park", "highway", "railway"], "one Undo takes it back");
  drag("national_park", "railway", "Escape");
  check(!document.querySelector(".layer-drop-line"), "Escape: the line goes");
  await sleep(400);
  equal((await recipeNow()).layers, ["counties", "national_park", "highway", "railway"], "and nothing moved");
  check(!cardOf("counties").querySelector(".layer-grip:not(.layer-grip-none)"), "the base has no grip");
  for (const id of ["railway", "highway"]) {
    layerTool(id, "remove").click();
    document.querySelector(`#controls [data-layer="${id}"] [data-confirm="remove"]`).click();
    await drawn();
  }
});

test("the library opens with its list in hand, room round each card for the ring, and says which way it has more", async () => {
  $("add-layer").click();
  const list = $("library-sections");
  check(document.activeElement === list, `the list has the focus, not ${document.activeElement?.textContent}`);
  const box = list.getBoundingClientRect();
  const first = list.querySelector(".library-item").getBoundingClientRect();
  check(first.top - box.top >= 4 && first.left - box.left >= 4, `the first card's ring fits: ${first.top - box.top}, ${first.left - box.left}`);
  const fits = list.scrollHeight <= list.clientHeight;
  equal(list.dataset.more, fits ? "" : "below", "at the top");
  if (!fits) {
    list.scrollTop = list.scrollHeight;
    await until(() => list.dataset.more === "above", "the fade to move up");
  }
  const done = $("library-close").getBoundingClientRect();
  check(done.right > $("library").getBoundingClientRect().right - 40, "關閉 sits on the right");
  $("library-close").click();
});

test("a climate map comes from the library and takes the place of the figures", async () => {
  addLayer("climate");
  await drawn();
  choose(fieldOf(group("氣候分布圖"), "畫什麼"), "temp");
  await drawn();
  const recipe = await recipeNow();
  equal(recipe.climate, { show: true, element: "temp" }, "the recipe");
  addLayer("relief");
  await drawn();
  check(group("地形暈渲"), "shaded relief has its own layer");
});

test("shaded relief is lit, shaded, stretched and as fine as chosen, each detail saying how fine it is here", async () => {
  const card = () => group("地形暈渲");
  if (!card()) {                             // on its own: the test before may not have added it
    addLayer("relief");
    await drawn();
  }
  if (!PAGE_TEST_DATA.elevation) {           // no elevation model here (an automatic build): the card asks for it instead
    check(card()?.querySelector(".layer-missing, .group-action") || card()?.textContent.includes("安裝"), "the card asks for the elevation model");
    return;
  }
  choose(fieldOf(card(), "光源方向"), "ne");
  await drawn();
  choose(fieldOf(card(), "陰影強度"), "strong");
  await drawn();
  choose(fieldOf(card(), "垂直誇大"), "5");
  await drawn();
  choose(fieldOf(card(), "精細度"), "fine");
  await drawn();
  const recipe = await recipeNow();
  equal(recipe.relief, { show: true, light: "ne", strength: "strong", exaggeration: 5, detail: "fine" }, "the recipe");
  const details = [...fieldOf(card(), "精細度").options].map((o) => o.textContent);
  check(details.every((words) => /（[\d,]+ 公尺/.test(words)), `each detail says how fine: ${details.join(" / ")}`);
  check(card().querySelector(".group-title").textContent.includes("東北光"), "the heading says where the light is from");
});

test("climate charts are drawn beside the stations chosen", async () => {
  addLayer("stations");
  await drawn();
  equal((await recipeNow()).stations.show, true, "on");
  check(group("測站氣候圖").querySelector(".group-title").textContent.includes("8 站"), "eight stations to start with");
});

test("a file of one's own is read into layers, a point layer and a line layer, each with its look", async () => {
  const kml = `<?xml version="1.0"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document>
    <Placemark><name>台北101</name><Point><coordinates>121.5645,25.0340,0</coordinates></Point></Placemark>
    <Placemark><name>路線</name><LineString><coordinates>121.56,25.03 121.44,25.17</coordinates></LineString></Placemark></Document></kml>`;
  $("add-layer").click();
  const input = $("library-input");
  const transfer = new DataTransfer();
  transfer.items.add(new File([kml], "校外教學.kml", { type: "application/vnd.google-earth.kml+xml" }));
  input.files = transfer.files;
  input.dispatchEvent(new Event("change"));
  await until(() => !$("library").open, "the file to be read");
  await drawn();
  const recipe = await recipeNow();
  equal(recipe.files.map((f) => [f.name, f.shape, f.geojson.features.length]), [["校外教學（點）", "point", 1], ["校外教學（線）", "line", 1]], "two layers");
  check(recipe.files[0].colour !== recipe.files[1].colour, "told apart by colour");
  check(recipe.layers.slice(-2).every((id) => id.startsWith("file:")), "on top of the map");
  choose(fieldOf(group("校外教學（點）"), "在圖上標示"), "名稱");
  await drawn();
  equal((await recipeNow()).files[0].labels, "名稱", "named on the map");
});

test("counties are coloured by hand in groups: a preset, a county moved, a group added, renamed and taken away", async () => {
  choose(dataField("畫到哪一層"), "county");
  await drawn();
  choose(dataField("底色"), "groups");
  await drawn();
  let recipe = await recipeNow();
  equal([recipe.counties.fill, recipe.counties.groups.length, recipe.counties.groups[0].members], ["groups", 1, []], "one empty group to start");
  const preset = [...group("縣市").querySelectorAll("select")].find((s) => s.options[0]?.textContent === "套用預設分區⋯");
  choose(preset, "0");
  await drawn();
  recipe = await recipeNow();
  equal(recipe.counties.groups.map((g) => g.name), ["北部", "中部", "南部", "東部", "離島"], "the five regions");
  check(spot("圖例"), "the legend lists them");
  const card = (index) => group("縣市").querySelector(`.group-card[data-group="${index}"]`);
  const chip = (index, name) => [...card(index).querySelectorAll(".chip")].find((c) => c.textContent === name);
  check(chip(1, "臺北市").classList.contains("chip-elsewhere"), "a county in another group is marked so");
  chip(1, "臺北市").click();
  await drawn();
  recipe = await recipeNow();
  check(recipe.counties.groups[1].members.includes("臺北市") && !recipe.counties.groups[0].members.includes("臺北市"), "moved from the north to the centre");
  check(chip(1, "臺北市").getAttribute("aria-pressed") === "true", "pressed in its new group");
  const name = card(0).querySelector('input[type="text"]');
  choose(name, "北臺灣");
  await drawn();
  equal((await recipeNow()).counties.groups[0].name, "北臺灣", "renamed");
  [...card(4).querySelectorAll("button")].find((b) => b.textContent === "拿掉").click();
  await drawn();
  equal((await recipeNow()).counties.groups.length, 4, "taken away");
  [...group("縣市").querySelectorAll("button")].find((b) => b.textContent === "＋ 加一組").click();
  await drawn();
  equal((await recipeNow()).counties.groups.at(-1).name, "第 5 組", "added");
  choose(dataField("底色"), "density");
  await drawn();
  equal((await recipeNow()).counties.groups.length, 5, "kept for when they are wanted again");
});

test("a layer's settings fold away and out from its name; a new layer comes unfolded, the rest stay as left", async () => {
  $("rail").querySelector('[data-tab="layers"]').click();
  const fold = (id) => document.querySelector(`#controls [data-layer="${id}"] .layer-fold`);
  const body = (id) => document.querySelector(`#controls [data-layer="${id}"] .group-body`);
  check(fold("counties").getAttribute("aria-expanded") === "true" && !body("counties").hidden, "the base starts unfolded");
  fold("counties").click();
  check(body("counties").hidden && fold("counties").getAttribute("aria-expanded") === "false", "folded away");
  addLayer("railway");
  await drawn();
  check(fold("railway").getAttribute("aria-expanded") === "true", "a layer just added is unfolded");
  check(body("counties").hidden, "the base stays folded across the redrawing");
  fold("railway").click();
  check(body("railway").hidden, "folded");
  layerTool("railway", "down").click();
  await drawn();
  check(body("railway").hidden && body("counties").hidden, "folded still after a move");
  check(!document.querySelector("#controls .layer-fold .layer-tools"), "the tools sit beside the name, not in its button");
  fold("counties").click();
  check(!body("counties").hidden, "unfolded again");
});
