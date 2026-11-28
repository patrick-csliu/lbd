// Equal axes over the view's `axes.aspect` and `axes.adjustable` (src/plotOwn.ts, plan 28a D8).
// Run with `npm test` (plain Node, which reads the TypeScript file directly).
import assert from "node:assert/strict";
import { test } from "node:test";

import { equalOf, equalPatch } from "../src/plotOwn.ts";

test("Equal axes is aspect equal with adjustable datalim; other values are shown as stored", () => {
  assert.deepEqual(equalOf({}), { on: false, json: null });
  assert.deepEqual(equalOf({ axes: { aspect: "equal", adjustable: "datalim" } }), { on: true, json: null });
  assert.deepEqual(equalOf({ axes: { aspect: "auto" } }), { on: false, json: null });
  // recheck R-11: only what is stored, no "adjustable": null
  assert.deepEqual(equalOf({ axes: { aspect: 2 } }), { on: false, json: { aspect: 2 } });
  assert.deepEqual(equalOf({ axes: { adjustable: "box" } }), { on: false, json: { adjustable: "box" } });
  assert.deepEqual(equalPatch(true), { axes: { aspect: "equal", adjustable: "datalim" } });
});
