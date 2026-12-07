// What every page test starts with. run.py puts this in front of a test file; together they are the body of
// an async function that the shell runs in the editor page (`--page-test`), in the real web view, with the
// real server behind it. The shell stands aside: the test hears what the page tells it and answers itself.
const TICK_MS = 50;
// How long a step may take. A computer starting with nothing prepared (an automatic build) is given longer: every
// waiting is stretched by PAGE_TEST_DATA.slow (tests/page/run.py, from CHALKMAP_TEST_SLOW).
const SLOW = PAGE_TEST_DATA.slow ?? 1;
const PATIENCE_MS = 20000 * SLOW;
const $ = (id) => document.getElementById(id);
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

class Failed extends Error {}
const check = (ok, what) => { if (!ok) throw new Failed(what); };
const equal = (got, want, what) => check(JSON.stringify(got) === JSON.stringify(want), `${what}: got ${JSON.stringify(got)}, wanted ${JSON.stringify(want)}`);

// Waits until `condition()` is truthy and gives its value. Says what was awaited when it never comes.
async function until(condition, what, patience = PATIENCE_MS) {
  patience = patience === PATIENCE_MS ? patience : patience * SLOW;       // a test's own patience is stretched too
  const end = performance.now() + patience;
  for (;;) {
    const value = condition();
    if (value) return value;
    if (performance.now() > end) throw new Failed(`waited ${patience} ms for: ${what} (status: "${$("status").textContent}", message: "${$("message").textContent}")`);
    await sleep(TICK_MS);
  }
}

// What the page has told the shell, newest last, and the latest of each kind.
const heard = [];
const latest = {};
window.pageTestHeard = (news) => { heard.push(news); latest[news.kind] = news; };
for (const text of backlog) window.pageTestHeard(JSON.parse(text));      // what the page said before this script began
const can = (what) => latest.actions?.can?.[what] === true;
// Waits for the page to report that these may (true) or may not (false) be done: its reports arrive a moment after the fact.
const canBe = (wanted) => until(() => Object.entries(wanted).every(([what, allowed]) => can(what) === allowed),
  `the page to allow ${JSON.stringify(wanted)} (it says ${JSON.stringify(latest.actions?.can)})`, 5000);
const reported = (wanted, what) => until(() => Object.entries(wanted).every(([key, value]) => latest.document?.[key] === value),
  `${what}: the document to be reported as ${JSON.stringify(wanted)} (it is ${JSON.stringify(latest.document)})`, 5000);

// The page as a user finds it.
const status = () => $("status").textContent;
const onGallery = () => !$("gallery").hidden;
// Drawing, about to draw (a change waits a moment before it is drawn), or waiting in front of everything.
const working = () => $("page").dataset.busy === "true" || $("page").dataset.due === "true" || !$("busy").hidden || $("wait").open;
// Drawings finished so far: the page counts them on the sheet (data-drawn), whatever the status line says.
// `drawn()` waits for one that has not been waited for yet, so a change is not taken as drawn because the
// drawing before it still shows as done.
const finished = () => Number($("page").dataset.drawn ?? 0);
let awaited = finished();
async function drawn(what = "a finished drawing", patience = PATIENCE_MS) {
  await until(() => finished() > awaited && !working(), what, patience);
  awaited = finished();
}
const press = (key, target = document, more = {}) => target.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true, cancelable: true, ...more }));
const spot = (name) => [...document.querySelectorAll("#spots .spot")].find((s) => s.getAttribute("aria-label").startsWith(name));
const group = (title) => [...document.querySelectorAll("#controls .group")].find((g) => g.querySelector(".group-title span").textContent === title);
const fieldOf = (holder, label) => [...holder.querySelectorAll(".field")].find((f) => f.querySelector(".field-label")?.textContent === label)?.querySelector("select, input");
const labelled = (text, within = document) => [...within.querySelectorAll("label")].find((l) => l.textContent.trim() === text)?.querySelector("input");
function choose(control, value, event = "change") {
  check(control, `no control to set to ${value}`);
  control.value = value;
  control.dispatchEvent(new Event(event, { bubbles: true }));
}
// The layers tab: adding one from the library, and a tool of one on the map ("eye", "up", "down", "remove").
const addLayer = (id) => {
  $("add-layer").click();
  const item = document.querySelector(`#library [data-layer="${id}"]`);
  check(item && !item.disabled, `the library offers ${id}`);
  item.click();
};
const layerTool = (id, tool) => document.querySelector(`#controls [data-layer="${id}"] [data-tool="${tool}"]`);
const segment = (holder, text) => [...holder.children].find((b) => b.textContent === text);
const pressed = (holder) => [...holder.children].find((b) => b.getAttribute("aria-pressed") === "true")?.textContent;

// Starts a map from a template and waits for its first drawing.
async function start(template, sheet = true) {
  await until(() => window.chalkmapEditor && document.querySelector(`[data-template="${template}"]`), "the first screen");
  document.querySelector(`[data-template="${template}"]`).click();
  $("start-template").click();
  await drawn(`the first drawing of ${template}`);
  // A map starts on the canvas; the tests of the sheet go over to it, as "排版出圖" does.
  if (!sheet) return;
  $("layout-mode").click();
  await until(() => !working() && $("page").dataset.drawn && document.querySelector("#spots .spot"), "the sheet");
}

// Keeps what the page would save or export, instead of letting it leave: [{name, text}] newest last.
const saved = [];
const blobs = new Map();
const realCreate = URL.createObjectURL.bind(URL);
URL.createObjectURL = (blob) => { const address = realCreate(blob); blobs.set(address, blob); return address; };
HTMLAnchorElement.prototype.click = function click() {
  const blob = blobs.get(this.href);
  if (!this.download || !blob) return;
  const entry = { name: this.download, type: blob.type, size: blob.size, text: null };
  saved.push(entry);
  if (blob.type === "application/json") blob.text().then((text) => { entry.text = text; });
};
// The recipe as the page would save it now.
async function recipeNow() {
  const before = saved.length;
  window.chalkmapEditor.run("saveAs");
  const entry = await until(() => saved.length > before && saved[saved.length - 1].text !== null && saved[saved.length - 1], "the recipe to be handed over");
  return JSON.parse(entry.text);
}

// Stands in for the server on some requests. `rules` is [{path, respond(request) -> Response | Promise<Response> | null}]:
// the first rule for the path that gives an answer is used; with null the real server is asked.
const pageFetch = window.fetch.bind(window);
// What a test asks the server itself carries the run's token, as the page's own requests do (editor/static/api.js).
// The page's requests are passed on as they are: one that forgets the token must fail here as it would in use.
const SERVER_TOKEN = new URLSearchParams(location.search).get("token") ?? "";
const realFetch = (input, init = {}) => pageFetch(input, { ...init, headers: { ...(init.headers || {}), "X-Chalkmap-Token": SERVER_TOKEN } });
let rules = [];
const requests = [];           // every request made, {path, body}
window.fetch = async (input, init = {}) => {
  const path = String(input).split("?")[0];
  let body = null;
  try { body = init.body ? JSON.parse(init.body) : null; } catch { body = null; }
  const request = { path, body, query: String(input).split("?")[1] || "" };
  requests.push(request);
  for (const rule of rules) {
    if (rule.path !== path) continue;
    const answer = await rule.respond(request);
    if (answer) return answer;
  }
  return pageFetch(input, init);
};
const answer = (statusCode, payload) => new Response(JSON.stringify(payload), { status: statusCode, headers: { "Content-Type": "application/json" } });
// Makes drawings slow: each waits until `release()` is called, or until it is cancelled, which the fake server answers as the real one does.
function slowServer(paths = ["/api/render", "/api/export"]) {
  const waiting = new Map();   // job -> {go, cancelled}
  let stage = "準備河川資料";
  rules = [
    ...paths.map((path) => ({ path, respond: (request) => new Promise((resolve) => {
      waiting.set(request.body.job, { go: () => resolve(null), cancel: () => resolve(answer(409, { error: "已取消", cancelled: true })) });
    }) })),
    { path: "/api/cancel", respond: (request) => {
      const held = waiting.get(request.body.job);
      if (!held) return answer(200, { cancelled: false });
      waiting.delete(request.body.job);
      held.cancel();
      return answer(200, { cancelled: true });
    } },
    { path: "/api/progress", respond: () => answer(200, { stage }) },
  ];
  return {
    held: () => waiting.size,
    release() { for (const held of waiting.values()) held.go(); waiting.clear(); },
    say(text) { stage = text; },
    stop() { this.release(); rules = []; },
  };
}

// The tests of this file, run one after another in this one page; a failure does not stop the next.
const tests = [];
const test = (name, body) => tests.push({ name, body });
async function runTests() {
  const results = [];
  for (const { name, body } of tests) {
    try {
      await body();
      results.push({ name, ok: true });
    } catch (error) {
      results.push({ name, ok: false, why: error instanceof Failed ? error.message : `${error.name}: ${error.message}\n${error.stack || ""}` });
    }
  }
  return JSON.stringify(results);
}
