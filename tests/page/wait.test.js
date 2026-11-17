// A drawing that takes a while: the card over the sheet, the dialog in front of everything, calling it off, failing.

test("a slow preview shows a card with its step and seconds, and leaves the settings free", async () => {
  await start("density");
  const server = slowServer();
  server.say("準備等高線資料");
  labelled("顯示等高線").click();
  await until(() => !$("busy").hidden, "the card");
  await until(() => $("busy").querySelector(".wait-stage").textContent === "準備等高線資料", "the step");
  await until(() => /^\d+ 秒$/.test($("busy").querySelector(".wait-seconds").textContent), "the seconds");
  check(!$("controls").inert && !$("wait").open, "the inspector is free and no dialog is up");
  await canBe({ export: false, save: false, fresh: false });
  server.release();
  await sleep(100);
  server.stop();
  await drawn("the drawing once the server lets go");
  check($("busy").hidden, "the card is gone");
});

test("a change made while a drawing is on its way is drawn after it, and both recipes survive", async () => {
  const server = slowServer();
  labelled("顯示河川").click();
  await until(() => server.held() === 1, "the first drawing to be asked for");
  labelled("顯示縣市界線").click();
  await sleep(500);
  equal(server.held(), 1, "the second waits its turn");
  server.stop();
  await drawn();
  await until(() => requests.filter((r) => r.path === "/api/render").slice(-1)[0].body.recipe.counties.borders === false, "the second drawing to be asked for");
  const recipe = await recipeNow();
  equal([recipe.rivers.show, recipe.counties.borders], [true, false], "both changes are in the map");
});

test("calling a preview off keeps the picture before it and says how to draw again", async () => {
  const picture = $("preview").src;
  const server = slowServer();
  labelled("顯示河川").click();
  await until(() => !$("busy").hidden, "the card");
  $("busy").querySelector(".wait-cancel").click();
  await until(() => status().startsWith("已取消出圖"), "the status to say it was called off");
  check($("preview").src === picture && !onGallery(), "the earlier picture stays, on the workbench");
  check($("message").hidden, "calling off is not an error");
  check(status().includes("更新預覽"), `the status points to the button: ${status()}`);
  await canBe({ export: false, refresh: true });
  equal((await recipeNow()).rivers.show, false, "the settings changed are kept");
  server.stop();
  $("refresh").click();
  await drawn("drawing again");
  await canBe({ export: true });
});

test("an export stands in front of everything and can be called off", async () => {
  const server = slowServer();
  $("export-pdf").click();
  await until(() => $("wait").open, "the dialog");
  equal($("wait").querySelector(".wait-title").textContent, "匯出 PDF 中", "its title");
  await canBe({ save: false, open: false, undo: false, view: false });
  const exports = saved.length;
  press("Escape", $("wait"));
  $("wait").dispatchEvent(new Event("cancel", { cancelable: true }));
  await until(() => !$("wait").open, "the dialog to close");
  equal(status(), "已取消匯出", "the status");
  equal(saved.length, exports, "nothing was handed over");
  check($("message").hidden, "calling off is not an error");
  server.stop();
  await canBe({ export: true, save: true });
});

test("an export hands over a file of the kind asked for", async () => {
  const before = saved.length;
  $("export-png").click();
  await until(() => saved.length === before + 1, "the picture");
  const file = saved[saved.length - 1];
  check(file.name.endsWith(".png") && file.type === "image/png" && file.size > 1000, `a PNG: ${JSON.stringify(file)}`);
  window.geomapsEditor.exported(file.name);
  equal(status(), `已存成 ${file.name}`, "the status once the shell has written it");
  check(!$("status-action").hidden, "with a way to find the file");
});

test("a drawing that fails says why, keeps the picture, and the next one clears the message", async () => {
  const picture = $("preview").src;
  rules = [{ path: "/api/render", respond: () => answer(502, { error: "引擎回報錯誤：測試用" }) }];
  labelled("顯示縣市界線").click();
  await until(() => !$("message").hidden, "the message");
  equal($("message").textContent, "引擎回報錯誤：測試用", "what it says");
  equal(status(), "沒有出圖", "the status");
  check($("preview").src === picture, "the picture stays");
  await canBe({ export: false, refresh: true });
  rules = [];
  $("refresh").click();
  await drawn();
  check($("message").hidden, "the message is gone");
});

test("a view the engine cannot draw is given up for the last one that worked", async () => {
  const before = (await recipeNow()).view;
  rules = [{ path: "/api/render", respond: () => answer(502, { error: "引擎回報錯誤：這個範圍畫不出來" }) }];
  $("zoom-in").click();
  await until(() => !$("message").hidden, "the message");
  rules = [];
  equal((await recipeNow()).view, before, "the view is the one on screen again");
  $("refresh").click();
  await drawn();
});

test("when the server is gone the page says so", async () => {
  rules = [{ path: "/api/render", respond: () => { throw new TypeError("Load failed"); } }];
  labelled("顯示縣市界線").click();
  await until(() => !$("message").hidden, "the message");
  check($("message").textContent.includes("連不上出圖程式"), $("message").textContent);
  rules = [];
});
