// Limits and ticks of the Figure page's Axes section (plan 20a §12, 20.20; plan 28a §6): typed and
// shown in the units the axes show (GHz, mV …), stored as the file's numbers (Hz, V) in
// matplotlib's settings: `axes.xlim`, `axes.xticks` (+ `xticklabels`), the right-hand axis'
// `right_axes.ylim` …, the colours' `mappable.clim` and `kwargs.colorbar.ticks`. So a saved range
// means the same whatever prefix the data or the style gives the axis. Each row says where its
// range comes from: automatic, a quantity's fixed scale (the style), or this plot.

import { useState } from "react";

import type { PlotSpec } from "./api";
import { unflatten, viewAt } from "./figureState";
import { usePlaces } from "./places";

type Range = [number | null, number | null];

const NAMES: Record<string, string> = { x: "x", y: "y", right: "right", color: "colour" };

/** Where each axis's limits, ticks and tick texts are stored (the view's paths). */
export const AXIS_PATHS: Record<string, { lim: string; ticks: string; labels: string | null }> = {
  x: { lim: "axes.xlim", ticks: "axes.xticks", labels: "axes.xticklabels" },
  y: { lim: "axes.ylim", ticks: "axes.yticks", labels: "axes.yticklabels" },
  right: { lim: "right_axes.ylim", ticks: "right_axes.yticks", labels: "right_axes.yticklabels" },
  color: { lim: "mappable.clim", ticks: "kwargs.colorbar.ticks", labels: null },
};

/** A patch of the view setting these paths (null: removed, the automatic value again). */
export function pathPatch(writes: Record<string, unknown>): PlotSpec {
  return unflatten<PlotSpec>(writes);
}

/** A number as shown: the file's number × factor (numbers shown per file number), without float
 *  noise (7e9 × 1e-9 = 7, not 6.999999999). */
export function toShown(v: number, factor: number): number {
  return Number((v * factor).toPrecision(12));
}

/** A typed number (shown units) as the file's number, or null for empty; NaN when it isn't a number. */
export function toBase(text: string, factor: number): number | null {
  const t = text.trim().replace("−", "-");
  if (!t) return null;
  const n = Number(t);
  return Number.isFinite(n) ? Number((n / factor).toPrecision(12)) : NaN;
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

const isRange = (v: unknown): v is Range => Array.isArray(v) && v.length === 2 && v.every((x) => x === null || typeof x === "number");
const isNumbers = (v: unknown): v is number[] => Array.isArray(v) && v.every((x) => typeof x === "number");
const isTexts = (v: unknown): v is string[] => Array.isArray(v) && v.every((x) => typeof x === "string");

/** "set by LBD for <type>: <why>" in place of a row's inputs: the plot type sets this itself. */
function SetByLbdRow({ name, label, texts }: { name: string; label: string; texts: string[] }) {
  return (
    <div className="range-row set-by-lbd-row" role="group" aria-label={label} data-set-by-lbd="">
      <span className="range-name">{name}</span>
      <span className="src-chip refused-chip">set by LBD</span>
      <small className="muted set-by-lbd">{texts.join("; ")}</small>
    </div>
  );
}

/** `lbdSets(path)`: what the plot type in view sets itself ("set by LBD for Matrix: …", from the
 *  catalogue's Kind.set_by_lbd); such a row shows that instead of inputs. */
export function AxesRanges({ spec, update, lbdSets = () => [] }: { spec: PlotSpec; update: (p: PlotSpec) => void; lbdSets?: (path: string) => string[] }) {
  const places = usePlaces();
  const shown = spec.shown ?? {};
  const axes = ["x", "y", "right", "color"].filter((a) => shown[a]);
  if (!axes.length) return null;

  const setLimit = (axis: string, i: 0 | 1, text: string): boolean => {
    const s = shown[axis];
    const v = toBase(text, s.factor);
    if (Number.isNaN(v)) return false;
    const was = viewAt(spec, AXIS_PATHS[axis].lim);
    const now: Range = isRange(was) ? [...was] : [null, null];
    now[i] = v;
    if (now[0] !== null && now[1] !== null && now[0] === now[1]) return false;
    update(pathPatch({ [AXIS_PATHS[axis].lim]: now[0] === null && now[1] === null ? null : now }));
    return true;
  };

  const setTicks = (axis: string, text: string): boolean => {
    const s = shown[axis];
    const { ticks: tPath, labels: lPath } = AXIS_PATHS[axis];
    const parts = text.split(/[,;\s]+/).filter(Boolean);
    const at = parts.map((p) => toBase(p, s.factor));
    if (at.some((v) => v === null || Number.isNaN(v))) return false;
    // the ticks' own texts stay while the positions are the same (F-1410); else they go with them
    const was = viewAt(spec, tPath);
    const same = isNumbers(was) && at.length === was.length && at.every((v, i) => v === was[i]);
    update(pathPatch({ [tPath]: at.length ? at : null, ...(lPath && !same ? { [lPath]: null } : {}) }));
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
        const typeSets = lbdSets(AXIS_PATHS[a].lim);
        if (typeSets.length) return <SetByLbdRow key={a} name={NAMES[a]} label={`Limits ${NAMES[a]}`} texts={typeSets} />;
        const stored = viewAt(spec, AXIS_PATHS[a].lim);
        const lim = isRange(stored) ? stored : undefined;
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
            {stored !== undefined && !lim && <small className="set-in-json">set in JSON: {JSON.stringify(stored)}</small>}
          </div>
        );
      })}
      <div className="ranges-head">
        <strong>Ticks</strong>
        <span className="muted small">at chosen values; how they are written and how many: Style</span>
      </div>
      {axes.map((a) => {
        const s = shown[a];
        const { ticks: tPath, labels: lPath } = AXIS_PATHS[a];
        const typeSets = lbdSets(tPath);
        if (typeSets.length) return <SetByLbdRow key={a} name={`${NAMES[a]} at`} label={`Ticks ${NAMES[a]}`} texts={typeSets} />;
        const t = viewAt(spec, tPath);
        const texts = lPath ? viewAt(spec, lPath) : undefined;
        return (
          <div key={a} className="range-row ticks" role="group" aria-label={`Ticks ${NAMES[a]}`}>
            <span className="range-name">{NAMES[a]} at</span>
            <TicksInput label={`${NAMES[a]} ticks`} value={isNumbers(t) ? t.map((v) => toShown(v, s.factor)).join(", ") : ""} onSet={(text) => setTicks(a, text)} />
            <Chip kind={t !== undefined ? "this plot" : "automatic"} />
            {isTexts(texts) && (
              <span className="muted small tick-texts" title="The ticks' own texts (whole: the unit isn't added): they stay while the positions are the same; typing other positions drops them">
                written {texts.map((x) => `“${x}”`).join(", ")}
              </span>
            )}
          </div>
        );
      })}
      {(places?.axis_formats.length ?? 0) > 1 && spec.kind && <AxisLabels spec={spec} axes={axes} formats={places?.axis_formats ?? []} update={update} />}
    </div>
  );
}

/** How each axis writes its numbers (plan 30, 0f: axis formats), stored as the plot type's
 *  `lbd.<kind>.axis_formats.<axis>`; LBD's own ("number", today's numbers with the unit prefix) is
 *  stored as nothing. Shown only when there is more than LBD's own to choose. */
function AxisLabels({ spec, axes, formats, update }: { spec: PlotSpec; axes: string[]; formats: { name: string; title: string }[]; update: (p: PlotSpec) => void }) {
  const OWN = "number";
  return (
    <>
      <div className="ranges-head">
        <strong>Labels</strong>
        <span className="muted small">how the tick numbers are written</span>
      </div>
      {axes.map((a) => {
        const path = `lbd.${spec.kind}.axis_formats.${a}`;
        const stored = viewAt(spec, path);
        const now = typeof stored === "string" ? stored : OWN;
        const known = formats.some((f) => f.name === now);
        return (
          <div key={a} className="range-row" role="group" aria-label={`Labels ${NAMES[a]}`}>
            <span className="range-name">{NAMES[a]}</span>
            <select aria-label={`${NAMES[a]} labels`} value={now} onChange={(e) => update(pathPatch({ [path]: e.target.value === OWN ? null : e.target.value }))}>
              {formats.map((f) => (
                <option key={f.name} value={f.name}>
                  {f.title}
                </option>
              ))}
              {!known && <option value={now}>{now} (not available here)</option>}
            </select>
            <Chip kind={now !== OWN ? "this plot" : "automatic"} />
          </div>
        );
      })}
    </>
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
