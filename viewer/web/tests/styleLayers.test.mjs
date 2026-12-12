// The style form's layers (src/styleLayers.ts): plan 20.21a, 20a §7.3, §11.10, 28a §6.
// Run with `npm test` (plain Node, which reads the TypeScript file directly).
import assert from "node:assert/strict";
import { test } from "node:test";

import { countSet, getAt, matches, setAt, settingPaths, sourceOf, swatch, titleOf } from "../src/styleLayers.ts";

const MATPLOTLIB = { rcparams: { "font.size": 10, "xtick.major.size": 3.5, "axes.grid": false } };
const BUILTIN = { rcparams: { "figure.figsize": [3.35, 2.52], "xtick.major.size": 3.5 }, lbd: { bars3d: { cmap: null } } };
const PRESET = { rcparams: { "figure.figsize": [4.72, 2.52] } };
const FILE = { rcparams: { "xtick.major.size": 6 } };
const LAYERS = [
  { name: "matplotlib", value: MATPLOTLIB },
  { name: "built-in", value: BUILTIN },
  { name: "preset", value: PRESET },
  { name: "file", value: FILE },
];

test("a value comes from the changes, else the highest layer that has it", () => {
  assert.deepEqual(sourceOf(LAYERS, {}, ["rcparams", "figure.figsize"]), { value: [4.72, 2.52], from: "preset", inherited: [4.72, 2.52], inheritedFrom: "preset" });
  assert.equal(sourceOf(LAYERS, {}, ["rcparams", "xtick.major.size"]).from, "file");
  assert.equal(sourceOf(LAYERS, {}, ["rcparams", "font.size"]).from, "matplotlib");
  const s = sourceOf(LAYERS, { rcparams: { "font.size": 9 } }, ["rcparams", "font.size"]);
  assert.equal(s.value, 9);
  assert.equal(s.from, "changed");
  assert.equal(s.inherited, 10);
});

test("automatic (null) and from the layers below (missing) are two states", () => {
  const auto = sourceOf(LAYERS, { lbd: { bars3d: { cmap: null } } }, ["lbd", "bars3d", "cmap"]);
  assert.equal(auto.value, null);
  assert.equal(auto.from, "changed");
  const from = sourceOf(LAYERS, {}, ["lbd", "bars3d", "cmap"]);
  assert.equal(from.value, null);
  assert.equal(from.from, "built-in");
});

test("setting and removing at a path keeps the rest and drops emptied objects; keys with dots are one key", () => {
  const a = setAt({}, ["rcparams", "font.size"], 9);
  assert.deepEqual(a, { rcparams: { "font.size": 9 } });
  const b = setAt({ ...a, quantities: { x: { vmin: 1 } } }, ["rcparams", "font.size"], undefined);
  assert.deepEqual(b, { quantities: { x: { vmin: 1 } } });
  assert.deepEqual(setAt({ a: 1 }, ["b"], null), { a: 1, b: null });
  assert.equal(getAt(b, ["quantities", "x", "vmin"]), 1);
  assert.equal(getAt(a, ["rcparams", "font"]), undefined);
});

test("counting and searching", () => {
  assert.equal(countSet({ rcparams: { "font.size": 9, "figure.figsize": [3, 2] }, lbd: { legend: { show: "on" } } }), 3);
  assert.ok(matches("legend", ["lbd", "legend", "max_entries"], "Max entries"));
  assert.ok(matches("legend max", ["lbd", "legend", "max_entries"], "Max entries"));
  assert.ok(!matches("legend", ["lbd", "labels", "unit_format"], "Unit format"));
  assert.ok(matches("unit format", ["lbd", "labels", "unit_format"], "Unit format", "'Frequency (GHz)'"));
});

test("titles and colour swatches", () => {
  assert.equal(titleOf("size_pt"), "Size (pt)");
  assert.equal(titleOf("max_entries"), "Max entries");
  assert.equal(titleOf("right_axis"), "Right axis");
  assert.equal(titleOf("bars3d"), "3D bars");
  assert.equal(swatch("C1", ["#000000", "#0072B2"]), "#0072B2");
  assert.equal(swatch("tab:blue"), "#1f77b4");
  assert.equal(swatch("#00000080"), "#00000080");
  assert.equal(swatch("0.5"), "rgb(128 128 128)");
  assert.equal(swatch("navy"), "navy");
  assert.equal(swatch("not a colour!"), null);
});

test("a layer giving a new place inside puts the legend back inside over a lower place beside (R-5, as the server merges)", () => {
  const beside = { name: "preset", value: { kwargs: { legend: { loc: "outside upper center" } }, rcparams: { "legend.loc": "best" } } };
  const inside = { name: "file", value: { rcparams: { "legend.loc": "upper left" } } };
  const same = { name: "file", value: { rcparams: { "legend.loc": "best" } } };
  assert.deepEqual(sourceOf([...LAYERS, beside, inside], {}, ["kwargs", "legend", "loc"]).value, null);
  assert.deepEqual(sourceOf([...LAYERS, beside, inside], {}, ["kwargs", "legend", "loc"]).from, "file");
  // the same place inside as below says nothing new: the place beside stays
  assert.deepEqual(sourceOf([...LAYERS, beside, same], {}, ["kwargs", "legend", "loc"]).value, "outside upper center");
  // in the changes too
  assert.deepEqual(sourceOf([...LAYERS, beside], { rcparams: { "legend.loc": "lower right" } }, ["kwargs", "legend", "loc"]).value, null);
});

test("the paths of the settings set, a list as one", () => {
  assert.deepEqual(settingPaths({ rcparams: { "font.size": 9, "figure.figsize": [1, 2] }, kwargs: {} }), [["rcparams", "font.size"], ["rcparams", "figure.figsize"]]);
  assert.deepEqual(settingPaths(undefined), []);
});
