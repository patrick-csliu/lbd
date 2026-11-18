import { drawnAxes, drawnAxesOf, elementNames, vectorElement } from "./api";
import { AxesChoice, ChoiceAxis } from "./AxesChoice";
import { EqualAxes, GridTick } from "./CurveControls";
import type { FileInfo, PlotSpec, ValueInfo } from "./api";
import type { KindControlsProps, PlotKind } from "./plotKinds";

function axesOf(info: FileInfo, v: ValueInfo | undefined): ChoiceAxis[] {
  return (v ? drawnAxesOf(v) : []).flatMap((name) => {
    const a = drawnAxes(info).find((x) => x.name === name);
    return a && !a.group ? [{ name, label: a.label || a.name, length: a.length, elements: a.elements }] : [];
  });
}

/** Where a new scatter plot starts: a complex value in the I/Q plane. Its colours and the axes
 * taken whole are left out, so the server's starting rule chooses them (lbd.plot.scatter: the same
 * for lp.plot, 20.5c); a vector per point as the server starts it. */
function starting(info: FileInfo, v: ValueInfo | undefined): PlotSpec {
  void info;
  if (v?.point?.shape.length === 1) return {};
  return v?.complex ? { complex: "iq" } : {};
}

/** A vector per point (19.16): which element is drawn against which. */
function ElementPair({ v, x, y, update }: { v: ValueInfo; x?: string; y?: string; update: KindControlsProps["update"] }) {
  const names = elementNames(v);
  const text = (n: string) => `${v.label || v.name} ${n.slice(v.name.length + 1)}`;
  const choose = (label: string, value: string | undefined, set: (n: string) => void) => (
    <label className="field">
      <span>{label}</span>
      <select aria-label={label} value={value ?? ""} onChange={(e) => set(e.target.value)}>
        {names.map((n) => (
          <option key={n} value={n}>
            {text(n)}
          </option>
        ))}
      </select>
    </label>
  );
  return (
    <>
      {choose("Horizontal element", x, (n) => update({ x: n }))}
      {choose("Vertical element", y, (n) => update({ values: [n] }))}
    </>
  );
}

/** What a scatter plot shows besides x and y: Colour by, a slider or All per axis (Data). */
function ScatterControls({ info, resolved, update, page }: KindControlsProps) {
  const element = vectorElement(info, resolved.values?.[0]); // a vector's element: bloch.y (19.16)
  const first = info.values.find((v) => v.name === resolved.values?.[0]) ?? element?.value;
  const axes = axesOf(info, element ? { ...element.value, point: null } : first);
  const iq = resolved.complex === "iq";
  const color = resolved.color ?? "none";
  const drawn = !iq && resolved.x ? [resolved.x] : [];
  // A saved figure from before this choice has no `all`: every axis not fixed keeps all its points.
  const sliders = (resolved.slices ?? []).map((s) => s.axis);
  const all = resolved.all ?? axes.map((a) => a.name).filter((a) => a !== color && !drawn.includes(a) && !sliders.includes(a));
  // Figure also colours by another value; a saved view doing so stays shown in Explore
  const sameAxes = info.values.filter((v) => v.axes.join() === first?.axes.join());
  const values = (page === "figure" ? sameAxes : sameAxes.filter((v) => v.name === color)).map((v) => ({ name: v.name, label: `${v.label || v.name} (value)` }));
  return (
    <>
      {element && <ElementPair v={element.value} x={resolved.x} y={resolved.values?.[0]} update={update} />}
      <AxesChoice axes={axes} color={color} all={all} drawn={drawn} values={values} onChange={update} />
    </>
  );
}

/** How a scatter plot looks: equal axes, histograms beside it (Display, 16.47). */
function ScatterDisplay(props: KindControlsProps) {
  const { resolved, update, page } = props;
  return (
    <>
      <GridTick {...props} />
      <EqualAxes {...props} />
      {page === "figure" && (
        <label className="check" title="Histograms of the points in the figure's limits, above and beside the plot">
          <input type="checkbox" checked={!!resolved.options?.sides} onChange={(e) => update({ options: { ...(resolved.options ?? {}), sides: e.target.checked } })} />
          Histograms beside the plot
        </label>
      )}
    </>
  );
}

export const kindRow: PlotKind = {
  kind: "scatter",
  explore: true,
  controls: ScatterControls,
  display: ScatterDisplay,
  cursorTypes: ["cross"],
  strips: "histograms",
  darkInverted: true,
  openInFigure: true,
  cursorMark: "lines",
  axes: "2d",
  syncs: true,
  findButtons: false,
  starting,
};
