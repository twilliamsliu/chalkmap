// Small pictures of the maps opened or saved lately, for the list on the first screen. A shell names each
// file by a key that stands for where it is; the picture is kept in this browser's storage under that key.
const PREFIX = "recentPicture.";
const WIDTH_PX = 120;
const QUALITY = 0.72;

/** Keeps a small copy of the picture on screen as the picture of the file `key` stands for.
 * @param {Storage} store
 * @param {string} key
 * @param {HTMLImageElement} image a drawn picture */
export function keepPicture(store, key, image) {
  if (!key || !image.naturalWidth) return;
  const canvas = document.createElement("canvas");
  canvas.width = WIDTH_PX;
  canvas.height = Math.round(WIDTH_PX * image.naturalHeight / image.naturalWidth);
  const pen = canvas.getContext("2d");
  pen.fillStyle = "#ffffff";
  pen.fillRect(0, 0, canvas.width, canvas.height);
  pen.drawImage(image, 0, 0, canvas.width, canvas.height);
  try { store.setItem(PREFIX + key, canvas.toDataURL("image/jpeg", QUALITY)); } catch { /* storage is off or full: the list shows names only */ }
}

/** @param {Storage} store @param {string} key @returns {string | null} the picture's address, if one was kept */
export function pictureOf(store, key) {
  try {
    const kept = store.getItem(PREFIX + key);
    return kept?.startsWith("data:image/jpeg;base64,") ? kept : null;
  } catch { return null; }
}

/** Drops the pictures of files no longer in the list.
 * @param {Storage} store @param {string[]} keys the keys still listed */
export function forgetOthers(store, keys) {
  try {
    const stale = Object.keys(store).filter((name) => name.startsWith(PREFIX) && !keys.includes(name.slice(PREFIX.length)));
    for (const name of stale) store.removeItem(name);
  } catch { /* storage is off: nothing was kept */ }
}
