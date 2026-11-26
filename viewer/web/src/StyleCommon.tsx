// The Style section's common settings (20a §7.3, 20.20): the settings most figures change, each
// showing the file's own value or, in grey, the one below it (the preset, or the style saved in
// the file) and where it comes from. Empty takes the value below. Everything else: All settings…
// and Edit as JSON…; and the window that says how the style saved in the file differs from the
// preset of that name on this computer (20a §11.11).

import type { JsonObject, PlotSpec, RenderResult } from "./api";
import { FloatingWindow } from "./FloatingWindow";
import type { SchemaNode } from "./jsonTools";
import { schemaAt } from "./jsonTools";
import { NumberInput, PairInput } from "./StyleForm";
import { getAt, sourceOf } from "./styleLayers";
import type { Json, Layer } from "./styleLayers";

type Kind = "number" | "text" | "bool" | "choice" | "pair";
interface Common {
  path: string[];
  label: string;
  kind: Kind;
  list?: "cmaps" | "markers";
  /** Shown only for these plot types (missing: all). */
  kinds?: string[];
  /** Fields of one row with this title (the legend: show, where, position). */
  row?: string;
}

const COMMON: Common[] = [
  { path: ["figure", "width_mm"], label: "Width (mm)", kind: "number" },
  { path: ["figure", "height_mm"], label: "Height (mm)", kind: "number" },
  { path: ["figure", "font", "family"], label: "Font", kind: "text" },
  { path: ["figure", "font", "size_pt"], label: "Font size (pt)", kind: "number" },
  { path: ["figure", "axes", "lines", "width_pt"], label: "Line width (pt)", kind: "number", kinds: ["curve"] },
  { path: ["figure", "axes", "lines", "marker"], label: "Markers", kind: "choice", list: "markers", kinds: ["curve"] },
  { path: ["figure", "axes", "axis", "ticks", "direction"], label: "Ticks", kind: "choice" },
  { path: ["figure", "axes", "grid", "visible"], label: "Grid", kind: "bool" },
  { path: ["figure", "axes", "image", "cmap"], label: "Colour map", kind: "choice", list: "cmaps", kinds: ["heatmap", "matrix", "scatter", "bars3d"] },
  { path: ["figure", "dpi"], label: "DPI (PNG/JPG)", kind: "number" },
  { path: ["figure", "axes", "legend", "show"], label: "Show", kind: "choice", row: "Legend" },
  { path: ["figure", "axes", "legend", "location"], label: "Where", kind: "choice", row: "Legend" },
  { path: ["figure", "axes", "legend", "anchor"], label: "Position", kind: "pair", row: "Legend" },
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
  const fields = COMMON.filter((c) => !c.kinds || c.kinds.includes(kind));
  const field = (c: Common) => <CommonField key={c.path.join("-")} c={c} style={style} layers={layers} schema={schema} lists={lists} setStyleAt={setStyleAt} />;
  const rows = Array.from(new Set(fields.map((c) => c.row).filter((r): r is string => !!r)));
  return (
    <div className="style-common">
      {fields.filter((c) => !c.row).map(field)}
      {rows.map((r) => (
        <div key={r} className="common-row" role="group" aria-label={r}>
          <span className="common-row-title">{r}</span>
          {fields.filter((c) => c.row === r).map(field)}
        </div>
      ))}
    </div>
  );
}

/** One common setting: its control, the value below as placeholder or first choice, and its source. */
function CommonField({ c, style, layers, schema, lists, setStyleAt }: { c: Common } & Omit<Props, "kind">) {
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
  } else if (c.kind === "pair") {
    const node = schema ? schemaAt(schema, c.path) : undefined;
    const base = node?.anyOf?.find((x) => x.type === "array") ?? node;
    const items = (base?.prefixItems ?? []) as SchemaNode[];
    const names = (node?.["x-item-names"] as string[] | undefined) ?? items.map((_, i) => String(i + 1));
    const under = Array.isArray(below.value) ? (below.value as Json[]) : [];
    control = (
      <PairInput
        title={c.row ? `${c.row} ${c.label.toLowerCase()}` : c.label}
        names={names}
        items={items}
        value={Array.isArray(mine) ? (mine as number[]) : undefined}
        placeholders={names.map((_, i) => (under[i] === undefined ? "auto" : String(under[i])))}
        onChange={(v) => setStyleAt(c.path, v)}
      />
    );
  } else if (c.kind === "number") {
    const node = schema ? schemaAt(schema, c.path) : undefined;
    control = (
      <NumberInput
        id={id}
        spin
        title={c.label}
        node={node?.anyOf?.find((x) => x.type === "number" || x.type === "integer") ?? node}
        value={typeof mine === "number" ? mine : undefined}
        placeholder={shown(below.value)}
        onChange={(v) => setStyleAt(c.path, v)}
      />
    );
  } else {
    control = (
      <input
        id={id}
        type="text"
        value={mine === undefined || mine === null ? "" : String(mine)}
        placeholder={shown(below.value)}
        onChange={(e) => setStyleAt(c.path, e.target.value === "" ? undefined : e.target.value)}
      />
    );
  }
  const tag = <span className={`src-chip${chip === "this file" ? " changed" : ""}`}>{chip}</span>;
  const help = schema ? String(schemaAt(schema, c.path)?.description ?? "") || undefined : undefined;   // the setting's note, on hover
  return (
    <div className={`common-field${c.kind === "pair" ? " pair" : ""}`}>
      {c.kind === "pair" ? (
        <span className="common-label" title={help}>
          {c.label} {tag}
        </span>
      ) : (
        <label htmlFor={id} title={help}>
          {c.label} {tag}
        </label>
      )}
      {control}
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
      </div>
    </FloatingWindow>
  );
}

export type { PlotSpec };
