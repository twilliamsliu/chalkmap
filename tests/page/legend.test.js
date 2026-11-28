// The legend and the figures: how the numbers are written, a class's own words, labels with figures,
// the legend's columns and note, and layers left out of it.

const openTab = async (name) => {
  if (document.querySelector(`#controls .tab-panel[data-tab="${name}"]`)?.hidden !== false) $("rail").querySelector(`[data-tab="${name}"]`).click();
  await until(() => document.querySelector(`#controls .tab-panel[data-tab="${name}"]`)?.hidden === false, `the ${name} tab`);
};
const fold = (words) => [...document.querySelectorAll("#controls .sub-fields")].find((d) => d.querySelector("summary").textContent.startsWith(words));

test("the figures take a unit, and the folded line shows how they read", async () => {
  await start("density");
  await openTab("layers");
  const format = fold("數字格式");
  check(format && format.querySelector("summary").textContent.includes("123,456.789"), "the format, with an example");
  choose(fieldOf(format, "單位（接在數字後面，例如 人、%、元）"), "人");
  await drawn();
  equal((await recipeNow()).data.format.unit, "人", "the unit");
  check(fold("數字格式").querySelector("summary").textContent.endsWith("123,456.789 人"), "the example with it");
});

test("a class is given words of its own, and the empty ones keep their figures", async () => {
  const words = fold("圖例文字");
  const last = words.querySelector('input[aria-label="第 5 級的圖例文字"]');
  check(last.placeholder === "2,000 人以上", `the figures under it: ${last.placeholder}`);
  choose(last, "都會區");
  await drawn();
  equal((await recipeNow()).data.labels, ["", "", "", "", "都會區"], "the words");
});

test("the names can carry the figures", async () => {
  choose(fieldOf(group("縣市"), "縣市名稱"), "template");
  await drawn();
  const counties = (await recipeNow()).counties;
  equal([counties.labels, counties.template], ["template", "{名稱} {數值}"], "names and figures");
  [...document.querySelectorAll("#controls .chip")].find((c) => c.textContent === "只有數值").click();
  await drawn();
  equal((await recipeNow()).counties.template, "{數值}", "figures alone");
});

test("a layer is left out of the legend from its card", async () => {
  addLayer("rivers");
  await drawn();
  labelled("列在圖例上", document.querySelector('#controls [data-layer="rivers"]')).click();
  await drawn();
  equal((await recipeNow()).legend.omit, ["rivers"], "left out");
  check(!document.querySelector('#controls [data-layer="relief"]') || !labelled("列在圖例上", document.querySelector('#controls [data-layer="relief"]')), "relief has no row to leave out");
});

test("the legend runs in columns, with a note under it", async () => {
  await openTab("text");
  const legend = group("圖例");
  choose(fieldOf(legend, "分成幾欄"), "2");
  await drawn();
  choose(fieldOf(group("圖例"), "圖例下方的說明（選填）"), "人口以戶籍登記為準");
  await drawn();
  const recipe = await recipeNow();
  equal([recipe.legend.columns, recipe.legend.note], [2, "人口以戶籍登記為準"], "columns and note");
  choose(fieldOf(group("圖例"), "排法"), "horizontal");
  await drawn();
  check(!fieldOf(group("圖例"), "分成幾欄"), "side by side there are no columns to choose");
});
