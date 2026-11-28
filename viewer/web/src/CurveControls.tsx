import type { ReactElement } from "react";
import type { KindControlsProps } from "./plotKinds";
import { equalOf, equalPatch, scaleOf, setLook } from "./plotOwn";

/**
 * Curves' look options (Display, 16.47). Curves' Data part (values, axes, one curve per …) lives in
 * DataForm. Each option below is its own small component, so that options can be added one at a
 * time. Grid and Show points are matplotlib's settings `axes.grid` and `lines.marker` (plan 28a
 * §6), read and written through the page's StyleLook: on the Figure page in the file's own style
 * (the same ones as the Style section's Grid and Markers), in Explore the panel's own looks.
 * Equal axes is the view's `axes.aspect` with `axes.adjustable`.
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
export function GridTick({ look, page }: KindControlsProps) {
  if (!look) return null;
  const title = page === "figure" ? "Grid lines at the ticks: the style's axes.grid (their colour and width are the style's too)" : "Grid lines at the ticks (matplotlib's axes.grid). Their colour and width are the style's";
  return (
    <label className="check" title={title}>
      <input type="checkbox" checked={look.at(GRID) === true} onChange={(e) => setLook(look, GRID, e.target.checked)} />
      Grid
    </label>
  );
}

/** One stored unit as long both ways; linear axes only. */
export function EqualAxes({ resolved, update, settings }: KindControlsProps) {
  // the log scales: Explore's are its view settings, the Figure page's the view's
  const xs = settings?.xscale ?? scaleOf(resolved, "x");
  const ys = settings?.yscale ?? scaleOf(resolved, "y");
  const log = xs === "log" || ys === "log";
  const equal = equalOf(resolved);
  return (
    <>
      <label className="check" title={log ? "Only on linear axes: untick Log first" : "The same scale both ways, so that a circle looks like a circle (matplotlib's aspect equal, adjustable datalim)"}>
        <input type="checkbox" checked={equal.on && !log} disabled={log} onChange={(e) => update(equalPatch(e.target.checked))} />
        Equal axes
      </label>
      {equal.json !== null && <small className="set-in-json">set in JSON: {JSON.stringify(equal.json)}; kept until you tick Equal axes</small>}
    </>
  );
}

/** Show points (16.39): a small marker on the stored points; off by default. */
function ShowPoints({ look, page }: KindControlsProps) {
  if (!look) return null;
  const marker = look.at(MARKER);
  const on = typeof marker === "string" && !["", "None", "none", " "].includes(marker);
  const title = page === "figure" ? "A marker on every stored point: the style's lines.marker (Markers in Style)" : "A small dot on every stored point (matplotlib's lines.marker). In Explore, one dot per pixel that holds points: dots in one pixel would cover each other";
  return (
    <label className="check" title={title}>
      <input type="checkbox" checked={on} onChange={(e) => setLook(look, MARKER, e.target.checked ? POINT : "None")} />
      Show points
    </label>
  );
}

/** The look options of curves, in the order they are shown. */
const CURVE_LOOKS: ((p: KindControlsProps) => ReactElement | null)[] = [GridTick, EqualAxes, ShowPoints];
