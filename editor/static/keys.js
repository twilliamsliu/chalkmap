// The menu keys as each system writes them. They are given the Mac's way (shell/mac/AppMenu.swift); under the
// Windows shell (shell/windows/AppMenu.cs, app.js WINDOWS_KEYS) ⌘ is Ctrl and ⇧ is Shift, and a few differ.

const WINDOWS_OWN = { "⌘R": "F5", "⌥⌘I": "Ctrl+\\" };     // Windows' own key for these, not a spelling of the Mac's

export const onWindows = () => document.documentElement.dataset.system === "windows";

/** "⇧⌘S" on a Mac, "Ctrl+Shift+S" on Windows.
 * @param {string} mac the key as the Mac menus write it */
export function keyLabel(mac) {
  if (!onWindows()) return mac;
  return WINDOWS_OWN[mac] ?? mac.replace(/⇧⌘/g, "Ctrl+Shift+").replace(/⌘/g, "Ctrl+");
}

/** The help menu's name: 輔助說明 on a Mac, 說明 on Windows. */
export const helpMenu = () => (onWindows() ? "說明" : "輔助說明");
