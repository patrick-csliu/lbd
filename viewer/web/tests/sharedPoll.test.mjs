// What a page asks for again and again is asked once for all who show it, and not while the page is
// hidden (src/sharedPoll.ts; plan 41, A6). Run with `npm test`.
import assert from "node:assert/strict";
import { test } from "node:test";

import { sharedPoll } from "../src/sharedPoll.ts";

const turn = () => new Promise((r) => setImmediate(r));

/** A page that can be hidden and shown, and a server whose answers are given by hand. */
function page(t) {
  t.mock.timers.enable({ apis: ["setInterval"] });
  const doc = Object.assign(new EventTarget(), { hidden: false });
  globalThis.document = doc;
  t.after(() => delete globalThis.document);
  const asked = [];
  return {
    asked,
    ask: () => new Promise((ok, fail) => asked.push({ ok, fail })),
    show: (visible) => {
      doc.hidden = !visible;
      doc.dispatchEvent(new Event("visibilitychange"));
    },
    tick: () => t.mock.timers.tick(2000),
  };
}

test("two lists share one request, and each gets the answer", async (t) => {
  const p = page(t);
  const poll = sharedPoll(p.ask, 2000);
  const got = [];
  const stopA = poll.listen((a) => got.push(`A${a}`));
  assert.equal(p.asked.length, 1); // asked at once
  p.asked[0].ok(1);
  await turn();
  const stopB = poll.listen((a) => got.push(`B${a}`));
  p.asked[1].ok(2); // the new list asks at once too
  await turn();
  p.tick();
  assert.equal(p.asked.length, 3); // one request for both
  p.asked[2].ok(3);
  await turn();
  assert.deepEqual(got, ["A1", "A2", "B2", "A3", "B3"]);
  stopA();
  stopB();
  p.tick();
  assert.equal(p.asked.length, 3); // nobody shows it: nothing asked
});

test("nothing is asked while the page is hidden; at once when it is shown again", async (t) => {
  const p = page(t);
  const stop = sharedPoll(p.ask, 2000).listen(() => {});
  p.asked[0].ok(1);
  await turn();
  p.show(false);
  for (let i = 0; i < 5; i++) p.tick();
  assert.equal(p.asked.length, 1);
  p.show(true);
  assert.equal(p.asked.length, 2);
  stop();
});

test("a slow answer isn't asked for twice; askNow meanwhile asks again after it", async (t) => {
  const p = page(t);
  const poll = sharedPoll(p.ask, 2000);
  const got = [];
  const stop = poll.listen((a) => got.push(a));
  p.tick();
  p.tick();
  assert.equal(p.asked.length, 1);
  poll.askNow(); // something was changed here: the answer on its way may be from before
  p.asked[0].ok("before");
  await turn();
  assert.equal(p.asked.length, 2);
  p.asked[1].ok("after");
  await turn();
  assert.deepEqual(got, ["before", "after"]);
  assert.equal(p.asked.length, 2);
  stop();
});

test("a failed request: the next turn tries again", async (t) => {
  const p = page(t);
  const got = [];
  const stop = sharedPoll(p.ask, 2000).listen((a) => got.push(a));
  p.asked[0].fail(new Error("the viewer stopped"));
  await turn();
  p.tick();
  p.asked[1].ok("back");
  await turn();
  assert.deepEqual(got, ["back"]);
  stop();
});
