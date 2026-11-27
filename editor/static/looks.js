// How the program looks and is laid out, as the user likes it: theme, panel, text size. The rail and the settings dialog.
import { showTab, currentTab } from "./controls.js";
import { segments } from "./gallery.js";
import { withPref, shownTheme } from "./prefs.js";
import { $, dom, storage, s } from "./state.js";
import { tellHost } from "./shell.js";
import { syncActions } from "./actions.js";
import { tell } from "./store.js";

const systemDark = window.matchMedia("(prefers-color-scheme: dark)");

const THEMES = [["system", "跟隨系統"], ["light", "淺色"], ["dark", "深色"]];

const SIDES = [["left", "靠左"], ["right", "靠右"]];

const POINTERS = [["both", "光圈＋縣市"], ["ring", "光圈"], ["county", "縣市"], ["none", "關閉"]];

const TEXT_SIZES = [["small", "小"], ["normal", "標準"], ["large", "大"], ["xlarge", "特大"], ["xxlarge", "超大"], ["huge", "最大"]];

// Changes one preference and makes the page follow.
export function prefer(key, value) {
  // Putting the panel away takes the control in use with it: the focus goes to the button that brings it back.
  const leaving = key === "panelOpen" && !value && dom.form.contains(document.activeElement);
  s.prefs = withPref(storage, s.prefs, key, value);
  applyPrefs(key);
  if (leaving) dom.togglePanel.focus();
}

// Marks, on the rail, the tab whose panel is showing; none while the panel is put away.
export function markRail() {
  for (const tab of dom.rail.querySelectorAll("[data-tab]")) {
    tab.setAttribute("aria-pressed", String(s.prefs.panelOpen && tab.dataset.tab === currentTab()));
  }
}

// Makes the page look and lie as the preferences say, and tells a shell the theme so its window matches.
// `changed` is the preference just changed, if one was: what follows the preferences is told which.
export function applyPrefs(changed = null) {
  const root = document.documentElement;
  root.dataset.theme = shownTheme(s.prefs.theme, systemDark.matches);
  root.dataset.text = s.prefs.textSize;
  segments(dom.prefText, TEXT_SIZES, s.prefs.textSize, (value) => prefer("textSize", value));
  segments(dom.prefPointer, POINTERS, s.prefs.pointer, (value) => prefer("pointer", value));
  segments(dom.focusPointer, POINTERS, s.prefs.pointer, (value) => prefer("pointer", value));
  dom.work.dataset.side = s.prefs.panelSide;
  dom.work.dataset.panel = s.prefs.panelOpen ? "open" : "closed";
  dom.togglePanelLabel.textContent = s.prefs.panelOpen ? "收起" : "展開";
  dom.togglePanel.setAttribute("aria-expanded", String(s.prefs.panelOpen));
  segments(dom.prefTheme, THEMES, s.prefs.theme, (value) => prefer("theme", value));
  segments(dom.prefSide, SIDES, s.prefs.panelSide, (value) => prefer("panelSide", value));
  markRail();
  if (!s.visiting) tellHost("theme", { theme: s.prefs.theme });      // a shell keeps it for its next launch: not a look tried for one visit
  tell("prefs", changed);       // the desk may be wider or narrower than it was, and the pointer look otherwise
}

// A press on the rail: the tab comes forward; pressed again while showing, the panel is put away.
function pickTab(key) {
  if (s.prefs.panelOpen && currentTab() === key) return prefer("panelOpen", false);
  showTab(dom.form, key);
  if (!s.prefs.panelOpen) prefer("panelOpen", true);
  markRail();
}

// Brings the settings dialog up.
export function openSettings() {
  if (!dom.settings.open) dom.settings.showModal();
  syncActions();           // menus and keys stand down while it is up
}

// The rail, the settings dialog, and the system changing between light and dark.
export function bindLooks() {
  for (const tab of dom.rail.querySelectorAll("[data-tab]")) tab.addEventListener("click", () => pickTab(tab.dataset.tab));
  dom.togglePanel.addEventListener("click", () => prefer("panelOpen", !s.prefs.panelOpen));
  for (const id of ["open-settings", "open-settings-gallery"]) $(id).addEventListener("click", openSettings);
  $("close-settings").addEventListener("click", () => dom.settings.close());
  dom.settings.addEventListener("click", (event) => {       // a click on the dimmed surround, outside the dialog's own box
    const box = dom.settings.getBoundingClientRect();
    const inside = event.clientX >= box.left && event.clientX <= box.right && event.clientY >= box.top && event.clientY <= box.bottom;
    if (event.target === dom.settings && !inside) dom.settings.close();
  });
  for (const type of ["close", "cancel"]) dom.settings.addEventListener(type, () => setTimeout(syncActions));
  dom.settings.addEventListener("toggle", syncActions);
  systemDark.addEventListener("change", () => applyPrefs());
}
