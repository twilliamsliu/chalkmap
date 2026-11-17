// How the user likes the program to look and be laid out. These belong to this computer, not to a map,
// so they are kept in the browser's storage and never in a recipe.
const PREFIX = "pref.";
// Each preference: the values offered, the first being the default.
export const OFFERED = {
  theme: ["system", "light", "dark"],
  panelSide: ["right", "left"],
  panelOpen: [true, false],
  pointer: ["both", "ring", "county", "none"],
  textSize: ["normal", "small", "large", "xlarge", "xxlarge", "huge"],
};
export const DEFAULTS = Object.freeze(Object.fromEntries(Object.entries(OFFERED).map(([key, values]) => [key, values[0]])));

function saved(store, key) {
  try {
    const text = store.getItem(PREFIX + key);
    return OFFERED[key].find((value) => String(value) === text);
  } catch {
    return undefined;      // storage is off: the default stands
  }
}

export function readPrefs(store) {
  return Object.fromEntries(Object.keys(OFFERED).map((key) => [key, saved(store, key) ?? DEFAULTS[key]]));
}

// The preferences with one changed, which is also saved. A value not offered changes nothing.
export function withPref(store, prefs, key, value) {
  if (!OFFERED[key]?.includes(value)) return prefs;
  try { store.setItem(PREFIX + key, String(value)); } catch { /* not remembered beyond this run */ }
  return { ...prefs, [key]: value };
}

// "light" or "dark": what a theme preference comes to on a system that is, or is not, set to dark.
export const shownTheme = (theme, systemDark) => (theme === "system" ? (systemDark ? "dark" : "light") : theme);
