// Asking the server. Every request the page sends with a body is JSON, sent alike.

/** POSTs `body` as JSON. Errors are the caller's: each knows what failing means for it.
 * @param {string} path
 * @param {object} body
 * @param {AbortSignal} [signal]
 * @returns {Promise<Response>} */
export function postJson(path, body, signal) {
  return fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal });
}
