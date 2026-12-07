// The guided tour: the page dimmed but for one thing at a time, with a card that says what it is for.
//
// The tour only shows. It changes nothing of a map but, on a first launch with no map yet, starting the
// sample map it shows round (which stays open if the tour is ended while it is drawn), and the page cannot
// be used under it, so what it points at stays where it was.
// Each step finds what it points at when it comes up; a step whose target is not there, or cannot be
// seen, is passed over and noted (`data-skipped`), never left pointing at nothing. tests/page/tour.test.js
// walks the whole tour and fails when a step is passed over: a change to the page that leaves the tour
// behind is found before it is released.
import { $, dom, s } from "./state.js";
import { syncActions } from "./actions.js";
import { showStatus } from "./status.js";
import { focus } from "./focus.js";
import { choose, begin, backToMap } from "./stage.js";
import { RENDER_PATIENCE_MS } from "./wait.js";
import { setMode, onCanvas } from "./mode.js";
import { helpMenu, keyLabel } from "./keys.js";

const SAMPLE = "density";              // the template a first tour is shown on
const SAMPLE_PATIENCE_MS = RENDER_PATIENCE_MS + 5000;      // as long as the drawing itself is given, and a little more
const HOLE_PAD = 6;                    // pixels of air round what is shown
const CARD_GAP = 14;                   // pixels between it and the card
const EDGE = 12;                       // the card keeps this far from the window's edges

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const spot = (name) => [...dom.spots.querySelectorAll(".spot")].find((one) => one.getAttribute("aria-label")?.startsWith(name));

// Where an element of the sheet the server reported lies on screen; the sources line has no button of its own.
function onSheet(key) {
  const element = (s.meta.elements || []).find((one) => one.key === key);
  const perMm = Number(dom.page.dataset.perMm);
  if (!element || !perMm) return null;
  const page = dom.page.getBoundingClientRect();
  return new DOMRect(page.left + element.x * perMm, page.top + element.y * perMm, element.w * perMm, element.h * perMm);
}

const hosted = () => Boolean(s.options?.hosted);

// The first screen, shown only when there is no map yet. Going on from the last of them starts the sample.
const GALLERY = [
  { id: "templates", target: () => firstRow($("template-grid")), title: "選一張範本開始",
    text: "每一張都是一種常用的地圖。選最接近你要的那一張，進去以後每一項都可以再改。" },
  { id: "packs", target: () => $("open-packs-gallery"), title: "地形要自己安裝",
    text: "河川、地形這些圖資由你自己安裝。這裡有每一份的下載網址可以複製，下載後把檔案拖進視窗就能用；程式不會連上網路。" },
  { id: "paper", target: () => document.querySelector(".gallery-foot"), title: "選好紙張，按「開始」",
    text: "先選紙張大小與方向，再按「開始」。接下來用「臺灣人口密度」示範，按「下一步」就幫你打開。" },
];

const WORK = [
  { id: "sheet", target: () => dom.page, title: "這就是你的地圖",
    text: "一開始是只有地圖的畫面，沒有紙張的限制：拖曳平移，滾輪或觸控板兩指縮放，愛看哪裡就看哪裡。" },
  { id: "layers", target: () => $("add-layer"), title: "圖層自己組",
    text: "地圖一開始只有縣市。按「＋ 加入圖層」從圖層庫挑等高線、河川、交通、自然保育、氣候⋯，也可以放自己的 KML、CSV 點位。每一層都能隱藏、調上下、拿掉。" },
  { id: "mode", target: () => $("layout-mode"), title: "要出圖時，按「排版出圖」",
    text: "選紙張大小與方向，排標題、圖例、指北針；畫面上看到的範圍會自動放進紙上的地圖框。按「下一步」幫你切過去。" },
  { id: "title", sheet: true, target: () => spot("標題"), title: "圖上的字，點一下就能改",
    text: "標題、副標題直接點一下修改；點圖例、指北針、比例尺，會跳到它們的設定。" },
  { id: "panel", target: () => dom.rail, title: "右邊是設定",
    text: "範圍、圖層、文字、標註、紙張，每個分頁管一類設定。改了之後地圖會自動重畫，按「還原」可以退回上一步。" },
  { id: "notes", target: () => dom.rail.querySelector('[data-tab="notes"]'), title: "在圖上加標註",
    text: "文字、箭頭、線、方框、圓圈。拖曳就能移動；整個放在地圖框裡的會跟著地圖走，放在框外的固定在紙上。" },
  { id: "display", target: () => dom.displayMenu, title: "圖上要顯示什麼",
    text: "標題、圖例、指北針、比例尺、經緯線要不要出現，還有影印用的黑白模式，都在這裡。" },
  { id: "export", target: () => dom.exportMenu, title: "做好了就匯出",
    text: "存成 PNG 可以貼進講義和簡報，存成 PDF 適合印刷。匯出的檔案和畫面上一模一樣。" },
  { id: "sources", sheet: true, target: () => onSheet("sources"), title: "資料來源會一直印著",
    text: "地圖下方的資料來源和授權字樣不能關掉，這是政府開放資料的授權要求。把圖分享出去時，請不要把它裁掉。" },
  { id: "done", target: null, title: "就是這些",
    text: () => `記得存檔（${hosted() ? keyLabel("⌘S") : "工具列的「儲存」"}）。要再看一次導覽，${hosted() ? `在選單「${helpMenu()} → 導覽」` : "在「設定」裡按「重看導覽」"}。` },
];

let tour = null;                       // {steps, at, before, total, skipped, busy} while the tour is up; `before` counts the steps of the first screen done
let keeper = 0;                        // the timer that keeps the hole on its target as the page moves under it
const KEEP_MS = 150;                   // a timer and not animation frames: a window out of sight gets none, and the tour must still be right

export const touring = () => tour !== null;

// Whether something on screen can be pointed at: there, of some size, and at least partly in the window.
// The first row of a grid's cards, as one rectangle: a wall of a dozen templates fills the window, and the
// card would have nowhere to stand beside it.
function firstRow(grid) {
  const cards = [...(grid?.children ?? [])].filter((card) => !card.hidden && card.getClientRects().length);
  if (!cards.length) return null;
  const top = cards[0].getBoundingClientRect().top;
  const row = cards.map((card) => card.getBoundingClientRect()).filter((box) => Math.abs(box.top - top) < 2);
  const [left, right, bottom] = [Math.min(...row.map((b) => b.left)), Math.max(...row.map((b) => b.right)), Math.max(...row.map((b) => b.bottom))];
  return { left, top, right, bottom, width: right - left, height: bottom - top };
}

function visible(target) {
  if (!target) return false;
  if (target instanceof Element && (!target.isConnected || target.closest("[hidden]") || !target.getClientRects().length)) return false;
  const box = target instanceof Element ? target.getBoundingClientRect() : target;
  return box.width > 1 && box.height > 1 && box.right > 0 && box.bottom > 0 && box.left < innerWidth && box.top < innerHeight;
}

const rectOf = (step) => {
  const target = step.target?.();
  // Below the fold (the first screen's foot, under a long wall of templates) is brought into view first.
  if (target instanceof Element && target.isConnected && !target.closest("[hidden]")) target.scrollIntoView({ block: "nearest" });
  return visible(target) ? (target instanceof Element ? target.getBoundingClientRect() : target) : null;
};

// The card beside what is shown: below it, above, to the right or the left, whichever has room; else in the middle.
function placeCard(box) {
  const card = $("tour-card");
  const [w, h] = [card.offsetWidth, card.offsetHeight];
  // In a window too small for the card it keeps to the top left, where its title and buttons can be reached.
  const clampX = (x) => Math.max(EDGE, Math.min(x, innerWidth - w - EDGE));
  const clampY = (y) => Math.max(EDGE, Math.min(y, innerHeight - h - EDGE));
  let at = { x: (innerWidth - w) / 2, y: (innerHeight - h) / 2 };
  if (box) {
    const middleX = box.left + box.width / 2 - w / 2;
    const middleY = box.top + box.height / 2 - h / 2;
    const choices = [
      [box.bottom + CARD_GAP + h <= innerHeight - EDGE, { x: clampX(middleX), y: box.bottom + CARD_GAP }],
      [box.top - CARD_GAP - h >= EDGE, { x: clampX(middleX), y: box.top - CARD_GAP - h }],
      [box.right + CARD_GAP + w <= innerWidth - EDGE, { x: box.right + CARD_GAP, y: clampY(middleY) }],
      [box.left - CARD_GAP - w >= EDGE, { x: box.left - CARD_GAP - w, y: clampY(middleY) }],
    ];
    at = choices.find(([fits]) => fits)?.[1] ?? { x: clampX(at.x), y: clampY(innerHeight - h - EDGE) };      // over it, at the bottom
  }
  card.style.left = `${Math.round(at.x)}px`;
  card.style.top = `${Math.round(at.y)}px`;
}

// Puts the hole on its target and the card beside it.
function place() {
  if (!tour) return;
  const step = tour.steps[tour.at];
  const box = step && !tour.busy ? rectOf(step) : null;
  const hole = $("tour-hole");
  dom.tour.dataset.open = box ? "hole" : "none";
  if (box) {
    Object.assign(hole.style, { left: `${box.left - HOLE_PAD}px`, top: `${box.top - HOLE_PAD}px`,
      width: `${box.width + 2 * HOLE_PAD}px`, height: `${box.height + 2 * HOLE_PAD}px` });
  }
  placeCard(box);
}

function show() {
  const step = tour.steps[tour.at];
  const last = tour.steps === WORK && tour.at === WORK.length - 1;
  $("tour-count").textContent = `${tour.before + tour.at + 1}／${tour.total}`;
  $("tour-title").textContent = step.title;
  $("tour-text").textContent = typeof step.text === "function" ? step.text() : step.text;
  $("tour-back").disabled = tour.at === 0;           // and from the map, not back to the first screen, which the map has left
  $("tour-next").disabled = false;
  $("tour-next").textContent = last ? "完成" : "下一步";
  dom.tour.dataset.step = step.id;
  place();
  $("tour-next").focus({ preventScroll: true });
}

// Opens the sample map and waits for its first drawing. False when it could not be drawn or the tour was ended.
async function openSample(mine) {
  if (!s.started) {
    choose(SAMPLE);
    begin();
  }
  const end = performance.now() + SAMPLE_PATIENCE_MS;
  while (performance.now() < end) {
    await sleep(100);
    if (tour !== mine) return false;
    if (s.started && !s.browsing && s.lastGood && !s.running && !s.queued && Boolean(s.meta.canvas) === onCanvas()) return true;
    if ((s.failed && !s.running) || (!s.started && s.browsing)) return false;       // it failed, or was called off
  }
  return false;
}

// Moves one step on (1) or back (-1), passing over steps that have nothing to point at. Going on past the
// first screen opens the sample map; from there the tour goes on over the map, and back no further than it.
async function go(direction) {
  if (!tour || tour.busy) return;
  const mine = tour;                   // a tour ended and started again meanwhile is another, and this one goes no further
  let next = tour.at + direction;
  for (;;) {
    const waitsForSheet = (step) => step.sheet && onCanvas() && direction > 0;
    while (next >= 0 && next < tour.steps.length && tour.steps[next].target && !waitsForSheet(tour.steps[next]) && !rectOf(tour.steps[next])) {
      if (direction > 0) tour.skipped.push(tour.steps[next].id);
      next += direction;
    }
    // A step of the sheet, reached from the canvas: the sheet is drawn first, and the step looked at again.
    if (next >= 0 && next < tour.steps.length && tour.steps[next].sheet && onCanvas() && direction > 0) {
      tour.busy = true;
      setMode("sheet");
      const drawnNow = await openSample(mine);
      if (tour !== mine) return;
      tour.busy = false;
      if (!drawnNow) return end("版面沒有畫出來，導覽先停在這裡。");
      continue;
    }
    if (next < tour.steps.length || tour.steps !== GALLERY) break;
    tour.busy = true;
    $("tour-title").textContent = "正在打開示範地圖⋯";
    $("tour-text").textContent = "第一次出圖要幾秒鐘。";
    $("tour-next").disabled = $("tour-back").disabled = true;
    const ready = await openSample(mine);
    if (tour !== mine) return;
    tour.busy = false;
    if (!ready) return end("示範地圖沒有畫出來，導覽先停在這裡。");
    tour.before = GALLERY.length;
    tour.steps = WORK;
    next = 0;
  }
  dom.tour.dataset.skipped = tour.skipped.join(" ");
  if (next >= tour.steps.length) return end();
  if (next < 0) return;
  tour.at = next;
  show();
}

// Tab goes round the card's buttons and stays in the card.
function round(event) {
  const buttons = [...$("tour-card").querySelectorAll("button")].filter((button) => !button.disabled);
  const at = buttons.indexOf(document.activeElement);
  const to = (at + (event.shiftKey ? -1 : 1) + buttons.length) % buttons.length;
  buttons[at < 0 ? 0 : to]?.focus();
}

function keys(event) {
  if (!tour) return;
  if (event.metaKey || event.ctrlKey || /^F\d+$/.test(event.key)) return;      // the system's and the window's own keys
  if (event.key === "Tab") {
    event.preventDefault();
    event.stopImmediatePropagation();
    return round(event);
  }
  const moves = { Escape: () => end(), ArrowRight: () => go(1), ArrowLeft: () => go(-1) };
  if (moves[event.key]) {
    event.preventDefault();
    event.stopImmediatePropagation();
    moves[event.key]();
    return;
  }
  // The keys reach nothing but the card: the page under it is not to be changed while it is shown round.
  if (!$("tour-card").contains(event.target)) { event.preventDefault(); event.stopImmediatePropagation(); }
}

/** Ends the tour, saying `why` on the status line when it did not run to its end. */
export function end(why = "") {
  if (!tour) return;
  tour = null;
  clearInterval(keeper);
  window.removeEventListener("keydown", keys, true);
  dom.tour.hidden = true;
  syncActions();
  if (why) showStatus(why);
}

const busy = () => s.running || s.queued || s.opening || s.exporting;

/** Shows the user round. From the first screen with no map yet, it starts with the templates and opens a sample.
 * A drawing on its way is waited for first: what the tour points at is on the map it brings. */
export async function startTour() {
  if (tour) return;
  if (busy()) {
    showStatus("等這張圖畫好，導覽就開始⋯");
    const end = performance.now() + SAMPLE_PATIENCE_MS;
    while (busy() && performance.now() < end) await sleep(150);
    if (tour || busy()) return;
  }
  if (dom.settings.open) dom.settings.close();
  for (const menu of [dom.exportMenu, dom.displayMenu]) menu.open = false;
  if (s.focused) focus(false);
  if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
  const first = !s.started;
  if (first) choose(SAMPLE);
  else if (s.browsing) backToMap();
  tour = { steps: first ? GALLERY : WORK, at: -1, before: 0, total: (first ? GALLERY.length : 0) + WORK.length, skipped: [], busy: false };
  dom.tour.hidden = false;
  dom.tour.dataset.skipped = "";
  window.addEventListener("keydown", keys, true);
  syncActions();
  keeper = setInterval(place, KEEP_MS);
  go(1);
}

export function bindTour() {
  $("tour-next").addEventListener("click", () => go(1));
  $("tour-back").addEventListener("click", () => go(-1));
  $("tour-skip").addEventListener("click", () => end());
}
