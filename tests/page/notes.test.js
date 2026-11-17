// Notes on the map: adding them, dragging them, and their staying on their place when the map moves.

const addButton = (label) => [...document.querySelectorAll("#controls .note-new")].find((button) => button.textContent === `＋${label}`);
const row = (index) => document.querySelector(`#controls [data-note="${index}"]`);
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
  check(addButton("文字") && addButton("箭頭") && addButton("圓圈"), "the buttons that add notes");
  addButton("文字").click();
  await drawn();
  const [note] = await notesNow();
  equal([note.type, note.anchor, note.text], ["text", "map", "文字"], "the note");
  check(Math.abs(note.at[0] - 120.7) < 0.6 && Math.abs(note.at[1] - 23.7) < 0.6, `about the middle of Taiwan: ${note.at}`);
  await until(() => handles("body").length === 1, "a handle over it");
  const [frame, handle] = [$("frame").getBoundingClientRect(), handles("body")[0].getBoundingClientRect()];
  check(Math.abs(handle.left + handle.width / 2 - (frame.left + frame.width / 2)) < 3, "the handle is in the middle of the map");
  await canBe({ undo: true });
});

test("its words, size and look are set in the panel", async () => {
  choose(fieldOf(row(0), "文字"), "玉山 3,952 公尺");
  await drawn();
  choose(fieldOf(row(0), "大小"), "large");
  await drawn();
  labelled("粗體", row(0)).click();
  await drawn();
  const [note] = await notesNow();
  equal([note.text, note.size, note.bold, note.backed], ["玉山 3,952 公尺", "large", true, true], "the note");
  check(row(0).querySelector(".group-title").textContent.includes("玉山 3,952 公尺"), "the row is named after its words");
});

test("dragged on the map, a note moves to where it is dropped, in one step of Undo", async () => {
  const before = (await notesNow())[0].at;
  drag(handles("body")[0], 60, -40);
  await drawn();
  const after = (await notesNow())[0];
  check(after.anchor === "map" && after.at[0] > before[0] + 0.05 && after.at[1] > before[1] + 0.05, `east and north of ${before}: ${after.at}`);
  window.geomapsEditor.run("undo");
  await drawn();
  equal((await notesNow())[0].at, before, "Undo puts it back");
  window.geomapsEditor.run("redo");
  await drawn();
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
  for (let step = 0; step < 4; step += 1) { $("zoom-in").click(); await drawn(); }
  await until(() => handles("body").length === 0, "the handle to go once the place is out of the frame");
  check(row(0).textContent.includes("不在目前的畫面裡"), "the panel says where it has got to");
  row(0).querySelector(".data-line button").click();
  await drawn();
  await until(() => handles("body").length === 1, "it is brought back to the middle");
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
  window.geomapsEditor.run("undo");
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
  choose(fieldOf(row(0), "大小"), "medium");
  await until(() => server.held() === 1, "the redraw to be on its way");
  drag(handles("body")[0], 40, 0);
  check(status().includes("等圖重畫好再拖"), status());
  server.stop();
  await drawn();
  equal((await notesNow())[0].at, before, "nothing moved");
});

test("the map inside a box can still be moved and zoomed", async () => {
  addButton("方框").click();
  await drawn();
  equal(handles("body").length, 1, "only the text has a body to take hold of: the box has a grip on its edge");
  const grip = handles("middle").slice(-1)[0];
  const scale = $("scale").textContent;
  grip.dispatchEvent(new WheelEvent("wheel", { deltaY: -200, bubbles: true, cancelable: true }));
  await until(() => $("scale").textContent !== scale, "the wheel over a handle to zoom the map");
  await drawn();
  $("zoom-fit").click();
  await drawn();
  row(1).querySelector(".note-remove").click();
  await drawn();
});

test("an arrow is dragged by its middle, and turned by its ends", async () => {
  addButton("箭頭").click();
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
  const note = (await notesNow())[0];
  equal(note.anchor, "page", "held on the page");
  check(note.at[0] < 12 && note.at[1] < 12, `in the top-left margin, in millimetres: ${note.at}`);
  $("zoom-in").click();
  await drawn();
  equal((await notesNow())[0].at, note.at, "and it stays there when the map moves");
  $("zoom-fit").click();
  await drawn();
});

test("a box is resized by a corner and can be filled; a note is deleted with its button", async () => {
  addButton("方框").click();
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
  row(1).querySelector(".note-remove").click();
  await drawn();
  equal((await notesNow()).map((note) => note.type), ["text", "box"], "the arrow is gone, the others keep their order");
});

test("on a world map notes are held on the page", async () => {
  $("rail").querySelector('[data-tab="area"]').click();
  choose(fieldOf(group("地圖"), "地圖的範圍") ?? document.querySelector('#controls .tab-panel[data-tab="area"] select'), "world");
  await drawn("the world map");
  $("rail").querySelector('[data-tab="notes"]').click();
  check(row(1).textContent.includes("世界地圖上不會出現"), "a note held on Taiwan's map says it cannot show here");
  addButton("圓圈").click();
  await drawn();
  const notes = await notesNow();
  equal([notes.length, notes[2].type, notes[2].anchor], [3, "ellipse", "page"], "the new one is held on the page");
  check(document.querySelector('#controls .tab-panel[data-tab="notes"]').textContent.includes("世界地圖上的標註固定在紙上"), "and the panel says so");
});

test("saved and opened again, the notes are as they were", async () => {
  const notes = await notesNow();
  const asked = heard.filter((news) => news.kind === "unsaved").length;
  window.geomapsEditor.openRecipe("標註.geomap", JSON.stringify(await recipeNow()), 3);
  await until(() => heard.filter((news) => news.kind === "unsaved").length === asked + 1, "the question about the changed map");
  window.geomapsEditor.proceed();
  await until(() => status() === "已打開 標註.geomap", "the file to open");
  equal(await notesNow(), notes, "the same notes");
});
