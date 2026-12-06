// A drawing that may take a while: says which step it is at and how long it has been, and offers to
// call it off. Over the sheet for a preview, which leaves the settings free; in front of everything
// for an export, a print or a file being opened, where nothing else should be touched meanwhile.
import { getFromServer, postJson } from "./api.js";

export const RENDER_PATIENCE_MS = 120000;   // how long a drawing may take before the page gives up on it

const SHOW_AFTER_MS = 500;     // a quick drawing shows no card at all
const TICK_MS = 500;
const PROGRESS_PATIENCE_MS = TICK_MS * 4;     // a progress answer later than this is skipped: the next tick asks again
const CANCEL_PATIENCE_MS = 5000;
const CANCEL_RETRY_MS = 300;

// A name for one request, so the server can be asked about it or told to drop it.
export function newJob() {
  if (window.crypto?.randomUUID) return window.crypto.randomUUID();
  return `job-${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

/** Tells the server to drop a drawing. It answers the drawing's own request, which then fails as cancelled.
 * @param {string} job
 * @returns {Promise<boolean>} whether the server knew the drawing: it may not have heard of it yet, or have answered it already */
export async function cancelJob(job) {
  try {
    const response = await postJson("/api/cancel", { job }, AbortSignal.timeout(CANCEL_PATIENCE_MS));
    return response.ok && (await response.json()).cancelled === true;
  } catch { return false; }    // the server is gone or busy: the request's own patience ends the wait
}

/** What the server says a request is doing now ("" when it does not know it). */
export async function stageOf(job) {
  try {
    const response = await getFromServer(`/api/progress?job=${encodeURIComponent(job)}`, AbortSignal.timeout(PROGRESS_PATIENCE_MS));
    return response.ok ? (await response.json()).stage || "" : "";
  } catch { return ""; }
}

/** Shows that `job` is under way until the returned function is called.
 * @param {{card: HTMLElement, dialog: HTMLDialogElement}} holders the card over the sheet and the dialog in front of everything
 * @param {{job: string, title: string, modal: boolean}} what
 * @returns {() => void} call when the request has been answered */
export function waiting(holders, { job, title, modal }) {
  const box = modal ? holders.dialog : holders.card;
  const part = (name) => box.querySelector(`.wait-${name}`);
  const began = performance.now();
  let over = false;
  const tick = async () => {
    part("seconds").textContent = `${Math.round((performance.now() - began) / 1000)} 秒`;
    const stage = await stageOf(job);
    if (!over && stage) part("stage").textContent = stage;
  };
  // Asked again until the server has heard of the drawing (a press in the first instant can beat the request there) or it is over.
  const cancel = async () => {
    part("cancel").disabled = true;
    part("cancel").textContent = "取消中⋯";
    while (!over && !(await cancelJob(job))) await new Promise((resolve) => setTimeout(resolve, CANCEL_RETRY_MS));
  };
  const onEscape = (event) => { event.preventDefault(); if (!part("cancel").disabled) cancel(); };
  part("title").textContent = title;
  part("stage").textContent = "";
  part("seconds").textContent = "";
  part("cancel").disabled = false;
  part("cancel").textContent = "取消";
  part("cancel").onclick = cancel;
  let shown = null;
  if (modal) {
    box.addEventListener("cancel", onEscape);
    if (!box.open) box.showModal();
  } else {
    shown = setTimeout(() => { box.hidden = false; }, SHOW_AFTER_MS);
  }
  const ticking = setInterval(tick, TICK_MS);
  return () => {
    over = true;
    clearInterval(ticking);
    clearTimeout(shown);
    part("cancel").onclick = null;
    if (modal) { box.removeEventListener("cancel", onEscape); if (box.open) box.close(); } else box.hidden = true;
  };
}

// Sends a request and waits at most `patienceMs` for it, so a drawing that never ends cannot leave
// the page waiting, with its buttons off, for ever. Meanwhile `title` shows with a way to call it off:
// over the sheet, or with `modal` in front of everything. Called off, the error thrown has `cancelled` set.
export async function post(path, body, patienceMs, title, modal = false, job = newJob()) {
  const done = waiting({ card: document.getElementById("busy"), dialog: document.getElementById("wait") }, { job, title, modal });
  let response;
  try {
    response = await postJson(path, { ...body, job }, AbortSignal.timeout(patienceMs));
  } catch (error) {
    if (error.name !== "TimeoutError") throw new Error("連不上出圖程式，請重新打開「地理出圖」。");
    cancelJob(job);            // the server would go on drawing something nobody waits for
    throw new Error(`等了 ${patienceMs / 1000} 秒還沒有結果，這一次先放棄。可以再試一次，或把範圍、解析度調小。`);
  } finally {
    done();
  }
  if (response.ok) return response;
  let answer = {};
  try { answer = await response.json(); } catch { /* not JSON: the status says what there is to say */ }
  throw Object.assign(new Error(answer.error || `伺服器回應 ${response.status}`), { cancelled: answer.cancelled === true });
}
