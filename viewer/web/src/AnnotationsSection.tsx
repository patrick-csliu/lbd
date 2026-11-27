// The Figure page's Annotations section (plan 20a §11.4, 20.20; plan 28a §4, §6): the view's
// `calls`, matplotlib calls on the plot. A list of them, ✎ to change one in a small form (its
// positions and common arguments; every other argument stays, changed as JSON), × to remove one.
// The Add buttons write axvline, axhline, axvspan, axhspan and annotate calls, placed by clicking on
// the figure (Esc cancels), with their look in `kwargs` (the frame's colour as the style has it
// now, written into the call: D7). Positions are the file's numbers (Hz, V), shown in the units
// the axes show; Edit as JSON… for anything else.

import { useState } from "react";
import { applyOnEnter } from "./overlay";

import type { Json, JsonObject, PlotCall, PlotSpec } from "./api";
import { toBase, toShown } from "./AxesRanges";

/** What Add places, and what the figure clicks give it. */
export interface Placing {
  mark: "vline" | "hline" | "vspan" | "hspan" | "text" | "arrow" | "letter";
  points: [number, number][];   // the file's numbers, the clicks so far
  /** the look it gets (from the style when Add was clicked) */
  look: NewLook;
}

export const ADD: { mark: Placing["mark"]; text: string; clicks: number; hint: string }[] = [
  { mark: "vline", text: "│ line", clicks: 1, hint: "Click where the vertical line goes" },
  { mark: "hline", text: "─ line", clicks: 1, hint: "Click where the horizontal line goes" },
  { mark: "vspan", text: "▭ band", clicks: 2, hint: "Click the two edges of the band" },
  { mark: "hspan", text: "▬ band", clicks: 2, hint: "Click the bottom and top edges of the band" },
  { mark: "text", text: "T text", clicks: 1, hint: "Click where the text goes" },
  { mark: "arrow", text: "→ arrow", clicks: 2, hint: "Click the point, then where its text goes" },
  { mark: "letter", text: "(a) letter", clicks: 0, hint: "" },
];

/** The look a new call gets from the style as it is now (written into the call, D7). */
export interface NewLook {
  /** rcparams axes.edgecolor */
  frame: Json | undefined;
  /** rcparams axes.linewidth */
  frameWidth: Json | undefined;
}

/** The call made from the clicks (the file's numbers). */
export function callFrom(p: Placing): PlotCall {
  const look = p.look;
  const [a, b] = p.points;
  const color: JsonObject = look.frame !== undefined ? { color: look.frame } : {};
  switch (p.mark) {
    case "vline":
      return { method: "axvline", args: [a[0]], kwargs: { linestyle: ":", ...color } };
    case "hline":
      return { method: "axhline", args: [a[1]], kwargs: { linestyle: ":", ...color } };
    case "vspan":
      return { method: "axvspan", args: [Math.min(a[0], b[0]), Math.max(a[0], b[0])], kwargs: { alpha: 0.15, linewidth: 0, ...color } };
    case "hspan":
      return { method: "axhspan", args: [Math.min(a[1], b[1]), Math.max(a[1], b[1])], kwargs: { alpha: 0.15, linewidth: 0, ...color } };
    case "text":
      return { method: "annotate", args: ["text", [a[0], a[1]]] };
    case "arrow": {
      const width: JsonObject = look.frameWidth !== undefined ? { linewidth: look.frameWidth } : {};
      const arrow: JsonObject = { arrowstyle: "->", ...color, ...width };
      return { method: "annotate", args: ["text", [a[0], a[1]]], kwargs: { xytext: [b[0], b[1]], arrowprops: arrow } };
    }
    case "letter":
      return { method: "annotate", args: ["(a)", [0.02, 0.98]], kwargs: { xycoords: "axes fraction", va: "top", ha: "left", fontweight: "bold" } };
  }
}

type Shown = NonNullable<PlotSpec["shown"]>;

/** The shown axes a call's numbers are on: its horizontal and vertical one (the right-hand axis
 *  for a call on it), or none for an annotate placed in fractions of the axes. */
function axesOf(c: PlotCall, shown: Shown | undefined): { x?: Shown[string]; y?: Shown[string] } {
  const on = c.on ?? "axes";
  if (on !== "axes" && on !== "right_axes") return {};
  if (c.method === "annotate" && (c.kwargs?.xycoords ?? "data") !== "data") return {};
  return { x: shown?.x, y: on === "right_axes" ? shown?.right : shown?.y };
}

function fmt(v: unknown, s: Shown[string] | undefined): string {
  if (typeof v !== "number") return JSON.stringify(v);
  const n = s ? toShown(v, s.factor) : v;
  return `${Number(n.toPrecision(6))}${s?.unit ? ` ${s.unit}` : ""}`;
}

const isPoint = (v: unknown): v is [number, number] => Array.isArray(v) && v.length === 2 && v.every((x) => typeof x === "number");

/** One line telling what a call is, in the units shown. */
export function describe(c: PlotCall, shown: PlotSpec["shown"]): string {
  const { x, y } = axesOf(c, shown);
  const args = c.args ?? [];
  if (!c.patch && (c.on ?? "axes") !== "colorbar") {
    switch (c.method) {
      case "axvline":
        return `│ line at x = ${fmt(args[0], x)}`;
      case "axhline":
        return `─ line at y = ${fmt(args[0], y)}`;
      case "axvspan":
        return `▭ band x ${fmt(args[0], x)} – ${fmt(args[1], x)}`;
      case "axhspan":
        return `▬ band y ${fmt(args[0], y)} – ${fmt(args[1], y)}`;
      case "annotate": {
        const at = args[1];
        if ((c.kwargs?.xycoords ?? "data") !== "data") return `T "${String(args[0])}" (in parts of the plot)`;
        const where = isPoint(at) ? ` at ${fmt(at[0], x)}, ${fmt(at[1], y)}` : "";
        return `${c.kwargs?.arrowprops ? "→" : "T"} "${String(args[0])}"${c.kwargs?.arrowprops ? " with arrow" : ""}${where}`;
      }
    }
  }
  const name = String(c.method ?? c.patch ?? "?");
  const text = args.map((v) => JSON.stringify(v)).join(", ");
  return `${c.on && c.on !== "axes" ? `${c.on}.` : ""}${name}(${text.length > 40 ? `${text.slice(0, 40)}…` : text})`;
}

// The fields of the ✎ form, per method: where each is in the call and the axis whose units it is in
// (or text). `at`: ["args", i], ["args", i, j] (one number of a point) or ["kwargs", name].
type Field = { at: (string | number)[]; label: string; axis: "x" | "y" | "text" };
const LOOK: Field[] = [
  { at: ["kwargs", "label"], label: "Legend name", axis: "text" },
  { at: ["kwargs", "color"], label: "Colour", axis: "text" },
];
const FIELDS: Record<string, Field[]> = {
  axvline: [{ at: ["args", 0], label: "x", axis: "x" }, ...LOOK],
  axhline: [{ at: ["args", 0], label: "y", axis: "y" }, ...LOOK],
  axvspan: [{ at: ["args", 0], label: "x from", axis: "x" }, { at: ["args", 1], label: "x to", axis: "x" }, ...LOOK],
  axhspan: [{ at: ["args", 0], label: "y from", axis: "y" }, { at: ["args", 1], label: "y to", axis: "y" }, ...LOOK],
  annotate: [
    { at: ["args", 0], label: "Text", axis: "text" },
    { at: ["args", 1, 0], label: "Point x", axis: "x" },
    { at: ["args", 1, 1], label: "Point y", axis: "y" },
    { at: ["kwargs", "xytext", 0], label: "Text x", axis: "x" },
    { at: ["kwargs", "xytext", 1], label: "Text y", axis: "y" },
    { at: ["kwargs", "color"], label: "Colour", axis: "text" },
  ],
};

function getIn(v: unknown, at: (string | number)[]): unknown {
  let x = v;
  for (const k of at) {
    if (x === null || typeof x !== "object") return undefined;
    x = (x as Record<string | number, unknown>)[k];
  }
  return x;
}

function setIn(v: unknown, at: (string | number)[], value: unknown): unknown {
  if (!at.length) return value;
  const [k, ...rest] = at;
  const copy = Array.isArray(v) ? [...v] : { ...((v ?? {}) as Record<string, unknown>) };
  const next = setIn((copy as Record<string | number, unknown>)[k], rest, value);
  if (next === undefined && !Array.isArray(copy)) delete (copy as Record<string, unknown>)[k as string];
  else (copy as Record<string | number, unknown>)[k] = next;
  return copy;
}

/** The ✎ form's fields that this call has: an annotate's text position only with an arrow (or a
 *  text placed apart), and no positions for one placed in fractions of the plot. */
export function formFields(c: PlotCall): Field[] {
  if (c.patch || !c.method) return [];
  const fields = FIELDS[c.method] ?? [];
  if (c.method !== "annotate") return fields;
  if ((c.kwargs?.xycoords ?? "data") !== "data") return fields.filter((f) => f.axis === "text");
  return fields.filter((f) => f.at[1] !== "xytext" || getIn(c, ["kwargs", "xytext"]) !== undefined);
}

function CallForm({ item, shown, onChange }: { item: PlotCall; shown: PlotSpec["shown"]; onChange: (c: PlotCall) => void }) {
  const axes = axesOf(item, shown);
  return (
    <div className="mark-form">
      {formFields(item).map((f) => {
        const s = f.axis === "text" ? undefined : axes[f.axis];
        const v = getIn(item, f.at);
        const value = typeof v === "number" ? String(s ? toShown(v, s.factor) : v) : typeof v === "string" ? v : "";
        return (
          <label key={f.at.join(".")} className="field">
            <span>
              {f.label}
              {s?.unit ? ` (${s.unit})` : ""}
            </span>
            <input
              defaultValue={value}
              onBlur={(e) => {
                const t = e.target.value;
                if (f.axis === "text") {
                  // an emptied look argument goes (the style's again); the text itself stays a text
                  const keep = t !== "" || f.at[0] === "args";
                  onChange(setIn(item, f.at, keep ? t : undefined) as PlotCall);
                } else {
                  const n = toBase(t, s?.factor ?? 1);
                  if (n !== null && !Number.isNaN(n)) onChange(setIn(item, f.at, n) as PlotCall);
                  else e.target.value = value;
                }
              }}
              onKeyDown={(e) => e.key === "Enter" && applyOnEnter(e)}
            />
          </label>
        );
      })}
      <p className="muted small">Other arguments of this call: Edit as JSON…</p>
    </div>
  );
}

interface Props {
  spec: PlotSpec;
  update: (p: PlotSpec) => void;
  placing: Placing | null;
  onPlace: (p: Placing | null) => void;
  onJson: () => void;
  /** The look a new call gets (the style as drawn now). */
  look: NewLook;
  /** Whether the figure takes clicks (a 2D plot with a known frame). */
  canPlace: boolean;
}

export function AnnotationsSection({ spec, update, placing, onPlace, onJson, look, canPlace }: Props) {
  const items = spec.calls ?? [];
  const [editing, setEditing] = useState<number | null>(null);
  const set = (next: PlotCall[]) => update({ calls: next.length ? next : undefined });
  const now = placing ? ADD.find((a) => a.mark === placing.mark) : null;
  return (
    <div className="annotations">
      {items.length > 0 && (
        <ul className="annotation-list" aria-label="Annotations">
          {items.map((a, i) => {
            const text = describe(a, spec.shown);
            const form = formFields(a).length > 0;
            return (
              <li key={i}>
                <div className="annotation-row">
                  <span className="annotation-text" title={JSON.stringify(a)}>
                    {text}
                  </span>
                  <button
                    className="icon subtle"
                    aria-label={`Change ${text}`}
                    title={form ? "Change its position and look (every other argument: Edit as JSON…)" : "A matplotlib call: change it as JSON"}
                    onClick={() => (form ? setEditing(editing === i ? null : i) : onJson())}
                  >
                    ✎
                  </button>
                  <button className="icon subtle" aria-label={`Remove ${text}`} title="Remove it" onClick={() => set(items.filter((_, j) => j !== i))}>
                    ×
                  </button>
                </div>
                {editing === i && form && <CallForm item={a} shown={spec.shown} onChange={(n) => set(items.map((x, j) => (j === i ? n : x)))} />}
              </li>
            );
          })}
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
              title={a.clicks > 0 && !canPlace ? "Calls can't be placed by clicking on this plot type: add them with Edit as JSON…" : a.hint || "A panel letter, top left"}
              onClick={() => (a.clicks === 0 ? set([...items, callFrom({ mark: a.mark, points: [], look })]) : onPlace({ mark: a.mark, points: [], look }))}
            >
              {a.text}
            </button>
          ))}
        </div>
      )}
      <div className="row">
        <span className="muted small">More: any matplotlib call, in the file's numbers</span>
        <span className="spacer" />
        <button className="link" onClick={onJson}>
          Edit as JSON…
        </button>
      </div>
    </div>
  );
}
