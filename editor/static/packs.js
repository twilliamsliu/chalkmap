// The data sets beyond the core (geomaps/packs.py): the elevation model and the active faults, which a teacher
// gets and adds, and the rivers, which the application comes with. The dialog that says where to get one and adds it, and
// what the rest of the page asks of them: which are there, which a recipe needs, and the note beside the
// sheet when a map draws one not added.
import { el } from "./elements.js";
import { $, dom, s } from "./state.js";
import { tellHost } from "./shell.js";
import { showStatus } from "./status.js";
import { syncActions } from "./actions.js";
import { tell } from "./store.js";
import { post } from "./wait.js";
import { getFromServer, postJson } from "./api.js";
import { packsDrawn } from "./layers-controls.js";

const ADD_PATIENCE_MS = 15 * 60 * 1000;     // the elevation model takes about a quarter of a minute; a slow disk, more
const CONFIRM_MS = 4000;                    // how long "確定移除？" waits for the second press
const STATE_WORDS = { ok: "已加裝", missing: "還沒加裝", broken: "有問題" };
const DRAWS = { elevation: "等高線與地形陰影", rivers: "河川", faults: "活動斷層" };     // what is not drawn without each

const packsNow = () => s.options?.packs ?? [];
export const packNamed = (id) => packsNow().find((pack) => pack.id === id);
export const available = (id) => packNamed(id)?.available === true;
const nameOf = (id) => packNamed(id)?.name ?? id;

// The data sets a recipe draws that are not added, by id. A world map draws none.
export function missingOf(recipe) {
  return packsDrawn(recipe).filter((pack) => !available(pack));
}

// "地形" or "地形和河川": for sentences about what is missing.
export const namesOf = (ids) => ids.map(nameOf).join("和");

// The data sets a template needs that are not added. Its picture is not drawn without them.
export const lockedOf = (template) => (template?.needs ?? []).filter((pack) => !available(pack));

function whatPack(pack) {
  const parts = pack.parts;
  if (pack.available && pack.carried) return ["carried", "程式內附"];
  if (pack.available) return ["ok", "已加裝"];
  if (parts.some((p) => p.state === "broken")) return ["broken", "有問題"];
  if (parts.some((p) => p.state === "ok")) return ["partial", `還差${parts.filter((p) => p.state !== "ok").map((p) => p.title).join("、")}`];
  return ["missing", "還沒加裝"];
}

// What a part's state says. One the program carries cannot be added again: if it is damaged, the program is.
function partState(part) {
  if (part.carried) return part.state === "ok" ? `程式附上（${part.edition}）` : "程式附上的檔案有問題，請重新安裝地理出圖";
  if (part.state === "ok") return `已加裝（${part.edition}${part.verified ? "" : "，程式沒有驗證過這個版本"}）`;
  return part.state === "broken" ? `有問題：${part.problem}，請重新加裝` : STATE_WORDS[part.state];
}

// Where to get a part: the agency and the data set by name, its number when it is on data.gov.tw, which file to
// download, and why it is the teacher's to add when there is more to say. Never a link: the teacher looks it up by name.
function whereFrom(part) {
  const number = part.number ? ["，資料集編號 ", el("b", { text: part.number })] : [];
  const download = part.carried ? "。" : `。下載${part.download}。`;
  return el("p", { class: "pack-where" }, [`${part.agency}「`, el("b", { text: part.dataset }), "」", ...number, download,
    ...(part.note && !part.carried ? [part.note] : [])]);
}

function partLine(part) {
  return el("li", { class: "pack-part", "data-state": part.state }, [
    el("div", { class: "pack-part-head" }, [el("span", { class: "pack-part-name", text: part.title }), el("span", { class: "pack-part-state", text: partState(part) })]),
    whereFrom(part),
  ]);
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

function packSection(pack) {
  const [state, words] = whatPack(pack);
  const held = !pack.carried && pack.parts.some((part) => part.state !== "missing");
  return el("section", { class: "pack", "data-pack": pack.id, "data-state": state }, [
    el("header", { class: "pack-head" }, [
      el("h3", { class: "pack-name", text: pack.name }), el("span", { class: "pack-use", text: `畫${pack.usedFor}用` }),
      el("span", { class: "pack-badge", text: words }), ...(held && !s.adding && s.options.canAddData ? [removeButton(pack)] : [])]),
    el("ul", { class: "pack-parts" }, pack.parts.map(partLine)),
  ]);
}

function fillDialog() {
  dom.packsList.replaceChildren(...packsNow().map(packSection));
  dom.packsChoose.hidden = !s.options.canAddData;
  dom.packsChoose.disabled = s.adding;
  if (!s.options.canAddData) {
    dom.packsList.append(el("p", { class: "settings-note packs-browser",
      text: "在瀏覽器裡沒辦法加裝。請用「地理出圖」app，或在終端機執行 python3 prep/packs.py add 檔案。" }));
  }
}

// Opens the dialog. `wanted` names the data sets the teacher came for, to say so at the top. What the server
// says now is asked for as it opens: a data set may have been found damaged since, or added from elsewhere.
export function openPacks(wanted = []) {
  fillDialog();
  if (wanted.length) say([{ kind: "info", text: `要先加裝${namesOf(wanted)}的圖資。照下面寫的下載，再拖進這個視窗。` }]);
  else if (!s.adding && !dom.packs.open) say([]);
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
    ...answer.added.map((a) => ({ kind: "good", text: `已加裝${a.title}（${a.edition}${a.verified ? "" : "，未經驗證的版本"}）` })),
    ...answer.already.map((a) => ({ kind: "info", text: `${a.title}已經是這一版（${a.edition}），不用再加裝` })),
    ...answer.problems.map((p) => ({ kind: "bad", text: p.source ? `${p.source}：${p.error}` : p.error })),
  ];
}

// An edition the program does not know passed every check: the teacher decides whether to use it. Using it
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
  const before = missingOf(s.recipe).join();
  s.options = { ...s.options, packs };
  if (dom.packs.open) fillDialog();
  tell("packs", { redraw: s.started && missingOf(s.recipe).join() !== before });
  syncActions();
}

// Asks the server for the list once; a second ask while the first is on its way waits for that answer instead.
let refreshing = false;
async function refresh() {
  if (refreshing) return;
  refreshing = true;
  let packs = null;
  try {
    const response = await getFromServer("/api/packs");
    if (response.ok) packs = (await response.json()).packs;
  } catch { /* the server is gone: what the page says already stands */ } finally {
    refreshing = false;
  }
  if (packs) take(packs);
}

// A drawing has come back. When the server left out a layer the page thought could be drawn, the page's list
// is out of date (a data set damaged since): it is asked for again, once for this drawing.
export function checkDrawn(meta) {
  if ((meta?.missingPacks ?? []).some(available)) refresh();
}

/** Adds the data sets in these files and folders (handed over by the shell), showing how it goes.
 * @param {string[]} paths absolute paths
 * @param {boolean} accept whether an edition the program does not know may be used */
export async function addData(paths, accept = false) {
  if (!Array.isArray(paths) || !paths.length) return;
  if (!dom.packs.open) openPacks();
  if (s.adding) return say([{ kind: "bad", text: "正在加裝，等這一次完成再加下一份。" }]);
  s.adding = true;
  fillDialog();
  say([{ kind: "info", text: "加裝中⋯" }]);
  syncActions();
  let answer = null;
  try {
    answer = await (await post("/api/packs/add", { paths: paths.map(String), accept }, ADD_PATIENCE_MS, "加裝圖資", true)).json();
  } catch (error) {
    // Called off, the server says what went in before, if anything did.
    say([{ kind: error.cancelled ? "info" : "bad", text: error.message }]);
  } finally {
    s.adding = false;
  }
  // What was added is said whatever the page then does with it.
  if (answer) {
    if (answer.unverified.length) askAboutUnverified(answer, paths);
    else say(outcomeLines(answer));
    if (answer.added.length) showStatus(`已加裝${answer.added.map((a) => a.title).join("、")}`);
    take(answer.packs);
  } else {
    await refresh();
  }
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
    const response = await postJson("/api/packs/remove", { pack: id });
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
export function showPackAlert() {
  const missing = s.started && !s.browsing ? missingOf(s.recipe) : [];
  dom.packAlert.hidden = !missing.length;
  if (!missing.length) return;
  const words = `還沒加裝${namesOf(missing)}的圖資，${missing.map((id) => DRAWS[id] ?? nameOf(id)).join("和")}暫時不會畫出來`;
  dom.packAlert.replaceChildren(el("span", { text: words }), el("span", { text: "圖資管理" }));
  dom.packAlert.title = `${words}。點一下看怎麼加裝。`;
  dom.packAlert.setAttribute("aria-label", dom.packAlert.title);
}

export function bindPacks() {
  $("open-packs-gallery").addEventListener("click", () => openPacks());
  $("packs-done").addEventListener("click", () => dom.packs.close());
  dom.packs.addEventListener("close", syncActions);
  // Escape while adding would hide how it is going: the adding is called off from its own card instead.
  dom.packs.addEventListener("cancel", (event) => { if (s.adding) event.preventDefault(); });
  dom.packsChoose.addEventListener("click", () => { if (!s.adding) tellHost("chooseData", { ask: ++s.asks }, true); });
  dom.packAlert.addEventListener("click", () => openPacks(missingOf(s.recipe)));
}
