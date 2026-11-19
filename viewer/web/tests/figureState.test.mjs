// The Figure page's state (src/figureState.ts): plan 20.2 point 7, 20a §7.2, §8.
// Run with `npm test` (plain Node, which reads the TypeScript file directly).
import assert from "node:assert/strict";
import { test } from "node:test";

import { changesAnything, NO_CHANGES, redo, REMOVED, same, specWith, step, styleChanges, styleWith, undo } from "../src/figureState.ts";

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
