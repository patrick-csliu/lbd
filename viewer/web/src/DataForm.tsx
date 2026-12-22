// What is plotted (plan 20.2 point 8, 20.5d): one form for Explore and the Figure page, so the same
// choice gives the same plot settings on both. The two pages don't follow each other: each has its
// own settings, only the form and its rules are shared. The layout around it is the page's.
//
// Rules in one place: which values may join the plot (a value on other axes, or of a third unit on
// curves, replaces it instead), which axes can be horizontal (an axis, or for curves and scatter a
// real value with the same axes), one curve per, the complex mode, sliders. A choice left
// automatic leaves its key out (B4: the server's starting rules decide).
//
// Page differences: Explore drags values onto panels and opens a menu on them (`valueProps`), lists
// the traces shown (`afterSlices`, a view setting) and keeps its log scales as view settings; the
// Figure page chooses which values go on the right-hand axis, lists the curves of a series (a
// matrix's entries too) as the plot setting `select`, and its log scales are plot settings (`scales`).

import { useState } from "react";
import type { HTMLAttributes, ReactNode } from "react";

import { drawnAxes, drawnAxesOf, vectorElement } from "./api";
import AxisSelect from "./AxisSelect";
import type { FileInfo, PlotSpec, ValueInfo } from "./api";
import { SliceControl } from "./FileView";
import { useComplexModes } from "./places";
import { kindOf, useKindOf } from "./plotKinds";
import type { KindControlsProps } from "./plotKinds";
import { scaleOf, scalePatch } from "./plotOwn";
import { PlotKindSelect } from "./PlotKindSelect";
import { ValueGroups } from "./ui/ValueGroups";
import { useRefused } from "./useRefused";

interface Props {
  page: "explore" | "figure";
  info: FileInfo;
  kind: string;
  /** The plot settings with the defaults filled in (the server's answer). */
  spec: PlotSpec;
  update: (patch: PlotSpec) => void;
  /** More for the plot type's own controls (Explore: its view settings, the 3D angle). */
  kindProps?: Partial<KindControlsProps>;
  /** Explore: drag a value onto a panel, right-click it. */
  valueProps?: (v: ValueInfo, why: string) => HTMLAttributes<HTMLLabelElement>;
  /** Explore: a value this plot type can't draw, as curves in a panel of its own. */
  asCurves?: (name: string) => void;
  /** Shown after the plot type's controls (Explore: "Counting…"). */
  afterControls?: ReactNode;
  /** Shown after the sliders (Explore: the curves or map rows shown). */
  afterSlices?: ReactNode;
  /** The Figure page: log scales and the right-hand axis are plot settings. */
  scales?: boolean;
}

type Side = "left" | "right";

/** Bars in one chart, as lbd.plot's bars.MOST (plan 23, F-207); BarsControls holds the same. */
const BARS_MOST = 2000;

/** `select` with the curves of one series axis chosen (null: every one), the other axes' choices kept. */
export function chooseCurves(select: Record<string, number[]> | undefined, axis: string, chosen: number[] | null): Record<string, number[]> | undefined {
  const rest = Object.fromEntries(Object.entries(select ?? {}).filter(([a]) => a !== axis));
  const out = chosen === null ? rest : { ...rest, [axis]: chosen };
  return Object.keys(out).length ? out : undefined;
}

export function DataForm({ page, info, kind, spec: r, update, kindProps, valueProps, asCurves, afterControls, afterSlices, scales }: Props) {
  const row = useKindOf(kind);
  const complexModes = useComplexModes(kind, page); // LBD's own and any registered later (value forms; a plugin's: Explore only)
  const Controls = row.controls;
  const [curvesOpen, setCurvesOpen] = useState<boolean | undefined>(undefined); // the Figure page's curves list unfolded
  const refusedBy = useRefused(info, kind); // values this plot type can't draw, and why (F-016)
  const values = r.values ?? [];
  const element = vectorElement(info, values[0]); // a vector's element in a scatter plot: bloch.y (19.16)
  const byName = new Map(info.values.map((v) => [v.name, v]));
  const first = byName.get(values[0]) ?? element?.value;
  // a variable sweep's curves: the axes and values as drawn, on their real axes (16.41)
  const real = r.real_axes;
  const axesOf = (v: ValueInfo) => real?.values[v.name] ?? drawnAxesOf(v);
  const label = (name: string) => {
    if (matrix && name === entries) {
      const dims = matrix.point?.labels.filter(Boolean).join(" × ") || "row × column";
      return `${matrix.label || matrix.name}: ${dims}`;
    }
    const a =real?.axes.find((x) => x.name === name) ?? drawnAxes(info).find((x) => x.name === name) ?? byName.get(name);
    return a ? (a.label || a.name).replace(/ \(point number\)$/, r.levels || real ? "" : " (point number)") : name;
  };
  const plottable = info.values.filter((v) => v.shape.length > 0);
  const numbers = info.values.filter((v) => v.shape.length === 0 && !v.group);   // (a plugin's results: in its tab)
  const anyComplex = values.some((n) => byName.get(n)?.complex);
  // a value's unit as plotted (complex values: as the complex mode makes it)
  const unitOf = (v: ValueInfo) => (v.complex ? `${r.complex ?? "abs"} of ${v.unit}` : v.unit);
  const units = new Set(values.map((n) => byName.get(n)).filter((v): v is ValueInfo => !!v).map(unitOf));
  const inStep = (a: string) => !!real?.axes.find((x) => x.name === a)?.in_step;
  // curves of a matrix data point draw its entries together, one axis `<value>[1·2]` (lbd.plot's
  // matrix_entries): offered so, never its row and column one by one, which the figure refuses (F-1413)
  const matrix = kind === "curve" && !real && first?.point?.shape.length === 2 ? first : undefined;
  const entries = matrix ? `${matrix.name}[1·2]` : null;
  const firstAxes = first
    ? r.levels?.slice(-2) ??
      (matrix && entries ? [...axesOf(matrix).filter((a) => !(matrix.point?.dims ?? []).some((d) => d.name === a)), entries] : axesOf(first))
    : [];
  // x: an axis of the plotted value, or (curves, scatter) a real value with the same axes
  const xChoices = first
    ? [
        ...(real?.coordinates ?? []).map((c) => ({ name: c, text: label(c) })),
        ...[...firstAxes.filter((a) => !inStep(a)), ...firstAxes.filter(inStep)].map((a) => ({ name: a, text: label(a) })),
        ...(kind === "curve" || kind === "scatter"
          ? info.values
              .filter((v) => !values.includes(v.name) && !v.complex && v.shape.length > 0 && axesOf(v).join() === firstAxes.join())
              .map((v) => ({ name: v.name, text: `${v.label || v.name} (value)` }))
          : []),
      ]
    : [];
  const along = (r as PlotSpec & { along?: string }).along ?? r.x;
  const others = firstAxes.filter((a) => a !== along);
  // an axis with one point is a fixed parameter: one curve per point of it would be one curve
  const lengthOf = (axis: string) => matrix && axis === entries ? (matrix.point?.shape ?? []).reduce((a, b) => a * b, 1) : (real?.axes.find((a) => a.name === axis) ?? drawnAxes(info).find((a) => a.name === axis))?.length ?? 0;
  const seriesChoices = others.filter((a) => lengthOf(a) > 1);
  // Values along another axis of the same unit (plan 43, lbd.plot's _along_of_same_unit): a value
  // without the horizontal axis joins along its one numbered axis of that unit (swept ones first).
  // By unit only; an axis of named points is shared only as the same axis.
  const axisInfo = (name: string): { name: string; unit: string; length: number; elements?: string[] | null } | undefined =>
    real?.axes.find((a) => a.name === name) ?? drawnAxes(info).find((a) => a.name === name);
  const xAxis = kind === "curve" && r.x && !byName.has(r.x) ? axisInfo(along ?? "") : undefined;
  const sameUnit = (v: ValueInfo): string | undefined => {
    if (!xAxis || xAxis.elements || axesOf(v).includes(xAxis.name)) return undefined;
    const found = axesOf(v).map(axisInfo).filter((a): a is NonNullable<typeof a> => !!a && !a.elements && a.unit === xAxis.unit);
    const swept = found.filter((a) => a.length > 1);
    const these = swept.length ? swept : found;
    return these.length === 1 ? these[0].name : undefined;
  };
  // each plotted value's horizontal and series axis as drawn (the server's answer), else worked out as it does
  const curvesOf = (name: string): { along: string; series: string | null } => {
    const drawn = r.curves_of?.[name];
    if (drawn) return drawn;
    const v = byName.get(name);
    const own = v && along && !axesOf(v).includes(along) ? sameUnit(v) : undefined;
    return { along: own ?? along ?? "", series: r.series && r.series !== "none" ? r.series : null };
  };
  // the curves' series axes as drawn: one curve per position of each (one list of curves shown per axis)
  const seriesAxes = kind === "curve"
    ? [...new Set(values.map((n) => curvesOf(n).series).filter((a): a is string => !!a && (values.length > 1 || a === r.series)))]
    : [];
  const series = seriesAxes[0];
  // a further value's own choices of one curve per (its other axes than its horizontal one, swept)
  const ownSeriesChoices = (name: string): string[] => {
    const v = byName.get(name);
    return v ? axesOf(v).filter((a) => a !== curvesOf(name).along && lengthOf(a) > 1) : [];
  };
  const logScales = row.scales ?? ["x", "y"];

  // the right-hand axis (20.1, Figure): chosen per value, or by unit (the first value's unit on the left)
  const twoSides = page === "figure" && kind === "curve" && values.length >= 2;
  const autoSide = (v: ValueInfo): Side => (first && unitOf(v) !== unitOf(first) ? "right" : "left");
  const sideOf = (v: ValueInfo): Side => (r.right ? (r.right.includes(v.name) ? "right" : "left") : autoSide(v));
  // `right` for these values (F-001): only plotted names; none, or every value, on the right is
  // the same as by unit (no key), so a click never builds a split the figure refuses.
  const normalRight = (names: string[], right: string[] | undefined): string[] | undefined => {
    if (!right) return undefined;
    const kept = right.filter((n) => names.includes(n));
    return kept.length === 0 || kept.length === names.length ? undefined : kept;
  };
  // Each side shows one unit: a value's unit goes with it, a second unit to the other side; at
  // least one value stays on the left.
  const setSide = (name: string, side: Side | "auto") => {
    if (side === "auto") return update({ right: undefined });
    const now = values.map((n) => byName.get(n)).filter((v): v is ValueInfo => !!v);
    const chosen = byName.get(name);
    if (!chosen) return;
    const twoUnits = new Set(now.map(unitOf)).size > 1;
    let right = now.filter((v) =>
      v.name === name ? side === "right" : twoUnits ? (unitOf(v) === unitOf(chosen)) === (side === "right") : sideOf(v) === "right",
    );
    if (right.length === now.length) right = [chosen];
    update({ right: normalRight(values, right.map((v) => v.name)) });
  };

  // the values that fit in one bar chart (the groups: the first value's shortest swept axis)
  const barsValues = (names: string[]) => {
    const swept = first ? axesOf(first).map(lengthOf).filter((n) => n > 1) : [];
    const groups = swept.length ? Math.min(...swept) : 1;
    return names.slice(0, Math.max(1, Math.floor(BARS_MOST / groups)));
  };
  const chooseKind = (k: string, fit: string[] | null) => {
    // the plotted value stays when the type can show it, else the first one it can
    const value = fit?.length && first && !fit.includes(first.name) ? byName.get(fit[0]) : undefined;
    update({
      kind: k,
      x: undefined,
      y: undefined,
      series: undefined,
      color: undefined,
      all: undefined,
      // each plot type's own choices stay (`lbd.<kind>`): each type reads its own and leaves the others alone, so a type's
      // choices come back with the type (F-1412)
      right: undefined,
      select: undefined,
      // slider positions belong to the old type's axes (the docs: they start from the new type's
      // defaults); kept, one could name an axis the new type doesn't have (F-027) or the axis it
      // draws across (F-028)
      index: undefined,
      ...(r.complex === "iq" || r.complex === "re_im" ? { complex: undefined } : {}),
      ...(value ? { values: [value.name] } : {}),
      // Bars group the values by the same axes: values on other axes go (D1 seed 39 was refused
      // with "'S21' has no axis 'power', so it can't share the groups with 'Q'"), and no more than
      // fit in BARS_MOST bars along the groups Bars start with, the shortest axis (seed 14: 4 values
      // of 2,000 points made 8,000 bars, refused)
      ...(!value && k === "bars" && first && values.length > 1
        ? { values: barsValues(values.filter((n) => { const v = byName.get(n); return !!v && axesOf(v).join() === axesOf(first).join(); })) }
        : {}),
      ...kindOf(k).starting?.(info, value ?? first),
    });
  };

  const pick = (v: ValueInfo, on: boolean, fits: boolean, third: boolean) => {
    if (kind === "heatmap") update({ values: [v.name], x: undefined, y: undefined });
    else if (kind === "curve" && !on && (!fits || third)) update({ values: [v.name], x: undefined, y: undefined, series: undefined, right: undefined, select: undefined });
    else if (kind === "histogram" && !fits) update({ values: [v.name], color: undefined, all: undefined, index: undefined });
    else if (kind === "scatter" && !fits) update({ values: [v.name], x: undefined, color: undefined, all: undefined, index: undefined, complex: undefined, ...kindOf(kind).starting?.(info, v) });
    else if (on && values.length > 1) {
      const left = values.filter((n) => n !== v.name);
      const ownLeft = Object.fromEntries(Object.entries(r.series_of ?? {}).filter(([n]) => left.includes(n) && n !== left[0]));
      update({ values: left, right: normalRight(left, r.right), series_of: Object.keys(ownLeft).length ? ownLeft : undefined,
               ...(left.length === 1 ? { select: undefined } : {}) });
    } else if (!on) {
      // a value joins the side its unit is on (by unit when no side was chosen)
      const added = [...values, v.name];
      const withUnit = (r.right ?? []).some((n) => byName.get(n) && unitOf(byName.get(n)!) === unitOf(v));
      update({ values: added, right: normalRight(added, r.right && withUnit ? [...r.right, v.name] : r.right), select: undefined });
    }
  };

  return (
    <>
      <label className="field">
        <span>Plot</span>
        <PlotKindSelect path={info.path} value={kind} first={first?.name} offered={info.values.map((v) => v.name).join("|")} page={page} onChoose={chooseKind} />
      </label>

      {!row.ownData && (
        <fieldset className="field">
          <legend>{kind === "heatmap" ? "Value" : "Values"}</legend>
          <ValueGroups values={plottable} on={(n) => values.includes(n)} render={(v) => {
            const on = values.includes(v.name) || element?.value.name === v.name;
            // a histogram overlays values of one unit
            const fits =
              !first ||
              v.name === first.name ||
              (kind === "curve" && (axesOf(v).includes(along ?? "") || !!sameUnit(v))) ||
              (kind === "histogram" && unitOf(v) === unitOf(first)) ||
              (kind === "scatter" && r.complex !== "iq" && v.axes.join() === first.axes.join());
            // a plot shows two units (left and right axis); a third replaces it
            const third = kind === "curve" && !on && units.size >= 2 && !units.has(unitOf(v));
            const why = kind === "curve" && third ? "third" : kind === "curve" && !fits && !on ? "other-axes" : "";
            // said before a click replaces the plot (plan 43: it was replaced without a word)
            const replaces = kind === "curve" && !on && first && (!fits || third)
              ? third
                ? `Replaces the plot: a plot shows two units, and ${v.label || v.name} is in a third (${unitOf(v) || "no unit"})`
                : xAxis && !xAxis.elements
                  ? `Replaces the plot: it has no axis ${label(xAxis.name)} and not exactly one other axis in ${xAxis.unit || "no unit"} to be drawn along`
                  : `Replaces the plot: it has no axis ${label(along ?? "")}, the horizontal axis`
              : undefined;
            // a value used as the horizontal axis takes only values on its own axes (F-020)
            const xValue = r.x ? byName.get(r.x) : undefined;
            // ... and the value used as x isn't drawn as well (F-020: it was offered, and refused)
            const offX = !xValue || on
              ? undefined
              : v.name === xValue.name
                ? "it is the horizontal axis: choose an axis as horizontal to draw it"
                : axesOf(v).join() !== axesOf(xValue).join()
                  ? `it isn't on the axes of ${xValue.label || xValue.name}, the horizontal axis: choose an axis as horizontal first`
                  : undefined;
            const cant = on ? undefined : refusedBy[v.name] ? `Not in this plot type: ${refusedBy[v.name]}` : offX ? `Not with this horizontal axis: ${offX}` : undefined;
            return (
              <div key={v.name} className="value-row">
                <label className={"check" + (cant ? " cant" : "")} {...(replaces ? { title: replaces } : {})} {...valueProps?.(v, why)} {...(cant ? { title: cant } : {})}>
                  <input type={kind === "heatmap" ? "radio" : "checkbox"} name={`${page}-values`} checked={on} disabled={!!cant} onChange={() => pick(v, on, fits, third)} />
                  {v.label || v.name}
                  {v.unit && <span className="muted small"> ({v.unit})</span>}
                </label>
                {cant && refusedBy[v.name] && asCurves && v.shape.length > 0 && (
                  <button className="link small" title={`${cant}. Shown as curves in a panel of its own`} onClick={() => asCurves(v.name)}>
                    as curves
                  </button>
                )}
                {twoSides && on && (
                  <select
                    className="side"
                    aria-label={`Axis of ${v.label || v.name}`}
                    value={r.right ? sideOf(v) : "auto"}
                    title="The vertical axis this value is drawn on (by unit: the first value's unit left, another unit right)"
                    onChange={(e) => setSide(v.name, e.target.value as Side | "auto")}
                  >
                    <option value="auto">{`${autoSide(v)} (by unit)`}</option>
                    <option value="left">left</option>
                    <option value="right">right</option>
                  </select>
                )}
              </div>
            );
          }} />
          {page === "figure" && numbers.length > 0 && (
            <div className="value-group" aria-label="Single numbers">
              <span className="muted small">Numbers:</span>
              {numbers.map((v) => (
                <span key={v.name} className="value-number">
                  {v.label || v.name} = {v.text ?? "?"}
                </span>
              ))}
            </div>
          )}
        </fieldset>
      )}

      {/* the axes as one block: the same drop-downs in the same place for curves and maps */}
      {!row.ownData && !row.noAxes && r.complex !== "iq" && !element && (
        <div className={"field axes-field" + (kind === "heatmap" ? " two" : "")} role="group" aria-label="Axes">
          <span>Axes</span>
          <div className="axes-grid">
            <span className="axes-name">Horizontal</span>
            <select aria-label="Horizontal axis" value={r.x ?? ""} onChange={(e) => update({ x: e.target.value, y: undefined, series: undefined, select: undefined })}>
              {xChoices.map((c) => (
                <option key={c.name} value={c.name}>
                  {c.text}
                </option>
              ))}
            </select>
            {kind === "heatmap" && (
              <>
                <button className="axes-swap" title="Swap the horizontal and vertical axes" aria-label="Swap the axes" onClick={() => update({ x: r.y, y: r.x })}>
                  ⇅
                </button>
                <span className="axes-name">Vertical</span>
                <select aria-label="Vertical axis" value={r.y ?? ""} onChange={(e) => update({ y: e.target.value })}>
                  {others.map((a) => (
                    <option key={a} value={a}>
                      {label(a)}
                    </option>
                  ))}
                </select>
              </>
            )}
          </div>
        </div>
      )}

      {Controls && <Controls info={info} spec={r} resolved={r} update={update} page={page} {...kindProps} />}
      {afterControls}

      {kind === "curve" && seriesChoices.length > 0 && (
        <label className="field">
          <span>One curve per{values.length > 1 && first ? <span className="muted small"> ({first.label || first.name})</span> : null}</span>
          <select aria-label="One curve per" value={r.series ?? "none"} onChange={(e) => update({ series: e.target.value, select: undefined })}>
            <option value="none">(one curve)</option>
            {seriesChoices.map((a) => (
              <option key={a} value={a}>
                {label(a)}
              </option>
            ))}
          </select>
        </label>
      )}
      {/* several values (plan 43): a further value whose other axes aren't the first's chooses its own */}
      {kind === "curve" &&
        values.slice(1).map((name) => {
          const v = byName.get(name);
          const own = ownSeriesChoices(name);
          if (!v || !own.length || (own.every((a) => seriesChoices.includes(a)) && seriesChoices.every((a) => own.includes(a)))) return null;
          const now = curvesOf(name).series ?? "none";
          return (
            <label key={name} className="field">
              <span>One curve per <span className="muted small">({v.label || v.name})</span></span>
              <select
                aria-label={`One curve per, ${v.label || v.name}`}
                value={now}
                onChange={(e) => update({ series_of: { ...(r.series_of ?? {}), [name]: e.target.value }, select: undefined })}
              >
                <option value="none">(one curve)</option>
                {own.map((a) => (
                  <option key={a} value={a}>
                    {label(a)}
                  </option>
                ))}
              </select>
            </label>
          );
        })}

      {(anyComplex || r.complex === "iq") && !row.ownData && (
        <label className="field">
          <span>Complex values</span>
          <select aria-label="Complex values" value={r.complex ?? "abs"} onChange={(e) => update({ complex: e.target.value })}>
            {complexModes.filter(([v]) => v !== "iq" || kind === "scatter").map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
        </label>
      )}

      {(r.slices ?? []).map((s) =>
        s.length === 1 ? (
          // a parameter that wasn't swept: nothing to choose
          <div key={s.axis} className="field">
            <span>
              {s.label} = {s.value ?? "?"} {s.unit} <span className="muted small">(fixed)</span>
            </span>
          </div>
        ) : (
          <SliceControl key={s.axis} path={info.path} version={info.version} slice={s} onIndex={(i) => update({ index: { ...(r.index ?? {}), [s.axis]: i } })} />
        ),
      )}
      {page === "figure" &&
        seriesAxes.map((axis) => (
          // which curves of the series are drawn (a matrix's entries: I·I, I·Q …), as Explore's
          // "Curves shown"; stored as the plot setting `select`, so Save view keeps it; one list per
          // series axis of the values (plan 43)
          <AxisSelect
            key={axis}
            path={info.path}
            version={info.version}
            axis={axis}
            title={`Curves shown (${label(axis)})`}
            chosen={r.select?.[axis] ?? null}
            onChange={(chosen) => update({ select: chooseCurves(r.select, axis, chosen) })}
            open={axis === series ? curvesOpen : undefined}
            onOpen={axis === series ? setCurvesOpen : undefined}
          />
        ))}
      {afterSlices}

      {scales && (logScales.length > 0 || twoSides) && (
        <div className="field inline" role="group" aria-label="Log scales">
          {logScales.includes("x") && (
            <label className="check">
              <input type="checkbox" checked={scaleOf(r, "x") === "log"} onChange={(e) => update(scalePatch("x", e.target.checked))} />
              Log x
            </label>
          )}
          {logScales.includes("y") && (
            <label className="check">
              <input type="checkbox" checked={scaleOf(r, "y") === "log"} onChange={(e) => update(scalePatch("y", e.target.checked))} />
              Log y
            </label>
          )}
          {twoSides && values.some((n) => byName.get(n) && sideOf(byName.get(n)!) === "right") && (
            <label className="check">
              <input type="checkbox" checked={scaleOf(r, "right") === "log"} onChange={(e) => update(scalePatch("right", e.target.checked))} />
              Log right
            </label>
          )}
        </div>
      )}
    </>
  );
}
