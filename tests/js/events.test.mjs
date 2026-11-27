import test from "node:test";
import assert from "node:assert/strict";
import { createEvents } from "../../editor/static/events.js";

test("what is told reaches every listener of that topic, in the order they listened, and no other", () => {
  const events = createEvents(["a", "b"]);
  const heard = [];
  events.on("a", (detail) => heard.push(["first", detail]));
  events.on("b", (detail) => heard.push(["other", detail]));
  events.on("a", (detail) => heard.push(["second", detail]));
  events.tell("a", 7);
  assert.deepEqual(heard, [["first", 7], ["second", 7]]);
});

test("a topic nobody listens to is told to nobody", () => {
  const events = createEvents(["a"]);
  assert.doesNotThrow(() => events.tell("a"));
});

test("a topic not in the list is a mistake, said at once", () => {
  const events = createEvents(["a"]);
  assert.throws(() => events.on("typo", () => {}), /typo/);
  assert.throws(() => events.tell("typo"), /typo/);
  assert.throws(() => events.on("a", "not a function"), TypeError);
});
