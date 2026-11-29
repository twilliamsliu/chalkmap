// The first screen, starting a map, and coming and going between the templates and the map held.

test("the first screen is up, with nothing drawn and nothing to save", async () => {
  await until(() => window.chalkmapEditor && document.querySelector("[data-template]"), "the first screen");
  check(onGallery() && $("work").hidden, "the gallery shows and the workbench does not");
  check($("back-to-map").hidden, "there is no map to go back to");
  await canBe({ save: false, export: false, fresh: false, open: true });
  await reported({ name: null, edited: false, started: false }, "before anything is started");
});

test("the paper chosen is kept from one template to the next", async () => {
  segment($("paper-turn"), "橫式").click();
  document.querySelector('[data-template="blank"]').click();
  equal(pressed($("paper-turn")), "橫式", "the turn after picking another template");
  segment($("paper-turn"), "直式").click();
});

test("starting a template draws it and shows the workbench", async () => {
  await start("density");
  check(!onGallery() && !$("work").hidden, "the workbench shows");
  check($("preview").naturalWidth > 0, "there is a picture");
  await canBe({ save: true, export: true, fresh: true, undo: false });
  await reported({ edited: false, started: true }, "a new map as first drawn has nothing to lose");
  equal((await recipeNow()).title, "臺灣各縣市人口密度", "the template's title");
});

test("the templates come up over the map, which is still there to go back to", async () => {
  const picture = $("preview").src;
  $("new-recipe").click();
  check(onGallery() && !$("back-to-map").hidden, "the gallery with a way back");
  await canBe({ fresh: false, export: false, undo: false, view: false, refresh: false, panel: false, focus: false, save: true });
  $("back-to-map").click();
  check(!onGallery(), "back on the map");
  check($("preview").src === picture, "the map's picture is as it was");
  $("new-recipe").click();
  press("Escape");
  check(!onGallery(), "Escape goes back too");
});

test("with no changes, another template takes the map's place without asking", async () => {
  const asked = heard.filter((news) => news.kind === "unsaved").length;
  $("new-recipe").click();
  document.querySelector('[data-template="blank"]').click();
  $("start-template").click();
  await drawn("the blank map");
  equal(heard.filter((news) => news.kind === "unsaved").length, asked, "questions asked");
  equal((await recipeNow()).counties.fill, "none", "the new map's fill");
});

test("with unsaved changes, it asks first; staying keeps the map, going on replaces it", async () => {
  labelled("顯示縣市界線").click();
  await drawn();
  await reported({ edited: true }, "after a change");
  $("new-recipe").click();
  document.querySelector('[data-template="grey"]').click();
  const asked = heard.filter((news) => news.kind === "unsaved").length;
  $("start-template").click();
  await until(() => heard.filter((news) => news.kind === "unsaved").length === asked + 1, "the question about unsaved changes");
  $("start-template").click();
  await sleep(200);
  equal(heard.filter((news) => news.kind === "unsaved").length, asked + 1, "a second press does not ask again");
  check(onGallery(), "nothing happens until the question is answered");
  window.chalkmapEditor.stay();
  $("back-to-map").click();
  equal((await recipeNow()).counties.borders, false, "the changed map is still the map");
  $("new-recipe").click();
  document.querySelector('[data-template="grey"]').click();
  $("start-template").click();
  await until(() => heard.filter((news) => news.kind === "unsaved").length === asked + 2, "the question again");
  window.chalkmapEditor.proceed();
  await drawn("the grey map");
  equal((await recipeNow()).colour, "grey", "the new map");
  await canBe({ undo: false });
});

test("calling off the first drawing of a map goes back to the templates with nothing held", async () => {
  $("new-recipe").click();
  const server = slowServer();
  document.querySelector('[data-template="rivers"]').click();
  $("start-template").click();
  await until(() => !$("busy").hidden, "the waiting card");
  equal($("busy").querySelector(".wait-title").textContent, "出圖中", "the card's title");
  await until(() => $("busy").querySelector(".wait-stage").textContent === "準備河川資料", "the step to show");
  $("busy").querySelector(".wait-cancel").click();
  await until(() => onGallery(), "the gallery again");
  check($("back-to-map").hidden, "no map is held");
  equal($("gallery-status").textContent, "已取消出圖", "what the first screen says");
  await reported({ started: false }, "after the first drawing was called off");
  server.stop();
});

test("a 16:9 slide is offered as paper, and is turned wide", async () => {
  await start("density");
  $("rail").querySelector('[data-tab="page"]').click();
  await until(() => fieldOf(group("紙張"), "紙張"), "the paper's settings");
  choose(fieldOf(group("紙張"), "紙張"), "slide");
  await drawn();
  const page = (await recipeNow()).page;
  equal([page.size, page.orientation, page.width, page.height], ["slide", "landscape", 338.7, 190.5], "a wide slide");
  check([...fieldOf(group("紙張"), "紙張").options].some((o) => o.textContent === "投影片 16:9"), "named so");
});

test("複製圖片 puts the map on the clipboard through the shell", async () => {
  heard.length = 0;
  $("export-copy").click();
  await until(() => heard.some((news) => news.kind === "copy"), "the picture handed to the shell");
  const news = heard.find((n) => n.kind === "copy");
  check(typeof news.png === "string" && news.png.length > 1000, "a PNG, as base64");
  await until(() => !working(), "the export to finish");
});
