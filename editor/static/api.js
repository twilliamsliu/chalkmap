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

/** `headers` with the token added.
 * @param {object} [headers]
 * @returns {object} */
const withToken = (headers = {}) => ({ ...headers, [TOKEN_HEADER]: TOKEN });

/** GETs `path` from the server. Errors are the caller's.
 * @param {string} path
 * @param {AbortSignal} [signal]
 * @returns {Promise<Response>} */
export function getFromServer(path, signal) {
  return fetch(path, { headers: withToken(), signal });
}

/** POSTs `body` as JSON. Errors are the caller's: each knows what failing means for it.
 * @param {string} path
 * @param {object} body
 * @param {AbortSignal} [signal]
 * @returns {Promise<Response>} */
export function postJson(path, body, signal) {
  return fetch(path, { method: "POST", headers: withToken({ "Content-Type": "application/json" }), body: JSON.stringify(body), signal });
}

/** The address of `path` with the token in it, for what is loaded without a header of its own (an <img>).
 * `extra` adds more to it (for one asked for again: not the copy the web view kept).
 * @param {string} path
 * @param {object} [extra]
 * @returns {string} */
export function apiAddress(path, extra = {}) {
  return `${path}?${new URLSearchParams({ ...extra, [TOKEN_PARAMETER]: TOKEN })}`;
}
