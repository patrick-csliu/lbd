// What a plugin's screen may ask, and how its words are shown (src/plugins/screenRules.ts): review 2
// of plan 30e, #4, #7, #14. Run with `npm test`.
import assert from "node:assert/strict";
import { test } from "node:test";

import { automationLast, IN_FLIGHT, pluginToast, RATE, refusedText, screenLimits, take } from "../src/plugins/screenRules.ts";

test("the rate is a sliding window: no burst of twice the rate across a second's edge", () => {
  const limits = screenLimits();
  const taken = (at) => Array.from({ length: 10 }, () => take(limits, "call", at)).filter(Boolean).length;
  assert.equal(taken(999), RATE); // just before a whole second
  assert.equal(taken(1001), 0); // just after it: still the same 1000 ms
  assert.equal(taken(1999), RATE); // the first ones are 1000 ms old now
});

test("calls and toasts are counted apart", () => {
  const limits = screenLimits();
  for (let i = 0; i < RATE; i++) assert.ok(take(limits, "call", 0));
  assert.ok(take(limits, "toast", 0));
  assert.ok(!take(limits, "call", 10));
});

test("the screen is told why it was refused", () => {
  assert.equal(IN_FLIGHT, 2);
  assert.match(refusedText("call", "waiting"), /^refused: wait for the earlier call/);
  assert.equal(refusedText("toast", "rate"), "refused: more than 5 lbd.toast a second");
});

test("a screen's message is always shown as the plugin's", () => {
  assert.equal(pluginToast("LBD", "your folder was moved"), "LBD (plugin): your folder was moved");
  assert.equal(pluginToast("LBD Viewer", "LBD Viewer: your folder was moved"), "LBD Viewer (plugin): your folder was moved");
  assert.equal(pluginToast("Demo", "Demo did it"), "Demo (plugin): Demo did it");
});

test("an automation's card says how its last file ended, whatever the state", () => {
  assert.equal(automationLast({ state: "done", text: "" }), "done");
  assert.equal(automationLast({ state: "done", text: "with warnings: it wrote nothing" }), "done with warnings: it wrote nothing");
  assert.equal(automationLast({ state: "skipped", text: "not acted on: its folder isn't one of your folders" }), "skipped: its folder isn't one of your folders");
  assert.equal(automationLast({ state: "failed", text: "it crashed" }), "failed: it crashed");
});
