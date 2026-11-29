// The Figure page's Curves section (plan 20a §12, 20.20; the view's `lines`, plan 28a §4): a row per curve
// drawn, with its colour, legend name, line and marker. An empty field takes the style's (the
// colour cycle, the curve's own legend text, the style's line); only what is set is stored, as
// matplotlib's Line2D properties for that curve.

import { useState } from "react";

import type { LineLook, PlotSpec } from "./api";
import { swatch } from "./styleLayers";

const LINES: [string, string][] = [
  ["", "(style)"],
  ["-", "——"],
  ["--", "– –"],
  [":", "····"],
  ["-.", "–·–"],
  ["none", "none"],
];
const MARKERS: [string, string][] = [
  ["", "(style)"],
  ["none", "none"],
  ["o", "o circle"],
  ["s", "s square"],
  ["^", "^ triangle"],
  ["D", "D diamond"],
  ["x", "x"],
  ["+", "+"],
  [".", ". dot"],
];
const SHOWN_AT_MOST = 40;

type Drawn = NonNullable<PlotSpec["drawn_curves"]>[number];

function sameCurve(a: { value: string; index?: number | null }, b: { value: string; index?: number | null }): boolean {
  return a.value === b.value && (a.index ?? null) === (b.index ?? null);
}

export function CurvesSection({ spec, update, onLegend }: { spec: PlotSpec; update: (p: PlotSpec) => void; onLegend?: () => void }) {
  const drawn = spec.drawn_curves ?? [];
  const looks = spec.lines ?? [];
  const [colouring, setColouring] = useState<string | null>(null);   // the row whose colour is being typed
  if (!drawn.length) return <p className="muted small">No curves drawn.</p>;

  const lookOf = (c: Drawn): LineLook | undefined => looks.find((l) => sameCurve(l, c));
  const set = (c: Drawn, key: string, value: string) => {
    const now: LineLook = { ...(lookOf(c) ?? { value: c.value, ...(c.index !== null && c.index !== undefined ? { index: c.index } : {}) }) };
    if (value === "") delete now[key];
    else now[key] = value;
    const others = looks.filter((l) => !sameCurve(l, c));
    const has = Object.keys(now).some((k) => k !== "value" && k !== "index");
    const next = has ? [...others, now] : others;
    update({ lines: next.length ? next : undefined });
  };

  return (
    <div className="curves-list">
      {drawn.slice(0, SHOWN_AT_MOST).map((c) => {
        const look = lookOf(c) ?? ({} as Partial<LineLook>);
        const text = (k: string) => (typeof look[k] === "string" ? (look[k] as string) : "");
        const name = c.label;
        return (
          <div key={`${c.value}:${c.index ?? ""}`} className="curve-row" role="group" aria-label={`Curve ${name}`}>
            <button
              className="swatch curve-swatch"
              style={{ background: swatch(text("color") || c.color) ?? c.color }}
              title={`Colour: ${text("color") || `${c.color} (style)`}. Click to change it`}
              aria-label={`Change the colour of ${name}`}
              aria-expanded={colouring === `${c.value}:${c.index ?? ""}`}
              onClick={() => setColouring((k) => (k === `${c.value}:${c.index ?? ""}` ? null : `${c.value}:${c.index ?? ""}`))}
            />
            <input aria-label={`Legend name of ${name}`} className="curve-name" value={text("label")} placeholder={name} onChange={(e) => set(c, "label", e.target.value)} />
            <select aria-label={`Line of ${name}`} value={text("linestyle")} onChange={(e) => set(c, "linestyle", e.target.value)}>
              {LINES.map(([v, t]) => (
                <option key={v} value={v}>
                  {t}
                </option>
              ))}
            </select>
            <select aria-label={`Marker of ${name}`} value={text("marker")} onChange={(e) => set(c, "marker", e.target.value)}>
              {MARKERS.map(([v, t]) => (
                <option key={v} value={v}>
                  {t}
                </option>
              ))}
            </select>
            {(colouring === `${c.value}:${c.index ?? ""}` || text("color")) && (
              <input aria-label={`Colour of ${name}`} className="curve-colour" value={text("color")} placeholder={`${c.color} (style); e.g. C1, tab:red`} onChange={(e) => set(c, "color", e.target.value.trim())} />
            )}
          </div>
        );
      })}
      {drawn.length > SHOWN_AT_MOST && <p className="muted small">The first {SHOWN_AT_MOST} of {drawn.length} curves; the others: View as JSON (`lines`).</p>}
      <p className="muted small">Colour · legend name · line · marker. Empty: from the style. A colour as matplotlib writes it: <code>C1</code>, <code>tab:red</code>, <code>#D55E00</code>.</p>
      {onLegend && (
        <button className="link small" onClick={onLegend}>
          Legend: place and show → Style
        </button>
      )}
    </div>
  );
}

/** "N curves · M changed" for the section's title. */
export function curvesBadge(spec: PlotSpec | undefined): string | undefined {
  const n = spec?.drawn_curves?.length ?? 0;
  if (!n) return undefined;
  const m = (spec?.lines ?? []).length;
  return `${n} curve${n === 1 ? "" : "s"}${m ? ` · ${m} changed` : ""}`;
}
