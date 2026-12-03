// The places a plugin can use, drawn by LBD (plan 30, layout experiment). Each part shows the demo
// plugin's declared items while it is on; LBD's own parts (the activity bars, Details, the status
// bar, Settings → Plugins) are the proposed core layout and always shown on this branch.

import { useEffect, useState } from "react";

import type { MenuEntry } from "../menu";
import { useToast } from "../toast";
import { OutputButton, OutputPanel } from "./OutputPanel";
import { DEMO, demoOn, demoSays, PluginField, PluginListItem, PluginView, setDemoOn, useDemoPlugin } from "./demoPlugin";

const mark = <span className="plugin-mark" title={`Added by the plugin ${DEMO.name}`} aria-hidden>⧉</span>;

// ---- activity bars and side bars (Explore, Figure) ------------------------------------------------

export type SideView = { side: "left"; id: "files" | string } | { side: "right"; id: "details" | string };

interface BarItem {
  id: string;
  icon: string;
  title: string;
  plugin?: string;
}

/** A column of view buttons at the page's edge, as VS Code's activity bar: a click opens that view
 * in this side's bar; clicking the open one closes the bar. */
export function ActivityBar({ side, open, onOpen }: { side: "left" | "right"; open: string | null; onOpen: (id: string | null) => void }) {
  const demo = useDemoPlugin();
  const own: BarItem[] = side === "left" ? [{ id: "files", icon: "▤", title: "Files" }] : [{ id: "details", icon: "ⓘ", title: "Details of the open file" }];
  const plugins: BarItem[] = demo ? DEMO.views.filter((v) => v.side === side).map((v) => ({ id: v.id, icon: v.icon, title: v.title, plugin: DEMO.name })) : [];
  const button = (b: BarItem) => (
    <button
      key={b.id}
      className={"activity-item" + (open === b.id ? " active" : "") + (b.plugin ? " from-plugin" : "")}
      aria-pressed={open === b.id}
      aria-label={b.title}
      title={b.plugin ? `${b.title} (${b.plugin})` : b.title}
      onClick={() => onOpen(open === b.id ? null : b.id)}
    >
      {b.icon}
    </button>
  );
  return (
    <nav className={`activity-bar ${side}`} aria-label={side === "left" ? "Left side bar views" : "Right side bar views"}>
      {own.map(button)}
      {plugins.length > 0 && <div className="activity-sep" role="separator" />}
      {plugins.map(button)}
    </nav>
  );
}

/** A plugin's view in a side bar: LBD draws its declared list. */
export function PluginSideView({ view, onClose }: { view: PluginView; onClose: () => void }) {
  const toast = useToast();
  return (
    <div className="plugin-view">
      <div className="plugin-view-head">
        {mark}
        <strong>{view.title}</strong>
        <span className="muted small">{DEMO.name}</span>
        <span className="spacer" />
        <button className="link" aria-label={`Close ${view.title}`} title="Close this side bar" onClick={onClose}>
          ×
        </button>
      </div>
      <ItemList items={view.items} onClick={(it) => toast(`${DEMO.name}: “${it.label}” would ${view.side === "left" ? "filter the files to this group" : "show this result on its panel"}. (Layout experiment.)`)} />
    </div>
  );
}

/** LBD's own right-side view: facts of the open file (a stand-in in this experiment). */
export function DetailsView({ path, onClose }: { path: string | null; onClose: () => void }) {
  return (
    <div className="plugin-view">
      <div className="plugin-view-head">
        <strong>Details</strong>
        <span className="spacer" />
        <button className="link" aria-label="Close Details" title="Close this side bar" onClick={onClose}>
          ×
        </button>
      </div>
      <p className="small">{path ? path.split(/[\\/]/).pop() : "No file open"}</p>
      <p className="muted small">
        LBD's own view for this side (a stand-in): the open file's title, date, size, axes and values. Plugins' views come below it in the right activity bar;
        a plugin's own screen (later, a sandboxed page) would also open here.
      </p>
    </div>
  );
}

function ItemList({ items, onClick }: { items: PluginListItem[]; onClick: (it: PluginListItem) => void }) {
  return (
    <ul className="plugin-items">
      {items.map((it) => (
        <li key={it.label}>
          <button className="plugin-item" onClick={() => onClick(it)}>
            <span className="plugin-item-label">{it.label}</span>
            {it.detail && <span className="muted small">{it.detail}</span>}
            {it.count !== undefined && <span className="count">{it.count}</span>}
          </button>
        </li>
      ))}
    </ul>
  );
}

// ---- Library ---------------------------------------------------------------------------------------

/** A plugin's section in the Library's left column, folded like the label trees. */
export function LibraryPluginSection() {
  const demo = useDemoPlugin();
  const [open, setOpen] = useState(true);
  const toast = useToast();
  if (!demo) return null;
  const s = DEMO.librarySection;
  return (
    <div className="library-plugin-section">
      <div className="label-tree-head">
        <button className="link label-tree-title" aria-expanded={open} onClick={() => setOpen(!open)} title={`Added by the plugin ${DEMO.name}`}>
          {open ? "▾" : "▸"} {mark} {s.title}
        </button>
      </div>
      {open && <ItemList items={s.items} onClick={(it) => toast(`${DEMO.name}: “${it.label}” would filter the list to these files. (Layout experiment.)`)} />}
    </div>
  );
}

/** A plugin's actions for the selected file, under its details. */
export function SelectedFilePluginBox() {
  const demo = useDemoPlugin();
  const toast = useToast();
  if (!demo) return null;
  return (
    <div className="plugin-box">
      <div className="plugin-box-head">
        {mark}
        <strong>{DEMO.name}</strong>
      </div>
      <div className="plugin-box-actions">
        {DEMO.fileCommands.map((c) => (
          <button key={c.id} onClick={() => toast(demoSays(c))}>
            {c.title}
          </button>
        ))}
      </div>
    </div>
  );
}

/** A plugin's entries for a file's right-click menu, after LBD's own, behind a line. */
export function pluginFileEntries(toast: (t: string) => void): MenuEntry[] {
  if (!demoOn()) return [];
  return ["-", ...DEMO.fileCommands.map((c) => ({ label: `⧉ ${c.title}`, title: `Added by the plugin ${DEMO.name}`, onClick: () => toast(demoSays(c)) }))];
}

// ---- Explore -----------------------------------------------------------------------------------------

/** Explore → Processing → Analysis: the plugin's declared form, drawn by LBD, and its results table. */
export function AnalysisBlock() {
  const demo = useDemoPlugin();
  const toast = useToast();
  if (!demo) return null;
  const a = DEMO.analysis;
  return (
    <div className="plugin-analysis">
      <div className="plugin-analysis-head">
        <strong>Analysis</strong>
        <button className="link small" onClick={() => toast("Analysis ▾ would list every analysis LBD and the plugins offer. (Layout experiment.)")}>
          + Add analysis ▾
        </button>
      </div>
      <div className="plugin-analysis-card">
        <div className="plugin-box-head">
          {mark}
          <strong>{a.title}</strong>
          <span className="muted small">({DEMO.name})</span>
        </div>
        <div className="plugin-form">
          {a.fields.map((f) => (
            <FieldRow key={f.id} field={f} />
          ))}
        </div>
        <div className="scroll-x">
          <table className="plugin-results">
            <thead>
              <tr>
                {a.results.columns.map((c) => (
                  <th key={c}>{c}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {a.results.rows.map((r, i) => (
                <tr key={i} className={r[1].startsWith("⚠") ? "failed" : ""}>
                  {r[1].startsWith("⚠") ? (
                    <>
                      <td>{r[0]}</td>
                      <td colSpan={a.results.columns.length - 1}>{r[1]}</td>
                    </>
                  ) : (
                    r.map((c, j) => <td key={j}>{c}</td>)
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="plugin-box-actions">
          <button onClick={() => toast("Copy would put the table on the clipboard. (Layout experiment.)")}>Copy</button>
          <button onClick={() => toast("Save as .lbd would write a new file with these results, linked to this measurement. (Layout experiment.)")}>Save as .lbd</button>
          <button onClick={() => toast("Open would open the saved results, to plot a result against the sweep. (Layout experiment.)")}>Open</button>
        </div>
        <p className="muted small">The fitted curves would be drawn over the plot, dashed, in each trace's colour.</p>
      </div>
    </div>
  );
}

function FieldRow({ field }: { field: PluginField }) {
  const [v, setV] = useState(field.value);
  return (
    <label className="plugin-field" title={field.help}>
      <span>{field.title}</span>
      {field.type === "choice" ? (
        <span className="plugin-choice" role="group">
          {field.options!.map((o) => (
            <button key={o} type="button" className={v === o ? "active" : ""} aria-pressed={v === o} onClick={() => setV(o)}>
              {o}
            </button>
          ))}
        </span>
      ) : field.type === "boolean" ? (
        <input type="checkbox" checked={!!v} onChange={(e) => setV(e.target.checked)} />
      ) : field.type === "range" ? (
        <span className="plugin-range">
          <input value={String(v)} onChange={(e) => setV(e.target.value)} size={14} /> {field.unit}
          <button type="button" className="link small">From cursors</button>
          <button type="button" className="link small">Visible</button>
          <button type="button" className="link small">All</button>
        </span>
      ) : (
        <span>
          <input value={String(v)} onChange={(e) => setV(e.target.value)} size={10} /> {field.unit}
        </span>
      )}
    </label>
  );
}

/** The plugin's tab in Explore's inspector: a list of facts it declares, drawn by LBD. */
export function InspectorDemoTab() {
  return (
    <div className="plugin-inspector">
      <div className="plugin-box-head">
        {mark}
        <strong>{DEMO.inspectorTab.title}</strong>
        <span className="muted small">({DEMO.name})</span>
      </div>
      <table className="plugin-facts">
        <tbody>
          {DEMO.inspectorTab.lines.map(([k, v]) => (
            <tr key={k}>
              <th>{k}</th>
              <td>{v}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// ---- Figure ---------------------------------------------------------------------------------------------

/** The plugin's export formats, after LBD's buttons. */
export function PluginExportButtons() {
  const demo = useDemoPlugin();
  const toast = useToast();
  if (!demo) return null;
  return (
    <>
      {DEMO.exporters.map((x) => (
        <button key={x.title} title={`Added by the plugin ${DEMO.name}`} onClick={() => toast(`${DEMO.name}: would export this figure's data as ${x.title} (${x.suffix}). (Layout experiment.)`)}>
          ⧉ {x.title}
        </button>
      ))}
    </>
  );
}

// ---- status bar and jobs ----------------------------------------------------------------------------

/** A bar at the bottom: LBD's jobs and one item per plugin (plan 30, place 13). */
export function StatusBar() {
  const demo = useDemoPlugin();
  const toast = useToast();
  const [jobs, setJobs] = useState(false);
  const [progress, setProgress] = useState(0);
  useEffect(() => {
    if (!jobs) return;
    setProgress(0);
    const t = window.setInterval(() => setProgress((p) => (p >= 100 ? 100 : p + 5)), 300);
    return () => window.clearInterval(t);
  }, [jobs]);
  return (
    <footer className="status-bar">
      <OutputPanel />
      <OutputButton />
      <button className="link small" aria-expanded={jobs} onClick={() => setJobs(!jobs)} title="Long work: exports, conversions, fits">
        Jobs {demo ? "(1)" : "(0)"}
      </button>
      {jobs && (
        <div className="jobs-popover" role="dialog" aria-label="Jobs">
          <strong>Jobs</strong>
          {demo ? (
            <div className="job-row">
              {mark}
              <span>{DEMO.name}: fitting 1 000 rows</span>
              <progress max={100} value={progress} />
              <span className="small">{progress} %</span>
              <button onClick={() => toast(`${DEMO.name}: Stop would end this job; the rows done stay. (Layout experiment.)`)}>Stop</button>
            </div>
          ) : (
            <p className="muted small">Nothing running.</p>
          )}
        </div>
      )}
      <span className="spacer" />
      {demo && (
        <button className="link small" title={`Added by the plugin ${DEMO.name}`} onClick={() => toast(`${DEMO.name}: its status item (e.g. how many fits are running). (Layout experiment.)`)}>
          ⧉ {DEMO.statusItem}
        </button>
      )}
    </footer>
  );
}

// ---- Settings → Plugins ---------------------------------------------------------------------------------

/** Settings → Plugins: every plugin, on or off, what it adds and declares, and its own settings. */
export function PluginSettings() {
  const demo = useDemoPlugin();
  const toast = useToast();
  const [themeTried, setThemeTried] = useState(() => document.documentElement.dataset.pluginTheme === "demo");
  const tryTheme = () => {
    const next = !themeTried;
    if (next) {
      document.documentElement.dataset.pluginTheme = "demo";
      document.documentElement.style.setProperty("--accent", DEMO.theme.accent);
    } else {
      delete document.documentElement.dataset.pluginTheme;
      document.documentElement.style.removeProperty("--accent");
    }
    setThemeTried(next);
  };
  const later = (what: string) => () => toast(`${what}: not built yet (layout experiment).`);
  return (
    <div className="plugin-settings">
      <div className="plugin-settings-top">
        <button onClick={later("Add a plugin from a file")}>Add from file…</button>
        <button onClick={later("Add a plugin from a folder")}>Add from folder…</button>
        <span className="spacer" />
        <button className="link small" onClick={later("Restart without plugins")}>Start without plugins</button>
      </div>
      <p className="muted small">
        A plugin is a program: it runs with your rights on this computer. Add plugins only from people you trust. Plugins are off until you turn them on.
      </p>
      <div className="plugin-card">
        <div className="plugin-card-head">
          <span className="plugin-icon" aria-hidden>
            ⧉
          </span>
          <div>
            <strong>{DEMO.name}</strong> <span className="muted small">{DEMO.id} {DEMO.version}</span>
            <div className="muted small">{DEMO.description}</div>
          </div>
          <span className="spacer" />
          <label className="check">
            <input type="checkbox" checked={demo} onChange={(e) => setDemoOn(e.target.checked)} /> On
          </label>
        </div>
        <details open>
          <summary>What it adds</summary>
          <ul className="small">
            {DEMO.adds.map((a) => (
              <li key={a}>{a}</li>
            ))}
          </ul>
        </details>
        <details>
          <summary>What it declares</summary>
          <ul className="small">
            <li>Internet: {DEMO.declares.network}</li>
            <li>Files: {DEMO.declares.files}</li>
            <li>Data files: {DEMO.declares.extra}</li>
          </ul>
          <p className="muted small">Declarations are the author's statements; LBD checks some of them, not all.</p>
        </details>
        <details open>
          <summary>Its settings</summary>
          <div className="plugin-form">
            {DEMO.settings.map((f) => (
              <FieldRow key={f.id} field={f} />
            ))}
          </div>
        </details>
        <details>
          <summary>Its theme</summary>
          <p className="small">
            “{DEMO.theme.name}”: colours only. A real one would be chosen in Settings → General → Theme.{" "}
            <button onClick={tryTheme}>{themeTried ? "Back to LBD's colours" : "Try it"}</button>
          </p>
        </details>
        <div className="muted small">Source: {DEMO.source} · by {DEMO.author}</div>
        <div className="plugin-box-actions">
          <button onClick={later("Check (lbd plugin check)")}>Check</button>
          <button onClick={later("Report a problem with this plugin")}>Report a problem</button>
          <button className="danger" onClick={later("Remove this plugin (files it made stay valid)")}>Remove…</button>
        </div>
      </div>
    </div>
  );
}
