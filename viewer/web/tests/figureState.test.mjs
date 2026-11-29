// The Figure page's state (src/figureState.ts): plan 20.2 point 7, 20a §7.2, §8; plan 28a §4, §6.
// Run with `npm test` (plain Node, which reads the TypeScript file directly).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import {
  changesAnything, flatten, leftOut, NO_CHANGES, pathClass, pathNames, rebase, redo, REMOVED, same, shownSpec, step,
  styleChanges, styleWith, tidy, undo, unflatten, viewAt, viewChanges, viewWith, withPatch, withPaths,
} from "../src/figureState.ts";

test("a view goes path by path: a group's property, a call's argument, a plot type's choice", () => {
  const view = { kind: "curve", axes: { title: "T", xlim: [1, 2] }, kwargs: { colorbar: { ticks: [0, 1] } }, lbd: { matrix: { numbers: true } }, lines: [{ value: "v", color: "red" }] };
  const flat = flatten(view);
  assert.deepEqual(Object.keys(flat).sort(), ["axes.title", "axes.xlim", "kind", "kwargs.colorbar.ticks", "lbd.matrix.numbers", "lines"]);
  assert.deepEqual(unflatten(flat), view);
  assert.deepEqual(viewAt(view, "axes.xlim"), [1, 2]);
  assert.deepEqual(viewAt(view, "kwargs.colorbar"), { ticks: [0, 1] });
  assert.equal(viewAt(view, "axes.ylim"), undefined);
});

test("a change replaces a saved setting, null removes it, a group empties away", () => {
  const saved = { kind: "curve", axes: { xlabel: "Saved", title: "T" } };
  assert.deepEqual(viewWith(saved, { axes: { xlabel: null, title: "New" }, x: "freq" }), { kind: "curve", axes: { title: "New" }, x: "freq" });
  assert.deepEqual(viewWith(saved, { axes: { xlabel: null, title: null } }), { kind: "curve" });
  assert.deepEqual(viewWith(null, { kind: "heatmap" }), { kind: "heatmap" });
  // lists are one setting: a list of looks replaces the saved one whole
  assert.deepEqual(viewWith({ lines: [{ value: "a" }, { value: "b" }] }, { lines: [{ value: "b" }] }), { lines: [{ value: "b" }] });
});

test("the changes between a saved view and the one wanted, and back", () => {
  const saved = { kind: "curve", axes: { title: "T", xlim: [1, 2] }, kwargs: { view_init: { elev: 30 } } };
  const wanted = { kind: "curve", axes: { title: "U" }, kwargs: { view_init: { elev: 30, azim: 10 } } };
  const c = viewChanges(saved, wanted);
  assert.deepEqual(c, { axes: { title: "U", xlim: null }, kwargs: { view_init: { azim: 10 } } });
  assert.ok(same(viewWith(saved, c), wanted));
  assert.deepEqual(withPaths({ axes: { title: "U" } }, { "axes.xlim": null, lines: [] }), { axes: { title: "U", xlim: null }, lines: [] });
});

test("style changes go setting by setting, REMOVED removes one, null is automatic", () => {
  const saved = { rcparams: { "font.size": 9, "lines.linewidth": 1 }, quantities: { V: { vmin: 0 } } };
  assert.deepEqual(styleWith(saved, { rcparams: { "font.size": REMOVED, "axes.grid": true } }), {
    rcparams: { "lines.linewidth": 1, "axes.grid": true },
    quantities: { V: { vmin: 0 } },
  });
  assert.deepEqual(styleWith({ rcparams: { "font.size": 1 } }, { rcparams: { "font.size": REMOVED } }), {});
  assert.deepEqual(styleWith({}, { kwargs: { legend: { loc: null } } }), { kwargs: { legend: { loc: null } } });
});

test("the changes between a saved style and the one wanted, and back", () => {
  const saved = { rcparams: { "font.size": 9, "figure.figsize": [3, 2] } };
  const wanted = { rcparams: { "font.size": 10 }, kwargs: { legend: { loc: "outside right upper" } } };
  const c = styleChanges(saved, wanted);
  assert.deepEqual(c, { rcparams: { "figure.figsize": REMOVED, "font.size": 10 }, kwargs: { legend: { loc: "outside right upper" } } });
  assert.ok(same(styleWith(saved, c), wanted));
});

test("whether anything is changed", () => {
  const saved = { kind: "curve" };
  assert.equal(changesAnything(NO_CHANGES, saved, {}), false);
  assert.equal(changesAnything({ ...NO_CHANGES, spec: { kind: "curve" } }, saved, {}), false);   // the same as saved
  assert.equal(changesAnything({ ...NO_CHANGES, spec: { kind: null } }, saved, {}), true);
  assert.equal(changesAnything({ ...NO_CHANGES, preset: "talk" }, saved, {}), true);
  assert.equal(changesAnything({ ...NO_CHANGES, override: { rcparams: { "font.size": 9 } } }, saved, {}), true);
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

// ---- one plot or another (plan 26, decision 1 b; by paths, plan 28a §4) ------------------------

test("the leave-out classes are lbd.plot's (view_paths.json)", () => {
  const classes = JSON.parse(readFileSync(new URL("../../../languages/python/src/lbd/plot/view_paths.json", import.meta.url), "utf-8"));
  for (const p of classes.plot_own) assert.equal(pathClass(p), "plot_own", p);
  for (const p of classes.kind_free.filter((p) => p !== "axes.*")) assert.equal(pathClass(p), "kind_free", p);
  assert.equal(pathClass("axes.facecolor"), "kind_free");                  // every other axes look
  assert.equal(pathClass("right_axes.ylim"), "plot_own");                  // a group stands for all in it
  assert.equal(pathClass("kwargs.colorbar.ticks"), "plot_own");
  assert.equal(pathClass("lbd.matrix.numbers"), "kind_free");
  assert.equal(pathClass("x"), "kind_own");
});

const SAVED = {
  kind: "curve", values: ["max", "flat"], x: "freq",
  axes: { title: "T", ylabel: "Y", facecolor: "#eee" },
  calls: [{ method: "axhline", args: [-3] }],
};
const none = (before, spec) => spec;
const patched = (saved, patches) => patches.reduce((c, p) => withPatch(saved, c, p, none), NO_CHANGES);

test("other values are the same plot; another plot type or horizontal axis is another one", () => {
  assert.deepEqual(leftOut(SAVED, { values: ["flat"] }).paths, []);
  assert.equal(leftOut(SAVED, { values: ["flat"] }).otherPlot, false);
  const kind = leftOut(SAVED, { kind: "scatter" });
  assert.equal(kind.otherPlot, true);
  assert.deepEqual(kind.paths.sort(), ["axes.ylabel", "calls", "x"]);      // the title and looks stay
  const x = leftOut(SAVED, { x: "power" });
  assert.equal(x.otherPlot, true);
  assert.deepEqual(x.paths.sort(), ["axes.ylabel", "calls"]);
  assert.deepEqual(shownSpec(SAVED, { x: "power" }, x), { kind: "curve", values: ["max", "flat"], x: "power", axes: { title: "T", facecolor: "#eee" } });
  // a saved view without x: the axis it draws by itself
  assert.equal(leftOut({ kind: "heatmap", axes: { xlim: [0, 1] } }, { x: "freq" }, "flux").otherPlot, true);
  assert.equal(leftOut({ kind: "heatmap", axes: { xlim: [0, 1] } }, { x: "flux" }, "flux").otherPlot, false);
  assert.deepEqual(pathNames(kind.paths), ["vertical label", "annotations", "horizontal axis"]);
});

test("another complex mode leaves out the saved vertical and colour limits", () => {
  const saved = { kind: "heatmap", complex: "db", mappable: { clim: [-20, 0] }, axes: { xlim: [1, 2] }, kwargs: { colorbar: { ticks: [-20, 0], label: "S" } } };
  const out = leftOut(saved, { complex: "phase" });
  assert.deepEqual(out.complexPaths.sort(), ["kwargs.colorbar.ticks", "mappable.clim"]);
  assert.equal(out.complexWas, "db");
  const shown = shownSpec(saved, { complex: "phase" }, out);
  assert.deepEqual(shown.axes, { xlim: [1, 2] });
  assert.deepEqual(shown.kwargs, { colorbar: { label: "S" } });
  assert.equal(shown.mappable, undefined);
  assert.deepEqual(leftOut(saved, { complex: "db" }).complexPaths, []);
  // set again in this mode: the page's own, not left out
  assert.deepEqual(leftOut(saved, { complex: "phase", mappable: { clim: [0, 3] } }).complexPaths, ["kwargs.colorbar.ticks"]);
});

test("ticking the same values back, in either order, is the saved view again", () => {
  const c = patched(SAVED, [{ values: ["flat"] }, { values: ["flat", "max"] }]);
  assert.deepEqual(c.spec, {});
  assert.ok(!changesAnything(c, SAVED, {}));
});

test("a choice changed and set back gives the saved view again (F-1404)", () => {
  // Log x on and off: off is the same as missing
  assert.deepEqual(patched(SAVED, [{ axes: { xscale: "log" } }, { axes: { xscale: undefined } }]).spec, {});
  assert.deepEqual(tidy({}, { axes: { xscale: "linear" } }), {});
  // another plot type and back: the saved axes, limits and own choices come back
  const map = { kind: "heatmap", values: ["S"], x: "freq", y: "power", mappable: { clim: [-20, 0] }, lbd: { heatmap: { cells: "rows" } } };
  const kindPatch = (k) => ({ kind: k, x: undefined, y: undefined, series: undefined, color: undefined, index: undefined });
  const there = patched(map, [kindPatch("curve")]);
  assert.deepEqual(there.spec, { kind: "curve" });
  assert.ok(leftOut(map, there.spec).paths.includes("mappable.clim"));
  assert.ok(!leftOut(map, there.spec).paths.includes("lbd.heatmap.cells"));  // F-1412: kept
  assert.deepEqual(patched(map, [kindPatch("curve"), kindPatch("heatmap")]).spec, {});
  // another horizontal axis and back: the vertical axis and the slider positions come back
  const live = (before, spec) => ("y" in spec && spec.y === null ? { ...spec, index: {} } : spec);
  let c = withPatch(map, NO_CHANGES, { x: "power", y: undefined, series: undefined }, live);
  assert.deepEqual([...c.auto].sort(), ["index", "y"]);
  c = withPatch(map, c, { x: "freq", y: undefined, series: undefined }, live);
  assert.deepEqual(c.spec, {});
});

test("a patch sets one property of a group and leaves the others", () => {
  const saved = { kind: "curve", axes: { title: "T", xlim: [1, 2] } };
  let c = withPatch(saved, NO_CHANGES, { axes: { ylim: [0, 5] } }, none);
  c = withPatch(saved, c, { axes: { xlim: undefined } }, none);
  assert.deepEqual(c.spec, { axes: { ylim: [0, 5], xlim: null } });
  assert.deepEqual(viewWith(saved, c.spec), { kind: "curve", axes: { title: "T", ylim: [0, 5] } });
  // a whole group removed: each of its settings
  c = withPatch(saved, NO_CHANGES, { axes: undefined }, none);
  assert.deepEqual(viewWith(saved, c.spec), { kind: "curve" });
});

test("a change made while Save view was writing stays, over the view saved (F-1400)", () => {
  const old = { kind: "curve", axes: { title: "A" } };
  const sent = { axes: { title: "B" } };
  const saved = { kind: "curve", axes: { title: "B" } };
  assert.deepEqual(rebase(old, sent, { axes: { title: "C" } }, saved), { axes: { title: "C" } });
  assert.deepEqual(rebase(old, sent, { axes: { title: "B", xscale: "log" } }, saved), { axes: { xscale: "log" } });
  assert.deepEqual(rebase(old, sent, {}, saved), { axes: { title: "A" } });             // taken back meanwhile
  assert.deepEqual(rebase(old, sent, sent, saved), {});
});

test("a setting cleared by hand stays cleared when the choices come back", () => {
  const c = patched(SAVED, [{ axes: { ylabel: undefined } }, { kind: "scatter" }, { kind: "curve" }]);
  assert.deepEqual(c.spec, { axes: { ylabel: null } });
});
