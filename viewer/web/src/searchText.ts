import type { SearchParse, SearchPart } from "./api";

/**
 * The Library's search text as the left boxes write and read it (plan 22.4). There is one search
 * state: the text. A click in a box writes the part a person could type (`tag:"paper"`,
 * `date:2026-03`, `in:"D:\Data"`, `is:starred`) and removes it again; a typed part that means
 * exactly what a click writes shows in its box.
 *
 * The server reads the text (search.py, GET /api/library/parse gives its parts with their places);
 * this file never re-reads the rules: it writes whole parts, and removes or replaces parts at the
 * places the server gave. Pure functions, tested in tests/searchText.test.mjs.
 */

/** A value in quotes, as a click writes it. Inside quotes only `\"` and `\\` are escapes, so only a
 *  quote, and a backslash before a quote, a backslash or the end, get a backslash before them: a
 *  Windows path reads as it is (`"C:\Users\me"`). */
export function quoted(value: string): string {
  let out = "";
  for (let i = 0; i < value.length; i++) {
    const c = value[i];
    const next = value[i + 1];
    if (c === '"') out += '\\"';
    else if (c === "\\" && (next === undefined || next === '"' || next === "\\")) out += "\\\\";
    else out += c;
  }
  return `"${out}"`;
}

/** Whether every value of a part is written in quotes (`tag:"a","b"`, not `tag:a` or `tag:"a",b`).
 *  A quoted label means that label and those under it, as a tick does; unquoted, it also finds
 *  labels that only contain the text, which a box can't show. */
export function writtenQuoted(part: SearchPart): boolean {
  const colon = part.text.indexOf(":");
  if (colon < 0) return false;
  const rest = part.text.slice(colon + 1);
  let i = 0;
  let count = 0;
  while (i < rest.length) {
    if (rest[i] !== '"') return false;
    i++;
    while (i < rest.length && rest[i] !== '"') {
      if (rest[i] === "\\" && (rest[i + 1] === '"' || rest[i + 1] === "\\")) i++;
      i++;
    }
    if (i >= rest.length) return false; // the quote isn't closed
    i++;
    count++;
    if (i < rest.length) {
      if (rest[i] !== ",") return false;
      i++;
    }
  }
  return count > 0 && count === part.values.length;
}

/** Whether the text has an `OR` at its top level (outside brackets and quotes): a part added to it
 *  must then go after the text in brackets, or it would join only the last side of the OR. */
export function hasTopOr(text: string): boolean {
  let depth = 0;
  let inQuote = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (inQuote) {
      if (c === "\\" && (text[i + 1] === '"' || text[i + 1] === "\\")) i++;
      else if (c === '"') inQuote = false;
    } else if (c === '"') inQuote = true;
    else if (c === "(") depth++;
    else if (c === ")") depth = Math.max(0, depth - 1);
    else if (depth === 0 && text.startsWith("OR", i) && (i === 0 || /\s/.test(text[i - 1])) && (i + 2 === text.length || /[\s(]/.test(text[i + 2])))
      return true;
  }
  return false;
}

/** Two search texts joined by AND (the Files sidebar's words and the Library's search). */
export function andTexts(a: string, b: string): string {
  const side = (t: string) => (hasTopOr(t) ? `(${t})` : t);
  const parts = [a.trim(), b.trim()].filter(Boolean);
  return parts.length < 2 ? parts.join("") : parts.map(side).join(" ");
}

/** The text with one more part at the end (joined by AND). */
export function withPart(text: string, written: string): string {
  const t = text.trim();
  if (!t) return written;
  return `${hasTopOr(t) ? `(${t})` : t} ${written}`;
}

/** The text with a part written differently (the same place). */
export function withPartReplaced(text: string, part: SearchPart, written: string): string {
  return text.slice(0, part.start) + written + text.slice(part.end);
}

/** The text without a part: the spaces around it, the `AND` or `OR` that joined it to the rest,
 *  brackets it leaves empty and a `-` / `NOT` before those brackets go with it, so the rest reads as
 *  before. With an operator on both sides, an `AND` goes before an `OR` (AND binds first: `x OR y AND
 *  z` without y is `x OR z`). An operator is never left at a start, an end or next to a bracket
 *  (F-1301: it would be read as a word, or as a mistake). */
export function withoutPart(text: string, part: SearchPart): string {
  let before = text.slice(0, part.start);
  let after = text.slice(part.end);
  const opBefore = /(^|[\s(])(AND|OR)\s*$/.exec(before);
  const opAfter = /^\s*(AND|OR)(?=[\s()]|$)/.exec(after);
  // the operator that joined the part to the rest goes with it
  if (opBefore && (!opAfter || !(opAfter[1] === "AND" && opBefore[2] === "OR"))) before = before.slice(0, opBefore.index + opBefore[1].length);
  else if (opAfter) after = after.slice(opAfter[0].length);
  for (;;) {
    const b = before.trimEnd(), a = after.trimStart();
    if (!(b.endsWith("(") && a.startsWith(")"))) break;
    before = b.slice(0, -1).replace(/(^|[\s(])(-|NOT\s*)$/, "$1");
    after = a.slice(1);
  }
  const b = before.trimEnd(), a = after.trimStart();
  const space = b && a && !b.endsWith("(") && !a.startsWith(")") ? " " : "";
  return (b + space + a).trim();
}

/** The text with a part's values changed, its field and any `-` / `NOT` kept (`tag:"a","b"` →
 *  `tag:"a"`); no values left: the part removed. */
export function withValues(text: string, part: SearchPart, values: string[]): string {
  if (!values.length) return withoutPart(text, part);
  const head = part.text.slice(0, part.text.indexOf(":") + 1);
  return withPartReplaced(text, part, head + values.map(quoted).join(","));
}

/** Several parts changed at once (null: removed), from the last one back, so the places the server
 *  gave stay right for the ones before it. */
export function withEdits(text: string, edits: { part: SearchPart; written: string | null }[]): string {
  let out = text;
  for (const { part, written } of [...edits].sort((a, b) => b.part.start - a.part.start))
    out = written === null ? withoutPart(out, part) : withPartReplaced(out, part, written);
  return out;
}

/** The Library's filters as they were kept before plan 22 (separate fields), as one text with the
 *  same meaning; the same rules as the server's `search.filters_text` (old pages, handed-over
 *  queries and this browser tab's kept filters are converted once, when read). */
export interface OldFilters {
  folder?: string | null;
  date?: string;
  project?: string;
  tags?: string[];
  users?: string[];
  starred?: boolean;
  conflicts?: boolean;
  q?: string;
}

/** A word of an old search that is syntax now (an operator, a field, a quote, a bracket, a
 *  pattern's slash, a leading `-`): the old words were plain text, all of them required. */
const OLD_SYNTAX = /^(OR|AND|NOT)$|[:"()\\/]|^-/;

export function filtersText(old: OldFilters): string {
  const out: string[] = [];
  if (old.folder) out.push("in:" + quoted(old.folder));
  if (old.date) out.push("date:" + old.date);
  if (old.project) out.push("project:" + quoted(old.project));
  if (old.tags?.length) out.push("tag:" + old.tags.map(quoted).join(","));
  if (old.users?.length) out.push("user:" + old.users.map(quoted).join(","));
  if (old.starred) out.push("is:starred");
  if (old.conflicts) out.push("is:conflict");
  for (const word of (old.q ?? "").split(/\s+/).filter(Boolean)) out.push(OLD_SYNTAX.test(word) ? quoted(word) : word);
  return out.join(" ");
}

/** The left boxes: the three label trees, the folder tree, the date tree, ★, ⚠ and the "Needs
 *  attention" fold (`attention`: its entries are `is:` and `unreadable:` words, attentionText). */
export type BoxKind = "project" | "user" | "tag" | "in" | "date" | "starred" | "conflict" | "attention";

/** The "Needs attention" fold's entries and the part each writes (plan 29, item 3). */
export const ATTENTION_WORDS: Record<string, string> = {
  conflict: "is:conflict",
  unreadable: "is:unreadable",
  "left-open": "unreadable:left-open",
  "cut-off": "unreadable:cut-off",
  newer: "unreadable:newer",
  "nothing-measured": "unreadable:nothing-measured",
  other: "unreadable:other",
  stopped: "is:stopped",
  silent: "is:silent",
};
/** The `is:` words that are the fold's (`damaged` is `unreadable`, kept from before). */
const ATTENTION_IS = ["conflict", "unreadable", "damaged", "stopped", "silent"];
const UNREADABLE_WORDS = ["left-open", "cut-off", "newer", "nothing-measured", "other"];

/** The fold's entry a part's value is (`is:damaged` is the entry `unreadable`). */
function attentionEntry(part: SearchPart, value: string): string {
  const v = value.toLowerCase();
  return part.field === "is" && v === "damaged" ? "unreadable" : v;
}

/** The part the fold writes for its chosen entries (null: none): each entry's word, joined by OR. */
export function attentionText(entries: string[]): string | null {
  const words = entries.map((e) => ATTENTION_WORDS[e]).filter(Boolean);
  return words.length ? words.join(" OR ") : null;
}

export interface BoxReading {
  /** the part a click in this box wrote, or one typed the same way: its values are ticked */
  own: SearchPart | null;
  ticked: string[];
  /** typed "without" parts of a label box (`-tag:"old"`): shown crossed out, ⊘ old */
  crossed: { value: string; part: SearchPart }[];
  /** the other parts about this box's field, which it can't show ("+ 1 typed filter") */
  typed: number;
}

const LABEL_BOXES: BoxKind[] = ["project", "user", "tag"];
const DAY = /^\d{4}(-\d{2}(-\d{2})?)?$/;

/** Whether a part is about this box's field at all. */
function about(part: SearchPart, box: BoxKind): boolean {
  if (box === "starred" || box === "conflict") return part.field === "is" && part.values.includes(box);
  if (box === "attention")
    return (
      (part.field === "unreadable" && part.values.every((v) => UNREADABLE_WORDS.includes(v.toLowerCase()))) ||
      (part.field === "is" && part.values.every((v) => ATTENTION_IS.includes(v.toLowerCase())))
    );
  if (box === "in") return part.field === "in" || part.field === "folder";
  return part.field === box;
}

/** Whether a part means exactly what a click in this box writes (a whole label, folder or date, or
 *  the ★ / ⚠ word), leaving aside how it is joined to the rest: whole labels (`tag:"a","b"`),
 *  folders (`in:"D:\Data"`), dates (`date:2026-03`, `date:2026-03-03,2026-03-05`, or a range of
 *  them, `date:2026-03-03..2026-03-10`). */
function clickable(part: SearchPart, box: BoxKind): boolean {
  if (part.negated || part.regex) return false;
  if (box === "date" && part.op === "..") return part.values.every((v) => DAY.test(v));
  if (part.op !== ":") return false;
  if (LABEL_BOXES.includes(box)) return writtenQuoted(part);
  if (box === "in") return part.field === "in" && writtenQuoted(part);
  if (box === "date") return part.values.every((v) => DAY.test(v));
  if (box === "attention") return true; // (about() checked its words)
  return part.values.length === 1;
}

/** A part's values as its box ticks them: a range of dates is one tick, `from..to`. */
function tickedValues(part: SearchPart): string[] {
  if (part.field === "is" || part.field === "unreadable") return part.values.map((v) => attentionEntry(part, v));
  return part.op === ".." ? [`${part.values[0]}..${part.values[1]}`] : [...part.values];
}

/** What a box shows of the search: its ticks, crossed-out labels, and how many typed parts it can't
 *  show. Its own part is a part as a click writes it, joined to the rest by AND at the top level, or
 *  an OR of such parts (`in:"A" OR in:"B"`, as the Folders list writes several entries); `own` is
 *  then the whole OR, its brackets included. */
export function readBox(parse: SearchParse | null, box: BoxKind): BoxReading {
  const reading: BoxReading = { own: null, ticked: [], crossed: [], typed: 0 };
  const all = parse?.parts ?? [];
  const groupsSeen = new Set<number>();
  for (const part of all) {
    if (!about(part, box)) continue;
    if (part.group) {
      // one side of an OR: the box shows the whole OR when every side is one of its own parts
      const { start, end } = part.group;
      if (groupsSeen.has(start)) continue;
      groupsSeen.add(start);
      const sides = all.filter((p) => p.group?.start === start);
      if (!reading.own && sides.every((p) => about(p, box) && clickable(p, box))) {
        reading.own = { ...part, text: sides.map((p) => p.text).join(" OR "), start, end, values: sides.flatMap((p) => p.values), top: true };
        reading.ticked = [...new Set(sides.flatMap(tickedValues))];
      } else reading.typed += sides.filter((p) => about(p, box)).length;
    } else if (!reading.own && part.top && clickable(part, box)) {
      reading.own = part;
      reading.ticked = tickedValues(part);
    } else if (LABEL_BOXES.includes(box) && part.top && part.negated && part.op === ":" && !part.regex && writtenQuoted(part)) {
      for (const value of part.values) reading.crossed.push({ value, part });
    } else if (box === "attention" && part.top && part.negated && part.op === ":") {
      for (const value of part.values) reading.crossed.push({ value: attentionEntry(part, value), part });
    } else reading.typed++;
  }
  return reading;
}

/** The part a filter list writes for its chosen entries (null: none): one part, the entries joined
 *  by OR (plan 28 item 8). Labels: `tag:"a","b"` (any of them; several projects too, a file has
 *  one); folders: `in:"A" OR in:"B"`; dates: `datesText`. */
export function choiceText(box: "project" | "user" | "tag" | "in", values: string[]): string | null {
  if (!values.length) return null;
  if (box === "in") return values.map((v) => "in:" + quoted(v)).join(" OR ");
  return `${box}:${values.map(quoted).join(",")}`;
}

/** The text with a box's own part (or OR of parts) replaced by `written`, or `written` added at the
 *  end when the box has none; null: the box's part removed. An OR goes in brackets when the text
 *  has more than it, so it stays one part joined to the rest by AND. */
export function withChoice(text: string, own: SearchPart | null, written: string | null): string {
  if (written === null) return own ? withoutPart(text, own) : text;
  const rest = own ? (text.slice(0, own.start) + text.slice(own.end)).trim() : text.trim();
  const side = hasTopOr(written) && rest ? `(${written})` : written;
  return own ? withPartReplaced(text, own, side) : withPart(text, side);
}

// ---- dates: the date tree's entries are years, months and days ("2026", "2026-03", "2026-03-14")

/** An entry's first and last day ("2026-03": "2026-03-01" and "2026-03-31"; days compare as text). */
function firstDay(entry: string): string {
  return (entry + "-01-01").slice(0, 10);
}
function lastDay(entry: string): string {
  return entry.length === 4 ? entry + "-12-31" : entry.length === 7 ? entry + "-31" : entry;
}
/** The year of a month, the month of a day; null for a year. */
function dateParent(entry: string): string | null {
  return entry.length > 4 ? entry.slice(0, entry.length - 3) : null;
}

/** The date tree's chosen entries for the date box's ticks. A tick is an entry, or a range
 *  `from..to`, which chooses the entries inside it (the outermost ones: a month wholly inside, not
 *  also its days). `entries`: every year, month and day the tree has, in its order. */
export function datesChosen(ticked: string[], entries: string[]): string[] {
  const out: string[] = [];
  for (const t of ticked) {
    const range = t.split("..");
    if (range.length !== 2) {
      out.push(t);
      continue;
    }
    const inside = (e: string) => firstDay(e) >= firstDay(range[0]) && lastDay(e) <= lastDay(range[1]);
    for (const e of entries) {
      const parent = dateParent(e);
      if (inside(e) && !(parent && inside(parent))) out.push(e);
    }
  }
  return [...new Set(out)];
}

/** The date part for chosen entries (null: none). One entry as it is (`date:2026-03`); several as a
 *  range when they are one, that is when no day with files lies between them unchosen
 *  (`date:2026-03-03..2026-03-10`), else as any of them (`date:2026-03-10,2026-03-03`, in the
 *  list's order). `days`: every day the tree has ("YYYY-MM-DD"). */
export function datesText(chosen: string[], days: string[]): string | null {
  if (!chosen.length) return null;
  if (chosen.length === 1) return `date:${chosen[0]}`;
  const from = chosen.reduce((a, b) => (firstDay(b) < firstDay(a) ? b : a));
  const to = chosen.reduce((a, b) => (lastDay(b) > lastDay(a) ? b : a));
  const covered = (d: string) => chosen.some((e) => firstDay(e) <= d && d <= lastDay(e));
  const between = days.filter((d) => firstDay(from) <= d && d <= lastDay(to));
  if (!between.every(covered)) return `date:${chosen.join(",")}`;
  if (lastDay(from) >= lastDay(to)) return `date:${from}`; // one of them holds all the others
  return `date:${from}..${to}`;
}

/** Whether a file path is inside a folder (or is it), compared as samePath does. */
export function isInside(path: string, folder: string, windows: boolean): boolean {
  const norm = (p: string) => {
    const s = p.replace(/\\/g, "/").replace(/\/+$/, "");
    return windows ? s.toLowerCase() : s;
  };
  const p = norm(path), f = norm(folder);
  return p === f || p.startsWith(f + "/");
}

/** Whether two folder paths are the same folder as written: either slash, without a slash at the
 *  end, and on Windows in any case. */
export function samePath(a: string, b: string, windows: boolean): boolean {
  const norm = (p: string) => {
    const s = p.replace(/\\/g, "/").replace(/\/+$/, "");
    return windows ? s.toLowerCase() : s;
  };
  return norm(a) === norm(b);
}
