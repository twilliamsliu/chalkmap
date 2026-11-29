// What every settings-like dialog does alike: its own buttons close it, and the actions the toolbar and a shell's
// menus offer are looked at again once it has closed (after the close, so the focus is back where it goes).
import { syncActions } from "./actions.js";

/** Wires a dialog: `closers` close it; with `outside`, so does a click on the dimmed surround beyond its own box.
 * @param {HTMLDialogElement} dialog
 * @param {{closers?: HTMLElement[], outside?: boolean}} [how] */
export function wireDialog(dialog, { closers = [], outside = false } = {}) {
  for (const button of closers) button.addEventListener("click", () => dialog.close());
  if (outside) {
    dialog.addEventListener("click", (event) => {
      const box = dialog.getBoundingClientRect();
      const inside = event.clientX >= box.left && event.clientX <= box.right && event.clientY >= box.top && event.clientY <= box.bottom;
      if (event.target === dialog && !inside) dialog.close();
    });
  }
  for (const type of ["close", "cancel"]) dialog.addEventListener(type, () => setTimeout(syncActions));
}

/** Shows a dialog as modal, unless it is already open. */
export function openDialog(dialog) {
  if (!dialog.open) dialog.showModal();
}
