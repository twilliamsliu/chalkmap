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
