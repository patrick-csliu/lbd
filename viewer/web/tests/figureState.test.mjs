// The Figure page's state (src/figureState.ts): plan 20.2 point 7, 20a §7.2, §8.
// Run with `npm test` (plain Node, which reads the TypeScript file directly).
import assert from "node:assert/strict";
import { test } from "node:test";

import { changesAnything, leftOut, NO_CHANGES, rebase, redo, REMOVED, same, shownSpec, specWith, step, styleChanges, styleWith, tidy, undo, withPatch } from "../src/figureState.ts";

test("a change replaces a saved setting, null removes it", () => {
  const saved = { kind: "curve", x_label: "Saved", title: "T" };
  assert.deepEqual(specWith(saved, { x_label: null, title: "New", x: "freq" }), { kind: "curve", title: "New", x: "freq" });
  assert.deepEqual(specWith(null, { kind: "heatmap" }), { kind: "heatmap" });
});

test("style changes go setting by setting, REMOVED removes one, null is automatic", () => {
  const saved = { figure: { width_mm: 120, font: { size_pt: 9 } }, quantities: { V: { vmin: 0 } } };
  assert.deepEqual(styleWith(saved, { figure: { width_mm: REMOVED, height_mm: 50 } }), {
    figure: { font: { size_pt: 9 }, height_mm: 50 },
    quantities: { V: { vmin: 0 } },
  });
  assert.deepEqual(styleWith({ figure: { width_mm: 1 } }, { figure: { width_mm: REMOVED } }), {});
  assert.deepEqual(styleWith({}, { figure: { title: { size_pt: null } } }), { figure: { title: { size_pt: null } } });
});

test("the changes between a saved style and the one wanted, and back", () => {
  const saved = { figure: { width_mm: 120, font: { size_pt: 9 } } };
  const wanted = { figure: { font: { size_pt: 10 } }, rcparams: { "xtick.major.pad": 2 } };
  const c = styleChanges(saved, wanted);
  assert.deepEqual(c, { figure: { width_mm: REMOVED, font: { size_pt: 10 } }, rcparams: { "xtick.major.pad": 2 } });
  assert.deepEqual(styleChanges({ figure: { title: { size_pt: 14 } } }, { figure: { title: { size_pt: null } } }), { figure: { title: { size_pt: null } } });
  assert.ok(same(styleWith(saved, c), wanted));
});

test("whether anything is changed", () => {
  const saved = { kind: "curve" };
  assert.equal(changesAnything(NO_CHANGES, saved, {}), false);
  assert.equal(changesAnything({ ...NO_CHANGES, spec: { kind: "curve" } }, saved, {}), false);   // the same as saved
  assert.equal(changesAnything({ ...NO_CHANGES, spec: { kind: null } }, saved, {}), true);
  assert.equal(changesAnything({ ...NO_CHANGES, preset: "talk" }, saved, {}), true);
  assert.equal(changesAnything({ ...NO_CHANGES, override: { figure: { width_mm: 90 } } }, saved, {}), true);
});

test("undo and redo over the whole state", () => {
  let h = { past: [], now: 1, future: [] };
  h = step(h, 2);
  h = step(h, 3);
  h = step(h, 3);                                 // the same again: no step
  assert.deepEqual(h.past, [1, 2]);
  h = undo(h);
  assert.equal(h.now, 2);
  h = redo(h);
  assert.equal(h.now, 3);
  h = undo(undo(h));
  assert.equal(h.now, 1);
  h = step(h, 9);                                 // a new change drops what could be redone
  assert.deepEqual(h.future, []);
  assert.equal(undo(undo(h)).now, 1);
});

// ---- one plot or another (plan 26, decision 1 b) ----------------------------------------------

const SAVED = { kind: "curve", values: ["max", "flat"], x: "freq", title: "T", y_label: "Y", annotations: [{ mark: "hline", y: -3 }] };
const none = (before, spec) => spec;
const patched = (saved, patches) => patches.reduce((c, p) => withPatch(saved, c, p, none), NO_CHANGES);

test("other values are the same plot; another plot type or horizontal axis is another one", () => {
  assert.deepEqual(leftOut(SAVED, { values: ["flat"] }).keys, []);
  assert.equal(leftOut(SAVED, { values: ["flat"] }).otherPlot, false);
  const kind = leftOut(SAVED, { kind: "scatter" });
  assert.equal(kind.otherPlot, true);
  assert.deepEqual(kind.keys.sort(), ["annotations", "x", "y_label"]);        // the title stays
  const x = leftOut(SAVED, { x: "power" });
  assert.equal(x.otherPlot, true);
  assert.deepEqual(x.keys.sort(), ["annotations", "y_label"]);
  // a saved view without x: the axis it draws by itself
  assert.equal(leftOut({ kind: "heatmap", limits: { x: [0, 1] } }, { x: "freq" }, "flux").otherPlot, true);
  assert.equal(leftOut({ kind: "heatmap", limits: { x: [0, 1] } }, { x: "flux" }, "flux").otherPlot, false);
});

test("another complex mode leaves out the saved vertical and colour limits", () => {
  const saved = { kind: "heatmap", complex: "db", limits: { color: [-20, 0], x: [1, 2] } };
  const out = leftOut(saved, { complex: "phase" });
  assert.deepEqual(out.parts, { limits: ["color"] });
  assert.equal(out.complexWas, "db");
  assert.deepEqual(shownSpec(saved, { complex: "phase" }, out).limits, { x: [1, 2] });
  assert.deepEqual(leftOut(saved, { complex: "db" }).parts, {});
});

test("ticking the same values back, in either order, is the saved view again", () => {
  const c = patched(SAVED, [{ values: ["flat"] }, { values: ["flat", "max"] }]);
  assert.deepEqual(c.spec, {});
  assert.ok(!changesAnything(c, SAVED, {}));
});

test("a choice changed and set back gives the saved view again (F-1404)", () => {
  // Log x on and off: off is the same as missing
  assert.deepEqual(patched(SAVED, [{ x_scale: "log" }, { x_scale: undefined }]).spec, {});
  assert.deepEqual(tidy({}, { x_scale: "linear" }), {});
  // another plot type and back: the saved axes, limits and options come back
  const map = { kind: "heatmap", values: ["S"], x: "freq", y: "power", limits: { color: [-20, 0] }, options: { cells: "rows" } };
  const kindPatch = (k) => ({ kind: k, x: undefined, y: undefined, series: undefined, color: undefined, index: undefined });
  const there = patched(map, [kindPatch("curve")]);
  assert.deepEqual(there.spec, { kind: "curve" });
  assert.ok(leftOut(map, there.spec).keys.includes("limits"));
  assert.ok(!leftOut(map, there.spec).keys.includes("options"));             // F-1412: kept
  assert.deepEqual(patched(map, [kindPatch("curve"), kindPatch("heatmap")]).spec, {});
  // another horizontal axis and back: the vertical axis and the slider positions come back
  const live = (before, spec) => ("y" in spec && spec.y === null ? { ...spec, index: {} } : spec);
  let c = withPatch(map, NO_CHANGES, { x: "power", y: undefined, series: undefined }, live);
  assert.deepEqual([...c.auto].sort(), ["index", "y"]);
  c = withPatch(map, c, { x: "freq", y: undefined, series: undefined }, live);
  assert.deepEqual(c.spec, {});
});

test("a change made while Save view was writing stays, over the view saved (F-1400)", () => {
  const old = { kind: "curve", title: "A" };
  const sent = { title: "B" };
  const saved = { kind: "curve", title: "B" };
  assert.deepEqual(rebase(old, sent, { title: "C" }, saved), { title: "C" });
  assert.deepEqual(rebase(old, sent, { title: "B", x_scale: "log" }, saved), { x_scale: "log" });
  assert.deepEqual(rebase(old, sent, {}, saved), { title: "A" });             // taken back meanwhile
  assert.deepEqual(rebase(old, sent, sent, saved), {});
});

test("a setting cleared by hand stays cleared when the choices come back", () => {
  const c = patched(SAVED, [{ y_label: undefined }, { kind: "scatter" }, { kind: "curve" }]);
  assert.deepEqual(c.spec, { y_label: null });
});
