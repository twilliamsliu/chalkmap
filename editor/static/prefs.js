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

// How the pointer of focus mode looks: free values, each kept within what makes sense. `colour` is #rrggbb,
// `size` the ring's width in pixels, `strength` how solid ring and lit county are, in percent.
const LOOK_PREFIX = "pointer.";
export const LOOK_DEFAULTS = Object.freeze({ colour: "#e8590c", size: 56, strength: 100 });
export const LOOK_RANGES = Object.freeze({ size: [24, 160], strength: [20, 100] });
const LOOK_COLOUR = /^#[0-9a-f]{6}$/;

// `value` as that setting takes it, or undefined when it is not one it can take.
function lookValue(key, value) {
  if (key === "colour") return typeof value === "string" && LOOK_COLOUR.test(value.toLowerCase()) ? value.toLowerCase() : undefined;
  if (!Object.hasOwn(LOOK_RANGES, key)) return undefined;
  const number = typeof value === "string" && value.trim() !== "" ? Number(value) : value;
  const [low, high] = LOOK_RANGES[key];
  return typeof number === "number" && Number.isFinite(number) ? Math.round(Math.min(high, Math.max(low, number))) : undefined;
}

export function readLook(store) {
  return Object.fromEntries(Object.keys(LOOK_DEFAULTS).map((key) => {
    let kept;
    try { kept = lookValue(key, store.getItem(LOOK_PREFIX + key)); } catch { kept = undefined; }      // storage is off
    return [key, kept ?? LOOK_DEFAULTS[key]];
  }));
}

// The look with one setting changed, which is also saved. A value it cannot take changes nothing; a number out of range is brought in.
export function withLook(store, look, key, value) {
  const taken = lookValue(key, value);
  if (taken === undefined) return look;
  try { store.setItem(LOOK_PREFIX + key, String(taken)); } catch { /* not remembered beyond this run */ }
  return { ...look, [key]: taken };
}
