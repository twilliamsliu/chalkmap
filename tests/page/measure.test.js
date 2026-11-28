// Measuring in focus mode: clicked points give a distance or an area on a map of Taiwan, shown and never saved.

const clickAt = (fx, fy) => {
  const frame = $("frame").getBoundingClientRect();
  const at = { clientX: frame.left + frame.width * fx, clientY: frame.top + frame.height * fy, button: 0, bubbles: true, cancelable: true };
  $("frame").dispatchEvent(new PointerEvent("pointerdown", at));
  $("frame").dispatchEvent(new PointerEvent("pointerup", at));
};
const said = () => (document.querySelector(".measure-label").hidden ? null : document.querySelector(".measure-label").textContent);
const dots = () => document.querySelectorAll(".measures .measure-dot").length;

test("points clicked along the map give the distance along them, and do not move the map", async () => {
  await start("density");
  $("focus-mode").click();
  equal(pressed($("focus-measure")), "不量", "nothing is measured until asked");
  segment($("focus-measure"), "量距離").click();
  clickAt(0.4, 0.3);
  equal([dots(), said()], [1, "再點下一個點"], "one point asks for the next");
  clickAt(0.4, 0.7);
  check(/^距離約 [\d,.]+ 公里$/.test(said()) && dots() === 2, `two points give a distance: ${said()}`);
  clickAt(0.4005, 0.7);
  equal(dots(), 2, "a click on the last point again (a double click's second) adds none");
  await sleep(800);
  equal((await recipeNow()).view, null, "the map was not dragged");
  press("Enter", $("focus-measure-clear"));
  equal(dots(), 2, "Enter on a button is the button's: the measurement is neither ended nor changed");
  press("Backspace");
  equal(dots(), 1, "Backspace takes the last point back");
  press("Escape");
  check(dots() === 0 && said() === null && !$("leave-focus").hidden, "Escape takes the measuring away, and focus mode stays");
});

test("points round an area give its size and perimeter; Escape with nothing measured leaves focus mode", async () => {
  segment($("focus-measure"), "量面積").click();
  clickAt(0.3, 0.3);
  clickAt(0.6, 0.3);
  equal(said(), "再點幾個點圍出範圍", "two points are not yet an area");
  clickAt(0.6, 0.6);
  check(/^面積約 [\d,.]+ (平方公里|公頃)（周長約 [\d,.]+ (公里|公尺)）$/.test(said()), `three points give an area: ${said()}`);
  press("Enter");
  clickAt(0.2, 0.2);
  equal(dots(), 1, "after Enter, the next click starts a new measurement");
  $("focus-measure-clear").click();
  equal(dots(), 0, "the button clears it");
  press("Escape");
  check($("leave-focus").hidden, "with nothing measured Escape ends focus mode");
  $("focus-mode").click();
  equal(pressed($("focus-measure")), "不量", "focus mode begins again with no tool");
  press("Escape");
});

test("a measurement kept on the map becomes notes: its lines and what it comes to", async () => {
  $("focus-mode").click();
  segment($("focus-measure"), "量距離").click();
  check($("focus-measure-keep").hidden, "nothing to keep yet");
  clickAt(0.4, 0.3);
  clickAt(0.45, 0.6);
  clickAt(0.5, 0.7);
  check(!$("focus-measure-keep").hidden, "two segments can be kept");
  const before = (await recipeNow()).notes.length;
  $("focus-measure-keep").click();
  await drawn();
  const notes = (await recipeNow()).notes;
  equal(notes.length, before + 3, "two lines and a word");
  check(notes.slice(-3, -1).every((n) => n.type === "line" && n.anchor === "map"), "lines held on the map");
  check(/^約 [\d,.]+ (公里|公尺)$/.test(notes[notes.length - 1].text), `the distance: ${notes[notes.length - 1].text}`);
  check(dots() === 0, "the measuring is cleared");
  press("Escape");
});
