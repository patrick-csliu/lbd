// Numbers as a plot's axes write them (src/axisNumbers.ts). Run with `npm test` (plain Node).
import assert from "node:assert/strict";
import { test } from "node:test";

import { leftLimits, onAxis, rightLimits } from "../src/axisNumbers.ts";

test("the number under the mouse has the axis' prefix and unit, and a pixel's digits", () => {
  const GHz = { factor: 1e-9, unit: "GHz" };
  assert.equal(onAxis(5025240123, [4.5e9, 5.5e9], 500, GHz), "5.025 GHz");
  assert.equal(onAxis(-0.04804687, [-0.06, 0.02], 400, { factor: 1000, unit: "mV" }), "−48 mV");
  assert.equal(onAxis(0.3123456, [0, 1], 400), "0.312");
  assert.equal(onAxis(0.0000001, [-1, 1], 400), "0");
});

test("an axis without a prefix never gets one from the page", () => {
  assert.equal(onAxis(5025240123, [4.5e9, 5.5e9], 500, { factor: 1, unit: "Hz" }), "5025240123 Hz");
});

test("a log axis keeps four digits wherever the mouse is", () => {
  assert.equal(onAxis(0.00123456, [0.001, 1000], 300, { factor: 1, unit: "T" }, true), "0.001235 T");
  assert.equal(onAxis(123.456, [0.001, 1000], 300, { factor: 1, unit: "T" }, true), "123.5 T");
});

test("the right-hand axis' limits, there and back", () => {
  const axis = { scale: 4, offset: -1, label: "Phase (rad)", unit: "rad", factor: 1 };
  const left = [-1, 3], right = rightLimits(axis, left);
  assert.deepEqual(right, [0, 1]);
  assert.deepEqual(leftLimits(axis, [0, 2], right, left), [-1, 7]);
  // a limit not touched keeps its number exactly
  const odd = [0.1, 0.7], r = rightLimits({ ...axis, scale: 0.3 }, odd);
  assert.equal(leftLimits({ ...axis, scale: 0.3 }, [r[0], 9], r, odd)[0], 0.1);
});
