// Changing a map: settings, the Display menu, Undo and Redo, moving the view, typing a title on the map.

test("a setting changed redraws the map and can be undone and redone", async () => {
  await start("density");
  labelled("顯示縣市界線").click();
  await drawn();
  await canBe({ undo: true, redo: false });
  equal((await recipeNow()).counties.borders, false, "after the change");
  window.chalkmapEditor.run("undo");
  await drawn();
  await canBe({ undo: false, redo: true });
  equal((await recipeNow()).counties.borders, true, "after Undo");
  await reported({ edited: false }, "undone back to the first drawing");
  window.chalkmapEditor.run("redo");
  await drawn();
  equal((await recipeNow()).counties.borders, false, "after Redo");
});

test("the Display menu switches what is drawn, whatever tab is open", async () => {
  const legend = () => [...document.querySelectorAll("#display-list [data-target]")].find((box) => box.dataset.target === "legend").querySelector("input");
  check(spot("圖例"), "the legend is on the map to begin with");
  legend().click();
  await drawn();
  await until(() => !spot("圖例"), "the legend to go from the map");
  equal((await recipeNow()).show.legend, false, "the recipe");
  check(!legend().checked, "the switch shows it off");
  legend().click();
  await drawn();
  await until(() => spot("圖例"), "the legend to come back");
});

test("zooming and Full Extent move the view, and each is one step of Undo", async () => {
  const scale = () => $("scale").textContent;
  const fitted = scale();
  $("zoom-in").click();
  await until(() => scale() !== fitted, "the scale to change");
  await drawn();
  const near = await recipeNow();
  check(near.view && near.view.scale < Number(fitted.replace(/\D/g, "").slice(1)), `zoomed in: ${JSON.stringify(near.view)} from ${fitted}`);
  $("zoom-fit").click();
  await drawn();
  equal((await recipeNow()).view, null, "Full Extent fits the area again");
  window.chalkmapEditor.run("undo");
  await drawn();
  equal((await recipeNow()).view.scale, near.view.scale, "Undo goes back to the zoomed view");
  window.chalkmapEditor.run("undo");
  await drawn();
  equal((await recipeNow()).view, null, "and again to the fitted one");
});

test("the title is typed where it stands: Enter keeps it, Escape drops it", async () => {
  spot("標題").click();
  const box = await until(() => document.querySelector(".inline-edit"), "the box over the title");
  check(document.activeElement === box, "the box has the cursor");
  box.value = "打到一半";
  press("Enter", box, { keyCode: 229 });
  press("Escape", box, { isComposing: true });
  check(document.querySelector(".inline-edit"), "keys from an input method leave the box alone");
  box.value = "北部各縣市";
  press("Enter", box);
  await until(() => !document.querySelector(".inline-edit"), "the box to go");
  await drawn();
  equal((await recipeNow()).title, "北部各縣市", "the recipe's title");
  equal(fieldOf(document.querySelector('#controls [data-target="title"]').parentElement, "標題")?.value ?? document.querySelector('#controls [data-target="title"] input').value, "北部各縣市", "the inspector's title");
  spot("標題").click();
  const again = await until(() => document.querySelector(".inline-edit"), "the box again");
  again.value = "不要這個";
  press("Escape", again);
  check(!document.querySelector(".inline-edit"), "Escape closes the box");
  equal((await recipeNow()).title, "北部各縣市", "the title is untouched");
});

test("Undo in a text box is about the typing: the map's last change stays", async () => {
  // The step before this one typed a title. Undo from inside a text box must leave it, and the map's
  // history, alone; the same Undo from outside the box takes that title back.
  const input = document.querySelector('#controls [data-target="title"] input');
  $("rail").querySelector('[data-tab="text"]').click();
  equal((await recipeNow()).title, "北部各縣市", "the title to begin with");
  input.focus();
  await canBe({ undo: true });
  window.chalkmapEditor.run("undo");
  await sleep(400);
  equal((await recipeNow()).title, "北部各縣市", "Undo in the box does not undo the map");
  document.querySelector('#controls [data-target="title"] input').blur();
  window.chalkmapEditor.run("undo");
  await drawn();
  equal((await recipeNow()).title, "臺灣各縣市人口密度", "Undo outside the box does");
  window.chalkmapEditor.run("redo");
  await drawn();
});

test("the legend, north arrow and scale bar go where they are put, and never over one another", async () => {
  const box = (name) => spot(name).getBoundingClientRect();
  const apart = (a, b) => a.right <= b.left || b.right <= a.left || a.bottom <= b.top || b.bottom <= a.top;
  for (const [title, label] of [["圖例", "位置"], ["指北針", "位置"], ["比例尺", "位置"]]) {
    choose(fieldOf(group(title), label), "top-left");
    await drawn();
  }
  const [legend, arrow, bar, frame] = [box("圖例"), box("指北針"), box("比例尺"), $("frame").getBoundingClientRect()];
  check(apart(legend, arrow) && apart(legend, bar) && apart(arrow, bar), "the three are clear of one another");
  for (const one of [legend, arrow, bar]) check(one.left < frame.left + frame.width / 2 && one.top >= frame.top - 1, "each is on the left, inside the map");
  const recipe = await recipeNow();
  equal([recipe.legend.position, recipe.northArrow.position, recipe.scaleBar.position], ["top-left", "top-left", "top-left"], "the recipe");
});

test("a click on the north arrow brings its settings forward", async () => {
  $("rail").querySelector('[data-tab="area"]').click();
  spot("指北針").click();
  await until(() => !document.querySelector('#controls .tab-panel[data-tab="text"]').hidden, "the text tab");
  check(group("指北針").classList.contains("flash"), "the group is marked");
});

test("a locator map is put in a corner, moved, found by a click and taken away", async () => {
  check(!spot("定位圖"), "none to begin with");
  labelled("在角落畫一張全臺小圖").click();
  await drawn();
  await until(() => spot("定位圖"), "the locator on the sheet");
  equal((await recipeNow()).show.locator, true, "the recipe");
  check(group("定位圖").querySelector(".group-hint").textContent.startsWith("左上"), "the group says where");
  const box = (name) => spot(name).getBoundingClientRect();
  const apart = (a, b) => a.right <= b.left || b.right <= a.left || a.bottom <= b.top || b.bottom <= a.top;
  check(["圖例", "指北針", "比例尺"].every((name) => apart(box("定位圖"), box(name))), "clear of the legend, the arrow and the bar");
  choose(fieldOf(group("定位圖"), "位置"), "bottom-right");
  await drawn();
  const frame = $("frame").getBoundingClientRect();
  check(box("定位圖").left > frame.left + frame.width / 2 && box("定位圖").top > frame.top + frame.height / 2, "moved to the bottom right");
  $("rail").querySelector('[data-tab="area"]').click();
  spot("定位圖").click();
  await until(() => !document.querySelector('#controls .tab-panel[data-tab="text"]').hidden, "the text tab");
  check(group("定位圖").classList.contains("flash"), "the group is marked");
  const display = [...document.querySelectorAll("#display-list [data-target]")].find((row) => row.dataset.target === "locator");
  check(display && !display.hidden && display.querySelector("input").checked, "the Display menu has it on");
  labelled("在角落畫一張全臺小圖").click();
  await drawn();
  await until(() => !spot("定位圖"), "the locator to go");
});

test("with automatic updating off, a change waits for the button", async () => {
  const picture = $("preview").src;
  $("auto-update").click();
  labelled("顯示縣市界線").click();
  await until(() => status().includes("更新預覽"), "the status to ask for the button");
  await canBe({ export: false });
  check($("preview").src === picture, "nothing was drawn");
  $("refresh").click();
  await drawn();
  check($("preview").src !== picture, "the button draws it");
  await canBe({ export: true });
  $("auto-update").click();
});
