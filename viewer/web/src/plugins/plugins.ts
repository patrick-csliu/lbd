// The page's plugin store (plan 30d, 2a): the plugins the server found (GET /api/plugins), with
// their manifests. Every part a plugin adds is drawn by LBD from these manifests (PluginParts.tsx,
// AppMenu.tsx); nothing of a plugin is written in the page.
//
// The list is read when a part first asks for it, and again when the server says it changed: the
// long poll's "plugins_changed" event carries the list's revision (App.tsx → pluginsChanged), sent
// after a plugin is turned on or off, added, removed, its settings saved, or turned off because
// its files changed. So turning a plugin on in one browser tab shows its parts in every tab.
// **Off means gone**: only plugins that are on (and usable) give parts.

import { useSyncExternalStore } from "react";

import { api, ApiError, baseName, IMAGE_ENDINGS, isLive, LIVE_FIGURE_TIP, liveFigureMessage } from "../api";
import type { Json, JsonObject, PluginCallResult, PluginInfo, PluginList, WindowAsked } from "../api";
import type { MenuEntry } from "../menu";
import { showInOutput } from "../OutputPanel";
import { askProposals } from "./proposals";
import { askConvert } from "./ConvertDialog";
import { openWindow } from "./pluginWindows";

// ---- what the page reads of a manifest (lbd/plugins/manifest.py; only the places 30d draws) ----

/** Every contribution has these (manifest.py `Contribution`). */
export interface Contribution {
  name: string;
  title: string;
  help?: string | null;
  function?: string | null;
  /** its parameters (JSON Schema per parameter), for the kinds that have them */
  parameters?: Record<string, JsonObject>;
}

export interface CommandPart extends Contribution {
  /** ("folder" is refused by the manifest's check: not supported yet) */
  on: "nothing" | "selected_files";
}
export interface FileActionPart extends Contribution {
  converter?: string | null;
  /** only on files with these endings (empty: .lbd files; for a converter's, the converter's endings) */
  suffixes: string[];
  /** the user may give it a key (plan 35 §1); the plugin never names the key */
  shortcut?: boolean;
}
/** A converter or a reader (plan 30e): the file endings it takes (its signature is checked by LBD). */
export interface FilesPart extends Contribution {
  suffixes: string[];
}
export interface ViewPart extends Contribution {
  side: "left" | "right";
  /** the work pages it is on: "library", "explore", "figure", or the name of one of its plugin's own work pages */
  pages: string[];
  prefers: "float" | "push";
  /** an SVG or PNG in the plugin's package (api.pluginIcon) */
  icon?: string | null;
}
export interface InspectorTabPart extends Contribution {
  pages: ("explore" | "figure")[];
}
export interface StatusItemPart {
  name: string;
  title?: string | null;
  /** gives its text (without `text`) and its box's rows; absent when `text` alone gives the words */
  function?: string | null;
  // plan 35 §2.2/§18 (read by the manifest; drawn by the status bar's box)
  /** counting rules LBD counts in the Library: a title and a Library search each */
  counts?: { name: string; title: string; search: string }[];
  /** the text in the bar, with {count name} placeholders */
  text?: string | null;
  /** one of its counts: hidden while that count is 0 */
  hide_when_zero?: string | null;
  /** buttons in its box: "commands/<name>", "file_actions/<name>", "pages/<name>" */
  buttons?: string[];
  /** seconds (at least 10) between askings while it is on screen */
  refresh?: number | null;
}
export interface ExporterPart extends Contribution {
  suffix: string;
  /** what it is handed: the data file, the numbers as shown, or the figure (as SVG) */
  takes: "file" | "table" | "figure";
}
export interface AnalysisPart extends Contribution {
  offered_on: string[];
  /** a tab of its own in Explore's Inspector (AnalysisTab.tsx); null: a card under Processing */
  tab?: string | null;
  start?: string | null;
  /** says which further fields the settings chosen need (a user's script: its own settings) */
  describe?: string | null;
  /** one call per curve (false: the whole map together) */
  per_trace?: boolean;
  /** **Show data** beside the box that draws its results */
  hide_data?: boolean;
  parameters: Record<string, JsonObject>;
}
export interface PagePart extends Contribution {
  /** its screen: an HTML file in the plugin's package, shown sandboxed (PluginScreen.tsx) */
  ui: string;
  /** a work page (with the left bar) or a settings-like page */
  kind: "work" | "settings";
  /** in the top bar, or as a floating window (a later part of plan 30) */
  opens?: "page" | "window";
  /** LBD's Files view and the row of file tabs */
  files: boolean;
  /** what its Files view lists: "lbd", "style", "image", or its own endings (".demo") */
  file_kinds: string[];
  icon?: string | null;
  // plan 35 §11 (pages with `files`) and §8 (window pages); read by the manifest
  files_list?: "library" | "folders";
  empty_folders?: "show" | "hide";
  /** a window's starting [width, height] in px */
  size?: [number, number];
  resizable?: boolean;
  /** how many windows of this page may be open at once */
  copies?: number | "any";
}

/** The kinds of contribution the page draws, by the manifest's names. */
export interface Parts {
  commands: CommandPart[];
  file_actions: FileActionPart[];
  actions: Contribution[];
  views: ViewPart[];
  inspector_tabs: InspectorTabPart[];
  status_items: StatusItemPart[];
  exporters: ExporterPart[];
  analyses: AnalysisPart[];
  pages: PagePart[];
  themes: Contribution[];
  converters: FilesPart[];
  readers: FilesPart[];
  /** background automation (plan 30e, lane 3e): off until turned on for a folder */
  automations: AutomationPart[];
  // read for the card's "What it adds" and Figure's options (the server draws and calls them)
  operations: OfferedPart[];
  value_forms: OfferedPart[];
  plot_types: OptionsPart[];
  drawing_additions: OptionsPart[];
  axis_formats: Contribution[];
  plot_options: PlotOptionPart[];
  style_presets: Contribution[];
  extractors: ExtractorPart[];
}
/** An operation, a value form: the plot types it is offered on. */
export interface OfferedPart extends Contribution {
  offered_on?: string[];
}
/** A plot type or a drawing addition: its options (JSON Schema per option), set in a figure's view. */
export interface OptionsPart extends OfferedPart {
  options?: Record<string, JsonObject>;
  /** a plot type's: one of LBD's own plot types it is drawn as where the plugin isn't (plan 35 §19a) */
  fallback?: string;
  /** a plot type's: Explore's cursors work on it (plain data axes) */
  explore_cursors?: boolean;
}
/** Options on LBD's own plot types (`kinds`), set at `lbd.<kind>.plugins."<id>:<name>"`. */
export interface PlotOptionPart extends Contribution {
  kinds: string[];
  options: Record<string, JsonObject>;
}
/** Library columns made from each file's header. */
export interface ExtractorPart extends Contribution {
  columns: { name: string; title: string }[];
}
export interface AutomationPart extends Contribution {
  /** the files it acts on, by their endings */
  suffixes: string[];
}
export type PartKind = keyof Parts;

/** A plugin as the page uses it: its listing and its manifest's contributions. */
export interface Plugin {
  id: string;
  name: string;
  version: string;
  info: PluginInfo;
  parts: Parts;
  /** its settings (JSON Schema per setting), as the manifest declares them */
  settings: Record<string, JsonObject>;
}

const KINDS: PartKind[] = [
  "commands", "file_actions", "actions", "views", "inspector_tabs",
  "status_items", "exporters", "analyses", "pages", "themes", "converters", "readers", "automations",
  "operations", "value_forms", "plot_types", "drawing_additions", "axis_formats", "plot_options", "style_presets", "extractors",
];

function partsOf(manifest: JsonObject | null): Parts {
  const c = (manifest?.contributions ?? {}) as Record<string, unknown>;
  const parts = {} as Record<PartKind, unknown[]>;
  for (const k of KINDS) parts[k] = Array.isArray(c[k]) ? (c[k] as unknown[]) : [];
  return parts as unknown as Parts;
}

function pluginOf(info: PluginInfo): Plugin {
  return {
    id: info.id,
    name: info.name,
    version: info.version,
    info,
    parts: partsOf(info.manifest),
    settings: ((info.manifest?.settings ?? {}) as Record<string, JsonObject>),
  };
}

// ---- the store ----------------------------------------------------------------------------------

export interface PluginStore {
  /** false: the viewer was started with --no-plugins */
  enabled: boolean;
  revision: number;
  /** every plugin found (on or off) */
  all: Plugin[];
  /** the plugins that are on: the ones whose parts are drawn */
  on: Plugin[];
  /** why the list couldn't be read (it is read again soon, and at the next change) */
  problem: string | null;
}

let store: PluginStore = { enabled: true, revision: -1, all: [], on: [], problem: null };
const listeners = new Set<() => void>();
let started = false;
// the read running now, and the one asked for while it runs (one more, shared by every caller)
let current: Promise<void> | null = null;
let pending: Promise<void> | null = null;
// a failed read is tried again: after 2 s, then twice as long each time, at most a minute
const RETRY_FIRST = 2000;
const RETRY_MAX = 60000;
let retryDelay = 0;
let retryTimer: number | undefined;

function take(list: PluginList) {
  const all = list.plugins.map(pluginOf);
  store = {
    enabled: list.enabled,
    revision: list.revision,
    all,
    on: all.filter((p) => p.info.on && p.info.usable && p.info.manifest !== null),
    problem: null,
  };
}

/** Read the list; the promise resolves once a read that started after this call has ended, so
 *  the caller sees the list as it is now. */
function read(): Promise<void> {
  if (current) {
    pending ??= current.then(() => {
      pending = null;
      return read();
    });
    return pending;
  }
  current = (async () => {
    window.clearTimeout(retryTimer);
    try {
      take(await api.plugins());
      retryDelay = 0;
    } catch (e) {
      retryDelay = retryDelay ? Math.min(2 * retryDelay, RETRY_MAX) : RETRY_FIRST;
      store = {
        ...store,
        problem: `The plugins can't be read now (${e instanceof Error ? e.message : String(e)}). LBD tries again in ${Math.round(retryDelay / 1000)} s; if it goes on, check that LBD Viewer is still running.`,
      };
      retryTimer = window.setTimeout(() => void read(), retryDelay);
    }
    listeners.forEach((f) => f());
  })().finally(() => {
    current = null;
  });
  return current;
}

/** Read the list the first time something asks for it. */
function start() {
  if (started) return;
  started = true;
  void read();
}

/** The server said the list changed (the long poll's "plugins_changed"; `revision` its number),
 *  or the page came back after a sleep (no revision): read it again unless this one is known. */
export function pluginsChanged(revision?: number) {
  if (revision !== undefined && revision === store.revision && store.problem === null) return;
  if (!started) return; // nothing drawn from it yet: read when first asked
  void read();
}

function subscribe(f: () => void) {
  start();
  listeners.add(f);
  return () => {
    listeners.delete(f);
  };
}
const snapshot = () => store;

/** The plugins, kept current; a part redraws when they change. */
export function usePlugins(): PluginStore {
  return useSyncExternalStore(subscribe, snapshot, snapshot);
}

/** The store as it is now, for code that isn't a component (a right-click menu being built). */
export function pluginsNow(): PluginStore {
  start();
  return store;
}

/** `title`, with its plugin's name when another plugin's entry in the same list has that title too (F-3207). */
export function apart(list: { plugin: Plugin; part: { title: string } }[], { plugin, part }: { plugin: Plugin; part: { title: string } }): string {
  return list.some((o) => o.plugin.id !== plugin.id && o.part.title === part.title) ? `${part.title} (${plugin.name})` : part.title;
}

/** Every contribution of `kind` of the given plugins, each with its plugin: in the plugins' order
 *  (by id), each plugin's in its manifest's order. */
export function contributions<K extends PartKind>(plugins: Plugin[], kind: K): { plugin: Plugin; part: Parts[K][number] }[] {
  return plugins.flatMap((plugin) => (plugin.parts[kind] as Parts[K][number][]).map((part) => ({ plugin, part })));
}

// ---- a plugin's own pages (plan 30d, 2c) --------------------------------------------------------

/** A plugin's own page; its key (the page's name in the app): `plugin:<plugin id>/<page name>`. */
export interface PluginPage {
  key: string;
  plugin: Plugin;
  part: PagePart;
}

/** The pages the plugins that are on add to the top bar (floating windows come later in plan 30). */
export function pluginPages(plugins: Plugin[]): PluginPage[] {
  return contributions(plugins, "pages")
    .filter(({ part }) => (part.opens ?? "page") === "page")
    .map(({ plugin, part }) => ({ key: `plugin:${plugin.id}/${part.name}`, plugin, part }));
}

/** The pages with the Files view and file tabs (work pages declaring `files = true`). */
export function filePages(plugins: Plugin[]): PluginPage[] {
  return pluginPages(plugins).filter((p) => p.part.kind === "work" && p.part.files);
}

/** Whether a page's Files view lists this file: its `file_kinds` ("lbd", "style", "image", or its
 * own endings such as ".demo"). */
export function pageLists(part: PagePart, path: string): boolean {
  const name = path.toLowerCase();
  return part.file_kinds.some((k) =>
    k === "lbd" ? name.endsWith(".lbd") || name.endsWith(".lbd.writing")
    : k === "style" ? name.endsWith(".lbd.json")
    : k === "image" ? IMAGE_ENDINGS.some((e) => name.endsWith(e))
    : name.endsWith(k.toLowerCase()),
  );
}

/** Whether a file that isn't LBD's is opened in Explore through a plugin's reader (its ending;
 *  LBD checks its signature when it opens it): Explore takes it, read-only (plan 30e). */
export function readerTakes(path: string): boolean {
  return !isLbdName(path) && contributions(pluginsNow().on, "readers").some(({ part }) => endsWithAny(path, part.suffixes));
}

/** Why this file can't be opened in Figure, for a greyed "Open in Figure" (null: it can): it is
 *  still being measured, or it isn't an .lbd file and only a plugin's reader shows it. */
export function notInFigure(path: string): string | null {
  if (isLive(path)) return LIVE_FIGURE_TIP;
  return readerTakes(path) ? "Figure draws .lbd files: convert this one first (Convert to .lbd…)." : null;
}

/** The message when such a file is sent to Figure and opens in Explore instead. */
export function notInFigureMessage(path: string): string {
  return isLive(path) ? liveFigureMessage(path) : `${baseName(path)} isn't an .lbd file: it opens in Explore, read-only. To make a figure of it, convert it first (Convert to .lbd…).`;
}

/** "Open in <page>" for the plugin pages that list this file, after Explore's and Figure's; for a
 *  file that isn't LBD's and that a plugin's reader opens (plan 30e), "Open in Explore" first
 *  (read-only: LBD checks the file's signature when it opens it). */
export function openInPageEntries(path: string, onOpenIn: (path: string, where: string) => void): Exclude<MenuEntry, "-">[] {
  const on = pluginsNow().on;
  const reader = isLbdName(path) ? undefined : contributions(on, "readers").find(({ part }) => endsWithAny(path, part.suffixes));
  const pages = filePages(on)
    .filter((p) => pageLists(p.part, path))
    .map((p) => ({ page: p.part.title, plugin: p.plugin.name, onClick: () => onOpenIn(path, p.key) }));
  return [
    ...(reader ? [{ label: "Open in Explore", title: `Read-only, as ${reader.plugin.name} reads it (${reader.part.title})`, onClick: () => onOpenIn(path, "explore") }] : []),
    // more than two pages: in a submenu, each with its plugin's name (F-3207)
    ...(pages.length > 2
      ? [{ label: "Open in", items: pages.map((p) => ({ label: p.page, hint: p.plugin, onClick: p.onClick })) }]
      : pages.map((p) => ({ label: `Open in ${p.page}`, title: `A page of ${p.plugin}`, onClick: p.onClick }))),
  ];
}

const isLbdName = (path: string) => /\.lbd(\.writing)?$/i.test(path);

/** Whether the file's name ends with one of `suffixes` (case doesn't matter). */
export function endsWithAny(path: string, suffixes: string[]): boolean {
  const name = path.toLowerCase();
  return suffixes.some((s) => s !== "" && name.endsWith(s.toLowerCase()));
}

/** The endings a file action is offered on: its own; none declared: a converter's endings for a
 *  file action that runs a converter (plan 30e), else .lbd files. */
export function fileActionSuffixes(plugin: Plugin, part: FileActionPart): string[] {
  if (part.suffixes.length > 0) return part.suffixes;
  if (part.converter) return plugin.parts.converters.find((c) => c.name === part.converter)?.suffixes ?? [];
  return [".lbd"];
}

// ---- turning on and off, calling ------------------------------------------------------------------

/** Turn a plugin on or off; every page's parts follow (the server's "plugins_changed"). */
export async function setPluginOn(id: string, on: boolean): Promise<void> {
  await api.pluginOn(id, on);
  await read();
}

/** Call one of a plugin's contributions in the plugin's own process; its value. */
export async function callPlugin(plugin: Plugin, kind: PartKind, name: string, args: JsonObject = {}): Promise<PluginCallResult> {
  return (await api.pluginCall(plugin.id, kind, name, args)).result;
}

/** A value a plugin returned, as one line of text (a text as it is; anything else as JSON). */
export function valueText(value: Json): string {
  return typeof value === "string" ? value : JSON.stringify(value);
}

// How much of a plugin's answer the page shows (the server refuses answers over 256 KB): a status
// item's text, a message, any other text; and the rows of a list or a panel's facts.
export const STATUS_MAX = 80;
export const MESSAGE_MAX = 300;
export const TEXT_MAX = 2000;
export const ROWS_MAX = 200;

/** `text`, at most `max` characters: cut with "…" (the whole text goes in a tooltip). */
export function cut(text: string, max: number): string {
  return text.length <= max ? text : `${text.slice(0, max - 1)}…`;
}

type Toast = (text: string, kind?: "info" | "warning" | "error", action?: { label: string; onClick: () => void }) => void;

/** Run a contribution chosen by the user (a command, a file action, an action on selected files)
 *  and say what it answered, named by the plugin; a failure says what happened, with **Show in
 *  Output** for its log. `files`: the files it was chosen on (a right-clicked file, the selected
 *  ones); LBD puts them in the parameter the manifest declares for them (`filesArgs`), and asks
 *  for the other parameters in a form first (`askParameters`); without `files`, a parameter for
 *  the selected files gets the Library's selection. */
export async function runAndSay(toast: Toast, plugin: Plugin, kind: PartKind, part: Contribution, args: JsonObject = {}, files?: string[]): Promise<void> {
  const converter = (part as FileActionPart).converter;
  if (!part.function && converter) {
    // a file action that runs one of the plugin's converters: Convert to .lbd… (plan 30e)
    await askConvert(toast, files ?? librarySelection(), `${plugin.id}:${converter}`);
    return;
  }
  if (!part.function) {
    toast(`${plugin.name}: “${part.title}” runs nothing LBD knows.`, "warning");
    return;
  }
  const filled = filesArgs(kind, part, files ?? librarySelection());
  if (kind === "commands" && (part as CommandPart).on === "selected_files" && !(files ?? librarySelection()).length) {
    toast(`${plugin.name}: “${part.title}” works on the selected files: select them in the Library first.`, "warning");
    return;
  }
  if (typeof filled === "string") {
    toast(`${plugin.name}: “${part.title}” ${filled}`, "warning");
    return;
  }
  const asked = await askParameters(plugin, part, formParameters(kind, part));
  if (asked === null) return; // cancelled
  args = { ...asked, ...args, ...filled };
  try {
    const { result: r, proposals, windows } = await api.pluginCall(plugin.id, kind, part.name, args);
    // what it handed back to write into a file is asked first (plan 30e, 3d): no "done" before that;
    // a window it opens says it by itself (plan 35 §8)
    if (r.value !== null || (!proposals?.length && !windows?.length)) {
      const said = r.value === null ? `“${part.title}” is done.` : valueText(r.value);
      toast(cut(said.startsWith(plugin.name) ? said : `${plugin.name}: ${said}`, MESSAGE_MAX));
    }
    for (const path of r.saved ?? []) toast(`Saved ${path} (${plugin.name})`);
    for (const w of r.warnings) toast(cut(w, MESSAGE_MAX), "warning");
    askProposals(toast, proposals);
    // the windows it asked to open, for the file it was run on (one file)
    const on = files ?? librarySelection();
    openAskedWindows(plugin, windows, kind === "commands" || on.length !== 1 ? null : on[0]);
  } catch (e) {
    // Stop pressed (in Jobs, where its long work is listed): said as done by you, not as a failure
    if (e instanceof ApiError && e.plugin?.failure === "stopped") toast(`${plugin.name}: “${part.title}” was stopped.`);
    // (the plugin stopped and LBD asks what to do: the question says it, not a message too)
    else if (!(e instanceof ApiError && e.plugin?.question !== undefined)) toast(cut(failureText(plugin, part, e), MESSAGE_MAX), "error", failureAction(e));
  }
}

/** Open the windows a plugin's call asked for (`lbd.plugins.OpenWindow`, plan 35 §8; the server
 *  checked they are its window pages), each for its key, with `file` as the file it is for. */
export function openAskedWindows(plugin: Plugin, windows: WindowAsked[] | undefined, file: string | null): void {
  for (const w of windows ?? []) {
    const part = plugin.parts.pages.find((x) => x.name === w.page && x.opens === "window");
    if (part) openWindow(plugin, part, { key: w.key, title: w.title, file });
  }
}

/** What a plugin's failed call says (the server's words name the plugin and what to do). */
export function failureText(plugin: Plugin, part: { title?: string | null; name: string }, e: unknown): string {
  const text = e instanceof Error ? e.message : String(e);
  return text.includes(plugin.name) ? text : `${plugin.name}: “${part.title ?? part.name}” failed: ${text}`;
}

/** Show in Output, for a failure that is a plugin's (its log, only that call). */
export function failureAction(e: unknown): { label: string; onClick: () => void } | undefined {
  const p = e instanceof ApiError ? e.plugin : undefined;
  return p ? { label: "Show in Output", onClick: () => showInOutput(p.id, p.call) } : undefined;
}

// ---- Settings → Plugins (plan 30d, 2b) --------------------------------------------------------------

/** Read the list again now (Settings → Plugins opened: crash counts change without a revision). */
export async function readPlugins(): Promise<void> {
  started = true;
  await read();
}

/** A plugin of a project folder not added yet (its manifest read by the server, nothing run), in
 *  the page's shape, so the Add dialog lists what it adds as a card does. */
export function previewPlugin(p: { id: string; name: string; version: string; usable: boolean; error: string | null; metadata: Record<string, string>; manifest: JsonObject | null }, folder: string): Plugin {
  return pluginOf({
    ...p, source: "development", plugin_dev: false, where: folder, found_by: "", on: false, changed: null,
    crashes: 0, muted: false, others: [],
  });
}

/** Start without plugins: every plugin off until the viewer is started again (as --no-plugins). */
export async function startWithoutPlugins(): Promise<void> {
  await api.pluginsStartWithout();
  await read();
}

// ---- files given to a plugin, and the form for its other parameters (plan 30d, 2d) -------------------

/**
 * Files reach a plugin only through a parameter its manifest declares (lbd/plugins/manifest.py
 * checks it): `x-lbd-kind = "file"` in a file action or a panel tab gets that file's path;
 * `"files"` in an action on selected files (or a command on them) gets the selected files' paths.
 * LBD fills it; the plugin is never handed anything it didn't declare. Elsewhere a "file"
 * parameter is typed in the form like any other.
 */
export function filledBy(kind: PartKind, schema: JsonObject): "file" | "files" | null {
  const k = schema["x-lbd-kind"];
  if (k === "files") return "files";
  if (k === "file" && (kind === "file_actions" || kind === "inspector_tabs" || kind === "automations")) return "file";
  return null;
}

/** The arguments LBD fills with `paths` (the file chosen, or the selected files), or what is
 *  missing, in words, when the contribution needs files and has none. */
export function filesArgs(kind: PartKind, part: Contribution, paths: string[]): JsonObject | string {
  const out: JsonObject = {};
  for (const [name, schema] of Object.entries(part.parameters ?? {})) {
    const by = filledBy(kind, schema);
    if (by === null) continue;
    if (paths.length === 0)
      return by === "files" ? "works on the selected files: select them in the Library first." : "works on a file: choose one first.";
    out[name] = by === "files" ? paths : paths[0];
  }
  return out;
}

/** The parameters the user sets in a form (every one LBD doesn't fill). */
export function formParameters(kind: PartKind, part: Contribution): Record<string, JsonObject> {
  return Object.fromEntries(Object.entries(part.parameters ?? {}).filter(([, schema]) => filledBy(kind, schema) === null));
}

// The Library's selected files (one, or several chosen), for an action on selected files started
// from elsewhere (☰ → Tools). Set by the Library page; empty when nothing is selected there.
let selection: string[] = [];

/** Show new files in the Library: its page, found by their names (heard by App). */
export const SHOW_IN_LIBRARY = "lbd-show-in-library";
export function showInLibrary(paths: string[]): void {
  window.dispatchEvent(new CustomEvent(SHOW_IN_LIBRARY, { detail: paths }));
}

export function setLibrarySelection(paths: string[]) {
  selection = paths;
}

export function librarySelection(): string[] {
  return selection;
}

/** A question for a contribution's parameters, shown by `PluginParametersDialog`. */
export interface ParametersQuestion {
  plugin: Plugin;
  part: Contribution;
  parameters: Record<string, JsonObject>;
  answer: (values: JsonObject | null) => void;
}

let question: ParametersQuestion | null = null;
const questionListeners = new Set<() => void>();

/** The values of `parameters`, set by the user in a form (null: cancelled); no form when there are
 *  none. One question at a time: a new one cancels the one shown. */
export function askParameters(plugin: Plugin, part: Contribution, parameters: Record<string, JsonObject>): Promise<JsonObject | null> {
  if (Object.keys(parameters).length === 0) return Promise.resolve({});
  return new Promise((resolve) => {
    question?.answer(null);
    const asked: ParametersQuestion = {
      plugin,
      part,
      parameters,
      answer: (values) => {
        if (question === asked) question = null;
        questionListeners.forEach((f) => f());
        resolve(values);
      },
    };
    question = asked;
    questionListeners.forEach((f) => f());
  });
}

/** The question shown now (for the dialog). */
export function useParametersQuestion(): ParametersQuestion | null {
  return useSyncExternalStore(
    (f) => {
      questionListeners.add(f);
      return () => {
        questionListeners.delete(f);
      };
    },
    () => question,
    () => question,
  );
}
