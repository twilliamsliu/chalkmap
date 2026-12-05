// Text a user copies to paste elsewhere: a data set's name to search for, the address of a file to download. Always a
// button that copies, never a link: nothing here opens a site, the user goes there themselves.
import { el } from "./elements.js";

const COPIED_MS = 2000;                     // how long a button says it was copied

// Puts text on the clipboard. The web view lets a page do so on a click; failing that, the old way, from a field.
// The field goes beside `from`, in its dialog: outside a modal dialog the page cannot be selected. Focus comes back to `from`.
export async function copyText(text, from = null) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const field = el("textarea", { class: "copy-field", "aria-hidden": "true", readonly: true });
    field.value = text;
    (from?.closest("dialog") ?? document.body).append(field);
    field.select();
    let done = false;
    try { done = document.execCommand("copy"); } catch { done = false; }
    field.remove();
    from?.focus();
    return done;
  }
}

/** A button showing `text` that copies it, and says so for a moment.
 * @param {string} text
 * @param {string} what what the text is, said in its labels: "資料集名稱", "下載網址"
 * @param {string} [extraClass] */
export function copyButton(text, what, extraClass = "") {
  const label = el("span", { class: "pack-keyword-text", text });
  const mark = el("span", { class: "pack-keyword-mark", text: "複製" });
  const asks = `複製${what}：${text}`;
  const button = el("button", { type: "button", class: `pack-keyword ${extraClass}`.trim(), title: `複製${what}`, "aria-label": asks }, [label, mark]);
  let timer = null;
  button.addEventListener("click", async () => {
    const done = await copyText(text, button);
    mark.textContent = done ? "已複製" : "沒有複製";
    button.setAttribute("aria-label", `${mark.textContent}：${text}`);
    button.dataset.copied = String(done);
    clearTimeout(timer);
    timer = setTimeout(() => { mark.textContent = "複製"; button.setAttribute("aria-label", asks); delete button.dataset.copied; }, COPIED_MS);
  });
  return button;
}
