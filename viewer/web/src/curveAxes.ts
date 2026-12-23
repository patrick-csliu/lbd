// Which axes the curves of a plot run along (plans 43, 45), and what a change in the form does to
// them. The rules are lbd.plot's (render.py `_series_of_values`, `_along_of_same_unit`): the first
// value takes `series`; a further value its `series_of` entry, else `series` when it has that axis,
// else its own first other swept axis (none while the first is one curve).
//
// What the form shows is what stays: every change here gives the whole choice (`series`, and
// `series_of` where a value isn't as it would be by itself), so changing one value never changes
// another, and the curves ticked stay as long as their axis is one curve per point of a value shown.

import { drawnAxes, drawnAxesOf } from "./api";
import type { FileInfo, PlotSpec, ValueInfo } from "./api";

export type Select = Record<string, number[]>;
export interface CurveAxes {
  along: string;
  series: string | null;
}
interface Axis {
  name: string;
  unit: string;
  length: number;
  elements?: string[] | null;
}

/** `select` with the curves of one series axis chosen (null: every one), the other axes' choices kept. */
export function chooseCurves(select: Select | undefined, axis: string, chosen: number[] | null): Select | undefined {
  const rest = Object.fromEntries(Object.entries(select ?? {}).filter(([a]) => a !== axis));
  const out = chosen === null ? rest : { ...rest, [axis]: chosen };
  return Object.keys(out).length ? out : undefined;
}

/** The choices of the series axes still in use. */
export function keepChoices(select: Select | undefined, axes: Iterable<string | null>): Select | undefined {
  const used = new Set(axes);
  const out = Object.fromEntries(Object.entries(select ?? {}).filter(([a]) => used.has(a)));
  return Object.keys(out).length ? out : undefined;
}

export const NO_VALUE = "No value is ticked.";
export const NO_CURVE = "No curve is ticked.";

/** Why nothing is drawn: no value is ticked, or none of the curves (`select`); null: something is.
 *  `drawn`: the last answer, which knows each value's series axis. */
export function nothingTicked(spec: PlotSpec, drawn: PlotSpec | undefined, select: Select | undefined): string | null {
  const values = spec.values ?? drawn?.values;
  if (values && !values.length) return NO_VALUE;
  if (!values || !select || (spec.kind ?? drawn?.kind) !== "curve") return null;
  const none = values.every((name) => {
    if (!(drawn?.values ?? []).includes(name)) return false;      // new here: drawn, then known
    const series = drawn?.curves_of?.[name] ? drawn.curves_of[name].series : drawn?.series;
    return !!series && series !== "none" && select[series]?.length === 0;
  });
  return none ? NO_CURVE : null;
}

export function curveAxes(info: FileInfo, r: PlotSpec, select: Select | undefined) {
  const real = r.real_axes;
  const byName = new Map(info.values.map((v) => [v.name, v]));
  const values = r.values ?? [];
  const axesOf = (v: ValueInfo) => real?.values[v.name] ?? drawnAxesOf(v);
  const axisInfo = (name: string): Axis | undefined => real?.axes.find((a) => a.name === name) ?? drawnAxes(info).find((a) => a.name === name);
  const swept = (names: string[]) => names.filter((a) => (axisInfo(a)?.length ?? 0) > 1);
  const along = r.along ?? r.x;
  const xAxis = r.kind === "curve" && r.x && !byName.has(r.x) ? axisInfo(along ?? "") : undefined;
  /** The axis of the same unit a value without the horizontal axis is drawn along; undefined: none, or several.
   *  By unit only; an axis of named points is shared only as the same axis. */
  const sameUnit = (v: ValueInfo): string | undefined => {
    if (!xAxis || xAxis.elements || axesOf(v).includes(xAxis.name)) return undefined;
    const found = axesOf(v).filter((a) => axisInfo(a) && !axisInfo(a)!.elements && axisInfo(a)!.unit === xAxis.unit);
    const these = swept(found).length ? swept(found) : found;
    return these.length === 1 ? these[0] : undefined;
  };
  // plots whose curves aren't one per point of a stored axis chosen here: a matrix's entries, a
  // variable sweep. With several values these are one curve each, as before.
  const special = !!real || !!r.levels || values.some((n) => (byName.get(n)?.point?.shape.length ?? 0) === 2);
  const curvesOf = (name: string): CurveAxes => {
    const drawn = r.curves_of?.[name];
    if (drawn) return drawn;
    const v = byName.get(name);
    const own = v && along && !axesOf(v).includes(along) ? sameUnit(v) : undefined;
    return { along: own ?? along ?? "", series: r.series && r.series !== "none" ? r.series : null };
  };
  /** Another value's other axes (swept): what it can be one curve per. */
  const seriesChoices = (name: string): string[] => {
    const v = byName.get(name);
    return v ? swept(axesOf(v).filter((a) => a !== curvesOf(name).along)) : [];
  };
  const restOf = (name: string, horizontal: string) => {
    const v = byName.get(name);
    return v ? axesOf(v).filter((a) => a !== horizontal) : [];
  };
  const byItself = (name: string, horizontal: string, first: string | null) => {
    const rest = restOf(name, horizontal);
    return first === null ? null : rest.includes(first) ? first : (swept(rest)[0] ?? null);
  };
  /** Whether a further value shares the first one's choice (the same other axes): one field for both. */
  const shares = (name: string) => {
    const [mine, theirs] = [seriesChoices(name), seriesChoices(values[0])];
    return !mine.length || (mine.length === theirs.length && mine.every((a) => theirs.includes(a)));
  };
  /** The settings for these values with these axes: what the form shows, said whole. */
  const patchOf = (names: string[], axes: Map<string, CurveAxes>, horizontal = along): PlotSpec => {
    const first = axes.get(names[0])!;
    const own: Record<string, string> = {};
    for (const name of names.slice(1)) {
      const c = axes.get(name)!;
      if (c.series !== byItself(name, c.along, first.series)) own[name] = c.series ?? "none";
    }
    return {
      ...(horizontal !== along ? { x: horizontal } : {}),
      series: first.series ?? (swept(restOf(names[0], first.along)).length ? "none" : undefined),
      series_of: Object.keys(own).length ? own : undefined,
      select: keepChoices(select, names.map((n) => axes.get(n)!.series)),
    };
  };
  const now = () => new Map(values.map((n) => [n, curvesOf(n)]));
  const none: PlotSpec = { series: undefined, series_of: undefined, select: undefined };

  return {
    axesOf,
    axisInfo,
    along,
    xAxis,
    sameUnit,
    curvesOf,
    seriesChoices,
    shares,
    /** Whether a value can be drawn with the others along the horizontal axis. */
    fits: (v: ValueInfo) => axesOf(v).includes(along ?? "") || !!sameUnit(v),
    /** A value ticked beside the others. */
    add: (name: string): PlotSpec => {
      const names = [...values, name];
      if (special || (byName.get(name)?.point?.shape.length ?? 0) === 2) return { ...none, values: names };
      const v = byName.get(name)!;
      const own = axesOf(v).includes(along ?? "") ? along! : (sameUnit(v) ?? along!);
      const axes = now();
      axes.set(name, { along: own, series: byItself(name, own, axes.get(values[0])!.series) });
      return { values: names, ...patchOf(names, axes) };
    },
    /** A value unticked: the next one becomes the first with its own axes; the last one leaves an empty plot. */
    remove: (name: string): PlotSpec => {
      const names = values.filter((n) => n !== name);
      if (!names.length) return { values: [] };
      if (special) return { ...none, values: names };
      const axes = now();
      return { values: names, ...patchOf(names, axes, byName.has(r.x ?? "") ? along : axes.get(names[0])!.along) };
    },
    /** One curve per of one value (the first: with those that share its choice). */
    per: (name: string, series: string): PlotSpec => {
      const axes = now();
      const s = series === "none" ? null : series;
      for (const n of values) if (n === name || (name === values[0] && shares(n))) axes.set(n, { ...axes.get(n)!, series: s });
      return patchOf(values, axes);
    },
  };
}

/** The settings a value ticked in an empty plot starts with: those of before that fit it. */
export function afterEmpty(r: PlotSpec, select: Select | undefined, v: ValueInfo): PlotSpec {
  const axes = r.real_axes?.values[v.name] ?? drawnAxesOf(v);
  const x = r.x && axes.includes(r.x) ? r.x : undefined;
  const kept = r.series === "none" || (r.series && axes.includes(r.series) && r.series !== x) ? r.series : undefined;
  const series = r.kind === "curve" && x ? kept : undefined;
  return {
    values: [v.name],
    x,
    y: undefined,
    series,
    series_of: undefined,
    right: undefined,
    select: series && series !== "none" ? keepChoices(select, [series]) : undefined,
  };
}
