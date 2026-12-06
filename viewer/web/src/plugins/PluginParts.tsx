// The places a plugin can use, drawn by LBD from the plugins' manifests (plan 30d; the store:
// plugins.ts). A plugin declares; LBD draws every part in LBD's own look, after LBD's own items,
// and only while the plugin is on (off means gone). A part whose content comes from the plugin
// (a view's list, an Inspector tab, a status item) calls its function when shown,
// and again when the plugins change. What it shows of the answer is bounded (plugins.ts cut,
// ROWS_MAX; the server refuses answers over 256 KB).

import { createContext, useContext, useEffect, useState } from "react";
import type { ReactNode } from "react";

import { api, ApiError } from "../api";
import type { Json, JsonObject } from "../api";
import type { MenuEntry } from "../menu";
import { useJobs } from "../JobsButton";
import { askConvert } from "./ConvertDialog";
import { ShowInOutput, showInOutput } from "../OutputPanel";
import { useToast } from "../toast";
import { Problem } from "../ui/messages";
import { askParameters, callPlugin, contributions, cut, endsWithAny, failureAction, failureText, fileActionSuffixes, filesArgs, formParameters, MESSAGE_MAX, pluginsNow, ROWS_MAX, runAndSay, STATUS_MAX, TEXT_MAX, usePlugins, valueText } from "./plugins";
import type { Contribution, ExporterPart, FileActionPart, InspectorTabPart, PartKind, Plugin, ViewPart } from "./plugins";
import type { PluginCallResult, PluginExportBody } from "../api";

// ---- a plugin's function's answer, while a part is shown -------------------------------------------

type Answer = { value: Json; error: null } | { value: null; error: unknown } | null;

/** Whether the parts inside are on screen: false in a hidden browser-tab page's tab (an Explore or
 * Figure tab not shown, a page not shown). A part there asks its plugin nothing until it shows. */
export const PartShown = createContext(true);

// The calls asked now, by what they ask: two parts asking the same get one call.
const asking = new Map<string, Promise<PluginCallResult>>();
const BUSY_AGAIN_MS = 1000;

/** A display part's call: one at a time per question; a plugin busy with another call is asked
 *  once more, a second later, before its part says so. */
function askFor(plugin: Plugin, kind: PartKind, name: string, args: JsonObject, key: string): Promise<PluginCallResult> {
  let p = asking.get(key);
  if (!p) {
    p = callPlugin(plugin, kind, name, args)
      .catch(async (e: unknown) => {
        if (!(e instanceof ApiError && e.plugin?.failure === "busy")) throw e;
        await new Promise((r) => window.setTimeout(r, BUSY_AGAIN_MS));
        return callPlugin(plugin, kind, name, args);
      })
      .finally(() => asking.delete(key));
    asking.set(key, p);
  }
  return p;
}

/** Call the plugin's contribution while the part is shown; again when the plugins change, the
 *  arguments LBD fills (a panel tab's file), or `again` (a status item: when the plugin's jobs
 *  start or end). Not while it is hidden (PartShown): then the last answer stays. */
function usePluginAnswer(plugin: Plugin, kind: PartKind, name: string, args: JsonObject = {}, again = ""): Answer {
  const { revision } = usePlugins();
  const shown = useContext(PartShown);
  // the answer with what it was asked for: an answer about another file is never shown
  const [answer, setAnswer] = useState<{ key: string; about: string; answer: Answer }>({ key: "", about: "", answer: null });
  const argsKey = JSON.stringify(args);
  const about = JSON.stringify([plugin.id, kind, name, argsKey]);
  const key = JSON.stringify([about, revision, again]);
  useEffect(() => {
    if (!shown || answer.key === key) return;
    let live = true;
    askFor(plugin, kind, name, JSON.parse(argsKey) as JsonObject, key).then(
      (r) => live && setAnswer({ key, about, answer: { value: r.value, error: null } }),
      (e: unknown) => live && setAnswer({ key, about, answer: { value: null, error: e } }),
    );
    return () => {
      live = false;
    };
    // `key` says what is asked (the plugin object is new at each read of the list); `answer.key`
    // is read only to skip asking again what is answered already
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, shown]);
  // an answer about the same file (and plugin, part) stays shown while a newer one is asked for
  return answer.about === about ? answer.answer : null;
}

/** A plugin's text where a line of the page holds it: at most TEXT_MAX characters. */
function PluginText({ value }: { value: Json }) {
  const text = valueText(value);
  return (
    <p className="small" title={text.length > TEXT_MAX ? `${text.length} characters; the first ${TEXT_MAX} are shown` : undefined}>
      {cut(text, TEXT_MAX)}
    </p>
  );
}

/** The rows shown of a plugin's list (at most ROWS_MAX), and a line for the rest. */
function firstRows<T>(rows: T[]): T[] {
  return rows.length > ROWS_MAX ? rows.slice(0, ROWS_MAX) : rows;
}

function MoreRows({ total }: { total: number }) {
  return total > ROWS_MAX ? <p className="muted small plugin-more">and {total - ROWS_MAX} more (the plugin gave {total}; the first {ROWS_MAX} are shown)</p> : null;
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
  if (items === null) return <PluginText value={answer.value} />;
  if (items.length === 0) return <p className="muted small">Nothing to show.</p>;
  return (
    <>
      <ul className="plugin-items">
        {firstRows(items).map((it, i) => (
          <li key={i} className="plugin-item">
            <span className="plugin-item-label" title={it.label.length > STATUS_MAX ? it.label : undefined}>{cut(it.label, STATUS_MAX)}</span>
            {it.detail && <span className="muted small" title={it.detail.length > STATUS_MAX ? it.detail : undefined}>{cut(it.detail, STATUS_MAX)}</span>}
            {it.count !== undefined && <span className="count">{cut(String(it.count), 12)}</span>}
          </li>
        ))}
      </ul>
      <MoreRows total={items.length} />
    </>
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

/** Whether a file action is offered on this file (its endings: fileActionSuffixes). */
function offeredOn(plugin: Plugin, part: FileActionPart, path: string | undefined): boolean {
  return path === undefined || endsWithAny(path, fileActionSuffixes(plugin, part));
}

/** A file action that only runs its plugin's converter (plan 30e): LBD's own Convert to .lbd…
 *  does the same, so it isn't offered a second time where LBD's is (plan 35 §13). */
function runsConverter(part: Contribution): boolean {
  return !part.function && !!(part as FileActionPart).converter;
}

/** The converters of the plugins that are on that take any of `paths` by its ending: LBD offers
 *  **Convert to .lbd…** by itself on such files (plan 35 §13; the dialog asks which converter
 *  when several take them, and says why a file can't be converted). */
export function convertersFor(on: Plugin[], paths: string[]): { plugin: Plugin; title: string }[] {
  return on.flatMap((plugin) =>
    plugin.parts.converters.filter((c) => paths.some((p) => endsWithAny(p, c.suffixes))).map((c) => ({ plugin, title: c.title ?? c.name })),
  );
}

/** What the converters are, for LBD's Convert to .lbd…'s tooltip. */
function convertersTip(found: { plugin: Plugin; title: string }[]): string {
  return `Convert to a new .lbd file next to it, with ${found.map((c) => `${c.title} (${c.plugin.name})`).join(" or ")}. The file itself is not changed.`;
}

/** What the plugins offer for `paths`: one file, its file actions; several, the actions on
 *  selected files. Each with its plugin, in the plugins' order (as Settings → Plugins lists them),
 *  each plugin's in its manifest's order. `converting`: LBD's own Convert to .lbd… is offered, so
 *  a plugin's file action that only runs its converter is left out (it adds nothing twice). */
function offeredFor(on: Plugin[], paths: string[], converting = false): { plugin: Plugin; kind: "file_actions" | "actions"; parts: Contribution[] }[] {
  const one = paths.length === 1;
  return on
    .map((plugin) =>
      one
        ? { plugin, kind: "file_actions" as const, parts: plugin.parts.file_actions.filter((a) => offeredOn(plugin, a, paths[0]) && !(converting && runsConverter(a))) }
        : { plugin, kind: "actions" as const, parts: plugin.parts.actions as Contribution[] },
    )
    .filter((b) => b.parts.length > 0);
}

/** About this many lines of actions are shown; the rest fold under "+ N more" (plan 35 §12). */
export const ACTIONS_LINES = 4;
const ACTIONS_ALL_KEY = "lbd-library-actions-all";

function allShownAtFirst(): boolean {
  try {
    return localStorage.getItem(ACTIONS_ALL_KEY) === "yes";
  } catch {
    return false; // storage unavailable: folded, as at first
  }
}

/** The selected files' actions, under their details in the Library (plan 35 §12): one quiet group,
 *  **Actions**, like the labels' rows: LBD's own Convert to .lbd… when a converter takes the file,
 *  then one line per plugin, its name small and grey, its buttons side by side, small, wrapping.
 *  After about ACTIONS_LINES lines the rest fold under "+ N more" (remembered in this browser).
 *  One file: its file actions (they get its path); several: the actions on selected files (they
 *  get every path). Nothing without plugins. */
export function PluginActionsBox({ paths }: { paths: string[] }) {
  const { on } = usePlugins();
  const toast = useToast();
  const [all, setAll] = useState(allShownAtFirst);
  const converters = convertersFor(on, paths);
  const lines = offeredFor(on, paths, converters.length > 0);
  if (converters.length === 0 && lines.length === 0) return null;
  const room = Math.max(1, ACTIONS_LINES - (converters.length > 0 ? 1 : 0));
  const folded = !all && lines.length > room;
  const shown = folded ? lines.slice(0, room) : lines;
  const hidden = lines.slice(shown.length).reduce((n, b) => n + b.parts.length, 0);
  const showAll = (yes: boolean) => {
    setAll(yes);
    try {
      localStorage.setItem(ACTIONS_ALL_KEY, yes ? "yes" : "no");
    } catch {
      /* storage unavailable: not remembered */
    }
  };
  return (
    <div className="label-row plugin-actions" role="group" aria-label="Actions">
      <span className="label-name">Actions</span>
      <div className="plugin-action-lines">
        {converters.length > 0 && (
          <div className="plugin-action-line">
            <button className="small" title={convertersTip(converters)} onClick={() => void askConvert(toast, paths)}>
              Convert to .lbd…
            </button>
          </div>
        )}
        {shown.map(({ plugin, kind, parts }) => (
          <div key={plugin.id} className="plugin-action-line" role="group" aria-label={plugin.name}>
            <span className="plugin-action-name muted small">{plugin.name}</span>
            {parts.map((a) => (
              <button key={a.name} className="small" title={a.help ? `${a.help} (${plugin.name})` : plugin.name} onClick={() => void runAndSay(toast, plugin, kind, a, {}, paths)}>
                {a.title}
              </button>
            ))}
          </div>
        ))}
        {folded && (
          <button className="link small plugin-actions-more" onClick={() => showAll(true)} title={lines.slice(shown.length).map((b) => b.plugin.name).join(", ")}>
            + {hidden} more
          </button>
        )}
        {all && lines.length > room && (
          <button className="link small plugin-actions-more" onClick={() => showAll(false)}>
            Fewer
          </button>
        )}
      </div>
    </div>
  );
}

type Toast = (text: string, kind?: "info" | "warning" | "error", action?: { label: string; onClick: () => void }) => void;

/** The plugins' entries for the right-click menu of a file (`paths`: it alone) or of several
 * selected files, after LBD's own, behind a line: LBD's own **Convert to .lbd…** first when a
 * converter of a plugin that is on takes them (plan 35 §13), then the plugins'. The tooltip names
 * the plugin. */
export function pluginFileEntries(toast: Toast, paths: string | string[]): MenuEntry[] {
  const files = typeof paths === "string" ? [paths] : paths;
  const on = pluginsNow().on;
  const converters = convertersFor(on, files);
  const entries: MenuEntry[] = [
    ...(converters.length > 0 ? [{ label: "Convert to .lbd…", title: convertersTip(converters), onClick: () => void askConvert(toast, files) }] : []),
    ...offeredFor(on, files, converters.length > 0).flatMap(({ plugin, kind, parts }) =>
      parts.map((part) => ({
        label: part.title,
        title: part.help ? `${part.help} (${plugin.name})` : plugin.name,
        onClick: () => void runAndSay(toast, plugin, kind, part, {}, files),
      })),
    ),
  ];
  return entries.length ? ["-", ...entries] : [];
}

// ---- Explore and Figure: the Inspector's tabs, analyses, exporters ------------------------------------

/** The plugins' tabs in the Inspector of `page` (ids `plugin:<plugin id>/<tab name>`), about the
 *  open file `path` (a tab that declares the file gets it). */
export function usePanelTabs(page: "explore" | "figure", path: string): { id: string; label: string; content: () => ReactNode }[] {
  const { on } = usePlugins();
  return contributions(on, "inspector_tabs")
    .filter(({ part }) => part.pages.includes(page))
    .map(({ plugin, part }) => ({ id: `plugin:${plugin.id}/${part.name}`, label: part.title, content: () => <PanelTab plugin={plugin} tab={part} path={path} /> }));
}

const MESSAGE_CELL = 300;     // a fact's value in a panel tab

/** A plugin's tab in the Inspector: the facts its function returns (pairs of name and value). */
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
      <>
        <table className="plugin-facts">
          <tbody>
            {firstRows(pairs).map(([k, v], i) => (
              <tr key={i}>
                <th>{cut(valueText(k), STATUS_MAX)}</th>
                <td>{cut(valueText(v), MESSAGE_CELL)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <MoreRows total={pairs.length} />
      </>
    ) : (
      <PluginText value={answer.value} />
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

/** What an export is made from: Figure's figure as shown, or an Explore panel's numbers (its
 *  session), or a whole file. */
export type ExportFrom = Omit<PluginExportBody, "name" | "parameters" | "call">;

/** Which of a plugin's export formats fit what is exported: Figure takes all; an Explore panel
 *  the numbers and the file; a whole file only the file. */
function exportersFor(on: Plugin[], from: "figure" | "panel" | "file") {
  const takes = from === "figure" ? ["file", "table", "figure"] : from === "panel" ? ["file", "table"] : ["file"];
  return contributions(on, "exporters").filter(({ part }) => takes.includes(part.takes));
}

/** Export with a plugin's format: its form first (if it has parameters), then the system's Save
 *  dialog; the plugin writes a temporary file that LBD renames when it worked (server:
 *  plugin_outputs.py). A long export is listed in Jobs. Says what was saved, or why not. */
export async function exportWith(toast: Toast, plugin: Plugin, part: ExporterPart, from: ExportFrom): Promise<string | null> {
  const asked = await askParameters(plugin, part, formParameters("exporters", part));
  if (asked === null) return null; // cancelled
  const saying = window.setTimeout(() => toast("The Save dialog is open (it may be behind this browser window).", "info"), 1500);
  try {
    const r = await api.pluginExport(plugin.id, { ...from, name: part.name, parameters: asked }).finally(() => window.clearTimeout(saying));
    if (r.path === null) return null; // the Save dialog was cancelled
    toast(`Saved ${r.path} (${part.title}, ${plugin.name})`);
    for (const w of r.warnings) toast(cut(w, MESSAGE_MAX), "warning");
    return r.path;
  } catch (e) {
    if (e instanceof ApiError && e.plugin?.failure === "stopped") toast(`${plugin.name}: exporting as ${part.title} was stopped; nothing was saved.`);
    else toast(cut(failureText(plugin, part, e), MESSAGE_MAX), "error", failureAction(e));
    if (e instanceof ApiError && e.plugin?.left) toast(cut(`${plugin.name}'s export: ${e.plugin.left}`, MESSAGE_MAX), "warning");
    return null;
  }
}

/** The plugins' export formats, after LBD's buttons in Figure → Export. `from`: the figure as
 *  shown, asked when a button is pressed. */
export function PluginExportButtons({ from }: { from: () => ExportFrom }) {
  const { on } = usePlugins();
  const toast = useToast();
  return (
    <>
      {exportersFor(on, "figure").map(({ plugin, part }) => (
        <button key={`${plugin.id}/${part.name}`} title={`${part.help ? `${part.help} ` : ""}${part.title} (${part.suffix}), from ${plugin.name}`}
          onClick={() => void exportWith(toast, plugin, part, from())}>
          {part.title}
        </button>
      ))}
    </>
  );
}

/** The plugins' formats in Explore's Save as CSV dialog: a panel's numbers (`session`) or its
 *  whole file; nothing without plugins. */
export function PluginDataExports({ from, onSaved }: { from: ExportFrom; onSaved: () => void }) {
  const { on } = usePlugins();
  const toast = useToast();
  const offered = exportersFor(on, from.session ? "panel" : "file");
  if (offered.length === 0) return null;
  return (
    <div className="plugin-exports">
      <span className="muted small">Other formats:</span>
      {offered.map(({ plugin, part }) => (
        <button type="button" key={`${plugin.id}/${part.name}`}
          title={`${part.help ? `${part.help} ` : ""}${part.takes === "file" ? "The whole file" : "The numbers this panel shows"} as ${part.title} (${part.suffix}), from ${plugin.name}`}
          onClick={() => void exportWith(toast, plugin, part, from).then((path) => path && onSaved())}>
          {part.title}
        </button>
      ))}
    </div>
  );
}

// ---- the status bar ------------------------------------------------------------------------------------

/** The plugins' items in the status bar: the text each one's function gives. */
export function PluginStatusItems() {
  const { on } = usePlugins();
  // an item without a function has its words from `text` and LBD's counts (plan 35 §18, the
  // status bar's box): not drawn until that is built, so nothing is called that isn't there
  const items = contributions(on, "status_items").filter(({ part }) => !!part.function);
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
  const text = valueText(answer.value);
  const who = part.title ? `${part.title} (${plugin.name})` : plugin.name;
  return (
    <span className="plugin-status small" title={text.length > STATUS_MAX ? `${text}\n${who}` : who}>
      {cut(text, STATUS_MAX)}
    </span>
  );
}

