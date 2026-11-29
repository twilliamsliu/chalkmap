// Opening and saving map files, as a shell asks for them, and the pictures of the recent ones.

const MAP = JSON.stringify({ version: 1, title: "我的地圖", counties: { fill: "plain", labels: "number" }, legend: { position: "top-right" } });

test("a file handed over by the shell becomes the map, by its name, with nothing to save", async () => {
  await until(() => window.chalkmapEditor && document.querySelector("[data-template]"), "the first screen");
  window.chalkmapEditor.openRecipe("我的地圖.chalkmap", MAP, 7);
  await until(() => $("wait").open || !onGallery(), "the opening to begin");
  await until(() => !onGallery() && !$("wait").open, "the map to be on the workbench");
  equal(status(), "已打開 我的地圖.chalkmap", "the status");
  await reported({ name: "我的地圖.chalkmap", edited: false, started: true }, "once opened");
  await until(() => heard.some((news) => news.kind === "opened"), "the shell to be told of the opening");     // its own message, a moment after the document's
  const opened = heard.filter((news) => news.kind === "opened").slice(-1)[0];
  equal([opened.name, opened.offer], ["我的地圖.chalkmap", 7], "the shell is told which file it was");
  const recipe = await recipeNow();
  equal([recipe.title, recipe.counties.labels, recipe.legend.position, recipe.legend.layout], ["我的地圖", "number", "top-right", "vertical"], "the file's settings, completed");
  await canBe({ undo: false });
});

test("saving hands the recipe over under the file's name, and once written the changes are no longer unsaved", async () => {
  labelled("顯示縣市界線").click();
  await drawn();
  await reported({ edited: true }, "after a change");
  const before = saved.length;
  window.chalkmapEditor.run("save");
  await until(() => saved.length === before + 1 && saved[before].text, "the recipe to be handed over");
  equal(saved[before].name, "我的地圖.chalkmap", "under the name it was opened by");
  equal(heard.filter((news) => news.kind === "saving").slice(-1)[0].elsewhere, false, "Save, not Save As");
  await reported({ edited: true }, "until the shell says the file is written");
  window.chalkmapEditor.saved("我的地圖.chalkmap");
  await reported({ edited: false, name: "我的地圖.chalkmap" }, "once written");
  equal(status(), "已儲存 我的地圖.chalkmap", "the status");
});

test("a file that is not a map is refused and the map on screen stays", async () => {
  const picture = $("preview").src;
  window.chalkmapEditor.openRecipe("壞掉.chalkmap", "{ this is not json", null);
  await until(() => !$("message").hidden, "the message");
  check($("message").textContent.startsWith("這個檔案打不開"), $("message").textContent);
  check($("preview").src === picture && !onGallery(), "the map is as it was");
  await reported({ name: "我的地圖.chalkmap" }, "the document");
  await canBe({ open: true, save: true });
  window.chalkmapEditor.openRecipe("陣列.chalkmap", "[1, 2]", null);
  await until(() => $("message").textContent.includes("不是「地理出圖」的地圖檔"), "an array to be refused");
  window.chalkmapEditor.openRecipe("版本.chalkmap", JSON.stringify({ version: 99 }), null);
  await until(() => $("message").textContent.includes("第 99 版"), "a newer version to be refused, with the server's reason");
  await canBe({ open: true });
});

test("opening another file over unsaved changes asks first", async () => {
  $("message").hidden || $("refresh").click();
  labelled("顯示縣市界線").click();
  await drawn();
  await reported({ edited: true }, "after a change");
  const asked = heard.filter((news) => news.kind === "unsaved").length;
  window.chalkmapEditor.openRecipe("另一張.chalkmap", JSON.stringify({ title: "另一張" }), 8);
  await until(() => heard.filter((news) => news.kind === "unsaved").length === asked + 1, "the question");
  equal((await recipeNow()).title, "我的地圖", "nothing is opened until it is answered");
  window.chalkmapEditor.proceed();
  await until(() => status() === "已打開 另一張.chalkmap", "the other file to open");
  equal((await recipeNow()).title, "另一張", "the map is the other file");
  await canBe({ undo: false });
});

test("calling off an opening leaves the map that was there", async () => {
  const server = slowServer();
  window.chalkmapEditor.openRecipe("很慢.chalkmap", JSON.stringify({ title: "很慢" }), 9);
  await until(() => $("wait").open, "the dialog");
  equal($("wait").querySelector(".wait-title").textContent, "打開 很慢.chalkmap 中", "its title");
  $("wait").querySelector(".wait-cancel").click();
  await until(() => !$("wait").open, "the dialog to close");
  equal(status(), "已取消，沒有打開 很慢.chalkmap", "the status");
  check($("message").hidden, "calling off is not an error");
  server.stop();
  equal((await recipeNow()).title, "另一張", "the map is still the one before");
  await reported({ name: "另一張.chalkmap" }, "the document");
});

test("the shell is refused politely while the page is busy", async () => {
  const server = slowServer();
  labelled("顯示縣市界線").click();
  await until(() => server.held() === 1, "a drawing to be on its way");
  window.chalkmapEditor.openRecipe("現在不行.chalkmap", MAP, 10);
  check(status().includes("正在忙"), status());
  server.stop();
  await drawn();
});

test("a picture of the map is kept for the file just opened or saved, and shows in the list of recent files", async () => {
  window.chalkmapEditor.recent(["另一張.chalkmap", "我的地圖.chalkmap"], ["key-one", "key-two"]);
  window.chalkmapEditor.pictured("key-one");
  check(localStorage.getItem("recentPicture.key-one") === null, "not while the map has unsaved changes");
  window.chalkmapEditor.run("save");
  window.chalkmapEditor.saved("另一張.chalkmap");
  window.chalkmapEditor.pictured("key-one");
  check(localStorage.getItem("recentPicture.key-one")?.startsWith("data:image/jpeg;base64,"), "once saved, the picture is kept");
  $("new-recipe").click();
  const items = [...document.querySelectorAll("#recent-list .recent-item")];
  equal(items.map((item) => item.querySelector(".recent-name").textContent), ["另一張", "我的地圖"], "the list, without extensions");
  check(items[0].querySelector("img.recent-picture") && items[1].querySelector(".recent-blank"), "a picture for the one that has it, a blank for the other");
  window.chalkmapEditor.recent(["我的地圖.chalkmap"], ["key-two"]);
  check(localStorage.getItem("recentPicture.key-one") === null, "a picture is dropped with its file");
  const asks = heard.filter((news) => news.kind === "openRecent").length;
  document.querySelector("#recent-list .recent-item").click();
  await until(() => heard.filter((news) => news.kind === "openRecent").length === asks + 1, "the shell to be asked for the file");
  equal(heard.filter((news) => news.kind === "openRecent").slice(-1)[0].index, 0, "by its place in the list");
  $("back-to-map").click();
});

test("a file saved by an earlier version (.geomap) opens, and is saved as a .chalkmap file beside it", async () => {
  window.chalkmapEditor.openRecipe("舊的地圖.geomap", MAP, 11);
  await until(() => status() === "已打開 舊的地圖.geomap" && !$("wait").open, "the old file to open");
  const before = saved.length;
  window.chalkmapEditor.run("save");
  await until(() => saved.length === before + 1 && saved[before].text, "the recipe to be handed over");
  equal(saved[before].name, "舊的地圖.chalkmap", "under the new extension, so the old file is not written over unasked");
  window.chalkmapEditor.saved("舊的地圖.chalkmap");
  await reported({ edited: false, name: "舊的地圖.chalkmap" }, "once written");
});
