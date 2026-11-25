// The Figure page's Annotations section (plan 20a §11.4, 20.20): a list of the plot's marks and
// matplotlib calls, ✎ to change a mark in a small form, × to remove one; Add buttons place a mark
// by clicking on the figure (Esc cancels); Edit as JSON… for anything else. Marks' positions are
// in the data's own unit (Hz, V), shown in the units the axes show.

import { useState } from "react";
import { applyOnEnter } from "./overlay";

import type { PlotSpec } from "./api";
import { toBase, toShown } from "./AxesRanges";

export type Annotation = Record<string, unknown>;

/** What Add places, and what the figure clicks give it. */
export interface Placing {
  mark: "vline" | "hline" | "span" | "text" | "arrow" | "letter";
  points: [number, number][];   // base units, the clicks so far
}

export const ADD: { mark: Placing["mark"]; text: string; clicks: number; hint: string }[] = [
  { mark: "vline", text: "│ line", clicks: 1, hint: "Click where the vertical line goes" },
  { mark: "hline", text: "─ line", clicks: 1, hint: "Click where the horizontal line goes" },
  { mark: "span", text: "▭ band", clicks: 2, hint: "Click the two edges of the band" },
  { mark: "text", text: "T text", clicks: 1, hint: "Click where the text goes" },
  { mark: "arrow", text: "→ arrow", clicks: 2, hint: "Click the point, then where its text goes" },
  { mark: "letter", text: "(a) letter", clicks: 0, hint: "" },
];

/** A mark made from the clicks (base units). */
export function markFrom(p: Placing): Annotation {
  const [a, b] = p.points;
  switch (p.mark) {
    case "vline":
      return { mark: "vline", x: a[0] };
    case "hline":
      return { mark: "hline", y: a[1] };
    case "span":
      return { mark: "span", x: [Math.min(a[0], b[0]), Math.max(a[0], b[0])] };
    case "text":
      return { mark: "text", x: a[0], y: a[1], text: "text" };
    case "arrow":
      return { mark: "arrow", x: a[0], y: a[1], text_x: b[0], text_y: b[1], text: "text" };
    case "letter":
      return { mark: "letter", text: "(a)" };
  }
}

function fmt(v: unknown, f: number | undefined, unit: string | undefined): string {
  if (typeof v !== "number") return String(v);
  const n = f ? toShown(v, f) : v;
  return `${Number(n.toPrecision(6))}${unit ? ` ${unit}` : ""}`;
}

/** One line telling what an annotation is, in the units shown. */
export function describe(a: Annotation, shown: PlotSpec["shown"]): string {
  const sx = shown?.x;
  const sy = shown?.y;
  const x = (v: unknown) => fmt(v, sx?.factor, sx?.unit);
  const y = (v: unknown) => fmt(v, sy?.factor, sy?.unit);
  switch (a.mark) {
    case "vline":
      return `│ line at x = ${x(a.x)}`;
    case "hline":
      return `─ line at y = ${y(a.y)}`;
    case "span":
      return Array.isArray(a.x) ? `▭ band x ${x(a.x[0])} – ${x(a.x[1])}` : Array.isArray(a.y) ? `▭ band y ${y(a.y[0])} – ${y(a.y[1])}` : "▭ band";
    case "text":
      return `T "${a.text}" at ${x(a.x)}, ${y(a.y)}`;
    case "arrow":
      return `→ "${a.text}" with arrow at ${x(a.x)}, ${y(a.y)}`;
    case "letter":
      return `(a) letter "${a.text}"`;
  }
  const name = String(a.method ?? a.patch ?? "?");
  const args = Array.isArray(a.args) ? a.args.map((v) => JSON.stringify(v)).join(", ") : "";
  return `${a.on && a.on !== "axes" ? `${a.on}.` : ""}${name}(${args.length > 40 ? `${args.slice(0, 40)}…` : args})`;
}

// The fields of each mark in the edit form: [key, label, axis whose units it is in (or text)]
const FIELDS: Record<string, [string, string, "x" | "y" | "text"][]> = {
  vline: [["x", "x", "x"], ["label", "Legend name", "text"], ["color", "Colour", "text"]],
  hline: [["y", "y", "y"], ["label", "Legend name", "text"], ["color", "Colour", "text"]],
  span: [["color", "Colour", "text"], ["label", "Legend name", "text"]],
  text: [["text", "Text", "text"], ["x", "x", "x"], ["y", "y", "y"], ["color", "Colour", "text"]],
  arrow: [["text", "Text", "text"], ["x", "Point x", "x"], ["y", "Point y", "y"], ["text_x", "Text x", "x"], ["text_y", "Text y", "y"], ["color", "Colour", "text"]],
  letter: [["text", "Text", "text"]],
};

function MarkForm({ item, shown, onChange }: { item: Annotation; shown: PlotSpec["shown"]; onChange: (a: Annotation) => void }) {
  const fields = FIELDS[String(item.mark)] ?? [];
  return (
    <div className="mark-form">
      {fields.map(([key, label, axis]) => {
        const s = axis === "text" ? undefined : shown?.[axis];
        const v = item[key];
        const value = typeof v === "number" ? String(s ? toShown(v, s.factor) : v) : typeof v === "string" ? v : "";
        return (
          <label key={key} className="field">
            <span>
              {label}
              {s?.unit ? ` (${s.unit})` : ""}
            </span>
            <input
              defaultValue={value}
              onBlur={(e) => {
                const t = e.target.value;
                if (axis === "text") {
                  const next = { ...item };
                  if (t === "" && key !== "text") delete next[key];
                  else next[key] = t;
                  onChange(next);
                } else {
                  const n = toBase(t, s?.factor ?? 1);
                  if (n !== null && !Number.isNaN(n)) onChange({ ...item, [key]: n });
                  else e.target.value = value;
                }
              }}
              onKeyDown={(e) => e.key === "Enter" && applyOnEnter(e)}
            />
          </label>
        );
      })}
    </div>
  );
}

interface Props {
  spec: PlotSpec;
  update: (p: PlotSpec) => void;
  placing: Placing | null;
  onPlace: (p: Placing | null) => void;
  onJson: () => void;
  /** Whether the figure takes clicks (a 2D plot with a known frame). */
  canPlace: boolean;
}

export function AnnotationsSection({ spec, update, placing, onPlace, onJson, canPlace }: Props) {
  const items = (spec.annotations ?? []) as Annotation[];
  const [editing, setEditing] = useState<number | null>(null);
  const set = (next: Annotation[]) => update({ annotations: next.length ? (next as PlotSpec["annotations"]) : undefined });
  const now = placing ? ADD.find((a) => a.mark === placing.mark) : null;
  return (
    <div className="annotations">
      {items.length > 0 && (
        <ul className="annotation-list" aria-label="Annotations">
          {items.map((a, i) => (
            <li key={i}>
              <div className="annotation-row">
                <span className="annotation-text" title={JSON.stringify(a)}>
                  {describe(a, spec.shown)}
                </span>
                <button
                  className="icon subtle"
                  aria-label={`Change ${describe(a, spec.shown)}`}
                  title={a.mark ? "Change it" : "A matplotlib call: change it as JSON"}
                  onClick={() => (a.mark ? setEditing(editing === i ? null : i) : onJson())}
                >
                  ✎
                </button>
                <button className="icon subtle" aria-label={`Remove ${describe(a, spec.shown)}`} title="Remove it" onClick={() => set(items.filter((_, j) => j !== i))}>
                  ×
                </button>
              </div>
              {editing === i && a.mark !== undefined && <MarkForm item={a} shown={spec.shown} onChange={(n) => set(items.map((x, j) => (j === i ? n : x)))} />}
            </li>
          ))}
        </ul>
      )}
      {now ? (
        <div className="notice-bar placing" role="status">
          <span>
            {now.hint}
            {now.clicks > 1 ? ` (${placing!.points.length + 1} of ${now.clicks})` : ""}.
          </span>
          <button onClick={() => onPlace(null)}>Cancel (Esc)</button>
        </div>
      ) : (
        <div className="add-marks">
          <span className="muted small">Add, then click on the figure:</span>
          {ADD.map((a) => (
            <button
              key={a.mark}
              disabled={a.clicks > 0 && !canPlace}
              title={a.clicks > 0 && !canPlace ? "Marks can't be placed by clicking on this plot type: add them with Edit as JSON…" : a.hint || "A panel letter, top left"}
              onClick={() => (a.clicks === 0 ? set([...items, markFrom({ mark: a.mark, points: [] })]) : onPlace({ mark: a.mark, points: [] }))}
            >
              {a.text}
            </button>
          ))}
        </div>
      )}
      <div className="row">
        <span className="muted small">More: any matplotlib call</span>
        <span className="spacer" />
        <button className="link" onClick={onJson}>
          Edit as JSON…
        </button>
      </div>
    </div>
  );
}
