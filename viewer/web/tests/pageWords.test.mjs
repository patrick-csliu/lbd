// Refusals and notes in the Figure page's words (src/pageWords.ts): plan 21, F-010.
// Run with `npm test` (plain Node, which reads the TypeScript file directly).
import assert from "node:assert/strict";
import { test } from "node:test";

import { forAnotherPlot, inPageWords } from "../src/pageWords.ts";

const labels = { P_still: "Still pressure", P_main: "Main pressure" };

test("the left / right choice is named, with what to do", () => {
  assert.match(inPageWords("right: every plotted value is on the right; leave at least one on the left", labels), /^Left \/ right: .*Choose left/);
  assert.match(inPageWords("right must be a list of the plotted values' names, not []", labels), /^Left \/ right: .*\(by unit\)/);
  assert.equal(inPageWords("right: 'P_still' is not plotted; plotted: ['P_main']", labels), "Left / right: Still pressure is not plotted; plotted: [Main pressure]");
});

test("a curve look names the curve by its label", () => {
  assert.equal(
    inPageWords("lines[0] (P_still) matches no curve of this plot; not applied", labels),
    "Curves: the look set for Still pressure isn't used: that curve isn't drawn.",
  );
  assert.match(inPageWords("lines[1] (P_main at 2) matches no curve of this plot; not applied", labels), /Main pressure \(curve 3\)/);
});

test("a style value out of range names the field and its limit", () => {
  assert.equal(inPageWords("invalid style: rcparams.savefig.dpi: from 50 to 2400 dots per inch, not 10", {}), "Style: DPI (PNG/JPG): from 50 to 2400 dots per inch, not 10.");
  assert.equal(inPageWords("invalid style: rcparams.xtick.minor.ndivs: at most 10, not 30", {}), "Style: the style setting rcparams.xtick.minor.ndivs: at most 10, not 30.");
});

test("other messages stay as they are", () => {
  assert.equal(inPageWords("these values have three units (V, A, K)", labels), "these values have three units (V, A, K)");
});

test("the note about another plot agrees with its nouns", () => {
  assert.match(forAnotherPlot(["limits"]), /limits are for/);
  assert.match(forAnotherPlot(["horizontal label"]), /horizontal label is for/);
  assert.match(forAnotherPlot(["title", "annotations"]), /are for/);
});
