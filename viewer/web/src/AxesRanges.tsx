// Limits and ticks of the Figure page's Axes section (plan 20a §12, 20.20): typed and shown in the
// units the axes show (GHz, mV …), stored in the plotted base unit (Hz, V: `limits`, `ticks`), so a
// saved range means the same whatever prefix the data or the style gives the axis. Each row says
// where its range comes from: automatic, a quantity's fixed scale (the style), or this plot.

import { useState } from "react";

import type { PlotSpec } from "./api";

type Range = [number | null, number | null];

const NAMES: Record<string, string> = { x: "x", y: "y", right: "right", color: "colour" };

/** A number as shown: base × factor, without float noise (7e9 × 1e-9 = 7, not 6.999999999). */
export function toShown(v: number, factor: number): number {
  return Number((v * factor).toPrecision(12));
}

/** A typed number (shown units) in the base unit, or null for empty; NaN when it isn't a number. */
export function toBase(text: string, factor: number): number | null {
  const t = text.trim().replace("−", "-");
  if (!t) return null;
  const n = Number(t);
  return Number.isFinite(n) ? Number((n / factor).toPrecision(12)) : NaN;
}

type Ticks = NonNullable<PlotSpec["ticks"]>[string] | undefined;
/** A ticks setting's positions: `{at, labels}`, or the positions alone (F-1406: both are valid). */
export function tickAt(t: Ticks): number[] {
  return Array.isArray(t) ? t : t?.at ?? [];
}
function tickLabels(t: Ticks): string[] | undefined {
  return Array.isArray(t) ? undefined : t?.labels;
}

function Chip({ kind }: { kind: "this plot" | "fixed scale" | "automatic" }) {
  return <span className={`src-chip${kind === "this plot" ? " changed" : kind === "fixed scale" ? " fixed" : ""}`}>{kind}</span>;
}

/** One number of a range: typed freely, applied when it is a number (or empty) and you leave it. */
function Bound({ label, value, placeholder, onSet }: { label: string; value: number | null; placeholder: string; onSet: (v: string) => boolean }) {
  const [draft, setDraft] = useState<string | null>(null);
  const [bad, setBad] = useState(false);
  const text = draft ?? (value === null ? "" : String(value));
  const commit = () => {
    if (draft === null) return;
    if (onSet(draft)) {
      setDraft(null);
      setBad(false);
    } else setBad(true);
  };
  return (
    <input
      aria-label={label}
      inputMode="decimal"
      className={bad ? "bad" : undefined}
      title={bad ? "Type a number, or leave it empty for automatic" : undefined}
      value={text}
      placeholder={placeholder}
      onChange={(e) => setDraft(e.target.value)}
      onBlur={commit}
      onKeyDown={(e) => e.key === "Enter" && commit()}
    />
  );
}

export function AxesRanges({ spec, update }: { spec: PlotSpec; update: (p: PlotSpec) => void }) {
  const shown = spec.shown ?? {};
  const axes = ["x", "y", "right", "color"].filter((a) => shown[a]);
  if (!axes.length) return null;
  const limits = spec.limits ?? {};
  const ticks = spec.ticks ?? {};

  const setLimit = (axis: string, i: 0 | 1, text: string): boolean => {
    const s = shown[axis];
    const v = toBase(text, s.factor);
    if (Number.isNaN(v)) return false;
    const now: Range = [...(limits[axis] ?? [null, null])] as Range;
    now[i] = v;
    if (now[0] !== null && now[1] !== null && now[0] === now[1]) return false;
    const next = { ...limits };
    if (now[0] === null && now[1] === null) delete next[axis];
    else next[axis] = now;
    update({ limits: Object.keys(next).length ? next : undefined });
    return true;
  };

  const setTicks = (axis: string, text: string): boolean => {
    const s = shown[axis];
    const parts = text.split(/[,;\s]+/).filter(Boolean);
    const at = parts.map((p) => toBase(p, s.factor));
    if (at.some((v) => v === null || Number.isNaN(v))) return false;
    const next = { ...ticks };
    // the ticks' own texts stay while the positions are the same (F-1410)
    const labels = tickLabels(ticks[axis]);
    const same = labels && at.length === tickAt(ticks[axis]).length && at.every((v, i) => v === tickAt(ticks[axis])[i]);
    if (!at.length) delete next[axis];
    else next[axis] = same ? { at: at as number[], labels } : { at: at as number[] };
    update({ ticks: Object.keys(next).length ? next : undefined });
    return true;
  };

  return (
    <div className="axes-ranges">
      <div className="ranges-head">
        <strong>Limits</strong>
        <span className="muted small">in the units shown; empty: automatic</span>
      </div>
      {axes.map((a) => {
        const s = shown[a];
        const lim = limits[a];
        const fixed = s.fixed;
        const source = lim ? "this plot" : fixed ? "fixed scale" : "automatic";
        const ph = (i: 0 | 1) => (fixed && fixed[i] !== null ? String(toShown(fixed[i] as number, s.factor)) : "auto");
        return (
          <div key={a} className="range-row" role="group" aria-label={`Limits ${NAMES[a]}`}>
            <span className="range-name">
              {NAMES[a]}
              {s.unit && <span className="muted"> ({s.unit})</span>}
            </span>
            <Bound label={`${NAMES[a]} from`} value={lim?.[0] != null ? toShown(lim[0], s.factor) : null} placeholder={ph(0)} onSet={(t) => setLimit(a, 0, t)} />
            <span className="muted">–</span>
            <Bound label={`${NAMES[a]} to`} value={lim?.[1] != null ? toShown(lim[1], s.factor) : null} placeholder={ph(1)} onSet={(t) => setLimit(a, 1, t)} />
            <Chip kind={source} />
          </div>
        );
      })}
      <div className="ranges-head">
        <strong>Ticks</strong>
        <span className="muted small">at chosen values; how they are written and how many: Style</span>
      </div>
      {axes.map((a) => {
        const s = shown[a];
        const t = ticks[a];
        const texts = tickLabels(t);
        return (
          <div key={a} className="range-row ticks" role="group" aria-label={`Ticks ${NAMES[a]}`}>
            <span className="range-name">{NAMES[a]} at</span>
            <TicksInput label={`${NAMES[a]} ticks`} value={t ? tickAt(t).map((v) => toShown(v, s.factor)).join(", ") : ""} onSet={(text) => setTicks(a, text)} />
            <Chip kind={t ? "this plot" : "automatic"} />
            {texts && (
              <span className="muted small tick-texts" title="The ticks' own texts: they stay while the positions are the same; typing other positions drops them">
                written {texts.map((x) => `“${x}”`).join(", ")}
              </span>
            )}
          </div>
        );
      })}
    </div>
  );
}

function TicksInput({ label, value, onSet }: { label: string; value: string; onSet: (t: string) => boolean }) {
  const [draft, setDraft] = useState<string | null>(null);
  const [bad, setBad] = useState(false);
  const commit = () => {
    if (draft === null) return;
    if (onSet(draft)) {
      setDraft(null);
      setBad(false);
    } else setBad(true);
  };
  return (
    <input
      aria-label={label}
      className={bad ? "bad" : undefined}
      title={bad ? "Numbers separated by commas, e.g. -20, -10, 0" : undefined}
      value={draft ?? value}
      placeholder="automatic"
      onChange={(e) => setDraft(e.target.value)}
      onBlur={commit}
      onKeyDown={(e) => e.key === "Enter" && commit()}
    />
  );
}
