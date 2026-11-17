// What the page says about itself: the status line, an error over the sheet, the scale in the toolbar.
import { dom, s } from "./state.js";

// `action`, when given, is what the button beside the words does (a shell showing a saved file in the Finder).
export function showStatus(textContent, busy = false, action = null) {
  for (const line of [dom.status, dom.galleryStatus]) {       // the workbench's status bar, and the first screen's line
    line.textContent = textContent;
    line.dataset.busy = String(busy);
  }
  dom.status.title = textContent;      // in a narrow window the line is cut short: the whole of it on hover
  dom.page.dataset.busy = String(busy);
  dom.statusAction.hidden = !action;
  dom.statusAction.onclick = action;
}

// An error, over the sheet. On the first screen there is no sheet: it goes on that screen's status line.
export function showMessage(textContent) {
  dom.message.textContent = textContent || "";
  dom.message.hidden = !textContent;
  if (textContent && s.browsing) showStatus(textContent);
}

// The scale in the toolbar, between the zoom buttons.
export function showScale() {
  dom.scale.textContent = s.meta.view ? `1 : ${s.meta.view.scale.toLocaleString("zh-TW")}` : "—";
}
