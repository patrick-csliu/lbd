import type { ReactElement } from "react";
import type { KindControlsProps } from "./plotKinds";
import { equalOf, equalPatch, scaleOf, setLook } from "./plotOwn";

/**
 * Curves' look options (Display, 16.47). Curves' Data part (values, axes, one curve per …) lives in
 * DataForm. Each option below is its own small component, so that options can be added one at a
 * time. On the Figure page, Grid and Show points are style settings (matplotlib's `axes.grid` and
 * `lines.marker`, in the file's own style: plan 28a §6), the same ones as the Style section's Grid
 * and Markers; Equal axes is the view's `axes.aspect` with `axes.adjustable`.
 */
export function CurveDisplay(props: KindControlsProps) {
  const parts = CURVE_LOOKS.map((Part, i) => <Part key={i} {...props} />);
  return parts.length ? <>{parts}</> : null;
}

const GRID = ["rcparams", "axes.grid"];
const MARKER = ["rcparams", "lines.marker"];
/** The marker Show points puts on every point (matplotlib's `lines.marker`): a small dot, as Show points drew before plan 28a. */
const POINT = ".";

/** Grid lines at the ticks: as the style says until ticked or unticked here. */
export function GridTick({ resolved, update, look }: KindControlsProps) {
  const on = look ? look.at(GRID) === true : ((resolved.options?.grid as boolean | undefined) ?? !!resolved.style_grid);
  const set = (checked: boolean) => (look ? setLook(look, GRID, checked) : update({ options: { ...(resolved.options ?? {}), grid: checked } }));
  return (
    <label className="check" title={look ? "Grid lines at the ticks: the style's axes.grid (their colour and width are the style's too)" : "Grid lines at the ticks. Their colour and width are the style's"}>
      <input type="checkbox" checked={on} onChange={(e) => set(e.target.checked)} />
      Grid
    </label>
  );
}

/** One stored unit as long both ways; linear axes only. */
export function EqualAxes({ resolved, update, settings, page }: KindControlsProps) {
  const xs = page === "explore" ? settings?.xscale ?? resolved.x_scale : scaleOf(resolved, "x");
  const ys = page === "explore" ? settings?.yscale ?? resolved.y_scale : scaleOf(resolved, "y");
  const log = xs === "log" || ys === "log";
  const equal = equalOf(resolved, page);
  return (
    <>
      <label className="check" title={log ? "Only on linear axes: untick Log first" : "The same scale both ways, so that a circle looks like a circle (matplotlib's aspect equal, adjustable datalim)"}>
        <input type="checkbox" checked={equal.on && !log} disabled={log} onChange={(e) => update(equalPatch(resolved, page, e.target.checked))} />
        Equal axes
      </label>
      {equal.json !== null && <small className="set-in-json">set in JSON: {JSON.stringify(equal.json)}; kept until you tick Equal axes</small>}
    </>
  );
}

/** Show points (16.39): a small marker on the stored points; off by default. */
function ShowPoints({ resolved, update, look }: KindControlsProps) {
  const marker = look?.at(MARKER);
  const on = look ? typeof marker === "string" && !["", "None", "none", " "].includes(marker) : !!resolved.options?.points;
  const set = (checked: boolean) => (look ? setLook(look, MARKER, checked ? POINT : "None") : update({ options: { ...(resolved.options ?? {}), points: checked } }));
  return (
    <label className="check" title={look ? "A marker on every stored point: the style's lines.marker (Markers in Style)" : "A small dot on every stored point. In Explore, one dot per pixel that holds points: dots in one pixel would cover each other"}>
      <input type="checkbox" checked={on} onChange={(e) => set(e.target.checked)} />
      Show points
    </label>
  );
}

/** The look options of curves, in the order they are shown. */
const CURVE_LOOKS: ((p: KindControlsProps) => ReactElement | null)[] = [GridTick, EqualAxes, ShowPoints];
