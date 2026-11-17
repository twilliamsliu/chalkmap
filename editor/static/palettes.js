// The user's own palettes. The colours of a map are in its recipe; what is kept here, in the browser's
// storage, is how this user likes to work: the custom palette used last, and the ones saved to use again.
const LAST = "palette.last";
const SAVED = "palette.saved";
export const SAVED_LIMIT = 8;
const COLOUR = /^#[0-9a-f]{6}$/;

/** @param {unknown} value @param {number} count @returns {boolean} whether it is `count` colours written #rrggbb in lower case */
export const isPalette = (value, count) => Array.isArray(value) && value.length === count
  && value.every((colour) => typeof colour === "string" && COLOUR.test(colour));

const channels = (colour) => [1, 3, 5].map((at) => parseInt(colour.slice(at, at + 2), 16));
const written = (rgb) => `#${rgb.map((value) => Math.round(value).toString(16).padStart(2, "0")).join("")}`;

/** `count` colours in even steps from `first` to `last`.
 * @param {string} first @param {string} last @param {number} count @returns {string[]} */
export function blend(first, last, count) {
  const [from, to] = [channels(first), channels(last)];
  return Array.from({ length: count }, (_, step) => written(from.map((value, at) => value + (to[at] - value) * step / (count - 1))));
}

/** The palettes with `palette` at the front, once, and no more of them than SAVED_LIMIT.
 * @param {string[][]} palettes @param {string[]} palette @returns {string[][]} */
export const withSaved = (palettes, palette) => [palette, ...palettes.filter((kept) => kept.join() !== palette.join())].slice(0, SAVED_LIMIT);

/** @param {string[][]} palettes @param {number} index @returns {string[][]} the palettes without the one at `index` */
export const withoutSaved = (palettes, index) => palettes.filter((_, at) => at !== index);

/** The browser's storage, or a stand-in that keeps nothing when storage is turned off.
 * @returns {Pick<Storage, "getItem" | "setItem">} */
export function browserStore() {
  try { return window.localStorage; } catch { return { getItem: () => null, setItem: () => {} }; }
}

function read(store, key) {
  try { return JSON.parse(store.getItem(key)); } catch { return null; }      // storage is off, or what is there is not ours
}

function write(store, key, value) {
  try { store.setItem(key, JSON.stringify(value)); } catch { /* not remembered beyond this map */ }
}

/** @param {Storage} store @param {number} count @returns {string[] | null} the custom palette used last on this computer */
export function lastPalette(store, count) {
  const kept = read(store, LAST);
  return isPalette(kept, count) ? kept : null;
}

/** @param {Storage} store @param {string[]} palette */
export const rememberLast = (store, palette) => write(store, LAST, palette);

/** @param {Storage} store @param {number} count @returns {string[][]} the palettes saved on this computer, newest first */
export function savedPalettes(store, count) {
  const kept = read(store, SAVED);
  return Array.isArray(kept) ? kept.filter((palette) => isPalette(palette, count)).slice(0, SAVED_LIMIT) : [];
}

/** @param {Storage} store @param {string[][]} palettes */
export const keepSaved = (store, palettes) => write(store, SAVED, palettes);
