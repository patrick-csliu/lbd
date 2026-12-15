// A file's title asked for under one list of tabs shows also when the list changed while it was on
// its way (src/titlesAsked.ts; plan 41, B3). Run with `npm test`.
import assert from "node:assert/strict";
import { test } from "node:test";

import { askTitles, known } from "../src/titlesAsked.ts";

test("a title on its way when the tabs change reaches the page's new render", async () => {
  known.clear();
  const answer = {};
  const asked = [];
  const ask = (p) => {
    asked.push(p);
    return new Promise((ok) => (answer[p] = () => ok({ title: p === "a.lbd" ? "Rabi" : null })));
  };
  let first = 0, second = 0;
  const stopFirst = askTitles(["a.lbd"], ask, () => first++);
  stopFirst(); // another tab opened: the page renders again with a new list
  askTitles(["a.lbd", "b.lbd"], ask, () => second++);
  assert.deepEqual(asked, ["a.lbd", "b.lbd"]); // a.lbd isn't asked twice
  answer["a.lbd"]();
  await new Promise((r) => setTimeout(r, 0));
  assert.equal(known.get("a.lbd"), "Rabi");
  assert.equal(first, 0); // the old render is gone
  assert.equal(second, 1); // the new one shows the title
});

test("a file that can't be read is asked again next time", async () => {
  known.clear();
  let n = 0;
  askTitles(["gone.lbd"], () => (n++, Promise.reject(new Error("gone"))), () => {});
  await new Promise((r) => setTimeout(r, 0));
  assert.equal(known.has("gone.lbd"), false);
  askTitles(["gone.lbd"], () => (n++, Promise.reject(new Error("gone"))), () => {});
  assert.equal(n, 2);
});
