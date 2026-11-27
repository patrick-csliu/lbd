// "100% (print size)" (src/printScale.ts, plan 22.11): the arithmetic of a calibration and the
// screen's key. Run with `npm test` (plain Node, which reads the TypeScript file directly).
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  APPROX_PX_PER_MM,
  calibration,
  calibrationValue,
  CARD_MM,
  cssFromPhysical,
  cssPxPerMm,
  isApproximate,
  physicalPxPerMm,
  printLabel,
  printScale,
  screenKey,
  setCalibrations,
  takeFirstSight,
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
  assert.deepEqual(printScale(), { pxPerMm: APPROX_PX_PER_MM, calibrated: false, kept: false, key: "1920x1080", physical: "3840x2160" });
  setCalibrations({ "2560x1440": 4 }); // another screen's
  assert.equal(printScale().calibrated, false);
  setCalibrations({ "1920x1080": 8 });
  assert.deepEqual(printScale(), { pxPerMm: 4, calibrated: true, kept: true, key: "1920x1080", physical: "3840x2160" });
  close(cssPxPerMm(), 4);
  assert.equal(printLabel(true), "100% (print size)");
  assert.equal(printLabel(false), "100% (approximate)");
  delete globalThis.screen;
  delete globalThis.window;
});

test("after a display-scaling change the calibration of the same physical screen is used (F-705)", () => {
  // calibrated at 100 %: 2560 × 1440 CSS px at ratio 1, 4 physical px per mm
  setCalibrations({ "2560x1440": calibration(4, "2560x1440") });
  // Windows scaling 125 %: the browser reports 2048 × 1152 at ratio 1.25 (the same 2560 × 1440 pixels)
  globalThis.screen = { width: 2048, height: 1152 };
  globalThis.window = { devicePixelRatio: 1.25 };
  const s = printScale();
  assert.equal(s.calibrated, true);
  assert.equal(s.key, "2560x1440"); // the calibration found (Reset forgets that one)
  close(s.pxPerMm, 4 / 1.25);
  // another screen of that CSS size but other pixels: not this calibration
  globalThis.window = { devicePixelRatio: 1 };
  assert.equal(printScale().calibrated, false);
  // a calibration in the old shape (a number) still works for its own screen
  setCalibrations({ "2048x1152": 3.5 });
  close(printScale().pxPerMm, 3.5);
  assert.equal(calibrationValue({ px_per_mm: 4, physical: "1x1" }), 4);
  assert.equal(calibrationValue(4.5), 4.5);
  delete globalThis.screen;
  delete globalThis.window;
});

test("a screen first seen without a calibration keeps 96 dpi at that pixel ratio (28.19)", () => {
  globalThis.screen = { width: 1920, height: 1080 };
  globalThis.window = { devicePixelRatio: 1.25 };
  setCalibrations(undefined); // the settings haven't arrived: nothing is kept yet
  assert.equal(takeFirstSight(), null);
  setCalibrations({ "2560x1440": 6 }); // another screen's calibration only
  const first = takeFirstSight();
  assert.equal(first.key, "1920x1080");
  assert.ok(isApproximate(first.calibration));
  close(first.calibration.px_per_mm, APPROX_PX_PER_MM * 1.25);
  assert.equal(first.calibration.physical, "2400x1350");
  assert.equal(takeFirstSight(), null); // kept (used at once, before the viewer answers)
  const s = printScale();
  assert.equal(s.calibrated, false); // still "100% (approximate)"
  assert.equal(s.kept, true);
  close(s.pxPerMm, APPROX_PX_PER_MM);
  delete globalThis.screen;
  delete globalThis.window;
});

test("on a screen not calibrated a later pixel ratio cancels out, as with a calibration", () => {
  globalThis.screen = { width: 1920, height: 1080 };
  globalThis.window = { devicePixelRatio: 1 };
  setCalibrations({});
  const first = takeFirstSight();
  setCalibrations({ [first.key]: first.calibration }); // as the viewer answers
  for (const dpr of [1, 1.25, 1.5, 2]) {
    globalThis.window = { devicePixelRatio: dpr }; // a browser zoom: the same screen key
    const s = printScale();
    assert.equal(s.calibrated, false);
    close(100 * s.pxPerMm * dpr, 100 * APPROX_PX_PER_MM); // 100 mm: the same device pixels at every zoom
    assert.equal(takeFirstSight(), null);
  }
  // a display-scaling change (another CSS size, the same pixels) finds it by its physical size
  globalThis.screen = { width: 1536, height: 864 };
  globalThis.window = { devicePixelRatio: 1.25 };
  assert.equal(printScale().key, "1920x1080");
  assert.equal(takeFirstSight(), null);
  delete globalThis.screen;
  delete globalThis.window;
});

test("a calibration replaces the approximate value; after a reset it is kept again", () => {
  globalThis.screen = { width: 1920, height: 1080 };
  globalThis.window = { devicePixelRatio: 2 };
  setCalibrations({});
  const first = takeFirstSight();
  setCalibrations({ [first.key]: first.calibration });
  setCalibrations({ "1920x1080": calibration(8, "3840x2160") }); // Save for this screen
  assert.deepEqual(printScale(), { pxPerMm: 4, calibrated: true, kept: true, key: "1920x1080", physical: "3840x2160" });
  assert.equal(takeFirstSight(), null);
  setCalibrations({}); // Reset: forgotten
  assert.equal(printScale().kept, false);
  close(takeFirstSight().calibration.px_per_mm, APPROX_PX_PER_MM * 2); // seen again at this zoom
  delete globalThis.screen;
  delete globalThis.window;
});
