// What the paper sizes are called on the page: A4, A5, B5, and the 16:9 slide (geomaps/catalog.py PAGES).
const NAMES = { slide: ["投影片 16:9", "16:9"] };

/** A paper size's name; `short` for a small button. */
export const pageName = (key, short = false) => NAMES[key]?.[short ? 1 : 0] ?? key.toUpperCase();

/** What choosing a paper size changes: a slide is shown wide. */
export const pageChoice = (key) => ({ "page.size": key, ...(key === "slide" ? { "page.orientation": "landscape" } : {}) });
