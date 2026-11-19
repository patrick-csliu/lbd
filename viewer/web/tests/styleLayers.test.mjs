// The style form's layers (src/styleLayers.ts): plan 20.21a, 20a §7.3, §11.10.
// Run with `npm test` (plain Node, which reads the TypeScript file directly).
import assert from "node:assert/strict";
import { test } from "node:test";

import { countSet, getAt, matches, setAt, sourceOf, swatch, titleOf } from "../src/styleLayers.ts";

const BUILTIN = { figure: { width_mm: 85, title: { size_pt: null }, axes: { axis: { ticks: { length_pt: 3.5 } }, xaxis: {} } } };
const PRESET = { figure: { width_mm: 120 } };
const FILE = { figure: { axes: { xaxis: { ticks: { length_pt: 6 } } } } };
const LAYERS = [
  { name: "built-in", value: BUILTIN },
  { name: "preset", value: PRESET },
  { name: "file", value: FILE },
];

test("a value comes from the changes, else the highest layer that has it", () => {
  assert.deepEqual(sourceOf(LAYERS, {}, ["figure", "width_mm"]), { value: 120, from: "preset", inherited: 120, inheritedFrom: "preset" });
  const s = sourceOf(LAYERS, { figure: { width_mm: 90 } }, ["figure", "width_mm"]);
  assert.equal(s.value, 90);
  assert.equal(s.from, "changed");
  assert.equal(s.inherited, 120);
});

test("automatic (null) and from the preset (missing) are two states", () => {
  const auto = sourceOf(LAYERS, { figure: { title: { size_pt: null } } }, ["figure", "title", "size_pt"]);
  assert.equal(auto.value, null);
  assert.equal(auto.from, "changed");
  const from = sourceOf(LAYERS, {}, ["figure", "title", "size_pt"]);
  assert.equal(from.value, null);
  assert.equal(from.from, "built-in");
});

test("an x-axis setting falls back on the shared axis setting", () => {
  const own = sourceOf(LAYERS, {}, ["figure", "axes", "xaxis", "ticks", "length_pt"], ["figure", "axes", "axis", "ticks", "length_pt"]);
  assert.equal(own.value, 6);
  assert.equal(own.from, "file");
  const shared = sourceOf(LAYERS.slice(0, 2), {}, ["figure", "axes", "xaxis", "ticks", "length_pt"], ["figure", "axes", "axis", "ticks", "length_pt"]);
  assert.equal(shared.value, 3.5);
  assert.equal(shared.from, "built-in");
});

test("setting and removing at a path keeps the rest and drops emptied objects", () => {
  const a = setAt({}, ["figure", "font", "size_pt"], 9);
  assert.deepEqual(a, { figure: { font: { size_pt: 9 } } });
  const b = setAt({ ...a, quantities: { x: { vmin: 1 } } }, ["figure", "font", "size_pt"], undefined);
  assert.deepEqual(b, { quantities: { x: { vmin: 1 } } });
  assert.deepEqual(setAt({ a: 1 }, ["b"], null), { a: 1, b: null });
  assert.equal(getAt(b, ["quantities", "x", "vmin"]), 1);
  assert.equal(getAt(b, ["figure", "font"]), undefined);
});

test("counting and searching", () => {
  assert.equal(countSet({ figure: { width_mm: 1, font: { size_pt: 9 } }, axes: { colors: ["#000"] } }), 3);
  assert.ok(matches("tick", ["figure", "axes", "axis", "ticks", "length_pt"], "Length (pt)"));
  assert.ok(matches("tick length", ["figure", "axes", "axis", "ticks", "length_pt"], "Length (pt)"));
  assert.ok(!matches("legend", ["figure", "width_mm"], "Width (mm)"));
  assert.ok(matches("font size", ["figure", "font", "size_pt"], "Size (pt)", "Size of all text"));
});

test("titles and colour swatches", () => {
  assert.equal(titleOf("size_pt"), "Size (pt)");
  assert.equal(titleOf("width_mm"), "Width (mm)");
  assert.equal(titleOf("max_entries"), "Max entries");
  assert.equal(titleOf("xaxis"), "X axis");
  assert.equal(swatch("C1", ["#000000", "#0072B2"]), "#0072B2");
  assert.equal(swatch("tab:blue"), "#1f77b4");
  assert.equal(swatch("#00000080"), "#00000080");
  assert.equal(swatch("0.5"), "rgb(128 128 128)");
  assert.equal(swatch("navy"), "navy");
  assert.equal(swatch("not a colour!"), null);
});
