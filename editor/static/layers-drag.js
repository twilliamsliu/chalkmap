// Dragging a layer card by its grip to another place in the list (layers-controls.js). While it is dragged only the
// card moves, and a line shows where it will go; the map changes once, when it is let go: one change, one step to
// undo, one drawing. Escape, the window losing focus, or the list being built again under it (`cancelDrag`, called
// by layersPanel) calls it off. The ↑ ↓ buttons stay, for keys.

const START_PX = 4;            // how far the pointer moves before a press on the grip is a drag
const EDGE_PX = 36;            // how near the scrolling list's edge the pointer scrolls it
const SCROLL_PX = 10;          // how far it scrolls each frame there

/** The recipe change that puts layer `id` directly above `belowId` on the map (layers are listed bottom first), or
 * null when that is where it is, or for the base, which stays at the bottom. */
export function droppedAbove(recipe, id, belowId) {
  const layers = recipe.layers;
  if (layers.indexOf(id) <= 0 || id === belowId) return null;
  const rest = layers.filter((item) => item !== id);
  const at = rest.indexOf(belowId);
  if (at < 0) return null;
  const next = [...rest.slice(0, at + 1), id, ...rest.slice(at + 1)];
  return next.every((item, i) => item === layers[i]) ? null : { layers: next };
}

/** Which layer the dragged one would sit directly above, from the pointer's height and the other cards' boxes,
 * listed top of the map first, the base last: the first card whose middle is below the pointer, or the base. */
export function belowOf(pointerY, boxes) {
  const below = boxes.find((box) => box.top + box.height / 2 > pointerY);
  return (below ?? boxes[boxes.length - 1])?.id ?? null;
}

// The box the list scrolls in, as on screen: the window's own for the document.
function scroller(node) {
  for (let up = node.parentElement; up && up !== document.documentElement; up = up.parentElement) {
    const { overflowY } = getComputedStyle(up);
    if ((overflowY === "auto" || overflowY === "scroll") && up.scrollHeight > up.clientHeight) return up;
  }
  return document.scrollingElement;
}
function edgesOf(element) {
  if (element === document.scrollingElement || element === document.documentElement) return { top: 0, bottom: innerHeight };
  const { top, bottom } = element.getBoundingClientRect();
  return { top, bottom };
}

let current = null;            // the drag under way, with its way to end: one at a time

/** Calls off a drag under way, if any: the list it was over is being built again. */
export function cancelDrag() {
  current?.end(false);
}

/** Starts watching a press on a card's grip; it becomes a drag once the pointer moves. `apply(changes)` is the store's set. */
export function pressGrip(event, card, id, recipe, apply) {
  if (event.button !== 0) return;
  if (current) current.end(false);               // one left behind (its list gone): called off, not in the way
  event.preventDefault();
  const grip = event.currentTarget;
  try {
    grip.setPointerCapture(event.pointerId);     // the moves come to the grip wherever the pointer goes
  } catch { /* a pointer that is no longer down: the window still hears it */ }
  const list = card.parentElement;
  const scrolling = scroller(card);
  const drag = { startY: event.clientY, startScroll: scrolling.scrollTop, y: event.clientY, moving: false, below: null, line: null, frame: 0 };

  const others = () => [...list.querySelectorAll(":scope > .layer-card")].filter((node) => node !== card)
    .map((node) => ({ id: node.dataset.layer, top: node.getBoundingClientRect().top, height: node.getBoundingClientRect().height }));
  const place = () => {
    const boxes = others();
    drag.below = belowOf(drag.y, boxes);
    const box = boxes.find((b) => b.id === drag.below);
    if (!box) return;
    const own = card.getBoundingClientRect();
    drag.line.style.top = `${box.top - 2}px`;
    drag.line.style.left = `${own.left}px`;
    drag.line.style.width = `${own.width}px`;
    card.style.transform = `translateY(${drag.y - drag.startY + (scrolling.scrollTop - drag.startScroll)}px)`;
    drag.line.hidden = droppedAbove(recipe, id, drag.below) === null;
  };
  const tick = () => {
    if (!card.isConnected) return end(false);      // the list was built again
    const edge = edgesOf(scrolling);
    const step = drag.y < edge.top + EDGE_PX ? -SCROLL_PX : drag.y > edge.bottom - EDGE_PX ? SCROLL_PX : 0;
    if (step) {
      scrolling.scrollTop += step;
      place();
    }
    drag.frame = requestAnimationFrame(tick);
  };
  const begin = () => {
    drag.moving = true;
    card.classList.add("layer-dragging");
    document.documentElement.dataset.dragging = "layer";
    drag.line = Object.assign(document.createElement("div"), { className: "layer-drop-line" });
    document.body.append(drag.line);
    drag.frame = requestAnimationFrame(tick);
  };
  const move = (moved) => {
    if (!card.isConnected) return end(false);
    drag.y = moved.clientY;
    if (!drag.moving && Math.abs(drag.y - drag.startY) < START_PX) return;
    if (!drag.moving) begin();
    place();
  };
  const up = () => end(card.isConnected);
  const off = () => end(false);
  const key = (pressed) => {
    if (pressed.key !== "Escape") return;
    pressed.preventDefault();
    pressed.stopPropagation();
    end(false);
  };
  const listeners = [[window, "pointermove", move], [window, "pointerup", up], [window, "pointercancel", off], [window, "blur", off],
    [document, "keydown", key, true]];
  function end(keep) {
    if (current?.end !== end) return;
    current = null;
    cancelAnimationFrame(drag.frame);
    for (const [target, type, listener, capture] of listeners) target.removeEventListener(type, listener, capture);
    card.classList.remove("layer-dragging");
    card.style.transform = "";
    delete document.documentElement.dataset.dragging;
    drag.line?.remove();
    const changes = keep && drag.moving ? droppedAbove(recipe, id, drag.below) : null;
    if (changes) apply(changes);
  }
  current = { end };
  for (const [target, type, listener, capture] of listeners) target.addEventListener(type, listener, capture);
}
