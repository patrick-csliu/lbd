// How a list's column widths change (src/columnWidths.ts, plan 32 item 9). Run with `npm test`.
import assert from "node:assert/strict";
import { test } from "node:test";

import { borderMoved, shownWidths, shrinkToFit, withOwnWidth, withWidth } from "../src/columnWidths.ts";

const MINS = [20, 20, 20, 20];

test("a border dragged changes only the column left of it; the room is at the right end", () => {
  // narrower: the others keep their widths, 100 px of free room after the last column
  assert.deepEqual(withOwnWidth([300, 200, 100, 100], 0, 200, MINS, 700), [200, 200, 100, 100]);
  // wider into the free room: the others still keep theirs
  assert.deepEqual(withOwnWidth([200, 200, 100, 100], 0, 250, MINS, 700), [250, 200, 100, 100]);
  // wider than the room: the columns after it shrink together (50 px), in proportion to what each
  // has above its smallest (180, 80, 80)
  assert.deepEqual(withOwnWidth([200, 200, 100, 100], 0, 350, MINS, 700), [350, 200 - (180 * 50) / 340, 100 - (80 * 50) / 340, 100 - (80 * 50) / 340]);
  // never wider than leaves the columns after it at their smallest; the columns before never move
  assert.deepEqual(withOwnWidth([100, 200, 100, 100], 1, 900, MINS, 500), [100, 360, 20, 20]);
  // never narrower than its smallest; a list that scrolls sideways has no limit
  assert.deepEqual(withOwnWidth([100, 200], 0, 5, MINS, 300), [20, 200]);
  assert.deepEqual(withOwnWidth([100, 200], 0, 900, MINS), [900, 200]);
  // the last column too: alone, the room at the end
  assert.deepEqual(withOwnWidth([100, 200], 1, 150, MINS, 400), [100, 150]);
});

test("with Shift the two columns beside the border trade width; the last column changes alone", () => {
  assert.deepEqual(withWidth([300, 200, 100], 0, 250, MINS), [250, 250, 100]);
  assert.deepEqual(borderMoved([300, 200, 100], 0, 250, true, MINS, 600), [250, 250, 100]);
  assert.deepEqual(borderMoved([300, 200, 100], 0, 250, false, MINS, 600), [250, 200, 100]);
  assert.deepEqual(borderMoved([300, 200, 100], 2, 50, true, MINS, 600), [300, 200, 50]);    // no neighbour after it
});

test("columns too wide for the list shrink together, in proportion, down to their smallest", () => {
  assert.deepEqual(shrinkToFit([100, 100], MINS, 300), [100, 100]);                     // they fit: unchanged
  assert.deepEqual(shrinkToFit([120, 220], MINS, 240), [120 - 100 / 3, 220 - 200 / 3]);   // 100 px less, by what each has above 20
  assert.deepEqual(shrinkToFit([120, 220], MINS, 10), [20, 20]);                       // never below their smallest
});

test("the widths shown: the free room goes first, then every column shrinks; a new column takes the room", () => {
  // saved 200 + 100 in a list of 500: shown as saved, 200 px free after them
  assert.deepEqual(shownWidths([200, 100], [50, 50], MINS, 500), [200, 100]);
  // the list narrower (280): the free room went first, then both shrink in proportion
  assert.deepEqual(shownWidths([200, 100], [50, 50], MINS, 280), [200 - 20 * 180 / 260, 100 - 20 * 80 / 260]);
  // a column added (no saved width) takes the free room, at least its own width
  assert.deepEqual(shownWidths([200, 100, undefined], [50, 50, 90], MINS, 500), [200, 100, 200]);
  assert.deepEqual(shownWidths([200, 100, undefined], [50, 50, 90], MINS, 330), [200 - 60 * 180 / 330, 100 - 60 * 80 / 330, 90 - 60 * 70 / 330]);
  // two added: they share it
  assert.deepEqual(shownWidths([200, undefined, undefined], [50, 50, 90], MINS, 500), [200, 150, 150]);
});
