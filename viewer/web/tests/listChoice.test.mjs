// The one rule for choosing entries in every Library filter list (src/listChoice.ts): plan 28 items 7 and 8.
// Run with `npm test` (plain Node, which reads the TypeScript file directly).
import assert from "node:assert/strict";
import { test } from "node:test";

import { choiceKeys, clickChoice } from "../src/listChoice.ts";

const order = ["a", "b", "c", "d", "e"];
const plain = { add: false, range: false };
const ctrl = { add: true, range: false };
const shift = { add: false, range: true };
const ctrlShift = { add: true, range: true };

test("a click chooses one entry; a click on the only chosen one chooses none", () => {
  assert.deepEqual(clickChoice([], order, null, "c", plain), { chosen: ["c"], anchor: "c" });
  assert.deepEqual(clickChoice(["a", "b"], order, "b", "c", plain), { chosen: ["c"], anchor: "c" });
  assert.deepEqual(clickChoice(["c"], order, "c", "c", plain), { chosen: [], anchor: "c" });
  assert.deepEqual(clickChoice(["c", "d"], order, "d", "c", plain).chosen, ["c"]);
});

test("Ctrl+click adds an entry or takes it away, in the list's order", () => {
  assert.deepEqual(clickChoice(["d"], order, "d", "b", ctrl), { chosen: ["b", "d"], anchor: "b" });
  assert.deepEqual(clickChoice(["b", "d"], order, "b", "d", ctrl), { chosen: ["b"], anchor: "d" });
  assert.deepEqual(clickChoice(["b"], order, "b", "b", ctrl).chosen, []);
});

test("Shift+click chooses the range from the last clicked, either way; the anchor stays", () => {
  assert.deepEqual(clickChoice(["b"], order, "b", "d", shift), { chosen: ["b", "c", "d"], anchor: "b" });
  assert.deepEqual(clickChoice(["b", "c", "d"], order, "b", "a", shift), { chosen: ["a", "b"], anchor: "b" });
  // a range replaces what was chosen
  assert.deepEqual(clickChoice(["e"], order, "b", "c", shift).chosen, ["b", "c"]);
});

test("Ctrl+Shift+click adds the range to the chosen ones", () => {
  assert.deepEqual(clickChoice(["a"], order, "c", "e", ctrlShift).chosen, ["a", "c", "d", "e"]);
  assert.deepEqual(clickChoice(["a", "d"], order, "c", "d", ctrlShift).chosen, ["a", "c", "d"]);
});

test("Shift+click without an anchor the list shows is a click on that entry", () => {
  assert.deepEqual(clickChoice([], order, null, "c", shift), { chosen: ["c"], anchor: "c" });
  // the anchor was folded away: not in the order shown
  assert.deepEqual(clickChoice(["x"], order, "x", "c", shift), { chosen: ["c"], anchor: "c" });
  assert.deepEqual(clickChoice(["x"], order, "x", "c", ctrlShift), { chosen: ["c", "x"], anchor: "c" });
});

test("chosen entries the list doesn't show now (folded away) stay, after the shown ones", () => {
  assert.deepEqual(clickChoice(["x", "b"], order, "b", "a", ctrl).chosen, ["a", "b", "x"]);
});

test("Ctrl or ⌘ adds, Shift is a range", () => {
  assert.deepEqual(choiceKeys({ ctrlKey: true, metaKey: false, shiftKey: false }), { add: true, range: false });
  assert.deepEqual(choiceKeys({ ctrlKey: false, metaKey: true, shiftKey: true }), { add: true, range: true });
  assert.deepEqual(choiceKeys({ ctrlKey: false, metaKey: false, shiftKey: false }), { add: false, range: false });
});
