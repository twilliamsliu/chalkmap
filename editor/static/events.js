// Telling, and listening for, what has changed: how a module lets the ones above it know, without
// importing them. The topics are fixed in advance, so that a misspelt one is an error and not silence.

/** Topics and their listeners. `on(topic, listener)` listens; `tell(topic, detail)` calls every listener
 * of the topic, in the order they began to listen. */
export function createEvents(topics) {
  const listeners = new Map(topics.map((topic) => [topic, []]));
  const of = (topic) => {
    if (!listeners.has(topic)) throw new Error(`no such topic: ${topic}`);
    return listeners.get(topic);
  };
  return Object.freeze({
    on(topic, listener) {
      if (typeof listener !== "function") throw new TypeError(`a listener of ${topic} must be a function`);
      of(topic).push(listener);
    },
    tell(topic, detail) {
      for (const listener of [...of(topic)]) listener(detail);
    },
  });
}
