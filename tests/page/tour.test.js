// page-test: first launch
// The terms on a first launch, and the guided tour. The tour is walked from end to end: a step passed over
// because what it points at is not there fails here, so the tour cannot quietly fall behind the page.

const tourUp = () => !$("tour").hidden;
const step = () => $("tour").dataset.step;
const nothingAllowed = () => latest.actions && Object.values(latest.actions.can).every((value) => value !== true);
const rect = (id) => $(id).getBoundingClientRect();
const overlap = (a, b) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom;
const inWindow = (box) => box.left >= 0 && box.top >= 0 && box.right <= innerWidth && box.bottom <= innerHeight;

// Presses "next" and waits for the step after `from`. Gives the step reached.
async function next(from, patience) {
  $("tour-next").click();
  return until(() => (!tourUp() || step() !== from) && (step() ?? "gone"), `the step after ${from}`, patience);
}

test("on a first launch the terms come up, and nothing can be done until they are answered", async () => {
  await until(() => window.chalkmapEditor && $("welcome").open, "the terms");
  check($("terms-text").textContent.includes("使用條款") && $("terms-text").querySelectorAll("h4, li").length > 10, "the terms are set out");
  check(!$("terms-text").textContent.includes("terms-version"), "without the line that numbers them");
  await until(nothingAllowed, "no menu or key to be allowed");
  const cancel = new Event("cancel", { cancelable: true });
  $("welcome").dispatchEvent(cancel);
  check(cancel.defaultPrevented && $("welcome").open, "Escape does not put them aside");
});

test("declining asks a program to close", async () => {
  $("terms-decline").click();
  await until(() => heard.some((news) => news.kind === "quit"), "the shell to be asked to close");
  check($("welcome").open, "and the terms stay up meanwhile");
});

test("agreeing is recorded, and a tour is offered", async () => {
  $("terms-accept").click();
  await until(() => !$("welcome-tour").hidden, "the offer of a tour");
  const answer = await (await realFetch("/api/terms")).json();
  check(answer.accepted && answer.acceptedAt, `the server has the agreement on record: ${JSON.stringify(answer)}`);
  check($("tour-again-hint").textContent.includes("輔助說明"), "and says where the tour is found again");
});

test("the tour goes round the first screen, opens the sample, and round the map, passing nothing over", async () => {
  $("tour-now").click();
  await until(() => !$("welcome").open && tourUp() && step() === "templates", "the first step");
  check(nothingAllowed(), "nothing under the tour can be used");
  const seen = [step()];
  for (;;) {
    const at = step();
    if (at !== "done") {
      await until(() => $("tour").dataset.open === "hole", `a hole round what ${at} shows`);
      const [hole, card] = [rect("tour-hole"), rect("tour-card")];
      check(inWindow(card), `the card of ${at} is in the window`);
      if (at !== "sheet") check(!overlap(hole, card), `the card of ${at} is beside what it shows, not over it`);
    } else {
      check($("tour").dataset.open === "none", "the last step points at nothing");
    }
    check($("tour-text").textContent.length > 10, `${at} says something`);
    if (at === "done") break;
    seen.push(await next(at, at === "paper" ? 90000 : undefined));
  }
  equal(seen, ["templates", "packs", "paper", "sheet", "layers", "mode", "title", "panel", "notes", "display", "export", "sources", "done"], "the steps");
  equal($("tour").dataset.skipped, "", "no step was passed over");
  check($("tour-count").textContent === "13／13" && $("tour-next").textContent === "完成", "the count and the last button");
  check(!onGallery() && s_started(), "the sample map is open");
  $("tour-next").click();
  await until(() => !tourUp(), "the tour to end");
  await canBe({ export: true, undo: false });
});

// Whether a map is held, read off what the page tells a shell.
function s_started() { return latest.document?.started === true; }

test("from the map, Back goes no further than the map, and Escape ends the tour with nothing changed", async () => {
  const before = await recipeNow();
  window.chalkmapEditor.run("tour");
  await until(() => tourUp() && step() === "sheet", "the tour to start at the map");
  check($("tour-back").disabled, "no going back to the first screen, which the map has left");
  await next("sheet");
  $("tour-back").click();
  await until(() => step() === "sheet", "back one step");
  press("Escape", window);
  await until(() => !tourUp(), "Escape to end it");
  check($("work").dataset.focus !== "on" && !onGallery(), "and do nothing else");
  equal(await recipeNow(), before, "the map is as it was");
});

test("a step with nothing to point at is passed over, and noted", async () => {
  window.chalkmapEditor.run("tour");
  await until(() => tourUp() && step() === "sheet", "the tour");
  press("Escape", window);
  await until(() => !tourUp(), "it to end");
  $("display-list").querySelector('[data-target="title"] input').click();          // the title is not drawn: its step has nothing to show
  await drawn();
  window.chalkmapEditor.run("tour");
  await until(() => step() === "sheet", "the tour again");
  check(await next("sheet") === "layers" && await next("layers") === "mode", "the canvas's steps");
  check(await next("mode") === "panel", "the title's step is passed over");
  equal($("tour").dataset.skipped, "title", "and noted");
  press("Escape", window);
  await until(() => !tourUp(), "it to end");
  $("display-list").querySelector('[data-target="title"] input').click();
  await drawn();
});

test("the tour is offered again in the settings", async () => {
  $("open-settings").click();
  $("settings-tour").click();
  await until(() => tourUp() && !$("settings").open, "the tour, with the settings closed");
  $("tour-skip").click();
  await until(() => !tourUp(), "it to end");
});
