/**
 * How a list's column widths change (plan 32, item 9), one rule for the Library's list and the
 * Files sidebar's columns. Plain numbers in, plain numbers out: no page, no imports, so its tests
 * run in plain Node (viewer/web/tests/columnWidths.test.mjs).
 *
 * - Dragging a border (or ← → on it, or a double-click) changes only the column left of it: the
 *   columns after it keep their widths and move (`withOwnWidth`). In a list that never scrolls
 *   sideways (the Library's), the room freed or taken is at the right end; made wider than the room
 *   there is, the columns after it shrink together, in proportion, down to their smallest.
 * - With Shift, the two columns beside the border trade width (`withWidth`): the others don't move.
 * - The widths shown (`shownWidths`): each column its own width, the free room after the last one;
 *   when the list is narrower than its columns, they shrink together, in proportion, down to their
 *   smallest (the free room went first).
 */

/** The narrowest a column gets when nothing smaller is said for it. */
export const MIN_COL = 16;

/** `ws` made to fit in `room` px: each shrinks in proportion to what it has above its smallest
 *  (`mins`), none below it. Unchanged when they fit; at their smallest when even that doesn't. */
export function shrinkToFit(ws: number[], mins: number[], room: number): number[] {
  const total = ws.reduce((a, b) => a + b, 0);
  if (total <= room) return ws;
  const floor = ws.map((w, k) => Math.min(w, mins[k] ?? MIN_COL));
  const spare = ws.reduce((a, w, k) => a + (w - floor[k]), 0); // what may be taken
  const take = Math.min(spare, total - room);
  if (spare <= 0) return floor;
  return ws.map((w, k) => w - ((w - floor[k]) * take) / spare);
}

/** Column `i` made `want` px wide (no narrower than its smallest), the columns before it as they
 *  are, the columns after it too while there is room (`room`: the list's width; Infinity: a list
 *  that scrolls sideways); made wider than the room, the columns after it shrink together, in
 *  proportion, down to their smallest, and it gets no wider than that leaves. `now`: every
 *  column's width in px. */
export function withOwnWidth(now: number[], i: number, want: number, mins: number[] = [], room = Infinity): number[] {
  const before = now.slice(0, i).reduce((a, b) => a + b, 0);
  const after = now.slice(i + 1);
  const afterMins = after.map((_, k) => mins[i + 1 + k] ?? MIN_COL);
  const most = room - before - afterMins.reduce((a, b) => a + b, 0);
  const w = Math.max(mins[i] ?? MIN_COL, Math.min(want, Math.max(most, mins[i] ?? MIN_COL)));
  const rest = shrinkToFit(after, afterMins, room - before - w);
  return [...now.slice(0, i), w, ...rest];
}

/** Column `i` made `want` px wide by moving the border it shares with its neighbour: the next
 * column, or for the last column the one before. The two together keep their width, so the
 * list's other columns don't move; neither gets narrower than its smallest (`mins`: each
 * column's, so the first letter of its title still shows). `now`: every column's width in px.
 * Gives the new widths (the same array when there is no neighbour). */
export function withWidth(now: number[], i: number, want: number, mins: number[] = []): number[] {
  const j = i < now.length - 1 ? i + 1 : i - 1;
  if (j < 0) return now;
  const pair = now[i] + now[j];
  const w = Math.max(mins[i] ?? MIN_COL, Math.min(pair - (mins[j] ?? MIN_COL), want));
  return now.map((x, k) => (k === i ? w : k === j ? pair - w : x));
}

/** The widths shown in a list `room` px wide: each column its saved width (`saved[k]`; undefined:
 *  not set), a column without one (one added since) its own width (`own[k]`) or, when there is
 *  more free room, an equal part of it; then, when they don't fit, all shrink together in
 *  proportion, down to their smallest. What is left of `room` is the free room after the last. */
export function shownWidths(saved: (number | undefined)[], own: number[], mins: number[], room: number): number[] {
  const set = saved.reduce<number>((a, w) => a + (w ?? 0), 0);
  const unset = saved.filter((w) => w === undefined).length;
  const share = unset ? Math.max(0, room - set) / unset : 0;
  const ws = saved.map((w, k) => w ?? Math.max(own[k], share));
  return shrinkToFit(ws, mins, room);
}

/** Column `i`'s border moved so the column is `want` px wide: with its neighbour (Shift: the two
 *  trade width; the last column has none, so it changes alone), or this column only. */
export function borderMoved(now: number[], i: number, want: number, withNeighbour: boolean, mins: number[] = [], room = Infinity): number[] {
  return withNeighbour && i < now.length - 1 ? withWidth(now, i, want, mins) : withOwnWidth(now, i, want, mins, room);
}
