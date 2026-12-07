// page-test: no data packs
// Adding the data sets a user downloads (geomaps/packs.py), on a computer that has none yet: the
// templates that need them, the dialog that says where to get them, adding the agencies' own zips as the
// shell hands them over, a file that is no data, removing, and a map that asks for data not added.
const RIVERS = [`${PAGE_TEST_DATA.raw}/rivers/riverpoly.zip`, `${PAGE_TEST_DATA.raw}/rivers/rivertrib.zip`];
const ADDING_PATIENCE_MS = 60000;
const RIVERS_DRAWN_PATIENCE_MS = 150000;      // the whole island's rivers are cut the first time: about half a minute, after their pictures
const card = (id) => document.querySelector(`[data-template="${id}"]`);
const packState = (id) => $("packs").querySelector(`[data-pack="${id}"]`)?.dataset.state;
const result = () => $("packs-result").textContent;
const showPack = (id) => $("packs-list").querySelector(`[data-pack="${id}"]`).click();

test("templates of data not added are locked, with no picture of it", async () => {
  await until(() => window.chalkmapEditor && card("density"), "the first screen");
  for (const id of ["rivers", "contours", "region"]) {
    equal(card(id).dataset.locked, "true", `${id} locked`);
    check(!card(id).querySelector("img"), `${id} has no picture`);
  }
  for (const id of ["density", "blank", "grey"]) equal(card(id).dataset.locked, "false", `${id} locked`);
  check(card("region").textContent.includes("地形和河川"), `the region template names both: ${card("region").textContent}`);
});

test("a locked template's Start shows where to get its data, and starts nothing", async () => {
  card("rivers").click();
  equal($("start-template").textContent, "安裝圖資⋯", "the Start button");
  check($("gallery-status").textContent.includes("河川"), "the line under the wall");
  $("start-template").click();
  await until(() => $("packs").open, "the data dialog");
  check(onGallery() && $("work").hidden, "nothing was started");
  equal([packState("elevation"), packState("rivers")], ["missing", "missing"], "both missing");
  const text = $("packs").textContent;
  for (const number of ["25781", "25780"]) check(text.includes(number), `data set ${number} is named`);
  check(result().includes("河川"), `says what was come for: ${result()}`);
  // The rivers came for are shown: our data pack's address first, then the agency's data sets.
  equal($("packs").querySelector(".pack-tab[aria-pressed=true]")?.dataset.pack, "rivers", "the rivers shown");
  const bundle = $("packs-detail").querySelector('[data-way="bundle"] .pack-address');
  check(bundle?.tagName === "BUTTON" && bundle.textContent.includes("chalkmap-pack-rivers"), "the data pack's address to copy");
  // The words to search for are buttons that copy them: the data set's name, and its number.
  showPack("elevation");
  check($("packs-detail").textContent.includes("178729"), "the elevation model's data set is named");
  const words = [...$("packs-detail").querySelectorAll('[data-pack-detail="elevation"] .pack-keywords .pack-keyword')];
  equal(words.map((w) => w.querySelector(".pack-keyword-text").textContent), ["全臺灣20公尺網格數值地形模型DTM資料", "178729"], "the elevation model's words");
  words[1].click();
  await until(() => words[1].dataset.copied, "the copy");
  equal([words[1].dataset.copied, words[1].querySelector(".pack-keyword-mark").textContent], ["true", "已複製"], "said copied");
  // The elevation model's file has its own address: a button that copies it, never a link; and a guide for when it moved.
  const direct = $("packs-detail").querySelector('[data-way="direct"] .pack-address');
  check(direct && direct.tagName === "BUTTON" && direct.textContent.includes("不分幅"), "the file's address is a copy button");
  check(!$("packs").querySelector("a[href]"), "no link to a site");
  direct.click();
  await until(() => direct.dataset.copied, "the address copied");
  $("packs-detail").querySelector(".pack-guide-open").click();
  await until(() => $("pack-guide").open, "the guide");
  const search = [...$("pack-guide-search").querySelectorAll(".pack-keyword-text")].map((b) => b.textContent);
  equal(search, ["https://data.gov.tw/dataset/178729", "全臺灣20公尺網格數值地形模型DTM資料", "178729"], "what to search for, to copy");
  check(!$("pack-guide").querySelector("a[href]") && $("pack-guide").querySelectorAll("svg.guide-picture").length === 4, "four sketches, no links");
  $("pack-guide-done").click();
  check(!$("pack-guide").open && $("packs").open, "closing the guide leaves the data dialog open");
  check(!$("packs").querySelector('[data-pack="faults"]') && !text.includes("活動斷層"), "the faults are not offered");
  card("density").click();
  equal($("start-template").textContent, "開始", "a template with its data starts as before");
});

test("the agency's river zips, handed over by the shell, unlock their template", async () => {
  window.chalkmapEditor.addData(RIVERS);
  await until(() => packState("rivers") === "ok", "the rivers to be added", ADDING_PATIENCE_MS);
  check(result().includes("已安裝河道") && result().includes("已安裝支流"), `said what was added: ${result()}`);
  await until(() => !$("wait").open, "the waiting card to go");
  equal(card("rivers").dataset.locked, "false", "the rivers template");
  equal(card("region").dataset.locked, "true", "the region template still needs the elevation model");
  check(card("rivers").querySelector("img"), "the rivers template has a picture coming");
});

// Adding waits for the engine. Here it may be drawing the rivers template's picture, asked for once the rivers
// were added (a development run draws pictures on first sight; an application comes with them): that first cut
// of the whole island's rivers takes about half a minute, more on a busy machine.
test("the same zips again are not added twice", async () => {
  window.chalkmapEditor.addData(RIVERS);
  await until(() => result().includes("已經是這一版"), "the answer", ADDING_PATIENCE_MS + RIVERS_DRAWN_PATIENCE_MS);
  equal(packState("rivers"), "ok", "still added");
});

test("a file that is no data is told about, and nothing changes", async () => {
  window.chalkmapEditor.addData([`${PAGE_TEST_DATA.repo}/README.md`]);
  await until(() => result().includes("不是能安裝的圖資"), "the problem", ADDING_PATIENCE_MS);
  equal(packState("rivers"), "ok", "the rivers stay");
});

test("adding called off says what the server says went in before", async () => {
  const words = "已取消。取消前已安裝河道，其餘維持原狀";
  rules = [{ path: "/api/packs/add", respond: () => answer(409, { error: words, cancelled: true, added: [] }) }];
  window.chalkmapEditor.addData(RIVERS);
  await until(() => result().includes(words), "the server's words", ADDING_PATIENCE_MS);
  rules = [];
  check(!result().includes("圖資維持原狀。"), `not the page's own words: ${result()}`);
  await until(() => !$("packs-choose").disabled, "adding to be over");
});

// The server names a source by its file or folder name; a folder handed over as ".../riverpoly/" did not end in "/riverpoly".
test("an edition not verified is asked about with No in focus, and Use sends every path again", async () => {
  const packs = (await (await realFetch("/api/packs")).json()).packs;
  const folders = [`${PAGE_TEST_DATA.raw}/rivers/riverpoly/`, `${PAGE_TEST_DATA.raw}/rivers/rivertrib/`];
  const sent = [];
  const unverified = [{ part: "river-channels", title: "河道", edition: "2030 年 1 月檔", source: "riverpoly" }];
  rules = [{ path: "/api/packs/add", respond: (request) => {
    sent.push(request.body);
    return answer(200, { added: [], already: [], problems: [], unverified: sent.length === 1 ? unverified : [], packs });
  } }];
  window.chalkmapEditor.addData(folders);
  const question = await until(() => $("packs-result").querySelector(".packs-question"), "the question");
  equal(document.activeElement?.textContent, "不要", "the button in focus");
  question.querySelector(".primary").click();
  await until(() => sent.length === 2, "the paths sent again");
  rules = [];
  equal(sent[1].paths, folders, "every path, as handed over");
  equal(sent[1].accept, true, "with the edition accepted");
  await until(() => !$("packs-choose").disabled, "adding to be over");
});

test("removing asks for a second press, and locks the template again", async () => {
  showPack("rivers");
  const remove = $("packs-detail").querySelector('[data-pack-detail="rivers"] .pack-remove');
  check(remove, "a way to remove the rivers");
  remove.click();
  equal(remove.textContent, "確定移除？", "the first press asks");
  equal(packState("rivers"), "ok", "not removed yet");
  remove.click();
  // Removing waits for a drawing reading the rivers: the template's picture, cutting the whole island's rivers the first time.
  await until(() => packState("rivers") === "missing", "the rivers to be removed", RIVERS_DRAWN_PATIENCE_MS);
  equal(card("rivers").dataset.locked, "true", "the rivers template");
  $("packs").querySelector(".dialog-x").click();
  check(!$("packs").open, "the ✕ in the corner closes the dialog");
});

test("a map that asks for rivers not added is drawn without them, says so, and keeps asking", async () => {
  const options = await (await realFetch("/api/options")).json();
  const recipe = options.templates.find((t) => t.id === "rivers").recipe;
  window.chalkmapEditor.openRecipe("河川.chalkmap", JSON.stringify(recipe), null);
  await until(() => status() === "已打開 河川.chalkmap" && !working(), "the map drawn without its rivers");
  check(!$("pack-alert").hidden && $("pack-alert").textContent.includes("河川"), `the alert beside the sheet: ${$("pack-alert").textContent}`);
  const riversGroup = [...document.querySelectorAll("#controls .group")].find((g) => g.textContent.includes("還沒安裝河川"));
  check(riversGroup, "the rivers group says why");
  check(riversGroup.classList.contains("layer-missing") && riversGroup.querySelector(".missing-tag")?.textContent === "未安裝圖資", "greyed, with the tag");
  check(!riversGroup.querySelector(".group-body").hidden, "unfolded, to say why");
  check(riversGroup.querySelector('[data-tool="eye"]').disabled, "it cannot be shown or hidden");
  check(!riversGroup.querySelector('[data-tool="remove"]').disabled, "but it can be taken away");
  check(![...riversGroup.querySelectorAll("label")].some((l) => l.textContent.includes("列在圖例上")), "nothing to list in the legend");
  equal((await recipeNow()).rivers.show, true, "the recipe keeps its rivers");
  // The library does not put a layer without its data on the map: it leads to the data dialog.
  $("rail").querySelector('[data-tab="layers"]').click();
  $("add-layer").click();
  const contours = document.querySelector('#library [data-layer="contours"]');
  equal(contours.dataset.locked, "true", "the contours are locked");
  check(contours.textContent.includes("要先安裝地形"), `and say what to add: ${contours.textContent}`);
  contours.click();
  await until(() => $("packs").open && !$("library").open, "the data dialog, in the library's place");
  check(result().includes("地形"), `it says what was come for: ${result()}`);
  $("packs-done").click();
  check(!(await recipeNow()).layers.includes("contours"), "nothing was put on the map");
  $("pack-alert").click();
  await until(() => $("packs").open, "the dialog, from the alert");
  check(result().includes("河川"), "it says what the map needs");
});

// The drawing on screen still says the rivers were missing when they are added: the page must not keep asking
// the server for the list until a new drawing says otherwise (it did, twice more for each answer, for ever when redrawing failed).
test("adding the rivers while redrawing fails asks for the list of data sets at most once", async () => {
  const asked = () => requests.filter((r) => r.path === "/api/packs").length;
  rules = [{ path: "/api/render", respond: () => answer(500, { error: "測試：這一次出圖失敗" }) }];
  const before = asked();
  window.chalkmapEditor.addData(RIVERS);
  await until(() => packState("rivers") === "ok", "the rivers to be added", ADDING_PATIENCE_MS);
  await until(() => status() === "沒有出圖" && !working(), "the redrawing to fail");
  await sleep(1500);
  rules = [];
  check(asked() - before <= 1, `asked for the list ${asked() - before} times`);
  check($("pack-alert").hidden, "the alert is gone: the page knows the rivers are added");
});

test("adding the rivers then draws them on the map held", async () => {
  $("packs-done").click();
  await until(() => !$("refresh").disabled, "Update Preview to be pressable once the dialog is closed");
  $("refresh").click();
  await drawn("the map drawn with its rivers", RIVERS_DRAWN_PATIENCE_MS);
  check($("pack-alert").hidden, "the alert is gone");
  check(![...document.querySelectorAll("#controls .group")].some((g) => g.textContent.includes("還沒安裝河川")), "the rivers group is the usual one");
});

// The active faults are withheld in this version: the agency's layer file is only what its web map reads.
const FAULTS = PAGE_TEST_DATA.faults;      // a stand-in for the agency's layer file (tests/page/run.py)
const faultCard = () => document.querySelector('#controls .layer-card[data-layer="fault"]');

test("while a map is worked on, the data dialog is one press away on the rail", async () => {
  $("open-packs").click();
  await until(() => $("packs").open, "the data dialog");
  $("packs-done").click();
  check(!$("packs").open, "closed again");
});

test("the faults are not in the library", async () => {
  $("add-layer").click();
  check(!document.querySelector('#library [data-layer="fault"]'), "not offered");
  check(document.querySelector('#library [data-layer="landslide"]'), "the rest of their group is");
  $("library-close").click();
});

test("a map with faults is drawn without them: the card says this version does not offer them, and the alert leads to it", async () => {
  const recipe = { ...(await recipeNow()), overlays: ["fault"], layers: [...(await recipeNow()).layers, "fault"] };
  window.chalkmapEditor.openRecipe("斷層.chalkmap", JSON.stringify(recipe), null);
  await until(() => status() === "已打開 斷層.chalkmap" && !working(), "the map drawn without its faults");
  const fault = faultCard();
  check(fault?.textContent.includes("這個版本不提供活動斷層的圖資"), `the card says why: ${fault?.textContent}`);
  equal(fault.querySelector(".missing-tag")?.textContent, "未提供圖資", "its tag");
  check(fault.querySelector('[data-tool="eye"]').disabled && !fault.querySelector(".group-action"), "nothing to show, hide or add");
  check(!$("pack-alert").hidden && $("pack-alert").textContent.includes("不提供活動斷層"), `the alert: ${$("pack-alert").textContent}`);
  $("rail").querySelector('[data-tab="area"]').click();
  $("pack-alert").click();
  await until(() => faultCard(), "the layers tab");
  check(!$("packs").open, "not the data dialog: there is nothing to add");
  check((await recipeNow()).overlays.includes("fault"), "the recipe keeps the faults");
});

test("the agency's layer file is not taken", async () => {
  window.chalkmapEditor.addData([FAULTS]);
  await until(() => result().includes("這個版本不提供活動斷層的圖資"), "the refusal", ADDING_PATIENCE_MS);
  check(!$("packs").querySelector('[data-pack="faults"]'), "the faults are still not listed");
  $("packs-done").click();
  check(!faultCard().textContent.includes("已安裝"), "the card is as it was");
});

test("installing goes on in the background: the dialog closes, the status line shows how far, and it can be called off", async () => {
  const server = slowServer(["/api/packs/add"]);
  const bar = (holder) => holder.querySelector(".progress")?.getAttribute("aria-valuenow");
  server.say("讀取河道 45%");
  window.chalkmapEditor.addData(RIVERS);
  await until(() => bar($("packs-result")) === "45", "a bar in the dialog at 45%");
  check($("packs-result").textContent.includes("讀取河道"), `what is being done: ${result()}`);
  check(!$("wait").open, "nothing in front of everything");
  equal(bar($("status-install")), "45", "the status line's bar");
  check(!("installing" in $("open-packs").dataset), "nothing on the rail's 圖資");
  $("packs-done").click();
  check(!$("packs").open, "the dialog closes while installing");
  server.say("讀取河道 80%");
  await until(() => bar($("status-install")) === "80", "the status line to follow");
  check($("status-install").textContent.includes("80%"), "with the figure in words");
  $("status-install").click();
  await until(() => $("packs").open, "the dialog again, from the status line");
  const cancel = await until(() => $("packs-result").querySelector(".packs-cancel"), "a way to call it off");
  cancel.click();
  await until(() => $("status-install").hidden, "the install to be over");
  server.stop();
  check(result().includes("已取消"), `said called off: ${result()}`);
  $("packs-done").click();
});
