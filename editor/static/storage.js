// The browser's storage, or a stand-in that keeps nothing when storage is turned off. A module of its own, with
// nothing of the page in it, so modules tested outside a browser can take it too.
export const storage = (() => {
  try { return window.localStorage; } catch { return { getItem: () => null, setItem: () => {}, removeItem: () => {} }; }
})();
