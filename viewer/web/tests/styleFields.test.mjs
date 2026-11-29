// The style forms' fields over a version-4 style (src/styleFields.ts): plan 28a §6, rule 3 — each
// field reads and writes matplotlib's stored values, shown in LBD's words and units.
// Run with `npm test` (plain Node, which reads the TypeScript file directly).
import assert from "node:assert/strict";
import { test } from "node:test";

import { applyWrites, argsShown, argValue, COMMON, cycleColours, cycleText, found, matplotlibLayer, MM, mmOf, rcGroups, rcMatches, rcRefusal, rcText, rcValue, resetField, setByLbd } from "../src/styleFields.ts";

const field = (id) => COMMON.find((f) => f.id === id);
const MPL = { name: "matplotlib", value: { rcparams: { "figure.figsize": [6.4, 4.8], "font.family": ["sans-serif"], "legend.loc": "best", "xtick.direction": "out", "ytick.direction": "out" } } };
const BUILTIN = {
  name: "built-in",
  value: { rcparams: { "figure.figsize": [85 * MM, 64 * MM], "font.family": ["Arial"], "xtick.direction": "in", "ytick.direction": "in", "axes.prop_cycle": "cycler('color', ['#000000', '#0072B2'])" }, kwargs: { scatter: { s: 6.25 }, legend: {} } },
};
const LAYERS = [MPL, BUILTIN];

/** What a common field shows and writes, as the form does it: its value as drawn, then a write. */
function edit(id, changes, value) {
  const f = field(id);
  const now = found(LAYERS, changes, f.paths);
  const w = f.write(value, now.values, now.below);
  return typeof w === "string" ? w : applyWrites(changes, w);
}
const shown = (id, changes = {}) => field(id).show(found(LAYERS, changes, field(id).paths).values);

test("width and height are mm of figure.figsize, each writing the whole pair (exactly as Python's mm)", () => {
  assert.deepEqual(shown("width"), { value: 85 });
  assert.deepEqual(shown("height"), { value: 64 });
  const c = edit("width", {}, 120);
  assert.deepEqual(c, { rcparams: { "figure.figsize": [120 * MM, 64 * MM] } });
  assert.deepEqual(shown("height", c), { value: 64 });
  assert.deepEqual(shown("width", c), { value: 120 });
  assert.equal(mmOf(85 * MM), 85);
  // a value it can't show is "set in JSON" and a write leaves it to JSON
  const odd = { rcparams: { "figure.figsize": "big" } };
  assert.deepEqual(shown("width", odd), { json: "big" });
  assert.match(edit("width", odd, 90), /set in JSON/);
  assert.deepEqual(resetField(c, field("width")), {});
});

test("the font is font.family's first entry; the list is written whole", () => {
  assert.deepEqual(shown("font"), { value: "Arial" });
  assert.deepEqual(edit("font", { rcparams: { "font.family": ["Arial", "DejaVu Sans"] } }, "Helvetica"), { rcparams: { "font.family": ["Helvetica", "DejaVu Sans"] } });
  assert.deepEqual(edit("font", {}, "Helvetica"), { rcparams: { "font.family": ["Helvetica"] } });
});

test("ticks write both directions; differing ones read 'mixed'", () => {
  assert.deepEqual(shown("ticks"), { value: "in" });
  assert.deepEqual(edit("ticks", {}, "out"), { rcparams: { "xtick.direction": "out", "ytick.direction": "out" } });
  assert.deepEqual(shown("ticks", { rcparams: { "xtick.direction": "out" } }), { value: "mixed" });
  assert.equal(typeof edit("ticks", {}, "mixed"), "string");
});

test("the legend's place: inside is legend.loc, beside the plot is kwargs.legend.loc", () => {
  assert.deepEqual(shown("legend-where"), { value: "best" });
  const out = edit("legend-where", {}, "outside right");
  assert.deepEqual(out, { kwargs: { legend: { loc: "outside right upper" } } });
  assert.deepEqual(shown("legend-where", out), { value: "outside right" });
  // back inside: the place beside the plot goes
  assert.deepEqual(edit("legend-where", out, "upper left"), { rcparams: { "legend.loc": "upper left" } });
  assert.deepEqual(shown("legend-where", { rcparams: { "legend.loc": "(0.5, 0.5)" } }), { json: "(0.5, 0.5)" });
  assert.deepEqual(shown("legend-where", { kwargs: { legend: { loc: "outside left upper" } } }), { json: "outside left upper" });
});

test("a place inside over a layer that puts the legend beside the plot writes null (no figure legend)", () => {
  const layers = [...LAYERS, { name: "preset", value: { kwargs: { legend: { loc: "outside upper center" } } } }];
  const f = field("legend-where");
  const now = found(layers, {}, f.paths);
  const c = applyWrites({}, f.write("upper left", now.values, now.below));
  assert.deepEqual(c, { rcparams: { "legend.loc": "upper left" }, kwargs: { legend: { loc: null } } });
  assert.deepEqual(f.show(found(layers, c, f.paths).values), { value: "upper left" });
});

test("the point size is a diameter; scatter's s stores its square", () => {
  assert.deepEqual(shown("point-size"), { value: 2.5 });
  assert.deepEqual(edit("point-size", {}, 3), { kwargs: { scatter: { s: 9 } } });
  assert.deepEqual(shown("point-size", { kwargs: { scatter: { s: [1, 4] } } }), { json: [1, 4] });
});

test("colours are the property cycle's, written as LBD's Python writes them", () => {
  assert.deepEqual(shown("colours"), { value: ["#000000", "#0072B2"] });
  assert.deepEqual(edit("colours", {}, ["tab:orange", "k"]), { rcparams: { "axes.prop_cycle": "cycler('color', ['tab:orange', 'k'])" } });
  assert.equal(cycleText(["#000000", "#0072B2"]), BUILTIN.value.rcparams["axes.prop_cycle"]);
  assert.deepEqual(cycleColours('cycler("color", ["r", "g"])'), ["r", "g"]);
  assert.equal(cycleColours("cycler('color', ['r']) + cycler('linestyle', ['-'])"), null);
  assert.equal(cycleColours("cycler('linestyle', ['-', '--'])"), null);
  assert.deepEqual(shown("colours", { rcparams: { "axes.prop_cycle": "cycler('lw', [1, 2])" } }), { json: "cycler('lw', [1, 2])" });
  assert.match(edit("colours", {}, ["#000000", ""]), /empty/);
});

test("matplotlib's defaults are the lowest layer, of the settings a style may set", () => {
  const cat = { rcparams: [{ key: "font.size", default: 10, class: "allowed" }, { key: "text.usetex", default: false, class: "refused" }] };
  assert.deepEqual(matplotlibLayer(cat), { name: "matplotlib", value: { rcparams: { "font.size": 10 } } });
});

test("an rcParam's text by its kind, and the value typed back", () => {
  assert.equal(rcText({ kind: "number" }, 3.5), "3.5");
  assert.equal(rcText({ kind: "number" }, "figure"), null);
  assert.equal(rcText({ kind: "choice", choices: ["in", "out"] }, "out"), "out");
  assert.equal(rcText({ kind: "choice", choices: ["in", "out"] }, "up"), null);
  assert.equal(rcText({ kind: "text_list" }, ["Arial", "DejaVu Sans"]), "Arial, DejaVu Sans");
  assert.equal(rcText({ kind: "linestyle" }, [0, [1, 2]]), null);
  assert.equal(rcText({ kind: "text" }, 3), "3");
  assert.deepEqual(rcValue({ kind: "number", bounds: [3, 60] }, "9"), { value: 9 });
  assert.match(rcValue({ kind: "number", bounds: [3, 60] }, "90").problem, /Outside the range/);
  assert.equal(rcValue({ kind: "number" }, "abc").problem, "Not a number");
  assert.equal(rcValue({ kind: "integer" }, "2.5").problem, "A whole number");
  assert.deepEqual(rcValue({ kind: "text_list" }, "Arial, DejaVu Sans"), { value: ["Arial", "DejaVu Sans"] });
  assert.deepEqual(rcValue({ kind: "number_list" }, "3.7, 1.6"), { value: [3.7, 1.6] });
  assert.deepEqual(rcValue({ kind: "fontsize", bounds: [3, 60] }, "large"), { value: "large" });
  assert.deepEqual(rcValue({ kind: "fontsize", bounds: [3, 60] }, "12"), { value: 12 });
  assert.deepEqual(rcValue({ kind: "text", bounds: [0, 10] }, "4"), { value: 4 });       // a minor tick count
  assert.deepEqual(rcValue({ kind: "text" }, "auto"), { value: "auto" });
  assert.deepEqual(rcValue({ kind: "color" }, " #ff0000 "), { value: "#ff0000" });
  assert.deepEqual(rcValue({ kind: "marker" }, "1"), { value: "1" });                     // a marker's name stays text
});

test("refused rcParams say so; the search reads keys, LBD's words and help", () => {
  assert.equal(rcRefusal({ class: "refused" }), "not allowed");
  assert.equal(rcRefusal({ class: "set_by_lbd" }), "set by LBD");
  assert.equal(rcRefusal({ class: "allowed" }), "");
  assert.ok(rcMatches("font size", { key: "font.size", help: "" }));
  assert.ok(rcMatches("ticks in", { key: "xtick.direction", help: "", common: "Ticks in or out (x)" }));
  assert.ok(rcMatches("label", { key: "xtick.major.pad", help: "distance to major tick label in points" }));
  assert.ok(!rcMatches("legend", { key: "font.size", help: "" }));
  const g = rcGroups([{ key: "axes.grid", group: "axes" }, { key: "axes.linewidth", group: "axes" }, { key: "font.size", group: "font" }]);
  assert.deepEqual(g.map((x) => [x.group, x.items.length]), [["axes", 2], ["font", 1]]);
});

test("call arguments: JSON where the text is JSON, else the text; the arguments set anywhere", () => {
  assert.equal(argValue("0.5"), 0.5);
  assert.deepEqual(argValue("[1, 2]"), [1, 2]);
  assert.equal(argValue("true"), true);
  assert.equal(argValue("--"), "--");
  assert.equal(argValue("black"), "black");
  assert.deepEqual(argsShown({ call: "scatter" }, LAYERS, { kwargs: { scatter: { alpha: 0.5 } } }), ["s", "alpha"]);
  assert.deepEqual(argsShown({ call: "legend" }, LAYERS, {}), []);
});

test("what a plot type sets itself, in words: for the type in view, or for every type (plan 28a fix X1)", () => {
  const kinds = [
    { name: "curve", title: "Curves", set_by_lbd: {}, style_set_by_lbd: {} },
    { name: "matrix", title: "Matrix", set_by_lbd: { "axes.xlim": "the cells' places" }, style_set_by_lbd: { "rcparams.axes.grid": "no grid through the cells" } },
    { name: "bars", title: "Bars", set_by_lbd: { right_axes: "it follows the left axis" }, style_set_by_lbd: { "kwargs.legend.loc": "above the bars" } },
  ];
  assert.deepEqual(setByLbd(kinds, "view", "axes.xlim", "matrix"), ["set by LBD for Matrix: the cells' places"]);
  assert.deepEqual(setByLbd(kinds, "view", "axes.xlim", "curve"), []);
  assert.deepEqual(setByLbd(kinds, "view", "axes.xlimit", "matrix"), []);                     // a whole name, not a prefix
  assert.deepEqual(setByLbd(kinds, "view", "right_axes.ylim", "bars"), ["set by LBD for Bars: it follows the left axis"]);   // a group covers its paths
  assert.deepEqual(setByLbd(kinds, "style", ["rcparams", "axes.grid"], "matrix"), ["set by LBD for Matrix: no grid through the cells"]);
  assert.deepEqual(setByLbd(kinds, "style", ["kwargs", "legend", "loc"], null), ["set by LBD for Bars: above the bars"]);   // every type
  assert.deepEqual(setByLbd(kinds, "style", ["rcparams", "axes.grid"], "bars"), []);
  assert.deepEqual(setByLbd(undefined, "style", ["rcparams", "axes.grid"], null), []);
});
test("beside the plot over this layer's own place inside: the place inside goes, so one style never gives both (R-5)", () => {
  assert.deepEqual(edit("legend-where", { rcparams: { "legend.loc": "upper left" } }, "outside right"),
    { kwargs: { legend: { loc: "outside right upper" } } });
});
