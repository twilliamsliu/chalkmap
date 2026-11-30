// page-test: first launch
// The terms on a first launch: they cannot be put aside, and what comes meanwhile waits for them.

test("closed by other means than its buttons, the terms come straight back", async () => {
  await until(() => window.chalkmapEditor && $("welcome").open, "the terms");
  $("welcome").close();                      // as a browser may on a second Escape
  await until(() => $("welcome").open, "the terms to come back");
  check(!$("welcome-terms").hidden, "at the terms");
});

test("a file opened from the Finder before they are agreed to waits, and opens once they are", async () => {
  window.chalkmapEditor.openRecipe("等條款的圖.chalkmap", JSON.stringify({ title: "等條款的圖" }), 4);
  await sleep(1500);
  check(onGallery() && !$("wait").open, "nothing is opened under the terms");
  $("terms-accept").click();
  await until(() => !$("welcome-tour").hidden, "the offer of a tour");
  await sleep(800);
  check(onGallery(), "nor while the dialog is still up");
  $("tour-later").click();
  // The shell is told the map on screen is that file: a redrawing after it may already have replaced the status line.
  await until(() => latest.document?.name === "等條款的圖.chalkmap" && latest.document?.started, "the file to open once the dialog is put away");
  await canBe({ save: true });
});

test("in the tour, Tab goes round the card and stays in it", async () => {
  window.chalkmapEditor.run("tour");
  await until(() => !$("tour").hidden && $("tour").dataset.step === "sheet", "the tour");
  const order = [];
  for (let at = 0; at < 4; at += 1) {
    press("Tab", document.activeElement);
    order.push(document.activeElement.id);
  }
  check(order.every((id) => ["tour-skip", "tour-next"].includes(id)), `only the card's buttons that can be pressed: ${order}`);
  press("Escape", window);
  await until(() => $("tour").hidden, "the tour to end");
});
