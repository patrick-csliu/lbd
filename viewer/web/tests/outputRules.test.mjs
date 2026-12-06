// The Output panel's opening rules (src/outputRules.ts): plan 35 §7. Opening the closed panel with
// new warnings or errors changes only what hides one of them.
// Run with `npm test` (plain Node, which reads the TypeScript file directly).
import assert from "node:assert/strict";
import { test } from "node:test";

import { openingChoices, viewHolds } from "../src/outputRules.ts";

const views = [
  { id: "files", name: "Your files and actions", causes: ["your action", "your file", "the computer"] },
  { id: "lbd", name: "LBD", causes: ["LBD", "a bug in LBD"] },
  { id: "lbd-demo", name: "LBD Demo", causes: ["a plugin"], plugin: "lbd-demo" },
  { id: "all", name: "All", causes: null },
];
const line = (id, level, cause, more = {}) => ({ id, time: "", level, cause, text: `line ${id}`, detail: "", version: "", ...more });
const lines = [
  line("t1#0", "Info", "LBD"),
  line("t2#0", "Info", "your file"),
  line("t3#0", "Warning", "your file"),
  line("t4#0", "Error", "a bug in LBD"),
  line("t5#0", "Warning", "a plugin", { plugin: "lbd-demo", call: 3 }),
];
const choices = { view: "lbd", shown: new Set(["Info", "Warning", "Error"]), filter: "", onlyCall: null, clearedAt: null };

test("a view holds its causes' lines; a plugin's view its plugin's; All every line", () => {
  assert.equal(viewHolds(views[0], lines[2]), true);
  assert.equal(viewHolds(views[0], lines[4]), false);
  assert.equal(viewHolds(views[2], lines[4]), true);
  assert.equal(viewHolds(views[3], lines[4]), true);
});

test("nothing new: the choices stay as they were", () => {
  assert.equal(openingChoices(choices, [], views, lines), choices);
});

test("the view is kept when it holds them all, else the one that does, else All", () => {
  assert.equal(openingChoices(choices, [lines[3]], views, lines).view, "lbd");
  assert.equal(openingChoices(choices, [lines[2]], views, lines).view, "files");
  assert.equal(openingChoices(choices, [lines[4]], views, lines).view, "lbd-demo");
  assert.equal(openingChoices(choices, [lines[2], lines[3]], views, lines).view, "all");
});

test("Warning and Error are turned on; the other levels stay as chosen", () => {
  const c = openingChoices({ ...choices, shown: new Set(["Debug"]) }, [lines[3]], views, lines);
  assert.deepEqual([...c.shown].sort(), ["Debug", "Error", "Warning"]);
});

test("the search is cleared only if it hides one of them", () => {
  assert.equal(openingChoices({ ...choices, filter: "line" }, [lines[3]], views, lines).filter, "line");
  assert.equal(openingChoices({ ...choices, filter: "!t4" }, [lines[3]], views, lines).filter, "");
});

test("only this call: kept if it shows them, cleared if it hides one or the view changes", () => {
  const onCall = { ...choices, view: "lbd-demo", onlyCall: 3 };
  assert.equal(openingChoices(onCall, [lines[4]], views, lines).onlyCall, 3);
  assert.equal(openingChoices({ ...onCall, onlyCall: 2 }, [lines[4]], views, lines).onlyCall, null);
  assert.equal(openingChoices(onCall, [lines[2]], views, lines).onlyCall, null);
});

test("Clear: lines before the new ones stay hidden; the new ones show", () => {
  assert.equal(openingChoices({ ...choices, clearedAt: "t2#0" }, [lines[3]], views, lines).clearedAt, "t2#0");
  // cleared after a new one (it was hidden by the view then): it shows again, those before it stay hidden
  assert.equal(openingChoices({ ...choices, clearedAt: "t4#0" }, [lines[2], lines[3]], views, lines).clearedAt, "t2#0");
  assert.equal(openingChoices({ ...choices, clearedAt: "t4#0" }, [lines[0]], views, lines).clearedAt, null);
});
