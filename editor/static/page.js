// The sheet on the desk: its size, the parts of the drawing that can be clicked, and the settings a click leads to.
import { el } from "./elements.js";
import { showTab } from "./controls.js";
import { editInPlace, placeInPlace } from "./inline.js";
import { placeNotes } from "./annotate.js";
import { dom, s, typing } from "./state.js";
import { showStatus } from "./status.js";
import { set, on, tell } from "./store.js";
import { prefer, markRail } from "./looks.js";
import { measureDrawn } from "./measure.js";

// The things on the sheet that can be clicked in the preview, by the server's names for them.
const SPOT_NAMES = { title: "標題", subtitle: "副標題", legend: "圖例", northArrow: "指北針", scaleBar: "比例尺", insets: "插圖框", locator: "定位圖" };       // the sources are not listed: they are always printed, and have no setting to jump to

const FLASH_MS = 1700;               // how long a setting stays marked after its element was clicked (style.css .flash)

// The sheet's texts that can be typed where they stand: their sizes in points, as translate.py sets them (wide page, narrow page).
const TYPED_IN_PLACE = { title: { points: [20, 15], bold: true }, subtitle: { points: [10.5, 9], bold: false } };

const WIDE_PAGE_MM = 190;

// Sizes the sheet to fit the desk and lays the draggable frame over the map.
export function placePage() {
  if (!s.meta.page) return;
  const room = dom.desk.getBoundingClientRect();
  const pad = 48;
  const perMm = Math.max(0.5, Math.min((room.width - pad) / s.meta.page.width, (room.height - pad) / s.meta.page.height));
  dom.page.style.width = `${s.meta.page.width * perMm}px`;
  dom.page.style.height = `${s.meta.page.height * perMm}px`;
  dom.page.dataset.perMm = String(perMm);
  const f = s.meta.frame;
  Object.assign(dom.frame.style, { left: `${f.x * perMm}px`, top: `${f.y * perMm}px`, width: `${f.w * perMm}px`, height: `${f.h * perMm}px` });
  placeSpots(perMm);
  placeInPlace(dom.page, perMm);
  placeNotes(perMm);
  measureDrawn();
}

// Lays a button over each element of the sheet (title, legend, north arrow...), where the server says
// it was drawn. The preview is one picture; these are what make its parts something to click.
function placeSpots(perMm) {
  const f = s.meta.frame;
  const inFrame = (e) => e.x >= f.x && e.y >= f.y && e.x + e.w <= f.x + f.w && e.y + e.h <= f.y + f.h;
  const spots = (s.meta.elements || []).filter((e) => Object.hasOwn(SPOT_NAMES, e.key)).map((e) => {
    const name = SPOT_NAMES[e.key];
    const spot = el("button", { type: "button", class: inFrame(e) ? "spot spot-inside" : "spot", "aria-label": `${name}：跳到它的設定`,
      title: Object.hasOwn(TYPED_IN_PLACE, e.key) ? `點一下，直接改${name}` : `點一下，跳到「${name}」的設定`,
      onclick: () => (Object.hasOwn(TYPED_IN_PLACE, e.key) ? typeInPlace(e) : reveal(e.key)) });
    Object.assign(spot.style, { left: `${e.x * perMm}px`, top: `${e.y * perMm}px`, width: `${e.w * perMm}px`, height: `${e.h * perMm}px` });
    return spot;
  });
  dom.spots.replaceChildren(...spots);
}

// The title or subtitle, typed where it stands on the sheet. `e` is the element as the server placed it.
function typeInPlace(e) {
  if (s.opening || s.exporting) return;    // the map is being replaced, or a file made of it
  const { points, bold } = TYPED_IN_PLACE[e.key];
  editInPlace(dom.page, e, { value: s.recipe[e.key], points: points[s.meta.page.width >= WIDE_PAGE_MM ? 0 : 1], bold,
    perMm: Number(dom.page.dataset.perMm), label: SPOT_NAMES[e.key], font: s.recipe.font }, (value) => set({ [e.key]: value }),
  () => { if (s.started && !typing()) tell("inspector"); });     // a drawing that ended meanwhile left the inspector as it was
}

// Opens the group of settings that edits one element of the sheet, brings its control into view and
// marks it for a moment, so the eye lands on what was just clicked.
function reveal(key) {
  if (s.focused) return;         // nothing to bring forward: the inspector and the toolbar are put away
  const control = dom.form.querySelector(`[data-target="${key}"]`) || dom.display.querySelector(`[data-target="${key}"]`);
  if (!control) return;
  const panel = control.closest(".tab-panel");
  const folded = control.closest(".layer-card")?.querySelector('.layer-fold[aria-expanded="false"]');
  if (folded) folded.click();          // its layer's settings were folded away
  if (panel) {
    showTab(dom.form, panel.dataset.tab);
    if (!s.prefs.panelOpen) prefer("panelOpen", true);
    markRail();
  } else {
    // An element with nothing to set but whether it is drawn: its switch is in the Display menu. Opened once
    // this click is over, or the rule that a click outside a menu closes it would shut it again at once.
    return setTimeout(() => { dom.displayMenu.open = true; mark(control, key); });
  }
  mark(control, key);
}

// Brings a setting into view and marks it for a moment, so the eye lands on it.
function mark(control, key) {
  control.scrollIntoView({ block: "center" });
  control.querySelector("input[type=text], textarea, select, input")?.focus({ preventScroll: true });
  control.classList.remove("flash");
  void control.offsetWidth;            // the mark plays again on a second click
  control.classList.add("flash");
  setTimeout(() => control.classList.remove("flash"), FLASH_MS);
  showStatus(`已經打開「${SPOT_NAMES[key]}」的設定`);
}

// The preferences were applied: the desk may be wider or narrower than it was.
on("prefs", placePage);
