import { AtLine, CursorAsk, CursorRead, CursorType, ReadItem } from "./api";
import { apartDigits, differenceUnit, si } from "./units";

// How a number is written with its unit: one rule with the plots, in units.ts.
export { apartDigits, columnSi, differenceUnit, si } from "./units";

/**
 * The Explore view's cursors: what is remembered for a file (positions on the data, type, cuts)
 * and how their numbers are written.
 */

/** Remembered with the view (LBD's database, never the file). Positions are the file's numbers,
 *  as the plot draws them (plan 28a, D1). */
export interface CursorsState {
  type: CursorType;
  at: CursorAsk[]; // 0, 1 or 2 cursors
  active: 0 | 1; // the one the keys move
  cuts: boolean; // maps: the row and column through the cursors
  on: boolean; // off: a click places no cursor; the cursors are kept, hidden, for when they are on again
  every?: boolean; // curves, a vertical or horizontal cursor: read every trace at the line (absent: yes)
  at_line?: AtLine; // ... between its stored points (absent) or the nearest stored point
  together?: boolean; // two cursors: a drag or an arrow key moves both
}

export const NO_CURSORS: CursorsState = { type: "cross", at: [], active: 0, cuts: true, on: true };

/** A cursor's number on the plot: centre, size (CSS pixels), which cursors (0, 1) it stands for. */
export interface Badge {
  x: number;
  y: number;
  w: number;
  h: number;
  cursors: number[];
}

const BADGE = 15; // height, and width of one number
const NEAR = 2; // cursors this close (pixels) are one point: one badge "1 2"

/** Where the cursors' numbers go: each tries places around its cursor (at the line's end for a
 *  vertical or horizontal cursor) and takes the first inside the plot, off the other badge and
 *  off the other cursor's mark. Cursors at one point share a badge. */
export function labelPlaces(points: ([number, number] | null)[], plot: [number, number, number, number], type: CursorType): Badge[] {
  const [l, t, w, h] = plot;
  const r = BADGE / 2;
  const [a, b] = points;
  if (a && b && Math.hypot(a[0] - b[0], a[1] - b[1]) <= NEAR) {
    const [x, y] = spots(a, plot, type).find(([x, y]) => inside(x, y, 2 * BADGE, plot)) ?? [a[0], a[1]];
    return [{ x, y, w: 2 * BADGE, h: BADGE, cursors: [0, 1] }];
  }
  const out: Badge[] = [];
  points.forEach((p, i) => {
    if (!p) return;
    const free = ([x, y]: [number, number]) =>
      inside(x, y, BADGE, plot) &&
      out.every((o) => Math.hypot(o.x - x, o.y - y) >= BADGE + 2) &&
      points.every((q, k) => k === i || !q || Math.hypot(q[0] - x, q[1] - y) >= r + 7);
    const all = spots(p, plot, type);
    const [x, y] = all.find(free) ?? all.find(([x, y]) => inside(x, y, BADGE, plot)) ?? [Math.min(Math.max(p[0], l + r), l + w - r), Math.min(Math.max(p[1], t + r), t + h - r)];
    out.push({ x, y, w: BADGE, h: BADGE, cursors: [i] });
  });
  return out;
}

function inside(x: number, y: number, width: number, [l, t, w, h]: [number, number, number, number]): boolean {
  return x - width / 2 >= l && x + width / 2 <= l + w && y - BADGE / 2 >= t && y + BADGE / 2 <= t + h;
}

/** The places tried for a cursor's badge, best first. */
function spots([x, y]: [number, number], [l, t, w]: [number, number, number, number], type: CursorType): [number, number][] {
  const d = BADGE / 2 + 7, r = BADGE / 2 + 2, far = BADGE + 3;
  if (type === "vertical")
    return [[x + r, t + r], [x - r, t + r], [x + r, t + r + far], [x - r, t + r + far], [x + r, t + r + 2 * far], [x - r, t + r + 2 * far]];
  if (type === "horizontal") {
    const e = l + w - r;
    return [[e, y - r], [e, y + r], [e - far, y - r], [e - far, y + r], [e - 2 * far, y - r], [e - 2 * far, y + r]];
  }
  return [[x + d, y - d], [x - d, y - d], [x + d, y + d], [x - d, y + d], [x + 2 * d, y - d], [x - 2 * d, y + d]];
}

/** One read-out number: "Frequency = 5.12031 GHz". */
export function readText(i: ReadItem, other?: CursorRead | null): string {
  return `${i.label} = ${i.text ?? si(i.value, i.unit, digitsOf(i, other))}`;
}

export const item = (c: CursorRead | null | undefined, role: ReadItem["role"]) => c?.items.find((i) => i.role === role);

/** The digits a cursor's number is written with: as many as tell it from the other cursor's same
 *  number (F-1514), at least 7. */
export function digitsOf(i: ReadItem, other?: CursorRead | null): number {
  const o = other?.items.find((j) => j.role === i.role && j.name === i.name && j.unit === i.unit);
  return apartDigits(i.value, o?.value, i.unit);
}

/** Differences and means between two cursors, per number they share (same name and unit). */
export function between(a: CursorRead, b: CursorRead): { role: string; label: string; unit: string; deltaUnit: string; delta: number; mean: number }[] {
  const out: { role: string; label: string; unit: string; deltaUnit: string; delta: number; mean: number }[] = [];
  // a matrix's blocks (Re and Im): the value of one block is not compared with another's (F-613)
  const blockOf = (c: CursorRead) => (c as { block?: string }).block ?? null;
  for (const ia of a.items) {
    if (ia.role === "series") continue;
    const ib = b.items.find((i) => i.role === ia.role);
    if (!ib || ib.name !== ia.name || ib.unit !== ia.unit || ia.value === null || ib.value === null) continue;
    if (ia.role === "z" && (blockOf(a) !== blockOf(b) || ia.label !== ib.label)) continue;
    // zero up to rounding (−0.175 and 0.175 give 2.8e−17): shown as 0
    const tiny = 1e-12 * Math.max(Math.abs(ia.value), Math.abs(ib.value));
    const zero = (v: number) => (Math.abs(v) < tiny ? 0 : v);
    out.push({ role: ia.role, label: ia.label, unit: ia.unit, deltaUnit: differenceUnit(ia.unit), delta: zero(ib.value - ia.value), mean: zero((ia.value + ib.value) / 2) });
  }
  // two axes with the same label (a matrix's "State" and "State"): said which is which
  const twice = (label: string) => out.filter((o) => o.label === label).length > 1;
  return out.map((o) => (twice(o.label) && (o.role === "x" || o.role === "y") ? { ...o, label: `${o.label} (${o.role === "x" ? "column" : "row"})` } : o));
}

/** Where Max, Min and Peak search for cursor 1, by the cursors' shape (plan 28 item 10). `x`, `y`:
 *  the range along each direction ("view": what is in view, "between": between the two cursors);
 *  `cuts`: on a map, only along these cuts through cursor 1's cell (`at`), in view; `trace`: on
 *  curves, only cursor 1's trace. `text` says it, for the line under the buttons. */
export interface FindRange {
  x: "view" | "between";
  y: "view" | "between";
  cuts: ("row" | "column")[];
  at?: [number, number];
  trace?: number;
  text: string;
}

export function findRange(kind: string, type: CursorType, c1: CursorRead | null, c2: CursorRead | null): FindRange {
  const view: Omit<FindRange, "text"> = { x: "view", y: "view", cuts: [] };
  if (kind === "curve") {
    const on = c1 ? `, on ${c1.label ?? "cursor 1's trace"}` : ", every trace shown";
    if (c1 && c2) return { ...view, x: "between", trace: c1.trace, text: `Between the cursors${on}` };
    return { ...view, trace: c1?.trace, text: `In what is in view${on}` };
  }
  if (kind === "heatmap") {
    if (c1 && c2) {
      if (type === "vertical") return { ...view, x: "between", text: "Between the two lines, every row in view" };
      if (type === "horizontal") return { ...view, y: "between", text: "Between the two lines, every column in view" };
      return { ...view, x: "between", y: "between", text: "In the rectangle between the cursors" };
    }
    if (c1?.at && !c1.scattered) {
      const cuts: ("row" | "column")[] = type === "vertical" ? ["column"] : type === "horizontal" ? ["row"] : ["row", "column"];
      const along = type === "vertical" ? "its column" : type === "horizontal" ? "its row" : "its row and its column";
      return { ...view, cuts, at: c1.at, text: `Along cursor 1's cuts (${along}), in view` };
    }
  } else if (c1 && c2) {
    return { ...view, x: "between", y: "between", text: "In the rectangle between the cursors" };
  }
  return { ...view, text: "In what is in view" };
}

/** The mouse and keys of the Explore view, for the "?" list. */
export const HELP: [string, string][] = [
  ["Click", "cursor 1 there, on the nearest stored point (maps: the cell)"],
  ["Shift + click", "cursor 2: a range, with differences and means"],
  ["Arrow keys", "move the active cursor along the data (a scatter plot has no next point: they do nothing)"],
  ["Drag a cursor", "move it; a cursor on a trace stays on that trace"],
  ["Alt + click or drag", "a free position, not on the data"],
  ["Drag or click in a cut (maps)", "the cursor nearest the mouse moves along that cut only: above the map across, beside it up and down"],
  ["Drag elsewhere", "zoom to a box (a flat box: one axis)"],
  ["Right or middle drag", "pan"],
  ["Wheel", "zoom (Shift: horizontal only, Alt: vertical only)"],
  ["Double-click ⟲ Reset view", "show everything and follow the data again"],
  ["Right-click, Shift + F10 or the Menu key", "menu: cursors, max, min, peak, cuts, Save row / column / trace as .lbd"],
  ["← →", "move the active cursor one stored point (Shift: 10)"],
  ["↑ ↓", "curves: the next / previous trace; maps: one row"],
  ["A", "switch the active cursor (1 ↔ 2); a click on a cursor's mark makes it the active one"],
  ["Move both cursors together", "ticked in the Cursors tab: dragging either cursor or the arrow keys move both"],
  ["M  N  P", "cursor 1 to the max, min, peak (where: by the cursors, as the Cursors tab says); with Shift cursor 2"],
  ["[  ]", "the first slider one step back / on"],
  ["+  −", "zoom in / out around cursor 1"],
  ["Home or 0", "show everything (Follow the data stays as it is)"],
  ["C", "cuts on / off (maps)"],
  ["K", "cursors on / off (off: a click does nothing; also: click the chosen cursor type again)"],
  ["Esc", "cancel a box; else remove the cursors"],
  ["1 … 6", "several panels: make that panel the active one"],
  ["?", "this list (every plot type)"],
  ["Ctrl, Alt or ⌘ with a key", "the browser's key, never the plot's (Ctrl + = zooms the page, Ctrl + P prints)"],
];
