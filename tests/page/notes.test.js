// Notes on the map: adding them, dragging them, and their staying on their place when the map moves.

const kindTab = (label) => [...document.querySelectorAll("#controls .note-kind")].find((button) => button.firstChild.textContent === label);
// The notes tab lists one kind at a time: a new note is added under its kind, and a row is there to use once its kind is listed and it is unfolded.
const add = (label) => { kindTab(label).click(); document.querySelector("#controls .note-new").click(); };
const row = (index) => document.querySelector(`#controls [data-note="${index}"]`);
function unfold(label, index) {
  kindTab(label).click();
  if (row(index).dataset.open !== "true") row(index).querySelector(".note-head").click();
  return row(index);
}
const handles = (kind) => [...document.querySelectorAll(`.notes-layer .note-${kind}`)];
const centre = (node) => { const box = node.getBoundingClientRect(); return [box.left + box.width / 2, box.top + box.height / 2]; };
function drag(node, dx, dy) {
  const [x, y] = centre(node);
  const at = (type, cx, cy) => node.dispatchEvent(new PointerEvent(type, { clientX: cx, clientY: cy, button: 0, pointerId: 1, bubbles: true }));
  at("pointerdown", x, y);
  at("pointermove", x + dx / 2, y + dy / 2);
  at("pointermove", x + dx, y + dy);
  at("pointerup", x + dx, y + dy);
}
const notesNow = async () => (await recipeNow()).notes;

test("a new text lies in the middle of the map, held on the map", async () => {
  await start("blank");
  $("rail").querySelector('[data-tab="notes"]').click();
  check(kindTab("文字") && kindTab("箭頭") && kindTab("線") && kindTab("方框") && kindTab("圓圈"), "a tab for each kind of note");
  check(kindTab("文字").getAttribute("aria-pressed") === "true" && !document.querySelector("#controls .note-row"), "texts are listed first, and there are none yet");
  add("文字");
  await drawn();
  const [note] = await notesNow();
  equal([note.type, note.anchor, note.text], ["text", "map", "文字"], "the note");
  check(Math.abs(note.at[0] - 120.7) < 0.6 && Math.abs(note.at[1] - 23.7) < 0.6, `about the middle of Taiwan: ${note.at}`);
  await until(() => handles("body").length === 1, "a handle over it");
  const [frame, handle] = [$("frame").getBoundingClientRect(), handles("body")[0].getBoundingClientRect()];
  check(Math.abs(handle.left + handle.width / 2 - (frame.left + frame.width / 2)) < 3, "the handle is in the middle of the map");
  await canBe({ undo: true });
  check(row(0).dataset.open === "true" && kindTab("文字").querySelector(".note-count").textContent === "1", "its settings are unfolded, and its kind counts one");
});

test("its words, size and look are set in the panel", async () => {
  choose(fieldOf(row(0), "文字"), "玉山 3,952 公尺");
  await drawn();
  const size = fieldOf(row(0), "大小");
  equal([size.type, size.min, size.max], ["range", "6", "72"], "the size is a bar to drag, up to large type");
  choose(size, "15");
  await drawn();
  labelled("粗體", row(0)).click();
  await drawn();
  const [note] = await notesNow();
  equal([note.text, note.size, note.bold, note.backed], ["玉山 3,952 公尺", 15, true, true], "the note");
  check(row(0).querySelector(".note-name").textContent.includes("玉山 3,952 公尺"), "the row is named after its words");
});

test("the backing behind a text can be made larger and paler, and goes with its switch", async () => {
  choose(fieldOf(row(0), "白底留邊"), "4");
  await drawn();
  choose(fieldOf(row(0), "白底深淺（愈大愈不透明）"), "40");
  await drawn();
  const [note] = await notesNow();
  equal([note.pad, note.shade], [4, 40], "the backing");
  labelled("文字後面墊白底", row(0)).click();
  await drawn();
  check(!fieldOf(row(0), "白底留邊"), "with no backing there is nothing to set of it");
  labelled("文字後面墊白底", row(0)).click();
  await drawn();
  equal([(await notesNow())[0].pad, fieldOf(row(0), "白底留邊").value], [4, "4"], "switched on again, it is as it was set");
});

test("type made too large for the map frame is said to reach out of it, on the status line and on its row", async () => {
  choose(fieldOf(row(0), "大小"), "72");
  await drawn();
  check(status().includes("超出地圖的圖框"), status());
  check(row(0).querySelector(".note-flag")?.textContent === "超出範圍", "the row is marked");
  check(row(0).querySelector(".note-warning")?.textContent.includes("超出地圖的圖框"), "and its settings say what to do");
  check(kindTab("文字").querySelector(".note-count").dataset.flagged === "true", "so is its kind");
  const alert = $("note-alert");
  check(!alert.hidden && alert.textContent.includes("玉山 3,952 公尺") && alert.textContent.includes("超出地圖的圖框"), `it is said over the sheet too: ${alert.textContent}`);
  $("refresh").click();
  await drawn();
  check(!status().includes("超出"), `the status line says it once, not at every drawing: ${status()}`);
  check(!alert.hidden && alert.textContent.includes("超出地圖的圖框"), "over the sheet it stays for as long as it is so");
  $("rail").querySelector('[data-tab="layers"]').click();
  row(0).querySelector(".note-head").click();
  alert.click();
  check(!document.querySelector('#controls .tab-panel[data-tab="notes"]').hidden && row(0).dataset.open === "true", "a click on it brings the note's settings forward");
  check(alert.getBoundingClientRect().right <= $("page").getBoundingClientRect().left + 40 || alert.getBoundingClientRect().bottom <= $("page").getBoundingClientRect().top + 40,
    "it lies in the desk's corner, not over the middle of the sheet");
  // With the preview left as it is, a change that makes the alert untrue takes it away at once: it never waits for a drawing.
  document.activeElement.blur();           // out of the note's text box, where Undo would be about the typing
  $("auto-update").click();
  window.chalkmapEditor.run("undo");
  check(alert.hidden, "gone with the Undo, before anything is drawn");
  window.chalkmapEditor.run("redo");
  check(!alert.hidden, "and back with the Redo: the picture on screen is of that note again");
  $("auto-update").click();
  await drawn();
  choose(fieldOf(row(0), "大小"), "15");
  await drawn();
  check(!row(0).querySelector(".note-flag") && status().includes("紙張") && alert.hidden, `made small again, nothing is said: ${status()}`);
});

test("a row folds to one line and unfolds again", async () => {
  row(0).querySelector(".note-head").click();
  check(row(0).dataset.open === "false" && !row(0).querySelector(".note-fields"), "folded");
  row(0).querySelector(".note-head").click();
  check(row(0).dataset.open === "true" && fieldOf(row(0), "文字"), "unfolded");
});

test("dragged on the map, a note moves to where it is dropped, in one step of Undo", async () => {
  const before = (await notesNow())[0].at;
  drag(handles("body")[0], 60, -40);
  await drawn();
  const after = (await notesNow())[0];
  check(after.anchor === "map" && after.at[0] > before[0] + 0.05 && after.at[1] > before[1] + 0.05, `east and north of ${before}: ${after.at}`);
  window.chalkmapEditor.run("undo");
  await drawn();
  equal((await notesNow())[0].at, before, "Undo puts it back");
  window.chalkmapEditor.run("redo");
  await drawn();
});

test("while a note is dragged, a tag by the pointer says how it will be held if let go there", async () => {
  const node = handles("body")[0];
  const [x, y] = centre(node);
  const frame = $("frame").getBoundingClientRect();
  const at = (type, cx, cy) => node.dispatchEvent(new PointerEvent(type, { clientX: cx, clientY: cy, button: 0, pointerId: 1, bubbles: true }));
  const tag = () => document.querySelector(".notes-layer .note-tag");
  at("pointerdown", x, y);
  at("pointermove", x + 20, y);
  check(tag() && !tag().hidden && tag().textContent === "跟著地圖", `all of it inside the frame: ${tag()?.textContent}`);
  // Its middle still inside the frame, its words over the frame's left edge: what can be seen decides, not the point it is set about.
  at("pointermove", frame.left + node.getBoundingClientRect().width / 2 - 6, y);
  check(tag().textContent === "固定在紙上", `some of it outside the frame: ${tag().textContent}`);
  at("pointercancel", x, y);
  check(!tag() || tag().hidden, "the tag goes when the drag ends");
  equal((await notesNow())[0].anchor, "map", "a drag that was called off changed nothing");
  check(row(0).querySelector(".note-held").textContent.startsWith("跟著地圖"), "its settings say how it is held");
});

test("a press that does not move brings the note's settings forward", async () => {
  $("rail").querySelector('[data-tab="layers"]').click();
  drag(handles("body")[0], 0, 0);
  check(!document.querySelector('#controls .tab-panel[data-tab="notes"]').hidden, "the notes tab");
  check(row(0).classList.contains("flash"), "its row is marked");
  equal((await notesNow()).length, 1, "and nothing was changed");
});

test("when the map moves the note stays on its place, and goes when its place leaves the frame", async () => {
  const held = (await notesNow())[0].at;
  const where = () => centre(handles("body")[0]);
  const before = where();
  $("zoom-in").click();
  await drawn();
  equal((await notesNow())[0].at, held, "the place it is held on has not changed");
  await until(() => handles("body").length === 1 && (Math.abs(where()[0] - before[0]) > 5 || Math.abs(where()[1] - before[1]) > 5), "the handle to have moved with the map");
  let said = "";
  for (let step = 0; step < 4; step += 1) { $("zoom-in").click(); await drawn(); if (status().includes("不在目前的畫面裡")) said = status(); }
  await until(() => handles("body").length === 0, "the handle to go once the place is out of the frame");
  check(!$("note-alert").hidden && $("note-alert").textContent.includes("不在畫面裡"), `said over the sheet, drawings later: ${$("note-alert").textContent}`);
  check(said.includes("玉山 3,952 公尺"), `the status line said so, by its words, at the drawing that lost it: ${said}`);
  check(row(0).textContent.includes("不在目前的畫面裡"), "the panel says where it has got to");
  row(0).querySelector(".data-line button").click();
  await drawn();
  await until(() => handles("body").length === 1, "it is brought back to the middle");
  check($("note-alert").hidden, "and nothing is said over the sheet any more");
  equal((await notesNow())[0].text, "玉山 3,952 公尺", "with its words");
  $("zoom-fit").click();
  await drawn();
});

test("dragged right after an Undo, a note lands by the drawing it was dragged on, not by the view to come", async () => {
  // Zoomed in, the picture is 1.5 times the fitted one. Undo asks for the fitted view again; until that is drawn, the
  // handles are still the zoomed picture's. A drag of 30 pixels then is 30 pixels of the zoomed picture: 20 of the fitted.
  drag(handles("body")[0], 70, 50);        // off the middle of the map, which zooming leaves where it is
  await drawn();
  await sleep(300);
  const fitted = centre(handles("body")[0]);
  $("zoom-in").click();
  await drawn();
  await until(() => handles("body").length === 1 && Math.abs(centre(handles("body")[0])[0] - fitted[0]) + Math.abs(centre(handles("body")[0])[1] - fitted[1]) > 2, "the zoomed handle");
  window.chalkmapEditor.run("undo");
  drag(handles("body")[0], 30, 0);
  await drawn();
  await until(() => $("scale").textContent !== "—" && handles("body").length === 1 && !working(), "the fitted map with the note moved");
  await sleep(600);
  const moved = centre(handles("body")[0])[0] - fitted[0];
  check(Math.abs(moved - 20) < 3, `moved ${moved.toFixed(1)} pixels of the fitted picture; 20 is right, 30 is the mistake`);
});

test("a note just changed cannot be dragged until the map is drawn again, and says so", async () => {
  const before = (await notesNow())[0].at;
  const server = slowServer();
  choose(fieldOf(row(0), "大小"), "12");
  await until(() => server.held() === 1, "the redraw to be on its way");
  drag(handles("body")[0], 40, 0);
  check(status().includes("等圖重畫好再拖"), status());
  server.stop();
  await drawn();
  equal((await notesNow())[0].at, before, "nothing moved");
});

test("the map inside a box can still be moved and zoomed", async () => {
  add("方框");
  await drawn();
  check(kindTab("方框").getAttribute("aria-pressed") === "true" && row(1).dataset.open === "true" && !row(0), "boxes are listed now, with the new one unfolded");
  const width = fieldOf(row(1), "粗細");
  equal([width.type, width.max], ["range", "12"], "a line's width is a bar to drag, up to a heavy line");
  choose(width, "8");
  await drawn();
  equal((await notesNow())[1].width, 8, "the width");
  equal(handles("body").length, 1, "only the text has a body to take hold of: the box has a grip on its edge");
  const grip = handles("middle").slice(-1)[0];
  const scale = $("scale").textContent;
  grip.dispatchEvent(new WheelEvent("wheel", { deltaY: -200, bubbles: true, cancelable: true }));
  await until(() => $("scale").textContent !== scale, "the wheel over a handle to zoom the map");
  await drawn();
  $("zoom-fit").click();
  await drawn();
});

test("a click inside a box brings its settings forward, as a click on a text does", async () => {
  unfold("文字", 0);
  $("rail").querySelector('[data-tab="layers"]').click();
  const [a, b] = handles("end").slice(-2).map(centre);
  const [x, y] = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
  const at = (type) => $("frame").dispatchEvent(new PointerEvent(type, { clientX: x, clientY: y, button: 0, pointerId: 1, bubbles: true }));
  at("pointerdown");
  at("pointerup");
  check(!document.querySelector('#controls .tab-panel[data-tab="notes"]').hidden, "the notes tab");
  check(kindTab("方框").getAttribute("aria-pressed") === "true" && row(1).dataset.open === "true" && row(1).classList.contains("flash"), "the box's row is unfolded and marked");
  equal((await notesNow()).length, 2, "and nothing was changed");
  row(1).querySelector(".note-remove").click();
  await drawn();
});

test("an arrow is dragged by its middle, and turned by its ends", async () => {
  add("箭頭");
  await drawn();
  await until(() => handles("end").length === 2 && handles("middle").length === 1, "its three handles");
  const start = (await notesNow())[1];
  equal([start.type, start.anchor], ["arrow", "map"], "the arrow");
  drag(handles("end")[1], 30, 20);
  await drawn();
  const turned = (await notesNow())[1];
  equal(turned.from, start.from, "the other end stays");
  check(turned.to[0] > start.to[0] && turned.to[1] < start.to[1], `the end dragged went east and south: ${turned.to}`);
  drag(handles("middle")[0], -20, 0);
  await drawn();
  const moved = (await notesNow())[1];
  check(moved.from[0] < turned.from[0] && moved.to[0] < turned.to[0], "both ends went west");
});

test("dragged off the map onto the margin, a note is held on the page", async () => {
  const page = $("page").getBoundingClientRect();
  const [x, y] = centre(handles("body")[0]);
  drag(handles("body")[0], page.left + 20 - x, page.top + 12 - y);
  await drawn();
  const said = status();                   // before the recipe is asked for, which takes the line
  const note = (await notesNow())[0];
  equal(note.anchor, "page", "held on the page");
  check(said.includes("現在固定在紙上"), `the status line says that it is held differently now: ${said}`);
  check(unfold("文字", 0).querySelector(".note-held").textContent.startsWith("固定在紙上"), "and so do its settings");
  check(note.at[0] < 12 && note.at[1] < 12, `in the top-left margin, in millimetres: ${note.at}`);
  $("zoom-in").click();
  await drawn();
  equal((await notesNow())[0].at, note.at, "and it stays there when the map moves");
  $("zoom-fit").click();
  await drawn();
});

test("a box is resized by a corner and can be filled; a note is deleted with its button", async () => {
  add("方框");
  await drawn();
  const box = (await notesNow())[2];
  drag(handles("end").slice(-1)[0], 40, 40);
  await drawn();
  const larger = (await notesNow())[2];
  equal(larger.from, box.from, "the other corner stays");
  check(larger.to[0] > box.to[0], "the corner dragged went east");
  labelled("裡面塗上淡淡的顏色", row(2)).click();
  await drawn();
  equal((await notesNow())[2].filled, true, "filled");
  kindTab("箭頭").click();
  row(1).querySelector(".note-remove").click();
  await drawn();
  equal((await notesNow()).map((note) => note.type), ["text", "box"], "the arrow is gone, the others keep their order");
});

test("a circle is given its radius in kilometres on the ground, and keeps its middle", async () => {
  add("圓圈");
  await drawn();
  const index = (await notesNow()).length - 1;
  const radius = row(index).querySelector('input[aria-label="半徑（公里）"]');
  check(radius && Number(radius.value) > 0, "a radius to type");
  radius.value = "20";
  radius.dispatchEvent(new Event("change"));
  await drawn();
  const circle = (await notesNow())[index];
  const middle = (n) => [(n.from[0] + n.to[0]) / 2, (n.from[1] + n.to[1]) / 2];
  check(Math.abs(circle.to[1] - circle.from[1]) > 0.35 && Math.abs(circle.to[1] - circle.from[1]) < 0.37, `40 km north to south: ${circle.from} ${circle.to}`);
  check(Math.abs(middle(circle)[0] - 120.7) < 0.6, "about where it was");
  equal(row(index).querySelector('input[aria-label="半徑（公里）"]').value, "20", "the radius it now has");
  row(index).querySelector(".note-remove").click();
  await drawn();
});

test("on a world map notes are held on the page", async () => {
  $("rail").querySelector('[data-tab="area"]').click();
  choose(fieldOf(group("地圖"), "地圖的範圍") ?? document.querySelector('#controls .tab-panel[data-tab="area"] select'), "world");
  await drawn("the world map");
  $("rail").querySelector('[data-tab="notes"]').click();
  check(status().includes("世界地圖上不會出現") && !status().includes("移回"), `the status line says why it is gone, and offers no way back that is not there: ${status()}`);
  check(unfold("方框", 1).textContent.includes("世界地圖上不會出現"), "a note held on Taiwan's map says it cannot show here");
  add("圓圈");
  await drawn();
  const notes = await notesNow();
  equal([notes.length, notes[2].type, notes[2].anchor], [3, "ellipse", "page"], "the new one is held on the page");
  check(document.querySelector('#controls .tab-panel[data-tab="notes"]').textContent.includes("世界地圖上的標註固定在紙上"), "and the panel says so");
});

test("saved and opened again, the notes are as they were", async () => {
  const notes = await notesNow();
  const asked = heard.filter((news) => news.kind === "unsaved").length;
  window.chalkmapEditor.openRecipe("標註.chalkmap", JSON.stringify(await recipeNow()), 3);
  await until(() => heard.filter((news) => news.kind === "unsaved").length === asked + 1, "the question about the changed map");
  window.chalkmapEditor.proceed();
  await until(() => status() === "已打開 標註.chalkmap", "the file to open");
  equal(await notesNow(), notes, "the same notes");
});
