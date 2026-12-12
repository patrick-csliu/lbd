// The places a plugin can use, drawn by LBD from the plugins' manifests (plan 30d; the store:
// plugins.ts). A plugin declares; LBD draws every part in LBD's own look, after LBD's own items,
// and only while the plugin is on (off means gone). A part whose content comes from the plugin
// (a view's list, an Inspector tab, a status item) calls its function when shown,
// and again when the plugins change. What it shows of the answer is bounded (plugins.ts cut,
// ROWS_MAX; the server refuses answers over 256 KB).

import { createContext, useContext, useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";

import { api, ApiError } from "../api";
import type { Json, JsonObject } from "../api";
import { ContextMenu, useOutsideClose } from "../menu";
import type { MenuEntry } from "../menu";
import { useJobs } from "../JobsButton";
import { askConvert } from "./ConvertDialog";
import { ShowInOutput, showInOutput } from "../OutputPanel";
import { useToast } from "../toast";
import { FitLine } from "../ui/FitLine";
import { Problem } from "../ui/messages";
import { apart, askParameters, callPlugin, contributions, cut, endsWithAny, failureAction, failureText, fileActionSuffixes, filesArgs, formParameters, MESSAGE_MAX, pluginsNow, ROWS_MAX, runAndSay, STATUS_MAX, TEXT_MAX, usePlugins, valueText } from "./plugins";
import type { Contribution, ExporterPart, FileActionPart, InspectorTabPart, PartKind, Plugin, StatusItemPart, ViewPart } from "./plugins";
import { actionUsed, starredActions } from "./ActionsRow";
import { pluginEntries } from "./pluginMenus";
import { openPluginWindow } from "./PluginScreen";
import { countedText, useStatusCountProblems, useStatusCounts } from "./statusCounts";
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
 *  start or end, or its `refresh`). Not while it is hidden (PartShown): then the last answer
 *  stays. `ask` false: nothing is asked (a status item without a function). */
function usePluginAnswer(plugin: Plugin, kind: PartKind, name: string, args: JsonObject = {}, again = "", ask = true): Answer {
  const { revision } = usePlugins();
  const shown = useContext(PartShown);
  // the answer with what it was asked for: an answer about another file is never shown
  const [answer, setAnswer] = useState<{ key: string; about: string; answer: Answer }>({ key: "", about: "", answer: null });
  const argsKey = JSON.stringify(args);
  const about = JSON.stringify([plugin.id, kind, name, argsKey]);
  const key = JSON.stringify([about, revision, again]);
  useEffect(() => {
    if (!ask || !shown || answer.key === key) return;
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
  }, [key, shown, ask]);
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
export function convertersTip(found: { plugin: Plugin; title: string }[]): string {
  return `Convert to a new .lbd file next to it, with ${found.map((c) => `${c.title} (${c.plugin.name})`).join(" or ")}. The file itself is not changed.`;
}

/** What the plugins offer for `paths`: one file, its file actions; several, the actions on
 *  selected files. Each with its plugin, in the plugins' order (as Settings → Plugins lists them),
 *  each plugin's in its manifest's order. `converting`: LBD's own Convert to .lbd… is offered, so
 *  a plugin's file action that only runs its converter is left out (it adds nothing twice). */
export function offeredFor(on: Plugin[], paths: string[], converting = false): { plugin: Plugin; kind: "file_actions" | "actions"; parts: Contribution[] }[] {
  const one = paths.length === 1;
  return on
    .map((plugin) =>
      one
        ? { plugin, kind: "file_actions" as const, parts: plugin.parts.file_actions.filter((a) => offeredOn(plugin, a, paths[0]) && !(converting && runsConverter(a))) }
        : { plugin, kind: "actions" as const, parts: plugin.parts.actions as Contribution[] },
    )
    .filter((b) => b.parts.length > 0);
}

type Toast = (text: string, kind?: "info" | "warning" | "error", action?: { label: string; onClick: () => void }) => void;

/** The plugins' entries for the right-click menu of a file (`paths`: it alone) or of several
 * selected files, after LBD's own, behind a line: LBD's own **Convert to .lbd…** first when a
 * converter of a plugin that is on takes them (plan 35 §13), then the actions you starred
 * (ActionsRow.tsx), then the plugins' all: a few as they are, more under **Plugin actions ▸**. */
export function pluginFileEntries(toast: Toast, paths: string | string[]): MenuEntry[] {
  const files = typeof paths === "string" ? [paths] : paths;
  const on = pluginsNow().on;
  const converters = convertersFor(on, files);
  const starred = starredActions();
  const groups = offeredFor(on, files, converters.length > 0).map(({ plugin, kind, parts }) => ({
    plugin,
    entries: parts.map((part) => {
      const id = `${plugin.id}/${kind}/${part.name}`;
      return {
        id,
        label: part.title,
        title: part.help ? `${part.help} (${plugin.name})` : plugin.name,
        onClick: () => {
          actionUsed(id);
          void runAndSay(toast, plugin, kind, part, {}, files);
        },
      };
    }),
  }));
  const theirs = pluginEntries(groups);
  const short = theirs.every((e) => e !== "-" && !e.items);
  const entries: MenuEntry[] = [
    ...(converters.length > 0 ? [{ label: "Convert to .lbd…", title: convertersTip(converters), onClick: () => void askConvert(toast, files) }] : []),
    ...(short ? theirs : [...groups.flatMap((g) => g.entries.filter((e) => starred.includes(e.id)).map((e) => ({ ...e, hint: g.plugin.name }))), { label: "Plugin actions", items: theirs }]),
  ];
  return entries.length ? ["-", ...entries] : [];
}

/** The plugins' tabs in the Inspector of `page` (ids `plugin:<plugin id>/<tab name>`), about the
 *  open file `path` (a tab that declares the file gets it). */
export function usePanelTabs(page: "explore" | "figure", path: string): { id: string; label: string; content: () => ReactNode }[] {
  const { on } = usePlugins();
  const tabs = contributions(on, "inspector_tabs").filter(({ part }) => part.pages.includes(page));
  return tabs.map(({ plugin, part }) => ({ id: `plugin:${plugin.id}/${part.name}`, label: apart(tabs, { plugin, part }), content: () => <PanelTab plugin={plugin} tab={part} path={path} /> }));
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

/** The plugins' export formats, after LBD's buttons in Figure → Export: one as a button, more in one
 *  **More formats ▾**, by plugin, so the figure keeps its room (F-3221). `from`: the figure as shown,
 *  asked when a format is chosen. */
export function PluginExportButtons({ from }: { from: () => ExportFrom }) {
  const { on } = usePlugins();
  const toast = useToast();
  const button = useRef<HTMLButtonElement>(null);
  const [at, setAt] = useState<{ x: number; y: number } | null>(null);
  const offered = exportersFor(on, "figure");
  const tip = (plugin: Plugin, part: ExporterPart) => `${part.help ? `${part.help} ` : ""}${part.title} (${part.suffix}), from ${plugin.name}`;
  if (offered.length === 0) return null;
  if (offered.length === 1) {
    const [{ plugin, part }] = offered;
    return (
      <button title={tip(plugin, part)} onClick={() => void exportWith(toast, plugin, part, from())}>
        {part.title}
      </button>
    );
  }
  const plugins = [...new Set(offered.map((o) => o.plugin))];
  return (
    <>
      <button
        ref={button}
        aria-haspopup="menu"
        aria-expanded={at !== null}
        title={`The plugins' formats: ${offered.map((o) => o.part.title).join(", ")}`}
        onClick={() => {
          const r = button.current!.getBoundingClientRect();
          setAt(at ? null : { x: r.left, y: r.bottom + 2 });
        }}
      >
        More formats ▾
      </button>
      {at && (
        <ContextMenu
          label="More formats"
          opener={button}
          onClose={() => setAt(null)}
          menu={{
            ...at,
            items: pluginEntries(
              plugins.map((plugin) => ({
                plugin,
                entries: offered.filter((o) => o.plugin === plugin).map(({ part }) => ({ label: part.title, title: tip(plugin, part), onClick: () => void exportWith(toast, plugin, part, from()) })),
              })),
            ),
          }}
        />
      )}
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

// ---- the status bar (plan 35 §2.2, §18) ------------------------------------------------------------

/** What a status item's box does on a click: open a page (LBD's or a plugin's), or the Library
 *  with a search. */
export interface StatusActions {
  onPage: (page: string) => void;
  onLibrarySearch: (q: string) => void;
}

/** The plugins' items in the status bar: each one's text (from `text` and LBD's counts, or what its
 *  function returns); a click opens its box. */
export function PluginStatusItems(props: StatusActions) {
  const { on } = usePlugins();
  const items = contributions(on, "status_items");
  if (items.length === 0) return null;
  const keyOf = ({ plugin, part }: (typeof items)[number]) => `${plugin.id}/${part.name}`;
  const item = (it: (typeof items)[number]) => <StatusItem key={keyOf(it)} plugin={it.plugin} part={it.part} {...props} />;
  return (
    <FitLine
      className="plugin-status-line"
      gap={12}
      moreWidth={44}
      items={items.map((it) => ({ key: keyOf(it), node: item(it) }))}
      more={(hidden) => (hidden.length > 0 ? <MoreStatusItems>{items.filter((it) => hidden.includes(keyOf(it))).map(item)}</MoreStatusItems> : null)}
    />
  );
}

/** "+3 ▴": the status items the bar has no room for, in a list above it; each works as in the bar. */
function MoreStatusItems({ children }: { children: ReactNode[] }) {
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  const ref = useRef<HTMLDivElement>(null);
  return (
    <>
      <button ref={button} className="link plugin-status small" aria-haspopup="dialog" aria-expanded={open} title="More status items of plugins" onClick={() => setOpen(!open)}>
        +{children.length} ▴
      </button>
      {open && (
        <StatusList boxRef={ref} opener={button} onClose={() => setOpen(false)}>
          {children}
        </StatusList>
      )}
    </>
  );
}
function StatusList({ boxRef, opener, onClose, children }: { boxRef: React.RefObject<HTMLDivElement | null>; opener: React.RefObject<HTMLButtonElement | null>; onClose: () => void; children: ReactNode }) {
  const onKeyDown = useOutsideClose(boxRef, onClose, opener);
  return (
    <div ref={boxRef} className="plugin-status-more" role="dialog" aria-label="More status items" onKeyDown={onKeyDown}>
      {children}
    </div>
  );
}

/** Where an item's box goes: above it, at its right edge, at least 8 px inside the window (F-3209). */
function boxPlace(item: HTMLElement): React.CSSProperties {
  const r = item.getBoundingClientRect();
  const width = Math.min(300, window.innerWidth - 16);
  return { width, left: Math.max(8, Math.min(r.right - width, window.innerWidth - width - 8)), bottom: window.innerHeight - r.top + 2 };
}

/** Whether the element is on screen (in the window, not hidden) and the window is shown: a status
 *  item's `refresh` asks only then. */
function useOnScreen(el: HTMLElement | null): boolean {
  const [seen, setSeen] = useState(true);
  const [shown, setShown] = useState(() => document.visibilityState === "visible");
  useEffect(() => {
    const changed = () => setShown(document.visibilityState === "visible");
    document.addEventListener("visibilitychange", changed);
    return () => document.removeEventListener("visibilitychange", changed);
  }, []);
  useEffect(() => {
    if (!el || typeof IntersectionObserver === "undefined") return;
    const o = new IntersectionObserver((entries) => setSeen(entries.some((e) => e.isIntersecting)));
    o.observe(el);
    return () => o.disconnect();
  }, [el]);
  return !!el && seen && shown;
}

/** One `(name, value)` row of a status item's answer; any other item of a list is a row of its own
 *  text; a `Count` (title and search) is LBD's to count, so not a row here. */
type StateRow = { name: string | null; value: string };
function stateRows(value: Json): StateRow[] {
  const items = Array.isArray(value) ? value : [value];
  return items.flatMap((v): StateRow[] => {
    if (Array.isArray(v) && v.length === 2) return [{ name: valueText(v[0]), value: valueText(v[1]) }];
    if (v !== null && typeof v === "object" && !Array.isArray(v) && Object.keys(v).sort().join() === "search,title") return [];
    return [{ name: null, value: valueText(v) }];
  });
}

function StatusItem({ plugin, part, onPage, onLibrarySearch }: { plugin: Plugin; part: StatusItemPart } & StatusActions) {
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [el, setEl] = useState<HTMLDivElement | null>(null);
  const [tick, setTick] = useState(0);
  // asked again when one of the plugin's jobs starts or ends ("2 fits running"), and on `refresh`
  const jobs = useJobs()
    .filter((j) => j.owner === plugin.id)
    .map((j) => `${j.id}:${j.state}`)
    .join(" ");
  const answer = usePluginAnswer(plugin, "status_items", part.name, {}, `${jobs}|${tick}`, !!part.function);
  const { counts, problem } = useStatusCounts(plugin.id, part.name);
  // hidden while that count is known to be 0, and until the page has the counts (so it doesn't
  // show "…" for a moment); a count LBD doesn't know (the Library still reading the folders, a
  // pattern not finished) or a refused one shows it, with its "?" (review p35-install #3)
  const zero = part.hide_when_zero ? counts?.find((c) => c.name === part.hide_when_zero) : undefined;
  const hidden = !!part.hide_when_zero && (zero === undefined || (zero.refused === null && !zero.unchecked && zero.count === 0));
  const onScreen = useOnScreen(hidden ? null : el);
  // `refresh`: asked again so many seconds after its last answer, while the item is on screen and
  // the window shown; not after a failure (or a time limit): then only at the next event
  useEffect(() => {
    if (!part.refresh || !part.function || answer === null || answer.error !== null || !onScreen) return;
    const id = window.setTimeout(() => setTick((t) => t + 1), part.refresh * 1000);
    return () => window.clearTimeout(id);
  }, [answer, onScreen, part.refresh, part.function]);
  useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent) => {
      if (el && !el.contains(e.target as Node)) setOpen(false);
    };
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", away);
      document.removeEventListener("keydown", esc);
    };
  }, [open, el]);
  if (hidden) return null;

  const who = part.title ? `${part.title} (${plugin.name})` : plugin.name;
  if (!part.text && answer?.error) {
    // its text is the function's, which failed: said in the tooltip; a click shows the plugin's
    // log for it (Show in Output)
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
  let text: string;
  if (part.text) text = countedText(part.text, counts);
  else if (answer === null) return null; // not answered yet
  else if (Array.isArray(answer.value)) text = part.title ?? plugin.name; // rows: the box holds them
  else text = valueText(answer.value);

  const rules = counts ?? [];
  const rows = answer && answer.error === null ? stateRows(answer.value) : [];
  // without `text`, a plain text answer is the item's words, not a row of its box
  const state = !part.text && !Array.isArray(answer?.value) ? [] : rows;
  const buttons = (part.buttons ?? []).flatMap((b) => statusButton(plugin, b, toast, onPage));
  const close = () => setOpen(false);
  return (
    <div className="plugin-status-item" ref={setEl}>
      <button
        className="link plugin-status small"
        aria-expanded={open}
        aria-haspopup="dialog"
        title={`${text}\n${who} · Click: its box`}
        onClick={() => setOpen(!open)}
      >
        {cut(text, STATUS_MAX)}
        {open ? " ▴" : ""}
      </button>
      {open && el && (
        <div className="plugin-status-box" style={boxPlace(el)} role="dialog" aria-label={part.title ?? plugin.name}>
          <div className="plugin-box-head">
            <strong>{part.title ?? plugin.name}</strong>
            <span className="muted small">plugin · {plugin.id}</span>
          </div>
          {problem && <p className="small job-error">{problem}</p>}
          {rules.length > 0 && (
            <section aria-label="Files in the Library">
              <div className="plugin-status-part muted small">Files in the Library</div>
              {rules.map((r, i) => (
                <div key={i} className="plugin-status-row">
                  {r.refused ? (
                    <span className="muted" title={`Not counted: its search ${r.search} is refused: ${r.refused}`}>
                      {r.title}
                    </span>
                  ) : (
                    <button
                      className="link"
                      title={`Open the Library with the search ${r.search}`}
                      onClick={() => {
                        close();
                        onLibrarySearch(r.search);
                      }}
                    >
                      {r.title}
                    </button>
                  )}
                  <span className="plugin-status-count" title={r.unchecked ? `Not counted now: ${r.unchecked}. LBD counts it again shortly.` : undefined}>
                    {r.refused || r.unchecked ? "⚠" : r.count === null ? "…" : r.count}
                  </span>
                </div>
              ))}
            </section>
          )}
          {part.function && answer === null && <Asking plugin={plugin} />}
          {part.function && answer?.error ? (
            <PartFailure plugin={plugin} part={part} error={answer.error} />
          ) : (
            state.length > 0 && (
              <section aria-label="State">
                <table className="plugin-facts">
                  <tbody>
                    {firstRows(state).map((r, i) => (
                      <tr key={i}>
                        {r.name === null ? <td colSpan={2}>{cut(r.value, MESSAGE_CELL)}</td> : (
                          <>
                            <th>{cut(r.name, STATUS_MAX)}</th>
                            <td>{cut(r.value, MESSAGE_CELL)}</td>
                          </>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
                <MoreRows total={state.length} />
              </section>
            )
          )}
          {buttons.length > 0 && (
            <div className="plugin-box-actions">
              {buttons.map((b) => (
                <button
                  key={b.key}
                  title={b.tip}
                  onClick={() => {
                    close();
                    b.run();
                  }}
                >
                  {b.title}
                </button>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

/** A plugin's counting rules that LBD refused (plan 35 §18), on its card: which rule and why. */
export function StatusCountProblems({ pluginId }: { pluginId: string }) {
  const problems = useStatusCountProblems(pluginId);
  return (
    <>
      {problems.map((p) => (
        <Problem key={p}>{p}</Problem>
      ))}
    </>
  );
}

/** A button of a status item's box: one of the plugin's own commands, file actions or pages
 *  ("<kind>/<name>", checked by the manifest), by its title; the tooltip says what it does. */
function statusButton(plugin: Plugin, button: string, toast: Toast, onPage: (page: string) => void): { key: string; title: string; tip: string; run: () => void }[] {
  const [kind, name] = button.split("/", 2);
  if (kind === "commands" || kind === "file_actions") {
    const part = (plugin.parts[kind] as Contribution[]).find((p) => p.name === name);
    if (!part) return [];
    const tip = kind === "commands" ? `Runs “${part.title}”` : `Runs “${part.title}” on the file selected in the Library`;
    return [{ key: button, title: part.title, tip: part.help ? `${tip}: ${part.help}` : tip, run: () => void runAndSay(toast, plugin, kind, part) }];
  }
  if (kind === "pages") {
    const page = plugin.parts.pages.find((p) => p.name === name);
    if (!page) return [];
    const window = page.opens === "window";
    return [{
      key: button,
      title: page.title,
      tip: window ? `Opens the window “${page.title}”` : `Opens the page “${page.title}”`,
      run: () => (window ? openPluginWindow(plugin, page) : onPage(`plugin:${plugin.id}/${page.name}`)),
    }];
  }
  return [];
}
