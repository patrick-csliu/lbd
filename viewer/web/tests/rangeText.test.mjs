// A range's "from" and "to" boxes (src/rangeText.ts): F-1905. Run with `npm test`.
import assert from "node:assert/strict";
import { test } from "node:test";

import { rangeFromText, shownLimit } from "../src/rangeText.ts";

test("a box left without typing keeps its value exactly", () => {
  const value = [0.123456789, 9.87654321];
  const text = [shownLimit(value[0]), shownLimit(value[1])];
  assert.deepEqual(text, ["0.1234568", "9.876543"]);
  assert.deepEqual(rangeFromText(text, value), value);
});

test("a box typed in is read; an empty one is automatic", () => {
  assert.deepEqual(rangeFromText(["0.5", "9.876543"], [0.123456789, 9.87654321]), [0.5, 9.87654321]);
  assert.deepEqual(rangeFromText(["", " 2 "], [1, 3]), [null, 2]);
  assert.ok(Number.isNaN(rangeFromText(["abc", ""], [1, null])[0]));
});
