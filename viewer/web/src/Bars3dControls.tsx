import { ComplexSelect } from "./KindFields";
import { applyOnEnter } from "./overlay";
import { GridAxes } from "./MatrixControls";
import type { KindControlsProps, PlotKind } from "./plotKinds";

/**
 * 3D bars' controls: the data as Matrix, and the angle. In Explore the angle belongs to the view (a
 * drag turns the picture, and the boxes follow it); on the Figure page it is a setting of the figure.
 */

function AngleBox({ label, value, low, high, onSet }: { label: string; value: number; low?: number; high?: number; onSet: (v: number) => void }) {
  return (
    <label className="field">
      <span>{label}</span>
      <input
        key={value}
        aria-label={label}
        type="number"
        step={5}
        min={low}
        max={high}
        defaultValue={Math.round(value * 10) / 10}
        onBlur={(e) => {
          const v = Number(e.target.value);
          if (e.target.value !== "" && Number.isFinite(v) && v !== Math.round(value * 10) / 10) onSet(v);
        }}
        onKeyDown={(e) => e.key === "Enter" && applyOnEnter(e)}
      />
    </label>
  );
}

/** Which value, rows and columns, complex mode (Data). */
function Bars3dControls({ info, resolved: r, update }: KindControlsProps) {
  const complex = info.values.find((v) => v.name === r.values?.[0])?.complex;
  return (
    <>
      <GridAxes info={info} r={r} update={update} kind="bars3d" />
      {complex && <ComplexSelect r={r} update={update} more={[["abs_phase", "Height |z|, colour the phase"]]} />}
    </>
  );
}

/** The angle the bars are seen from (Display, 16.47). */
function Bars3dDisplay({ resolved: r, update, page, angle, setAngle, look }: KindControlsProps) {
  const onFigure = page === "figure";
  // the Figure page: the view's kwargs.view_init over the style's (plan 28a §4); Explore: its view's angle
  const styleAngle = (k: "elev" | "azim") => look?.at(["kwargs", "view_init", k]);
  const fromView = (k: "elev" | "azim") => r.kwargs?.view_init?.[k] ?? styleAngle(k);
  const number = (v: unknown, otherwise: number) => (typeof v === "number" && Number.isFinite(v) ? v : otherwise);
  const elev = number(onFigure ? fromView("elev") : angle?.elev, 35);
  const azim = number(onFigure ? fromView("azim") : angle?.azim, -50);
  const set = (patch: { elev?: number; azim?: number }) => {
    if (onFigure) update({ kwargs: { view_init: patch } });
    else setAngle?.(patch);
  };
  const toDefault = () => {
    // the style's angle and LBD's zoom: the view's own go
    if (onFigure) update({ kwargs: { view_init: undefined, set_box_aspect: { zoom: undefined } } });
    else setAngle?.(null);
  };
  return (
    <>
      <AngleBox label="Elevation" value={elev} low={-90} high={90} onSet={(v) => set({ elev: Math.min(90, Math.max(-90, v)) })} />
      <AngleBox label="Azimuth" value={azim} onSet={(v) => set({ azim: v })} />
      <div className="field">
        <button onClick={toDefault} title="The style's angle">
          Default angle
        </button>
      </div>
    </>
  );
}

export const kindRow: PlotKind = {
  kind: "bars3d", equalAxes: false,
  explore: true,
  controls: Bars3dControls,
  display: Bars3dDisplay,
  cursorTypes: [],
  strips: null,
  openInFigure: true,
  cursorMark: "cell",
  axes: "3d",
  syncs: false,
  findButtons: false,
  ownData: true,
  scales: [],
  shapeOps: true,
};
