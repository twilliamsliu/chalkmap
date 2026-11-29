// Focus mode: only the sheet, the pointer's ring, the county under it, and the bar that sets them.

const over = (fx, fy) => {
  const page = $("page").getBoundingClientRect();
  $("desk").dispatchEvent(new PointerEvent("pointermove", { clientX: page.left + page.width * fx, clientY: page.top + page.height * fy, bubbles: true }));
};
const overSpot = (name) => {
  const box = spot(name).getBoundingClientRect();
  $("desk").dispatchEvent(new PointerEvent("pointermove", { clientX: box.left + box.width / 2, clientY: box.top + box.height / 2, bubbles: true }));
};
const outlines = () => document.querySelectorAll(".outlines g path").length;
const lit = () => document.querySelectorAll(".outlines path.on").length;
const name = () => (document.querySelector(".pointer-name").hidden ? null : document.querySelector(".pointer-name").textContent);
const shown = (selector) => getComputedStyle(document.querySelector(selector)).display !== "none";

test("focus mode leaves only the sheet, and Escape brings everything back", async () => {
  await start("density");
  $("focus-mode").click();
  check(!shown(".toolbar") && !shown("#inspector") && !shown(".statusbar"), "toolbar, inspector and status bar are put away");
  check(!$("leave-focus").hidden && !$("focus-dock").hidden, "the way out and the pointer's settings show");
  await canBe({ panel: false, focus: true, view: true });
  press("Escape");
  check(shown(".toolbar") && shown("#inspector") && $("leave-focus").hidden && $("focus-dock").hidden, "everything is back");
});

// The bar is out of sight unless the hand or the keys are at it, so it never hides the foot of the map. Its handle stays.
const barOut = () => $("focus-dock").dataset.open === "true";
test("the pointer's settings wait behind a handle, and come out for the hand, the keys or a press", async () => {
  $("focus-mode").click();
  check(barOut(), "they show for a moment on coming in, so it is seen that they are there");
  await until(() => !barOut(), "them to go", 6000);
  check(shown("#focus-handle") && getComputedStyle($("focus-bar")).pointerEvents === "none", "the handle stays; the bar takes no clicks while away");
  $("focus-dock").dispatchEvent(new PointerEvent("pointerenter"));
  check(barOut(), "out when the hand comes near");
  $("focus-dock").dispatchEvent(new PointerEvent("pointerleave"));
  check(barOut(), "not gone the instant the hand slips off");
  await until(() => !barOut(), "them to go once the hand has left", 3000);
  $("focus-colour").focus();
  check(barOut(), "out while a control in it has the keys");
  $("focus-colour").blur();
  await until(() => !barOut(), "them to go once the keys have left", 3000);
  $("focus-handle").click();
  check(barOut() && $("focus-handle").getAttribute("aria-expanded") === "true", "a press keeps them out");
  $("focus-dock").dispatchEvent(new PointerEvent("pointerleave"));
  await sleep(1200);
  check(barOut(), "kept out after the hand leaves");
  $("focus-handle").click();
  await until(() => !barOut(), "a second press to put them away", 3000);
  press("Escape");
});

test("the county under the pointer lights up with its name, and the ring follows", async () => {
  $("focus-mode").click();
  await until(() => outlines() > 15, "the counties' outlines");
  over(0.55, 0.5);
  equal([lit(), name(), $("pointer").hidden], [1, "南投縣", false], "over the middle of the island");
  over(0.12, 0.2);
  equal([lit(), name(), $("pointer").hidden], [0, null, false], "over the sea");
  $("desk").dispatchEvent(new PointerEvent("pointerleave", {}));
  equal([lit(), $("pointer").hidden], [0, true], "off the desk");
});

test("nothing lights up under the legend, the north arrow or the scale bar", async () => {
  for (const furniture of ["圖例", "指北針", "比例尺"]) {
    overSpot(furniture);
    equal(lit(), 0, `over ${furniture}`);
  }
});

test("the outlines go while the map is moved and come back with the new drawing", async () => {
  $("frame").focus();
  press("+", $("frame"));
  equal(outlines(), 0, "while the view is moving");
  await drawn("the zoomed drawing");
  await until(() => outlines() > 5, "the outlines to come back");
  over(0.5, 0.5);
  equal(lit(), 1, "a county lights at the new view");
  window.chalkmapEditor.run("undo");
  await drawn();
  await until(() => outlines() > 15, "the outlines after Undo");
});

test("a drawing called off or failed leaves the outlines of the picture still on screen", async () => {
  const server = slowServer();
  press("-", $("frame"));
  await until(() => !$("busy").hidden, "the card");
  $("busy").querySelector(".wait-cancel").click();
  await until(() => status().startsWith("已取消"), "called off");
  server.stop();
  await until(() => outlines() > 15, "the outlines of the earlier picture");
  over(0.55, 0.5);
  equal(lit(), 1, "its counties still light");
});

test("the bar sets what follows the pointer, and how it looks, and remembers it", async () => {
  segment($("focus-pointer"), "光圈").click();
  await until(() => outlines() === 0, "the outlines to go");
  over(0.55, 0.5);
  equal([lit(), $("pointer").hidden], [0, false], "ring only");
  segment($("focus-pointer"), "縣市").click();
  await until(() => outlines() > 15, "the outlines again");
  over(0.55, 0.5);
  equal([lit(), $("pointer").hidden, $("focus-size").disabled], [1, true, true], "county only: no ring, and no size to set");
  segment($("focus-pointer"), "關閉").click();
  over(0.55, 0.5);
  equal([lit(), $("pointer").hidden, $("focus-colour").disabled], [0, true, true], "nothing at all");
  segment($("focus-pointer"), "光圈＋縣市").click();
  equal(pressed($("pref-pointer")), "光圈＋縣市", "the settings dialog shows the same choice");
  choose($("focus-colour"), "#0066ff", "input");
  choose($("focus-size"), "120", "input");
  choose($("focus-strength"), "50", "input");
  const ring = getComputedStyle($("pointer"));
  equal([ring.width, ring.opacity, ring.borderTopColor], ["120px", "0.5", "rgb(0, 102, 255)"], "the ring's look");
  equal(["colour", "size", "strength"].map((key) => localStorage.getItem(`pointer.${key}`)), ["#0066ff", "120", "50"], "what is remembered");
  check(!$("focus-reset").hidden, "there is something to put back");
  $("focus-reset").click();
  equal([getComputedStyle($("pointer")).width, $("focus-reset").hidden], ["56px", true], "put back");
  over(0.9, 0.97);
});

test("Escape closes what is in front first: a title being typed, then focus mode", async () => {
  await until(() => outlines() > 15, "the outlines");
  spot("標題").click();
  const box = await until(() => document.querySelector(".inline-edit"), "the box over the title");
  press("Escape", box);
  check(!document.querySelector(".inline-edit") && !$("leave-focus").hidden, "the box closes, focus mode stays");
  overSpot("圖例");
  spot("圖例").click();
  await sleep(100);
  check(!$("display-menu").open && localStorage.getItem("pref.panelOpen") === null, "a click on the legend does nothing in focus mode");
  press("Escape");
  check($("leave-focus").hidden, "then focus mode ends");
  equal(outlines(), 0, "and the outlines go with it");
});

test("a fill-in map lights its counties but never names them", async () => {
  choose(fieldOf(group("縣市"), "縣市名稱"), "number");
  await drawn();
  $("focus-mode").click();
  await until(() => outlines() > 15, "the outlines");
  over(0.55, 0.5);
  equal([lit(), name()], [1, null], "lit, with no name");
  press("Escape");
});

test("a map that shows neither borders nor fill gives no county away", async () => {
  choose(fieldOf(group("縣市"), "底色"), "none");
  await drawn();
  labelled("顯示縣市界線").click();
  await drawn();
  const askedFor = requests.filter((request) => request.path === "/api/outlines").length;
  $("focus-mode").click();
  await sleep(600);
  over(0.55, 0.5);
  equal([outlines(), lit(), $("pointer").hidden], [0, 0, false], "no outlines, only the ring");
  equal(requests.filter((request) => request.path === "/api/outlines").length, askedFor, "the server is not asked for outlines");
  press("Escape");
});

test("a world map has the ring and no counties", async () => {
  $("new-recipe").click();
  document.querySelector('[data-template="world"]').click();
  const asked = heard.filter((news) => news.kind === "unsaved").length;
  $("start-template").click();
  await until(() => heard.filter((news) => news.kind === "unsaved").length === asked + 1, "the question about the changed map");
  window.chalkmapEditor.proceed();
  await drawn("the world map");
  $("focus-mode").click();
  await sleep(1000);
  over(0.5, 0.5);
  equal([outlines(), lit(), $("pointer").hidden], [0, 0, false], "ring only");
  check(!requests.some((request) => request.path === "/api/outlines" && request.body.recipe.base === "world"), "the server is not even asked");
  press("Escape");
});

test("focus mode's tour: stops are taken from the screen and gone through in focus mode with PageDown and PageUp", async () => {
  $("rail").querySelector('[data-tab="area"]').click();
  const addStop = () => [...group("專注模式導覽").querySelectorAll("button")].find((b) => b.textContent.startsWith("＋ 把現在的畫面"));
  addStop().click();
  await until(() => group("專注模式導覽").querySelectorAll(".stop-row").length === 1, "the first stop");
  await drawn("the map with its first stop");          // a stop is a change of the recipe, drawn like any other
  const first = (await recipeNow()).stops[0];
  window.chalkmapEditor.zoomBy(3);
  await drawn("zoomed in");
  addStop().click();
  await until(() => group("專注模式導覽").querySelectorAll(".stop-row").length === 2, "the second stop");
  const name = group("專注模式導覽").querySelector('.stop-row[data-stop="1"] input');
  name.value = "放大";
  name.dispatchEvent(new Event("change", { bubbles: true }));
  const stops = (await recipeNow()).stops;
  equal(stops.map((stop) => stop.name), ["第 1 站", "放大"], "named");
  check(stops[1].scale < first.scale, "the second is closer in");
  $("focus-mode").click();
  check(!$("stops-bar").hidden && $("stop-name").textContent.includes("2 站") && $("stop-back").disabled, "the bar, before the first stop");
  press("PageDown");
  await drawn("the first stop");
  const at = (await recipeNow());
  const key = $("layout-mode").getAttribute("aria-pressed") === "true" ? "view" : "canvas";      // the sheet's view, or the canvas's
  equal(at[key].center, first.center, "at the first stop's centre");
  check($("stop-name").textContent.startsWith("第 1／2 站"), $("stop-name").textContent);
  press("PageDown");
  await drawn("the second stop");
  check($("stop-name").textContent === "第 2／2 站：放大" && $("stop-next").disabled, $("stop-name").textContent);
  $("stop-back").click();
  await drawn("back to the first");
  check($("stop-name").textContent.startsWith("第 1／2 站"), "back");
  press("Escape");
  check($("stops-bar").hidden, "the bar goes with focus mode");
});
