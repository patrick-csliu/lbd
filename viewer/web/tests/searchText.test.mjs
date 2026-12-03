// The Library's search text as the left boxes write and read it (src/searchText.ts): plan 22.4.
// Run with `npm test` (plain Node, which reads the TypeScript file directly).
// The parts here are written as GET /api/library/parse gives them (search.py reads the text; the
// page never re-reads the rules, it only writes and removes whole parts).
import assert from "node:assert/strict";
import { test } from "node:test";

import { andTexts, attentionText, choiceText, datesChosen, datesText, filtersText, hasTopOr, isInside, quoted, readBox, samePath, withChoice, withEdits, withPart, withoutPart, withPartReplaced, withValues, writtenQuoted } from "../src/searchText.ts";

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

test("a box shows an OR of its own parts as several ticks, the whole OR its own part (plan 28)", () => {
  const t = 'rabi (in:"D:/A" OR in:"D:/B") date:2026-03-03..2026-03-10 tag:"x" OR tag:"y"';
  const g = { start: t.indexOf("("), end: t.indexOf(")") + 1 };
  const parts = [
    part(t, "rabi", { values: ["rabi"] }),
    part(t, 'in:"D:/A"', { field: "in", values: ["D:/A"], top: false, group: g }),
    part(t, 'in:"D:/B"', { field: "in", values: ["D:/B"], top: false, group: g }),
    part(t, "date:2026-03-03..2026-03-10", { field: "date", op: "..", values: ["2026-03-03", "2026-03-10"] }),
    // `a b OR c` is (a b) OR c: these sides aren't joined to the rest by AND, no group
    part(t, 'tag:"x"', { field: "tag", values: ["x"], top: false }),
    part(t, 'tag:"y"', { field: "tag", values: ["y"], top: false }),
  ];
  const parse = { parts, problems: [] };
  const folders = readBox(parse, "in");
  assert.deepEqual(folders.ticked, ["D:/A", "D:/B"]);
  assert.deepEqual([folders.own?.start, folders.own?.end], [g.start, g.end]);
  assert.equal(folders.typed, 0);
  assert.deepEqual(readBox(parse, "date").ticked, ["2026-03-03..2026-03-10"]);
  assert.equal(readBox(parse, "tag").own, null);
  assert.equal(readBox(parse, "tag").typed, 2);
  // an OR with a side the box can't show: every side about the box is a typed filter
  const u = 'in:"D:/A" OR in:D';
  const h = { start: 0, end: u.length };
  const mixed = { parts: [part(u, 'in:"D:/A"', { field: "in", values: ["D:/A"], top: false, group: h }), part(u, "in:D", { field: "in", values: ["D"], top: false, group: h })], problems: [] };
  assert.equal(readBox(mixed, "in").own, null);
  assert.equal(readBox(mixed, "in").typed, 2);
  // several dates any of them
  const v = "date:2026-03-03,2026-03-05";
  assert.deepEqual(readBox({ parts: [part(v, v, { field: "date", values: ["2026-03-03", "2026-03-05"] })], problems: [] }, "date").ticked, ["2026-03-03", "2026-03-05"]);
});

test("a list's chosen entries are one part joined by OR, in brackets beside other parts", () => {
  assert.equal(choiceText("in", ["D:\\A", "D:\\B"]), 'in:"D:\\A" OR in:"D:\\B"');
  assert.equal(choiceText("tag", ["a", "b"]), 'tag:"a","b"');
  assert.equal(choiceText("project", ["p", "q"]), 'project:"p","q"');
  assert.equal(choiceText("user", []), null);
  assert.equal(withChoice("", null, 'in:"A" OR in:"B"'), 'in:"A" OR in:"B"');
  assert.equal(withChoice("rabi", null, 'in:"A" OR in:"B"'), 'rabi (in:"A" OR in:"B")');
  // the own OR replaced: its brackets are in its place, the new OR gets them again
  const t = 'rabi (in:"A" OR in:"B") x';
  const own = { ...part(t, '(in:"A" OR in:"B")', { field: "in" }) };
  assert.equal(withChoice(t, own, 'in:"C"'), 'rabi in:"C" x');
  assert.equal(withChoice(t, own, 'in:"A" OR in:"C"'), 'rabi (in:"A" OR in:"C") x');
  assert.equal(withChoice(t, own, null), "rabi x");
  // alone it needs no brackets
  const s = 'in:"A"';
  assert.equal(withChoice(s, part(s, s, { field: "in" }), 'in:"A" OR in:"B"'), 'in:"A" OR in:"B"');
});

test("dates: a range when they are one, else any of them; a range chooses the entries inside it", () => {
  const days = ["2026-03-03", "2026-03-05", "2026-03-10", "2026-02-20", "2025-12-01"];
  assert.equal(datesText([], days), null);
  assert.equal(datesText(["2026-03"], days), "date:2026-03");
  assert.equal(datesText(["2026-03-10", "2026-03-05", "2026-03-03"], days), "date:2026-03-03..2026-03-10");
  // 03-05 has files and isn't chosen: any of them, in the list's order
  assert.equal(datesText(["2026-03-10", "2026-03-03"], days), "date:2026-03-10,2026-03-03");
  // a month and days next to it
  assert.equal(datesText(["2026-03-05", "2026-03-03", "2026-02"], days), "date:2026-02..2026-03-05");
  // a month holds the day chosen in it
  assert.equal(datesText(["2026-03", "2026-03-05"], days), "date:2026-03");
  const entries = ["2026", "2026-03", "2026-03-10", "2026-03-05", "2026-03-03", "2026-02", "2026-02-20", "2025", "2025-12", "2025-12-01"];
  assert.deepEqual(datesChosen(["2026-02..2026-03-05"], entries), ["2026-03-05", "2026-03-03", "2026-02"]);
  assert.deepEqual(datesChosen(["2025..2026-03-03"], entries), ["2026-03-03", "2026-02", "2025"]);
  assert.deepEqual(datesChosen(["2026-03-10", "2026-03-03"], entries), ["2026-03-10", "2026-03-03"]);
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

test("the Needs attention fold: its entries' words, ticks, crossed entries, and the part it writes (plan 29, item 3)", () => {
  assert.equal(attentionText([]), null);
  assert.equal(attentionText(["conflict"]), "is:conflict");
  assert.equal(attentionText(["unreadable", "cut-off", "stopped"]), "is:unreadable OR unreadable:cut-off OR is:stopped");
  // a typed word ticks its entry; is:damaged is the entry "unreadable"
  const t = "x is:damaged";
  const one = readBox({ parts: [part(t, "x"), part(t, "is:damaged", { field: "is", values: ["damaged"] })], problems: [] }, "attention");
  assert.deepEqual(one.ticked, ["unreadable"]);
  // several, as the fold writes them: one OR
  const o = "is:conflict OR unreadable:left-open";
  const g = { start: 0, end: o.length };
  const two = readBox(
    {
      parts: [
        part(o, "is:conflict", { field: "is", values: ["conflict"], top: false, group: g }),
        part(o, "unreadable:left-open", { field: "unreadable", values: ["left-open"], top: false, group: g }),
      ],
      problems: [],
    },
    "attention",
  );
  assert.deepEqual(two.ticked, ["conflict", "left-open"]);
  assert.equal(two.own.start, 0);
  // "without": crossed; ★ isn't the fold's
  const n = "-is:stopped is:starred";
  const three = readBox({ parts: [part(n, "-is:stopped", { field: "is", values: ["stopped"], negated: true }), part(n, "is:starred", { field: "is", values: ["starred"] })], problems: [] }, "attention");
  assert.deepEqual(three.ticked, []);
  assert.deepEqual(three.crossed.map((c) => c.value), ["stopped"]);
  assert.equal(three.typed, 0);
});
