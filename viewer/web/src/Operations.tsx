import { KeyboardEvent, MouseEvent, useEffect, useRef, useState } from "react";
import { RemoveButton } from "./ui/buttons";
import { api, Op, OperationInfo, OpsInfo } from "./api";
import { ContextMenu, MenuAt, MenuEntry } from "./menu";
import { ShowInOutput } from "./OutputPanel";
import { pluginEntries } from "./plugins/pluginMenus";
import { usePlugins } from "./plugins/plugins";
import { SchemaForm } from "./SchemaForm";
import type { JsonObject } from "./api";
import type { SchemaNode } from "./jsonTools";

/**
 * The Operations section of the Explore view's side panel: a list of operations on the data as
 * shown (subtract the mean, d/dx, smoothing, between traces, FFT, histogram), in any order. The
 * server runs them (operations.py) and says per row whether each applied, or why not; one that
 * can't apply is red, and the plot shows the result of the ones above it. A switch turns them all
 * off to compare with the stored data. Explore only: remembered with the view, never in the file.
 *
 * Below the list, equations like Labber's: `x =`, `y =` (maps also `z =`), applied after the
 * operations, with a legend above them of what each name stands for (and in which stored unit).
 *
 * For complex values, a first group works on the complex numbers before the complex mode (dB,
 * phase …): electrical delay and rotation (each with Calculate, from the data between the cursors
 * or in view), auto-rotate, and the I/Q histogram (a map of counts; the last operation).
 *
 * Which operations there are, their names, tips, parameters' defaults and the ways they run come
 * from the server's one list (GET /api/operations, lbd.plot.operations): no copy here.
 *
 * Plugins' operations (plan 30, 3a) come after LBD's in that list and in + Add operation: a step
 * "<plugin id>:<name>" with its plugin, version and `params` (a form drawn from its JSON Schema).
 * The plugin runs it in its own process; a step whose plugin is off or missing stays in the list,
 * off, with why (`info.plugin_skipped`).
 */

interface Props {
  kind: string;
  /** The horizontal axis' name, and the traces' axis (a map's vertical axis, or one curve per …). */
  xLabel: string;
  tracesLabel: string | null;
  ops: Op[];
  on: boolean;
  info: OpsInfo | null;
  onChange: (ops: Op[]) => void;
  onOn: (on: boolean) => void;
  /** The plotted value is complex: the complex group is offered. */
  complexValues: boolean;
  calculate: (what: "delay" | "rotation", index: number) => Promise<number>;
  equations: { x?: string; y?: string; z?: string };
  onEquations: (e: { x?: string; y?: string; z?: string }) => void;
  /** No equations here (Matrix, Bars, Scatter …). Which operations: `info.offered`, from the server. */
  noEquations?: boolean;
}

/** Operations as menu entries: LBD's own, then the plugins' (a few as they are, more by plugin). */
function byPlugin(list: OperationInfo[], entry: (o: OperationInfo) => Exclude<MenuEntry, "-">): MenuEntry[] {
  const plugins = [...new Map(list.flatMap((o) => (o.plugin ? [[o.plugin.id, o.plugin] as const] : []))).values()];
  return [...list.filter((o) => !o.plugin).map(entry), ...pluginEntries(plugins.map((p) => ({ plugin: p, entries: list.filter((o) => o.plugin?.id === p.id).map(entry) })))];
}

/** The functions equations can use (equations.py FUNCTIONS, CONSTANTS), in groups for the legend. */
const EQ_GROUPS: [string, string[]][] = [
  ["Trigonometry", ["sin", "cos", "tan", "arcsin", "arccos", "arctan", "arctan2"]],
  ["Hyperbolic", ["sinh", "cosh", "tanh"]],
  ["Powers, logs", ["exp", "log", "log10", "log2", "sqrt"]],
  ["Complex", ["abs", "real", "imag", "angle", "conj"]],
  ["Rounding", ["floor", "ceil", "round", "clip"]],
  ["Per trace", ["mean", "median", "std", "min", "max"]],
  ["Constants", ["pi", "e"]],
];
const EQ_EXAMPLES = ["y - mean(y)", "20*log10(abs(z))", "x/1e9"];

// The one list (GET /api/operations), read once per page; `useOperations` asks for it.
let known: OperationInfo[] | null = null;
let loading: Promise<OperationInfo[]> | null = null;

export function loadOperations(): Promise<OperationInfo[]> {
  loading ??= api.operations().then(
    (r) => (known = r.operations),
    (e) => {
      loading = null; // asked again next time
      throw e;
    },
  );
  return loading;
}

// the plugins' list revision the operations were read at: their operations come and go with them
let seenRevision: number | undefined;

/** The list of operations (null until it arrives), and why it couldn't be read. */
export function useOperations(): { list: OperationInfo[] | null; error: string | null } {
  const { revision } = usePlugins();
  const [list, setList] = useState<OperationInfo[] | null>(known);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (seenRevision !== undefined && seenRevision !== revision) loading = null; // read again
    seenRevision = revision;
    let live = true;
    loadOperations()
      .then((l) => live && setList(l))
      .catch((e) => live && setError((e as Error).message));
    return () => {
      live = false;
    };
  }, [revision]);
  return { list, error };
}

/** An operation's name as the Processing list shows it (the dialogs name them the same way). */
export function operationTitle(op: string): string {
  return known?.find((k) => k.name === op)?.title ?? op;
}

/** A step's name when its operation isn't in the list (a plugin's that is off or missing). */
function stepTitle(o: Op, k: OperationInfo | undefined): string {
  if (k) return k.title;
  return o.plugin ? `${o.op.slice(o.op.indexOf(":") + 1)} (${o.plugin} ${o.version ?? ""})`.replace(" )", ")") : o.op;
}

/** A new step of operation `k`: its default way and parameters. */
function newStep(k: OperationInfo): Op {
  if (k.plugin) {
    // a plugin's: recorded with its plugin and version; its parameters start empty (their defaults);
    // one with random numbers gets its seed now, kept with the step so the same numbers come back
    const step: Op = k.input === "complex"
      ? { op: k.name, plugin: k.plugin.id, version: k.plugin.version, params: {}, input: "complex" }
      : { op: k.name, plugin: k.plugin.id, version: k.plugin.version, params: {}, along: k.along.includes("x") ? "x" : "traces" };
    if (k.random) step.seed = newSeed();
    return step;
  }
  const step: Op = { op: k.name, ...Object.fromEntries(k.params.map((p) => [p.name, p.default])) };
  if (k.group !== "complex") step.along = k.along.includes("x") ? "x" : "traces";
  return step;
}

/** A seed for a plugin's random numbers: a whole number below 2^53 (exact as a JSON number). */
export function newSeed(): number {
  const [hi, lo] = crypto.getRandomValues(new Uint32Array(2));
  return (hi % 2 ** 21) * 2 ** 32 + lo;
}

/** A parameter's range (for the number boxes), from the list. */
function range(k: OperationInfo | undefined, name: string, min: number, max: number): [number, number] {
  const p = k?.params.find((q) => q.name === name);
  return [p?.min ?? min, p?.max ?? max];
}

/** How many operations and equations that are on don't run on this plot type (20.15): shown in the
 * panel's note line and in the Processing section's title, so it is seen without opening it. */
/** The view settings that change the numbers shown (not only how they look): the operations
 *  switched on and the equations. One list for every place that must know (the range a zoom is
 *  checked against, Contrast's histogram; the server's own list: `crange._per_slice_settings`). */
export function numberSettings(s: { ops?: Op[]; ops_on?: boolean; equations?: { x?: string; y?: string; z?: string } }) {
  const ops = s.ops_on === false ? [] : (s.ops ?? []).filter((o) => o.on !== false);
  const eqs = Object.fromEntries(Object.entries(s.equations ?? {}).filter(([, v]) => !!v?.trim()));
  return { ops, equations: eqs };
}

/** Whether the view settings change the numbers shown (an operation on, an equation). */
export function changesNumbers(s: Parameters<typeof numberSettings>[0]): boolean {
  const n = numberSettings(s);
  return n.ops.length > 0 || Object.keys(n.equations).length > 0;
}

export function notApplied(ops: { on?: boolean }[] | undefined, opsOn: boolean | undefined, info: OpsInfo | null | undefined): number {
  if (!info || opsOn === false) return 0;
  const bad = (ops ?? []).filter((o, i) => o.on !== false && info.notes[i] != null && info.notes[i] !== "off").length;
  return bad + Object.values(info.equations ?? {}).filter((e) => e.error).length;
}


export default function Operations({ kind, xLabel, tracesLabel, ops, on, info, onChange, onOn, complexValues, calculate, equations, onEquations, noEquations }: Props) {
  const { list, error } = useOperations();
  const byOp = new Map((list ?? []).map((k) => [k.name, k]));
  // (a plugin's step on the complex values says so itself: it stays in its place when its plugin is off)
  const isComplex = (o: Op) => byOp.get(o.op)?.group === "complex" || o.input === "complex";
  const COMPLEX = (list ?? []).filter((k) => k.group === "complex");
  const KINDS = (list ?? []).filter((k) => k.group !== "complex");
  // the operations this plot type offers (operations.OFFERED on the server, 16.50); until the
  // first answer, none
  const offered = new Set(info?.offered ?? []);
  const [menu, setMenu] = useState<MenuAt | null>(null);
  const [calcNote, setCalcNote] = useState<{ i: number; text: string } | null>(null);
  const runCalc = (i: number, what: "delay" | "rotation") => {
    setCalcNote(null);
    calculate(what, i)
      .then((v) => set(i, what === "delay" ? { tau: v } : { phi: v }))
      .catch((e) => setCalcNote({ i, text: (e as Error).message }));
  };
  const alongText = (a: "x" | "traces") => (a === "x" ? `along ${xLabel}` : kind === "heatmap" ? `along ${tracesLabel}` : `across ${tracesLabel ?? "traces"}`);
  const set = (i: number, patch: Partial<Op>) => onChange(ops.map((o, j) => (j === i ? { ...o, ...patch } : o)));
  const move = (i: number, by: number) => {
    const next = [...ops];
    [next[i], next[i + by]] = [next[i + by], next[i]];
    onChange(next);
  };
  const add = (e: MouseEvent) => {
    const r = (e.currentTarget as HTMLElement).getBoundingClientRect();
    const firstReal = ops.findIndex((o) => !isComplex(o));
    // LBD's complex operations, then the plugins' on the plot types they are offered on
    const complexOffered = [
      ...COMPLEX.filter((c) => !c.plugin && offered.has(c.name)),
      ...(info?.none_here ? [] : COMPLEX.filter((c) => c.plugin && c.kinds.includes(kind))),
    ];
    const complexItems: MenuEntry[] = complexValues && complexOffered.length
      ? [
          ...byPlugin(complexOffered, (c) => ({
            label: c.title,
            disabled: c.name === "iq_histogram" && ops.some((o) => o.op === "iq_histogram"),
            onClick: () => {
              // on the complex values: after the complex ones, before the others
              const op = newStep(c);
              const at = firstReal < 0 ? ops.length : firstReal;
              onChange([...ops.slice(0, at), op, ...ops.slice(at)]);
            },
          })),
          "-" as const,
        ]
      : [];
    const entry = (k: OperationInfo) => ({
      label: k.title,
      disabled: !tracesLabel && !k.along.includes("x"), // across traces needs several traces
      onClick: () => onChange([...ops, newStep(k)]),
    });
    // plugins' operations after LBD's own, on the plot types they are offered on
    const mine = KINDS.filter((k) => !k.plugin && offered.has(k.name)).map(entry);
    const theirs = info?.none_here ? [] : byPlugin(KINDS.filter((k) => k.plugin && k.kinds.includes(kind)), entry);
    const items: MenuEntry[] = [...complexItems, ...mine, ...(mine.length && theirs.length ? ["-" as const] : []), ...theirs];
    setMenu({ x: r.left, y: r.bottom, items });
  };

  return (
    <fieldset className="field operations">
      <legend>
        Operations{" "}
        {ops.length > 0 && (
          <label className="check inline" title="Off: the stored data again (the list is kept)">
            <input type="checkbox" checked={on} onChange={(e) => onOn(e.target.checked)} /> on
          </label>
        )}
      </legend>
      {info?.none_here && ops.length > 0 && <p className="ops-none-here small" role="note">{info.none_here}</p>}
      {ops.length === 0 && <p className="muted small" title="Operations change only what Explore shows; never the file">None: the stored data.</p>}
      {error && <div className="field-error">The list of operations couldn't be read: {error}. Reload the page to try again.</div>}
      {list && <ol className="op-list">
        {ops.map((o, i) => {
          if (isComplex(o)) {
            const c = byOp.get(o.op);
            const title = stepTitle(o, c);
            const [iqMin, iqMax] = range(c, "bins", 2, 2000);
            const note = info?.notes[i] ?? null;
            const skipped = !!o.plugin && (info?.plugin_skipped ?? []).includes(i);  // its plugin off or missing
            const bad = on && note !== null && note !== "off" && !skipped;
            const failed = info?.plugin_failures?.[String(i)];
            const lastComplex = i + 1 >= ops.length || !isComplex(ops[i + 1]);
            return (
              <li key={i} className={"complex" + (bad ? " bad" : o.on === false || !on || skipped ? " off" : "")}>
                <div className="op-row">
                  <input type="checkbox" checked={o.on !== false} onChange={(e) => set(i, { on: e.target.checked })} aria-label={`${title} on`} />
                  <span className="op-name" title={c?.tip}>
                    {title}
                    {c?.plugin && <span className="muted small"> ({c.plugin.name})</span>}
                  </span>
                  <span className="op-buttons">
                    <button className="link" disabled={i === 0} onClick={() => move(i, -1)} aria-label="Move up">
                      ▲
                    </button>
                    <button className="link" disabled={lastComplex} onClick={() => move(i, 1)} aria-label="Move down">
                      ▼
                    </button>
                    <RemoveButton what={title} onClick={() => onChange(ops.filter((_, j) => j !== i))} />
                  </span>
                </div>
                {c?.plugin && c.parameters && Object.keys(c.parameters).length > 0 && (
                  <SchemaForm
                    schema={{ type: "object", properties: c.parameters } as SchemaNode}
                    value={(o.params ?? {}) as JsonObject}
                    onChange={(v) => set(i, { params: v })}
                    label={title}
                  />
                )}
                <div className="op-settings">
                  {o.op === "delay" && (
                    <>
                      <label className="small">
                        τ{" "}
                        <NumberBox value={(o.tau ?? 0) * 1e9} label="Delay in ns" onSet={(v) => set(i, { tau: v * 1e-9 })} /> ns
                      </label>
                      <button onClick={() => runCalc(i, "delay")} title="From the phase between the cursors (else in view)">
                        Calculate
                      </button>
                    </>
                  )}
                  {o.op === "rotation" && (
                    <>
                      <label className="small">
                        φ <NumberBox value={o.phi ?? 0} label="Rotation in degrees" onSet={(v) => set(i, { phi: v })} /> °
                      </label>
                      <button onClick={() => runCalc(i, "rotation")} title="From the I/Q points between the cursors (else in view)">
                        Calculate
                      </button>
                    </>
                  )}
                  {o.op === "iq_histogram" && (
                    <label className="small">
                      <input
                        type="number"
                        min={iqMin}
                        max={iqMax}
                        value={o.bins ?? 100}
                        aria-label="I/Q histogram: bins"
                        onChange={(e) => set(i, { bins: Math.min(iqMax, Math.max(iqMin, Math.round(Number(e.target.value) || iqMin))) })}
                      />{" "}
                      bins each way
                    </label>
                  )}
                  <span className="muted small">on the complex values</span>
                  {o.seed !== undefined && (
                    <span className="muted small" title="Its random numbers are made from this seed, so the same ones come back">
                      seed {o.seed}
                    </span>
                  )}
                </div>
                {calcNote?.i === i && <div className="field-error">{calcNote.text}</div>}
                {bad && (
                  <div className="field-error">
                    {note} {failed && <ShowInOutput error={{ plugin: { id: failed.plugin, call: failed.call } }} />}
                  </div>
                )}
                {skipped && on && o.on !== false && <div className="muted small" role="note">{note}</div>}
              </li>
            );
          }
          const k = byOp.get(o.op);
          const [binsMin, binsMax] = range(k, "bins", 2, 10000);
          const note = info?.notes[i] ?? null;
          const skipped = !!o.plugin && (info?.plugin_skipped ?? []).includes(i);  // its plugin off or missing
          const bad = on && note !== null && note !== "off" && !skipped;
          const failed = info?.plugin_failures?.[String(i)];
          const title = stepTitle(o, k);
          return (
            <li key={i} className={bad ? "bad" : o.on === false || !on || skipped ? "off" : ""}>
              <div className="op-row">
                <input type="checkbox" checked={o.on !== false} onChange={(e) => set(i, { on: e.target.checked })} aria-label={`${title} on`} />
                <span className="op-name" title={k?.tip}>
                  {title}
                  {k?.plugin && <span className="muted small"> ({k.plugin.name})</span>}
                </span>
                <span className="op-buttons">
                  <button className="link" disabled={i === 0 || isComplex(ops[i - 1])} onClick={() => move(i, -1)} aria-label="Move up">
                    ▲
                  </button>
                  <button className="link" disabled={i === ops.length - 1} onClick={() => move(i, 1)} aria-label="Move down">
                    ▼
                  </button>
                  <RemoveButton what={title} onClick={() => onChange(ops.filter((_, j) => j !== i))} />
                </span>
              </div>
              {k?.plugin && k.parameters && Object.keys(k.parameters).length > 0 && (
                <SchemaForm
                  schema={{ type: "object", properties: k.parameters } as SchemaNode}
                  value={(o.params ?? {}) as JsonObject}
                  onChange={(v) => set(i, { params: v })}
                  label={title}
                />
              )}
              <div className="op-settings">
                {k && k.along.length > 1 && tracesLabel ? (
                  <select aria-label={`${k.title}: along`} value={o.along ?? "x"} onChange={(e) => set(i, { along: e.target.value as "x" | "traces" })}>
                    {k.along.map((a) => (
                      <option key={a} value={a}>
                        {alongText(a)}
                      </option>
                    ))}
                  </select>
                ) : (
                  <span className="muted small">{alongText(o.along ?? k?.along[0] ?? "x")}</span>
                )}
                {o.seed !== undefined && (
                  <span className="muted small" title="Its random numbers are made from this seed, so the same ones come back">
                    seed {o.seed}
                  </span>
                )}
                {o.op === "smooth" && (
                  <select aria-label="Smooth: method" value={o.method ?? "mean"} onChange={(e) => {
                    const method = e.target.value as Op["method"];
                    const n = o.n ?? 5;
                    set(i, method === "median" && n % 2 === 0 ? { method, n: n + 1 } : { method });   // a median needs an odd window
                  }}>
                    <option value="mean">running mean</option>
                    <option value="gaussian">Gaussian</option>
                    <option value="median">median</option>
                  </select>
                )}
                {o.op === "smooth" && (o.method ?? "mean") !== "gaussian" && (
                  <label className="small" title={o.method === "median" ? "An odd number: the median of each window" : undefined}>
                    over <PointsBox value={o.n ?? 5} odd={o.method === "median"} onSet={(n) => set(i, { n })} /> points
                  </label>
                )}
                {o.op === "smooth" && o.method === "gaussian" && (
                  <label className="small" title="The Gaussian's width in points (it reaches ±3σ)">
                    σ <NumberBox value={o.sigma ?? 2} label="Smooth: σ in points" onSet={(v) => set(i, { sigma: v })} /> points
                  </label>
                )}
                {o.op === "histogram" && (
                  <label className="small">
                    <input
                      type="number"
                      min={binsMin}
                      max={binsMax}
                      value={o.bins ?? 50}
                      aria-label="Histogram: bins"
                      onChange={(e) => set(i, { bins: Math.min(binsMax, Math.max(binsMin, Math.round(Number(e.target.value) || binsMin))) })}
                    />{" "}
                    bins
                  </label>
                )}
              </div>
              {bad && (
                <div className="field-error">
                  {note} {failed && <ShowInOutput error={{ plugin: { id: failed.plugin, call: failed.call } }} />}
                </div>
              )}
              {skipped && on && o.on !== false && <div className="muted small" role="note">{note}</div>}
            </li>
          );
        })}
      </ol>}
      <button onClick={add} disabled={!list} title={list ? undefined : "Reading the list of operations"}>+ Add operation ▾</button>
      {!noEquations && (
        <Equations
          kind={kind}
          equations={equations}
          info={info}
          on={on}
          onChange={onEquations}
        />
      )}
      {on && info?.shows && (
        <div className="small">
          The plot shows <strong>{info.shows}</strong>
          {info.unit ? ` in ${info.unit}` : ""}
          {info.one_to_one === false && <span className="muted"> (no longer stored points: cursors read the shown values only)</span>}.
        </div>
      )}
      {menu && <ContextMenu menu={menu} onClose={() => setMenu(null)} />}
    </fieldset>
  );
}

/** A number typed in a box, applied on Enter or when leaving it; a wrong entry says so. */
function NumberBox({ value, label, onSet }: { value: number; label: string; onSet: (v: number) => void }) {
  const shown = Number(value.toPrecision(7)).toString();
  const [text, setText] = useState(shown);
  const [bad, setBad] = useState(false);
  useEffect(() => {
    setText(shown);
    setBad(false);
  }, [shown]);
  const apply = () => {
    const v = Number(text.trim().replace("−", "-"));
    if (text.trim() === "" || !Number.isFinite(v)) return setBad(true);
    setBad(false);
    if (v !== value) onSet(v);
  };
  return (
    <input
      className="op-number"
      value={text}
      aria-label={label}
      aria-invalid={bad}
      title={bad ? "Not a number" : undefined}
      onChange={(e) => setText(e.target.value)}
      onBlur={apply}
      onKeyDown={(e: KeyboardEvent) => e.key === "Enter" && apply()}
    />
  );
}

/** The number of points to smooth over. Typing is free (e.g. "1" on the way to "15"); a whole
 * number ≥ 2 (odd for a median) applies as it is typed, anything else says why when leaving the
 * box. The arrows step through allowed numbers only. */
function PointsBox({ value, odd, onSet }: { value: number; odd: boolean; onSet: (n: number) => void }) {
  const [text, setText] = useState(String(value));
  const [bad, setBad] = useState<string | null>(null);
  useEffect(() => {
    setText(String(value));
    setBad(null);
  }, [value]);
  const why = (t: string) => {
    const n = Number(t.trim());
    if (!Number.isInteger(n) || n < 2) return "A whole number of points, 2 or more";
    if (odd && n % 2 === 0) return "An odd number: the median of each window";
    return null;
  };
  return (
    <>
    <input
      type="number"
      className="op-number"
      min={odd ? 3 : 2}
      step={odd ? 2 : 1}
      value={text}
      aria-label="Smooth: points"
      aria-invalid={!!bad}
      title={bad ?? (odd ? "An odd number: the median of each window" : undefined)}
      onChange={(e) => {
        setText(e.target.value);
        if (!why(e.target.value)) {
          setBad(null);
          onSet(Number(e.target.value));
        }
      }}
      onBlur={() => setBad(why(text))}
      onKeyDown={(e: KeyboardEvent) => e.key === "Enter" && setBad(why(text))}
    />
    {bad && <span className="field-error"> {bad}</span>}
    </>
  );
}

/** The equation fields, after the operations, with the legend of names above them. */
function Equations({ kind, equations, info, on, onChange }: {
  kind: string;
  equations: { x?: string; y?: string; z?: string };
  info: OpsInfo | null;
  on: boolean;
  onChange: (e: { x?: string; y?: string; z?: string }) => void;
}) {
  const fields = (kind === "heatmap" ? ["x", "y", "z"] : ["x", "y"]) as ("x" | "y" | "z")[];
  const names = info?.names ?? [];
  const main = names.filter((n) => fields.includes(n.name as "x" | "y" | "z"));
  const others = names.filter((n) => !fields.includes(n.name as "x" | "y" | "z"));
  const used = Object.values(equations).some(Boolean);
  // a click on a name, function or example puts it into the equation box used last (at its caret)
  const last = useRef<string>(fields[fields.length - 1]);
  const [request, setRequest] = useState<{ field: string; text: string; n: number } | null>(null);
  const insert = (text: string) => setRequest((r) => ({ field: last.current, text, n: (r?.n ?? 0) + 1 }));
  return (
    <details className="equations" open={used || undefined}>
      <summary className="eq-title">Equations (after the operations){used ? "" : ": none"}</summary>
      <details className="eq-names">
        <summary className="small">Names and functions</summary>
        <div className="eq-legend small" aria-label="What the names stand for">
          {info?.names_note && <div className="muted eq-wide">{info.names_note}</div>}
          {main.length > 0 && <div className="eq-head">Names</div>}
          {main.map((n) => (
            <div key={n.name} className="eq-row">
              <button className="eq-word" title="Put it into the equation" onClick={() => insert(n.name)}>
                <code>{n.name}</code>
              </button>
              <span>= {n.means}</span>
            </div>
          ))}
          {others.length > 0 && (
            <div className="eq-row eq-others">
              <span className="muted">From the file</span>
              <span>
                {others.map((n) => (
                  <button key={n.name} className="eq-word" title={`${n.name} = ${n.means}`} onClick={() => insert(n.name)}>
                    <code>{n.name}</code>
                  </button>
                ))}
              </span>
            </div>
          )}
          {main.length > 0 && <div className="muted eq-wide">Numbers are in the stored units (Hz, not GHz).</div>}
          <div className="eq-head">Functions</div>
          {EQ_GROUPS.map(([group, words]) => (
            <div key={group} className="eq-row">
              <span className="muted">{group}</span>
              <span>
                {words.map((w) => (
                  <button key={w} className="eq-word" title="Put it into the equation" onClick={() => insert(group === "Constants" ? w : `${w}(`)}>
                    <code>{w}</code>
                  </button>
                ))}
                {group === "Per trace" && <span className="muted"> one number per trace</span>}
              </span>
            </div>
          ))}
          <div className="eq-row">
            <span className="eq-head">Examples</span>
            <span>
              {EQ_EXAMPLES.map((w) => (
                <button key={w} className="eq-word" title="Put it into the equation" onClick={() => insert(w)}>
                  <code>{w}</code>
                </button>
              ))}
            </span>
          </div>
        </div>
      </details>
      {fields.map((f) => {
        const st = info?.equations?.[f];
        return (
          <EquationBox
            key={f}
            field={f}
            value={equations[f] ?? ""}
            error={on ? st?.error : undefined}
            note={on ? st?.note : undefined}
            onFocus={() => (last.current = f)}
            insert={request?.field === f ? request : null}
            onSet={(v) => {
              const next = { ...equations, [f]: v || undefined };
              onChange(next);
            }}
          />
        );
      })}
    </details>
  );
}

function EquationBox({ field, value, error, note, onSet, onFocus, insert }: {
  field: string;
  value: string;
  error?: string;
  note?: string;
  onSet: (v: string) => void;
  onFocus: () => void;
  /** text to put in at the caret (a click in the legend); `n` tells requests apart */
  insert: { text: string; n: number } | null;
}) {
  const [text, setText] = useState(value);
  useEffect(() => setText(value), [value]);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const el = input.current;
    if (!insert || !el) return;
    const a = el.selectionStart ?? el.value.length, b = el.selectionEnd ?? a;
    const next = el.value.slice(0, a) + insert.text + el.value.slice(b);
    setText(next);
    el.focus();
    window.setTimeout(() => el.setSelectionRange(a + insert.text.length, a + insert.text.length), 0);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [insert?.n]);
  const apply = () => {
    if (text.trim() !== value) onSet(text.trim());
  };
  return (
    <div className={"eq-field" + (error ? " bad" : "")}>
      <label>
        <code>{field} =</code>
        <input
          ref={input}
          value={text}
          spellCheck={false}
          onFocus={onFocus}
          placeholder={`(none: ${field} as it is)`}
          aria-label={`Equation for ${field}`}
          aria-invalid={!!error}
          onChange={(e) => setText(e.target.value)}
          onBlur={apply}
          onKeyDown={(e: KeyboardEvent) => {
            if (e.key === "Enter") apply();
            if (e.key === "Escape") setText(value);
          }}
        />
      </label>
      {error && <div className="field-error">{error}</div>}
      {note && <div className="muted small">{note}</div>}
    </div>
  );
}
