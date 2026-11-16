// The map's earlier states, for Undo and Redo. A history is never changed: each step returns a new one.
export const HISTORY_LIMIT = 100;

export const emptyHistory = () => ({ past: [], future: [] });

// The history after a change: `before` is the state the change replaced. Nothing can be redone any more.
export function remember(history, before) {
  return { past: [...history.past, before].slice(-HISTORY_LIMIT), future: [] };
}

// One step back from `current`: the state to show and the history from there, or null at the beginning.
export function stepBack(history, current) {
  if (!history.past.length) return null;
  return { state: history.past.at(-1), history: { past: history.past.slice(0, -1), future: [current, ...history.future] } };
}

// One step forward again, or null when nothing was undone.
export function stepForward(history, current) {
  if (!history.future.length) return null;
  return { state: history.future[0], history: { past: [...history.past, current], future: history.future.slice(1) } };
}
