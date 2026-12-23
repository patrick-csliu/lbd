// Typed client for the viewer's HTTP API (python/src/lbd/viewer/server.py).

import type { View, ViewSettings } from "./ExploreView";
import type { TabNames } from "./fileName";

/** A plugin's colour theme: LBD's colour names (styles.css variables without `--`) to colours. */
export interface PluginTheme {
  id: string; // "<plugin id>/<theme name>"
  title: string;
  plugin: string; // the plugin's name
  colors: Record<string, string>;
  dark_colors: Record<string, string>;
}

/** `display.plugin_theme`: the one chosen, the one used (null: LBD's own colours), those to choose
 *  from (the plugins that are on), and why the chosen one isn't used. */
export interface PluginThemeState {
  chosen: string | null;
  theme: PluginTheme | null;
  themes: { id: string; title: string; plugin: string }[];
  note: string | null;
}

/** What a file with LBD's settings changes here (settings_file.py). */
export interface SettingsFromFile {
  settings: { key: string; now: unknown; new: unknown }[];
  /** presets that aren't here, and the name each gets */
  presets: { name: string; as: string }[];
  same: number;
  refused: string[];
  default_preset: string | null;
}

/** Where an open folder is kept: only here, synced with other computers (the files are here too), or in the cloud. */
export type FolderKind = "local" | "synced" | "online";

/** The file endings the system's Save dialog saves (server.SAVE_FORMATS). */
export type SaveFormat = "csv" | "png" | "lbd" | "svg" | "pdf" | "jpg" | "json" | "mplstyle";

/** How the viewer's pages open on this computer (opening.py, plan 40). */
export type OpenIn = "window" | "browser-window" | "tab";

/** GET /api/open-in: the setting, the way this viewer uses, and why each way can't be used here (null: it can). */
export interface OpenInState {
  open_in: OpenIn;
  opened_in: OpenIn;
  available: Record<OpenIn, string | null>;
}

export interface AppState {
  version: string;
  version_shown: string; // as people see it: 2.1.0-dev+abc1234 for a development build (19.1)
  first_start_done: boolean; // the first start's questions answered (18.8)
  check_updates: boolean | null; // ask GitHub for a newer version at a real start; null: not answered yet
  lbd_version: string;
  roots: string[];
  /** where each open folder is kept, of those that were said (FolderAdd.tsx) */
  folder_kinds: Record<string, FolderKind>;
  /** What Explore takes from a file's saved figure view, the first time (20.2). */
  explore_first_view?: string[];
  default_style: string;
  styles: string[];
  platform: string;
  config_dir: string;
  warnings: string[];
  /** where files opened from Explorer / Finder appear: the open viewer page, or a new page */
  open_files_in: OpenFilesIn;
  /** how this viewer's pages open (plan 40): LBD's own window, a Chrome or Edge window, a browser tab;
   *  absent from an older viewer (a tab) */
  opened_in?: OpenIn;
  open_data_in: OpenDataIn;
  /** the viewer's colours: "system" follows the operating system */
  theme: Theme;
  /** a plugin's colours over the theme (plan 30, 3c); absent from an older viewer */
  plugin_theme?: PluginThemeState;
  /** the Library's settings (config.LIBRARY_DEFAULTS) */
  library: LibrarySettings;
  /** memory for data (config.MEMORY_DEFAULTS, server memory_now) */
  memory: MemorySettings;
  /** Explore (config.EXPLORE_DEFAULTS) */
  explore: ExploreSettings;
  /** what the status of a file being measured shows (config.MEASUREMENTS_DEFAULTS) */
  measurements: MeasurementSettings;
  /** "100% (print size)": each calibrated screen's physical pixels per mm (config.DISPLAY_DEFAULTS, printScale.ts) */
  display: DisplaySettings;
  /** this computer's user name (suggested first when labelling users) */
  login: string;
  /** the units that get an automatic prefix, on plots and in the page's numbers (lbd.plot.units.AUTO_UNITS) */
  auto_units: string[];
  /** the default of each setting of each Settings section: {section: {"memory.maximum_gb": null, ...}} */
  defaults?: Record<string, Record<string, unknown>>;
}

/** "100% (print size)" (plan 22.11): physical pixels per mm of each calibrated screen, by its key ("1920x1080"),
 * with the physical screen size it was made on (plan 23), or a plain number from before. */
export interface DisplaySettings {
  screens: Record<string, ScreenCalibration>;
  /** what the Explore and Figure pages' file tabs show (plan 28.27; fileName.ts tabTexts) */
  tab_names: TabNames;
  /** where the Files view opens in a wide window (plan 30 §3b 3a.7): beside the page, or over it */
  files_view: FilesView;
}

/** Settings → Display → Files view (plan 30d, 2c). */
export type FilesView = "beside" | "over";

/** A screen's physical pixels per mm and its physical size; `approximate`: the automatic 96 dpi kept
 * when the screen was first seen without a calibration (plan 28.19); a plain number from before plan 23. */
export type ScreenCalibration = number | { px_per_mm: number; physical: string; approximate?: boolean };

/** The primary screen's physical size as the system reports it (GET /api/screen), or null. */
export interface ScreenSize {
  width_mm: number;
  height_mm: number;
  source: "system";
  /** the primary screen's physical pixels, when the system says (the page offers the size only on that screen) */
  width_px?: number;
  height_px?: number;
}

/** Files being measured (plan 9): show the progress, each of its parts; browser notifications. */
export interface MeasurementSettings {
  progress: boolean;
  time: boolean;
  percent: boolean;
  points: boolean;
  axes: boolean;
  notify: boolean;
}

/** A file being measured (server: live.py): its state as this computer can know it, and its
 *  progress as steady text (each part with the widest text it can take, for a box that wide). */
export interface LiveStatus {
  state: "measuring" | "elsewhere" | "silent" | "stopped" | "gone";
  /** the computer measuring it (null: not known, e.g. an older writer without a heartbeat) */
  computer: string | null;
  /** seconds since 1970 when this computer last saw it change (elsewhere, silent, stopped) */
  since: number | null;
  progress: { kind: "axes" | "percent" | "points" | "time"; text: string; width: string }[] | null;
  note?: string;
  /** no point was written into it yet: a stopped one has nothing to recover (plan 29, item 12a) */
  nothing_measured?: boolean;
}

/** Memory for data (plan 6d): GB; null = automatic (reserve) / no maximum. */
import type { KeepParts } from "./keep";

export interface ExploreSettings {
  line_traces: number; // a cursor line marks every trace up to this many
  new_panels: number; // panels a file opened for the first time gets: 1 (the first value) … 6 (16.45)
  keep: KeepParts; // the parts of a file's view brought back when it is opened again (16.44)
  looks: Record<string, Record<string, boolean>>; // per plot type: look options a new plot starts with on (18.2)
  when_data_changes: "follow" | "keep"; // a new panel's "Follow the data" (19.13)
  point_size: "small" | "large"; // Show points: 3 or 4 screen pixels (19, 3c)
}

export interface MemorySettings {
  reserve_gb: number | null;
  maximum_gb: number | null;
  /** this computer, now (read-only) */
  total_gb: number | null;
  reserve_now_gb: number | null;
  room_gb: number | null;
}

/** A summary of a map bigger than memory being made (server: summaries.Job). */
export interface SummaryJob {
  path: string;
  what: string;
  fraction: number;
  seconds: number;
  /** the bytes the data would take in memory, and the bytes free (why it is summarised) */
  need?: number;
  free?: number;
}

/** Save as CSV (server: export.py, /api/explore/export-csv): the choices of the dialog. */
export interface ExportChoice {
  numbers: "shown" | "stored" | "both";
  zoomed: boolean;
  layout: "rows" | "matrix";
  rows_are: "t" | "x";
}

/** A cut through the cursor, saved instead of the panel: a map's row or column, or a trace. */
export interface ExportCut {
  which: "row" | "column" | "trace";
  index: Record<string, number>;
  trace?: number;
}

/** Without a path: a file name, the size, and the choices that can't be made (with why). */
export interface ExportPlan {
  path: string;
  options: { stored: string | null; both: string | null; zoomed: string | null; shown?: string | null };
  error: string | null;
  estimate: { bytes: number; rows: number; columns: number; files: number; warnings: string[]; big: boolean } | null;
  left_out: string[]; // panels on other axes: a save writes one file
  columns: string[]; // the file's columns, one data point per row
  groups?: { key: string; label: string; rows: number }[]; // the whole file: its groups of values
  group?: string; // the group this plan is of
}

/** A CSV file being written (or just finished). */
export interface ExportJob extends SummaryJob {
  id: string;
  paths: string[];
  state: "writing" | "done" | "cancelled" | "failed";
  error: string | null;
}

/** A file saved with a preset (Styles → Files using it…): `style_name` is the preset's name or one
 *  of its old names; `group` compares its saved style with this computer's preset (plan 30 §3c). */
export interface StyleUser {
  path: string;
  folder: string;
  name: string;
  mtime: number;
  writing: string | null;
  style_name: string;
  group: "same" | "other";
  /** its saved style can't be read here: why (it is in "other") */
  problem: string | null;
  version: string | null;
}

/** Files whose update changes the same settings: `differences` empty for the same settings, null
 *  when not known (`problem` says why). */
export interface StyleUsersGroup {
  group: "same" | "other";
  differences: { setting: string; file: unknown; computer: unknown }[] | null;
  problem: string | null;
  paths: string[];
}

/** One counting rule of a plugin's status item (plan 35 §18): `count` the files its Library
 *  `search` finds (null: not counted; `refused` says why for a search LBD refuses, `unchecked` for
 *  one not counted now or not whole, a /pattern/ that left files unchecked: never a count too low).
 *  `name`: a manifest rule's (null for a `Count` from the function, `source` "function"). */
export interface StatusCount {
  name: string | null;
  title: string;
  search: string;
  source: "manifest" | "function";
  count: number | null;
  refused: string | null;
  unchecked: string | null;
}

/** GET /api/plugins/status-counts: by plugin id, each status item's counts, and the refused rules said. */
export interface StatusCounts {
  revision: number;
  plugins: Record<string, { items: Record<string, StatusCount[]>; problems: string[] }>;
}

/** One job of the viewer's one list (server: jobs.py, /api/jobs): Save as CSV, later plugins' long work. */
export interface JobInfo {
  id: string;
  title: string;
  /** whose work it is: "LBD", or a plugin's id */
  owner: string;
  state: "running" | "done" | "stopped" | "failed";
  fraction: number;
  /** what the work does now (its last progress message) */
  text: string;
  seconds: number;
  error: string | null;
  /** each part of the work (a file written, a file changed) with its own state */
  items: { name: string; state: "waiting" | "running" | "done" | "skipped" | "failed" | "stopped"; error: string | null; text?: string }[];
  /** Stop was asked; the work ends at its next step */
  stopping: boolean;
  /** a plugin's job (plan 30d, 2c): the call's number, for Show in Output */
  call?: number | null;
}

// ---- Plugins (server: plugin_state.py; keep in sync with add_plugin_routes in server.py) ----

/** What a plugin's exporter is asked to export (server: PluginExportBody): Figure's figure as
 *  shown (`spec`, `preset`, `style`, `whole`), or an Explore panel's numbers (`session`), or the
 *  whole file (`path` alone). */
/** An automation turned on for a folder (plan 30e, 3e; plugin_automation.py). */
export interface PluginAutomation {
  plugin: string;
  name: string;
  folder: string;
  output: string;
  parameters: JsonObject;
  /** the last file it acted on and how that ended (null: none yet) */
  last: { file: string; state: "done" | "skipped" | "failed"; text: string } | null;
}
export interface PluginAutomationBody {
  plugin: string;
  name: string;
  folder: string;
  output?: string;
  parameters?: JsonObject;
}

export interface PluginExportBody {
  name: string;
  path: string;
  session?: string | null;
  spec?: PlotSpec | null;
  preset?: string | null;
  style?: JsonObject | null;
  whole?: boolean;
  parameters?: JsonObject;
  call?: number;
}

/** A plugin the viewer found (one per id): where it comes from, on or off, why it can't be used. */
export interface PluginInfo {
  id: string;
  name: string;
  version: string;
  source: "development" | "folder" | "environment";
  /** given with `lbd-view --plugin-dev`: on for that run, marked "development" */
  plugin_dev: boolean;
  where: string;
  found_by: string;
  usable: boolean;
  /** why it can't be used (it is listed, never loaded) */
  error: string | null;
  on: boolean;
  /** the files that changed since it was turned on (it was turned off because of them) */
  changed: string[] | null;
  crashes: number;
  /** its crash question is muted ("Don't ask again for this plugin") */
  muted: boolean;
  metadata: Record<string, string>;
  /** its manifest as read (lbd/plugins/manifest.py), null when it couldn't be read */
  manifest: JsonObject | null;
  /** the same id found elsewhere, not used */
  others: { version: string; source: string; where: string; error: string | null }[];
  /** where its screens are served from: /plugin-ui/<id>/ (each opening adds a key of its own: pluginScreenOpening) */
  screen?: string;
}

/** GET /api/plugins; `revision` grows with each change (the long poll's "plugins_changed").
 *  `enabled` false: the viewer was started with --no-plugins. */
export interface PluginList {
  enabled: boolean;
  revision: number;
  plugins: PluginInfo[];
  /** what is wrong with the plugins' state.json (such a plugin is off until turned on again) */
  problems?: string[];
}

/** What a plugin's call answered (`result` of POST /api/plugins/{id}/call): its value, its
 *  warnings (each with the plugin's name), its number in the plugin's log, how long it took. */
/** A window a plugin's command or action asked to open (`lbd.plugins.OpenWindow`, plan 35 §8):
 *  one of its pages with `opens = "window"`, for `key` (null: a new copy), with its own title. */
export interface WindowAsked {
  page: string;
  key: string | null;
  title: string;
}

export interface PluginCallResult {
  value: Json;
  warnings: string[];
  call_id: number;
  seconds: number;
  plugin: string;
  version: string;
  /** the files LBD wrote for it (a summary the plugin asked for: ctx.save_summary) */
  saved?: string[];
  /** the seed of a contribution with `random = true` (ctx.rng) */
  seed?: number | null;
}

// ---- plan 30e, 3d: the Library's columns from plugins (plugin_library.py), a plugin's results kept
// in a file and its metadata proposals (plugin_results.py) ----

/** A Library column from a plugin's extractor: "plugins.<plugin-id>.<column>". */
export type PluginColumnId = `plugins.${string}`;
export interface PluginColumn {
  id: PluginColumnId;
  plugin: string;
  plugin_name: string;
  version: string;
  extractor: string;
  name: string;
  title: string;
  unit: string;
  help: string | null;
  /** a shown column's width (px), null until it is changed */
  width?: number | null;
}
/** GET /api/library/plugin-columns: what the plugins that are on offer, what is shown, and a note
 *  for each chosen column that isn't (its plugin off or gone). */
export interface PluginColumns {
  available: PluginColumn[];
  shown: PluginColumn[];
  notes: string[];
}
/** A row's value in a plugin column (LibraryRow.plugin_values), or the plugin's failure for it. */
export type PluginCell = { text: string; number: number | null; unit: string; error?: undefined } | { error: string };

/** Something a plugin's call handed back for LBD to write into a file, after you confirm. */
export interface ProposalBase {
  id: number;
  plugin: string;
  plugin_name: string;
  version: string;
  /** the file, and its name */
  path: string;
  name: string;
  /** asked by the plugin's own screen (lbd.call), not by an action chosen in LBD's menus */
  screen?: boolean;
}
/** Results to keep in the file's /plugins/<plugin-id>/ part. */
export interface ResultsProposal extends ProposalBase {
  kind: "results";
  /** the plugin's own words about them, and what they are ("2 numbers, 1 array of 401 numbers") */
  text: string;
  contents: string;
  /** the file has results of this plugin already: they are replaced */
  replaces: boolean;
  /** the results it takes the place of, in words ("Fit of S21: Lorentzian (31 curves, 30 good)"), or "" */
  replaced?: string;
  /** what they are, by name ("Fit of S21 along Frequency: Lorentzian"), or ""; and others like it not in the file yet */
  title?: string;
  waiting?: string[];
  /** it writes one set of results of the plugin's part: the others stay */
  groups?: boolean;
  /** metadata of earlier results, taken out when the new metadata is written */
  gone?: string[];
  /** metadata offered in the same question, each written only when ticked */
  changes?: MetaChange[];
}
export interface MetaChange {
  key: string;
  old_text: string | null;
  new_text: string;
}
/** Changes to the file's metadata: each shown old → new, written only when ticked. */
export interface MetaProposal extends ProposalBase {
  kind: "meta";
  why: string;
  changes: MetaChange[];
}
/** A proposal LBD couldn't take (said with the plugin's name; Show in Output). */
export interface RefusedProposal {
  kind: "refused";
  plugin: string;
  version: string;
  text: string;
  call: number;
}
export type Proposal = ResultsProposal | MetaProposal | RefusedProposal;
/** A plugin's part in a data file (/plugins/<plugin-id>/), as the file's details list it. */
export interface FilePluginPart {
  plugin: string;
  /** the plugin's name when it is in this viewer, else null */
  plugin_name: string | null;
  version: string;
  written: string;
  from: Json;
  contents: string;
  /** its sets of results, each with its words (a fit of one value in one direction) */
  sets: { group: string; label: string; written: string; curves: number | null; /** the metadata written with it: they go with it */ meta: string[] }[];
}
// ---- end of plan 30e, 3d

/** How a plugin's call failed (the error answer's fields besides `detail` and `cause`; server:
 *  plugin_host.PluginFailure.page). `question`: the crash question asked ("<plugin> stopped
 *  working"); `plugins`: every plugin loaded where a figure was drawn, when several were. */
export type PluginFailureKind = "error" | "fault" | "crash" | "timeout" | "load" | "result" | "busy" | "stopped";
export interface PluginFailureAnswer {
  plugin: string;
  version: string;
  failure: PluginFailureKind;
  call: number | null;
  question?: number;
  plugins?: string[];
}

/** A plugin's settings: every value (stored, else its default), notes on values set aside, and
 *  each setting's JSON Schema. */
export interface PluginSettings {
  values: JsonObject;
  notes: string[];
  schema: Record<string, JsonObject>;
}

// Settings → Plugins (plan 30d, 2b)

/** POST /api/plugins/preview: a project folder's plugins, read from their manifests before it is added;
 *  for a wheel, a `.lbdplugin` bundle or a folder of wheels (plan 30f) also each plugin's packages. */
export interface PluginPreview {
  /** the path given, resolved (a folder or a file) */
  folder: string;
  /** "project" (added for development), "wheel", "bundle", "unpacked bundle" */
  kind: "project" | "wheel" | "bundle" | "unpacked bundle";
  /** a file's (or a folder of wheels') checksum as it was read: sent back with Add (not for a project) */
  sha256?: string;
  plugins: PluginPreviewItem[];
}

/** A package a plugin needs that LBD doesn't have: installed into the plugin's own folder.
 *  (for a project folder: beside it, in LBD's own data). `source` "included": in the plugin's file; "download": fetched when it is added. */
export interface PluginPackage {
  name: string;
  version: string;
  source: "included" | "download";
  size: number | null;
  /** a download's checksum as shown: Add installs that file or nothing (null: included) */
  sha256: string | null;
}

/** A package as the page gives it back to Add: `name==version`, a download with its checksum. */
export function shownPackage(p: PluginPackage): string {
  return `${p.name}==${p.version}${p.sha256 ? ` --hash=sha256:${p.sha256}` : ""}`;
}

export interface PluginPreviewItem {
  id: string;
  name: string;
  version: string;
  usable: boolean;
  error: string | null;
  metadata: Record<string, string>;
  manifest: JsonObject | null;
  packages: PluginPackage[];
  /** bytes to download (the "download" packages whose size is known) */
  download: number;
  /** the version it replaces (an update), or null */
  update_from: string | null;
}

/** POST /api/plugins/add: the plugins added, those updated (id: the old version), those refused. */
export interface PluginAdded {
  added: string[];
  updated?: Record<string, string>;
  refused?: { id: string; error: string }[];
  revision: number;
}

/** POST /api/plugins/{id}/check: the plugin read again; `problems` empty when it can be used. */
export interface PluginCheck {
  plugin: string;
  name: string;
  version: string;
  usable: boolean;
  problems: string[];
  on: boolean;
  changed: string[] | null;
  revision: number;
}

// ---- Library (server: library.py; keep in sync with /api/library in server.py) ----

/** One part of a search text (GET /api/library/parse; the rules: search.py). */
export interface SearchPart {
  /** the part as written (q.slice(start, end)); a "-" or "NOT" before it included */
  text: string;
  start: number;
  end: number;
  /** null for a plain word, phrase or pattern; "meta.<key>" for one metadata entry */
  field: string | null;
  /** for "meta.<key>": the key's parts (nested keys) */
  key?: string[];
  op: ":" | ">" | ">=" | "<" | "<=" | "..";
  /** several: any of them; a range ("..") is [from, to], "*" for an open end */
  values: string[];
  negated: boolean;
  regex: boolean;
  /** joined to the rest by AND at the top level (not inside OR or brackets): the left boxes may show it */
  top: boolean;
  /** one side of an OR of plain terms joined to the rest by AND at the top level (`in:"A" OR
   *  in:"B"`): where the whole OR is, its brackets included (a filter list shows it as several entries) */
  group?: { start: number; end: number };
  /** the chip's text in plain words: "tag: paper or draft", "without user: alex" */
  chip: string;
}

/** A mistake in a search text, at start..end; `as_text`: that part is searched as plain text. */
export interface SearchProblem {
  start: number;
  end: number;
  message: string;
  as_text: boolean;
}

export interface SearchParse {
  parts: SearchPart[];
  problems: SearchProblem[];
}

/** A suggestion for the part at the cursor (GET /api/library/suggest): q.slice(from, to) becomes `insert`. */
export interface SearchSuggestion {
  insert: string;
  label: string;
  kind: "field" | "tag" | "user" | "project" | "value" | "axis" | "unit" | "meta_key" | "column" | "word";
  detail: string;
}

export interface SearchSuggestions {
  from: number;
  to: number;
  items: SearchSuggestion[];
}

/** A page's Library filters stored before plan 22 (POST /api/library/text turns them into one search text). */
export interface StoredLibraryFilters {
  folder?: string | null;
  date?: string;
  project?: string;
  tags?: string[];
  users?: string[];
  starred?: boolean;
  conflicts?: boolean;
  q?: string;
  sort?: string;
  order?: string;
}

/** A column of the Library's list. */
export type LibraryColumn =
  | "name"
  | "date"
  | "sweep"
  | "values"
  | "folder"
  | "size"
  | "file"
  | "modified"
  | "star"
  | "project"
  | "users"
  | "tags"
  | "comment"
  | "copies";

export interface LibrarySettings {
  /** read each data file's header for the list (off: names, sizes and file dates only) */
  read_headers: boolean;
  /** the notice about reading headers in cloud storage was seen */
  notice_seen: boolean;
  columns: LibraryColumn[];
  /** widths (px) of the columns whose edge was dragged; the others keep their own */
  column_widths: Partial<Record<LibraryColumn, number>>;
  /** the list shows a row's file name in grey after its title where they differ (and the File name column is off) */
  file_beside: boolean;
  /** previews drawn without being asked: every file, the rows near the selection, or none ("all" needs read_headers) */
  previews: PreviewMode;
  /** the list as rows or as pictures */
  list_view: "list" | "pictures";
  /** the lists the Files sidebar of Explore and Figure offers ("library" always) */
  sidebar_scopes: SidebarScope[];
  /** how the Files sidebar shows a file: one line, two lines, or columns (that can be sorted) */
  sidebar_layout: "one" | "two" | "columns";
  /** the sidebar's main field: the file's title, or its file name */
  sidebar_main: "title" | "file";
  /** the sidebar's other fields (two lines: the second line; one line: the first on the right; columns) */
  sidebar_fields: LibraryColumn[];
  /** dates in the lists: this computer's time zone ("local"), as written in the file ("file"), or a zone's name */
  date_zone: string;
  /** the picture view's name: the file's title, or its file name */
  card_main: "title" | "file";
  /** the lines under each picture */
  card_fields: LibraryColumn[];
  /** how LBD changes a finished data file (its id, a saved view, its labels): in the file, or a full copy put in its place */
  data_file_edits: DataFileEdits;
}

export type DataFileEdits = "in_place" | "copy_and_swap";

/** What the Files sidebar lists: the Library's list with this tab's filters, the folder tree,
 * the starred files, or the files opened lately. */
export type SidebarScope = "library" | "folders" | "starred" | "recent";

export type PreviewMode = "all" | "nearby" | "off";

/** A file's preview (GET /api/library/preview): the picture, or why there is none yet. */
export type Preview =
  /** `needs`: the plugins (ids) the file's saved view uses: drawn without that view (plan 30h) */
  | { picture: Blob; source: "automatic"; drawn_at: number; changed_since: boolean; needs?: string[] }
  | { picture: Blob; source: "chosen"; chosen_at: number; changed_since: boolean }
  | { picture: null; state: "drawing" | "off" | "error" | "writing"; reason: string | null };

/** An Explore panel as shown, for its "Library preview" button. */
export interface PreviewPanel {
  spec: PlotSpec;
  settings: ViewSettings;
  stat: ReduceStat;
  view: View | null;
}

/** One file of the Library's list. */
export interface LibraryRow {
  path: string;
  root: string;
  folder: string; // relative to its open folder, "/"-separated ("" for the folder itself)
  name: string; // file name
  size: number;
  mtime: number;
  read: number; // 1: its header was read
  title: string;
  description: string;
  created: string | null; // as written in the file (ISO-8601 with offset)
  day: string; // YYYY-MM-DD in the file's own time zone (or of the file's date)
  date_from_file: number; // 1: no readable `created`: the file's modification date
  sweep: string; // e.g. "401×31"
  sweep_axes: string; // the sweep's axes' names, e.g. "x × y" ("" for a file not read)
  points: number;
  value_names: string;
  error: string | null; // why it couldn't be read
  /** what kind of "can't be read" it is, as the index told it from what the reader found (plan 29,
   *  item 3): "in-use" comes and goes; anything else is "other" */
  error_kind: UnreadableKind | "in-use" | "other" | null;
  /** the folder that can't be reached now that it is in (plan 29 item 4): it can't be opened meanwhile */
  away: string | null;
  id: string | null; // the measurement's identity (format 1.1), null for older files
  parent_id: string | null;
  copies: number; // other files with the same id
  conflict: number; // 1: they differ (the user decides)
  star: boolean;
  project: string | null;
  users: string[];
  tags: string[];
  comment: string;
  /** a file being written (name.lbd.writing): "measuring", or "stopped" before finishing; else null */
  writing: Writing;
  /** for a file being written: the finished file of the same measurement in the Library (a synced
   *  folder got it first), or null */
  finished_as?: string | null;
  /** its labels are still to be written into the data file (a moment after an edit, plan 17) */
  labels_pending?: boolean;
  /** why its labels couldn't be written into the data file yet (tried again later), or null */
  labels_problem?: string | null;
  /** its values in the shown columns from plugins (plan 30e, 3d); absent when none is shown */
  plugin_values?: Record<string, PluginCell>;
}

/** The state of a file being written (name.lbd.writing); null for every other file. */
export type Writing = "measuring" | "elsewhere" | "silent" | "stopped" | null;

/** The kinds of label that are nested and managed (a project, users, tags). */
export type LabelKind = "project" | "users" | "tags";

/** A nested label (project, user or tag) with the number of files that have it or one inside it. */
/** What removing an open folder changes (GET /api/roots/summary). */
export interface RootSummary {
  files: number;
  labelled: number;
  labels_only_here: { project: string[]; users: string[]; tags: string[] };
  pages: number;
  inside: string[];
}

export interface LabelNode {
  label: string; // the full label, e.g. "Qubit A/Device 3"
  name: string; // its last part
  count: number;
  children: LabelNode[];
}

/** Changes to the labels of some files (POST /api/library/labels). */
export interface LabelChanges {
  star?: boolean;
  project?: string; // "" removes it
  comment?: string;
  add_tags?: string[];
  remove_tags?: string[];
  add_users?: string[];
  remove_users?: string[];
}

/** An earlier version of a part of a file (GET /api/file/earlier): `title` and `text`: what it is, `done`: the change that replaced it, at `kept` (seconds). */
export interface EarlierVersion {
  number: number;
  kind: "view" | "meta" | "labels" | "results";
  title: string;
  name: string;
  text: string;
  done: string;
  kept: number;
}

/** The other files with a file's id (GET /api/library/same). */
export interface SameId {
  id: string | null;
  conflict: boolean;
  size?: number;
  mtime?: number;
  /** what only this copy has, in words: it goes with it */
  only_here: string[];
  /** `data_same`: the measured data is the same (null: the copies don't differ, or one can't be read); `differs`: what else isn't, in words */
  others: { path: string; size: number; mtime: number; title: string | null; data_same: boolean | null; differs: string[]; newer: boolean }[];
}

/** Labels whose file can't be found (GET /api/library/missing). */
export interface MissingLabels {
  folder: string;
  id: string | null;
  name: string;
  created: string | null;
  star: boolean;
  project: string | null;
  users: string[];
  tags: string[];
  comment: string;
}

export interface LibraryPage {
  rows: LibraryRow[];
  total: number;
  generation: number;
  /** the search's mistakes, and a pattern that took too long (older viewers: absent) */
  problems?: SearchProblem[];
}

export interface LibraryFolder {
  path: string;
  name: string;
  count: number;
  children: LibraryFolder[];
}

/** The kinds of "can't be read" the Library tells apart (`unreadable:<kind>`, library.UNREADABLE_KINDS). */
export const UNREADABLE_KINDS = ["left-open", "cut-off", "newer", "nothing-measured"] as const;
export type UnreadableKind = (typeof UNREADABLE_KINDS)[number];
/** The entries of the Library's "Needs attention" fold, as `facets.attention` counts them. */
export type AttentionEntry = "conflict" | "unreadable" | UnreadableKind | "other" | "stopped" | "silent";

export interface LibraryFacets {
  dates: { [year: string]: { [month: string]: { [day: string]: number } } };
  folders: LibraryFolder[];
  total: number; // files under all open folders (a folder opened inside another counted once)
  conflicts: number;
  /** "Needs attention" (plan 29, item 3): each entry's count, the fold's own parts left out */
  attention: Record<AttentionEntry, number>;
  projects: LabelNode[];
  users: LabelNode[];
  tags: LabelNode[];
  starred: number;
  missing: number;
  generation: number;
}

/** A folder of the Library that can't be reached (deleted, offline, renamed) or listed now. */
export interface AwayFolder {
  folder: string;
  /** seconds since 1970: when it was first found so (kept over a restart) */
  since: number;
  reason: string;
  /** its open folder; `open`: it is one (it can be pointed to its new place, or removed) */
  root: string;
  open: boolean;
  /** it is there, but couldn't be listed (no permission, a cloud error) */
  exists: boolean;
  /** the listed files in it */
  files: number;
}

export interface LibraryStatus {
  indexing: boolean;
  done: number;
  total: number;
  errors: { path: string; error: string }[];
  scans: number;
  /** how each open folder is watched (library_watch.py): the system's notifications, or timed
   * checks every `every` seconds (a network drive, notifications that couldn't start: `reason`) */
  watching: FolderWatch[];
  /** folders that can't be reached or listed now (plan 29 item 4): their files stay listed */
  unreachable?: AwayFolder[];
  generation: number;
  notes?: string[]; // about labels (merged sync copies, …): told once
  /** automatic previews: drawn (current) of total files, how many are waiting or being drawn, the mode in effect */
  previews: { drawn: number; total: number; drawing: number; mode: PreviewMode };
  /** files left after a program stopped (temporary files over an hour old), per open folder: only
   * shown, moved to the Recycle Bin when the user says so (plan 24) */
  left_behind: LeftBehind;
  /** files a plugin's converter takes (plan 30e), found from the manifests: none without plugins */
  convertible?: Convertible;
}

/** The files in the open folders a plugin's converter takes (GET /api/library/status). */
export interface Convertible {
  count: number;
  /** the plugins whose converters take them, each with how many (the note names them; plan 35 §13) */
  plugins?: { id: string; name: string; count: number }[];
  /** at most 500 listed; `plugins`: the names of the plugins that take it; `reader`: a reader of a
   *  plugin that is on takes its ending (it opens read-only in Explore) */
  files: { path: string; folder: string; converters: string[]; plugins?: string[]; reader?: boolean }[];
}

/** One converter of a plugin that is on (POST /api/convert/plan). */
export interface ConverterChoice {
  /** "<plugin id>:<name>" */
  ref: string;
  plugin: string;
  plugin_name: string;
  version: string;
  name: string;
  title: string;
  help: string | null;
  parameters: Record<string, JsonObject>;
}

/** What converting a file would do (plugin_files.plan): no file written. */
export interface ConvertPlanFile {
  path: string;
  name: string;
  folder: string;
  converters: ConverterChoice[];
  /** why it can't be converted */
  problem: string | null;
  /** the words when it was converted before (05-A13) */
  before: string | null;
  before_files: string[];
}

/** How each file of a conversion ended (POST /api/convert). */
export interface ConvertedFile {
  path: string;
  state: "done" | "skipped" | "failed" | "stopped";
  written: string[];
  notes: string[];
  error: string | null;
  /** the plugin's call (Show in Output) */
  call: number | null;
}

export interface LeftBehind {
  count: number;
  bytes: number;
  files: { path: string; folder: string; size: number }[];
  folders: { folder: string; count: number; bytes: number }[];
}

export interface FolderWatch {
  path: string;
  how: "notifications" | "timed";
  every: number | null;
  reason: string;
  /** on a network drive: there may be no Recycle Bin there */
  network: boolean;
}

/** What "Check folders now" found (POST /api/library/check): data files new, changed, gone and
 * moved, and the folders or files that couldn't be read; `folders`: how many open folders were checked. */
export interface LibraryCheck {
  new: string[];
  changed: string[];
  gone: string[];
  moved: { from: string; to: string }[];
  errors: { path: string; error: string }[];
  folders: number;
}

/** What the Library lists: the search text (every filter is a part of it: the left boxes write
 *  `in:"…"`, `date:`, `tag:"…"`, `is:starred` … into it, plan 22.4) and the order. */
export interface LibraryQuery {
  q: string;
  /** LBD's column, or a shown column from a plugin (plan 30e, 3d) */
  sort: LibraryColumn | PluginColumnId;
  order: "asc" | "desc";
}

export type OpenFilesIn = "viewer" | "browser-tab";
/** The workspace a data file opened from Explorer / Finder goes to. */
export type OpenDataIn = "explore" | "figure";
/** The viewer's main areas: find files, explore data, make figures. */
export type Workspace = "library" | "explore" | "figure";
export type Theme = "system" | "light" | "dark";

/** A command for this page from the viewer (lbd_viewer/pages.py). */
export interface PageCommand {
  id: number;
  kind: "open" | "show" | "transfer" | "transfer_done" | "transfer_cancelled" | "event" | "pages_changed";
  data: { [k: string]: Json };
}

export interface AckResult {
  granted: string[];
  elsewhere: { [path: string]: number }; // opened by another page meanwhile: path -> page number
  busy: string[]; // being moved between pages
  explore?: string[]; // files being measured: never Figure files, so not granted (and not owned); shown in Explore
}

export interface PageEntry {
  page: string;
  number: number;
  files: string[];
}

/** A tab's unsaved view settings; they travel with the tab when it moves to another page. */
export interface TabState {
  spec: PlotSpec;
  preset: string | null;
  override: JsonObject;
  /** The file's version these settings were made on: if the file changed since, they are dropped. */
  version?: string | null;
  /** Where the changes came from, e.g. "Explore" (Open in Figure): the View line says so. */
  from?: string;
}

export interface DirListing {
  path: string;
  dirs: string[];
  /** "other": a file with one of the endings asked for (`api.list`'s `endings`: a plugin page's own kinds) */
  files: { name: string; type: FileKind | "other"; size: number; mtime: number }[];
  errors: { name: string; error: string }[];
  /** Changes when the listing changes (a file added, removed or rewritten); see watch.ts. */
  signature: string;
}

/** /api/changes: the version of each file and the signature of each folder (null = gone), and the
 *  paths the server refused, with the reason. */
export interface Changes {
  files: { [path: string]: string | null };
  dirs: { [path: string]: string | null };
  errors: { [path: string]: string };
  /** a measurement finished: its file being written (gone) → the finished file */
  finished: { [path: string]: string };
}

export interface SearchResult {
  root: string;
  query: string;
  results: { path: string; rel: string; type: FileKind; size: number; mtime: number }[];
  truncated: boolean;
  errors: { path: string; error: string }[];
}

export interface AxisInfo {
  name: string;
  unit: string;
  label: string;
  length: number;
  dtype: string;
  min: number | null;
  max: number | null;
  /** its first and last stored points (the sweep's direction; F-1605) */
  first?: number | null;
  last?: number | null;
  /** from point to point, when its points are evenly spaced; `uneven`: they aren't */
  step?: number;
  uneven?: boolean;
  /** a text for each position (format 1.2), or null: numbered */
  elements?: string[] | null;
  /** the axis group it is in (format 2.0): its points are listed with the group's other axes */
  group?: string | null;
  /** an axis of a variable sweep (16.42): its real label and range, its points in all, and below
   * the first level its points per step and the axis it depends on */
  variable?: { label: string; total: number; min: number | null; max: number | null; steps?: number; per_step?: [number, number]; depends_on?: string };
}

/** What a set of results is of: a value, worked on along an axis (a map's model: and across another). */
export interface ResultsOf {
  value: string;
  along: string;
  across: string | null;
}

export interface ValueInfo {
  name: string;
  unit: string;
  label: string;
  axes: string[];
  shape: number[];
  dtype: string;
  complex: boolean;
  /** what each data point holds when it is more than one number (19.16): its shape, the names of
   * its positions and of its dimensions, and its dimensions as plots draw and slide them */
  point?: { shape: number[]; elements: (string[] | null)[]; labels: (string | null)[]; dims: AxisInfo[] } | null;
  /** what its numbers stand for (19.6): number k is categories[k] */
  categories?: string[] | null;
  /** plan 35 §9: a plugin's value, kept in the file's /plugins/<id>/ part or (`kept` false) made by
   *  an analysis in Explore, not kept: named `<plugin id>/<name>` */
  plugin?: string;
  kept?: boolean;
  /** the set of results it belongs to (plan 36: "Fit of S21: Lorentzian"): listed together, folded */
  group?: { id: string; title: string; of?: ResultsOf | null };
  /** a single number (no axes), as text with a unit prefix: "21 µs" */
  text?: string;
  /** a value on a variable sweep (16.42): its real axes, and its shape in steps */
  variable?: { axes: string[]; shape: string };
}

/** Every axis a plot can draw or slide: the sweep axes, then each data point's dimensions (19.16). */
export function drawnAxes(info: FileInfo): AxisInfo[] {
  const out = [...info.axes];
  for (const v of info.values) for (const a of v.point?.dims ?? []) if (!out.some((x) => x.name === a.name)) out.push(a);
  return out;
}

/** A vector data point's elements as values of their own in a scatter plot (19.16): "bloch.x",
 * "bloch.y" … (the elements' texts, else 1, 2 …; as lbd.plot.scatter.element_names). */
export function elementNames(v: ValueInfo): string[] {
  const p = v.point;
  if (!p || p.shape.length !== 1) return [];
  const texts = p.elements[0] ?? Array.from({ length: p.shape[0] }, (_, k) => String(k + 1));
  return texts.map((t) => `${v.name}.${t}`);
}

/** The vector value and element number of a scatter plot's "bloch.y", or undefined. */
export function vectorElement(info: FileInfo, name: string | undefined): { value: ValueInfo; k: number } | undefined {
  if (!name || info.values.some((v) => v.name === name)) return undefined;
  for (const v of info.values) {
    const k = elementNames(v).indexOf(name);
    if (k >= 0) return { value: v, k };
  }
  return undefined;
}

/** A value's dimensions as plots draw them: its sweep axes, then its data point's. */
export function drawnAxesOf(v: ValueInfo): string[] {
  return [...v.axes, ...(v.point?.dims ?? []).map((a) => a.name)];
}

export interface AxisValues {
  name: string;
  label: string;
  unit: string;
  values: (number | null)[];
  /** the names of its points (an axis with elements, format 1.2) */
  elements?: string[];
  /** an axis the plot makes (a matrix's entries drawn as curves, F-1515): its numbers mean nothing */
  made?: boolean;
}

export type Json = null | boolean | number | string | Json[] | { [k: string]: Json };
export type JsonObject = { [k: string]: Json };

export interface FileInfo {
  path: string;
  name: string;
  title: string;
  description: string;
  created: string | null;
  writer: string | null;
  /** the program that recovered the file after its measurement stopped (spec §1.1), if any */
  recovered_by?: string | null;
  /** each change of measured data made on request (spec §1.1 `edited`, plan 31), oldest first; a
   *  `{more: n}` entry stands for n left out of a long list. None: the data is as measured. */
  edited?: ({ when: string; by: string; changed: string[] } | { more: number })[] | null;
  id?: string | null; // the measurement's identity (format 1.1)
  parent_id?: string | null;
  lbd_version: string;
  /** this viewer's version and the newest file format it reads (the Format line's sentence) */
  read_by?: { version: string; format: string };
  size: number | null;
  axes: AxisInfo[];
  values: ValueInfo[];
  /** axis groups (format 2.0): their axes, outer to inner */
  groups?: Record<string, string[]>;
  meta: JsonObject;
  /** the saved view (`lbd_view` 2), or null: none, or one of an older LBD (`plot_older`) */
  plot: PlotSpec | null;
  /** the file's own style changes (`lbd_style` 4), or null: none, or of an older LBD (`style_older`) */
  style: JsonObject | null;
  style_name: string | null;
  /** The complete style saved in the file (plan 20a §11.11), or null (also when an older LBD's: `style_older`). */
  style_base: JsonObject | null;
  /** The file holds a saved view of an older LBD, which is not read (28a D3): File contents' line, in
   *  words; null: none. The figure draws as for a file without a saved view; Save view replaces it. */
  plot_older?: string | null;
  /** The file's own style or its saved complete style is an older LBD's (not read): the line, in words; null: none. */
  style_older?: string | null;
  /** what of the file's /plot an older LBD wrote, in words ("its saved view", "its own style
   *  changes", "the style saved in it whole"): Save view replaces them, so it asks first */
  older_parts?: string[];
  /** matplotlib version that last wrote the saved view, if any */
  matplotlib: string | null;
  /** changes when the file is written; sent back when saving, so a changed file isn't overwritten */
  version: string | null;
  /** a file being written (name.lbd.writing): "measuring" or "stopped"; else null */
  writing?: Writing;
  warnings: string[];
  /** each warning's cause, by its words, when known (plan 30 §3d.2) */
  causes?: Record<string, Cause>;
  /** a rescue file (name.lbd.rescue, a save that failed): the save's error, the name Recover
   *  makes (`beside`: kept beside an existing name.lbd), what keeps its data from making a valid
   *  file (empty: Recover can), and the note in words */
  rescue?: { error: string; becomes: string; beside: boolean; problems: string[]; note: string };
  /** plan 30e: a file that isn't LBD's, opened read-only through a plugin's reader */
  read_only?: { plugin: string; plugin_name: string; version: string; reader: string; title: string; note: string };
}

export interface Slice {
  axis: string;
  index: number;
  length: number;
  label: string;
  unit: string;
  value: number | null;
  /** the position's text, for an axis with elements (format 1.2) */
  text?: string | null;
  elements?: string[] | null;
}

export type FileKind = "lbd" | "style" | "image";

/** What kind of file a path is, from its name (same rules as the server's scan.py). */
export function fileKind(path: string): FileKind {
  const p = path.toLowerCase();
  if (p.endsWith(".lbd") || p.endsWith(".lbd.writing")) return "lbd";
  if (p.endsWith(".lbd.json")) return "style";
  return "image";
}

/** The endings of the images Figure shows (images.py IMAGE_SUFFIXES). */
export const IMAGE_ENDINGS = [".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".webp", ".svg"];

/** Whether the Figure page lists and shows this file: a data file, a style file or an image. */
export function figureShows(path: string): boolean {
  const p = path.toLowerCase();
  return fileKind(p) !== "image" || IMAGE_ENDINGS.some((e) => p.endsWith(e));
}

/** A file being measured: name.lbd.writing. It keeps that name while it is measured (here or on
 *  another computer), and when it went silent, stopped or broke, until it is finished or recovered
 *  (then it is name.lbd). Such a file opens in Explore, never on the Figure page (the server
 *  refuses it there too: 409). */
export function isLive(path: string): boolean {
  return /\.lbd\.writing$/i.test(path);
}

/** The rescue file of a save that failed: name.lbd.rescue (or name.lbd.2.rescue …). */
export function isRescue(path: string): boolean {
  return /\.lbd(\.\d+)?\.rescue$/i.test(path);
}

/** The name a file being measured gets when it finishes: name.lbd. */
export function finishedName(path: string): string {
  return path.replace(/\.writing$/i, "");
}

/** Why a file being measured doesn't open on the Figure page: the message shown when it goes to
 *  Explore instead. */
export function liveFigureMessage(path: string): string {
  return `${baseName(path)} is a measurement that hasn't finished: it opens in Explore. Open it in Figure once it has finished (a stopped one after Recover).`;
}

/** The tooltip of a disabled "Open in Figure" for a file being measured. */
export const LIVE_FIGURE_TIP = "Not finished: open it in Figure once the measurement has finished (a stopped one after Recover).";

export interface ImageInfo {
  path: string;
  name: string;
  file_size: number;
  modified: string;
  format: string | null;
  width: number | null;
  height: number | null;
  mode: string | null;
  bit_depth: number | null;
  frames: number;
  dpi: [number, number] | null;
  size_mm: [number, number] | null;
  text: Record<string, string>;
  note: string | null;
}

export interface StyleFileInfo {
  path: string;
  name: string;
  description: string;
  resolved: JsonObject;
  /** the file as written (with settings this LBD doesn't know), for Import as preset */
  content: JsonObject;
  size: number;
  warnings: string[];
}

/** Curves of a variable sweep on its real axes (16.41): the axes as the curves see them (the
 * outer level with its real coordinates, the position inside a step), every value's axes there
 * (a step's real coordinates are values too), and the coordinates the first value can be drawn
 * against. */
export interface RealAxes {
  axes: { name: string; label: string; unit: string; length: number; in_step: boolean }[];
  values: Record<string, string[]>;
  coordinates: string[];
}

// ---- plan 28a: the style (lbd_style 4), the view (lbd_view 2), the catalogue, calls ----------
// Frozen by lane C (28a §3, §4, §6) for lanes B, D and E; the server's side: lbd.plot.style
// (the style), lbd.plot.view (the view), style.catalogue() (GET /api/style-catalogue).
// Every setting matplotlib has is stored as matplotlib's: its name, its shape, its value. Numbers
// in a view are the file's numbers (Hz, V …, after the complex mode), whatever prefix is shown.

/** The style version this viewer writes and reads (`lbd_style`); a style without it, or below, is older (not read). */
export const STYLE_VERSION = 4;
/** The view version this viewer writes and reads (`lbd_view`); a view without it, or below, is older (not read). */
export const VIEW_VERSION = 2;

/** A setting's value as stored: matplotlib's value in JSON (a number, text, true/false, a list …). */
export type RcValue = Json;

/** The calls LBD makes whose arguments a style gives (`kwargs.<call>`), one name per look. */
export type StyleCall =
  | "scatter"
  | "colorbar"
  | "legend"
  | "right_lines"
  | "bars"
  | "bars3d"
  | "matrix_cells"
  | "matrix_numbers"
  | "view_init";

/** `kwargs.legend.loc` takes only these: matplotlib's figure legend beside the plot (D4); the
 *  form says "outside right" / "outside top". A place inside the plot is the rcParam `legend.loc`. */
export const LEGEND_OUTSIDE = ["outside right upper", "outside upper center"] as const;
export type LegendOutside = (typeof LEGEND_OUTSIDE)[number];

/** LBD's own choices in a style (`lbd`, rule 2): only what matplotlib has no setting for. */
export interface StyleLbd {
  legend?: { show?: "automatic" | "on" | "off"; max_entries?: number };
  labels?: { unit_format?: "paren" | "bracket" | "slash"; auto_prefix?: boolean };
  right_axis?: { match_color?: boolean };
  colorbar?: { visible?: boolean };
  /** LBD's group width (a part of the room for a group) and the gap between bars (a part of a bar) */
  bars?: { width?: number; gap?: number };
  bars3d?: { width?: number; phase_cmap?: string };   // the heights' colour map is image.cmap (D9)
  matrix?: { cmap_signed?: string };
}

/** A fixed scale for one quantity (`quantities[<value name> | <value>.<complex mode> | <label>]`). */
export interface QuantityStyle {
  vmin?: number | null;
  vmax?: number | null;
  cmap?: string | null;
  scale?: "linear" | "log";
  prefix?: string | null;
}

/** A style (`lbd_style: 4`), complete or a part of one (a preset as stored, a file's own style). */
export interface StyleData {
  lbd_style?: number;
  name?: string | null;
  description?: string;
  /** every rcParam by matplotlib's name, in matplotlib's value: {"font.size": 10, "figure.figsize": [3.35, 2.52]} */
  rcparams?: Record<string, RcValue>;
  /** arguments of the calls LBD makes, by call, in the call's own argument names: {"scatter": {"s": 6.25}} */
  kwargs?: Partial<Record<StyleCall, JsonObject>>;
  lbd?: StyleLbd;
  quantities?: Record<string, QuantityStyle>;
}

/** The kind of value an rcParam takes (from matplotlib's check), for a form's input. */
export type RcKind =
  | "choice"
  | "bool"
  | "number"
  | "number_or_none"
  | "integer"
  | "integer_or_none"
  | "color"
  | "fontsize"
  | "fontweight"
  | "text_list"
  | "number_list"
  | "integer_list"
  | "cycler"
  | "cmap"
  | "marker"
  | "linestyle"
  | "text";

/** One rcParam of this matplotlib, as the forms show it (lbd.plot.rcparams.rcparams_catalogue). */
export interface RcParamEntry {
  key: string;
  /** its first part: "axes", "font", "xtick" … */
  group: string;
  kind: RcKind;
  /** kind "choice": the values matplotlib takes */
  choices?: Json[];
  /** matplotlib's own default (`rcParamsDefault`): the forms' lowest layer */
  default: RcValue;
  /** "allowed"; "refused" (not allowed), "set_by_lbd": shown, not editable, with `why` */
  class: "allowed" | "refused" | "set_by_lbd" | "unclassified";
  why?: string;
  /** help, from the comments of matplotlib's matplotlibrc template */
  help: string;
  /** the built-in style's value, where it sets one */
  builtin?: RcValue;
  /** LBD's bounds [lowest, highest] (font sizes in pt, figure.figsize in inches, dpi, counts) */
  bounds?: [number, number];
  /** one of the common settings, shown first: its name in LBD's words ("Font size") */
  common?: string;
}

/** One call LBD makes whose arguments a style gives (lbd.plot.style.kwargs_catalogue). */
export interface CallEntry {
  call: StyleCall;
  /** what it draws, in words: "the points of a scatter plot" */
  what: string;
  /** matplotlib's call: "Axes.scatter" */
  matplotlib: string;
  /** the argument names a style may give */
  arguments: string[];
  /** the built-in style's arguments */
  builtin: JsonObject;
  /** rcParam groups that hold some of its settings instead ("legend": `legend.fontsize`, not kwargs.legend.fontsize) */
  rc_groups: string[];
}

/** Everything a style form needs (GET /api/style-catalogue; lbd.plot.style.catalogue()). */
export interface StyleCatalogue {
  version: number;
  rcparams: RcParamEntry[];
  kwargs: CallEntry[];
  /** the JSON schema of the whole style (LBD's own parts `lbd`, `quantities` in it) */
  lbd_schema: JsonObject;
  /** the built-in style, complete */
  builtin: StyleData;
  /** what each plot type sets itself, {path or group: why} (lbd.plot's Kind.set_by_lbd for view
   *  paths, Kind.style_set_by_lbd for style paths): the forms show such a field as "set by LBD" */
  kinds: KindSetsItself[];
  /** the properties a property cycle may set, with each one's input (plan 29 item 5) */
  cycle: CycleProperty[];
}

/** A property a property cycle (`axes.prop_cycle`) may set (lbd.plot.rcparams.cycle_properties). */
export interface CycleProperty {
  /** matplotlib's long name: "color", "linestyle" */
  prop: string;
  /** its short name ("c", "ls"), or "" */
  short: string;
  /** the rcParam whose input and bounds a cell uses ("lines.linewidth"), or "" */
  rcparam: string;
  kind: RcKind;
  choices?: Json[];
  bounds?: [number, number];
  /** the rcParam whose value (in the style) a new column's cells take, or "" */
  fill: string;
  /** what a new column's cells take without `fill` */
  default: Json;
}

/** A property cycle as a table of entries (POST /api/style/cycle): `props` in the order written,
 *  one {prop: value} per entry; `problem` why the text can't be a cycle (then no entries);
 *  `colours` what C0, C1 … stand for; `plain` the text the table is written as. */
export interface CycleTable {
  props: string[];
  entries: Record<string, Json>[];
  problem: string | null;
  colours: string[];
  plain: string | null;
}

/** A table written as a cycle's text (POST /api/style/cycle-text): the text, or why not and where. */
export interface CycleText {
  text: string | null;
  problem: string | null;
  cell: { entry: number; prop: string | null } | null;
}

/** One plot type's settings it sets itself (GET /api/style-catalogue `kinds`). */
export interface KindSetsItself {
  name: string;
  /** "Matrix" */
  title: string;
  /** the view's paths ("axes.xlim", "right_axes.ylim") */
  set_by_lbd: Record<string, string>;
  /** the style's paths ("rcparams.axes.grid", "kwargs.legend.loc") */
  style_set_by_lbd: Record<string, string>;
}

/** A preset file made by an older LBD (style version 3 or before): not read, not converted;
 *  listed to delete or make again (GET /api/older-styles; DELETE /api/styles/{name} deletes it). */
export interface OlderStyle {
  name: string;
  /** in words: what it is and what to do */
  text: string;
}

/** A range [from, to] in the file's numbers; null: automatic. */
export type Limits = [number | null, number | null];
export type Scale = "linear" | "log";

/** `axes` of a view: matplotlib's Axes properties (`Axes.set`), the file's numbers. A label left
 *  out is automatic (LBD's, with the unit as shown); typed text is the whole label (D2). */
export interface AxesProps {
  title?: string;
  xlabel?: string;
  ylabel?: string;
  xscale?: Scale;
  yscale?: Scale;
  xlim?: Limits;
  ylim?: Limits;
  xticks?: number[];
  yticks?: number[];
  /** one text per tick of xticks */
  xticklabels?: string[];
  yticklabels?: string[];
  /** Equal axes: "equal" with adjustable "datalim" (the form ticks only that pair) */
  aspect?: "auto" | "equal" | number;
  adjustable?: "box" | "datalim";
  /** every other Axes property: facecolor, frame_on, xmargin … */
  [property: string]: Json | undefined;
}

/** `right_axes`: the right-hand axis' own vertical axis (it shares the horizontal axis and box). */
export interface RightAxesProps {
  ylabel?: string;
  ylim?: Limits;
  yscale?: Scale;
  yticks?: number[];
  yticklabels?: string[];
  ymargin?: number;
  autoscaley_on?: boolean;
}

/** `mappable`: the colours from the data (a heat map's mesh, coloured points). Nothing else. */
export interface Mappable {
  clim?: Limits;
  norm?: Scale;
  cmap?: string;
  alpha?: number;
}

/** `kwargs` of a view: arguments of LBD's calls, over the style's. The legend is the style's. */
export interface ViewKwargs {
  /** fig.colorbar's arguments (ticks in the file's numbers), plus its label */
  colorbar?: JsonObject & { ticks?: number[]; label?: string; extend?: "neither" | "both" | "min" | "max"; format?: string };
  /** the 3D view (the drag writes it) */
  view_init?: { elev?: number; azim?: number; roll?: number };
  /** the 3D box: zoom (the drag writes it); aspect null: LBD's box from the data */
  set_box_aspect?: { zoom?: number; aspect?: [number, number, number] | null };
}

/** One curve's look (`lines[i]`): which curve, and matplotlib Line2D properties (full names: color, linestyle …). */
export interface LineLook {
  value: string;
  /** its position on the series axis */
  index?: number;
  [property: string]: Json | undefined;
}

/** The matplotlib objects a call can go to; `axes` by default. */
export type CallTarget = "axes" | "xaxis" | "yaxis" | "right_axes" | "colorbar" | "legend";
export const CALL_TARGETS: CallTarget[] = ["axes", "xaxis", "yaxis", "right_axes", "colorbar", "legend"];

/** A matplotlib call on the plot (`calls[i]`), its numbers in the file's numbers: a method of the
 *  target ({"method": "axvline", "args": [7e9], "kwargs": {"linestyle": ":"}}) or a patch drawn on
 *  the axes ({"patch": "Rectangle", "args": [[x, y], w, h]}). The Figure page's add-buttons write
 *  axvline, axhline, axvspan, axhspan and annotate calls. */
export interface PlotCall {
  method?: string;
  patch?: string;
  args?: Json[];
  kwargs?: JsonObject;
  on?: CallTarget;
}

/** `lbd` of a view: each plot type's own choices: {"matrix": {"numbers": true, "digits": 3}, "bars": {"layout": "stacked"}}. */
export type PlotOwn = Record<string, JsonObject>;

/** A view (`/plot@spec`, `lbd_view: 2`, 28a §4) as the pages send it, and as /api/render answers it
 *  resolved, with the answers below (what the drawing found: never saved). */
export interface PlotSpec {
  lbd_view?: number;
  // -- LBD's data choices (rule 2)
  kind?: string; // auto, or a plot type (plotKinds.ts)
  values?: string[];
  complex?: string;
  x?: string;
  y?: string;
  series?: string;
  /** curves of several values: a further value's own series axis, or "none" (plan 43) */
  series_of?: Record<string, string>;
  /** curves: the curves drawn, {series axis: [positions]} (plan 28, item 21; plan 43: one entry per
   *  series axis of the values); missing: every one */
  select?: Record<string, number[]>;
  color?: string;
  index?: Record<string, number>;
  right?: string[]; // curves: the values on the right-hand axis (20.1); missing: by unit
  all?: string[]; // axes whose points all go in (no slider)
  // -- matplotlib's groups
  axes?: AxesProps;
  right_axes?: RightAxesProps;
  mappable?: Mappable;
  kwargs?: ViewKwargs;
  lines?: LineLook[];
  calls?: PlotCall[];
  lbd?: PlotOwn;

  // -- answers (lbd.plot.render.ANSWER_KEYS; `slices` too): sent back, they are left out
  slices?: Slice[];
  levels?: string[]; // answer: a variable sweep's levels, when drawn as a map
  real_axes?: RealAxes; // answer: a variable sweep's curves on their real axes (16.41)
  /** answer: per axis shown (x, y, right, color): its unit as shown (with its prefix), `factor`
   *  the numbers shown per file number (GHz per Hz: 1e-9), a quantity's fixed range (file's numbers).
   *  The forms show limits and ticks × factor and store them ÷ factor. */
  shown?: Record<string, { factor: number; unit: string; fixed: [number | null, number | null] | null }>;
  /** answer: the curves drawn (value, position on the series axis), their legend text and colour as drawn. */
  drawn_curves?: { value: string; index: number | null; label: string; color: string }[];
  /** answer: where the plot area is in the picture (fractions from the top left) and what its axes
   *  span (the file's numbers, `ax.get_xlim()`), to place calls by clicking (2D plots). */
  frame?: { box: [number, number, number, number]; xlim: [number, number]; ylim: [number, number]; xscale: string; yscale: string };
  /** Where the style's legend is (fractions of the picture from its top left) and the corner a position puts on a point. */
  legend_box?: { box: [number, number, number, number]; corner: [number, number] };
  style_grid?: boolean; // answer: whether the style draws a grid (`axes.grid`; where the Grid tick starts, 16.32)
  along?: string; // answer: the axis the points of curves run along, when x is a value
  /** answer: each plotted value's horizontal and series axis, when they aren't all the same (plan 43) */
  curves_of?: Record<string, { along: string; series: string | null }>;
  /** answer (plan 35 §19a): the view's plot type is a plugin's that isn't here, drawn as its fallback
   *  `kind` (`title`); `needs`: the plugin with its version; `words`: what is missing and where to get it. */
  drawn_as?: { kind: string; title: string; type: string; type_title: string; needs: string; words: string;
    /** the plugin is here but turned off: its id */
    off?: string };

}

/** A plot type for a file (POST /api/kinds): `why` it can't draw the first value, the values it can. */
export interface KindInfo {
  name: string;
  title: string;
  why: string | null;
  values: string[];
  /** Why this type can't draw each of the other values. */
  refused?: Record<string, string>;
  explore: boolean;
  /** Figures draw it (a computed type, Histogram, is Explore only). */
  figure: boolean;
  /** What the page needs for a type Explore shows (null: it doesn't); used for a type the page has no row of. */
  row: KindRow | null;
}

/** An entry of a place a figure's look can grow by (GET /api/places): LBD's own and any registered later. */
export interface PlaceEntry {
  name: string;
  title: string;
  /** The plot types it is offered for (null: every type). */
  kinds: string[] | null;
  /** A plugin's entry (plan 30, 3a): its plugin and version (Explore only). */
  plugin?: { id: string; version: string };
}

/** The places a figure's look can grow by (plan 30, 0f). */
export interface Places {
  /** The Complex values list. */
  value_forms: PlaceEntry[];
  /** The drawing additions (the view's `drawings`): none of LBD's own. */
  additions: PlaceEntry[];
  /** How an axis writes its numbers (the axis settings' Labels; `lbd.<kind>.axis_formats`): LBD's own first. */
  axis_formats: PlaceEntry[];
  /** Options on a plot type declared by others (`lbd.<kind>.plugins.<name>`); `kinds`: its type. */
  plot_options: PlaceEntry[];
}

/** A plot type's page row as the server knows it (`kinds.page_row`). */
export interface KindRow {
  cursor_types: CursorType[];
  strips: "cuts" | "histograms" | null;
  syncs: boolean;
  axes: "2d" | "3d";
  scales: ("x" | "y")[];
  find: boolean;
}

export interface EditorWords {
  /** calls: the targets (`on`), each target's methods that may be called, the patch classes */
  targets: CallTarget[];
  methods: Record<string, string[]>;
  patches: string[];
  /** the rcParams a style's `rcparams` may set */
  rcparams: string[];
  /** the view's groups: the properties `axes`, `right_axes`, `lines` take; `mappable`'s keys;
   *  each view call's arguments (`kwargs.colorbar` …) */
  axes: string[];
  right_axes: string[];
  lines: string[];
  mappable: string[];
  view_kwargs: Record<string, string[]>;
  /** the style's calls (`kwargs.<call>`) and the arguments each takes */
  style_kwargs: Record<string, string[]>;
  /** Lists a style form offers (the schema's `x-choices`; fixed scales' unit prefixes). */
  cmaps: string[];
  markers: string[];
  prefixes: string[];
}

export interface RenderResult {
  svg: string;
  spec: PlotSpec;
  preset: string;
  size_mm: [number, number];
  warnings: string[];
  /** each warning's cause, by its words, when known (plan 30 §3d.2) */
  causes?: Record<string, Cause>;
  /** Drawn with the style saved whole in the file (`style_base`, plan 20a §11.11). */
  style_saved: boolean;
  /** The file carries such a style, whichever is drawn (plan 35 §17). */
  style_in_file?: boolean;
  /** How the style saved in the file differs from the preset of the same name on this computer,
   *  whichever is drawn (empty: the same, or no preset of that name here). */
  style_differences: { setting: string; file: unknown; computer: unknown }[];
  /** The version of the preset drawn with (none for a built-in or the file's saved style): Save view sends it (F-2004). */
  preset_version?: string | null;
  /** A plugin drawing's plain notes (what it doesn't draw here, and why), by its place in the view's
   *  `drawings`: shown in that drawing's box (plan 41); absent from an older viewer */
  drawing_notes?: { index: number; text: string }[];
}

/** A built-in sample figure for checking a style: `title` as the button says it, what it `shows`. */
export interface StyleSample {
  name: string;
  title: string;
  shows: string;
}

export interface StyleEntry {
  name: string;
  builtin: boolean;
  customized: boolean;
  default: boolean;
  /** The names this preset had before (Rename), oldest first. */
  renamed_from: string[];
  /** A plugin's preset (plan 30): the plugin's name, shown where "built-in" shows. */
  plugin?: string;
  /** A plugin's preset: the title its manifest gives, shown in place of the name (plan 35 §16). */
  title?: string;
}

export interface StyleDetail {
  name: string;
  /** the preset as stored */
  preset: JsonObject;
  /** the part of it this LBD can use: what the Styles page edits */
  known: JsonObject;
  /** what a newer LBD wrote that this one can't use: shown read-only, kept by Save and Export */
  kept: JsonObject;
  resolved: JsonObject;
  /** The names this preset had before (Rename…), oldest first. */
  renamed_from?: string[];
  /** Changes whenever the preset's file changes; null when not stored (an unchanged built-in). */
  version: string | null;
  builtin: boolean;
  customized: boolean;
  warnings: string[];
  /** A plugin's preset (plan 30): the plugin's name. */
  plugin?: string;
}

export interface SdkCommand {
  label: string;
  code: string;
}

export interface SdkLanguage {
  id: string;
  name: string;
  order: number;
  example_file: string;
  folder: string;
  available: boolean;
  requirements: string;
  install: SdkCommand[];
  check: string;
  upgrade: string;
  uninstall: string;
  example: string;
  notes: string[];
  error: string | null;
}

export interface SdkInfo {
  version: string;
  lbd_version: string;
  bundled: boolean;
  sdk_dir: string | null;
  languages: SdkLanguage[]; // discovered from each language's language.toml, in display order
}

const TOKEN_KEY = "lbd-token";

/** Take the session token from the URL (then hide it) or from this tab's storage. */
export function initToken(): string {
  const url = new URL(window.location.href);
  const fromUrl = url.searchParams.get("token");
  if (fromUrl) {
    try {
      sessionStorage.setItem(TOKEN_KEY, fromUrl);
    } catch {
      /* storage unavailable: keep the token in memory only */
    }
    url.searchParams.delete("token");
    window.history.replaceState(null, "", url.toString());
    token = fromUrl;
    return fromUrl;
  }
  try {
    token = sessionStorage.getItem(TOKEN_KEY) ?? "";
  } catch {
    token = "";
  }
  if (!token && import.meta.env.DEV) token = "dev";
  return token;
}

let token = "";

/** The session token: the pages of one viewer session in this browser find each other by it (pages.ts). */
export function sessionToken(): string {
  return token;
}

// ---- requests waiting for a connection (F-1800) ------------------------------------------------
// A browser opens at most six connections to the viewer, shared by all its tabs. When they are all
// busy, every request waits, with nothing on screen saying why. A request still waiting after 5 s
// asks the viewer for a quick answer (/api/ping); if that doesn't come within 3 s either, the
// requests are waiting for a connection, and the page says so (at most every 30 s).
const SLOW_REQUEST_MS = 5000;
const PING_WAIT_MS = 3000;
export const TOO_MANY_PAGES =
  "Too many viewer pages are open in this browser: their requests wait for each other (a browser allows six " +
  "connections to the viewer). Close some of them.";
let onWaiting: ((text: string) => void) | null = null;
let checkingWait = false;
let saidWaiting = 0;

/** Tell `listener` when requests wait for a free connection (App shows it). */
export function onRequestsWaiting(listener: ((text: string) => void) | null) {
  onWaiting = listener;
}

async function checkConnections() {
  if (checkingWait || Date.now() - saidWaiting < 30_000) return;
  checkingWait = true;
  try {
    const answered = await Promise.race([
      fetch("/api/ping", { headers: { "X-LBD-Token": token } }).then(() => true, () => true), // failed: not this (F-2003)
      new Promise<boolean>((resolve) => window.setTimeout(() => resolve(false), PING_WAIT_MS)),
    ]);
    if (!answered && onWaiting) {
      saidWaiting = Date.now();
      onWaiting(TOO_MANY_PAGES);
    }
  } finally {
    checkingWait = false;
  }
}

/** A request that didn't reach the viewer: it stopped, or the network failed (F-2003). Not an
 *  ApiError: the viewer said nothing, so a caller may try once more. */
export class ViewerUnreachable extends Error {
  // FileView tells this apart from a refused change by its name
  override name = "ViewerUnreachable";
  constructor() {
    super("The viewer doesn't answer (stopped?). Your changes here are not saved; start the viewer again (open a file, or run lbd-view).");
  }
}
let onUnreachable: (() => void) | null = null;

/** Tell `listener` when a request didn't reach the viewer (App checks at once whether it stopped). */
export function onViewerUnreachable(listener: (() => void) | null) {
  onUnreachable = listener;
}

/** The long polls wait on purpose; every other request is watched. */
const waitsOnPurpose = (path: string) => path === "/api/pages/poll" || path === "/api/output" || /^\/api\/pages\/[^/]+\/next$/.test(path);

// ---- LBD's log and the Output panel (plan 30 §3b, §3d.3) ----

/** Whose problem a message is (plan 30 §3d.2); "LBD" marks LBD's own lines in the log. */
export type Cause = "your action" | "your file" | "the computer" | "a bug in LBD" | "a plugin";
export const CAUSES: Cause[] = ["your action", "your file", "the computer", "a bug in LBD", "a plugin"];
export type LogLevel = "Trace" | "Debug" | "Info" | "Warning" | "Error";

/** One line of LBD's log (viewer.log): its id orders the lines (time, then place in that ms). */
export interface LogLine {
  id: string;
  time: string;
  level: LogLevel;
  version: string;
  cause: Cause | "LBD";
  text: string;
  /** a traceback, folded under its line */
  detail: string;
  /** a plugin's line (its own plugin.log, plan 30c 1d): the plugin, its version, who wrote the
   *  line ("plugin": the plugin itself; "LBD": LBD about it) and the call it belongs to */
  plugin?: string;
  plugin_version?: string;
  who?: "plugin" | "LBD";
  call?: number | null;
}

/** A view of the Output panel: a filter by cause, or a plugin's own log (`plugin`), with whether
 *  its Debug and Trace lines are written (Write Debug; always with `lbd-view --plugin-dev`). */
export interface OutputView {
  id: string;
  name: string;
  causes: (Cause | "LBD")[] | null;
  plugin?: string;
  debug?: boolean;
  /** the plugin was given with `lbd-view --plugin-dev`: its Debug lines are always written */
  development?: boolean;
}

/** /api/output: a view's lines and the views to choose from (the server's list: plugins add theirs). */
export interface OutputAnswer {
  /** each view's causes (null: every line); a plugin's view names its plugin */
  views: OutputView[];
  lines: LogLine[];
  version: string;
  file: string;
}

/** A key the user gave to a plugin's function: "file_actions/<name>" or "actions/<name>", the key
 *  as "Ctrl+Alt+Shift+Meta+<key>" (plugin_keys.py, config.py PLUGIN_KEY). */
export interface PluginKey {
  plugin: string;
  function: string;
  key: string;
}
/** The keys, and those just dropped because their function no longer allows one (said once). */
export interface PluginKeysAnswer {
  keys: PluginKey[];
  dropped: (PluginKey & { text: string })[];
}

export class ApiError extends Error {
  /** `ask`: reading this needs more than the free memory (server memory.need, 20.7/20.9): the page
   *  asks "Try anyway" (the same request again after permitOnce) or "Cancel" */
  /** `again`: preparing large data was cancelled; the page offers Try again (20.19) */
  /** `problems`: a refused setting's problems with their paths (plan 20a §11.12), for an editor to mark */
  problems?: { path: string; message: string }[];
  /** whose problem it is (plan 30 §3d.2): your action, your file, the computer, a bug in LBD */
  cause?: Cause;
  /** a plugin's failure (plan 30c): the plugin and its call, for Show in Output; how it failed,
   *  the crash question asked, every plugin involved (PluginFailureAnswer) */
  plugin?: { id: string; call: number | null; version?: string; failure?: PluginFailureKind; question?: number; plugins?: string[]; left?: string };
  constructor(public status: number, message: string, public ask?: { need: number; free: number }, public again?: boolean) {
    super(message);
  }
}

// "Try anyway" (20.7, 20.9): the next Explore request about this file (open) or session (spec,
// render), or the Figure page's next picture or export of a file (`figure:<path>`, plan 23 F-212),
// may read more than the free memory; used up by that one request.
const tryAnyway = new Set<string>();
export function permitOnce(key: string) {
  tryAnyway.add(key);
}
function permitted(key: string): Record<string, string> {
  return tryAnyway.delete(key) ? { "X-LBD-Try-Anyway": "1" } : {};
}

async function call<T>(method: string, path: string, body?: unknown, params?: Record<string, string>, headers?: Record<string, string>): Promise<T> {
  const r = await send(method, path, body, params, undefined, headers);
  return (await r.json()) as T;
}

/** A request whose answer isn't JSON (e.g. a picture); errors are thrown as ApiError like call(). */
async function send(method: string, path: string, body?: unknown, params?: Record<string, string>, signal?: AbortSignal, headers?: Record<string, string>): Promise<Response> {
  const qs = params ? "?" + new URLSearchParams(params).toString() : "";
  const slow = waitsOnPurpose(path) ? 0 : window.setTimeout(checkConnections, SLOW_REQUEST_MS);
  let r: Response;
  try {
    r = await fetch(path + qs, {
      method,
      headers: { "X-LBD-Token": token, ...(body !== undefined ? { "Content-Type": "application/json" } : {}), ...headers },
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal,
    });
  } catch (e) {
    // the request didn't reach the viewer (stopped, or the network): not the browser's "Failed to
    // fetch", and the page checks at once whether the viewer is still there (F-2003)
    if (e instanceof TypeError) {
      onUnreachable?.();
      throw new ViewerUnreachable();
    }
    throw e; // cancelled (AbortError): the caller asked for it
  } finally {
    window.clearTimeout(slow);
  }
  if (!r.ok) {
    let msg = `${r.status} ${r.statusText}`;
    let ask: { need: number; free: number } | undefined;
    let again = false;
    let problems: { path: string; message: string }[] | undefined;
    let cause: Cause | undefined;
    let plugin: ApiError["plugin"];
    try {
      const j = await r.json();
      if (j && Array.isArray(j.problems)) problems = j.problems;
      if (j && typeof j.detail === "string") msg = j.detail;
      else if (j && j.detail) msg = JSON.stringify(j.detail);
      if (j && j.ask) ask = j.ask;
      if (j && j.again) again = true;
      if (j && typeof j.cause === "string") cause = j.cause as Cause;
      if (j && typeof j.plugin === "string") {
        plugin = { id: j.plugin, call: typeof j.call === "number" ? j.call : null };
        if (typeof j.version === "string") plugin.version = j.version;
        if (typeof j.failure === "string") plugin.failure = j.failure as PluginFailureKind;
        if (typeof j.question === "number") plugin.question = j.question;
        if (Array.isArray(j.plugins)) plugin.plugins = j.plugins.filter((p: unknown): p is string => typeof p === "string");
        if (typeof j.left === "string") plugin.left = j.left; // an export's temporary file left behind (plan 30e)
      }
    } catch {
      /* not JSON */
    }
    const err = new ApiError(r.status, msg, ask, again);
    err.problems = problems;
    err.cause = cause;
    err.plugin = plugin;
    throw err;
  }
  return r;
}

// ---- Explore view (server: explore.py; keep in sync with /api/explore in server.py) ----

export type ReduceStat = "max" | "min" | "mean";

export interface ExploreOpen {
  session: string;
  spec: PlotSpec;
  kind: string;
  preset: string;
  full: [[number, number], [number, number]]; // the whole data: x and y limits
  /** The looks this plot type starts with, by matplotlib's name (`axes.grid`, `lines.marker`):
   *  what the panel's own (its settings' `rcparams`) go over; only the looks the type offers. */
  looks: { "axes.grid"?: boolean; "lines.marker"?: string };
  /** each value drawn, named as the plot names it (`|S21| (dB)`) */
  data_labels?: string[];
  warnings: string[];
  /** each warning's cause, by its words, when known (plan 30 §3d.2) */
  causes?: Record<string, Cause>;
}

/** What a picture shows: its size, where the plot area is, and its axes' limits and scales. */
export interface ExploreFrameMeta {
  format: "raw" | "png";
  width: number; // image pixels
  height: number;
  dpr: number;
  plot: [number, number, number, number]; // plot area: left, top, width, height (image pixels)
  xlim: [number, number];
  ylim: [number, number];
  xscale: string; // "linear" or "log"
  yscale: string;
  full: [[number, number], [number, number]];
  data?: boolean; // false: the data itself isn't drawn
  note: string; // how the data was reduced, e.g. "highest of 6×6 cells per pixel"
  reduced: boolean;
  stat: ReduceStat;
  draft?: boolean; // the data was drawn at half resolution (while moving)
  ms: { wait: number; reduce: number; draw: number; encode: number; total?: number }; // server time; total: the whole request
  notes?: string[]; // about the view settings, e.g. chosen positions that no longer exist
  ops?: OpsInfo | null; // the operations' state (operations.py), when there are any
  hidden?: string[]; // what the scales hide (points ≤ 0 on a log scale, …): kept on screen
  empty?: string | null; // nothing can be shown, and why
  sync?: SyncKeys | Record<string, never>; // what panels must share to follow each other's zoom; empty: nothing to share
  /** per axis (x, y; a map's colour): the unit its tick labels show, `factor` the numbers shown per
   *  file number (1e-9: GHz of Hz). Limits are the file's numbers; typed ones are shown × factor. */
  shown?: Record<string, { factor: number; unit: string }>;
  /** the axes' labels as drawn ("Frequency (GHz)"): what the page names an axis by (sync keys on the stored unit) */
  labels?: { x: string; y: string };
  strips?: "cuts" | "histograms" | null; // beside the plot, for this picture
  angle?: { elev: number; azim: number; zoom: number }; // a 3D plot: what was drawn
  default_angle?: { elev: number; azim: number; zoom: number };
  sides?: Sides | null; // a scatter plot: histograms of the points in view
  equal?: boolean; // equal axes: xlim and ylim are what the server made of the view asked for
  /** the view asked for, before equal axes widened it */
  asked?: [[number, number], [number, number]];
  /** a map's colour range as drawn: sent back as fixed while the panel keeps its view (19.13) */
  clim_shown?: [number, number] | null;
  /** A map with a slider: where its colour range comes from, and while every slice's range is
   *  worked out (crange.py) how far it is, or why it failed. */
  crange?: { from: "slice" | "all" | "histogram" | "scatter"; state?: "working" | "failed"; fraction?: number; slices?: number; error?: string | null; grow?: boolean } | null;
}

/** The points in view counted along one axis: bins in the file's numbers, counts per group. */
export interface SideBins {
  edges: number[];
  counts: number[][];
  label: string;
  unit: string; // stored
}

export interface Sides {
  x: SideBins;
  y: SideBins;
  labels: string[];
  colours: string[];
}

/** A panel follows another's zoom along x (y) when these are the same (explore.py `sync_keys`). */
export interface SyncKeys {
  x: string; // the horizontal axis as drawn (label with unit)
  y: string; // maps: the vertical axis' label; curves: the vertical unit
}

/** One operation of the Explore view: its name, one of the served list's (GET /api/operations,
 *  lbd.plot.operations); the list is a view setting. */
export type OpName = string;
/** A parameter of an operation, as the server describes it (lbd.plot.operations `Param`). */
export interface OperationParam {
  name: string;
  type: "number" | "integer" | "choice";
  default: number | string;
  title: string;
  unit: string;
  choices?: string[];
  min?: number;
  max?: number;
}
/** One operation of the one list (GET /api/operations; lbd_viewer.operations `descriptors`). */
export interface OperationInfo {
  name: string;
  /** as the Processing list names it */
  title: string;
  tip: string;
  /** "complex": on the complex values (first in a list); "values": on the values as shown */
  group: "complex" | "values";
  /** the ways it runs, the first the default (none for the complex ones) */
  along: ("x" | "traces")[];
  params: OperationParam[];
  /** the Explore plot types that offer it */
  kinds: string[];
  /** A plugin's operation (plan 30, 3a): its parameters (JSON Schema, by name) and its plugin. */
  parameters?: Record<string, unknown>;
  plugin?: { id: string; name: string; version: string };
  /** A plugin's operation that makes random numbers (`random = true`): its step keeps a seed. */
  random?: boolean;
  /** A plugin's: "complex" works on the complex values as stored (group "complex"). */
  input?: "shown" | "complex";
}
export interface Op {
  op: OpName;
  along?: "x" | "traces";
  on?: boolean;
  n?: number; // smooth (mean, median): points
  method?: "mean" | "gaussian" | "median"; // smooth
  sigma?: number; // smooth, Gaussian: width in points
  bins?: number; // histogram, I/Q histogram
  tau?: number; // electrical delay, s
  phi?: number; // rotation, degrees
  /** A plugin's step (plan 30, 3a): op "<plugin id>:<name>", recorded with its plugin and version. */
  plugin?: string;
  version?: string;
  params?: Record<string, unknown>; // its parameters (the plugin's JSON Schema)
  seed?: number; // a plugin's step with random numbers: their seed, so the same numbers come back
  input?: "complex"; // a plugin's step on the complex values as stored (with LBD's complex operations)
  [param: string]: string | number | boolean | undefined | Record<string, unknown>; // another operation's parameters (its `params`)
}
export interface OpsInfo {
  notes: (string | null)[]; // per operation: null (applied), "off", or why not
  applied: number;
  shows?: string; // what the plot shows now, e.g. "dS21/dFrequency"
  unit?: string; // in which unit, e.g. "dB/GHz"
  one_to_one?: boolean; // each shown point is still a stored point
  equations?: Record<string, { error?: string; note?: string }>; // per field (x, y, z)
  names?: { name: string; means: string }[]; // what each name in an equation stands for
  names_note?: string; // why there is no legend (a summarised plot)
  offered?: string[]; // the operations this plot type offers (16.50)
  none_here?: string; // this plot type takes no operations: why, and that the list is kept (20.15)
  /** plan 30, 3a: a plugin's step that failed, by its place: its plugin and call (Show in Output) */
  plugin_failures?: Record<string, { plugin: string; call: number | null }>;
  /** plan 30, 3a: the places of plugins' steps not run (the plugin is off or missing): the row is off, with why */
  plugin_skipped?: number[];
}

// ---- a plugin's analysis in Explore (plan 30, 3a; plugin_explore.py) ----

/** A column of the results: a number the analysis declares. */
export interface AnalysisColumn {
  name: string;
  title: string;
  unit: string;
  [more: string]: unknown;
}
/** One row of the results: a trace (or all traces). */
export interface AnalysisRow {
  index: number; // the trace's place (-1: all traces)
  color: string | null;
  at: string; // the trace's coordinate as shown, or its label
  t: number | null; // a map's row: its coordinate (where its marks go)
  numbers: Record<string, [number | null, number | null]>; // name -> [value, error], stored units
  points: number | null;
  error: string | null;
  warnings: string[];
  notes: string[];
  call: number | null;
  curves: { x: (number | null)[]; y: (number | null)[]; label: string }[];
  marks: { x: number | null; y?: number | null; label?: string }[];
  /** at the panel's slider positions when run (a run over every one: the others aren't drawn or listed) */
  here?: boolean;
  /** results the analysis was given, not worked out (a parameter held fixed) */
  fixed?: string[];
  /** numbers about the answer as a whole, shown below the table (e.g. how well a model fits) */
  summary?: { name: string; value: number | null; error: number | null; unit: string; fixed: boolean }[];
}
/** A value an analysis declares (plan 35 §9): numbers on the data's points. */
export interface AnalysisValue {
  name: string;
  title: string;
  unit: string;
  over_data: boolean;
}
export interface AnalysisPage {
  run: number;
  plugin: string;
  version: string;
  name: string;
  title: string;
  state: "running" | "done" | "stopped" | "failed";
  error: string | null;
  error_call: number | null;
  done: number;
  total: number;
  columns: AnalysisColumn[];
  since: number;
  rows: AnalysisRow[];
  kind: string;
  along: "x" | "traces";
  seconds: number;
  /** random = true: the seed of its random numbers (kept with the results, saved in Save as .lbd) */
  seed?: number;
  /** plan 35 §9: run at the slider positions shown or at every one (`positions` of them) */
  over?: "shown" | "all";
  positions?: number;
  values?: AnalysisValue[];
  /** its values and results placed on the file's axes: each a value Explore shows (`<plugin>/<name>`) */
  made?: { name: string; title: string; unit: string; axes: string[] }[];
  /** why they couldn't be placed (then they stay in the table) */
  made_note?: string | null;
  /** why Keep in file isn't offered (null: it is) */
  keep?: string | null;
  /** results = "from_function": its columns are the results its first answer named */
  named?: boolean;
}

// ---- an analysis in a tab of its own (plan 36, server: analysis_tab.py) ----

export interface TabColumn {
  name: string;
  title: string;
  unit: string;
  /** "x": a place on the horizontal axis (drawn over a map) */
  on?: string | null;
  /** worked out from the others: it can't be held or limited */
  derived?: boolean;
}
/** One curve's numbers: `state` 0 good, 1 to look at (`doubts`), 2 no result (`failure`). */
export interface TabRow {
  numbers: Record<string, [number | null, number | null]>;
  summary: { name: string; title: string; value: number | null; unit: string }[];
  state: 0 | 1 | 2;
  doubts: string[];
  failure: string | null;
  fixed: string[];
}
/** Every curve's results, over the swept axes (row-major, the last axis the fastest). */
export interface TabOver {
  run: number;
  kept: boolean;
  /** the settings it was made with */
  params: JsonObject;
  written: string;
  stale: boolean;
  label: string;
  /** the values' names start so: `<plugin>/<value>` */
  prefix: string;
  axes: { name: string; label: string; unit: string; data: (number | null)[] }[];
  good: number;
  look: number;
  none: number;
  not_done: number;
  state: number[] | null;
  /** `low`, `high`: over the curves with a result found (none: those to check) */
  columns: (TabColumn & { values: (number | null)[] | null; errors: (number | null)[] | null; low: number | null; high: number | null })[];
}
/** What is drawn on the plot: curves over the data, a map model's contour lines, places over a map. */
export interface TabDrawn {
  /** `here`: the tab's curve, drawn thicker while the tab is about one */
  curves: { index: number; here?: boolean; /** its data's colour */ color?: string | null; t: number | null; x: number[]; y: (number | null)[] }[];
  lines: { x: number[]; y: number[] }[];
  points: { x: number; y: number; state: number; index: number }[];
}
export interface TabShown extends TabDrawn {
  /** curves (a map: rows) shown that have no result to draw */
  without: number;
  /** how many curves the value has */
  total: number;
  /** the curve shown: its place on each swept axis */
  where: { name: string; label: string; unit: string; index: number; value: number | null; text: string | null }[];
  /** that place by axis name: always a curve the panel shows */
  at: Record<string, number>;
  /** why there is no curve to work on, or null */
  no_curve: string | null;
  /** why a run over every curve has no place to keep its results, or null */
  cant_every: string | null;
  /** the axis the curves run along: the direction of the results */
  along: { name: string; label: string; unit: string; /** its lowest and highest number */ ends: [number, number] | null } | null;
  /** a scatter plot: the axes its curves can run along (it has no horizontal axis of its own); else null */
  directions: { name: string; label: string; length: number }[] | null;
  /** the other directions with results of every curve */
  elsewhere: { along: string; across: string | null; label: string; kept: boolean; run: number; /** there is a result to save */ some: boolean }[];
  from: { scope: "one" | "all"; about: Record<string, string>; params: JsonObject; columns: TabColumn[]; notes: string[]; version: string } | null;
  row: TabRow | null;
  all: TabOver | null;
  /** why its curves aren't drawn on this panel, or couldn't be */
  apart: string | null;
  problem: string | null;
}
/** What a panel's plot draws of the tabs: `start`: where a run would start; `alone`: without the data. */
export interface PanelDrawn extends TabDrawn {
  start: boolean;
  alone: boolean;
}
export interface TabStart extends TabDrawn {
  /** why it can't start here (no point in the range, …), or null */
  problem: string | null;
  numbers: Record<string, number | null> | null;
  columns: TabColumn[];
  about: Record<string, string>;
}
interface TabOf {
  plugin: string;
  name: string;
  value: string;
  at: Record<string, number>;
  params?: JsonObject;
  scope?: "one" | "all";
  /** a scatter plot: the axis its curves run along (none: the longest) */
  x?: string;
  /** the panel's curves chosen and operations as the page has them (its next picture may be on its way) */
  settings?: JsonObject;
  /** save: the run shown (`TabOver.run`), so that another tab's isn't saved in its place */
  run?: number;
  /** save: results in another direction than the panel's (`TabShown.elsewhere`) */
  along?: string;
  across?: string | null;
}
const tabCall = <T>(session: string, what: string, body: TabOf) => call<T>("POST", `/api/explore/${encodeURIComponent(session)}/analysis-tab/${what}`, body);

export interface ExploreFrame {
  meta: ExploreFrameMeta;
  image: ImageData | ImageBitmap;
  /** Milliseconds from asking to having the picture, measured in the page. */
  roundTripMs: number;
}

// ---- reading values (server: reading.py) ----

export type CursorType = "cross" | "vertical" | "horizontal";

/** A cursor's position (plot units) as the page asks for it; the server snaps it to the data. */
export interface CursorAsk {
  x: number;
  y: number;
  trace?: number; // curves: stay on this trace
  free?: boolean; // keep this position (not on the data)
  step?: [number, number]; // move by stored points: along x, along y (maps) or traces (curves)
}

/** One number of a read-out, as stored (curves: as plotted, e.g. |S21| in dB). */
export interface ReadItem {
  role: "x" | "y" | "z" | "series" | "spread"; // spread: an error bar's standard deviation (19.11)
  name: string;
  label: string;
  unit: string;
  value: number | null; // null: empty (missing data)
  index?: number;
  /** the position's text, for an axis with elements (format 1.2) */
  text?: string | null;
}

/** How a vertical or horizontal cursor reads a trace at its line: between stored points, or the nearest. */
export type AtLine = "interpolated" | "stored";

/** The step of the swept axis a table's row belongs to. */
export interface TraceStep {
  label: string;
  unit: string;
  value: number | null;
  text?: string | null;
}

export interface CursorRead {
  x: number; // snapped position, plot units
  y: number;
  free: boolean;
  trace?: number;
  label?: string; // the trace's name
  index: Record<string, number>; // stored indices
  items: ReadItem[];
  table?: { rows: { trace: number; label: string; series?: TraceStep | null; value: number | null; unit?: string; x: number | null }[]; more: number; label: string; unit: string; mode: AtLine };
  /** A horizontal cursor: where each visible trace crosses its height (x in stored units). */
  crossings?: { rows: { trace: number; label: string; series?: TraceStep | null; x: number[]; more: number }[]; more: number; x_label: string; x_unit: string; label: string; unit: string; y: number | null; mode: AtLine };
  points?: { x: number; y: number; trace: number; label: string; color: string }[]; // where the line meets the traces (plot units)
  line_note?: string; // why the traces aren't marked at the line
  line?: ([number, number] | null)[]; // the trace as drawn (plot units), to highlight it
  line_color?: string; // that trace's colour
  stored?: { label: string; unit: string; value: number | null }; // with operations on: the stored value behind it
  cell?: [number, number, number, number]; // maps: the cell, x0 y0 x1 y1 (plot units)
  /** a variable sweep's map drawn as rows (16.10): the curve settings that show its row or column */
  curves?: Record<"row" | "column", { x: string; index: Record<string, number> }>;
  /** a variable sweep's map: why its rows and columns can't be shown or saved */
  cuts_why?: string;
  at?: [number, number]; // maps: the cell's column and row in the map as shown
  scattered?: boolean; // a map of scattered points: no row or column through the cursor
  bin?: { lo: number; hi: number; unit: string; rows: BinRow[] }; // a histogram: the bin at the cursor
}

/** A histogram's series in a bin, or between two cursors. `fraction`: of all the series' numbers. */
export interface BinRow {
  label: string;
  count: number;
  fraction: number | null;
}

/** A cut through a map: positions (plot units) and values (plot units) along one axis. */
export interface Cut {
  pos: number[];
  z: (number | null)[];
  range: [number | null, number | null];
  fixed: string; // the axis held fixed
  index: number;
  at?: number[]; // across the rows of a variable sweep: where each entry really is (plot units)
}

/** The bar of a 3D plot under a click: its top in pixels of the picture, its labels, its stored number. */
export interface BarPick {
  row: string;
  column: string;
  row_label: string;
  column_label: string;
  panel: string;
  label: string;
  value: number;
  unit: string;
  index: Record<string, number>;
  at: [number, number];
}

export interface CursorsAnswer {
  type: CursorType;
  cursors: (CursorRead | null)[];
  cuts?: { row?: Cut; column?: Cut };
  cuts2?: { row?: Cut; column?: Cut }; // through cursor 2
  between?: { rows: BinRow[] }; // a histogram with two cursors: from the one's bin to the other's
}

export interface Histogram {
  edges: number[]; // plot units (log-spaced on a log colour scale)
  counts: number[];
  lowest: number;
  highest: number;
  auto: [number, number];
  log: boolean;
  cells: number;
  /** a map too big for memory: counted from its summary's blocks, so the shape is approximate */
  approximate?: boolean;
  /** how many slider positions it counts: more than 1 with the colour range from all slices */
  slices?: number;
}

async function exploreRender(
  session: string,
  view: {
    xlim?: [number, number] | null;
    ylim?: [number, number] | null;
    stat: ReduceStat;
    format?: "raw" | "png";
    draft?: boolean; // while zooming or panning: the data at half resolution (faster)
    settings?: object; // how the data is shown: ViewSettings in ExploreView.tsx
    width?: number; // the panel's size now (CSS pixels), when it changed since opening
    height?: number;
    dpr?: number;
    angle?: unknown; // a 3D plot: {elev, azim, zoom}
    data?: boolean; // false: without the data itself (a plugin's results looked at alone)
  },
  signal?: AbortSignal,
): Promise<ExploreFrame> {
  const t0 = performance.now();
  const r = await send("POST", `/api/explore/${encodeURIComponent(session)}/render`, { format: "raw", ...view }, undefined, signal, permitted(session));
  const meta = JSON.parse(r.headers.get("X-LBD-Frame") ?? "{}") as ExploreFrameMeta;
  const blob = await r.blob();
  let image: ImageData | ImageBitmap;
  if (meta.format === "png") {
    image = await createImageBitmap(blob);
  } else {
    image = new ImageData(new Uint8ClampedArray(await blob.arrayBuffer()), meta.width, meta.height);
  }
  return { meta, image, roundTripMs: performance.now() - t0 };
}

/** The check for a new version (server updates.py, plan 16.25). */
export interface UpdatesState {
  current: string;
  /** the newest release when last checked, or null (never checked) */
  latest: string | null;
  /** its release page on GitHub */
  url: string;
  /** when it was last checked (local time, ISO), or null */
  checked_at: string | null;
  newer: boolean;
  /** "Never remind" was chosen for this version */
  never_for: string | null;
  /** the automatic check (at the viewer's start) is still running */
  checking: boolean;
  /** this viewer checks by itself (a real start, not --dev) */
  automatic: boolean;
  /** the one-line install command for this system, or null */
  install_command: string | null;
  /** show the reminder window now (only for the page that asked with claim) */
  remind: boolean;
}

export type RemindChoice = "later" | "never" | "install";

export const api = {
  /** Open an Explore session for a file, drawn for a panel of width × height CSS pixels. */
  exploreOpen: (path: string, spec: PlotSpec | null, width: number, height: number, dpr: number) =>
    call<ExploreOpen>("POST", "/api/explore", { path, spec, width: Math.round(width), height: Math.round(height), dpr }, undefined, permitted(path)),
  exploreRender,
  /** The log's lines of a view; `after` a line's id: only newer ones; `wait` seconds: a long poll. */
  output: (view: string, after?: string | null, wait = 0, signal?: AbortSignal) =>
    send("GET", "/api/output", undefined, { view, ...(after ? { after } : {}), ...(wait ? { wait: String(wait) } : {}) }, signal).then(
      (r) => r.json() as Promise<OutputAnswer>,
    ),
  /** A message the page showed, written in LBD's log. */
  outputLine: (line: { level: "Info" | "Warning" | "Error"; cause: Cause; where?: string | null; text: string }) =>
    call<{ ok: boolean }>("POST", "/api/output", line),
  /** Open the log's folder: LBD's, or a plugin's (`plugin`: its id). */
  outputFolder: (plugin?: string) => call<{ ok: boolean }>("POST", "/api/output/folder", undefined, plugin ? { plugin } : undefined),
  /** Write Debug for a plugin: its Debug and Trace lines written into its log (settings group `plugins`). */
  outputDebug: (plugin: string, on: boolean) => call<{ debug: string[] }>("PUT", "/api/output/debug", { plugin, on }),
  /** Think the file is fine? Report it: the text of a bug report (shown before copying). */
  outputReport: (path: string, message: string) => call<{ text: string }>("POST", "/api/output/report", { path, message }),
  /** "Try anyway": the next open of this file, or request to this session, may read more than the free memory. */
  permitOnce,
  exploreClose: (session: string) => call<{ ok: boolean }>("DELETE", `/api/explore/${encodeURIComponent(session)}`),
  /** The one list of operations (lbd_viewer.operations `descriptors`). */
  operations: () => call<{ operations: OperationInfo[] }>("GET", "/api/operations"),
  /** Cursors snapped to the stored data, their read-outs and (maps) the cuts through cursor 1. */
  kinds: (path: string, spec: PlotSpec) => call<{ kinds: KindInfo[]; /** what LBD said reading the file */ warnings: string[] }>("POST", "/api/kinds", { path, spec }),
  exploreCursors: (    session: string,
    body: { cursors: CursorAsk[]; type: CursorType; xlim: number[]; ylim: number[]; width: number; height: number; cuts: boolean; every: boolean; at_line: AtLine; together: boolean },
  ) => call<CursorsAnswer>("POST", `/api/explore/${encodeURIComponent(session)}/cursors`, body),
  /** Where the max, min or peak (farthest from the median) is, in a range of the stored data. */
  explorePick: (session: string, x: number, y: number) =>
    call<{ pick: BarPick | null }>("POST", `/api/explore/${encodeURIComponent(session)}/pick`, { x, y }),
  /** On a map, `along`: only the cuts ("row", "column") through the cell `at` (plan 28 item 10). */
  exploreFind: (session: string, what: "max" | "min" | "peak", xlim: number[], ylim: number[], trace?: number, along?: { at: [number, number]; cuts: ("row" | "column")[] }) =>
    call<{ x: number; y: number; trace?: number }>("POST", `/api/explore/${encodeURIComponent(session)}/find`, { what, xlim, ylim, trace, ...(along ?? {}) }),
  /** The map's values counted, with these view settings (chosen rows, colour scale). */
  exploreHistogram: (session: string, settings: object) =>
    call<Histogram>("POST", `/api/explore/${encodeURIComponent(session)}/histogram`, { settings }),
  /** The delay (s) or rotation (degrees) that straightens the data in an x range (plot units). */
  exploreCalculate: (session: string, what: "delay" | "rotation", index: number, xlim: number[], trace?: number) =>
    call<{ value: number; unit: string }>("POST", `/api/explore/${encodeURIComponent(session)}/calculate`, { what, index, xlim, trace }),
  /** Save a cut as a new .lbd file; without a path, only suggest one. */
  exploreStopPlugin: (session: string) => call<{ stopped: boolean }>("POST", `/api/explore/${encodeURIComponent(session)}/stop-plugin`),
  analysisStart: (session: string, body: { plugin: string; name: string; params: Record<string, unknown>; along?: string; trace?: number; seed?: number; over?: "shown" | "all" }) =>
    call<AnalysisPage>("POST", `/api/explore/${encodeURIComponent(session)}/analyses`, body),
  analysisPage: (session: string, run: number, since: number) =>
    call<AnalysisPage>("GET", `/api/explore/${encodeURIComponent(session)}/analyses/${run}?since=${since}`),
  analysisStop: (session: string, run: number) => call<{ stopping: number }>("POST", `/api/explore/${encodeURIComponent(session)}/analyses/${run}/stop`),
  analysisTab: {
    shown: (session: string, body: TabOf) => tabCall<TabShown>(session, "shown", body),
    start: (session: string, body: TabOf) => tabCall<TabStart>(session, "start", body),
    /** the further fields the settings chosen need, as JSON Schemas; `problem`: why they can't be told */
    describe: (session: string, body: TabOf) => tabCall<{ fields: Record<string, JsonObject>; problem: string | null }>(session, "describe", body),
    run: (session: string, body: TabOf) => tabCall<AnalysisPage>(session, "run", body),
    copy: (session: string, body: TabOf) => tabCall<{ text: string }>(session, "copy", body),
    /** take out results that aren't in the file (`run`: those the page shows) */
    remove: (session: string, body: TabOf) => tabCall<{ ok: boolean }>(session, "remove", body),
    save: (session: string, body: TabOf) => tabCall<{ proposals: Proposal[] }>(session, "save", body),
  },
  /** Keep in file (plan 35 §9): the run's results proposed for the file's part of its plugin */
  analysisKeep: (session: string, run: number) =>
    call<{ proposals: Proposal[] }>("POST", `/api/explore/${encodeURIComponent(session)}/analyses/${run}/keep`),
  analysisCopy: (session: string, run: number) => call<{ text: string }>("GET", `/api/explore/${encodeURIComponent(session)}/analyses/${run}/copy`),
  analysisSave: (session: string, run: number, path?: string) =>
    call<{ path: string; notes?: string[] }>("POST", `/api/explore/${encodeURIComponent(session)}/analyses/${run}/save`, { path: path ?? null }),
  exploreSaveCut: (session: string, which: "row" | "column" | "trace", index: Record<string, number>, trace?: number, path?: string) =>
    call<{ path: string }>("POST", `/api/explore/${encodeURIComponent(session)}/save-cut`, { which, index, trace, path: path ?? null }),
  /** Save what panels show as CSV: without `path` the plan (name, size, options); with it, a job. */
  /** The system's Save dialog, in the data file's folder with `name` filled in; `path` null: cancelled.
   *  501: no dialog on this computer. */
  pickSave: (path: string | null, name: string, fmt: SaveFormat, title: string) =>
    call<{ path: string | null }>("POST", "/api/pick-save", { path, name, fmt, title }),
  /** Write a file the viewer gave (download) to a path chosen with pickSave. */
  async saveFile(path: string, data: Blob) {
    const r = await fetch(`/api/save-file?${new URLSearchParams({ path })}`, { method: "POST", headers: { "X-LBD-Token": token }, body: data });
    if (!r.ok) throw new ApiError(r.status, await errorText(r));
  },
  /** Write a picture to a path chosen with pickSave. */
  async savePicture(path: string, png: Blob) {
    const r = await fetch(`/api/save-picture?${new URLSearchParams({ path })}`, { method: "POST", headers: { "X-LBD-Token": token }, body: png });
    if (!r.ok) throw new ApiError(r.status, await errorText(r));
  },
  /** The whole file as CSV: one group of values (without `path`: its groups, the size, a name). */
  fileCsv: (file: string, group: string | null, choice: ExportChoice, path?: string) =>
    call<ExportPlan & { job: string; paths: string[] }>("POST", "/api/file-csv", {
      file,
      group,
      layout: choice.layout,
      rows_are: choice.rows_are,
      path,
    }),
  exportCsv: (sessions: string[], choice: ExportChoice, views: { xlim: number[]; ylim: number[] }[] | null, path?: string, names?: string[], cuts?: ExportCut[] | null) =>
    call<ExportPlan & { job: string; paths: string[] }>("POST", "/api/explore/export-csv", {
      sessions,
      ...choice,
      views,
      names,
      cuts,
      path: path ?? null,
    }),
  exports: () => call<{ jobs: ExportJob[] }>("GET", "/api/exports"),
  cancelExport: (job: string) => call<{ ok: boolean }>("POST", "/api/exports/cancel", { job }),
  /** The one list of jobs; `revision` grows with each change (the long poll's "jobs_changed"). */
  jobs: () => call<{ revision: number; jobs: JobInfo[] }>("GET", "/api/jobs"),
  stopJob: (job: string) => call<{ ok: boolean }>("POST", "/api/jobs/stop", { job }),
  plugins: () => call<PluginList>("GET", "/api/plugins"),
  pluginOn: (id: string, on: boolean) =>
    call<{ on: boolean; revision: number }>("POST", `/api/plugins/${encodeURIComponent(id)}/${on ? "on" : "off"}`),
  pluginSettings: (id: string) => call<PluginSettings>("GET", `/api/plugins/${encodeURIComponent(id)}/settings`),
  /** Save some or all settings; a wrong value is refused naming it. */
  setPluginSettings: (id: string, values: JsonObject) =>
    call<PluginSettings>("PUT", `/api/plugins/${encodeURIComponent(id)}/settings`, { values }),
  /** Call a contribution (`kind`: the manifest's, e.g. "commands") in the plugin's own process.
   *  `callId`: a number from pluginCallId, so the call can be stopped (pluginStop) while it runs. */
  pluginCall: (id: string, kind: string, name: string, args: JsonObject = {}, callId?: number) =>
    call<{ result: PluginCallResult; proposals?: Proposal[]; windows?: WindowAsked[] }>("POST", `/api/plugins/${encodeURIComponent(id)}/call`,
      callId !== undefined ? { kind, name, args, call: callId } : { kind, name, args }),
  /** Export with a plugin's format (plan 30e, 3e): the system's Save dialog, then the plugin's
   *  call; `path` null if the dialog was cancelled. 501: no dialog on this computer. */
  pluginExport: (id: string, body: PluginExportBody) =>
    call<{ path: string | null; warnings: string[]; result?: PluginCallResult }>("POST", `/api/plugins/${encodeURIComponent(id)}/export`, body),
  /** Background automation (plan 30e, 3e): the automations turned on, on and off per folder. */
  pluginAutomations: () => call<{ automations: PluginAutomation[] }>("GET", "/api/plugin-automations"),
  pluginAutomationOn: (body: PluginAutomationBody) => call<{ automations: PluginAutomation[] }>("POST", "/api/plugin-automations/on", body),
  pluginAutomationOff: (body: PluginAutomationBody) => call<{ automations: PluginAutomation[] }>("POST", "/api/plugin-automations/off", body),
  /** The system's folder dialog for an automation: the folder it watches, or where its results go. */
  pluginAutomationFolder: (what: "watched" | "output") =>
    call<{ path: string | null }>("POST", "/api/plugin-automations/pick-folder", { what }),
  // -- plan 30e, 3d: the Library's columns from plugins, results in files, metadata proposals
  libraryPluginColumns: () => call<PluginColumns>("GET", "/api/library/plugin-columns"),
  /** The columns from plugins shown, in order (each with its width or null). */
  setLibraryPluginColumns: (columns: { id: string; width: number | null }[]) =>
    call<PluginColumns>("PUT", "/api/library/plugin-columns", { columns }),
  /** Write a proposal into its file (`keys`: a metadata proposal's ticked keys). */
  applyPluginProposal: (id: number, keys?: string[]) =>
    call<{ path: string; written: string[] }>("POST", `/api/plugins/proposals/${id}`, keys ? { keys } : {}),
  /** Drop a proposal (Cancel): nothing is written. */
  dropPluginProposal: (id: number) => call<{ dropped: boolean }>("DELETE", `/api/plugins/proposals/${id}`),
  /** what LBD Viewer replaced or removed in a file and can bring back, the newest first */
  fileEarlier: (path: string) =>
    call<{ versions: EarlierVersion[]; version: string | null }>("GET", `/api/file/earlier?${new URLSearchParams({ path })}`),
  /** `version`: the file's as shown; changed since: refused (null: not looked at) */
  bringBackEarlier: (path: string, number: number, version: string | null) =>
    call<{ versions: EarlierVersion[]; version: string | null }>("POST", "/api/file/earlier/back", { path, number, version }),
  filePluginParts: (path: string) =>
    call<{ parts: FilePluginPart[]; version: string | null }>("GET", `/api/file/plugin-parts?${new URLSearchParams({ path })}`),
  /** Remove one plugin's part from a data file, or one set of results in it (`version`: the file's as shown; changed since: refused). */
  removeFilePluginPart: (path: string, plugin: string, version: string, group?: string) =>
    call<{ parts: FilePluginPart[]; version: string }>("POST", "/api/file/plugin-parts/remove", { path, plugin, version, group }),
  // -- end of plan 30e, 3d
  /** A call number for the next pluginCall, given before it so it can be stopped. */
  pluginCallId: () => call<{ call: number }>("POST", "/api/plugins/call-id"),
  /** The counts in the plugins' status items, counted by LBD (plan 35 §18; the long poll's "status_counts_changed"). */
  pluginStatusCounts: () => call<StatusCounts>("GET", "/api/plugins/status-counts"),
  /** Stop a running call of the plugin (its cancel flag; its process ended 5 s later if it goes on). */
  pluginStop: (id: string, callId: number) =>
    call<{ stopping: number }>("POST", `/api/plugins/${encodeURIComponent(id)}/stop`, { call: callId }),
  /** A call a plugin's own screen asks for (lbd.call): as pluginCall, but it saves no files (review 2 #8). */
  pluginScreenCall: (id: string, kind: string, name: string, args: JsonObject = {}) =>
    call<{ result: PluginCallResult; proposals?: Proposal[]; windows?: WindowAsked[] }>("POST", `/api/plugins/${encodeURIComponent(id)}/call`,
      { kind, name, args, screen: true }),
  /** A new opening of a plugin's screen: the folder its files are served from (a key of its own)
   *  and the proof its own document says in its hello (review 2 #2). */
  pluginScreenOpening: (id: string) =>
    call<{ screen: string; proof: string }>("POST", `/api/plugins/${encodeURIComponent(id)}/screen-opening`),
  /** A plugin's screen loaded another page in its place and was closed: logged as a Warning in its log. */
  pluginScreenLeft: (id: string, page: string) =>
    call<{ text: string }>("POST", `/api/plugins/${encodeURIComponent(id)}/screen-left`, { page }),
  // -- plan 30d, 2c: the icon of a plugin's view or page (an SVG or PNG in its package), as a blob: URL
  async pluginIcon(id: string, kind: string, name: string): Promise<string> {
    const r = await fetch(`/api/plugins/${encodeURIComponent(id)}/icon?${new URLSearchParams({ kind, name })}`, { headers: { "X-LBD-Token": token } });
    if (!r.ok) throw new ApiError(r.status, await errorText(r));
    return URL.createObjectURL(await r.blob());
  },
  /** The answer to the crash question "<plugin> stopped working": keep it on or turn it off, and
   *  Don't ask again for this plugin. 404 when another page answered it already. */
  answerPluginCrash: (id: string, question: number, keepOn: boolean, dontAskAgain = false) =>
    call<{ plugin: string; kept_on: boolean; muted: boolean }>("POST", `/api/plugins/${encodeURIComponent(id)}/crash`,
      { question, keep_on: keepOn, dont_ask_again: dontAskAgain }),

  /** Add a plugin from its project folder (development), a wheel, a bundle or a folder of wheels;
   *  off until turned on. For a file, `shown`: the preview's checksum and per plugin the packages
   *  shown (`name==version`): a file or packages changed since, or a plugin not shown, is refused. */
  addPlugin: (path: string, shown: { sha256?: string; packages: Record<string, string[]> }) =>
    call<PluginAdded>("POST", "/api/plugins/add", { path, ...shown }),
  /** Remove a plugin; `settings`: its settings file too. */
  removePlugin: (id: string, settings = false) =>
    call<{ removed: string; revision: number; settings_removed: boolean }>("DELETE", `/api/plugins/${encodeURIComponent(id)}`, undefined, settings ? { settings: "true" } : undefined),
  // Settings → Plugins (plan 30d, 2b)
  /** The native folder dialog for a plugin's project folder; `path` null when cancelled (501: none here). */
  pluginPickFolder: () => call<{ path: string | null }>("POST", "/api/plugins/pick-folder"),
  /** The native file dialog for a plugin's file (.whl, .lbdplugin); `path` null when cancelled (501: none here). */
  pluginPickFile: () => call<{ path: string | null }>("POST", "/api/plugins/pick-file"),
  /** What adding the folder would add, read from its manifests: nothing is added or run. `token`:
   *  this page's name for the reading, so that its Stop ends this one only. */
  pluginPreview: (path: string, token?: string) =>
    call<PluginPreview>("POST", "/api/plugins/preview", token ? { path, token } : { path }),
  /** Stop the reading named `token`: it ends (its packages' lookup too) and is answered as stopped;
   *  other pages' readings go on. */
  pluginPreviewStop: (token: string) => call<{ stopped: number }>("POST", "/api/plugins/preview-stop", { token }),
  /** The tools for adding plugins (a Python and uv's downloads): their folder and the bytes they take. */
  pluginTools: () => call<{ path: string; size: number }>("GET", "/api/plugins/tools"),
  /** Check: the plugin's manifest, plugin API, requires_lbd and Python read again from disk. */
  pluginCheck: (id: string) => call<PluginCheck>("POST", `/api/plugins/${encodeURIComponent(id)}/check`),
  /** The crash question's Don't ask again for this plugin: set, or undone (`muted` false). */
  pluginMute: (id: string, muted: boolean) =>
    call<{ muted: boolean; revision: number }>("POST", `/api/plugins/${encodeURIComponent(id)}/mute`, { muted }),
  /** Save as file… (plan 35 §19a.3): the plugin as installed, as a .lbdplugin where the Save dialog says; `path` null when cancelled. */
  pluginSaveAsFile: (id: string) =>
    call<{ path: string | null; wheels?: string[]; size?: number }>("POST", `/api/plugins/${encodeURIComponent(id)}/save-as-file`),
  /** A plugin form's file field, Choose…: the system's file dialog from your first folder; `path` null when cancelled (501: none here). */
  pluginPickSettingFile: () => call<{ path: string | null }>("POST", "/api/plugins/pick-setting-file"),
  /** Start without plugins: until the viewer stops, as `lbd-view --no-plugins`. */
  pluginsStartWithout: () => call<{ enabled: false; revision: number }>("POST", "/api/plugins/start-without"),
  /** The Explore view LBD remembers for a file (its database, never the file); `note` says why
   *  a remembered view no longer fits. */
  remembered: (path: string) => call<{ state: JsonObject | null; note: string | null }>("GET", "/api/explore/remembered", undefined, { path }),
  remember: (path: string, state: object) => call<{ ok: boolean }>("PUT", "/api/explore/remembered", { path, state }),
  forget: (path: string) => call<{ ok: boolean }>("DELETE", "/api/explore/remembered", undefined, { path }),
  /** Other plot settings for an open session; answers like exploreOpen. */
  exploreSpec: (session: string, spec: PlotSpec) =>
    call<ExploreOpen>("POST", `/api/explore/${encodeURIComponent(session)}/spec`, { spec }, undefined, permitted(session)),
  /** A file being measured has a new version: the session adds only its new rows (19.15); `extended` false: open it again. */
  exploreExtend: (session: string, version: string) =>
    call<{ extended: boolean; full: [[number, number], [number, number]]; warnings: string[] }>("POST", `/api/explore/${encodeURIComponent(session)}/extend`, { version }),

  state: () =>
    call<AppState>("GET", "/api/state").then((s) => {
      setOpenedIn(s.opened_in); // new pages open the way this one was opened (plan 40)
      return s;
    }),
  heartbeat: () => call<{ ok: boolean }>("POST", "/api/heartbeat"),
  open: (path: string) => call<{ path: string }>("POST", "/api/open", { path }),
  /** `kind`: where it is kept (undefined: not said) */
  addRoot: (path: string, kind?: FolderKind) => call<{ roots: string[] }>("POST", "/api/roots", { path, ...(kind ? { kind } : {}) }),
  setFolderKind: (path: string, kind: FolderKind) => call<{ folder_kinds: Record<string, FolderKind> }>("PUT", "/api/roots/kind", { path, kind }),
  removeRoot: (path: string) => call<{ roots: string[] }>("DELETE", "/api/roots", undefined, { path }),
  rootSummary: (path: string) => call<RootSummary>("GET", "/api/roots/summary", undefined, { path }),
  /** a folder typed: its whole path, or why it isn't one */
  /** a folder chosen to be added: its whole path, and what the system says of where it is kept */
  checkFolder: (path: string) => call<{ path: string; network: boolean; sync: string | null }>("POST", "/api/check-folder", { path }),
  pickFolder: () => call<{ path: string | null }>("POST", "/api/pick-folder"),
  /** ☰ → Open a file… (plan 35 §1.1): the system's Open dialog; the path chosen can then be read */
  pickOpenFile: () => call<{ path: string | null }>("POST", "/api/pick-open-file"),
  /** the keys the user gave to plugins' functions (plan 35 §1; plugin_keys.py) */
  pluginKeys: () => call<PluginKeysAnswer>("GET", "/api/plugin-keys"),
  setPluginKey: (plugin: string, fn: string, key: string | null) =>
    call<PluginKeysAnswer>("PUT", "/api/plugin-keys", { plugin, function: fn, key }),
  list: (path: string, endings: string[] = []) =>
    call<DirListing>("GET", "/api/list", undefined, endings.length ? { path, also: endings.join(",") } : { path }),
  /** Whether a folder holds a file of these kinds, in it or below it; null: some of it couldn't be
   *  read (plan 35 §11: a plugin page's Folders with `empty_folders = "hide"`). */
  holds: (path: string, kinds: string[]) =>
    call<{ holds: boolean | null; error: string | null }>("GET", "/api/holds", undefined, { path, kinds: kinds.join(",") }),
  /** What changed on disk: see watch.ts. Reads only sizes and times; never opens a file. */
  changes: (files: string[], dirs: string[]) => call<Changes>("POST", "/api/changes", { files, dirs }),
  search: (root: string, q: string) => call<SearchResult>("GET", "/api/search", undefined, { root, q }),
  /** `explore`: with the values an analysis made in Explore (plan 35 §9) */
  file: (path: string, explore = false) => call<FileInfo>("GET", "/api/file", undefined, explore ? { path, explore: "true" } : { path }),
  /** `whole`: spec and style are the whole plot settings and the file's own style as shown (the
   *  Figure page), not changes over the file's saved ones. `complete`: `style` is a complete style
   *  that replaces the preset and the file's own (the Styles page's preview). */
  /** `newest`: which figure of a page this is (its key and a number counting up): one still waiting
   *  for a drawing worker when a newer one of that key comes isn't drawn (409; plan 41, A1) */
  render: async (path: string, spec: PlotSpec | null, preset: string | null, style: JsonObject | null, styleFile?: string | null, whole = false, complete = false, signal?: AbortSignal, newest?: { key: string; n: number }) =>
    (await (await send("POST", "/api/render", { path, spec, preset, style, style_file: styleFile ?? null, whole, ...(complete ? { style_complete: true } : {}), ...(newest ? { newest_key: newest.key, newest: newest.n } : {}) }, undefined, signal, permitted(`figure:${path}`))).json()) as RenderResult,
  /** The file's saved view drawn unseen, to compare a figure with it (F-1225); its own address, so
   *  it is never taken for the figure on show. */
  renderSaved: async (path: string, spec: PlotSpec, style: JsonObject) =>
    (await (await send("POST", "/api/render", { path, spec, preset: null, style, style_file: null, whole: true }, { for: "saved-view" }, undefined, permitted(`figure:${path}`))).json()) as RenderResult,
  /** An axis' values in full, e.g. to jump to the point nearest a typed value. */
  axis: (path: string, name: string) => call<AxisValues>("GET", "/api/axis", undefined, { path, name }),
  imageInfo: (path: string) => call<ImageInfo>("GET", "/api/image/info", undefined, { path }),
  styleFile: (path: string) => call<StyleFileInfo>("GET", "/api/stylefile", undefined, { path }),
  /** Import a style file as a preset: `content` is a .lbd.json file's JSON (object or text), or with
   *  format "mpl" an .mplstyle file's text (its rcParams; the lines that can't be used come back in
   *  `warnings`, each naming its setting). An older LBD's style is refused (400, in words). */
  importStyle: (name: string, content: unknown, overwrite = false, format: "lbd" | "mpl" = "lbd") =>
    call<StyleDetail>("POST", "/api/styles/import", { name, content, overwrite, format }),
  /** Save the view into the file. With `if_version`, a file changed since then gives 409. */
  saveFilePlot: (path: string, changes: { spec?: PlotSpec | null; style?: JsonObject | null; style_name?: string | null; if_version?: string | null; style_from?: "file" | "computer" | null; preset_version?: string | null; drawn_as?: string }) =>
    call<FileInfo>("PUT", "/api/file/plot", { path, ...changes }),
  styles: () => call<StyleEntry[]>("GET", "/api/styles"),
  style: (name: string) => call<StyleDetail>("GET", `/api/styles/${encodeURIComponent(name)}`),
  /** `ifVersion`: the preset's version when it was loaded; a save from an outdated copy (another
   * tab saved meanwhile) fails with 409. Leave it out for a new preset or to overwrite. */
  saveStyle: (name: string, preset: JsonObject, ifVersion?: string | null, isNew = false) =>
    // isNew: only if no style of that name exists (+ New, Duplicate), else 409 (plan 23, F-708)
    call<StyleDetail>("PUT", `/api/styles/${encodeURIComponent(name)}`, { preset, if_version: ifVersion ?? null, new: isNew }),
  deleteStyle: (name: string) => call<StyleEntry[]>("DELETE", `/api/styles/${encodeURIComponent(name)}`),
  /** Download a preset as a .lbd.json style file ("lbd") or a matplotlib .mplstyle ("mpl"). */
  async exportStyle(name: string, format: "lbd" | "mpl") {
    return download(`/api/styles/${encodeURIComponent(name)}/export?format=${format}`, "GET", undefined, `${name}.${format === "lbd" ? "lbd.json" : "mplstyle"}`);
  },
  /** An image as a blob: URL (the session token can't be sent from an <img> tag). */
  async imageUrl(path: string): Promise<string> {
    const r = await fetch(`/api/image?${new URLSearchParams({ path })}`, { headers: { "X-LBD-Token": token } });
    if (!r.ok) throw new ApiError(r.status, await errorText(r));
    return URL.createObjectURL(await r.blob());
  },
  fonts: () => call<{ installed: string[]; generic: string[] }>("GET", "/api/fonts"),
  styleDefaults: () => call<{ defaults: JsonObject; schema: JsonObject }>("GET", "/api/style-defaults"),
  /** The built-in sample figures of the Styles page's preview (lbd.plot.samples). */
  styleSamples: () => call<{ samples: StyleSample[] }>("GET", "/api/style-preview"),
  /** A sample figure drawn with `style` (complete, as edited): answered as `render` answers. */
  /** `view`: parts of a view drawn too (a plugin's drawing in Show every part, plan 30); left out without. */
  stylePreview: async (sample: string, style: JsonObject, view: JsonObject | null = null, signal?: AbortSignal) =>
    (await (await send("POST", "/api/style-preview", { sample, style, ...(view ? { view } : {}) }, undefined, signal)).json()) as { svg: string; spec: PlotSpec; size_mm: [number, number]; warnings: string[] },
  /** The Library's files saved with a preset, and updating them to it (plan 20a §11.11). */
  styleFiles: (name: string) => call<{ files: StyleUser[] }>("GET", `/api/styles/${encodeURIComponent(name)}/files`),
  /** The same files grouped by what updating them to the preset changes (plan 30 §3c). */
  styleFilesDifferences: (name: string) =>
    call<{ groups: StyleUsersGroup[] }>("GET", `/api/styles/${encodeURIComponent(name)}/files/differences`),
  /** Rename a preset on the server: the default moves with it, the old name is remembered (plan 23). */
  renameStyle: (name: string, to: string) => call<StyleEntry[]>("POST", `/api/styles/${encodeURIComponent(name)}/rename`, { name: to }),
  /** Duplicate a preset as `to` (F-1701): `preset` (the form, unsaved changes too) plus the stored
   *  settings kept from a newer LBD; a name in use is 409. */
  duplicateStyle: (name: string, to: string, preset?: JsonObject) =>
    call<StyleDetail>("POST", `/api/styles/${encodeURIComponent(name)}/duplicate`, { name: to, ...(preset ? { preset } : {}) }),
  /** Update files to the preset: a job in Jobs (plan 30 §3c), one item per file; `versions` (by
   *  path, as `styleFiles` gave them): a file changed since is left as it is. */
  updateStyleFiles: (name: string, paths: string[], versions?: Record<string, string>) =>
    call<{ job: string }>("POST", `/api/styles/${encodeURIComponent(name)}/files`, { paths, ...(versions ? { versions } : {}) }),
  /** What the JSON editor suggests (plan 20a §7.4). */
  editorWords: () => call<EditorWords>("GET", "/api/editor/words"),
  /** A style or a view's calls checked as Apply uses them; refused: an ApiError with `problems`
   *  (paths such as "rcparams.font.size", "calls[2]"). */
  checkStyle: (style: JsonObject | StyleData) => call<{ ok: true }>("POST", "/api/check/style", { style }),
  checkCalls: (calls: unknown) => call<{ ok: true }>("POST", "/api/check/calls", { calls }),
  /** Every rcParam, the calls' arguments and LBD's own parts, for the style forms (28a §6). */
  styleCatalogue: () => call<StyleCatalogue>("GET", "/api/style-catalogue"),
  places: () => call<Places>("GET", "/api/places"),
  /** A property cycle's text as a table of entries, read by matplotlib (null: its default). */
  styleCycle: (text: string | null) => call<CycleTable>("POST", "/api/style/cycle", { text }),
  /** A table of entries written as a property cycle's text, checked and read back. */
  styleCycleText: (props: string[], entries: Record<string, Json>[]) => call<CycleText>("POST", "/api/style/cycle-text", { props, entries }),
  /** The preset files made by an older LBD: not read; to delete (deleteStyle) or make again. */
  olderStyles: () => call<{ older: OlderStyle[] }>("GET", "/api/older-styles"),
  setDefaultStyle: (name: string) => call<AppState>("PUT", "/api/settings", { default_style: name }),
  setOpenFilesIn: (where: OpenFilesIn) => call<AppState>("PUT", "/api/settings", { open_files_in: where }),
  /** How the pages open on this computer (plan 40). */
  openIn: () => call<OpenInState>("GET", "/api/open-in"),
  setOpenIn: (way: OpenIn) => call<OpenInState>("PUT", "/api/open-in", { open_in: way }),
  /** The viewer opens its own pages (LBD's own window): `urls`, or none to bring its window forward. */
  showPages: (urls: string[]) => call<{ shown: boolean; way: OpenIn }>("POST", "/api/show", { urls }),
  setOpenDataIn: (where: OpenDataIn) => call<AppState>("PUT", "/api/settings", { open_data_in: where }),
  setTheme: (theme: Theme) => call<AppState>("PUT", "/api/settings", { theme }),
  /** a plugin's colours ("<plugin id>/<theme name>"), or "" for LBD's own (plan 30, 3c) */
  setPluginTheme: (id: string) => call<AppState>("PUT", "/api/settings", { plugin_theme: id }),
  setFirstStart: (changes: { first_start_done?: boolean; check_updates?: boolean }) => call<AppState>("PUT", "/api/settings", changes),
  resetSettings: (section: string) => call<AppState>("POST", "/api/settings/reset", { section }),
  /** What is known about a new version; claim: this page shows the reminder if it is due (once per start). */
  updates: (claim = false) => call<UpdatesState>("GET", "/api/updates", undefined, claim ? { claim: "true" } : undefined),
  /** Ask GitHub now; fails with the reason (no internet, ...). */
  checkUpdates: () => call<UpdatesState>("POST", "/api/updates/check"),
  remindUpdates: (choice: RemindChoice) => call<UpdatesState>("POST", "/api/updates/remind", { choice }),
  setLibrary: (changes: Partial<LibrarySettings>) => call<AppState>("PUT", "/api/settings", { library: changes }),
  setExplore: (changes: Partial<ExploreSettings>) => call<AppState>("PUT", "/api/settings", { explore: changes }),
  setMemory: (changes: Partial<Pick<MemorySettings, "reserve_gb" | "maximum_gb">>) =>
    call<AppState>("PUT", "/api/settings", { memory: changes }),
  // summaries of maps bigger than memory (summaries.py)
  summaries: () => call<{ making: SummaryJob[]; count: number; bytes: number }>("GET", "/api/summaries"),
  cancelSummary: (path: string) => call<{ ok: boolean }>("POST", "/api/summaries/cancel", { path }),

  // ---- Library: the index of the data files under the open folders (library.py)
  /** A page of the files the search finds; `paths`: only among these files (the Recent list). */
  libraryList: (query: LibraryQuery, offset: number, limit: number, paths?: string[]) => {
    const qs = new URLSearchParams({ q: query.q, sort: query.sort, order: query.order, offset: String(offset), limit: String(limit) });
    for (const p of paths ?? []) qs.append("paths", p);
    return call<LibraryPage>("GET", `/api/library/list?${qs.toString()}`);
  },
  /** The boxes on the left for a search: each box's counts leave out its own field. */
  libraryFacets: (q: string) => call<LibraryFacets>("GET", "/api/library/facets", undefined, { q }),
  librarySetLabels: (paths: string[], changes: LabelChanges) =>
    call<{ notes: string[] }>("POST", "/api/library/labels", { paths, ...changes }),
  /** Keep a label although no file has it yet, in an open folder (`root`; default the first). */
  libraryLabelCreate: (kind: LabelKind, label: string, root?: string) =>
    call<{ notes: string[] }>("POST", "/api/library/labels/create", { kind, label, root: root ?? null }),
  /** Rename a label, or move it into another group, on every file (`dry`: only count them). */
  libraryLabelRename: (kind: LabelKind, old: string, newLabel: string, dry = false) =>
    call<{ files: number; notes: string[] }>("POST", "/api/library/labels/rename", { kind, old, new: newLabel, dry }),
  /** Take a label and the ones under it off every file (`dry`: only count them). */
  libraryLabelRemove: (kind: LabelKind, label: string, dry = false) =>
    call<{ files: number; notes: string[] }>("POST", "/api/library/labels/remove", { kind, label, dry }),
  librarySame: (path: string) => call<SameId>("GET", "/api/library/same", undefined, { path }),
  libraryResolve: (path: string, action: "new_id" | "same" | "trash") =>
    call<{ notes: string[] }>("POST", "/api/library/resolve", { path, action }),
  libraryDuplicate: (path: string, labels = true) => call<{ path: string; notes: string[] }>("POST", "/api/library/duplicate", { path, labels }),
  /** of these files, those in a folder synced with other computers: what a change of them makes the sync tool send again */
  libraryResent: (paths: string[]) => call<{ files: number; bytes: number }>("POST", "/api/library/resent", { paths }),
  libraryGiveIds: (paths: string[]) => call<{ notes: string[] }>("POST", "/api/library/give-ids", { paths }),
  libraryMissing: () => call<{ missing: MissingLabels[] }>("GET", "/api/library/missing"),
  libraryMissingResolve: (entry: MissingLabels, path: string | null) =>
    call<{ notes: string[] }>("POST", "/api/library/missing", { entry, path }),
  libraryFile: (path: string) => call<FileInfo & { row: LibraryRow | null }>("GET", "/api/library/file", undefined, { path }),
  libraryStatus: () => call<LibraryStatus>("GET", "/api/library/status"),
  /** Check the open folders now (waits for a check that is running): what it found. */
  libraryCheck: () => call<LibraryCheck>("POST", "/api/library/check"),
  /** Discard the labels of every missing file (`dry`: only count). */
  libraryDiscardMissing: (dry: boolean) =>
    call<{ folders: { folder: string; count: number }[]; discarded: number; left: string[]; notes: string[] }>("POST", "/api/library/missing/discard-all", { dry }),
  /** Forget the Library's index and read the open folders again. */
  libraryRebuild: () => call<{ generation: number }>("POST", "/api/library/rebuild"),
  /** An open folder that can't be found is now at `newPlace`: the Library follows it. */
  moveRoot: (old: string, newPlace: string) => call<{ roots: string[]; moved: number }>("POST", "/api/roots/move", { old, new: newPlace }),
  /** Move files left behind by a stopped program to the Recycle Bin, each checked again first. */
  // ---- converters (plan 30e, 3b: plugin_files.py)
  convertPlan: (paths: string[]) => call<{ files: ConvertPlanFile[] }>("POST", "/api/convert/plan", { paths }),
  /** Convert as a job (Jobs: progress, Stop); answers when it ends. */
  convert: (paths: string[], converter: string, parameters: JsonObject, again: string[]) =>
    call<{ job: string; files: ConvertedFile[]; text: string }>("POST", "/api/convert", { paths, converter, parameters, again }),
  libraryTrashLeftBehind: (paths: string[]) =>
    call<{ trashed: string[]; skipped: { path: string; reason: string }[] }>("POST", "/api/library/left-behind/trash", { paths }),
  // ---- Library search (search.py): the text read by the rules, never re-implemented here
  /** The parts of a search text (chips, the left boxes) and its mistakes. */
  libraryParse: async (q: string, signal?: AbortSignal): Promise<SearchParse> =>
    (await send("GET", "/api/library/parse", undefined, { q }, signal)).json() as Promise<SearchParse>,
  /** Suggestions for the part of `q` at the cursor `at`. */
  librarySuggest: async (q: string, at: number, signal?: AbortSignal): Promise<SearchSuggestions> =>
    (await send("GET", "/api/library/suggest", undefined, { q, at: String(at) }, signal)).json() as Promise<SearchSuggestions>,
  /** Older stored filters as one search text (converted once). */
  libraryText: (filters: StoredLibraryFilters) => call<{ q: string }>("POST", "/api/library/text", filters),
  // ---- Library previews (previews.py)
  /** `now`: the selected file (drawn first); else a picture in view (drawn after it). */
  libraryPreview: async (path: string, now = true, signal?: AbortSignal): Promise<Preview> => {
    const r = await send("GET", "/api/library/preview", undefined, { path, now: String(now) }, signal);
    if (r.headers.get("content-type") === "image/webp") {
      const about = JSON.parse(r.headers.get("X-LBD-Preview") ?? "{}");
      return { picture: await r.blob(), ...about } as Preview;
    }
    return { picture: null, ...(await r.json()) } as Preview;
  },
  libraryPreviewWant: (paths: string[], now: boolean) => call<{ ok: boolean }>("POST", "/api/library/preview/want", { paths, now }),
  libraryPreviewChoose: (path: string, panels: PreviewPanel[], grid: [number, number], preset: string | null) =>
    call<{ chosen_at: number; warnings: string[] }>("POST", "/api/library/preview/choose", { path, panels, grid, preset }),
  /** Update preview: draw these files' automatic previews again; `chosen` lists the files that kept a
   *  picture chosen in Explore (send them again with `replaceChosen` once the user agreed). */
  libraryPreviewUpdate: (paths: string[], replaceChosen = false) =>
    call<{ updated: number; chosen: string[] }>("POST", "/api/library/preview/update", { paths, replace_chosen: replaceChosen }),
  libraryPreviewReset: (path: string) => call<{ forgotten: number }>("DELETE", "/api/library/preview/choose", undefined, { path }),
  libraryPreviewCache: () => call<{ count: number; bytes: number }>("GET", "/api/library/preview/cache"),
  libraryPreviewClear: () => call<{ freed: number }>("POST", "/api/library/preview/clear"),

  // ---- pages: this browser tab among the viewer's open pages (lbd_viewer/pages.py)
  registerPage: () => call<{ page: string; number: number }>("POST", "/api/pages"),
  pages: () => call<{ pages: PageEntry[] }>("GET", "/api/pages"),
  pageFocus: (page: string) => call<{ ok: boolean }>("POST", `/api/pages/${page}/focus`),
  /** The long poll: the first command not handled yet, or null after `wait` seconds. `after`: the
   *  id of the last command handled (confirms it; a command whose answer got lost comes again). */
  pageNext: async (page: string, after: number, wait = 25) => {
    const r = await call<PageCommand | Record<string, never>>("GET", `/api/pages/${page}/next`, undefined, {
      wait: String(wait),
      after: String(after),
    });
    return "kind" in r ? (r as PageCommand) : null;
  },
  /** One long poll for all the pages of this browser (pages.ts, F-1800): page id -> the id of the
   *  last command it handled. Answers each page's first command not handled yet, and the pages the
   *  viewer doesn't know (they register again). */
  pagesPoll: (pages: { [page: string]: number }, wait = 25, signal?: AbortSignal) =>
    send("POST", "/api/pages/poll", { pages, wait }, undefined, signal).then(
      (r) => r.json() as Promise<{ commands: { [page: string]: PageCommand }; gone: string[] }>,
    ),
  pageAck: (page: string, command: number) => call<AckResult>("POST", `/api/pages/${page}/ack/${command}`),
  /** Open a file in this page: `owner` is set if another page has it open (then don't open it). */
  acquire: (page: string, path: string) => call<{ path: string; owner?: number }>("POST", `/api/pages/${page}/acquire`, { path }),
  release: (page: string, path: string) => call<{ ok: boolean }>("POST", `/api/pages/${page}/release`, { path }),
  showElsewhere: (path: string) => call<{ page: number }>("POST", "/api/pages/show", { path }),
  startTransfer: (page: string, paths: string[], states: { [path: string]: TabState }, to: string | null) =>
    call<{ id: string; timeout: number }>("POST", "/api/transfers", { page, paths, states, to }),
  claimTransfer: (id: string, page: string) =>
    call<{ paths: string[]; states: { [path: string]: TabState }; from: number | null }>("POST", `/api/transfers/${id}/claim`, { page }),
  completeTransfer: (id: string, page: string) => call<{ paths: string[] }>("POST", `/api/transfers/${id}/complete`, { page }),
  cancelTransfer: (id: string, reason: string) => call<{ ok: boolean }>("POST", `/api/transfers/${id}/cancel`, { reason }),
  /** The page is closing: tell the viewer, even while the page unloads (keepalive). */
  pageBye: (page: string) => {
    fetch(`/api/pages/${page}/bye`, { method: "POST", keepalive: true, headers: { "X-LBD-Token": token } }).catch(() => undefined);
  },
  sdk: () => call<SdkInfo>("GET", "/api/sdk"),
  revealSdk: (lang: string) => call<{ folder: string }>("POST", "/api/sdk/reveal", undefined, { lang }),
  reveal: (path: string) => call<{ ok: boolean }>("POST", "/api/reveal", { path }),
  /** Rename a data, style or image file in its folder; the extension must stay. Returns the new path. */
  renameFile: (path: string, name: string) => call<{ path: string }>("POST", "/api/file/rename", { path, name }),
  /** Move a data, style or image file to the Recycle Bin / Trash (never deleted permanently). */
  trashFile: (path: string) => call<{ ok: boolean }>("POST", "/api/file/trash", { path }),
  /** Whether the file's folder is on a network drive (there may be no Recycle Bin there). */
  fileNetwork: (path: string) => call<{ network: boolean }>("GET", "/api/file/network", undefined, { path }),
  /** a file whose measurement stopped before finishing (name.lbd.writing) becomes an .lbd file */
  /** `copy`: made as "name (recovered).lbd" and the file being written left (another computer's) */
  recoverFile: (path: string) => call<{ path: string; copy: boolean }>("POST", "/api/file/recover", { path }),
  /** a rescue file (name.lbd.rescue) made an .lbd file again: name.lbd, or "name (rescued).lbd" beside an existing one;
   *  the rescue file goes to the Recycle Bin (`kept`: why it stayed) */
  recoverRescue: (path: string) =>
    call<{ path: string; beside: boolean; kept: string | null; warnings: string[] }>("POST", "/api/file/recover-rescue", { path }),
  /** a finished file HDF5 still marks as open for writing (its program stopped) repaired in its place (lbd.recover) */
  repairFile: (path: string) => call<{ path: string }>("POST", "/api/file/repair", { path }),
  live: (path: string, value?: string) => call<LiveStatus>("GET", "/api/live", undefined, value ? { path, value } : { path }),
  setMeasurements: (changes: Partial<MeasurementSettings>) => call<AppState>("PUT", "/api/settings", { measurements: changes }),
  /** Calibrations of screens: {key: physical px per mm}, or null to forget that screen (others stay);
   *  and/or what the file tabs show. */
  setDisplay: (changes: { screens?: Record<string, ScreenCalibration | null>; tab_names?: TabNames; files_view?: FilesView }) => call<AppState>("PUT", "/api/settings", { display: changes }),
  screen: () => call<ScreenSize | null>("GET", "/api/screen"),

  /** Export a figure with the system's "Save as" dialog (data file's folder, name filled in).
   *  `path` is null if the user cancelled. 501: no dialog on this system, use exportFigure. */
  saveFigure: (path: string, spec: PlotSpec | null, preset: string | null, style: JsonObject | null, format: string, whole = false) =>
    call<{ path: string | null; warnings: string[] }>("POST", "/api/export/save", { path, spec, preset, style, format, whole }, undefined, permitted(`figure:${path}`)),

  /** LBD's settings and presets in one file, for another computer. */
  settingsToFile: () => download("/api/settings/file", "GET", undefined, "LBD settings.lbd-settings.json"),
  /** Take such a file; with neither `settings` nor `presets`: only what would change. */
  settingsFromFile: (content: string, take: { settings?: boolean; presets?: boolean } = {}) => call<SettingsFromFile>("POST", "/api/settings/file", { content, ...take }),
  /** Export a figure and hand it to the browser as a download. */
  async exportFigure(path: string, spec: PlotSpec | null, preset: string | null, style: JsonObject | null, format: string, whole = false) {
    return download("/api/export", "POST", { path, spec, preset, style, format, whole }, `figure.${format}`, permitted(`figure:${path}`));
  },
};

async function errorText(r: Response): Promise<string> {
  try {
    const j = await r.json();
    return typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
  } catch {
    return `${r.status} ${r.statusText}`;
  }
}

/** Warnings the server sent with the last download (e.g. an export), shown by the caller. */
export let lastDownloadWarnings: string[] = [];

function parseWarnings(header: string | null): string[] {
  if (!header) return [];
  try {
    const v = JSON.parse(header);
    return Array.isArray(v) ? v.map(String) : [String(v)];
  } catch {
    return [header];
  }
}

/** Fetch a file from the API and hand it to the browser as a download. Returns the file name. */
/** The figure as PNG bytes (Figure's Copy picture), as Export makes it. */
export async function figurePng(path: string, spec: PlotSpec | null, preset: string | null, style: JsonObject | null, whole = false): Promise<Blob> {
  const r = await fetch("/api/export", {
    method: "POST",
    headers: { "X-LBD-Token": token, "Content-Type": "application/json" },
    body: JSON.stringify({ path, spec, preset, style, format: "png", whole }),
  });
  if (!r.ok) throw new ApiError(r.status, await errorText(r));
  return r.blob();
}

/** Get a file from the viewer and save it: in a browser, to its download folder; in LBD's own
 *  window, which has none, where the system's Save dialog says (plan 40). The name saved, or
 *  null when the dialog was cancelled. */
async function download(url: string, method: string, body: unknown, fallbackName: string, headers?: Record<string, string>): Promise<string | null> {
  const r = await fetch(url, {
    method,
    headers: { "X-LBD-Token": token, ...(body !== undefined ? { "Content-Type": "application/json" } : {}), ...headers },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) {
    // as send(): a 409 with `ask` is the memory question (Try anyway / Cancel)
    const j = await r.clone().json().catch(() => null);
    throw new ApiError(r.status, await errorText(r), j && j.ask ? j.ask : undefined);
  }
  lastDownloadWarnings = parseWarnings(r.headers.get("X-LBD-Warnings"));
  const blob = await r.blob();
  const cd = r.headers.get("Content-Disposition") ?? "";
  const name = /filename="([^"]+)"/.exec(cd)?.[1] ?? fallbackName;
  if (openedIn === "window") {
    const ending = (name.split(".").pop() ?? "").toLowerCase() as SaveFormat;
    const { path } = await api.pickSave(null, name, ending, "Save");
    if (path === null) return null;
    await api.saveFile(path, blob);
    return path;
  }
  const href = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = href;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(href), 10_000);
  return name;
}

// ---- new pages (plan 40) -------------------------------------------------------------------

let openedIn: OpenIn = "tab";

/** How this page was opened, from GET /api/state: new pages open the same way. */
export function setOpenedIn(way: OpenIn | undefined): void {
  openedIn = way ?? "tab";
}

export function pageOpenedIn(): OpenIn {
  return openedIn;
}

/** Open `url` (viewerUrl) as a new viewer page. In LBD's own window the viewer opens a new
 *  window (a page can't open one there); in a browser, or a Chrome or Edge window, the page
 *  opens it, at once, in the click, or the browser blocks it. Resolves false when it was blocked
 *  or refused. Pass `win` when a page was opened already (newBlankPage). */
export function openNewPage(url: string, win?: Window | null): Promise<boolean> {
  if (openedIn === "window") return api.showPages([url]).then((r) => r.shown, () => false);
  if (win) {
    win.location.href = url;
    return Promise.resolve(true);
  }
  return Promise.resolve(!!window.open(url, "_blank"));
}

/** In a browser, an empty new page opened right away in the click (its address comes later),
 *  else null; undefined when it was blocked. In LBD's own window none is needed: null. */
export function newBlankPage(): Window | null | undefined {
  if (openedIn === "window") return null;
  return window.open("about:blank", "_blank") ?? undefined;
}

export const BLOCKED_PAGE = "The browser blocked the new page. Allow pop-ups for the viewer.";

/** The viewer's address in a new page: opening a file (in Explore or Figure), or taking
 *  tabs moved from another page. */
export function viewerUrl(params: { open?: string; claim?: string; in?: Workspace } = {}): string {
  const q = new URLSearchParams({ token });
  if (params.open) q.set("open", params.open);
  if (params.in) q.set("in", params.in);
  if (params.claim) q.set("claim", params.claim);
  // a new browser page starts with this page's Library filters (its Files sidebar lists the same files)
  try {
    const filters = sessionStorage.getItem(LIBRARY_QUERY_KEY);
    if (filters) q.set("library", filters);
  } catch {
    /* storage unavailable: the new page starts without filters */
  }
  return `${window.location.origin}/?${q}`;
}

/** Where this browser tab keeps its Library filters (libraryQuery.ts). */
export const LIBRARY_QUERY_KEY = "lbd-library-query";

export function baseName(p: string): string {
  const parts = p.split(/[\\/]/);
  return parts[parts.length - 1] || p;
}

export function joinPath(dir: string, name: string): string {
  const sep = dir.includes("\\") && !dir.includes("/") ? "\\" : "/";
  return dir.endsWith("\\") || dir.endsWith("/") ? dir + name : dir + sep + name;
}

export function formatBytes(n: number | null | undefined): string {
  if (n == null) return "";
  if (n < 1024) return `${n} B`;
  const units = ["KB", "MB", "GB", "TB"];
  let v = n / 1024;
  let i = 0;
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024;
    i++;
  }
  return `${v.toFixed(v < 10 ? 1 : 0)} ${units[i]}`;
}

