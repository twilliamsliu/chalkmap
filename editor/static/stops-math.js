// The lesson's stops (recipe.stops): views gone through in order in focus mode. What a stop is taken as, and the view
// that shows its ground again in a frame of another size. Nothing here touches the page.

export const STOPS_MAX = 20;
const SCALE_LIMITS = [1000, 400000000];

/** The view on screen as a stop: its centre and scale, and the size of the frame (mm) it is seen in. */
export function stopOf(meta, name) {
  return { name, center: [...meta.view.center], scale: meta.view.scale, width: meta.frame.w, height: meta.frame.h };
}

/** The scale that shows all the stop's ground in `frame` ({w, h} in mm): a smaller frame needs a smaller map. */
export function scaleIn(stop, frame) {
  const scale = Math.round(stop.scale * Math.max(stop.width / frame.w, stop.height / frame.h));
  return Math.min(SCALE_LIMITS[1], Math.max(SCALE_LIMITS[0], scale));
}

/** The recipe's changes that go to a stop on the screen `meta` is of: the canvas's view, kept with the canvas's size,
 * or the sheet's. */
export function stopChanges(stop, meta) {
  const view = { center: [...stop.center], scale: scaleIn(stop, meta.frame) };
  return meta.canvas ? { canvas: { ...view, width: meta.page.width, height: meta.page.height } } : { view };
}

/** The stop `step` on from `at` (-1 before the first), held within the stops. */
export const stepped = (at, step, count) => Math.max(0, Math.min(count - 1, at + step));

/** The stops with one moved by `step` (-1 up, 1 down), or as they were at an end. */
export function withMoved(stops, index, step) {
  const to = index + step;
  if (to < 0 || to >= stops.length) return stops;
  const next = [...stops];
  [next[index], next[to]] = [next[to], next[index]];
  return next;
}
