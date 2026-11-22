// "100% (print size)" (src/printScale.ts, plan 22.11): the arithmetic of a calibration and the
// screen's key. Run with `npm test` (plain Node, which reads the TypeScript file directly).
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  APPROX_PX_PER_MM,
  CARD_MM,
  cssFromPhysical,
  cssPxPerMm,
  physicalPxPerMm,
  printLabel,
  printScale,
  screenKey,
  setCalibrations,
  validPhysical,
} from "../src/printScale.ts";

const close = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, `${a} ≠ ${b}`);

test("a screen is kept by its size", () => {
  assert.equal(screenKey(2560, 1440), "2560x1440");
  assert.equal(screenKey(1706.6667, 960.4), "1707x960"); // fractional sizes (scaled displays) round
});

test("a calibration keeps physical pixels per mm", () => {
  // a 323 CSS px bar measured as a card at pixel ratio 1.25: 404 physical px over 85.6 mm
  close(physicalPxPerMm(323, CARD_MM, 1.25), (323 * 1.25) / 85.6);
  assert.throws(() => physicalPxPerMm(323, 0, 1), /positive/);
  assert.throws(() => physicalPxPerMm(323, 85.6, 0), /positive/);
});

test("CSS px per mm follow the pixel ratio, so a zoom cancels out", () => {
  const physical = physicalPxPerMm(400, 100, 1.5); // 6 physical px per mm
  close(physical, 6);
  close(cssFromPhysical(physical, 1.5), 4);
  close(cssFromPhysical(physical, 3), 2); // zoomed to 200 %: half as many CSS px, the same mm
  for (const dpr of [1, 1.25, 1.5, 2, 3]) close(100 * cssFromPhysical(physical, dpr) * dpr, 100 * physical); // 100 mm is 600 device px at every ratio
});

test("calibrations outside what screens have are refused", () => {
  assert.ok(validPhysical(4.3));
  for (const x of [0, -1, 0.1, 1000, NaN, Infinity, "4", null]) assert.ok(!validPhysical(x), String(x));
});

test("without a calibration for this screen, 100 % is approximate (96 dpi)", () => {
  globalThis.screen = { width: 1920, height: 1080 };
  globalThis.window = { devicePixelRatio: 2 };
  setCalibrations({});
  assert.deepEqual(printScale(), { pxPerMm: APPROX_PX_PER_MM, calibrated: false, key: "1920x1080" });
  setCalibrations({ "2560x1440": 4 }); // another screen's
  assert.equal(printScale().calibrated, false);
  setCalibrations({ "1920x1080": 8 });
  assert.deepEqual(printScale(), { pxPerMm: 4, calibrated: true, key: "1920x1080" });
  close(cssPxPerMm(), 4);
  assert.equal(printLabel(true), "100% (print size)");
  assert.equal(printLabel(false), "100% (approximate)");
  delete globalThis.screen;
  delete globalThis.window;
});
