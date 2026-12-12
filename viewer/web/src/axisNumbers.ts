/**
 * Numbers on a plot's axes as the axes write them: the place under the mouse, and the right-hand
 * axis, which follows the left one. Positions are the file's numbers; an axis shows them × factor
 * with its unit (the unit prefix, plan 28a D1).
 *
 * This file imports only units.ts, so its tests run in plain Node (viewer/web/tests/axisNumbers.test.mjs).
 */
import { columnSi } from "./units.ts";

type Lim = [number, number];

/** How an axis writes the file's numbers: × factor, in this unit (its prefix included). */
export interface AxisUnit {
  factor: number;
  unit: string;
}

/** A right-hand axis (explore.py `right_axis`): its numbers are (left − offset) / scale. */
export interface RightAxis extends AxisUnit {
  scale: number;
  offset: number;
  label: string; // as drawn, with its unit
}

// A picture's answer (explore.py `render`) says which plots have one
declare module "./api" {
  interface ExploreFrameMeta {
    right?: RightAxis | null;
  }
}

export const toRight = (a: RightAxis, left: number): number => (left - a.offset) / a.scale;
export const toLeft = (a: RightAxis, right: number): number => right * a.scale + a.offset;
export const rightLimits = (a: RightAxis, lim: Lim): Lim => [toRight(a, lim[0]), toRight(a, lim[1])];

/** The left axis' range that makes the right-hand axis show `to` (it showed `from` at `left`). A
 *  limit that wasn't changed keeps its left number exactly. */
export const leftLimits = (a: RightAxis, to: Lim, from: Lim, left: Lim): Lim => [
  to[0] === from[0] ? left[0] : toLeft(a, to[0]),
  to[1] === from[1] ? left[1] : toLeft(a, to[1]),
];

/** The number at `v` on an axis showing `lim` over `px` pixels, as the axis writes it: "5.02524 GHz".
 *  Rounded to what one pixel can tell apart (a log axis: 4 digits). */
export function onAxis(v: number, lim: Lim, px: number, axis: AxisUnit = { factor: 1, unit: "" }, log = false): string {
  if (!Number.isFinite(v)) return "—";
  const shown = v * axis.factor, ends = lim.map((l) => l * axis.factor);
  const perPixel = Math.abs(ends[1] - ends[0]) / Math.max(px, 1);
  const decimals = Math.min(100, Math.max(0, Math.ceil(-Math.log10(perPixel || 1))));
  const n = log ? Number(shown.toPrecision(4)) : Number(shown.toFixed(decimals));
  // no unit given: the axis' prefix is the only one (never another, such as GHz of an axis in Hz)
  const text = columnSi([n, ...ends], "", 12).show(n);
  return axis.unit ? `${text} ${axis.unit}` : text;
}
