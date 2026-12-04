// The places a plugin can use, drawn by LBD from the plugins' manifests (plan 30d; the store:
// plugins.ts). A plugin declares; LBD draws every part in LBD's own look, after LBD's own items,
// and only while the plugin is on (off means gone). A part whose content comes from the plugin
// (a view's list, a Library section, a panel tab, a status item) calls its function when shown,
// and again when the plugins change.

import { useEffect, useState } from "react";
import type { ReactNode } from "react";

import { api, ApiError } from "../api";
import type { Json, JsonObject, PluginSettings as PluginSettingValues } from "../api";
import type { SchemaNode } from "../jsonTools";
import type { MenuEntry } from "../menu";
import { useJobs } from "../JobsButton";
import { ShowInOutput, showInOutput } from "../OutputPanel";
import { SchemaForm } from "../SchemaForm";
import { useToast } from "../toast";
import { FoldMark, useFolds } from "../ui/Fold";
import { Problem } from "../ui/messages";
import { callPlugin, contributions, failureText, pluginsNow, runAndSay, setPluginOn, usePlugins, valueText } from "./plugins";
import type { AnalysisPart, Contribution, InspectorTabPart, PartKind, Plugin, ViewPart } from "./plugins";

// ---- a plugin's function's answer, while a part is shown -------------------------------------------

type Answer = { value: Json; error: null } | { value: null; error: unknown } | null;

/** Call the plugin's contribution while the part is shown; again when the plugins change, and
 * when `again` does (a status item: when the plugin's jobs start or end). */
function usePluginAnswer(plugin: Plugin, kind: PartKind, name: string, again = ""): Answer {
  const { revision } = usePlugins();
  const [answer, setAnswer] = useState<Answer>(null);
  useEffect(() => {
    let live = true;
    callPlugin(plugin, kind, name).then(
      (r) => live && setAnswer({ value: r.value, error: null }),
      (e: unknown) => live && setAnswer({ value: null, error: e }),
    );
    return () => {
      live = false;
    };
    // the plugin object is new at each read of the list; its id and the list's revision say when to ask again
  }, [plugin.id, kind, name, revision, again]);
  return answer;
}

/** A plugin's failure where its part is: what happened, and Show in Output. */
function PartFailure({ plugin, part, error }: { plugin: Plugin; part: { title?: string | null; name: string }; error: unknown }) {
  return (
    <Problem className="plugin-failure">
      {failureText(plugin, part, error)} <ShowInOutput error={error} />
    </Problem>
  );
}

function Asking({ plugin }: { plugin: Plugin }) {
  return <p className="muted small plugin-wait">Asking {plugin.name}…</p>;
}

/** One row of a list a plugin returns: `{label, count?, detail?}` (a plain value is a label). */
interface ListItem {
  label: string;
  count?: number | string;
  detail?: string;
}

function itemsOf(value: Json): ListItem[] | null {
  if (!Array.isArray(value)) return null;
  return value.map((v) =>
    v !== null && typeof v === "object" && !Array.isArray(v)
      ? {
          label: valueText(v.label ?? ""),
          count: typeof v.count === "number" || typeof v.count === "string" ? v.count : undefined,
          detail: typeof v.detail === "string" ? v.detail : undefined,
        }
      : { label: valueText(v) },
  );
}

/** A list drawn by LBD from a plugin's answer; anything else is shown as its text. */
function PluginList({ plugin, part, answer }: { plugin: Plugin; part: Contribution; answer: Answer }) {
  if (answer === null) return <Asking plugin={plugin} />;
  if (answer.error !== null) return <PartFailure plugin={plugin} part={part} error={answer.error} />;
  const items = itemsOf(answer.value);
  if (items === null) return <p className="small">{valueText(answer.value)}</p>;
  if (items.length === 0) return <p className="muted small">Nothing to show.</p>;
  return (
    <ul className="plugin-items">
      {items.map((it, i) => (
        <li key={i} className="plugin-item">
          <span className="plugin-item-label">{it.label}</span>
          {it.detail && <span className="muted small">{it.detail}</span>}
          {it.count !== undefined && <span className="count">{it.count}</span>}
        </li>
      ))}
    </ul>
  );
}

// ---- the bars of work pages, and their views -------------------------------------------------------

/** A plugin's view, with its plugin; its key: `<plugin id>/<view name>`. */
export interface PluginView {
  key: string;
  plugin: Plugin;
  view: ViewPart;
}

/** The plugins' views for one side of a work page (`page`: "library", "explore", "figure", or a
 * plugin's page key), of the plugins that are on. The bars themselves: ActivityBar.tsx. */
export function useViews(side: "left" | "right", page: string): PluginView[] {
  const { on } = usePlugins();
  return contributions(on, "views")
    .filter(({ part }) => part.side === side && part.pages.includes(page))
    .map(({ plugin, part }) => ({ key: `${plugin.id}/${part.name}`, plugin, view: part }));
}

/** A plugin's view in a side bar: LBD draws the list its function returns (asked while shown). */
export function PluginViewBody({ plugin, view }: { plugin: Plugin; view: ViewPart }) {
  const answer = usePluginAnswer(plugin, "views", view.name);
  return <PluginList plugin={plugin} part={view} answer={answer} />;
}

// ---- Library ---------------------------------------------------------------------------------------

const LIBRARY_FOLDS = "lbd-library-plugin-folds";

/** The plugins' sections in the Library's left column, folded like its lists; each starts folded
 * (out of the way), open or folded remembered in this browser. */
export function LibraryPluginSections() {
  const { on } = usePlugins();
  const [folds, setFold] = useFolds(LIBRARY_FOLDS, {});
  const sections = contributions(on, "library_sections");
  return (
    <>
      {sections.map(({ plugin, part }) => {
        const key = `${plugin.id}/${part.name}`;
        const open = !!folds[key];
        return (
          <div key={key} className={"library-label-tree library-plugin-section" + (open ? "" : " folded")} role="group" aria-label={part.title}>
            <div className="label-tree-head">
              <h3>
                <button className="link label-tree-title" aria-expanded={open} onClick={() => setFold(key, !open)} title={`${part.title} (${plugin.name})`}>
                  <FoldMark open={open} />
                  {part.title}
                </button>
              </h3>
            </div>
            {open && <LibrarySectionBody plugin={plugin} part={part} />}
          </div>
        );
      })}
    </>
  );
}

function LibrarySectionBody({ plugin, part }: { plugin: Plugin; part: Contribution }) {
  const answer = usePluginAnswer(plugin, "library_sections", part.name);
  return <PluginList plugin={plugin} part={part} answer={answer} />;
}

/** Whether a file action is offered on this file (its endings; none declared: .lbd files). */
function offeredOn(suffixes: string[], path: string | undefined): boolean {
  if (path === undefined) return true;
  const name = path.toLowerCase();
  return suffixes.length === 0 ? name.endsWith(".lbd") : suffixes.some((s) => name.endsWith(s.toLowerCase()));
}

/** The plugins' actions for the selected file, under its details: one box per plugin. */
export function SelectedFilePluginBox({ path }: { path: string }) {
  const { on } = usePlugins();
  const toast = useToast();
  const boxes = on
    .map((plugin) => ({ plugin, actions: plugin.parts.file_actions.filter((a) => offeredOn(a.suffixes, path)) }))
    .filter((b) => b.actions.length > 0);
  return (
    <>
      {boxes.map(({ plugin, actions }) => (
        <div key={plugin.id} className="plugin-box" role="group" aria-label={plugin.name}>
          <div className="plugin-box-head">
            <strong>{plugin.name}</strong>
          </div>
          <div className="plugin-box-actions">
            {actions.map((a) => (
              <button key={a.name} title={a.help ?? undefined} onClick={() => void runAndSay(toast, plugin, "file_actions", a)}>
                {a.title}
              </button>
            ))}
          </div>
        </div>
      ))}
    </>
  );
}

type Toast = (text: string, kind?: "info" | "warning" | "error", action?: { label: string; onClick: () => void }) => void;

/** The plugins' entries for a file's right-click menu, after LBD's own, behind a line. */
export function pluginFileEntries(toast: Toast, path?: string): MenuEntry[] {
  const entries: MenuEntry[] = contributions(pluginsNow().on, "file_actions")
    .filter(({ part }) => offeredOn(part.suffixes, path))
    .map(({ plugin, part }) => ({
      label: part.title,
      title: part.help ? `${part.help} (${plugin.name})` : plugin.name,
      onClick: () => void runAndSay(toast, plugin, "file_actions", part),
    }));
  return entries.length ? ["-", ...entries] : [];
}

// ---- Explore and Figure: the file panel's tabs, analyses, exporters ------------------------------------

/** The plugins' tabs in the file panel of `page` (ids `plugin:<plugin id>/<tab name>`). */
export function usePanelTabs(page: "explore" | "figure"): { id: string; label: string; content: () => ReactNode }[] {
  const { on } = usePlugins();
  return contributions(on, "inspector_tabs")
    .filter(({ part }) => part.pages.includes(page))
    .map(({ plugin, part }) => ({ id: `plugin:${plugin.id}/${part.name}`, label: part.title, content: () => <PanelTab plugin={plugin} tab={part} /> }));
}

/** A plugin's tab in a file panel: the facts its function returns (pairs of name and value). */
function PanelTab({ plugin, tab }: { plugin: Plugin; tab: InspectorTabPart }) {
  const answer = usePluginAnswer(plugin, "inspector_tabs", tab.name);
  let body: ReactNode;
  if (answer === null) body = <Asking plugin={plugin} />;
  else if (answer.error !== null) body = <PartFailure plugin={plugin} part={tab} error={answer.error} />;
  else {
    const rows = Array.isArray(answer.value) ? answer.value : null;
    const pairs = rows !== null && rows.every((r) => Array.isArray(r) && r.length === 2) ? (rows as Json[][]) : null;
    body = pairs ? (
      <table className="plugin-facts">
        <tbody>
          {pairs.map(([k, v], i) => (
            <tr key={i}>
              <th>{valueText(k)}</th>
              <td>{valueText(v)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    ) : (
      <p className="small">{valueText(answer.value)}</p>
    );
  }
  return (
    <div className="plugin-inspector">
      <div className="plugin-box-head">
        <strong>{tab.title}</strong>
        <span className="muted small">({plugin.name})</span>
      </div>
      {body}
    </div>
  );
}

/** Explore → Processing → Analysis: each analysis a plugin offers, its form drawn from its
 * parameters. Running them comes with a later part of plan 30 (30e); until then Run says so. */
export function AnalysisBlock() {
  const { on } = usePlugins();
  const analyses = contributions(on, "analyses");
  if (analyses.length === 0) return null;
  return (
    <div className="plugin-analysis">
      <div className="plugin-analysis-head">
        <strong>Analysis</strong>
      </div>
      {analyses.map(({ plugin, part }) => (
        <AnalysisCard key={`${plugin.id}/${part.name}`} plugin={plugin} part={part} />
      ))}
    </div>
  );
}

function AnalysisCard({ plugin, part }: { plugin: Plugin; part: AnalysisPart }) {
  const toast = useToast();
  const [values, setValues] = useState<JsonObject>({});
  return (
    <div className="plugin-analysis-card" role="group" aria-label={part.title}>
      <div className="plugin-box-head">
        <strong>{part.title}</strong>
        <span className="muted small">({plugin.name})</span>
      </div>
      {Object.keys(part.parameters).length > 0 && (
        <SchemaForm schema={{ type: "object", properties: part.parameters } as SchemaNode} value={values} onChange={setValues} label={part.title} />
      )}
      <div className="plugin-box-actions">
        <button onClick={() => toast(`${plugin.name}: “${part.title}” can't run yet: this version of LBD shows a plugin's analyses but doesn't run them.`, "warning")}>Run</button>
      </div>
    </div>
  );
}

/** The plugins' export formats, after LBD's buttons. */
export function PluginExportButtons() {
  const { on } = usePlugins();
  const toast = useToast();
  return (
    <>
      {contributions(on, "exporters").map(({ plugin, part }) => (
        <button
          key={`${plugin.id}/${part.name}`}
          title={`${part.title} (${part.suffix}), from ${plugin.name}`}
          onClick={() => toast(`${plugin.name}: exporting as ${part.title} (${part.suffix}) can't run yet: this version of LBD shows a plugin's export formats but doesn't run them.`, "warning")}
        >
          {part.title}
        </button>
      ))}
    </>
  );
}

// ---- the status bar ------------------------------------------------------------------------------------

/** The plugins' items in the status bar: the text each one's function gives. */
export function PluginStatusItems() {
  const { on } = usePlugins();
  const items = contributions(on, "status_items");
  if (items.length === 0) return null;
  return (
    <>
      <span className="spacer" />
      {items.map(({ plugin, part }) => (
        <StatusItem key={`${plugin.id}/${part.name}`} plugin={plugin} part={part} />
      ))}
    </>
  );
}

function StatusItem({ plugin, part }: { plugin: Plugin; part: { name: string; title?: string | null } }) {
  // asked again when one of the plugin's jobs starts or ends ("2 fits running")
  const jobs = useJobs()
    .filter((j) => j.owner === plugin.id)
    .map((j) => `${j.id}:${j.state}`)
    .join(" ");
  const answer = usePluginAnswer(plugin, "status_items", part.name, jobs);
  if (answer === null) return null;
  if (answer.error !== null) {
    // the failure, said in the tooltip; a click shows the plugin's log for it (Show in Output)
    const p = answer.error instanceof ApiError ? answer.error.plugin : undefined;
    return (
      <button
        className="link plugin-status small failed"
        title={`${failureText(plugin, part, answer.error)}${p ? " · Click: Show in Output" : ""}`}
        onClick={() => p && showInOutput(p.id, p.call)}
      >
        ⚠ {plugin.name}
      </button>
    );
  }
  return (
    <span className="plugin-status small" title={part.title ? `${part.title} (${plugin.name})` : plugin.name}>
      {valueText(answer.value)}
    </span>
  );
}

// ---- Settings → Plugins ---------------------------------------------------------------------------------

/** What a plugin adds, in words, for its card (from its manifest). */
export function addsOf(plugin: Plugin): string[] {
  const p = plugin.parts;
  const titles = (xs: Contribution[]) => xs.map((x) => `“${x.title}”`).join(", ");
  const out: string[] = [];
  if (p.commands.length || p.actions.length) out.push(`☰ menu → Tools → ${plugin.name}: ${titles([...p.commands, ...p.actions])}`);
  const left = p.views.filter((v) => v.side === "left");
  const right = p.views.filter((v) => v.side === "right");
  if (left.length) out.push(`Left side bar: ${titles(left)}`);
  if (right.length) out.push(`Right side bar: ${titles(right)}`);
  if (p.library_sections.length) out.push(`Library: ${titles(p.library_sections)}`);
  if (p.file_actions.length) out.push(`A file's right-click menu and actions: ${titles(p.file_actions)}`);
  if (p.actions.length) out.push(`Several selected files: ${titles(p.actions)}`);
  if (p.inspector_tabs.length) out.push(`The file panel: ${titles(p.inspector_tabs)}`);
  if (p.analyses.length) out.push(`Explore → Analysis: ${titles(p.analyses)}`);
  if (p.exporters.length) out.push(`Figure → Export: ${titles(p.exporters)}`);
  if (p.converters.length) out.push(`Converts: ${titles(p.converters)}`);
  if (p.status_items.length) out.push(`Status bar: ${p.status_items.length} item${p.status_items.length === 1 ? "" : "s"}`);
  if (p.pages.length) out.push(`Pages: ${titles(p.pages)}`);
  if (p.themes.length) out.push(`Colour themes: ${titles(p.themes)}`);
  return out;
}

/** What a plugin declares about itself, in words (the manifest's `[declares]`). */
function declaresOf(plugin: Plugin): string[] {
  const d = (plugin.info.manifest?.declares ?? {}) as Record<string, Record<string, Json> | undefined>;
  const net = d.network;
  const files = d.files;
  const extra = d.extra;
  return [
    `Internet: ${net?.uses ? `uses it${net.why ? ` (${valueText(net.why)})` : ""}` : "doesn't use it"}`,
    `Files: ${files?.reads === "more" ? `reads other files too${files.why ? ` (${valueText(files.why)})` : ""}` : "reads only the files LBD gives it"}`,
    `Data files: ${extra?.writes ? "asks LBD to save its results into them" : "writes nothing into them"}`,
  ];
}

/** Settings → Plugins: one card per plugin found: on or off, what it adds and declares, its settings. */
export function PluginSettings() {
  const store = usePlugins();
  const toast = useToast();
  const later = (what: string) => () => toast(`${what} isn't built yet in this version of LBD.`, "warning");
  return (
    <div className="plugin-settings">
      <div className="plugin-settings-top">
        <button onClick={later("Adding a plugin from a file")}>Add from file…</button>
        <button onClick={later("Adding a plugin from a folder")}>Add from folder…</button>
        <span className="spacer" />
        <button className="link small" onClick={later("Starting without plugins")}>Start without plugins</button>
      </div>
      <p className="muted small">
        A plugin is a program: it runs with your rights on this computer. Add plugins only from people you trust. Plugins are off until you turn them on.
      </p>
      {store.problem && <Problem>{store.problem}</Problem>}
      {!store.enabled && <p className="small">The viewer was started without plugins (--no-plugins): none is loaded.</p>}
      {store.enabled && store.revision >= 0 && store.all.length === 0 && <p className="muted small">No plugin is added.</p>}
      {store.all.map((p) => (
        <PluginCard key={p.id} plugin={p} />
      ))}
    </div>
  );
}

function PluginCard({ plugin }: { plugin: Plugin }) {
  const toast = useToast();
  const info = plugin.info;
  // while it is being turned on or off: the switch shows the state asked for
  const [asked, setAsked] = useState<boolean | null>(null);
  const turn = async (on: boolean) => {
    setAsked(on);
    try {
      await setPluginOn(plugin.id, on);
    } catch (e) {
      toast(`${plugin.name} wasn't turned ${on ? "on" : "off"}: ${e instanceof Error ? e.message : String(e)}`, "error");
    } finally {
      setAsked(null);
    }
  };
  const adds = addsOf(plugin);
  return (
    <div className="plugin-card" role="group" aria-label={plugin.name}>
      <div className="plugin-card-head">
        <div>
          <strong>{plugin.name}</strong>{" "}
          <span className="muted small">
            {plugin.id} {plugin.version}
            {info.plugin_dev ? " (development)" : ""}
          </span>
          {info.metadata.summary && <div className="muted small">{info.metadata.summary}</div>}
        </div>
        <span className="spacer" />
        <label className="check" title={info.usable ? undefined : (info.error ?? undefined)}>
          <input type="checkbox" checked={asked ?? info.on} disabled={asked !== null || !info.usable} onChange={(e) => void turn(e.target.checked)} /> On
        </label>
      </div>
      {info.error && <Problem>{info.error}</Problem>}
      {adds.length > 0 && (
        <details open>
          <summary>What it adds</summary>
          <ul className="small">
            {adds.map((a) => (
              <li key={a}>{a}</li>
            ))}
          </ul>
        </details>
      )}
      {info.manifest && (
        <details>
          <summary>What it declares</summary>
          <ul className="small">
            {declaresOf(plugin).map((d) => (
              <li key={d}>{d}</li>
            ))}
          </ul>
          <p className="muted small">Declarations are the author's statements; LBD checks some of them, not all.</p>
        </details>
      )}
      {Object.keys(plugin.settings).length > 0 && info.usable && (
        <details>
          <summary>Its settings</summary>
          <PluginSettingsForm plugin={plugin} />
        </details>
      )}
      <div className="muted small">
        From {info.source === "development" ? "a development folder" : info.source === "folder" ? "LBD's plugin folder" : "LBD's Python"}: {info.where}
      </div>
    </div>
  );
}

/** A plugin's settings form (SchemaForm from its manifest's settings); each change is saved. */
function PluginSettingsForm({ plugin }: { plugin: Plugin }) {
  const { revision } = usePlugins();
  const [got, setGot] = useState<PluginSettingValues | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    api.pluginSettings(plugin.id).then(
      (s) => live && setGot(s),
      (e: unknown) => live && setProblem(`${plugin.name}'s settings can't be read: ${e instanceof Error ? e.message : String(e)}`),
    );
    return () => {
      live = false;
    };
  }, [plugin.id, plugin.name, revision]);
  if (!got) return problem ? <Problem>{problem}</Problem> : <p className="muted small">Reading its settings…</p>;
  const save = async (values: JsonObject) => {
    try {
      setGot(await api.setPluginSettings(plugin.id, values));
      setProblem(null);
    } catch (e) {
      setProblem(`Not saved: ${e instanceof Error ? e.message : String(e)}`);
    }
  };
  return (
    <>
      {problem && <Problem>{problem}</Problem>}
      {got.notes.map((n) => (
        <Problem key={n}>{n}</Problem>
      ))}
      <SchemaForm schema={{ type: "object", properties: got.schema } as SchemaNode} value={got.values} onChange={(v) => void save(v)} label={`${plugin.name} settings`} />
    </>
  );
}
