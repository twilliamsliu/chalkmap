// The data sets beyond the core (geomaps/packs.py), each the user's to install, update and remove: the elevation
// model and the rivers; and the active faults, which this version does not offer. The dialog that says
// where to get one and installs it, and what the rest of the page asks of them: which are there, which a recipe needs,
// and the note beside the sheet when a map draws one not added.
import { el } from "./elements.js";
import { $, dom, s } from "./state.js";
import { tellHost } from "./shell.js";
import { showStatus } from "./status.js";
import { syncActions } from "./actions.js";
import { tell } from "./store.js";
import { cancelJob, newJob, stageOf } from "./wait.js";
import { getFromServer, postJson } from "./api.js";
import { packsDrawn } from "./layers-controls.js";
import { copyButton } from "./copy.js";
import { openGuide } from "./pack-guide.js";

const ADD_PATIENCE_MS = 15 * 60 * 1000;     // the elevation model takes about a quarter of a minute; a slow disk, more
const REMOVE_PATIENCE_MS = 15 * 60 * 1000;  // removing waits for a drawing or an export under way to finish
const CONFIRM_MS = 4000;                    // how long "確定移除？" waits for the second press
const STATE_WORDS = { ok: "已安裝", missing: "還沒安裝", broken: "有問題" };
const DRAWS = { elevation: "等高線與地形暈渲", rivers: "河川", faults: "活動斷層" };     // what is not drawn without each

const packsNow = () => s.options?.packs ?? [];
export const packNamed = (id) => packsNow().find((pack) => pack.id === id);
export const available = (id) => packNamed(id)?.available === true;
const offered = (id) => packNamed(id)?.offered !== false;
const nameOf = (id) => packNamed(id)?.name ?? id;

// The data sets a recipe draws that are not added, by id. A world map draws none.
export function missingOf(recipe) {
  return packsDrawn(recipe).filter((pack) => !available(pack));
}

// "地形" or "地形和河川": for sentences about what is missing.
export const namesOf = (ids) => ids.map(nameOf).join("和");

// The data sets a template needs that are not added. Its picture is not drawn without them.
export const lockedOf = (template) => (template?.needs ?? []).filter((pack) => !available(pack));

// Which data set the dialog shows on its right: the one last picked, or the first one that is not there yet.
let shown = null;
let unseenOutcome = false;          // an install ended while the dialog was closed: its words wait for it to open
let lastStage = ["準備中", null];   // the install's last [words, percent], for the dialog opened meanwhile
let listsTaken = 0;                 // how many lists of data sets were taken: an answer to an older ask is not

function whatPack(pack) {
  const parts = pack.parts;
  if (pack.offered === false) return ["withheld", "本版不提供"];
  if (pack.available) return ["ok", "已安裝"];
  if (parts.some((p) => p.state === "broken")) return ["broken", "有問題"];
  if (parts.some((p) => p.state === "ok")) return ["partial", `還差${parts.filter((p) => p.state !== "ok").map((p) => p.title).join("、")}`];
  return ["missing", "還沒安裝"];
}

// What a part's state says.
function partState(part) {
  if (part.state === "ok") return `${part.edition}${part.verified ? "" : "（程式沒有驗證過這個版本）"}`;
  return part.state === "broken" ? `有問題：${part.problem}，請重新安裝` : STATE_WORDS[part.state];
}

// The left of the dialog: every data set, its state at a glance. A list of buttons; the one shown is pressed.
function packTab(pack) {
  const [state, words] = whatPack(pack);
  const button = el("button", { type: "button", class: "pack-tab", "data-pack": pack.id, "data-state": state,
    "aria-pressed": String(pack.id === shown) }, [
    el("span", { class: "pack-dot", "aria-hidden": "true" }),
    el("span", { class: "pack-tab-name", text: pack.name }),
    el("span", { class: "pack-tab-state", text: words }),
  ]);
  button.addEventListener("click", () => { shown = pack.id; fillDialog(); dom.packsList.querySelector(`[data-pack="${pack.id}"]`)?.focus(); });
  return button;
}

// A numbered step of getting a data set.
const step = (n, body) => el("li", { class: "pack-step" }, [el("span", { class: "pack-step-n", text: String(n), "aria-hidden": "true" }), el("div", { class: "pack-step-body" }, body)]);

// The steps from an address to an installed data set: copy it, paste it in a browser, drag the zip in.
// The address is text in a button that copies it, never a link: nothing here opens a site.
function addressSteps(address, what, size) {
  return el("ol", { class: "pack-steps" }, [
    step(1, [el("p", { text: `複製${what}的下載網址` }), copyButton(address, "下載網址", "pack-address")]),
    step(2, [el("p", {}, ["貼到瀏覽器的", el("b", { text: "網址列" }), `，就會開始下載 zip（${size}）`])]),
    step(3, [el("p", {}, ["把下載的 zip ", el("b", { text: "拖進這個視窗" }), "，或按下面的「選擇檔案⋯」。不用解壓縮"])]),
  ]);
}

// Where a part comes from at the agency: the data set by name and number, each a button that copies it.
function agencyLine(part) {
  return el("div", { class: "pack-source" }, [
    el("p", { class: "pack-source-text" }, [`${part.title}：${part.agency}「`, el("b", { text: part.dataset }), "」",
      ...(part.number ? [`，資料集 ${part.number}`] : []), `。下載${part.download}。`, ...(part.note ? [part.note] : [])]),
    el("div", { class: "pack-keywords" }, [
      el("span", { class: "pack-keywords-label", text: part.number ? "到「政府資料開放平臺」搜尋：" : "搜尋：" }),
      copyButton(part.dataset, "資料集名稱"), ...(part.number ? [copyButton(part.number, "資料集編號")] : []),
    ]),
  ]);
}

// How to get a data set: a Chalkmap data pack when there is one, the file's own address when the program knows
// it, and always the agency's data set, for when either has moved.
function howToGet(pack) {
  const guided = pack.parts.find((part) => part.direct);
  const ways = [];
  if (pack.bundle) {
    ways.push(el("section", { class: "pack-way", "data-way": "bundle" }, [
      el("h4", { text: "安裝 Chalkmap 整理好的圖資包" }),
      el("p", { class: "pack-way-note", text: "機關的檔案原樣放在一個 zip 裡，一次裝好。" }),
      addressSteps(pack.bundle, "圖資包", pack.bundleSize)]));
  } else if (guided) {
    const guide = el("button", { type: "button", class: "quiet pack-guide-open", text: "下載不了？看怎麼在政府網站找到這個檔案" });
    guide.addEventListener("click", () => openGuide(guided));
    ways.push(el("section", { class: "pack-way", "data-way": "direct" }, [
      el("h4", { text: `從機關下載（${guided.directEdition}）` }),
      addressSteps(guided.direct, guided.title, "約 250 MB"), guide]));
  }
  ways.push(el("section", { class: "pack-way", "data-way": "agency" }, [
    el("h4", { text: ways.length ? "或自己到機關網站下載" : "到機關網站下載" }),
    ...pack.parts.map(agencyLine)]));
  return ways;
}

function removeButton(pack) {
  const button = el("button", { type: "button", class: "quiet pack-remove", text: "移除" });
  let armed = null;
  button.addEventListener("click", () => {
    if (!armed) {
      button.textContent = "確定移除？";
      button.dataset.armed = "true";
      armed = setTimeout(() => { armed = null; button.textContent = "移除"; delete button.dataset.armed; }, CONFIRM_MS);
      return;
    }
    clearTimeout(armed);
    removePack(pack.id);
  });
  return button;
}

// The right of the dialog: one data set, what is installed of it, and how to get, update or remove it.
function packDetail(pack) {
  const [state, words] = whatPack(pack);
  const held = pack.parts.some((part) => part.state !== "missing");
  const canChange = !s.adding && s.options.canAddData;
  const head = el("header", { class: "pack-head" }, [
    el("div", {}, [el("h3", { class: "pack-name", text: pack.name }), el("p", { class: "pack-use", text: `畫${pack.usedFor}用` })]),
    el("span", { class: "pack-badge", text: words }), ...(held && canChange ? [removeButton(pack)] : [])]);
  const body = [head];
  if (state === "withheld") {
    body.push(el("p", { class: "pack-note", text: `之前安裝的${pack.name}圖資還在這台電腦上，這個版本不會用到它，可以移除。` }));
  } else {
    if (held) {
      body.push(el("ul", { class: "pack-parts" }, pack.parts.map((part) => el("li", { class: "pack-part", "data-state": part.state }, [
        el("span", { class: "pack-part-name", text: part.title }), el("span", { class: "pack-part-state", text: partState(part) })]))));
    }
    if (state === "ok") {
      body.push(el("details", { class: "pack-update" }, [
        el("summary", { text: "更新：換成機關的新版" }),
        el("p", { class: "pack-note", text: "照下面的方式取得新版後拖進來，會取代現在這一份；不認得的版本會先問你。" }),
        ...howToGet(pack)]));
    } else {
      body.push(...howToGet(pack));
    }
  }
  return el("section", { class: "pack-detail", "data-pack-detail": pack.id, "data-state": state }, body);
}

function fillDialog() {
  const listed = packsNow().filter((pack) => pack.offered !== false || pack.parts.some((part) => part.state !== "missing"));
  if (!listed.some((pack) => pack.id === shown)) shown = (listed.find((pack) => !pack.available) ?? listed[0])?.id ?? null;
  dom.packsList.replaceChildren(...listed.map(packTab));
  const pack = listed.find((one) => one.id === shown);
  const updateOpen = dom.packsDetail.querySelector(`[data-pack-detail="${shown}"] .pack-update`)?.open;
  dom.packsDetail.replaceChildren(...(pack ? [packDetail(pack)] : []));
  if (updateOpen) dom.packsDetail.querySelector(".pack-update")?.setAttribute("open", "");    // as the user left it
  dom.packsChoose.hidden = !s.options.canAddData;
  dom.packsChoose.disabled = s.adding;
  if (!s.options.canAddData) {
    dom.packsDetail.append(el("p", { class: "settings-note packs-browser",
      text: "在瀏覽器裡沒辦法安裝。請用「地理出圖」app，或在終端機執行 python3 prep/packs.py add 檔案。" }));
  }
}

// Opens the dialog. `wanted` names the data sets the user came for, to say so at the top. What the server
// says now is asked for as it opens: a data set may have been found damaged since, or added from elsewhere.
export function openPacks(wanted = []) {
  const toShow = wanted.find(offered);
  if (toShow) shown = toShow;
  fillDialog();
  const toAdd = wanted.filter(offered);
  if (s.installJob) progressBlock(...lastStage);
  else if (toAdd.length) say([{ kind: "info", text: `要先安裝${namesOf(toAdd)}的圖資。照右邊的步驟取得，再拖進這個視窗。` }]);
  else if (!dom.packs.open && !unseenOutcome && !s.adding) say([]);   // what an install said while the dialog was closed stays to be read
  unseenOutcome = false;
  delete $(WALL_BUTTON).dataset.problem;          // seen now
  if (!dom.packs.open) dom.packs.showModal();
  syncActions();
  refresh();
}

// The lines under the list: what the last adding did. `kind` is "good", "bad" or "info".
function say(lines, extra = []) {
  dom.packsResult.replaceChildren(...lines.map(({ kind, text }) => el("p", { class: "packs-line", "data-kind": kind, text })), ...extra);
}

function outcomeLines(answer) {
  return [
    ...answer.added.map((a) => ({ kind: "good", text: `已安裝${a.title}（${a.edition}${a.verified ? "" : "，未經驗證的版本"}）` })),
    ...answer.already.map((a) => ({ kind: "info", text: `${a.title}已經是這一版（${a.edition}），不用再安裝` })),
    ...answer.problems.map((p) => ({ kind: "bad", text: p.source ? `${p.source}：${p.error}` : p.error })),
  ];
}

// An edition the program does not know passed every check: the user decides whether to use it. Using it
// sends everything again, accepted: what is added already comes back as such, and nothing hangs on matching names.
// "No", the safe answer, is in focus, so that Return does not take an edition nobody looked at.
function askAboutUnverified(answer, paths) {
  const names = answer.unverified.map((u) => `${u.title}（${u.source}，${u.edition}）`).join("、");
  const question = el("div", { class: "packs-question" }, [
    el("p", { text: `${names}是程式沒有驗證過的版本。檔案的格式檢查都通過了，但機關可能改過內容，用了之後畫出來的圖請自己看過一次。要使用嗎？` }),
    el("div", { class: "packs-question-buttons" }, [
      el("button", { type: "button", class: "plain-button", text: "不要", onclick: () => say(outcomeLines(answer)) }),
      el("button", { type: "button", class: "primary", text: "仍要使用", onclick: () => addData(paths, true) }),
    ]),
  ]);
  say(outcomeLines(answer), [question]);
  question.querySelector(".plain-button").focus();
}

// The data sets now added: everything that shows them follows, and a map on screen is drawn again
// when what it can draw has changed.
function take(packs) {
  listsTaken += 1;
  const before = missingOf(s.recipe).join();
  s.options = { ...s.options, packs };
  if (dom.packs.open) fillDialog();
  tell("packs", { redraw: s.started && missingOf(s.recipe).join() !== before });
  syncActions();
}

// Asks the server for the list once; a second ask while the first is on its way waits for that answer instead.
let refreshing = false;
async function refresh() {
  if (refreshing) return refreshing;
  const asked = listsTaken;
  refreshing = (async () => {
    let packs = null;
    try {
      const response = await getFromServer("/api/packs");
      if (response.ok) packs = (await response.json()).packs;
    } catch { /* the server is gone: what the page says already stands */ }
    if (packs && listsTaken === asked) take(packs);      // a list taken since (an install's answer) is newer than this one
  })();
  try { await refreshing; } finally { refreshing = false; }
  return undefined;
}

// A drawing has come back. When the server left out a layer the page thought could be drawn, the page's list
// is out of date (a data set damaged since): it is asked for again, once for this drawing.
export function checkDrawn(meta) {
  if ((meta?.missingPacks ?? []).some(available)) refresh();
}

// Where an install under way shows how it goes: in 圖資管理, and while that is closed, the status line under the map
// (it opens 圖資管理 when pressed) and, on the template wall, the button that opens it.
const WALL_BUTTON = "open-packs-gallery";
const PROGRESS_TICK_MS = 500;
const CANCEL_RETRY_MS = 300;

/** Sets a progress bar (.progress > .progress-fill): `percent` from 0 to 100, or null for under way, how far unknown. */
function setProgress(bar, percent) {
  if (percent === null) {
    bar.dataset.indeterminate = "true";
    bar.removeAttribute("aria-valuenow");
    return;
  }
  delete bar.dataset.indeterminate;
  bar.style.setProperty("--done", `${percent}%`);
  bar.setAttribute("aria-valuenow", String(percent));
}

// "讀取數值地形模型 45%" -> ["讀取數值地形模型", 45]; a stage with no figure -> [stage, null].
function stageParts(stage) {
  const match = /^(.*?)\s*(\d+)%$/.exec(stage);
  return match ? [match[1], Number(match[2])] : [stage, null];
}

function showInstalling(stage) {
  const [what, percent] = stageParts(stage);
  const words = what || "準備中";
  lastStage = [words, percent];
  const status = $("status-install");
  status.hidden = false;
  status.querySelector(".status-install-text").textContent = `安裝中：${words}${percent === null ? "" : ` ${percent}%`}`;
  setProgress(status.querySelector(".progress"), percent);
  const wall = $(WALL_BUTTON);
  wall.dataset.installing = percent === null ? "⋯" : `${percent}%`;
  delete wall.dataset.problem;
  if (dom.packs.open) progressBlock(words, percent);
}

// At the dialog's foot: what is being done, a bar of how far, and a way to call it off. Made once, then only updated,
// so that the button keeps its focus and its "取消中⋯".
function progressBlock(words, percent) {
  let block = dom.packsResult.querySelector(".packs-progress");
  if (!block) {
    const cancel = el("button", { type: "button", class: "plain-button packs-cancel", text: "取消安裝" });
    cancel.addEventListener("click", async () => {
      const job = s.installJob;
      cancel.disabled = true;
      cancel.textContent = "取消中⋯";
      // A press in the first instant can beat the install to the server: asked again until it is heard, or over.
      while (s.installJob === job && !(await cancelJob(job))) await new Promise((resolve) => setTimeout(resolve, CANCEL_RETRY_MS));
    });
    block = el("div", { class: "packs-progress" }, [
      el("div", { class: "packs-progress-head" }, [el("span", { class: "packs-progress-text" }), el("span", { class: "packs-progress-figure" })]),
      el("span", { class: "progress", role: "progressbar", "aria-label": "安裝進度", "aria-valuemin": "0", "aria-valuemax": "100" }, [el("span", { class: "progress-fill" })]),
      el("div", { class: "packs-progress-foot" }, [
        el("span", { class: "packs-progress-note", text: "可以關掉這個視窗繼續編輯地圖，裝好之後會告訴你。" }), cancel]),
    ]);
    say([], [block]);
  }
  block.querySelector(".packs-progress-text").textContent = `安裝中：${words}`;
  block.querySelector(".packs-progress-figure").textContent = percent === null ? "" : `${percent}%`;
  setProgress(block.querySelector(".progress"), percent);
}

// The install is over: the status line lets go of it; the wall's button keeps a mark only if it failed unseen.
function doneInstalling(wentWrong) {
  $("status-install").hidden = true;
  const wall = $(WALL_BUTTON);
  delete wall.dataset.installing;
  if (wentWrong && !dom.packs.open) wall.dataset.problem = "true";
}

/** Installs the data sets in files and folders the shell handed over, in the background: the dialog may be closed and
 * the map worked on meanwhile. One install at a time; another handed over meanwhile is told to wait.
 * @param {string[]} paths
 * @param {boolean} accept whether an edition the program does not know may be used */
export async function addData(paths, accept = false) {
  if (!Array.isArray(paths) || !paths.length) return;
  if (!dom.packs.open) openPacks();
  if (s.adding) {
    const progress = dom.packsResult.querySelector(".packs-progress");
    return say([{ kind: "bad", text: s.installJob ? "正在安裝，等這一份裝完再加下一份。" : "正在移除圖資，等它完成再安裝。" }], progress ? [progress] : []);
  }
  const job = newJob();
  s.adding = true;
  s.installJob = job;
  fillDialog();
  showInstalling("");
  syncActions();
  let asking = false;                       // one poll at a time: a slow answer is not overtaken by the next
  const ticking = setInterval(async () => {
    if (asking) return;
    asking = true;
    const stage = await stageOf(job);
    asking = false;
    if (s.installJob === job && stage) showInstalling(stage);
  }, PROGRESS_TICK_MS);
  let answer = null;
  let failure = null;
  try {
    const response = await postJson("/api/packs/add", { paths: paths.map(String), accept, job }, AbortSignal.timeout(ADD_PATIENCE_MS));
    answer = await response.json().catch(() => ({}));
    if (!response.ok) failure = { text: answer.error || `伺服器回應 ${response.status}`, cancelled: answer.cancelled === true };
  } catch (error) {
    if (error.name === "TimeoutError") await cancelJob(job);
    failure = { text: error.name === "TimeoutError" ? "等太久還沒有結果，這一次先放棄，可以再試一次。" : "連不上出圖程式，沒有安裝。" };
  } finally {
    clearInterval(ticking);
    s.adding = false;
    s.installJob = null;
  }
  if (!failure && !Array.isArray(answer?.added)) failure = { text: "出圖程式的回答讀不出來，沒有安裝。" };
  const done = !failure;
  doneInstalling((Boolean(failure) && !failure.cancelled) || Boolean(done && answer.problems?.length));
  if (!dom.packs.open) unseenOutcome = true;           // said below, to be read when the dialog opens
  lastStage = ["準備中", null];
  if (failure) say([{ kind: failure.cancelled ? "info" : "bad", text: failure.text }]);
  else if (answer.unverified?.length) { if (!dom.packs.open) openPacks(); askAboutUnverified(answer, paths); }
  else say(outcomeLines(answer));
  if (done && answer.added.length) showStatus(`已安裝${answer.added.map((a) => a.title).join("、")}，可以用了`);
  else if (failure && !failure.cancelled && !dom.packs.open) showStatus("圖資沒有安裝成功，打開「圖資管理」看原因");
  if (answer?.packs) take(answer.packs);
  else await refresh();
  if (dom.packs.open) fillDialog();
  syncActions();
  if (dom.packs.open && !dom.packs.contains(document.activeElement)) (dom.packsChoose.hidden ? $("packs-done") : dom.packsChoose).focus();
}

// Removing waits for a drawing under way to finish (it may be reading the files): meanwhile nothing else is added or removed.
async function removePack(id) {
  if (s.adding) return;
  s.adding = true;
  fillDialog();
  say([{ kind: "info", text: `移除${nameOf(id)}的圖資中⋯（正在出圖的話，等它畫完）` }]);
  syncActions();
  let answer = {};
  let ok = false;
  try {
    const response = await postJson("/api/packs/remove", { pack: id }, AbortSignal.timeout(REMOVE_PATIENCE_MS));
    ok = response.ok;
    answer = await response.json();
  } catch {
    answer = { error: "連不上出圖程式，沒有移除。" };
  } finally {
    s.adding = false;
  }
  say([ok ? { kind: "info", text: `已移除${nameOf(id)}的圖資` } : { kind: "bad", text: answer.error || "沒有移除" }]);
  if (answer.packs) take(answer.packs);
  else await refresh();
  fillDialog();
  syncActions();
  $("packs-done").focus();
}

// Beside the sheet, for as long as it is so: the map has a layer whose data set is not added.
// Only shows: asking the server again is checkDrawn's, so that showing never leads to showing again.
// A data set this version does not offer is said apart: there is nothing to add, so the alert leads to the layers instead.
export function showPackAlert() {
  const missing = s.started && !s.browsing ? missingOf(s.recipe) : [];
  dom.packAlert.hidden = !missing.length;
  if (!missing.length) return;
  const draws = (ids) => ids.map((id) => DRAWS[id] ?? nameOf(id)).join("和");
  const toAdd = missing.filter(offered);
  const withheld = missing.filter((id) => !offered(id));
  const sentences = [
    ...(toAdd.length ? [`還沒安裝${namesOf(toAdd)}的圖資，${draws(toAdd)}暫時不會畫出來`] : []),
    ...(withheld.length ? [`這個版本不提供${namesOf(withheld)}的圖資，${draws(withheld)}不會畫出來`] : []),
  ];
  const words = sentences.join("；");
  // Both at once is said short beside the sheet; the whole of it is in the title.
  const short = toAdd.length && withheld.length ? `還沒安裝${namesOf(toAdd)}；本版不提供${namesOf(withheld)}` : words;
  dom.packAlert.dataset.leads = toAdd.length ? "packs" : "layers";
  dom.packAlert.replaceChildren(el("span", { text: short }), el("span", { text: toAdd.length ? "圖資管理" : "看圖層" }));
  dom.packAlert.title = `${words}。${toAdd.length ? "點一下看怎麼安裝。" : "點一下到圖層分頁，可以留著或拿掉。"}`;
  dom.packAlert.setAttribute("aria-label", dom.packAlert.title);
}

// To the layers tab, at the first card whose data set is not here.
function showMissingLayers() {
  $("rail")?.querySelector('[data-tab="layers"]')?.click();
  document.querySelector("#controls .layer-missing")?.scrollIntoView({ block: "nearest" });
}

export function bindPacks() {
  for (const id of ["open-packs-gallery", "open-packs"]) $(id).addEventListener("click", () => openPacks());
  $("packs-done").addEventListener("click", () => dom.packs.close());
  dom.packs.addEventListener("close", syncActions);
  $("status-install").addEventListener("click", () => openPacks());
  dom.packsChoose.addEventListener("click", () => { if (!s.adding) tellHost("chooseData", { ask: ++s.asks }, true); });
  dom.packAlert.addEventListener("click", () => (dom.packAlert.dataset.leads === "layers" ? showMissingLayers() : openPacks(missingOf(s.recipe))));
}
