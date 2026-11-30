// How the program looks and is laid out, and the user's own palettes: kept on this computer, never in the map.

test("the look follows the settings dialog and is remembered", async () => {
  await start("density");
  const root = document.documentElement;
  $("open-settings").click();
  check($("settings").open, "the dialog");
  await canBe({ save: false, undo: false, settings: true });
  segment($("pref-theme"), "深色").click();
  equal([root.dataset.theme, localStorage.getItem("pref.theme")], ["dark", "dark"], "dark");
  await until(() => heard.filter((news) => news.kind === "theme").slice(-1)[0]?.theme === "dark", "the shell to be told");
  segment($("pref-theme"), "淺色").click();
  equal(root.dataset.theme, "light", "light");
  segment($("pref-side"), "靠左").click();
  equal([$("work").dataset.side, localStorage.getItem("pref.panelSide")], ["left", "left"], "the panel's side");
  segment($("pref-side"), "靠右").click();
  for (const [label, size] of [["小", "14px"], ["大", "18px"], ["特大", "20px"], ["超大", "22px"], ["最大", "24px"], ["標準", "16px"]]) {
    segment($("pref-text"), label).click();
    equal(getComputedStyle(root).fontSize, size, `text size ${label}`);
  }
  $("close-settings").click();
  check(!$("settings").open, "closed");
  await canBe({ save: true });
  equal((await recipeNow()).theme, undefined, "none of it is in the map");
  // The help, which the shell shows in a window of its own, is a press away in the settings too.
  $("open-settings").click();
  check(!$("settings-help").hidden, "the help's button, in the application");
  $("settings-help").click();
  check(!$("settings").open, "the dialog makes way");
  await until(() => heard.some((news) => news.kind === "help"), "the shell to be asked for the help");
});

test("at the largest text the toolbar wraps and the sheet still has room", async () => {
  $("open-settings").click();
  segment($("pref-text"), "最大").click();
  $("close-settings").click();
  const [bar, desk, page] = [document.querySelector(".toolbar"), $("desk"), $("page")].map((node) => node.getBoundingClientRect());
  check(bar.right <= window.innerWidth + 1 && $("export-menu").getBoundingClientRect().right <= window.innerWidth + 1, "nothing runs off the window");
  check(desk.height > 200 && page.height > 150 && page.bottom <= desk.bottom + 1, `the sheet fits the desk: ${page.height} in ${desk.height}`);
  $("open-settings").click();
  segment($("pref-text"), "標準").click();
  $("close-settings").click();
});

test("the rail brings a tab forward, and pressed again puts the panel away", async () => {
  const tab = (key) => $("rail").querySelector(`[data-tab="${key}"]`);
  tab("page").click();
  check(!document.querySelector('#controls .tab-panel[data-tab="page"]').hidden && tab("page").getAttribute("aria-pressed") === "true", "the page tab");
  tab("page").click();
  equal([$("work").dataset.panel, localStorage.getItem("pref.panelOpen")], ["closed", "false"], "put away, and remembered");
  window.chalkmapEditor.run("togglePanel");
  equal($("work").dataset.panel, "open", "the menu command brings it back");
  tab("layers").click();
});

test("the custom palette starts from the one in use, and each colour can be set", async () => {
  const palette = (name) => [...document.querySelectorAll("#controls .palette")].find((button) => button.firstChild.textContent === name);
  const picks = () => [...document.querySelectorAll("#controls .colour-picks input")].map((input) => input.value);
  palette("藍").click();
  await drawn();
  palette("自訂").click();
  await drawn();
  equal(picks(), ["#eff3ff", "#bdd7e7", "#6baed6", "#3182bd", "#08519c"], "the blue palette's colours");
  choose(document.querySelector("#controls .colour-picks input"), "#ffee00");
  await drawn();
  const recipe = await recipeNow();
  equal([recipe.counties.palette, recipe.counties.custom[0]], ["自訂", "#ffee00"], "the recipe carries them");
  [...document.querySelectorAll("#controls .palette-actions button")].find((button) => button.textContent === "用頭尾兩色做漸層").click();
  await drawn();
  equal(picks()[2], "#84a04e", "the middle of a blend from first to last");
  [...document.querySelectorAll("#controls .palette-actions button")].find((button) => button.textContent === "存成我的色票").click();
  equal(document.querySelectorAll("#controls .saved-palette").length, 1, "saved for this computer");
});

test("a map goes back to its own custom colours, not to the ones this computer used last", async () => {
  const palette = (name) => [...document.querySelectorAll("#controls .palette")].find((button) => button.firstChild.textContent === name);
  const mine = ["#111111", "#333333", "#555555", "#777777", "#999999"];
  const asked = heard.filter((news) => news.kind === "unsaved").length;
  window.chalkmapEditor.openRecipe("別人的.chalkmap", JSON.stringify({ counties: { palette: "自訂", custom: mine } }), 1);
  await until(() => heard.filter((news) => news.kind === "unsaved").length === asked + 1, "the question about the changed map");
  window.chalkmapEditor.proceed();
  await until(() => status() === "已打開 別人的.chalkmap", "the file to open");
  palette("綠").click();
  await drawn();
  palette("自訂").click();
  await drawn();
  equal((await recipeNow()).counties.custom, mine, "its own colours");
  check(JSON.parse(localStorage.getItem("palette.last"))[0] === "#ffee00", "and this computer's last palette is untouched");
});

test("a saved palette is applied with a click and removed with another", async () => {
  await until(() => document.querySelector("#controls .palette-saved"), "the saved palette to be listed");
  document.querySelector("#controls .palette-saved").click();
  await drawn();
  equal((await recipeNow()).counties.custom[0], "#ffee00", "applied");
  document.querySelector("#controls .saved-remove").click();
  equal([document.querySelectorAll("#controls .saved-palette").length, localStorage.getItem("palette.saved")], [0, "[]"], "removed");
});

test("black and white takes the palette and the furniture's colours, and gives them back", async () => {
  choose(fieldOf(group("指北針"), "顏色") ?? group("指北針").querySelector('input[type="color"]'), "#aa0000");
  await drawn();
  const display = (key) => [...document.querySelectorAll("#display-list [data-target]")].find((box) => box.dataset.target === key).querySelector("input");
  display("grey").click();
  await drawn();
  check(group("指北針").textContent.includes("黑白模式下一律用黑色"), "the group says why its colour is not used");
  const recipe = await recipeNow();
  equal([recipe.colour, recipe.northArrow.colour, recipe.counties.palette], ["grey", "#aa0000", "自訂"], "the choices are kept in the map");
  display("grey").click();
  await drawn();
  check(!group("指北針").textContent.includes("黑白模式下一律用黑色"), "back in colour");
});
