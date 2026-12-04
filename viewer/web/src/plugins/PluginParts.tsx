// The places a plugin can use, drawn by LBD from the plugins' manifests (plan 30d; the store:
// plugins.ts). A plugin declares; LBD draws every part in LBD's own look, after LBD's own items,
// and only while the plugin is on (off means gone). A part whose content comes from the plugin
// (a view's list, a Library section, a panel tab, a status item) calls its function when shown,
// and again when the plugins change.

import { useEffect, useState } from "react";
import type { CSSProperties, ReactNode, RefObject } from "react";

import { api } from "../api";
import type { Json, JsonObject, PluginSettings as PluginSettingValues } from "../api";
import type { SchemaNode } from "../jsonTools";
import type { MenuEntry } from "../menu";
import { ShowInOutput } from "../OutputPanel";
import { useResizable } from "../resizable";
import { SchemaForm } from "../SchemaForm";
import { useToast } from "../toast";
import { CloseButton } from "../ui/buttons";
import { FoldMark, useFolds } from "../ui/Fold";
import { Problem } from "../ui/messages";
import { callPlugin, contributions, failureText, filesArgs, pluginsNow, runAndSay, setPluginOn, usePlugins, valueText } from "./plugins";
import type { AnalysisPart, Contribution, InspectorTabPart, PartKind, Plugin, ViewPart } from "./plugins";

// ---- a plugin's function's answer, while a part is shown -------------------------------------------

type Answer = { value: Json; error: null } | { value: null; error: unknown } | null;

/** Call the plugin's contribution while the part is shown; again when the plugins change, or the
 *  arguments LBD fills (a panel tab's file). */
function usePluginAnswer(plugin: Plugin, kind: PartKind, name: string, args: JsonObject = {}): Answer {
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
  }, [plugin.id, kind, name, revision, argsKey]);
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

export type WorkPage = "library" | "explore" | "figure";

/** A plugin's view, with its plugin; its key: `<plugin id>/<view name>`. */
export interface OpenView {
  key: string;
  plugin: Plugin;
  view: ViewPart;
}

/** The plugins' views for one side of a work page (only of plugins that are on). */
export function useViews(side: "left" | "right", page: WorkPage): OpenView[] {
  const { on } = usePlugins();
  return contributions(on, "views")
    .filter(({ part }) => part.side === side && part.pages.includes(page))
    .map(({ plugin, part }) => ({ key: `${plugin.id}/${part.name}`, plugin, view: part }));
}

/** An open view by its key; null when its plugin is off now (off means gone). */
export function findView(views: OpenView[], key: string | null): OpenView | null {
  return key === null ? null : (views.find((v) => v.key === key) ?? null);
}

interface BarItem {
  id: string;
  icon: string;
  title: string;
  plugin?: string;
}

/** A column of view buttons at the page's edge (VS Code's activity bar): a click opens that view
 * in this side's bar; clicking the open one closes it. Left: LBD's Files, then the plugins' views;
 * right: the plugins' views only. Each icon's tooltip names its view and, for a plugin's, the plugin. */
export function ActivityBar({ side, views, open, onOpen }: { side: "left" | "right"; views: OpenView[]; open: string | null; onOpen: (id: string | null) => void }) {
  const own: BarItem[] = side === "left" ? [{ id: "files", icon: "▤", title: "Files" }] : [];
  const plugins: BarItem[] = views.map((v) => ({ id: v.key, icon: v.view.title.charAt(0).toUpperCase(), title: v.view.title, plugin: v.plugin.name }));
  const button = (b: BarItem) => (
    <button
      key={b.id}
      className={"activity-item" + (open === b.id ? " active" : "")}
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
      {own.length > 0 && plugins.length > 0 && <div className="activity-sep" role="separator" />}
      {plugins.map(button)}
    </nav>
  );
}

/** A side bar holding a plugin's view; its width dragged at its inner edge (remembered per side). */
export function PluginSideBar({ side, open, onClose, container }: { side: "left" | "right"; open: OpenView; onClose: () => void; container: RefObject<HTMLElement | null> }) {
  const size = useResizable({ key: `lbd.pluginView.${side}`, initial: side === "left" ? 270 : 300, min: 180, maxShare: 0.5, side, container });
  return (
    <aside className={`side-bar ${side}`} aria-label={open.view.title} style={{ width: size.width } as CSSProperties}>
      <PluginSideView open={open} onClose={onClose} />
      <div className={`side-bar-handle ${side}`} aria-label={`Width of ${open.view.title}`} {...size.handle} />
    </aside>
  );
}

/** A plugin's view in a side bar: LBD draws the list its function returns. */
function PluginSideView({ open, onClose }: { open: OpenView; onClose: () => void }) {
  const { plugin, view } = open;
  const answer = usePluginAnswer(plugin, "views", view.name);
  return (
    <div className="plugin-view">
      <div className="plugin-view-head">
        <strong>{view.title}</strong>
        <span className="muted small">{plugin.name}</span>
        <span className="spacer" />
        <CloseButton what={view.title} onClick={onClose} />
      </div>
      <PluginList plugin={plugin} part={view} answer={answer} />
    </div>
  );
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
  const answer = usePluginAnswer(plugin, "status_items", part.name);
  if (answer === null) return null;
  if (answer.error !== null)
    return (
      <span className="plugin-status small failed" title={failureText(plugin, part, answer.error)}>
        ⚠ {plugin.name}
      </span>
    );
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
