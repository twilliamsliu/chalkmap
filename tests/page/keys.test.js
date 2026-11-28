// The sheet of keys, and the colour-blind preview.

test("? brings up the sheet of keys, and not while typing", async () => {
  await start("density");
  const box = document.querySelector("#controls input[type=text]");
  box.focus();
  press("?", window);
  check(!$("shortcuts").open, "typing a question mark is typing");
  box.blur();
  press("?", window);
  await until(() => $("shortcuts").open, "the sheet");
  check($("shortcuts-list").textContent.includes("⇧⌘C") && $("shortcuts-list").textContent.includes("量完"), "the menus' keys and the map's");
  $("shortcuts-close").click();
  await until(() => !$("shortcuts").open, "closed");
});

test("the preview can be seen as colour-blind eyes see it, and the map is not changed", async () => {
  const before = await recipeNow();
  choose($("vision"), "deutan");
  equal($("preview").dataset.vision, "deutan", "the preview filtered");
  check(getComputedStyle($("preview")).filter.includes("vision-deutan"), "through its filter");
  equal(await recipeNow(), before, "the map as it was");
  choose($("vision"), "");
});

test("each palette says whether red-green colour-blind eyes tell its classes apart", async () => {
  if (!document.querySelector("#controls .palette")) $("rail").querySelector('[data-tab="layers"]').click();
  await until(() => document.querySelector("#controls .palette-safe"), "the marks");
  check([...document.querySelectorAll("#controls .palette-safe")].every((m) => m.dataset.safe === "true"), "the palettes that come with it are safe");
});
