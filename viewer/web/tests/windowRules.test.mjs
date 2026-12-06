// A plugin's floating windows (src/plugins/windowRules.ts, plan 35 §8): copies by key, the
// `copies` limit, where a new one starts, what is kept for a reload. Run with `npm test`.
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  closedFiles, fullText, keyProblem, opening, placeKey, PLACES_MAX, readCopies, readPlaces, refitted, startRect, titleProblem, TITLE_MAX, withPlace,
} from "../src/plugins/windowRules.ts";

const rect = { x: 10, y: 20, w: 300, h: 200 };
const copy = (id, key, opened, more = {}) => ({
  id, plugin: "demo", page: "values", key, title: "", file: null, rect, size: [420, 360], shape: "normal", opened, ...more,
});

test("the same page for the same key brings that copy to the front; another key opens a new copy", () => {
  const open = [copy("a", "S21", 1)];
  assert.deepEqual(opening(open, "demo", "values", "S21", "any"), { do: "front", id: "a" });
  assert.deepEqual(opening(open, "demo", "values", "S11", "any"), { do: "new" });
  assert.deepEqual(opening(open, "demo", "other", "S21", "any"), { do: "new" });   // another page
  assert.deepEqual(opening(open, "else", "values", "S21", "any"), { do: "new" });   // another plugin
});

test("without a key, each opening is a new copy", () => {
  const open = [copy("a", null, 1)];
  assert.deepEqual(opening(open, "demo", "values", null, "any"), { do: "new" });
});

test("copies: at most that many; one more brings the oldest to the front", () => {
  const open = [copy("b", "two", 5), copy("a", "one", 2)];
  assert.deepEqual(opening(open, "demo", "values", "three", 2), { do: "full", id: "a", max: 2 });
  assert.deepEqual(opening(open, "demo", "values", "one", 2), { do: "front", id: "a" });   // its own key: still to the front
  assert.deepEqual(opening(open, "demo", "values", "three", 3), { do: "new" });
  assert.equal(fullText("LBD Demo", "Image", 2), "LBD Demo: at most 2 “Image” windows can be open at once; close one to open another.");
  assert.equal(fullText("LBD Demo", "Image", 1), "LBD Demo: at most 1 “Image” window can be open at once; close one to open another.");
});

test("a new copy starts at the top right, moved down and left past an open one at the same place", () => {
  const view = { w: 1200, h: 800 };
  const first = startRect([420, 360], true, undefined, [], view);
  assert.deepEqual(first, { x: 1200 - 420 - 24, y: 72, w: 420, h: 360 });
  const second = startRect([420, 360], true, undefined, [first], view);
  assert.deepEqual(second, { x: first.x - 24, y: 96, w: 420, h: 360 });
});

test("a kept place is used while the plugin's size is the one it started from", () => {
  const view = { w: 1200, h: 800 };
  const place = { rect: { x: 5, y: 6, w: 500, h: 400 }, size: [420, 360] };
  assert.deepEqual(startRect([420, 360], true, place, [], view), { x: 5, y: 6, w: 500, h: 400 });
  // a fixed size keeps the manifest's size, at the kept place
  assert.deepEqual(startRect([420, 360], false, place, [], view), { x: 5, y: 6, w: 420, h: 360 });
  // another size in a new plugin version: afresh
  assert.deepEqual(startRect([600, 300], true, place, [], view), { x: 1200 - 600 - 24, y: 72, w: 600, h: 300 });
});

test("a copy kept for a reload is refitted to the manifest now", () => {
  const fresh = { x: 1, y: 2, w: 600, h: 300 };
  const c = copy("a", "k", 1, { rect: { x: 5, y: 6, w: 500, h: 400 } });
  assert.equal(refitted(c, [420, 360], true, fresh), c);
  assert.deepEqual(refitted(c, [420, 360], false, fresh).rect, { x: 5, y: 6, w: 420, h: 360 });
  assert.deepEqual(refitted(c, [600, 300], true, fresh), { ...c, rect: fresh, size: [600, 300] });
});

test("places are kept per plugin, page and key, the oldest dropped past the limit", () => {
  assert.equal(placeKey("demo", "values", "S21"), "demo/values/S21");
  assert.equal(placeKey("demo", "values", null), "demo/values/");
  let places = {};
  for (let i = 0; i < PLACES_MAX + 5; i++) places = withPlace(places, `k${i}`, { rect, size: [420, 360] });
  assert.equal(Object.keys(places).length, PLACES_MAX);
  assert.ok(!("k0" in places) && `k${PLACES_MAX + 4}` in places);
  places = withPlace(places, "k5", { rect, size: [1, 1] });   // set again: kept last
  assert.equal(Object.keys(places).at(-1), "k5");
});

test("what is read back for a reload: only whole copies and places", () => {
  const good = copy("a", "k", 1);
  assert.deepEqual(readCopies([good, { ...good, rect: null }, { ...good, shape: "big" }, 3, null]), [good]);
  assert.deepEqual(readCopies("nonsense"), []);
  assert.deepEqual(readPlaces({ a: { rect, size: [1, 2] }, b: { rect }, c: 4 }), { a: { rect, size: [1, 2] } });
  assert.deepEqual(readPlaces([]), {});
});

test("the files closed since: their copies close", () => {
  assert.deepEqual(closedFiles(["a", "b", "c"], ["b"]), ["a", "c"]);
  assert.deepEqual(closedFiles([], ["b"]), []);
});

test("a window's title and key are checked", () => {
  assert.equal(titleProblem("S21"), null);
  assert.equal(titleProblem("x".repeat(TITLE_MAX)), null);
  assert.match(titleProblem("x".repeat(TITLE_MAX + 1)), /at most 60 characters/);
  assert.match(titleProblem(5), /is a text/);
  assert.equal(keyProblem(undefined), null);
  assert.equal(keyProblem("S21"), null);
  assert.match(keyProblem(3), /is a text/);
  assert.match(keyProblem("x".repeat(201)), /at most 200/);
});
