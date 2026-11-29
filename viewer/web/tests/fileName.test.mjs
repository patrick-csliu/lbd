// One rule for a file's name on every page (src/fileName.ts, F-1212). Run with `npm test`.
import assert from "node:assert/strict";
import { test } from "node:test";

import { fileBeside, mainName, stem, tabTexts } from "../src/fileName.ts";

test("the file name goes beside a title only where they differ", () => {
  assert.equal(stem("series 045.lbd"), "series 045");
  assert.equal(stem("run.lbd.writing"), "run");
  assert.equal(fileBeside("series 45", "D:\\Data\\series 045.lbd"), "series 045.lbd");
  assert.equal(fileBeside("series 045", "D:/Data/series 045.lbd"), null);
  assert.equal(fileBeside("", "D:/Data/series 045.lbd"), null);
  assert.equal(mainName("", "D:/Data/series 045.lbd"), "series 045.lbd");
  assert.equal(mainName(" Power sweep ", "D:/Data/x.lbd"), "Power sweep");
});

test("tabs with equal texts are told apart by their file names, then their folders", () => {
  const t = tabTexts([
    { path: "D:/a/series 057.lbd", title: "Power = -10 dBm" },
    { path: "D:/a/series 207.lbd", title: "Power = -10 dBm" },
    { path: "D:/a/other.lbd", title: "Other" },
    { path: "D:/b/run.lbd" },
    { path: "D:/c/run.lbd" },
  ]);
  assert.equal(t["D:/a/series 057.lbd"], "Power = -10 dBm · series 057.lbd");
  assert.equal(t["D:/a/series 207.lbd"], "Power = -10 dBm · series 207.lbd");
  assert.equal(t["D:/a/other.lbd"], "Other");
  assert.equal(t["D:/b/run.lbd"], "run.lbd · b");
  assert.equal(t["D:/c/run.lbd"], "run.lbd · c");
});

test("with Tab names: File name, tabs show file names, equal ones with their folders (28.27)", () => {
  const tabs = [
    { path: "D:/a/series 057.lbd", title: "Sweep" },
    { path: "D:/a/series 207.lbd", title: "Sweep" },
    { path: "D:/b/run.lbd", title: "First" },
    { path: "D:/c/run.lbd", title: "Second" },
    { path: "D:/c/notitle.lbd" },
  ];
  const t = tabTexts(tabs, "file_name");
  assert.equal(t["D:/a/series 057.lbd"], "series 057.lbd");
  assert.equal(t["D:/a/series 207.lbd"], "series 207.lbd");
  assert.equal(t["D:/b/run.lbd"], "run.lbd · b");
  assert.equal(t["D:/c/run.lbd"], "run.lbd · c");
  assert.equal(t["D:/c/notitle.lbd"], "notitle.lbd");
  // the default is the title, the file name for a file without one
  const byTitle = tabTexts(tabs);
  assert.equal(byTitle["D:/b/run.lbd"], "First");
  assert.equal(byTitle["D:/c/notitle.lbd"], "notitle.lbd");
  assert.deepEqual(byTitle, tabTexts(tabs, "title"));
});
