// Runs before the page is first painted, so the first frame already has the right look.
// Inside an application shell the page is a program's window (style.css: no hand over buttons, no text
// selection). The theme and the side of the settings panel are the user's, kept by prefs.js.
(function () {
  var root = document.documentElement;
  var mac = window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.chalkmap;
  var windows = window.chrome && window.chrome.webview;            // the Windows shell's WebView2 (shell/windows)
  if (mac || windows) root.dataset.hosted = "true";
  if (windows) root.dataset.system = "windows";                  // words that name the system's own (檔案總管, not Finder)
  var theme = "system";
  try { theme = localStorage.getItem("pref.theme") || theme; } catch (error) { /* storage is off */ }
  var dark = theme === "dark" || (theme !== "light" && window.matchMedia("(prefers-color-scheme: dark)").matches);
  root.dataset.theme = dark ? "dark" : "light";
  try { root.dataset.text = window.localStorage.getItem("pref.textSize") || "normal"; } catch (error) { root.dataset.text = "normal"; }
}());
