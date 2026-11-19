// The Style section's common settings (20a §7.3, 20.20): the settings most figures change, each
// showing the file's own value or, in grey, the one below it (the preset, or the style saved in
// the file) and where it comes from. Empty takes the value below. Everything else: All settings…
// and Edit as JSON…; and the window that says how the style saved in the file differs from the
// preset of that name on this computer (20a §11.11).

import type { JsonObject, PlotSpec, RenderResult } from "./api";
import { FloatingWindow } from "./FloatingWindow";
import type { SchemaNode } from "./jsonTools";
import { schemaAt } from "./jsonTools";
import { getAt, sourceOf } from "./styleLayers";
import type { Json, Layer } from "./styleLayers";

type Kind = "number" | "text" | "bool" | "choice";
interface Common {
  path: string[];
  label: string;
  kind: Kind;
  list?: "cmaps" | "markers";
  /** Shown only for these plot types (missing: all). */
  kinds?: string[];
}

const COMMON: Common[] = [
  { path: ["figure", "width_mm"], label: "Width mm", kind: "number" },
  { path: ["figure", "height_mm"], label: "Height mm", kind: "number" },
  { path: ["figure", "font", "family"], label: "Font", kind: "text" },
  { path: ["figure", "font", "size_pt"], label: "Font size pt", kind: "number" },
  { path: ["figure", "axes", "lines", "width_pt"], label: "Line width pt", kind: "number", kinds: ["curve"] },
  { path: ["figure", "axes", "lines", "marker"], label: "Markers", kind: "choice", list: "markers", kinds: ["curve"] },
  { path: ["figure", "axes", "legend", "location"], label: "Legend", kind: "choice" },
  { path: ["figure", "axes", "axis", "ticks", "direction"], label: "Ticks", kind: "choice" },
  { path: ["figure", "axes", "grid", "visible"], label: "Grid", kind: "bool" },
  { path: ["figure", "axes", "image", "cmap"], label: "Colour map", kind: "choice", list: "cmaps", kinds: ["heatmap", "matrix", "scatter", "bars3d"] },
  { path: ["figure", "dpi"], label: "DPI (PNG/JPG)", kind: "number" },
];

function shown(v: Json | undefined): string {
  if (v === undefined || v === null) return "automatic";
  if (typeof v === "boolean") return v ? "on" : "off";
  return String(v);
}

interface Props {
  kind: string;
  style: JsonObject;                       // the file's own style as shown
  layers: Layer[];                         // below it
  schema: SchemaNode | null;
  lists: { cmaps: string[]; markers: string[] } | null;
  setStyleAt: (path: string[], value: unknown) => void;
}

export function StyleCommon({ kind, style, layers, schema, lists, setStyleAt }: Props) {
  return (
    <div className="style-common">
      {COMMON.filter((c) => !c.kinds || c.kinds.includes(kind)).map((c) => {
        const mine = getAt(style as Json, c.path);
        const below = sourceOf(layers, {}, c.path);
        const chip = mine !== undefined ? "this file" : below.from.startsWith("preset") ? "preset" : below.from || "built-in";
        const id = `common-${c.path.join("-")}`;
        let control: React.ReactNode;
        if (c.kind === "bool") {
          control = (
            <select id={id} value={mine === undefined ? "" : String(mine)} onChange={(e) => setStyleAt(c.path, e.target.value === "" ? undefined : e.target.value === "true")}>
              <option value="">{`${chip === "this file" ? below.from : chip}: ${shown(below.value)}`}</option>
              <option value="true">on</option>
              <option value="false">off</option>
            </select>
          );
        } else if (c.kind === "choice") {
          const fromSchema = schema ? schemaAt(schema, c.path) : undefined;
          const options = c.list ? (lists?.[c.list] ?? []) : ((fromSchema?.enum ?? []) as string[]);
          control = (
            <select id={id} value={mine === undefined ? "" : String(mine)} onChange={(e) => setStyleAt(c.path, e.target.value === "" ? undefined : e.target.value)}>
              <option value="">{`${chip === "this file" ? (below.from.startsWith("preset") ? "preset" : below.from) : chip}: ${shown(below.value) || "none"}`}</option>
              {options.map((o) => (
                <option key={o} value={o}>
                  {o === "" ? "none" : o}
                </option>
              ))}
            </select>
          );
        } else {
          control = (
            <input
              id={id}
              type={c.kind === "number" ? "number" : "text"}
              value={mine === undefined || mine === null ? "" : String(mine)}
              placeholder={shown(below.value)}
              onChange={(e) => {
                const t = e.target.value;
                setStyleAt(c.path, t === "" ? undefined : c.kind === "number" ? Number(t) : t);
              }}
            />
          );
        }
        return (
          <div key={id} className="common-field">
            <label htmlFor={id}>
              {c.label} <span className={`src-chip${chip === "this file" ? " changed" : ""}`}>{chip}</span>
            </label>
            {control}
          </div>
        );
      })}
    </div>
  );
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
                  <td>{JSON.stringify(d.file)}</td>
                  <td>{JSON.stringify(d.computer)}</td>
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
      </div>
    </FloatingWindow>
  );
}

export type { PlotSpec };
