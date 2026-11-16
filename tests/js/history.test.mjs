// Run with: node --test tests/js/
import assert from "node:assert/strict";
import { test } from "node:test";
import { HISTORY_LIMIT, emptyHistory, remember, stepBack, stepForward } from "../../editor/static/history.js";

test("a new history has nothing to undo or redo", () => {
  const history = emptyHistory();
  assert.equal(stepBack(history, "now"), null);
  assert.equal(stepForward(history, "now"), null);
});

test("undo returns the state remembered last, and redo brings the newer one back", () => {
  const history = remember(remember(emptyHistory(), "a"), "b");
  const back = stepBack(history, "c");
  assert.equal(back.state, "b");
  const again = stepBack(back.history, back.state);
  assert.equal(again.state, "a");
  assert.equal(stepBack(again.history, again.state), null);
  const forward = stepForward(again.history, again.state);
  assert.equal(forward.state, "b");
  assert.equal(stepForward(forward.history, forward.state).state, "c");
});

test("a change made after undoing drops what could have been redone", () => {
  const back = stepBack(remember(emptyHistory(), "a"), "b");
  const changed = remember(back.history, back.state);
  assert.equal(stepForward(changed, "z"), null);
});

test("remembering never changes the history it was given", () => {
  const history = emptyHistory();
  remember(history, "a");
  assert.deepEqual(history, emptyHistory());
});

test("only the latest states are kept", () => {
  let history = emptyHistory();
  for (let i = 0; i < HISTORY_LIMIT + 5; i += 1) history = remember(history, i);
  assert.equal(history.past.length, HISTORY_LIMIT);
  assert.equal(history.past[0], 5);
});
