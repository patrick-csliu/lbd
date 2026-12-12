// Explore → Processing → Analysis (plan 30, 3a): each analysis a plugin that is on offers for this
// plot type, its form drawn from its parameters (SchemaForm). Run sends what the panel shows (after
// its operations) to the plugin's own process, a row per trace as each is done: progress and Stop,
// an error per row (Show in Output), the results table (Copy, Save as .lbd: LBD writes the file,
// with where it came from), and the curves and marks drawn on the plot in the trace's colour.
// Without a plugin that offers one, nothing is shown here.
//
// Plan 35 §9: a run's values (numbers the plugin works out on the data's points) and its results
// are placed on the file's axes by the server: each opens as a panel of its own (the values'
// buttons, each result's Plot), a value with `over_data` is drawn dashed over the data, and Keep in
// file keeps them in the file's part for the plugin (asked first, as a plugin's results are). With
// sliders, a run can be made at every slider position, so its results hold every swept axis.

import { useEffect, useRef, useState } from "react";
import type { MouseEvent } from "react";

import { api, ApiError } from "../api";
import type { AnalysisPage, AnalysisRow, JsonObject, TabDrawn } from "../api";
import type { SchemaNode } from "../jsonTools";
import { ShowInOutput } from "../OutputPanel";
import { SchemaForm } from "../SchemaForm";
import { useToast } from "../toast";
import { columnSi } from "../units";
import { askProposals } from "./proposals";
import { ContextMenu } from "../menu";
import type { MenuEntry } from "../menu";
import { RemoveButton } from "../ui/buttons";
import { pluginEntries } from "./pluginMenus";
import { contributions, usePlugins } from "./plugins";
import type { AnalysisPart, Plugin } from "./plugins";

/** What the panel's plot gives an analysis (ExploreView's `actions.analysis`). */
export interface AnalysisLink {
  /** A request on the panel's session (opened again if it expired). */
  call: <T>(fn: (session: string) => Promise<T>) => Promise<T>;
  /** Where the view and cursors are (stored units): a range's or point's starting value. */
  context: () => { xlim: [number, number] | null; cursorsX: number[]; trace?: number };
  /** Draw a run's curves and marks on the plot (null: none). */
  show: (drawn: AnalysisDrawn | null) => void;
  /** Open a value as a panel of its own in this file's Explore tab (plan 35 §9). */
  openPanel?: (values: string[], kind?: string) => void;
  /** Draw an analysis tab's curves, contour lines and places (null: none); `start`: where a run would start. */
  showResults?: (drawn: (TabDrawn & { start: boolean }) | null) => void;
  /** A run made values for the file: the tab reads the file's value list again. */
  valuesMade?: () => Promise<void>;
}

/** A run's curves and marks, as the plot draws them. */
export interface AnalysisDrawn {
  kind: string;
  along: "x" | "traces";
  rows: AnalysisRow[];
}

/** The analysis last run in a panel (remembered with the panel, never in the file). */
export interface PanelAnalysis {
  plugin: string;
  version: string;
  name: string;
  params: JsonObject;
}

const POLL_MS = 300;

export function AnalysisPanel({ kind, link, remembered, onRemember, added, onAdded, positions = 1, selected }: {
  kind: string;
  link: AnalysisLink | null;
  remembered?: PanelAnalysis;
  onRemember: (a: PanelAnalysis) => void;
  /** The analyses this panel shows ("<plugin id>/<name>"): only those take room (F-3206). */
  added: string[];
  onAdded: (keys: string[]) => void;
  /** The panel's slider positions (more than 1: a run can be made at every one). */
  positions?: number;
  /** The row at cursor 1 (its trace, or a map's row): the curve whose named results are shown. */
  selected?: number;
}) {
  const { on, revision } = usePlugins();
  const offered = contributions(on, "analyses").filter(({ part }) => !part.tab && part.offered_on.includes(kind));
  const [drawnBy, setDrawnBy] = useState<string | null>(null);
  const [menu, setMenu] = useState<{ x: number; y: number; items: MenuEntry[] } | null>(null);
  const keyOf = (plugin: Plugin, part: AnalysisPart) => `${plugin.id}/${part.name}`;
  const openMenu = (e: MouseEvent) => {
    const r = (e.currentTarget as HTMLElement).getBoundingClientRect();
    const entry = ({ plugin, part }: (typeof offered)[number]) => ({
      label: part.title,
      title: part.help ?? undefined,
      disabled: added.includes(keyOf(plugin, part)),
      onClick: () => onAdded([...added, keyOf(plugin, part)]),
    });
    const ids = [...new Set(offered.map((o) => o.plugin.id))];
    // (one plugin: its analyses as they are; several: by plugin)
    const items = ids.length === 1 ? offered.map(entry) : pluginEntries(ids.map((id) => ({ plugin: offered.find((o) => o.plugin.id === id)!.plugin, entries: offered.filter((o) => o.plugin.id === id).map(entry) })));
    setMenu({ x: r.left, y: r.bottom, items });
  };
  const shown = offered.filter(({ plugin, part }) => added.includes(keyOf(plugin, part)));
  // (known once the list is read: revision -1 until then)
  const missing = remembered && revision >= 0 && !on.some((p) => p.id === remembered.plugin && p.parts.analyses.some((a) => a.name === remembered.name));
  if (offered.length === 0 && !missing) return null;
  return (
    <div className="plugin-analysis">
      <div className="plugin-analysis-head">
        <strong>Analysis</strong>
      </div>
      {missing && (
        <p className="muted small" role="note">
          The last analysis here, {remembered.name} of {remembered.plugin} {remembered.version}, isn't run: its plugin is off or not installed.
        </p>
      )}
      {shown.map(({ plugin, part }) => {
        const key = keyOf(plugin, part);
        return (
          <AnalysisCard
            key={key}
            plugin={plugin}
            part={part}
            link={link}
            positions={positions}
            selected={selected}
            start={remembered?.plugin === plugin.id && remembered.name === part.name ? remembered.params : undefined}
            drawn={drawnBy === key}
            onDrawn={(d) => {
              setDrawnBy(d ? key : null);
              link?.show(d);
            }}
            onRun={(params) => onRemember({ plugin: plugin.id, version: plugin.version, name: part.name, params })}
            onRemove={() => {
              if (drawnBy === key) {
                setDrawnBy(null);
                link?.show(null);
              }
              onAdded(added.filter((k) => k !== key));
            }}
          />
        );
      })}
      {offered.length > 0 && <button onClick={openMenu}>+ Add analysis ▾</button>}
      {menu && <ContextMenu menu={menu} onClose={() => setMenu(null)} />}
    </div>
  );
}

/** The parameters to send: what is set, and each range or point left empty from where its
 *  `x-lbd-default` says (the view, the cursors, cursor 1). */
function filled(part: AnalysisPart, values: JsonObject, ctx: ReturnType<AnalysisLink["context"]> | null): JsonObject {
  const out: JsonObject = { ...values };
  for (const [name, schema] of Object.entries(part.parameters)) {
    if (out[name] !== undefined || !ctx) continue;
    const how = schema["x-lbd-default"], what = schema["x-lbd-kind"];
    const xs = [...ctx.cursorsX].sort((a, b) => a - b);
    if (what === "range" && how === "view" && ctx.xlim) out[name] = [Math.min(...ctx.xlim), Math.max(...ctx.xlim)];
    else if (what === "range" && how === "cursors") {
      if (xs.length >= 2) out[name] = [xs[0], xs[xs.length - 1]];
      else if (ctx.xlim) out[name] = [Math.min(...ctx.xlim), Math.max(...ctx.xlim)];
    } else if (what === "point" && how === "cursor1" && ctx.cursorsX.length) out[name] = ctx.cursorsX[0];
  }
  return out;
}

function AnalysisCard({ plugin, part, link, positions, selected, start, drawn, onDrawn, onRun, onRemove }: {
  plugin: Plugin;
  part: AnalysisPart;
  link: AnalysisLink | null;
  positions: number;
  selected?: number;
  start?: JsonObject;
  drawn: boolean;
  onDrawn: (d: AnalysisDrawn | null) => void;
  onRun: (params: JsonObject) => void;
  onRemove: () => void;
}) {
  const toast = useToast();
  const [values, setValues] = useState<JsonObject>(start ?? {});
  const [run, setRun] = useState<AnalysisPage | null>(null);
  const [problem, setProblem] = useState<{ text: string; error: unknown } | null>(null);
  const [everywhere, setEverywhere] = useState(false);
  const live = useRef(true);
  const runId = useRef<number | null>(null);
  useEffect(() => {
    live.current = true;
    return () => {
      live.current = false;
    };
  }, []);

  // each new row drawn on the plot (this card's run only)
  const onDrawnRef = useRef(onDrawn);
  onDrawnRef.current = onDrawn;
  useEffect(() => {
    if (run && drawn) onDrawnRef.current({ kind: run.kind, along: run.along, rows: run.rows });
  }, [run, drawn]);

  const poll = async (first: AnalysisPage) => {
    let page = first;
    let rows = first.rows;
    // until it has ended and every row is here (a run that ended with more rows than one answer holds
    // sends the rest on asking: review 30e #10)
    while (live.current && runId.current === first.run && (page.state === "running" || rows.length < page.done)) {
      if (page.state === "running") await new Promise((r) => window.setTimeout(r, POLL_MS));
      if (!link || runId.current !== first.run) return;
      page = await link.call((id) => api.analysisPage(id, first.run, rows.length));
      rows = [...rows, ...page.rows];
      if (live.current && runId.current === first.run) setRun({ ...page, rows });
      if (page.state !== "running" && page.rows.length === 0) break; // nothing more to fetch
    }
    // its values and results on the file's axes: the tab lists them (for the panels they open)
    if (live.current && runId.current === first.run && page.made?.length) await link?.valuesMade?.();
  };

  const runIt = () => {
    if (!link) return;
    const ctx = link.context();
    const params = filled(part, values, ctx);
    setProblem(null);
    onRun(values);
    link
      .call((id) =>
        api.analysisStart(id, {
          plugin: plugin.id,
          name: part.name,
          params,
          ...(ctx.trace !== undefined ? { trace: ctx.trace } : {}),
          ...(everywhere && positions > 1 ? { over: "all" as const } : {}),
        }),
      )
      .then((page) => {
        runId.current = page.run;
        setRun(page);
        onDrawn({ kind: page.kind, along: page.along, rows: page.rows });
        return poll(page);
      })
      .catch((e) => live.current && setProblem({ text: e instanceof Error ? e.message : String(e), error: e }));
  };

  const stop = () => {
    if (link && run) link.call((id) => api.analysisStop(id, run.run)).catch((e) => setProblem({ text: (e as Error).message, error: e }));
  };

  const copy = async () => {
    if (!link || !run) return;
    try {
      const { text } = await link.call((id) => api.analysisCopy(id, run.run));
      await navigator.clipboard.writeText(text);
      toast("Copied: paste it into a spreadsheet or your notes.");
    } catch (e) {
      toast(e instanceof ApiError ? e.message : "Couldn't use the clipboard here.", "error");
    }
  };

  const save = async () => {
    if (!link || !run) return;
    try {
      const { path } = await link.call((id) => api.analysisSave(id, run.run));
      const cut = Math.max(path.lastIndexOf("/"), path.lastIndexOf("\\")) + 1;
      let where: string | null = path;
      try {
        // the system's Save dialog says where; without one (501) the suggested name next to the file
        where = (await api.pickSave(path, path.slice(cut), "lbd", `Save the results of ${part.title} as a new file`)).path;
      } catch (e) {
        if (!(e instanceof ApiError && e.status === 501)) throw e;
      }
      if (where === null) return;
      const saved = await link.call((id) => api.analysisSave(id, run.run, where!));
      toast(`Saved ${saved.path}${saved.notes?.length ? ` (${saved.notes.join("; ")})` : ""}`);
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "error");
    }
  };

  const keep = async () => {
    if (!link || !run) return;
    try {
      const { proposals } = await link.call((id) => api.analysisKeep(id, run.run));
      askProposals(toast, proposals); // asked as a plugin's results are: nothing written before Keep
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "error");
    }
  };

  const running = run?.state === "running";
  return (
    <div className="plugin-analysis-card" role="group" aria-label={part.title}>
      <div className="plugin-box-head">
        <strong>{part.title}</strong>
        <span className="muted small">({plugin.name})</span>
        <span className="spacer" />
        <RemoveButton what={part.title} onClick={onRemove} />
      </div>
      {Object.keys(part.parameters).length > 0 && (
        <SchemaForm schema={{ type: "object", properties: part.parameters } as SchemaNode} value={values} onChange={setValues} label={part.title} />
      )}
      {positions > 1 && (
        <label className="small" title="Run it at every slider position, not only the one shown: its results then hold every swept axis">
          <input type="checkbox" checked={everywhere} onChange={(e) => setEverywhere(e.target.checked)} disabled={running} /> At every slider position ({positions})
        </label>
      )}
      <div className="plugin-box-actions">
        {running ? (
          <button onClick={stop} title="Stop: the rows done stay">Stop</button>
        ) : (
          <button onClick={runIt} disabled={!link} title={link ? `Run ${part.title} on what this panel shows` : "The plot isn't open yet"}>
            Run
          </button>
        )}
        {run && !running && run.rows.length > 0 && (
          <>
            <button onClick={copy} title="The results as a table (tab-separated, stored units)">Copy</button>
            <button onClick={save} title="The results as a new .lbd file, with where they came from (the file is not changed)">Save as .lbd</button>
          </>
        )}
        {run && !running && !!run.made?.length && (
          <button onClick={keep} disabled={!!run.keep} title={run.keep ?? `Keep its results in the file's part for ${plugin.name} (asked first; the data stays as it is)`}>
            Keep in file…
          </button>
        )}
        {run && !running && (
          <button className="link" onClick={() => onDrawn(drawn ? null : { kind: run.kind, along: run.along, rows: run.rows })}>
            {drawn ? "Hide on plot" : "Show on plot"}
          </button>
        )}
      </div>
      {run && !running && <MadePanels run={run} link={link} />}
      {problem && (
        <div className="field-error" role="alert">
          {problem.text} <ShowInOutput error={problem.error} />
        </div>
      )}
      {run && <Results run={run} link={link} selected={selected} />}
    </div>
  );
}

const STATES: Record<AnalysisPage["state"], string> = { running: "Running", done: "Done", stopped: "Stopped", failed: "Failed" };

/** Where the plot shows a run's curves and marks, when it isn't plain to see. */
function DrawnWhere({ run }: { run: AnalysisPage }) {
  const curves = run.rows.some((r) => r.curves.length > 0);
  const marks = run.rows.some((r) => r.marks.length > 0);
  let text: string | null = null;
  if (run.kind === "heatmap" && curves)
    text = run.along === "x" ? "Curves: in the cut through cursor 1's row." : "Curves: in the cut through cursor 1's column.";
  else if (run.kind !== "heatmap" && run.along === "traces" && (curves || marks))
    text = "Run across the traces: its curves and marks aren't drawn on this plot (their x is the traces' axis); on a map they are.";
  return text ? <p className="muted small" role="note">{text}</p> : null;
}

/** Plan 35 §9: each value the run made opens as a panel of its own (the data's plot type); where
 *  they couldn't be placed on the file's axes, why. */
function MadePanels({ run, link }: { run: AnalysisPage; link: AnalysisLink | null }) {
  const made = new Set((run.made ?? []).map((m) => m.name));
  const values = (run.values ?? []).filter((v) => made.has(`${run.plugin}/${v.name}`));
  if (run.made_note) return <p className="muted small" role="note">{run.made_note}</p>;
  if (!values.length || !link?.openPanel) return null;
  return (
    <div className="plugin-box-actions" role="group" aria-label="Its values">
      {values.map((v) => (
        <button key={v.name} onClick={() => link.openPanel?.([`${run.plugin}/${v.name}`], run.kind)} title={`${v.title} on its own, as a panel of this file`}>
          Show {v.title} alone
        </button>
      ))}
    </div>
  );
}

function Results({ run, link, selected }: { run: AnalysisPage; link: AnalysisLink | null; selected?: number }) {
  // a run over every slider position: the rows at the slider positions shown (Copy and Save have all)
  const rows = run.rows.filter((r) => r.here !== false);
  // a result over swept axes is plotted as a panel (a single number isn't plottable)
  const plotted = new Set((run.made ?? []).filter((m) => m.axes.length > 0).map((m) => m.name));
  const cols = run.columns.map((c) => {
    const nums = rows.flatMap((r) => [r.numbers[c.name]?.[0] ?? null]);
    return { ...c, fmt: columnSi(nums, c.unit, 6) };
  });
  const errors = run.rows.filter((r) => r.error).length;
  // an analysis that names its results: one line per result for one row, the curve at cursor 1 in a
  // sweep (else the first row, said so); every row's table under All rows
  const atCursor = selected === undefined ? undefined : rows.find((r) => r.index === selected);
  const named = run.named && rows.length > 0 ? (atCursor ?? rows[0]) : null;
  const table = (
    <div className="plugin-analysis-scroll" tabIndex={0} role="region" aria-label="Table of results">
    <table className="plugin-facts plugin-analysis-table">
      <thead>
        <tr>
          <th />
          {cols.map((c) => (
            <th key={c.name}>
              {c.title}
              {c.fmt.unit ? ` (${c.fmt.unit})` : ""}
              {plotted.has(`${run.plugin}/${c.name}`) && link?.openPanel && (
                <button
                  className="link small"
                  onClick={() => link.openPanel?.([`${run.plugin}/${c.name}`])}
                  title={`${c.title} over the swept axes, as a panel of its own`}
                >
                  Plot
                </button>
              )}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.index} className={r.error ? "bad" : undefined}>
            <th>
              {r.color && <span className="trace-swatch" style={{ background: r.color }} />} {r.at}
            </th>
            {r.error ? (
              <td colSpan={Math.max(cols.length, 1)} className="field-error">
                {r.error} {r.call !== null && <ShowInOutput error={{ plugin: { id: run.plugin, call: r.call } }} />}
              </td>
            ) : (
              cols.map((c) => {
                const [v, e] = r.numbers[c.name] ?? [null, null];
                return (
                  <td key={c.name} title={[...r.warnings, ...r.notes].join("\n") || undefined}>
                    {c.fmt.show(v)}
                    {e !== null && e !== undefined && <span className="muted"> ± {c.fmt.show(e)}</span>}
                    {r.fixed?.includes(c.name) && <span className="muted" title="Given, not worked out (held fixed)"> (fixed)</span>}
                  </td>
                );
              })
            )}
          </tr>
        ))}
      </tbody>
    </table>
    </div>
  );
  return (
    <div className="plugin-analysis-results">
      <div className="small" role="status">
        {STATES[run.state]}: {run.done} of {run.total} row{run.total === 1 ? "" : "s"}
        {errors ? `, ${errors} with an error` : ""}
        {run.seed !== undefined && (
          <span className="muted" title="Its random numbers were made from this seed (kept in Save as .lbd)">
            {" "}
            (seed {run.seed})
          </span>
        )}
        {run.state === "running" && <progress max={run.total} value={run.done} aria-label="Progress" />}
      </div>
      {run.error && (
        <div className="field-error">
          {run.error} <ShowInOutput error={{ plugin: { id: run.plugin, call: run.error_call } }} />
        </div>
      )}
      <DrawnWhere run={run} />
      {run.over === "all" && run.rows.length > rows.length && (
        <p className="muted small" role="note">
          {`${run.rows.length} rows in all, at ${run.positions} slider positions: the table shows those at the positions shown; Copy and Save as .lbd have them all.`}
        </p>
      )}
      {named ? (
        <>
          {rows.length > 1 && (
            <p className="small" role="note" aria-label="Shown row">
              {atCursor ? `At cursor 1: ${named.at}` : `${named.at} (the first row; put cursor 1 on a curve to see its results)`}
            </p>
          )}
          {named.error ? (
            <div className="field-error">
              {named.error} {named.call !== null && <ShowInOutput error={{ plugin: { id: run.plugin, call: named.call } }} />}
            </div>
          ) : (
            <ByName run={run} row={named} link={link} plotted={plotted} />
          )}
          {rows.length > 1 && (
            <details className="plugin-analysis-all">
              <summary className="small">All rows ({rows.length})</summary>
              {table}
            </details>
          )}
        </>
      ) : (
        rows.length > 0 && table
      )}
      <Summaries rows={named ? [named] : rows} />
      {run.rows.some((r) => r.warnings.length || r.notes.length) && (
        <ul className="muted small plugin-analysis-notes">
          {run.rows.flatMap((r) => [...r.warnings.map((w) => `${r.at}: ${w}`), ...r.notes.map((n) => `${r.at}: ${n}`)]).slice(0, 20).map((t, i) => (
            <li key={i}>{t}</li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** An analysis that names its results (results = "from_function"), one row's: one line per
 *  result (name, value ± error, unit, fixed), each with Plot this parameter when it is over
 *  swept axes. */
function ByName({ run, row, link, plotted }: { run: AnalysisPage; row: AnalysisRow; link: AnalysisLink | null; plotted: Set<string> }) {
  return (
    <table className="plugin-facts plugin-analysis-table" aria-label="Results">
      <thead>
        <tr>
          <th>Name</th>
          <th>Value</th>
          <th>Unit</th>
          <th />
        </tr>
      </thead>
      <tbody>
        {run.columns.map((c) => {
          const [v, e] = row.numbers[c.name] ?? [null, null];
          const fmt = columnSi([v, e], c.unit, 6);
          return (
            <tr key={c.name}>
              <th>{c.title}</th>
              <td title={[...row.warnings, ...row.notes].join("\n") || undefined}>
                {fmt.show(v)}
                {e !== null && e !== undefined && <span className="muted"> ± {fmt.show(e)}</span>}
              </td>
              <td>{fmt.unit}</td>
              <td>
                {row.fixed?.includes(c.name) && <span className="muted" title="Given, not worked out (held fixed)">fixed </span>}
                {plotted.has(`${run.plugin}/${c.name}`) && link?.openPanel && (
                  <button className="link small" onClick={() => link.openPanel?.([`${run.plugin}/${c.name}`])} title={`${c.title} over the swept axes, as a panel of its own`}>
                    Plot this parameter
                  </button>
                )}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

/** Below the table: each shown row's summary numbers (how well it fits, …) and its points. */
function Summaries({ rows }: { rows: AnalysisRow[] }) {
  const lines = rows.filter((r) => !r.error && r.summary?.length);
  if (!lines.length) return null;
  return (
    <ul className="small plugin-analysis-summary" aria-label="Summary">
      {lines.slice(0, 20).map((r) => (
        <li key={r.index}>
          {lines.length > 1 || rows.length > 1 ? `${r.at}: ` : ""}
          {r.summary!
            .map((n) => {
              const fmt = columnSi([n.value, n.error], n.unit, 6);
              const err = n.error !== null ? ` ± ${fmt.show(n.error)}` : "";
              return `${n.name} = ${fmt.show(n.value)}${err}${fmt.unit ? ` ${fmt.unit}` : ""}${n.fixed ? " (fixed)" : ""}`;
            })
            .join(", ")}
          {r.points !== null ? `; ${r.points} point${r.points === 1 ? "" : "s"}` : ""}
        </li>
      ))}
    </ul>
  );
}
