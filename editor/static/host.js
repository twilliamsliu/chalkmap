// Runs before the page is first painted. Inside an application shell the page is a program's window:
// style.css then leaves out what the window's own title bar already says. (app.js sets the same mark
// again once the server confirms it; this only spares the first frame.)
if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.geomaps) {
  document.documentElement.dataset.hosted = "true";
}
