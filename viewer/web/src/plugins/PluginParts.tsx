// The places a plugin can use, drawn by LBD from the plugins' manifests (plan 30d; the store:
// plugins.ts). A plugin declares; LBD draws every part in LBD's own look, after LBD's own items,
// and only while the plugin is on (off means gone). A part whose content comes from the plugin
// (a view's list, a Library section, a panel tab, a status item) calls its function when shown,
// and again when the plugins change.

import { useEffect, useState } from "react";
import type { ReactNode } from "react";

import { ApiError } from "../api";
import type { Json, JsonObject } from "../api";
import type { SchemaNode } from "../jsonTools";
import type { MenuEntry } from "../menu";
import { useJobs } from "../JobsButton";
import { ShowInOutput, showInOutput } from "../OutputPanel";
import { SchemaForm } from "../SchemaForm";
import { useToast } from "../toast";
import { FoldMark, useFolds } from "../ui/Fold";
import { Problem } from "../ui/messages";
import { callPlugin, contributions, failureText, filesArgs, pluginsNow, runAndSay, usePlugins, valueText } from "./plugins";
import type { AnalysisPart, Contribution, InspectorTabPart, PartKind, Plugin, ViewPart } from "./plugins";

// ---- a plugin's function's answer, while a part is shown -------------------------------------------

type Answer = { value: Json; error: null } | { value: null; error: unknown } | null;

/** Call the plugin's contribution while the part is shown; again when the plugins change, the
 *  arguments LBD fills (a panel tab's file), or `again` (a status item: when the plugin's jobs
 *  start or end). */
function usePluginAnswer(plugin: Plugin, kind: PartKind, name: string, args: JsonObject = {}, again = ""): Answer {
  const { revision } = usePlugins();
  // the answer with the arguments it was for: an answer about another file is never shown
  const [answer, setAnswer] = useState<{ key: string; answer: Answer }>({ key: "", answer: null });
  const argsKey = JSON.stringify(args);
  useEffect(() => {
    let live = true;
    callPlugin(plugin, kind, name, JSON.parse(argsKey) as JsonObject).then(
      (r) => live && setAnswer({ key: argsKey, answer: { value: r.value, error: null } }),
      (e: unknown) => live && setAnswer({ key: argsKey, answer: { value: null, error: e } }),
    );
    return () => {
      live = false;
    };
    // the plugin object is new at each read of the list; its id and the list's revision say when to ask again
  }, [plugin.id, kind, name, revision, argsKey, again]);
  return answer.key === argsKey ? answer.answer : null;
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

/** Whether a view is on `page`: one of LBD's work pages by its name, or its plugin's own work page
 * (its key `plugin:<plugin id>/<page name>`) by that page's name. */
function viewOn(plugin: Plugin, view: ViewPart, page: string): boolean {
  const own = `plugin:${plugin.id}/`;
  return page.startsWith(own) ? view.pages.includes(page.slice(own.length)) : !page.startsWith("plugin:") && view.pages.includes(page);
}

/** The plugins' views for one side of a work page (`page`: "library", "explore", "figure", or a
 * plugin's page key), of the plugins that are on. The bars themselves: ActivityBar.tsx. */
export function useViews(side: "left" | "right", page: string): PluginView[] {
  const { on } = usePlugins();
  return contributions(on, "views")
    .filter(({ plugin, part }) => part.side === side && viewOn(plugin, part, page))
    .map(({ plugin, part }) => ({ key: `${plugin.id}/${part.name}`, plugin, view: part }));
}

/** A plugin's view in a side bar: LBD draws the list its function returns (asked while shown). */
export function PluginViewBody({ plugin, view }: { plugin: Plugin; view: ViewPart }) {
  const answer = usePluginAnswer(plugin, "views", view.name);
  return <PluginList plugin={plugin} part={view} answer={answer} />;
}

// ---- Library ---------------------------------------------------------------------------------------

const LIBRARY_FOLDS = "lbd-library-plugin-folds";

/** How a Library section's rows reach the Library's search: a row with `search` (one part of LBD's
 *  search, e.g. `tag:fitted`) is chosen while the search has that part; a click adds it or takes
 *  it out, as the rows of Needs attention do. */
export interface SectionSearch {
  has: (part: string) => boolean;
  toggle: (part: string) => void;
}

/** The plugins' sections in the Library's left column, after Needs attention and drawn like it;
 * each starts folded (out of the way), open or folded remembered in this browser. A section's rows
 * are asked of its plugin when it is unfolded. */
export function LibraryPluginSections({ search }: { search: SectionSearch }) {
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
                <button
                  className="link label-tree-title"
                  aria-expanded={open}
                  onClick={() => setFold(key, !open)}
                  title={`${open ? "Fold it away" : "Show it"}: ${part.help ? `${part.help} ` : ""}(${plugin.name})`}
                >
                  <FoldMark open={open} />
                  {part.title}
                </button>
              </h3>
            </div>
            {open && <LibrarySectionBody plugin={plugin} part={part} search={search} />}
          </div>
        );
      })}
    </>
  );
}

/** One row of a Library section: `{label, count?, detail?, search?}` (a plain value is a label). */
interface SectionRow {
  label: string;
  count?: number | string;
  detail?: string;
  search?: string;
}

function sectionRowsOf(value: Json): SectionRow[] | null {
  const items = itemsOf(value);
  if (items === null || !Array.isArray(value)) return null;
  return items.map((it, i) => {
    const v = value[i];
    const search = v !== null && typeof v === "object" && !Array.isArray(v) && typeof v.search === "string" && v.search.trim() ? v.search.trim() : undefined;
    return { ...it, search };
  });
}

function LibrarySectionBody({ plugin, part, search }: { plugin: Plugin; part: Contribution; search: SectionSearch }) {
  const answer = usePluginAnswer(plugin, "library_sections", part.name);
  if (answer === null) return <Asking plugin={plugin} />;
  if (answer.error !== null) return <PartFailure plugin={plugin} part={part} error={answer.error} />;
  const rows = sectionRowsOf(answer.value);
  if (rows === null) return <p className="small">{valueText(answer.value)}</p>;
  if (rows.length === 0) return <p className="muted small">Nothing to show.</p>;
  return (
    <ul className="library-tree" role="tree" aria-label={part.title}>
      {rows.map((r, i) => {
        const chosen = r.search !== undefined && search.has(r.search);
        return (
          <li key={i} role="treeitem" aria-selected={chosen}>
            <div className={"library-folder" + (chosen ? " active" : "")}>
              <span className="twisty" />
              {r.search !== undefined ? (
                <button
                  className="link folder-name"
                  onClick={() => search.toggle(r.search!)}
                  title={`${r.detail ? `${r.detail}. ` : ""}${chosen ? "Click to take it out of the search" : "Click to search"}: ${r.search}`}
                >
                  {chosen && <span className="tree-check" aria-hidden="true">✓ </span>}
                  <span className="label-name">{r.label}</span>
                </button>
              ) : (
                <span className="folder-name" title={r.detail}>
                  <span className="label-name">{r.label}</span>
                </span>
              )}
              {r.count !== undefined && <span className="count">{r.count}</span>}
            </div>
          </li>
        );
      })}
    </ul>
  );
}

/** Whether a file action is offered on this file (its endings; none declared: .lbd files). */
function offeredOn(suffixes: string[], path: string | undefined): boolean {
  if (path === undefined) return true;
  const name = path.toLowerCase();
  return suffixes.length === 0 ? name.endsWith(".lbd") : suffixes.some((s) => name.endsWith(s.toLowerCase()));
}

/** What the plugins offer for `paths`: one file, its file actions; several, the actions on
 *  selected files. Each with its plugin, in the plugins' order. */
function offeredFor(on: Plugin[], paths: string[]): { plugin: Plugin; kind: "file_actions" | "actions"; parts: Contribution[] }[] {
  const one = paths.length === 1;
  return on
    .map((plugin) =>
      one
        ? { plugin, kind: "file_actions" as const, parts: plugin.parts.file_actions.filter((a) => offeredOn(a.suffixes, paths[0])) }
        : { plugin, kind: "actions" as const, parts: plugin.parts.actions as Contribution[] },
    )
    .filter((b) => b.parts.length > 0);
}

/** The plugins' actions for the selected files, under their details in the Library: one box per
 * plugin. One file: its file actions (they get its path); several: the actions on selected files
 * (they get every path). */
export function PluginActionsBox({ paths }: { paths: string[] }) {
  const { on } = usePlugins();
  const toast = useToast();
  return (
    <>
      {offeredFor(on, paths).map(({ plugin, kind, parts }) => (
        <div key={plugin.id} className="plugin-box" role="group" aria-label={plugin.name}>
          <div className="plugin-box-head">
            <strong>{plugin.name}</strong>
          </div>
          <div className="plugin-box-actions">
            {parts.map((a) => (
              <button key={a.name} title={a.help ?? undefined} onClick={() => void runAndSay(toast, plugin, kind, a, {}, paths)}>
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

/** The plugins' entries for the right-click menu of a file (`paths`: it alone) or of several
 * selected files, after LBD's own, behind a line. The tooltip names the plugin. */
export function pluginFileEntries(toast: Toast, paths: string | string[]): MenuEntry[] {
  const files = typeof paths === "string" ? [paths] : paths;
  const entries: MenuEntry[] = offeredFor(pluginsNow().on, files).flatMap(({ plugin, kind, parts }) =>
    parts.map((part) => ({
      label: part.title,
      title: part.help ? `${part.help} (${plugin.name})` : plugin.name,
      onClick: () => void runAndSay(toast, plugin, kind, part, {}, files),
    })),
  );
  return entries.length ? ["-", ...entries] : [];
}

// ---- Explore and Figure: the file panel's tabs, analyses, exporters ------------------------------------

/** The plugins' tabs in the file panel of `page` (ids `plugin:<plugin id>/<tab name>`), about the
 *  open file `path` (a tab that declares the file gets it). */
export function usePanelTabs(page: "explore" | "figure", path: string): { id: string; label: string; content: () => ReactNode }[] {
  const { on } = usePlugins();
  return contributions(on, "inspector_tabs")
    .filter(({ part }) => part.pages.includes(page))
    .map(({ plugin, part }) => ({ id: `plugin:${plugin.id}/${part.name}`, label: part.title, content: () => <PanelTab plugin={plugin} tab={part} path={path} /> }));
}

/** A plugin's tab in a file panel: the facts its function returns (pairs of name and value). */
function PanelTab({ plugin, tab, path }: { plugin: Plugin; tab: InspectorTabPart; path: string }) {
  const filled = filesArgs("inspector_tabs", tab, [path]);
  const answer = usePluginAnswer(plugin, "inspector_tabs", tab.name, typeof filled === "string" ? {} : filled);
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
  const answer = usePluginAnswer(plugin, "status_items", part.name, {}, jobs);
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

