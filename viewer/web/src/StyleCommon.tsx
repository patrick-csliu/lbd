// The Figure page's Style section (20a §7.3, 20.20; plan 28a §6): the settings most figures change
// (styleFields.ts COMMON, in LBD's words over matplotlib's values, the same fields as the Styles
// page's Common group), each showing the file's own value or, in grey, the one below it (the
// preset, or the style saved in the file, over LBD's built-in style and matplotlib's defaults) and
// where it comes from. Empty takes the value below. The legend's position (the drag on the figure)
// is shown with its row. Everything else: All style settings… and Style changes as JSON…; and the
// window that says how the style saved in the file differs from the preset of that name on this
// computer (20a §11.11).

import { useMemo } from "react";

import type { JsonObject, PlotSpec, RenderResult, StyleCatalogue } from "./api";
import { FloatingWindow } from "./FloatingWindow";
import { useCycleColours } from "./CycleTable";
import { COMMON, matplotlibLayer, setByLbd } from "./styleFields";
import type { CommonField } from "./styleFields";
import { CommonSetting, fieldSetByLbd, SetByLbdNotes } from "./StyleForm";
import { askStyleFiles } from "./StyleUsers";
import { getAt, setAt, sourceOf } from "./styleLayers";
import type { Json, Layer } from "./styleLayers";

/** The legend's position set by dragging it (plan 28a §3): both settings, written and cleared together. */
export const LEGEND_ANCHOR = ["kwargs", "legend", "bbox_to_anchor"];
export const LEGEND_PAD = ["rcparams", "legend.borderaxespad"];

/** The file's own style with the legend at `point` (parts of the plot area from its lower left),
 *  or back where its place puts it (null). */
export function withLegendAt(style: JsonObject, point: [number, number] | null): JsonObject {
  if (point === null) return setAt(setAt(style, LEGEND_ANCHOR, undefined), LEGEND_PAD, undefined);
  return setAt(setAt(style, LEGEND_ANCHOR, point), LEGEND_PAD, 0);
}

interface Props {
  kind: string;
  catalogue: StyleCatalogue;
  /** The file's own style as shown (saved, with this page's changes). */
  style: JsonObject;
  /** The layers below it (built-in, the preset or the style saved in the file); matplotlib's
   *  defaults go under them here. */
  layers: Layer[];
  lists: { cmaps: string[]; markers: string[] } | null;
  setStyle: (s: JsonObject) => void;
}

export function StyleCommon({ kind, catalogue, style, layers: below, lists, setStyle }: Props) {
  const layers = useMemo(() => [matplotlibLayer(catalogue), ...below], [catalogue, below]);
  const fields = COMMON.filter((f) => !f.kinds || f.kinds.includes(kind));
  // what C0, C1 … stand for: the colours of the cycle as matplotlib reads it (any way it is written)
  const cycle = useCycleColours(sourceOf(layers, style, ["rcparams", "axes.prop_cycle"]).value);
  // what this plot type sets itself: "set by LBD for Bars: …", with no input (Kind.style_set_by_lbd)
  const lbdSets = (path: string[]) => setByLbd(catalogue.kinds, "style", path, kind);
  const one = (f: CommonField) => (
    <CommonSetting key={f.id} field={f} layers={layers} changes={style} onChange={setStyle} lists={lists} changedLabel="this file" cycle={cycle} cycleProps={catalogue.cycle ?? []} lbdSets={fieldSetByLbd(f, lbdSets)} locked />
  );
  const rows = Array.from(new Set(fields.map((f) => f.row).filter((r): r is string => !!r)));
  return (
    <div className="style-common">
      {fields.filter((f) => !f.row).map(one)}
      {rows.map((r) => (
        <div key={r} className="common-row" role="group" aria-label={r}>
          <span className="common-row-title">{r}</span>
          {fields.filter((f) => f.row === r).map(one)}
          {r === "Legend" && <LegendPosition style={style} layers={layers} setStyle={setStyle} lbdSets={lbdSets(LEGEND_ANCHOR)} />}
        </div>
      ))}
    </div>
  );
}

/** Where the legend was dragged to: matplotlib's kwargs.legend.bbox_to_anchor with
 *  rcparams legend.borderaxespad 0, cleared together. */
function LegendPosition({ style, layers, setStyle, lbdSets }: { style: JsonObject; layers: Layer[]; setStyle: (s: JsonObject) => void; lbdSets: string[] }) {
  const mine = getAt(style as Json, LEGEND_ANCHOR);
  const below = sourceOf(layers, {}, LEGEND_ANCHOR);
  const at = mine ?? below.value;
  const text = Array.isArray(at) ? at.map((v) => (typeof v === "number" ? Number(v.toPrecision(3)) : JSON.stringify(v))).join(", ") : at === undefined ? "" : JSON.stringify(at);
  return (
    <div className={`style-field${lbdSets.length ? " refused" : ""}`} data-common="legend-position" data-set-by-lbd={lbdSets.length ? "" : undefined}>
      <span className="style-field-name" title="Drag the legend on the figure to place it. Stored as matplotlib's kwargs.legend.bbox_to_anchor (parts of the plot area) with rcparams legend.borderaxespad 0">
        Position
      </span>
      <span className="style-field-control">
        {lbdSets.length ? <span className="src-chip refused-chip">set by LBD</span> : at === undefined ? <span className="muted small">where its place puts it (drag it on the figure)</span> : <span className="small">{text}</span>}
        {mine !== undefined && (
          <button className="link small" onClick={() => setStyle(withLegendAt(style, null))} title="Back to where its place puts it: removes kwargs.legend.bbox_to_anchor and legend.borderaxespad">
            Clear
          </button>
        )}
      </span>
      <span className={`src-chip${mine !== undefined ? " changed" : ""}`}>{mine !== undefined ? "this file" : below.from || "matplotlib"}</span>
      <SetByLbdNotes texts={lbdSets} />
      <small className="muted style-field-help">matplotlib's kwargs.legend.bbox_to_anchor and legend.borderaxespad: 0, set by dragging the legend</small>
    </div>
  );
}

/** A value in the differences table: a list one item per line, long text wrapped inside its cell,
 * so the three columns fit the window (F-1711); the whole value on hover. */
function DiffValue({ value }: { value: unknown }) {
  const whole = value === undefined ? "(not set)" : JSON.stringify(value);
  if (Array.isArray(value) && value.length > 1)
    return (
      <ul className="differs-list" title={whole}>
        {value.map((v, i) => (
          <li key={i}>{JSON.stringify(v)}</li>
        ))}
      </ul>
    );
  return <span title={whole}>{whole}</span>;
}

/** "'thesis' saved in this file differs from 'thesis' on this computer": the differences and the choice. */
export function StyleDiffers({ name, result, usingComputer, onUse, onClose }: { name: string; result: RenderResult | null; usingComputer: boolean; onUse: (computer: boolean) => void; onClose: () => void }) {
  const items = result?.style_differences ?? [];
  return (
    <FloatingWindow id="style-differs" title={`'${name}': saved in the file and on this computer`} onClose={onClose} width={560} height={420}>
      <div className="differs">
        <p className="small">
          This file carries the style it was saved with. The preset '{name}' on this computer has other settings:
        </p>
        {items.length > 0 ? (
          <table className="differs-table">
            <thead>
              <tr>
                <th>Setting</th>
                <th>Saved in the file</th>
                <th>On this computer</th>
              </tr>
            </thead>
            <tbody>
              {items.map((d) => (
                <tr key={d.setting}>
                  <td>
                    <code>{d.setting}</code>
                  </td>
                  <td>
                    <DiffValue value={d.file} />
                  </td>
                  <td>
                    <DiffValue value={d.computer} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p className="muted small">(Drawn with this computer's now: the differences show when the file's is drawn.)</p>
        )}
        <fieldset className="field">
          <legend>Draw with</legend>
          <label className="check">
            <input type="radio" name="differs-use" checked={!usingComputer} onChange={() => onUse(false)} />
            '{name}' saved in the file
          </label>
          <label className="check">
            <input type="radio" name="differs-use" checked={usingComputer} onChange={() => onUse(true)} />
            '{name}' on this computer (an unsaved change: Save view keeps it)
          </label>
        </fieldset>
        {/* plan 30 §3c item 5: every file saved with it is checked on the Styles page, not here */}
        <p className="small">
          To check every file saved with '{name}', use{" "}
          <button
            className="link"
            onClick={() => {
              onClose();
              askStyleFiles(name);
            }}
          >
            Files using it…
          </button>{" "}
          on the Styles page.
        </p>
      </div>
    </FloatingWindow>
  );
}

export type { PlotSpec };
