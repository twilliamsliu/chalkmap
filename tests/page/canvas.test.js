// The canvas: a map is first worked on with no paper, the map alone filling the desk; "排版出圖" goes over to
// the sheet, which shows what the canvas showed until it is given a view of its own.

const onScreen = () => window.geomapsEditor && $("layout-mode").getAttribute("aria-pressed") === "false";

test("a map starts on the canvas: the map alone, its legend beside it, no paper", async () => {
  await start("density", false);
  check(onScreen(), "the canvas, and the button to lay it out");
  equal($("layout-mode").textContent, "排版出圖", "the button");
  check(!document.querySelector("#spots .spot"), "no title, legend or furniture to click");
  check(!$("canvas-legend").hidden && $("canvas-legend").textContent.includes("人口密度"), "the legend for the screen");
  check(status().includes("地圖畫面"), status());
});

test("moving the canvas changes the canvas's view, and the sheet then shows the same ground", async () => {
  window.geomapsEditor.zoomBy(1.5);
  await drawn();
  let recipe = await recipeNow();
  check(recipe.canvas && recipe.view === null, "the canvas's own view, the sheet's untouched");
  const centre = recipe.canvas.center;
  $("layout-mode").click();
  await until(() => !working() && document.querySelector("#spots .spot"), "the sheet");
  equal($("layout-mode").textContent, "回到地圖", "the button back");
  check($("canvas-legend").hidden, "no screen legend on the sheet");
  const view = (await recipeNow()).view;
  equal(view, null, "the sheet keeps no view of its own until moved");
  $("layout-mode").click();
  await until(() => !working() && !document.querySelector("#spots .spot"), "the canvas again");
  recipe = await recipeNow();
  equal(recipe.canvas.center, centre, "the canvas where it was left");
});

test("完整範圍 on the canvas fits the area again", async () => {
  $("zoom-fit").click();
  await drawn();
  equal((await recipeNow()).canvas, null, "fitted");
});

test("in focus mode on the canvas the counties are laid on the canvas, and the one at its middle lights", async () => {
  const asked = [];
  const real = window.fetch;
  window.fetch = (path, options) => { if (path === "/api/outlines") asked.push(JSON.parse(options.body)); return real(path, options); };
  try {
    $("focus-mode").click();
    await until(() => document.querySelectorAll(".outlines g path").length > 15, "the counties' outlines");
    const page = $("page").getBoundingClientRect();
    $("desk").dispatchEvent(new PointerEvent("pointermove", { clientX: page.left + page.width * 0.5, clientY: page.top + page.height * 0.5, bubbles: true }));
    equal(document.querySelectorAll(".outlines path.on").length, 1, "a county lit at the middle");
    check(asked.length && Array.isArray(asked.at(-1).canvas), `the canvas's size was sent: ${JSON.stringify(asked.at(-1)?.canvas)}`);
  } finally {
    window.fetch = real;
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
