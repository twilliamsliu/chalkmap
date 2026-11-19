// The terms of use, agreed to once on this computer (editor/terms.py keeps the record), and then the offer
// of a tour. Until they are agreed to nothing else on the page can be used: actions.js allows nothing while
// the dialog is up, and a shell's menus follow that.
import { $, dom, s } from "./state.js";
import { tellHost } from "./shell.js";
import { syncActions } from "./actions.js";
import { startTour } from "./tour.js";

let version = null;                    // the version of the terms shown, which is the one agreed to
let settled = false;                   // the terms are agreed to
const waiting = [];                    // what came before they were and the dialog was put away, such as a file opened from the Finder at launch

/** Does `then` now, or once the terms are agreed to and the dialog is put away. */
export function whenAgreed(then) {
  if (settled && !dom.welcome.open) then();
  else waiting.push(then);
}

// The dialog is away and the terms agreed to: the page may be used, and what waited goes on.
function release() {
  syncActions();
  for (const then of waiting.splice(0)) then();
}

// The terms as the page shows them: headings, lines of a list, and paragraphs; the text is never read as markup.
function setOut(text) {
  const holder = $("terms-text");
  const nodes = [];
  let list = null;
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (line.startsWith("- ")) {
      if (!list) { list = document.createElement("ul"); nodes.push(list); }
      const item = document.createElement("li");
      item.textContent = line.slice(2);
      list.append(item);
      continue;
    }
    list = null;
    if (!line) continue;
    const [tag, words] = line.startsWith("## ") ? ["h4", line.slice(3)] : line.startsWith("# ") ? ["h3", line.slice(2)] : ["p", line];
    const node = document.createElement(tag);
    node.textContent = words;
    nodes.push(node);
  }
  holder.replaceChildren(...nodes);
  holder.scrollTop = 0;
}

const STAGES = { terms: ["welcome-terms", "terms-text"], declined: ["welcome-declined", "terms-again"], tour: ["welcome-tour", "tour-now"] };

// Shows one stage of the dialog, names the dialog after it, and puts the focus in it.
function stage(name) {
  for (const [key, [id]] of Object.entries(STAGES)) $(id).hidden = key !== name;
  const [id, first] = STAGES[name];
  dom.welcome.setAttribute("aria-labelledby", $(id).querySelector("h2").id || "welcome-title");
  if (dom.welcome.open) $(first).focus();
}

function problem(text) {
  $("terms-problem").textContent = text;
  $("terms-problem").hidden = !text;
}

// Reads the terms and whether they are agreed to here. Null when the server cannot say.
async function fetchTerms() {
  try {
    const response = await fetch("/api/terms");
    if (!response.ok) throw new Error(`伺服器回應 ${response.status}`);
    return await response.json();
  } catch (error) {
    return { failed: error.message };
  }
}

async function showTerms() {
  let terms = await fetchTerms();
  try {
    if (!terms.failed) setOut(String(terms.text));
  } catch (error) {
    terms = { failed: error.message };         // terms that cannot be shown are not agreed to: the dialog stays
  }
  if (terms.failed) {
    version = null;
    $("terms-text").replaceChildren();
    problem(`讀不到使用條款（${terms.failed}）。請關掉程式再打開一次。`);
    $("terms-accept").disabled = true;
    return terms;
  }
  version = terms.version;
  problem("");
  $("terms-accept").disabled = false;
  return terms;
}

async function accept() {
  $("terms-accept").disabled = true;
  try {
    const response = await fetch("/api/terms", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ version }) });
    if (response.status === 409) {
      await showTerms();
      return problem("使用條款剛剛更新了，請再讀一次。");
    }
    if (!response.ok) {
      let said = "";
      try { said = (await response.json()).error; } catch { /* the status says it */ }
      throw new Error(said || `伺服器回應 ${response.status}`);
    }
    settled = true;
    stage("tour");
  } catch (error) {
    problem(`沒有記下同意：${error.message}`);
  } finally {
    $("terms-accept").disabled = version === null;
  }
}

function decline() {
  if (s.options.hosted) return tellHost("quit", {}, true);      // a program closes; a browser tab is the user's to close
  stage("declined");
}

function close(tour) {
  dom.welcome.close();
  release();
  if (tour) startTour();               // after a file that waited has begun to open: the tour waits for it, and shows it round
}

export function bindWelcome() {
  $("terms-accept").addEventListener("click", accept);
  $("terms-decline").addEventListener("click", decline);
  $("terms-again").addEventListener("click", () => stage("terms"));
  $("tour-now").addEventListener("click", () => close(true));
  $("tour-later").addEventListener("click", () => close(false));
  // Escape does not put the terms aside: they are answered with a button. A browser may close the dialog on a
  // second Escape all the same; then it comes straight back.
  dom.welcome.addEventListener("cancel", (event) => { if (!settled) event.preventDefault(); });
  dom.welcome.addEventListener("close", () => {
    if (!settled) return dom.welcome.showModal();
    release();
  });
  $("tour-again-hint").textContent = s.options.hosted ? "之後可以從選單「輔助說明 → 導覽」再看一次。" : "之後可以從「設定」裡的「重看導覽」再看一次。";
}

/** Asks for the terms to be agreed to when they have not been, on this computer, at this version. */
export async function askForTerms() {
  const terms = await showTerms();
  if (terms.accepted) {
    settled = true;
    return release();
  }
  dom.welcome.showModal();
  stage("terms");
  syncActions();
}
