// Asking the server. Every request the page sends with a body is JSON, sent alike.
//
// Each run of the server has a token of its own (editor/host.py), and answers no /api/ request without it:
// so no other program on the Mac, and no page from elsewhere, can drive it. The page is opened at an address
// that carries it (?token=...): the application shell is told it over its pipe, and a server run by hand prints it.
// It is read once, here, and sent with every request in a header. A picture cannot send a header: `apiAddress`
// puts the token in the picture's address instead.

const TOKEN_HEADER = "X-Chalkmap-Token";        // editor/host.py TOKEN_HEADER
const TOKEN_PARAMETER = "token";               // editor/host.py TOKEN_PARAMETER
const TOKEN = new URLSearchParams(globalThis.location?.search ?? "").get(TOKEN_PARAMETER) ?? "";
// How long a request is waited for when its caller names no patience of its own: a server that stopped answering
// must not leave the page blank or turning for ever. Long enough for a removal that waits for a drawing to end.
export const DEFAULT_PATIENCE_MS = 120000;
const patience = (signal) => signal ?? AbortSignal.timeout(DEFAULT_PATIENCE_MS);

/** `headers` with the token added.
 * @param {object} [headers]
 * @returns {object} */
const withToken = (headers = {}) => ({ ...headers, [TOKEN_HEADER]: TOKEN });

/** GETs `path` from the server. Errors are the caller's.
 * @param {string} path
 * @param {AbortSignal} [signal] without one, DEFAULT_PATIENCE_MS
 * @returns {Promise<Response>} */
export function getFromServer(path, signal) {
  return fetch(path, { headers: withToken(), signal: patience(signal) });
}

/** What a failed answer says: the server's own words, else its status.
 * @param {Response} response
 * @returns {Promise<string>} */
export async function errorOf(response) {
  let said = "";
  try { said = (await response.json()).error; } catch { /* not JSON: the status says what there is to say */ }
  return said || `伺服器回應 ${response.status}`;
}

/** GETs `path` and reads the answer as JSON; a failed answer throws with what it says.
 * @param {string} path
 * @param {AbortSignal} [signal]
 * @returns {Promise<object>} */
export async function getJson(path, signal) {
  const response = await getFromServer(path, signal);
  if (!response.ok) throw new Error(await errorOf(response));
  return response.json();
}

/** POSTs `body` as JSON. Errors are the caller's: each knows what failing means for it.
 * @param {string} path
 * @param {object} body
 * @param {AbortSignal} [signal] without one, DEFAULT_PATIENCE_MS
 * @returns {Promise<Response>} */
export function postJson(path, body, signal) {
  return fetch(path, { method: "POST", headers: withToken({ "Content-Type": "application/json" }), body: JSON.stringify(body), signal: patience(signal) });
}

/** The address of `path` with the token in it, for what is loaded without a header of its own (an <img>).
 * `extra` adds more to it (for one asked for again: not the copy the web view kept).
 * @param {string} path
 * @param {object} [extra]
 * @returns {string} */
export function apiAddress(path, extra = {}) {
  return `${path}?${new URLSearchParams({ ...extra, [TOKEN_PARAMETER]: TOKEN })}`;
}
