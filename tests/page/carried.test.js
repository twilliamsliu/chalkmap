// page-test: no data packs
// page-test: rivers carried
// The rivers as the application comes with them: there from the first launch, said to be the program's own,
// never added again or removed. The elevation model is still the teacher's to add.
const RIVERS = [`${PAGE_TEST_DATA.raw}/rivers/riverpoly.zip`, `${PAGE_TEST_DATA.raw}/rivers/rivertrib.zip`];
const ADDING_PATIENCE_MS = 60000;
const card = (id) => document.querySelector(`[data-template="${id}"]`);
const pack = (id) => $("packs").querySelector(`[data-pack="${id}"]`);
const result = () => $("packs-result").textContent;

test("the rivers template is open from the first launch; those needing the elevation model are not", async () => {
  await until(() => window.chalkmapEditor && card("density"), "the first screen");
  equal(card("rivers").dataset.locked, "false", "rivers");
  for (const id of ["contours", "region"]) equal(card(id).dataset.locked, "true", `${id} locked`);
  check(card("region").textContent.includes("需要加裝地形圖資"), `region asks only for the elevation model: ${card("region").textContent}`);
});

test("the data dialog says the rivers come with the program, and offers no removing them", async () => {
  window.chalkmapEditor.run("packs");
  await until(() => $("packs").open && pack("rivers"), "the data dialog");
  equal(pack("rivers").dataset.state, "carried", "the rivers' state");
  check(pack("rivers").textContent.includes("程式內附"), `says so: ${pack("rivers").textContent}`);
  check(!pack("rivers").querySelector(".pack-remove"), "no Remove for the rivers");
  for (const number of ["25781", "25780"]) check(pack("rivers").textContent.includes(number), `the data set ${number} is still credited`);
  check(!pack("rivers").textContent.includes("下載"), "nothing to download for the rivers");
  equal(pack("elevation").dataset.state, "missing", "the elevation model");
  check(pack("elevation").textContent.includes("178729"), "where to get the elevation model");
});

test("the rivers' zips dropped on the window are not added again, and the teacher is told why", async () => {
  window.chalkmapEditor.addData(RIVERS);
  await until(() => result().includes("程式已經附上"), "the answer", ADDING_PATIENCE_MS);
  equal(pack("rivers").dataset.state, "carried", "the rivers' state");
  $("packs-done").click();
});
