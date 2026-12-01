// The canvas: a map is first worked on with no paper, the map alone filling the desk; "排版出圖" goes over to
// the sheet, which shows what the canvas showed until it is given a view of its own.

const onScreen = () => window.chalkmapEditor && $("layout-mode").getAttribute("aria-pressed") === "false";

test("a map starts on the canvas: the map alone, its legend beside it, no paper", async () => {
  await start("density", false);
  check(onScreen(), "the canvas, and the button to lay it out");
  equal($("layout-mode").textContent, "排版出圖", "the button");
  check(!document.querySelector("#spots .spot"), "no title, legend or furniture to click");
  check(!$("canvas-legend").hidden && $("canvas-legend").textContent.includes("人口密度"), "the legend for the screen");
  const credit = $("canvas-sources");
  check(!credit.hidden && credit.textContent.startsWith("資料來源") && credit.textContent.includes("內政部國土測繪中心")
    && credit.textContent.includes("data.gov.tw/license"), `the sources at its foot, as the sheet prints them: ${credit.textContent}`);
  check(status().includes("地圖畫面"), status());
});

// The Display menu's switches for what only the sheet draws: on the canvas they say so, on the sheet they do not.
test("on the canvas the Display menu marks what only the sheet draws", async () => {
  const tagged = () => [...$("display-list").querySelectorAll(".check")].filter((row) => !row.hidden && getComputedStyle(row.querySelector(".sheet-only-tag")).display !== "none")
    .map((row) => row.dataset.target);
  $("display-menu").open = true;
  equal(tagged(), ["title", "subtitle", "legend", "northArrow", "scaleBar", "graticule", "locator"], "tagged on the canvas");
  equal(getComputedStyle($("display-list").querySelector(".sheet-only-note")).display === "none", false, "and the note under the heading");
  equal(getComputedStyle($("display-list").querySelector('[data-target="grey"] .sheet-only-tag')).display, "none", "black and white shows on both");
  // The sources under the map write years as chosen: printed on the sheet, so marked here too.
  const years = $("years-choice");
  equal(years.value, "western", "西元 to begin with");
  choose(years, "minguo");
  await drawn();
  const minguo = await recipeNow();
  equal([minguo.years, minguo.subtitle], ["minguo", "民國 113 年底"], "kept in the map, the subtitle's year rewritten");
  check(getComputedStyle(years.closest("label").querySelector(".sheet-only-tag")).display !== "none", "marked as the sheet's");
  choose(years, "western");
  await drawn();
  equal((await recipeNow()).subtitle, "2024 年底", "and back");
  $("display-menu").open = false;
});

test("moving the canvas changes the canvas's view, and the sheet then shows the same ground", async () => {
  window.chalkmapEditor.zoomBy(1.5);
  await drawn();
  let recipe = await recipeNow();
  check(recipe.canvas && recipe.view === null, "the canvas's own view, the sheet's untouched");
  const centre = recipe.canvas.center;
  $("layout-mode").click();
  await until(() => !working() && document.querySelector("#spots .spot"), "the sheet");
  equal($("layout-mode").textContent, "回到地圖", "the button back");
  check($("canvas-legend").hidden, "no screen legend on the sheet");
  check($("canvas-sources").hidden, "nor the screen's sources: the sheet prints its own");
  check([...$("display-list").querySelectorAll(".sheet-only-tag, .sheet-only-note")].every((tag) => getComputedStyle(tag).display === "none"),
    "on the sheet the Display menu marks nothing");
  const view = (await recipeNow()).view;
  equal(view, null, "the sheet keeps no view of its own until moved");
  $("layout-mode").click();
  await until(() => !working() && !document.querySelector("#spots .spot"), "the canvas again");
  recipe = await recipeNow();
  equal(recipe.canvas.center, centre, "the canvas where it was left");
});

test("the panel put away gives the canvas more room: drawn again to fill it, and the size kept with its view", async () => {
  const before = (await recipeNow()).canvas;
  check(before && before.width > 0, "a canvas of a size");
  await until(() => !working(), "the page to be free");
  awaited = finished();                       // the canvas came back in the test before without being waited for by count
  window.chalkmapEditor.run("togglePanel");
  try {
    await drawn("the canvas drawn again for the wider desk");
    const after = (await recipeNow()).canvas;
    check(after.width > before.width + 10, `wider: ${before.width} then ${after.width}`);
    equal(after.center, before.center, "on the same ground");
    await canBe({ undo: true });
  } finally {
    window.chalkmapEditor.run("togglePanel");
    await drawn("the canvas again with the panel back");
  }
});

test("完整範圍 on the canvas fits the area again", async () => {
  $("zoom-fit").click();
  await drawn();
  equal((await recipeNow()).canvas, null, "fitted");
});

test("in focus mode on the canvas the counties are laid on the canvas, and the one at its middle lights", async () => {
  const asked = () => requests.filter((request) => request.path === "/api/outlines").map((request) => request.body);
  try {
    $("focus-mode").click();
    await until(() => document.querySelectorAll(".outlines g path").length > 15, "the counties' outlines");
    const page = $("page").getBoundingClientRect();
    $("desk").dispatchEvent(new PointerEvent("pointermove", { clientX: page.left + page.width * 0.5, clientY: page.top + page.height * 0.5, bubbles: true }));
    equal(document.querySelectorAll(".outlines path.on").length, 1, "a county lit at the middle");
    const last = asked().at(-1);
    check(Array.isArray(last?.canvas), `the canvas's size was sent: ${JSON.stringify(last?.canvas)}`);
    check(getComputedStyle($("canvas-sources")).display !== "none", "the sources stay in focus mode, before a room");
  } finally {
    press("Escape");
  }
});

const notesTab = () => $("rail").querySelector('[data-tab="notes"]').click();
const addText = () => {
  [...document.querySelectorAll("#controls .note-kind")].find((button) => button.firstChild.textContent === "文字").click();
  document.querySelector("#controls .note-new").click();
};

test("on the canvas a note dragged to its edge stays held on the map: there is no paper to hold it to", async () => {
  notesTab();
  addText();
  await drawn();
  const handle = await until(() => document.querySelector(".notes-layer .note-body"), "a handle over the new text");
  const box = handle.getBoundingClientRect();
  const page = $("page").getBoundingClientRect();
  const [x, y] = [box.left + box.width / 2, box.top + box.height / 2];
  const at = (type, cx, cy) => handle.dispatchEvent(new PointerEvent(type, { clientX: cx, clientY: cy, button: 0, pointerId: 1, bubbles: true }));
  at("pointerdown", x, y);
  at("pointermove", page.left + 4, page.top + 4);
  at("pointerup", page.left + 4, page.top + 4);
  await drawn();
  const [note] = (await recipeNow()).notes;
  equal(note.anchor, "map", "held on the map");
  check(note.at[0] > 100 && note.at[0] < 130, `as a longitude: ${note.at}`);
  document.querySelector("#controls .note-remove").click();
  await drawn();
  equal((await recipeNow()).notes.length, 0, "taken away again");
});

test("on the canvas of a world map no note is added: it would be held on paper the canvas does not show", async () => {
  $("rail").querySelector('[data-tab="area"]').click();
  choose(document.querySelector('#controls .tab-panel[data-tab="area"] select'), "world");
  await drawn("the world map");
  notesTab();
  addText();
  await sleep(300);
  check(status().includes("排版出圖"), `says to add it on the sheet: ${status()}`);
  equal((await recipeNow()).notes.length, 0, "nothing added");
});

test("while the sheet is being drawn the map is not moved, and called off the canvas stays", async () => {
  $("rail").querySelector('[data-tab="area"]').click();
  choose(document.querySelector('#controls .tab-panel[data-tab="area"] select'), "taiwan");
  await drawn("Taiwan again");
  const server = slowServer();
  try {
    $("layout-mode").click();
    await canBe({ view: false });
    await until(() => !$("busy").hidden, "the card");
    $("busy").querySelector(".wait-cancel").click();
    await until(() => status().startsWith("已取消"), "called off");
  } finally {
    server.stop();
  }
  equal([$("layout-mode").textContent, $("layout-mode").getAttribute("aria-pressed")], ["排版出圖", "false"], "back on the canvas");
  await canBe({ view: true });
  check(!$("canvas-legend").hidden, "with its legend");
});

test("a map opened from a file is first seen on the canvas, and moved there", async () => {
  $("layout-mode").click();
  await until(() => !working() && document.querySelector("#spots .spot"), "the sheet, before the file is opened");
  const asked = heard.filter((news) => news.kind === "unsaved").length;
  window.chalkmapEditor.openRecipe("畫布.chalkmap", JSON.stringify({ title: "畫布測試" }), 4);
  const question = () => heard.filter((news) => news.kind === "unsaved").length > asked;
  await until(() => question() || status() === "已打開 畫布.chalkmap", "the file to open, or the question about changes first");
  if (question()) window.chalkmapEditor.proceed();
  await until(() => status() === "已打開 畫布.chalkmap", "the file to open");
  equal([$("layout-mode").textContent, Boolean(document.querySelector("#spots .spot"))], ["排版出圖", false], "on the canvas, with no paper");
  await canBe({ view: true });
  await until(() => !working(), "the page to be free");
  awaited = finished();
  window.chalkmapEditor.zoomBy(1.5);
  await drawn("the zoomed canvas");
  const recipe = await recipeNow();
  check(recipe.canvas && recipe.view === null, `the canvas's view moved, not the sheet's: ${JSON.stringify([recipe.canvas, recipe.view])}`);
  check(recipe.canvas.width > 150, `as wide as the desk, not a sheet: ${recipe.canvas.width}`);
});
