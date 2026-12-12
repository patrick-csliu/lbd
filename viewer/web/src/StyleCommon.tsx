// The Figure page's Style section (20a §7.3, 20.20; plan 28a §6): the settings most figures change
// (styleFields.ts COMMON, in LBD's words over matplotlib's values, the same fields as the Styles
// page's Common group), each showing the file's own value or, in grey, the one below it (the
// preset, or the style saved in the file, over LBD's built-in style and matplotlib's defaults) and
// where it comes from. Empty takes the value below. The legend's position (the drag on the figure)
// is shown with its row. Everything else: All style settings… and Style changes as JSON…; and the
// window that says how the style saved in the file differs from the preset of that name on this
// computer (20a §11.11).

import { useEffect, useMemo, useState } from "react";

import { api } from "./api";
import type { JsonObject, PlotSpec, RenderResult, StyleCatalogue, StyleEntry } from "./api";
import { FloatingWindow } from "./FloatingWindow";
import { useCycleColours } from "./CycleTable";
import { COMMON, matplotlibLayer, setByLbd } from "./styleFields";
import type { CommonField } from "./styleFields";
import { CommonSetting, fieldSetByLbd, SetByLbdNotes } from "./StyleForm";
import { askStyleFiles } from "./StyleUsers";
import { RowMark, rowState } from "./SchemaForm";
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
  /** The file's own style as saved in it. */
  saved: JsonObject;
  /** The layers below it (built-in, the preset or the style saved in the file); matplotlib's
   *  defaults go under them here. */
  layers: Layer[];
  lists: { cmaps: string[]; markers: string[] } | null;
  setStyle: (s: JsonObject) => void;
}

export function StyleCommon({ kind, catalogue, style, saved, layers: below, lists, setStyle }: Props) {
  const layers = useMemo(() => [matplotlibLayer(catalogue), ...below], [catalogue, below]);
  const fields = COMMON.filter((f) => !f.kinds || f.kinds.includes(kind));
  // what C0, C1 … stand for: the colours of the cycle as matplotlib reads it (any way it is written)
  const cycle = useCycleColours(sourceOf(layers, style, ["rcparams", "axes.prop_cycle"]).value);
  // what this plot type sets itself: "set by LBD for Bars: …", with no input (Kind.style_set_by_lbd)
  const lbdSets = (path: string[]) => setByLbd(catalogue.kinds, "style", path, kind);
  const one = (f: CommonField) => (
    <CommonSetting key={f.id} field={f} layers={layers} changes={style} onChange={setStyle} lists={lists} changedLabel="this file" cycle={cycle} cycleProps={catalogue.cycle ?? []} lbdSets={fieldSetByLbd(f, lbdSets)} locked saved={saved} />
  );
  const rows = Array.from(new Set(fields.map((f) => f.row).filter((r): r is string => !!r)));
  return (
    <div className="style-common">
      {fields.filter((f) => !f.row).map(one)}
      {rows.map((r) => (
        <div key={r} className="common-row" role="group" aria-label={r}>
          <span className="common-row-title">{r}</span>
          {fields.filter((f) => f.row === r).map(one)}
          {r === "Legend" && <LegendPosition style={style} saved={saved} layers={layers} setStyle={setStyle} lbdSets={lbdSets(LEGEND_ANCHOR)} />}
        </div>
      ))}
    </div>
  );
}

/** Where the legend was dragged to: matplotlib's kwargs.legend.bbox_to_anchor with
 *  rcparams legend.borderaxespad 0, cleared together. */
function LegendPosition({ style, saved, layers, setStyle, lbdSets }: { style: JsonObject; saved: JsonObject; layers: Layer[]; setStyle: (s: JsonObject) => void; lbdSets: string[] }) {
  const mine = getAt(style as Json, LEGEND_ANCHOR);
  const below = sourceOf(layers, {}, LEGEND_ANCHOR);
  const at = mine ?? below.value;
  const placeText = (p: Json | undefined) => (Array.isArray(p) ? p.map((v) => (typeof v === "number" ? Number(v.toPrecision(3)) : JSON.stringify(v))).join(", ") : p === undefined ? "where its place puts it" : JSON.stringify(p));
  const savedAt = getAt(saved as Json, LEGEND_ANCHOR);
  return (
    <div className={`style-field${lbdSets.length ? " refused" : ""} row-${rowState(mine, savedAt)}`} data-common="legend-position" data-set-by-lbd={lbdSets.length ? "" : undefined}>
      <span className="style-field-name" title="Drag the legend on the figure to place it. Stored as matplotlib's kwargs.legend.bbox_to_anchor (parts of the plot area) with rcparams legend.borderaxespad 0">
        Position
      </span>
      <span className="style-field-control">
        {lbdSets.length ? <span className="src-chip refused-chip">set by LBD</span> : at === undefined ? <span className="muted small">where its place puts it (drag it on the figure)</span> : <span className="small">{placeText(at)}</span>}
      </span>
      <RowMark
        what="Legend position"
        now={mine}
        saved={savedAt}
        below={below.value}
        belowFrom={below.from}
        label="this file"
        text={placeText}
        onRemove={() => setStyle(withLegendAt(style, null))}
        onBack={() => setStyle([LEGEND_ANCHOR, LEGEND_PAD].reduce((s, p) => setAt(s, p, getAt(saved, p)), style))}
      />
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

/** The words for a file whose saved style differs from the preset of its name here: the View
 * line's mark and the note under Figure's style choice say the same (plan 35 §17). */
export function differsWords(name: string): string {
  return `'${name}' saved in this file differs from '${name}' on this computer`;
}

/** The presets with what the pages show of them (plan 35 §16): a plugin's preset by its title, the
 * name views and scripts use as its tooltip. Fetched again when the names change (a plugin turned on
 * or off, a preset added); until then each is its name. */
export function useStyleEntries(names: string[]): StyleEntry[] {
  const [entries, setEntries] = useState<StyleEntry[] | null>(null);
  const key = names.join("\n");
  useEffect(() => {
    let gone = false;
    api.styles().then(
      (l) => !gone && setEntries(l),
      () => undefined, // not known: each preset shows as its name
    );
    return () => {
      gone = true;
    };
  }, [key]);
  return useMemo(() => names.map((n) => entries?.find((e) => e.name === n) ?? { name: n, builtin: n === "default", customized: false, default: false, renamed_from: [] }), [entries, key]); // eslint-disable-line react-hooks/exhaustive-deps
}

/** A preset as the pages show it: a plugin's by its title, else its name. */
export const presetShown = (e: StyleEntry) => e.title ?? e.name;

/** Whose a preset is now, for the second entry of a name whose saved style differs (plan 35 §17). */
function whoseNow(e: StyleEntry | undefined): string {
  if (!e || !e.builtin || e.customized) return "your preset now";
  return e.plugin ? `${e.plugin}'s` : "LBD's";
}

interface ChoiceOption {
  value: string;
  label: string;
  /** the preset's name, for a plugin's preset shown by its title */
  name?: string;
}

/** Figure's "Preset or the file's style" (plan 35 §17): one entry per style name. The empty value
 * is no preset chosen: the style saved in the file, else the preset the file names, else your
 * default; it takes the place of the preset it reads as, never beside it. Two entries of one name
 * only when the file's saved style differs from the preset of that name here, each saying where it
 * comes from. */
export function styleChoice(p: {
  entries: StyleEntry[];
  defaultStyle: string;
  /** the file's style_name */
  fileName: string | null | undefined;
  /** the file carries a complete saved style that LBD reads */
  inFile: boolean;
  /** how it differs from the preset of its name here */
  differences: number;
}): { options: ChoiceOption[]; note: string | null; blankAs: string | null } {
  const { entries, defaultStyle, fileName, inFile, differences } = p;
  const here = (n: string | null | undefined) => (n ? entries.find((e) => e.name === n) : undefined);
  const shown = (e: StyleEntry) => `${presetShown(e)}${e.name === defaultStyle ? " (default)" : ""}`;
  const option = (e: StyleEntry, value: string, label: string): ChoiceOption => ({ value, label, ...(e.title ? { name: e.name } : {}) });
  const named = here(fileName);
  if (!inFile) {
    // nothing saved: the preset the file names (when here) or your default, once, in its place
    const blankAs = named?.name ?? defaultStyle;
    return { options: entries.map((e) => option(e, e.name === blankAs ? "" : e.name, shown(e))), note: null, blankAs };
  }
  if (named && differences === 0) {
    // saved, the same as the preset of its name: one entry, that preset
    return {
      options: entries.map((e) => (e.name === named.name ? option(e, "", `${shown(e)} · saved in the file`) : option(e, e.name, shown(e)))),
      note: null,
      blankAs: named.name,
    };
  }
  if (named) {
    // saved, and the preset of that name here differs: both, each saying where it comes from
    const options = entries.flatMap((e) =>
      e.name === named.name ? [option(e, "", `${presetShown(e)} · saved in the file`), option(e, e.name, `${shown(e)} · ${whoseNow(e)}`)] : [option(e, e.name, shown(e))],
    );
    return { options, note: differsWords(fileName!), blankAs: null };
  }
  // saved, and no preset of that name here (deleted, a plugin that is off): the file's own first
  const saved: ChoiceOption = { value: "", label: `${fileName ?? "the file's style"} · saved in the file` };
  return { options: [saved, ...entries.map((e) => option(e, e.name, shown(e)))], note: fileName ? `No preset '${fileName}' here.` : null, blankAs: null };
}

/** The style choice of Figure's Style section (plan 35 §17; plugin presets by their title, §16). */
export function StyleChoice({ entries, defaultStyle, fileName, result, fallbackInFile, preset, setPreset }: {
  entries: StyleEntry[];
  defaultStyle: string;
  fileName: string | null | undefined;
  result: RenderResult | null;
  /** before the first answer: whether the file carries a saved style (its header's style_base) */
  fallbackInFile: boolean;
  preset: string | null;
  setPreset: (p: string | null) => void;
}) {
  const inFile = result?.style_in_file ?? fallbackInFile;
  const { options, note, blankAs } = styleChoice({ entries, defaultStyle, fileName, inFile, differences: (result?.style_differences ?? []).length });
  // a preset chosen that is what no choice draws too (the same entry): shown as that entry
  const value = preset === null || preset === blankAs ? "" : preset;
  const chosen = options.find((o) => o.value === value);
  return (
    <div className="style-choice">
      <label className="field">
        <span>Preset or the file's style</span>
        <select value={value} title={chosen?.name} onChange={(e) => setPreset(e.target.value || null)}>
          {options.map((o) => (
            <option key={`${o.value}|${o.label}`} value={o.value} title={o.name}>
              {o.label}
            </option>
          ))}
        </select>
      </label>
      {note && (
        <small className="muted style-choice-note" role="note">
          {note}
        </small>
      )}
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
        {items.length > 0 && (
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
