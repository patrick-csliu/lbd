// A copy's place on one line, shortened in the middle (src/fileName.ts, plan 28 item 3). Run with `npm test`.
import assert from "node:assert/strict";
import { test } from "node:test";

import { placeParts } from "../src/fileName.ts";

test("a path is cut into its start, its last folder and its file name", () => {
  assert.deepEqual(placeParts("D:/Data/2026/copies B/run.lbd"), { head: "D:/Data/2026/", last: "copies B/", name: "run.lbd" });
  assert.deepEqual(placeParts("C:\\Lab\\a\\run.lbd"), { head: "C:\\Lab\\", last: "a\\", name: "run.lbd" });
  assert.deepEqual(placeParts("/run.lbd"), { head: "", last: "/", name: "run.lbd" });
  assert.deepEqual(placeParts("run.lbd"), { head: "", last: "", name: "run.lbd" });
});
