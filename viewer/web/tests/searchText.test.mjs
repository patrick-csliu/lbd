// The Library's search text as the left boxes write and read it (src/searchText.ts): plan 22.4.
// Run with `npm test` (plain Node, which reads the TypeScript file directly).
// The parts here are written as GET /api/library/parse gives them (search.py reads the text; the
// page never re-reads the rules, it only writes and removes whole parts).
import assert from "node:assert/strict";
import { test } from "node:test";

import { andTexts, filtersText, hasTopOr, isInside, quoted, readBox, samePath, withEdits, withPart, withoutPart, withPartReplaced, withValues, writtenQuoted } from "../src/searchText.ts";

/** A part as the server gives it, found in `text` by its written form. */
function part(text, written, extra = {}) {
  const start = text.indexOf(written);
  assert.ok(start >= 0, `${written} in ${text}`);
  return { text: written, start, end: start + written.length, field: null, op: ":", values: [], negated: false, regex: false, top: true, chip: written, ...extra };
}

test("a value in quotes: only a quote and a backslash that would be read as an escape get a backslash", () => {
  assert.equal(quoted("paper"), '"paper"');
  assert.equal(quoted('say "hi"'), '"say \\"hi\\""');
  assert.equal(quoted("C:\\Users\\me\\Data"), '"C:\\Users\\me\\Data"'); // a Windows path reads as it is
  assert.equal(quoted("D:\\"), '"D:\\\\"'); // a backslash at the end would hide the closing quote
  assert.equal(quoted("\\\\server\\share"), '"\\\\\\server\\share"');
});

test("whether every value of a part is written in quotes", () => {
  const t = 'tag:"a","b" tag:"a",b TAG:"x" -tag:"y" NOT user:"z \\" q" tag:pap';
  assert.equal(writtenQuoted(part(t, 'tag:"a","b"', { field: "tag", values: ["a", "b"] })), true);
  assert.equal(writtenQuoted(part(t, 'tag:"a",b', { field: "tag", values: ["a", "b"] })), false);
  assert.equal(writtenQuoted(part(t, 'TAG:"x"', { field: "tag", values: ["x"] })), true);
  assert.equal(writtenQuoted(part(t, '-tag:"y"', { field: "tag", values: ["y"], negated: true })), true);
  assert.equal(writtenQuoted(part(t, 'NOT user:"z \\" q"', { field: "user", values: ['z " q'], negated: true })), true);
  assert.equal(writtenQuoted(part(t, "tag:pap", { field: "tag", values: ["pap"] })), false);
});

test("a part removed: the spaces around it, an OR and brackets left alone go with it", () => {
  const t = 'alpha tag:"x" beta';
  assert.equal(withoutPart(t, part(t, 'tag:"x"')), "alpha beta");
  assert.equal(withoutPart("alpha", part("alpha", "alpha")), "");
  const o = "(alpha OR beta) gamma";
  assert.equal(withoutPart(o, part(o, "alpha", { top: false })), "(beta) gamma");
  assert.equal(withoutPart(o, part(o, "beta", { top: false })), "(alpha) gamma");
  const b = "-(alpha) gamma";
  assert.equal(withoutPart(b, part(b, "alpha", { top: false })), "gamma");
});

test("a part replaced or added; added after a text with OR, the text is put in brackets", () => {
  const t = 'alpha tag:"x"';
  assert.equal(withPartReplaced(t, part(t, 'tag:"x"'), 'tag:"x","y"'), 'alpha tag:"x","y"');
  assert.equal(withPart("", "is:starred"), "is:starred");
  assert.equal(withPart("alpha  ", "is:starred"), "alpha is:starred");
  assert.equal(withPart("alpha OR beta", 'tag:"x"'), '(alpha OR beta) tag:"x"');
  assert.equal(withPart("(alpha OR beta) gamma", 'tag:"x"'), '(alpha OR beta) gamma tag:"x"');
});

test("a part removed: an AND it leaves at a start, an end or next to a bracket goes with it (F-1301)", () => {
  const t = 'tag:"paper" AND date:2026-03';
  assert.equal(withoutPart(t, part(t, 'tag:"paper"', { field: "tag", values: ["paper"] })), "date:2026-03");
  assert.equal(withoutPart(t, part(t, "date:2026-03", { field: "date", values: ["2026-03"] })), 'tag:"paper"');
  const n = 'points:1000 AND -"flux"';
  assert.equal(withoutPart(n, part(n, "points:1000", { field: "points", values: ["1000"] })), '-"flux"');
  const m = "alpha AND beta AND gamma";
  assert.equal(withoutPart(m, part(m, "beta")), "alpha AND gamma");
  const b = "(alpha AND beta) gamma";
  assert.equal(withoutPart(b, part(b, "alpha", { top: false })), "(beta) gamma");
  assert.equal(withoutPart(b, part(b, "beta", { top: false })), "(alpha) gamma");
  // next to an OR: the AND goes (AND binds first, so the rest keeps its meaning)
  const o = "x OR y AND z";
  assert.equal(withoutPart(o, part(o, "y", { top: false })), "x OR z");
  const p = "x AND y OR z";
  assert.equal(withoutPart(p, part(p, "y", { top: false })), "x OR z");
});

test("a part's values changed keep its field and its 'without'; none left removes it", () => {
  const t = 'alpha NOT tag:"a","b" beta';
  const p = part(t, 'NOT tag:"a","b"', { field: "tag", values: ["a", "b"], negated: true });
  assert.equal(withValues(t, p, ["a"]), 'alpha NOT tag:"a" beta');
  assert.equal(withValues(t, p, []), "alpha beta");
  const two = 'in:"D:\\x" date:2026 gamma';
  const edited = withEdits(two, [
    { part: part(two, "date:2026"), written: null },
    { part: part(two, 'in:"D:\\x"'), written: 'in:"E:\\y"' },
  ]);
  assert.equal(edited, 'in:"E:\\y" gamma');
});

test("OR at the top level, not inside brackets or quotes, nor a lower-case or", () => {
  assert.equal(hasTopOr("a OR b"), true);
  assert.equal(hasTopOr("(a OR b) c"), false);
  assert.equal(hasTopOr('"a OR b"'), false);
  assert.equal(hasTopOr("a or b"), false);
  assert.equal(hasTopOr("ORANGE"), false);
  assert.equal(andTexts("a OR b", "c"), "(a OR b) c");
  assert.equal(andTexts("a b", "c OR d"), "a b (c OR d)");
  assert.equal(andTexts("", "c"), "c");
  assert.equal(andTexts("a", ""), "a");
});

test("the old separate filters as one text, with the same meaning", () => {
  assert.equal(filtersText({}), "");
  assert.equal(
    filtersText({ folder: "C:\\Data", date: "2026-03", project: "Qubit A", tags: ["a", "b c"], users: ["alex"], starred: true, conflicts: true, q: "rabi" }),
    'in:"C:\\Data" date:2026-03 project:"Qubit A" tag:"a","b c" user:"alex" is:starred is:conflict rabi',
  );
  // the old words were plain text, all required: one that is syntax now is quoted, as the server does
  assert.equal(filtersText({ tags: ["paper"], q: "a OR b -draft name:x (y)" }), 'tag:"paper" a "OR" b "-draft" "name:x" "(y)"');
});

test("a box shows the parts that mean exactly what its clicks write", () => {
  const t = 'tag:"paper","draft" -tag:"old" tag:pap (tag:"x" OR y) date:2026-03 date:>=2026-01-15 is:starred in:"D:/Data"';
  const parts = [
    part(t, 'tag:"paper","draft"', { field: "tag", values: ["paper", "draft"] }),
    part(t, '-tag:"old"', { field: "tag", values: ["old"], negated: true }),
    part(t, "tag:pap", { field: "tag", values: ["pap"] }),
    part(t, 'tag:"x"', { field: "tag", values: ["x"], top: false }),
    part(t, "y", { values: ["y"], top: false }),
    part(t, "date:2026-03", { field: "date", values: ["2026-03"] }),
    part(t, "date:>=2026-01-15", { field: "date", op: ">=", values: ["2026-01-15"] }),
    part(t, "is:starred", { field: "is", values: ["starred"] }),
    part(t, 'in:"D:/Data"', { field: "in", values: ["D:/Data"] }),
  ];
  const parse = { parts, problems: [] };
  const tags = readBox(parse, "tag");
  assert.deepEqual(tags.ticked, ["paper", "draft"]);
  assert.deepEqual(tags.crossed.map((c) => c.value), ["old"]);
  assert.equal(tags.typed, 2); // tag:pap and the one inside OR
  const dates = readBox(parse, "date");
  assert.deepEqual(dates.ticked, ["2026-03"]);
  assert.equal(dates.typed, 1);
  assert.equal(readBox(parse, "starred").own?.text, "is:starred");
  assert.equal(readBox(parse, "conflict").own, null);
  assert.deepEqual(readBox(parse, "in").ticked, ["D:/Data"]);
  assert.equal(readBox(parse, "user").own, null);
  assert.equal(readBox(null, "tag").own, null);
});

test("folders compare as paths: either slash, no slash at the end, case on Windows", () => {
  assert.equal(samePath("D:/Data/2026", "D:\\Data\\2026\\", true), true);
  assert.equal(samePath("d:/data", "D:\\Data", true), true);
  assert.equal(samePath("/home/a/Data", "/home/a/data", false), false);
  assert.equal(samePath("/home/a/data/", "/home/a/data", false), true);
  assert.equal(isInside("D:\\Data\\2026\\x.lbd", "d:/data", true), true);
  assert.equal(isInside("D:\\Database\\x.lbd", "D:\\Data", true), false);
  assert.equal(isInside("/home/a/Data/x.lbd", "/home/a/data", false), false);
});
