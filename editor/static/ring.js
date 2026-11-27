// The pointer of focus mode, one for the page: the ring that follows the hand and the county outlines it
// lights. Here, under focus.js, so that what moves the map or changes the screen can put it away.
import { createPointer } from "./pointer.js";
import { dom, s } from "./state.js";

export const pointer = createPointer({ page: dom.page, desk: dom.desk, ring: dom.pointer });

// Takes the county outlines away, and drops any answer still on its way: the picture is changing.
export function dropOutlines() {
  s.outlinesAsked += 1;
  pointer.clear();
}
