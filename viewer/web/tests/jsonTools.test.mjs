// The JSON editor's checks (src/jsonTools.ts): plan 20a §7.4, §11.12.
// Run with `npm test` (plain Node, which reads the TypeScript file directly).
import assert from "node:assert/strict";
import { test } from "node:test";

import { checkFormat, formatJson, lineCol, parsePath, placeProblems, whereAt } from "../src/jsonTools.ts";

test("good JSON is read", () => {
  const r = checkFormat('{"figure": {"width_mm": 85}}');
  assert.deepEqual(r.value, { figure: { width_mm: 85 } });
  assert.equal(r.marks.length, 0);
});

test("a trailing comma, a comment and a missing comma are marked where they are", () => {
  const text = '{\n  "a": 1,\n}';
  const r = checkFormat(text);
  assert.equal(r.value, undefined);
  assert.equal(r.marks.length, 1);
  assert.match(r.marks[0].message, /comma before the end/);
  assert.equal(lineCol(text, r.marks[0].from).line, 3);
  assert.match(checkFormat('{"a": 1 // why\n}').marks[0].message, /no comments/);
  const missing = checkFormat('{"a": 1\n "b": 2}');
  assert.match(missing.marks[0].message, /comma expected/);
  assert.equal(lineCol('{"a": 1\n "b": 2}', missing.marks[0].from).line, 2);
});

test("a key given twice is refused at the second one", () => {
  const text = '{"figure": {"dpi": 300, "width_mm": 80, "dpi": 600}}';
  const r = checkFormat(text);
  assert.equal(r.value, undefined);
  assert.equal(r.marks.length, 1);
  assert.match(r.marks[0].message, /"dpi" is given twice/);
  assert.equal(text.slice(r.marks[0].from, r.marks[0].to), '"dpi"');
  assert.ok(r.marks[0].from > text.indexOf("width_mm"));
});

test("empty text asks for JSON", () => {
  assert.match(checkFormat("  ").marks[0].message, /empty/);
});

test("paths are split into keys and positions, without the part the text doesn't hold", () => {
  assert.deepEqual(parsePath("figure.font.size_pt"), ["figure", "font", "size_pt"]);
  assert.deepEqual(parsePath("annotations[2].kwargs.color", "annotations"), [2, "kwargs", "color"]);
  assert.deepEqual(parsePath("annotations[0]", "annotations"), [0]);
});

test("the server's problems are marked at their key, or the nearest one there", () => {
  const text = '{\n  "figure": {\n    "font": {"sise_pt": 9}\n  }\n}';
  const [m] = placeProblems(text, [{ path: "figure.font.sise_pt", message: "unknown" }]);
  assert.equal(text.slice(m.from, m.to), '"sise_pt"');
  const [n] = placeProblems(text, [{ path: "figure.axes.nothing", message: "x" }]);
  assert.equal(text.slice(n.from, n.to), '"figure"');
  const list = '[\n  {"method": "axhline"},\n  {"method": "nope"}\n]';
  const [a] = placeProblems(list, [{ path: "annotations[1]", message: "no method" }], "annotations");
  assert.equal(lineCol(list, a.from).line, 3);
});

test("format: every object one key per line, keys in their order (plan 26 item 2)", () => {
  const out = formatJson({ b: [1, 2, 3], a: { c: 1 } });
  assert.equal(out, '{\n  "b": [1, 2, 3],\n  "a": {\n    "c": 1\n  }\n}');
  // a short object is never put on one line: two annotations look alike
  const two = formatJson([
    { method: "axhspan", args: [0, 1], kwargs: { label: "G(0) ± 1.0 dB", alpha: 0.2, color: "0.5" } },
    { method: "axvline", kwargs: { x: 3, color: "C1", linestyle: "--", label: "a much longer text than the first" } },
  ]);
  const lines = two.split("\n");
  assert.ok(!lines.some((l) => /\{.*:.*\}/.test(l)), two);
  assert.equal(lines.filter((l) => l.trim() === '"kwargs": {').length, 2);
  assert.equal(formatJson({}), "{}");
  assert.equal(formatJson([]), "[]");
  assert.equal(formatJson({ a: {} }), '{\n  "a": {}\n}');
});

test("format: a list of plain numbers or texts on one line only when it fits the width", () => {
  const colors = ["#000000", "#0072B2", "#E69F00", "#D55E00", "#56B4E9", "#009E73", "#CC79A7"];
  const wide = formatJson({ figure: { axes: { colors } } }, 120);
  assert.ok(wide.split("\n").some((l) => l.includes('"colors": ["#000000", "#0072B2"')), wide);
  const narrow = formatJson({ figure: { axes: { colors } } }, 40);
  const nl = narrow.split("\n");
  assert.ok(nl.some((l) => l.trim() === '"colors": ['), narrow);
  assert.equal(nl.filter((l) => /^\s+"#[0-9A-F]{6}",?$/.test(l)).length, colors.length);
  assert.ok(nl.every((l) => l.length <= 40), narrow);
  // a list holding an object or a list is always one item per line
  assert.ok(formatJson({ a: [[1, 2]] }, 200).includes('"a": [\n'));
  assert.ok(formatJson({ a: [{ b: 1 }] }, 200).includes('"a": [\n'));
});

test("format: the text read back is the value given", () => {
  const values = [
    { figure: { width_mm: 85, font: { size_pt: 9, family: ["Arial", "sans-serif"] } }, rcparams: { "xtick.major.pad": 3.5 } },
    [{ mark: "vline", x: 1.5e-9, kwargs: { label: 'say "hi"\n', alpha: null, on: true } }, { args: [-1, 0, 1e300] }],
    "text", 3, null, true, [], {},
  ];
  for (const v of values) {
    for (const w of [20, 80, 200]) assert.deepEqual(JSON.parse(formatJson(v, w)), v);
  }
});

test("where the cursor is: the object's path and whether a key is typed", () => {
  const text = '{"figure": {"font": {"si": 1}}}';
  const w = whereAt(text, text.indexOf('"si"') + 2);
  assert.deepEqual(w.path, ["figure", "font"]);
  assert.equal(w.key, true);
  const v = whereAt('{"on": "x"}', 9);
  assert.deepEqual(v.path, ["on"]);
  assert.equal(v.key, false);
});

import { annotationSuggestions, schemaAt, styleSuggestions } from "../src/jsonTools.ts";

const SCHEMA = {
  type: "object",
  properties: {
    figure: { $ref: "#/$defs/Fig", description: "The figure" },
    rcparams: { type: "object", additionalProperties: true },
    quantities: { type: "object", additionalProperties: { $ref: "#/$defs/Q" } },
  },
  $defs: {
    Fig: { type: "object", properties: { width_mm: { type: "number", description: "Width" }, legend: { $ref: "#/$defs/Leg" } } },
    Leg: { type: "object", properties: { location: { type: "string", enum: ["best", "upper right"], description: "Where" } } },
    Q: { type: "object", properties: { vmin: { anyOf: [{ type: "number" }, { type: "null" }], description: "Lowest" } } },
  },
};

test("style suggestions: keys with descriptions, enum values, rcParams names, map entries", () => {
  assert.deepEqual(styleSuggestions(SCHEMA, [], { path: ["figure"], key: true }).map((s) => s.label), ["width_mm", "legend"]);
  assert.equal(styleSuggestions(SCHEMA, [], { path: ["figure"], key: true })[0].detail, "Width");
  assert.deepEqual(styleSuggestions(SCHEMA, [], { path: ["figure", "legend", "location"], key: false }).map((s) => s.label), ["best", "upper right"]);
  assert.deepEqual(styleSuggestions(SCHEMA, ["xtick.major.pad"], { path: ["rcparams"], key: true }).map((s) => s.label), ["xtick.major.pad"]);
  assert.deepEqual(styleSuggestions(SCHEMA, [], { path: ["quantities", "S21"], key: true }).map((s) => s.label), ["vmin"]);
  assert.equal(schemaAt(SCHEMA, ["figure", "nothing"]), undefined);
});

test("annotation suggestions: item keys, targets, the methods of the item's target", () => {
  const words = { targets: ["axes", "legend"], methods: { axes: ["axhline"], legend: ["set_title"] }, patches: ["Rectangle"], marks: ["vline"] };
  assert.ok(annotationSuggestions(words, { path: [0], key: true }, []).some((s) => s.label === "method"));
  assert.deepEqual(annotationSuggestions(words, { path: [0, "on"], key: false }, []).map((s) => s.label), ["axes", "legend"]);
  assert.deepEqual(annotationSuggestions(words, { path: [0, "method"], key: false }, [{ on: "legend" }]).map((s) => s.label), ["set_title"]);
  assert.deepEqual(annotationSuggestions(words, { path: [0, "method"], key: false }, [{}]).map((s) => s.label), ["axhline"]);
});
