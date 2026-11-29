// page-test: no data packs
// Adding the data sets a teacher downloads (geomaps/packs.py), on a computer that has none yet: the
// templates that need them, the dialog that says where to get them, adding the agencies' own zips as the
// shell hands them over, a file that is no data, removing, and a map that asks for data not added.
const RIVERS = [`${PAGE_TEST_DATA.raw}/rivers/riverpoly.zip`, `${PAGE_TEST_DATA.raw}/rivers/rivertrib.zip`];
const ADDING_PATIENCE_MS = 60000;
const RIVERS_DRAWN_PATIENCE_MS = 150000;      // the whole island's rivers are cut the first time: about half a minute, after their pictures
const card = (id) => document.querySelector(`[data-template="${id}"]`);
const packState = (id) => $("packs").querySelector(`[data-pack="${id}"]`)?.dataset.state;
const result = () => $("packs-result").textContent;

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
  equal($("start-template").textContent, "加裝圖資⋯", "the Start button");
  check($("gallery-status").textContent.includes("河川"), "the line under the wall");
  $("start-template").click();
  await until(() => $("packs").open, "the data dialog");
  check(onGallery() && $("work").hidden, "nothing was started");
  equal([packState("elevation"), packState("rivers")], ["missing", "missing"], "both missing");
  const text = $("packs").textContent;
  for (const number of ["178729", "25781", "25780"]) check(text.includes(number), `data set ${number} is named`);
  check(result().includes("河川"), `says what was come for: ${result()}`);
  card("density").click();
  equal($("start-template").textContent, "開始", "a template with its data starts as before");
});

test("the agency's river zips, handed over by the shell, unlock their template", async () => {
  window.chalkmapEditor.addData(RIVERS);
  await until(() => packState("rivers") === "ok", "the rivers to be added", ADDING_PATIENCE_MS);
  check(result().includes("已加裝河道") && result().includes("已加裝支流"), `said what was added: ${result()}`);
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
  await until(() => result().includes("不是能加裝的圖資"), "the problem", ADDING_PATIENCE_MS);
  equal(packState("rivers"), "ok", "the rivers stay");
});

test("adding called off says what the server says went in before", async () => {
  const words = "已取消。取消前已加裝河道，其餘維持原狀";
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
  const remove = $("packs").querySelector('[data-pack="rivers"] .pack-remove');
  check(remove, "a way to remove the rivers");
  remove.click();
  equal(remove.textContent, "確定移除？", "the first press asks");
  equal(packState("rivers"), "ok", "not removed yet");
  remove.click();
  await until(() => packState("rivers") === "missing", "the rivers to be removed");
  equal(card("rivers").dataset.locked, "true", "the rivers template");
  $("packs-done").click();
  check(!$("packs").open, "the dialog closes");
});

test("a map that asks for rivers not added is drawn without them, says so, and keeps asking", async () => {
  const options = await (await realFetch("/api/options")).json();
  const recipe = options.templates.find((t) => t.id === "rivers").recipe;
  window.chalkmapEditor.openRecipe("河川.chalkmap", JSON.stringify(recipe), null);
  await until(() => status() === "已打開 河川.chalkmap" && !working(), "the map drawn without its rivers");
  check(!$("pack-alert").hidden && $("pack-alert").textContent.includes("河川"), `the alert beside the sheet: ${$("pack-alert").textContent}`);
  const riversGroup = [...document.querySelectorAll("#controls .group")].find((g) => g.textContent.includes("還沒加裝河川"));
  check(riversGroup, "the rivers group says why");
  check(riversGroup.querySelector('[data-tool="eye"]')?.getAttribute("aria-pressed") === "true", "and the layer can still be hidden or taken away there");
  equal((await recipeNow()).rivers.show, true, "the recipe keeps its rivers");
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
  check(![...document.querySelectorAll("#controls .group")].some((g) => g.textContent.includes("還沒加裝河川")), "the rivers group is the usual one");
});

// The active faults: no licence clearly covers redistributing them, so the teacher adds the layer file.
const FAULTS = `${PAGE_TEST_DATA.raw}/fault/fault_4326_v2.json`;
const faultCard = () => document.querySelector('#controls .layer-card[data-layer="fault"]');

test("the faults say where to get them: the agency and its system by name, no data-set number, no link", async () => {
  $("open-packs-gallery").click();
  await until(() => $("packs").open, "the data dialog");
  const faults = $("packs").querySelector('[data-pack="faults"]');
  check(faults, "the faults are listed");
  equal(packState("faults"), "missing", "not added");
  const text = faults.textContent;
  for (const words of ["經濟部地質調查及礦業管理中心", "臺灣活動斷層 GIS 查詢系統", "fault_4326_v2.json", "不內附"]) {
    check(text.includes(words), `names ${words}: ${text}`);
  }
  check(!text.includes("資料集編號"), `no data-set number: ${text}`);
  check(!$("packs").querySelector("a") && !/https?:|www\./.test($("packs").textContent), "no link anywhere in the dialog");
  $("packs-done").click();
});

test("faults not added: the library says so, the card says why, and the map is drawn without them", async () => {
  $("rail").querySelector('[data-tab="layers"]').click();
  $("add-layer").click();
  const item = document.querySelector('#library [data-layer="fault"]');
  check(item?.textContent.includes("要先加裝活動斷層"), `the library's note: ${item?.textContent}`);
  item.click();
  await drawn("the map drawn without its faults");
  check(faultCard()?.textContent.includes("還沒加裝活動斷層"), "the card says why");
  check(faultCard().querySelector(".group-action"), "with the way to the data dialog");
  check(!$("pack-alert").hidden && $("pack-alert").textContent.includes("活動斷層"), `the alert: ${$("pack-alert").textContent}`);
  check((await recipeNow()).overlays.includes("fault"), "the recipe keeps the faults");
});

test("the agency's layer file, handed over by the shell, lets the faults be drawn", async () => {
  window.chalkmapEditor.addData([FAULTS]);
  await until(() => packState("faults") === "ok", "the faults to be added", ADDING_PATIENCE_MS);
  check(result().includes("已加裝活動斷層（2021 年版）"), `said what was added: ${result()}`);
  await until(() => !$("wait").open, "the waiting card to go");
  $("packs-done").click();
  await until(() => !$("refresh").disabled, "Update Preview to be pressable once the dialog is closed");
  $("refresh").click();
  await drawn("the map drawn with its faults");
  check($("pack-alert").hidden, "the alert is gone");
  check(!faultCard().textContent.includes("還沒加裝"), "the faults card is the usual one");
});
