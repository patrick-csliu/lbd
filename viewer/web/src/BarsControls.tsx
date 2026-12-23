import { drawnAxes, drawnAxesOf } from "./api";
import { ValueGroups } from "./ui/ValueGroups";
import { axisChoices, ComplexSelect } from "./KindFields";
import type { ValueInfo } from "./api";
import type { KindControlsProps, PlotKind } from "./plotKinds";
import { ownChoices, ownPatch } from "./plotOwn";
import { useRefused } from "./useRefused";

/** Bars' controls: which values, the groups and the bars in a group, a slider or All for every
 * other axis, and with All what a bar shows of its numbers (16.48). */

/** With All of an axis one bar stands for many numbers: what it shows of them (as `bars.STATS`). */
/** Bars in one chart, as lbd.plot's bars.MOST (plan 23, F-207); the server refuses more. */
const BARS_MOST = 2000;

const STATS: [string, string][] = [
  ["mean", "Mean"],
  ["median", "Median"],
  ["max", "Max"],
  ["min", "Min"],
  ["sum", "Sum"],
];

function BarsControls({ info, resolved: r, update, page }: KindControlsProps) {
  // statistics over All are Explore only (20.18): figures draw the stored numbers
  const statistics = page !== "figure";
  const values = r.values ?? [];
  const singles = values.length > 0 && info.values.find((v) => v.name === values[0])?.shape.length === 0;
  const axes = axisChoices(info, r, [r.x, r.series]);
  const anyComplex = values.some((n) => info.values.find((v) => v.name === n)?.complex);
  // a value joins the bars when it can stand beside them: on the same groups, or a single number too
  const joins = (v: ValueInfo) => (v.shape.length === 0 ? singles : !singles && !!r.x && drawnAxesOf(v).includes(r.x));
  const refused = useRefused(info, "bars"); // values bars can't draw, and why (F-016)
  // a chart shows two units (left and right axis): a value of a third replaces it, as on curves
  const units = new Set(values.map((n) => info.values.find((v) => v.name === n)?.unit ?? ""));
  const third = (v: ValueInfo) => units.size >= 2 && !units.has(v.unit ?? "");
  const toggle = (v: ValueInfo, on: boolean) => {
    if (on && (!joins(v) || third(v))) update({ values: [v.name], x: undefined, series: undefined, all: undefined, index: {} });
    else if (on) update({ values: [...values, v.name], series: undefined });
    else update({ values: values.filter((n) => n !== v.name) }); // the last one too: an empty plot (plan 45)
  };
  // every axis not drawn: a slider, or All (its points all go into each bar)
  const all = r.all ?? [];
  const notDrawn = [...(r.slices ?? []).map((s) => s.axis), ...all];
  const others = drawnAxes(info).filter((a) => notDrawn.includes(a.name));
  const without = (a: string | undefined) => (all.includes(a ?? "") ? { all: all.filter((x) => x !== a) } : {});
  const setGroups = (a: string) => update(a === r.series ? { x: a, series: r.x } : { x: a, series: undefined, ...without(a) });
  const setAll = (a: string, on: boolean) => update({ all: on ? [...all, a] : all.filter((x) => x !== a) });
  const stat = String(ownChoices(r, "bars").stat ?? "mean");
  // one bar per group, per value and per series point: a value that would go over BARS_MOST isn't
  // offered (D1 seed 28 was refused: "Bars show at most 2,000 bars; this has 4,000")
  const lengthOf = (a: string | undefined) => drawnAxes(info).find((x) => x.name === a)?.length ?? 1;
  const barsWith = (extra: number) => lengthOf(r.x) * (values.length + extra) * (r.series ? lengthOf(r.series) : 1);
  const tooMany = (v: ValueInfo) =>
    joins(v) && !third(v) && barsWith(1) > BARS_MOST
      ? `Bars show at most ${BARS_MOST.toLocaleString("en")} bars; with it there would be ${barsWith(1).toLocaleString("en")}. Use Curves, or choose a shorter axis for the groups.`
      : undefined;
  return (
    <>
      <fieldset className="field">
        <legend>Values</legend>
        <ValueGroups values={info.values.filter((v) => !v.group || v.shape.length > 0)} on={(n) => values.includes(n)} render={(v) => {
          const on = values.includes(v.name);
          const cant = on ? undefined : refused[v.name] ?? tooMany(v);
          const instead = !on && values.length > 0 && (!joins(v) || third(v)) ? (third(v) ? "A third unit: shown instead of what is shown now" : "On other axes: shown instead of what is shown now") : undefined;
          return (
          <label key={v.name} className={"check" + (cant ? " cant" : "")} title={cant ? `Not in this plot type: ${cant}` : instead}>
            <input type="checkbox" checked={on} disabled={!!cant} onChange={(e) => toggle(v, e.target.checked)} />
            {v.label || v.name}
            {v.unit && <span className="muted small"> ({v.unit})</span>}
          </label>
          );
        }} />
      </fieldset>
      {!singles && values.length > 0 && (
        <label className="field">
          <span>Groups</span>
          <select aria-label="Groups" value={r.x ?? ""} onChange={(e) => setGroups(e.target.value)}>
            {axes.map((a) => (
              <option key={a.name} value={a.name}>
                {a.text}
              </option>
            ))}
          </select>
        </label>
      )}
      {!singles && values.length === 1 && axes.length > 1 && (
        <label className="field">
          <span>Bars in a group</span>
          <select aria-label="Bars in a group" value={r.series ?? "none"} onChange={(e) => update({ series: e.target.value, ...without(e.target.value) })}>
            <option value="none">(one bar)</option>
            {axes
              .filter((a) => a.name !== r.x)
              .map((a) => (
                <option key={a.name} value={a.name}>
                  {a.text}
                </option>
              ))}
          </select>
        </label>
      )}
      {values.length > 0 && others.length > 0 && (
        <div className="field" role="group" aria-label="Axes not drawn">
          {others.map((a) => (
            <label key={a.name} className="check" title="All: its points all go into each bar. Otherwise a slider shows one step at a time.">
              <input type="checkbox" checked={all.includes(a.name)} onChange={(e) => setAll(a.name, e.target.checked)} />
              All of {a.label || a.name}
            </label>
          ))}
        </div>
      )}
      {statistics && values.length > 0 && all.length > 0 && (
        <label className="field" title="Each bar stands for many numbers: what it shows of them. Empty points are left out.">
          <span>Bar shows</span>
          <select aria-label="Bar shows" value={stat} onChange={(e) => update(ownPatch("bars", { stat: e.target.value }))}>
            {STATS.map(([v, text]) => (
              <option key={v} value={v}>
                {text}
              </option>
            ))}
          </select>
        </label>
      )}
      {anyComplex && <ComplexSelect r={r} update={update} />}
    </>
  );
}

/** Grouped or stacked, the numbers on the bars (Display, 16.47); with All, error bars (16.48). */
function BarsDisplay({ resolved: r, update, page }: KindControlsProps) {
  const options = ownChoices(r, "bars") as { layout?: string; numbers?: boolean; errors?: boolean | "sd" | "sd_n" };
  const set = (patch: { layout?: string; numbers?: boolean; errors?: boolean | "sd" | "sd_n" }) => update(ownPatch("bars", patch));
  const errors = options.errors === true ? "sd_n" : options.errors || "off"; // true: saved by LBD 2.0, which drew N
  return (
    <>
      <label className="field">
        <span>Bars</span>
        <select aria-label="Bars" value={options.layout ?? "grouped"} onChange={(e) => set({ layout: e.target.value })}>
          <option value="grouped">Grouped</option>
          <option value="stacked">Stacked</option>
        </select>
      </label>
      <div className="field">
        <label className="check" title="Each bar's number at its end; left out when bars are narrower than the number">
          <input type="checkbox" checked={!!options.numbers} onChange={(e) => set({ numbers: e.target.checked })} />
          Values on the bars
        </label>
      </div>
      {page !== "figure" && (r.all ?? []).length > 0 && (
        <label
          className="field"
          title="One standard deviation of each bar's numbers, up and down from its end. N − 1: the sample's, an estimate of the spread of what was measured (the usual choice). N: of these numbers only."
        >
          <span>Error bars</span>
          <select aria-label="Error bars" value={errors} onChange={(e) => set({ errors: e.target.value === "off" ? false : (e.target.value as "sd" | "sd_n") })}>
            <option value="off">None</option>
            <option value="sd">Standard deviation (N − 1)</option>
            <option value="sd_n">Standard deviation (N)</option>
          </select>
        </label>
      )}
    </>
  );
}

export const kindRow: PlotKind = {
  kind: "bars",
  explore: true,
  controls: BarsControls,
  display: BarsDisplay,
  cursorTypes: ["cross", "horizontal"],
  strips: null,
  openInFigure: true,
  cursorMark: "cell",
  axes: "2d",
  syncs: false,
  findButtons: false,
  ownData: true,
  scales: ["y"],
  shapeOps: true,
};
