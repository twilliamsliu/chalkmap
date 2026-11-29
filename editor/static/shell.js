// Talking to an application shell around the page, when there is one, and asking before a map with
// unsaved changes is replaced.
import { s, edited } from "./state.js";

const DISCARD_QUESTION = "這張圖有還沒儲存的更動。要放棄這些更動嗎？";

// Whether `action`, which replaces this map, may go ahead now. With unsaved changes a browser asks
// whether to throw them away; a shell asks whether to save them first, and answers later through
// `chalkmapEditor.proceed` (then `action` runs) or `chalkmapEditor.stay`.
export function mayLeave(action) {
  if (!edited()) return true;
  if (!s.options.hosted) return window.confirm(DISCARD_QUESTION);
  if (s.afterLeaving) return false;      // the shell's question is already up
  s.afterLeaving = action;
  tellHost("unsaved", { ask: ++s.asks });
  return false;
}

// Sends news to an application shell, if there is one. A report of how things stand is sent only when it
// differs from the last of its kind; a request (`request` true) is sent every time.
const told = new Map();

export function tellHost(kind, detail, request = false) {
  const handler = window.webkit?.messageHandlers?.chalkmap;
  const body = JSON.stringify({ kind, ...detail });
  if (!handler || (!request && told.get(kind) === body)) return;
  if (!request) told.set(kind, body);
  handler.postMessage(body);
}
