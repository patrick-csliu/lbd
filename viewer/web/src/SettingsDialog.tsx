// Settings (⚙): a dialog with a list of sections on the left and that section's settings on the
// right. Only the right side scrolls; "Find a setting" searches every section; a dot marks a
// section with a setting not at its default, and "Reset this section…" puts it back.
// The server keeps the settings (config.py; SETTINGS_SECTIONS lists each section's settings).
// The side list is in groups, as Obsidian's (plan 35 §4): LBD's own sections under "LBD", then
// under "Plugins" one entry per plugin found (on or off, with settings or not), each opening that
// plugin's own page (PluginPage: its information, on/off, Check, Report, its settings and
// automations). Without plugins the Plugins group isn't shown.

import { PluginPage, PluginSettings } from "./plugins/PluginCard";
import { usePlugins } from "./plugins/plugins";
import type { Plugin } from "./plugins/plugins";
import { PluginIcon } from "./ActivityBar";
import { AskFirst, EDIT_TEXTS, useAskFirst } from "./askFirst";
import { useEffect, useMemo, useRef, useState } from "react";
import { api, AppState, baseName, DataFileEdits, OpenDataIn, OpenFilesIn, Theme } from "./api";
import { SettingsFileGroup } from "./SettingsFile";
import { OpenInSetting } from "./OpenInSetting";
import { changeKindRequest, FOLDER_KINDS } from "./FolderAdd";
import { ConfirmDialog, ConfirmRequest } from "./menu";
import { useFocusReturn } from "./overlay";
import { ExploreSettings } from "./ExploreSettings";
import { MemorySettings } from "./MemorySettings";
import { MeasurementSettings } from "./MeasurementSettings";
import { SidebarScopeSettings } from "./FilesSidebar";
import { DateZoneSetting } from "./DateZoneSetting";
import { DisplaySettings } from "./DisplaySettings";
import { isApproximate } from "./printScale";
import { PreviewSettings } from "./LibraryPage";
import { Segmented, Setting, SettingsGroup, Switch } from "./settingsUi";
import { useToast } from "./toast";
import { FilterBox } from "./ui/FilterBox";
import { CloseButton } from "./ui/buttons";
import { UpdateSettings } from "./Updates";
import { applyPluginTheme } from "./theme";

export type LbdSection = "about" | "plugins" | "general" | "display" | "library" | "sidebar" | "explore" | "memory" | "measurements";
/** One of LBD's sections, or a plugin's own page (`plugin:<id>`). */
export type SettingsSection = LbdSection | `plugin:${string}`;

/** A plugin's page in Settings (plan 35 §4). */
export function pluginSection(id: string): SettingsSection {
  return `plugin:${id}`;
}

/** `text` names a section (from the address, `#settings/<section>`, or this tab's last one). */
export function isSection(text: string | null | undefined): text is SettingsSection {
  return !!text && (SECTIONS.some((x) => x.id === text) || /^plugin:[a-z0-9-]+$/.test(text));
}

/** The icon of each of LBD's sections in the side list (as Obsidian's): a plain sign. */
const ICONS: Record<LbdSection, string> = {
  general: "⚙",
  display: "▭",
  library: "▤",
  sidebar: "◧",
  explore: "∿",
  memory: "▦",
  measurements: "◔",
  plugins: "⧉",
  about: "ⓘ",
};

// Settings opened from elsewhere (a plugin's links: ☰ → Tools, the crash question, its card): App listens
const OPEN_EVENT = "lbd-open-settings";
/** Open ⚙ Settings at `section` (it opens, or shows that section if it is open). */
export function openSettingsAt(section: SettingsSection) {
  window.dispatchEvent(new CustomEvent<SettingsSection>(OPEN_EVENT, { detail: section }));
}
export function onOpenSettingsAt(open: (section: SettingsSection) => void): () => void {
  const f = (e: Event) => open((e as CustomEvent<SettingsSection>).detail);
  window.addEventListener(OPEN_EVENT, f);
  return () => window.removeEventListener(OPEN_EVENT, f);
}

/** The sections, and for "Find a setting" every setting in them: its name and the words it is
 * found by (its help, and other words people use). */
export const SECTIONS: { id: LbdSection; title: string; settings: { id: string; name: string; words: string }[] }[] = [
  {
    id: "general",
    title: "General",
    settings: [
      { id: "theme", name: "Theme", words: "dark light system colours colors appearance mode" },
      { id: "open_in", name: "Open LBD Viewer in", words: "own window app application browser tab chrome edge safari firefox webview start" },
      { id: "open_files_in", name: "Files opened from Explorer / Finder open in", words: "double-click browser tab viewer window page" },
      { id: "open_data_in", name: "Data files go to", words: "explore figure double-click open" },
      { id: "general.settings_file", name: "Settings and presets", words: "export import copy move backup save file take other computer transfer" },
    ],
  },
  {
    id: "display",
    title: "Display",
    settings: [
      { id: "display.calibration", name: "Print size on this screen", words: "100% real size calibrate calibration approximate ruler card mm zoom scale dpi screen monitor" },
      { id: "display.tab_names", name: "Tab names", words: "tab tabs name names title file name explore figure open files" },
      { id: "display.files_view", name: "Files view", words: "files sidebar side bar view beside over float push pin drawer left" },
    ],
  },
  {
    id: "library",
    title: "Library",
    settings: [
      { id: "folder_kinds", name: "Where each folder is kept", words: "folder kind type synced cloud online only synology onedrive dropbox download computer" },
      { id: "library.read_headers", name: "Read each file's details", words: "headers title date sweep values metadata cloud online onedrive dropbox download search" },
      { id: "library.previews", name: "Draw previews of", words: "pictures thumbnails images every file nearby" },
      { id: "library.cache", name: "Picture cache", words: "previews disk empty clear space" },
      { id: "library.date_zone", name: "Show dates in", words: "time zone utc offset convert date column" },
      { id: "library.data_file_edits", name: "Edit data files", words: "write labels id saved view in place copy swap power cut safe disk room" },
      { id: "library.rebuild", name: "Rebuild the Library", words: "reset index database start again forget read again wrong broken" },
    ],
  },
  {
    id: "sidebar",
    title: "Files sidebar",
    settings: [{ id: "library.sidebar_scopes", name: "What the Files sidebar can list", words: "folders starred recent library selection explore figure" }],
  },
  {
    id: "explore",
    title: "Explore",
    // every row of ExploreSettings.tsx (F-1706; test_styles_check2_e2e checks each shown setting is here)
    settings: [
      { id: "explore.new_panels", name: "Panels for a new file", words: "panels first value open all layout" },
      { id: "explore.when_data_changes", name: "When the data changes", words: "follow keep view zoom reset scale range autoscale" },
      { id: "explore.looks.curve.grid", name: "Grid on Curves", words: "new plots start with grid lines look" },
      { id: "explore.looks.curve.points", name: "Show points on Curves", words: "new plots start with dots markers look" },
      { id: "explore.looks.scatter.grid", name: "Grid on Scatter", words: "new plots start with grid lines look" },
      { id: "explore.point_size", name: "Size of points", words: "show points dots markers small large pixels" },
      ...(
        [
          ["panels", "Panels and layout", "order side by side stacked"],
          ["plot", "Plot type, values and axes", "plot type kind"],
          ["traces", "Traces", "map"],
          ["colours", "Colours and scales", "colors colour map log linear"],
          ["limits", "Colour limits", "colors range"],
          ["sliders", "Slider positions", "sliders"],
          ["operations", "Operations and equations", "operations"],
          ["zoom", "Zoom", "limits 3d angle"],
          ["sync", "Sync", "follow panels"],
          ["cursor_options", "Cursor options", "cuts cursor type move together"],
        ] as const
      ).map(([key, name, words]) => ({ id: `explore.keep.${key}`, name, words: `kept keep when a file is opened again remember ${words}` })),
      { id: "explore.line_traces", name: "Every trace at a cursor line, at most", words: "cursor vertical horizontal crossings markers traces limit" },
    ],
  },
  {
    id: "memory",
    title: "Memory",
    settings: [
      { id: "memory.reserve_gb", name: "Leave free", words: "ram memory gb reserve limit" },
      { id: "memory.maximum_gb", name: "Use at most", words: "ram memory gb maximum limit" },
    ],
  },
  {
    id: "measurements",
    title: "Measurements",
    settings: [
      { id: "measurements.progress", name: "Show the progress", words: "status line measuring live" },
      { id: "measurements.time", name: "Time left", words: "progress estimate" },
      { id: "measurements.percent", name: "Percentage", words: "progress" },
      { id: "measurements.points", name: "Points measured", words: "progress" },
      { id: "measurements.axes", name: "Slow axes", words: "progress power" },
      { id: "measurements.notify", name: "Notify me when a measurement ends", words: "notification finished stopped background browser" },
    ],
  },
  {
    id: "plugins",
    title: "Plugins",
    settings: [
      { id: "plugins.list", name: "Plugins", words: "plugin plugins add remove turn on off extension extensions tools" },
    ],
  },
  {
    id: "about",
    title: "About",
    settings: [
      { id: "about.version", name: "LBD Viewer", words: "version release number" },
      { id: "about.updates", name: "New version", words: "update upgrade check release install newer" },
      { id: "about.check_updates", name: "Check for new versions online", words: "update upgrade internet github automatic start" },
      { id: "about.format", name: "File format", words: "version lbd format" },
    ],
  },
];
/** Each setting's name, by its id. */
const SETTING_NAMES = Object.fromEntries(SECTIONS.flatMap((x) => x.settings.map((y) => [y.id, y.name])));

const LAST_KEY = "lbd-settings-section";

/** The section to open first: the one shown last in this browser tab, or General. */
export function lastSection(): SettingsSection {
  try {
    const s = sessionStorage.getItem(LAST_KEY);
    if (isSection(s)) return s;
  } catch {
    /* storage unavailable */
  }
  return "general";
}

function valueAt(state: AppState, key: string): unknown {
  return key.split(".").reduce<unknown>((o, k) => (o && typeof o === "object" ? (o as Record<string, unknown>)[k] : undefined), state);
}

/** A setting's value as the section's "changed" dot sees it: the screens' automatic approximate
 * values (28.19) are kept by the viewer itself, not chosen, so only real calibrations count. */
function chosenValue(state: AppState, key: string): unknown {
  const value = valueAt(state, key);
  if (key !== "display.screens" || !value || typeof value !== "object") return value;
  return Object.fromEntries(Object.entries(value).filter(([, c]) => !isApproximate(c)));
}

/** Sections with a setting not at its default (from the viewer's `defaults`). */
function changedSections(state: AppState): Set<string> {
  const out = new Set<string>();
  for (const [section, keys] of Object.entries(state.defaults ?? {}))
    if (Object.entries(keys).some(([k, d]) => JSON.stringify(chosenValue(state, k)) !== JSON.stringify(d))) out.add(section);
  return out;
}

/** The settings a reset may switch that change a lot (18.7), and how the reset's question names the
 * value it goes back to. */
const BIG_SETTINGS: [string, (to: unknown) => string][] = [
  ["library.read_headers", (to) => (to ? "Read each file's details: on (every file is read; in cloud storage, downloaded)" : "Read each file's details: off")],
  ["library.previews", (to) => (to === "all" ? "Previews of every file, drawn in the background" : `Previews: ${String(to)}`)],
  ["library.data_file_edits", (to) => `Edit data files: ${EDIT_TEXTS[to as DataFileEdits]?.name.toLowerCase() ?? String(to)}`],
  // every screen's, other monitors' too, each measured with a card (plan 23, F-709)
  ["display.screens", () => "The calibration of every screen is forgotten (other monitors' too): 100% is approximate until each is calibrated again"],
];

export function SettingsDialog({
  state,
  section,
  onSection,
  onClose,
  onSettings,
  setTheme,
  setOpenFilesIn,
  setOpenDataIn,
  setReadHeaders,
}: {
  state: AppState;
  section: SettingsSection;
  onSection: (s: SettingsSection) => void;
  onClose: () => void;
  onSettings: (s: AppState) => void;
  setTheme: (t: Theme) => void;
  setOpenFilesIn: (w: OpenFilesIn) => void;
  setOpenDataIn: (w: OpenDataIn) => void;
  setReadHeaders: (on: boolean) => void;
}) {
  const toast = useToast();
  const ref = useRef<HTMLDialogElement>(null);
  useFocusReturn(ref);
  const body = useRef<HTMLDivElement>(null);
  const [find, setFind] = useState("");
  const [confirm, setConfirm] = useState<ConfirmRequest | null>(null);
  const [flash, setFlash] = useState<string | null>(null);
  useEffect(() => {
    const d = ref.current;
    if (d && !d.open) d.showModal();
  }, []);
  useEffect(() => {
    try {
      sessionStorage.setItem(LAST_KEY, section);
    } catch {
      /* not remembered */
    }
    body.current?.scrollTo?.({ top: 0 });
  }, [section]);
  // a found setting: shown in its section and lit up for a moment
  useEffect(() => {
    if (!flash) return;
    // a plugin's setting is a field of its form, which comes once its values are read: looked for a moment
    const selector = flash.startsWith("field:") ? `[data-field="${CSS.escape(flash.slice(6))}"]` : `[data-setting="${CSS.escape(flash)}"]`;
    let el: HTMLElement | null = null;
    let tries = 0;
    let t = 0;
    const look = () => {
      el = body.current?.querySelector<HTMLElement>(selector) ?? null;
      if (!el && ++tries < 20) {
        t = window.setTimeout(look, 100);
        return;
      }
      el?.scrollIntoView({ block: "center" });
      el?.classList.add("found");
      t = window.setTimeout(() => {
        el?.classList.remove("found");
        setFlash(null);
      }, 1600);
    };
    look();
    return () => window.clearTimeout(t);
  }, [flash, section]);

  const changed = changedSections(state);
  const store = usePlugins();
  // the Plugins group: every plugin found, on or off (none with --no-plugins: the group isn't shown)
  const plugins = store.enabled ? store.all : [];
  const shownPlugin = section.startsWith("plugin:") ? plugins.find((p) => pluginSection(p.id) === section) : undefined;
  const needle = find.trim().toLowerCase();
  const found = useMemo(
    () =>
      needle
        ? [
            ...SECTIONS.flatMap((s) => s.settings.filter((x) => `${x.name} ${x.words} ${s.title}`.toLowerCase().includes(needle)).map((x) => ({ section: s.id as SettingsSection, where: s.title, setting: x }))),
            ...plugins.flatMap((p) => pluginFindings(p).filter((x) => `${x.name} ${x.words}`.toLowerCase().includes(needle)).map((x) => ({ section: pluginSection(p.id), where: p.name, setting: x }))),
          ]
        : [],
    [needle, plugins],
  );
  const title = section.startsWith("plugin:") ? (shownPlugin?.name ?? section.slice("plugin:".length)) : SECTIONS.find((s) => s.id === section)!.title;
  const tab = (id: SettingsSection, text: string, icon: React.ReactNode) => (
    <button key={id} role="tab" aria-selected={id === section} className={id === section ? "on" : ""} onClick={() => onSection(id)}>
      <span className="settings-entry">
        <span className="settings-icon" aria-hidden="true">
          {icon}
        </span>
        {text}
      </span>
      {changed.has(id) && (
        <span className="changed-dot" title="Changed from the default" aria-label="(changed)">
          ●
        </span>
      )}
    </button>
  );

  // a reset that would switch a setting that asks first says so (18.7)
  const reset = () => {
    const big = BIG_SETTINGS.filter(([key]) => (state.defaults?.[section] ?? {})[key] !== undefined && JSON.stringify(chosenValue(state, key)) !== JSON.stringify(state.defaults?.[section]?.[key]));
    setConfirm({
      title: `Reset the ${title} settings?`,
      text: "They go back to how LBD starts. Your folders, presets and the Library's columns aren't changed.",
      body: big.length ? (
        <div>
          <p className="small">These change a lot:</p>
          <ul className="small">
            {big.map(([key, what]) => (
              <li key={key}>{what(state.defaults![section][key])}</li>
            ))}
          </ul>
        </div>
      ) : undefined,
      action: "Reset",
      onConfirm: async () => {
        onSettings(await api.resetSettings(section));
        toast(`The ${title} settings are back to their defaults.`);
      },
    });
  };
  // Read each file's details, turned on: every file in the open folders is read (18.7)
  const askReadHeaders = (on: boolean) => {
    if (!on) return setReadHeaders(false);
    api
      .libraryFacets("")
      .then((f) => f.total)
      .catch(() => null)
      .then((total) =>
        setConfirm({
          title: "Read each file's details?",
          text:
            `LBD reads the details of ${total === null ? "every file" : `each of the ${total.toLocaleString()} files`} in your open folders, ` +
            "to list and search them. A file a cloud service keeps only online is downloaded whole to be read.",
          action: "Read them",
          onConfirm: () => setReadHeaders(true),
        }),
      );
  };

  return (
    <dialog
      ref={ref}
      className="settings-dialog"
      aria-label="Settings"
      onCancel={(e) => {
        e.preventDefault();
        if (!confirm) onClose();
      }}
      onMouseDown={(e) => {
        if (e.target === ref.current) onClose(); // a click on the backdrop
      }}
    >
      <div className="settings-dialog-head">
        <h2>Settings</h2>
        <CloseButton what="the settings" onClick={onClose} />
      </div>
      <div className="settings-dialog-body">
        <nav className="settings-nav" aria-label="Settings sections">
          <FilterBox className="settings-find" value={find} onChange={setFind} placeholder="Find a setting…" label="Find a setting" />
          {needle ? (
            <ul className="settings-found" aria-label="Settings found">
              {found.length === 0 && <li className="muted small">Nothing found</li>}
              {found.map(({ section: s, where, setting }) => (
                <li key={`${s} ${setting.id}`} data-found={setting.id}>
                  <button
                    className="link"
                    onClick={() => {
                      onSection(s);
                      setFlash(setting.id);
                      setFind("");
                    }}
                  >
                    {setting.name} <span className="muted small">· {where}</span>
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <div className="settings-sections">
              <div className="settings-list-title" aria-hidden="true">
                LBD
              </div>
              <div role="tablist" aria-orientation="vertical" aria-label="LBD">
                {SECTIONS.map((s) => tab(s.id, s.title, ICONS[s.id]))}
              </div>
              {plugins.length > 0 && (
                <>
                  <div className="settings-list-title" aria-hidden="true">
                    Plugins
                  </div>
                  <div role="tablist" aria-orientation="vertical" aria-label="Plugins">
                    {plugins.map((p) => tab(pluginSection(p.id), p.name, <PluginIcon plugin={p} iconOf={p.info.manifest?.icon ? { kind: "", name: "" } : null} title={p.name} />))}
                  </div>
                </>
              )}
            </div>
          )}
          {section !== "about" && section !== "plugins" && !section.startsWith("plugin:") && (
          <button className="link small settings-reset" onClick={reset} disabled={!changed.has(section)} title={changed.has(section) ? undefined : "Every setting here is at its default"}>
            Reset this section…
          </button>
          )}
        </nav>
        <AskFirst.Provider value={setConfirm}>
        <div className="settings-main" ref={body} role="tabpanel" aria-label={title}>
          <h3>{title}</h3>
          {section === "general" && (
            <>
              <Setting id="theme" name="Theme" help={`System: follows the light or dark mode of ${state.platform === "win32" ? "Windows" : state.platform === "darwin" ? "macOS" : "your system"}.`}>
                <Segmented<Theme> name="theme" label="Theme" value={state.theme} onChange={setTheme} options={[["system", "System"], ["light", "Light"], ["dark", "Dark"]]} />
              </Setting>
              <PluginThemeSetting state={state} onSettings={onSettings} />
              <OpenInSetting />
              <SettingsGroup title="Files opened from Explorer / Finder">
                <Setting id="open_files_in" name="Open in" help="When you double-click a .lbd file outside LBD.">
                  <Segmented<OpenFilesIn> name="open-files-in" label="Files opened from Explorer / Finder open in" value={state.open_files_in} onChange={setOpenFilesIn} options={[["viewer", "This viewer (a tab)"], ["browser-tab", "A new page"]]} />
                </Setting>
                <Setting id="open_data_in" name="Data files go to" help="Explore to look at the data, Figure to make a figure.">
                  <Segmented<OpenDataIn> name="open-data-in" label="Data files opened from Explorer / Finder go to" value={state.open_data_in} onChange={setOpenDataIn} options={[["explore", "Explore"], ["figure", "Figure"]]} />
                </Setting>
              </SettingsGroup>
              <SettingsFileGroup names={SETTING_NAMES} onSettings={onSettings} onAsk={setConfirm} />
            </>
          )}
          {section === "library" && (
            <>
              <SettingsGroup title="Folders">
                <FolderKindsSetting state={state} onSettings={onSettings} onAsk={setConfirm} />
              </SettingsGroup>
              <SettingsGroup title="Reading files">
                <Setting
                  id="library.read_headers"
                  name="Read each file's details"
                  help="Title, date, sweep size, values and metadata, to list and search them. Off: names, sizes and file dates only, in every folder. A folder kept online only isn't read by itself anyway: say so above."
                >
                  <Switch label="Read each data file's details" checked={state.library.read_headers} onChange={askReadHeaders} waits />
                </Setting>
              </SettingsGroup>
              <SettingsGroup title="Previews">
                <PreviewSettings settings={state.library} onSettings={onSettings} />
              </SettingsGroup>
              <SettingsGroup title="Dates">
                <DateZoneSetting zone={state.library.date_zone} onSettings={onSettings} />
              </SettingsGroup>
              <SettingsGroup title="Writing into data files">
                <DataFileEditsSetting value={state.library.data_file_edits} onSettings={onSettings} />
              </SettingsGroup>
              <SettingsGroup title="When something went wrong">
                <RebuildSetting onAsk={setConfirm} />
              </SettingsGroup>
            </>
          )}
          {section === "display" && <DisplaySettings tabNames={state.display?.tab_names ?? "title"} filesView={state.display?.files_view ?? "beside"} onSettings={onSettings} />}
          {section === "sidebar" && <SidebarScopeSettings state={state} onSettings={onSettings} />}
          {section === "explore" && <ExploreSettings settings={state.explore} onSettings={onSettings} />}
          {section === "memory" && <MemorySettings settings={state.memory} onSettings={onSettings} />}
          {section === "measurements" && <MeasurementSettings settings={state.measurements} onSettings={onSettings} />}
          {section === "plugins" && <PluginSettings version={state.version_shown ?? state.version} platform={state.platform} />}
          {section.startsWith("plugin:") &&
            (shownPlugin ? (
              <PluginPage key={shownPlugin.id} plugin={shownPlugin} version={state.version_shown ?? state.version} platform={state.platform} />
            ) : (
              <p className="muted small">{store.revision < 0 ? "Reading the plugins…" : `There is no plugin ${title} in LBD now (it was removed, or LBD runs without plugins). Its settings are kept until it is removed with them.`}</p>
            ))}
          {section === "about" && (
            <SettingsGroup title="Versions">
              <Setting id="about.version" name="LBD Viewer">
                <span>{state.version_shown ?? state.version}</span>
              </Setting>
              <Setting id="about.format" name="File format">
                <span>{state.lbd_version}</span>
              </Setting>
              <UpdateSettings checkUpdates={state.check_updates} onSettings={onSettings} />
            </SettingsGroup>
          )}
        </div>
        </AskFirst.Provider>
      </div>
      {confirm && <ConfirmDialog request={confirm} onClose={() => setConfirm(null)} />}
    </dialog>
  );
}

/** What "Find a setting" finds of a plugin (plan 35 §4): the plugin itself, by its name and
 * description, and each of its settings, by its title and description; each opens its page. */
function pluginFindings(p: Plugin): { id: string; name: string; words: string }[] {
  const text = (v: unknown) => (typeof v === "string" ? v : "");
  return [
    { id: `plugin:${p.id}`, name: p.name, words: `${p.id} plugin ${text(p.info.metadata.summary)}` },
    ...Object.entries(p.settings).map(([key, schema]) => ({
      id: `field:${key}`,
      name: text(schema.title) || key,
      words: `${key} ${text(schema.description)} ${p.name}`,
    })),
  ];
}

/** Rebuild the Library (plan 29 item 4 row 13): "something unexpected happened, I need to reset".
 * The question says what it loses; label files, data files, Explore's views, previews and these
 * settings are not touched. Also asked from ☰ → File → Rebuild the Library… (plan 30d, 2b). */
export function rebuildQuestion(toast: ReturnType<typeof useToast>): ConfirmRequest {
  return {
    title: "Rebuild the Library?",
    action: "Rebuild",
    danger: true,
    body: (
      <div className="remove-summary">
        <p>LBD forgets its list of your files and reads every folder again. Your files, their labels (in the label files and in the data files), Explore's views, previews and settings are not touched.</p>
        <p>What is lost:</p>
        <ul>
          <li>Missing files whose folder has no data file left: their labels stay in the folder's label file, but aren't listed any more.</li>
          <li>Files without an id that were renamed or moved and not seen yet: their labels are no longer followed to them.</li>
          <li>The files of a folder that can't be reached now: they leave the list until it is back.</li>
          <li>The time to read every file again (minutes for many files; the list fills meanwhile).</li>
        </ul>
      </div>
    ),
    onConfirm: async () => {
      try {
        await api.libraryRebuild();
        toast("The Library is being read again");
      } catch (e) {
        toast((e as Error).message, "error");
      }
    },
  };
}

function RebuildSetting({ onAsk }: { onAsk: (r: ConfirmRequest) => void }) {
  const toast = useToast();
  return (
    <Setting id="library.rebuild" name="Rebuild the Library" help="Forget the Library's list and read the folders again, when the list looks wrong and Check folders now doesn't put it right.">
      <button className="danger" onClick={() => onAsk(rebuildQuestion(toast))}>
        Rebuild the Library…
      </button>
    </Setting>
  );
}

/** How LBD changes a finished data file: its id, a saved view, its labels (plan 16.19). */
function DataFileEditsSetting({ value, onSettings }: { value: DataFileEdits; onSettings: (s: AppState) => void }) {
  const toast = useToast();
  const askFirst = useAskFirst();
  // it changes how every data file is written from now on: asked first (18.7)
  const choose = (data_file_edits: DataFileEdits) => {
    if (data_file_edits === value) return;
    const { name, text } = EDIT_TEXTS[data_file_edits];
    askFirst({
      title: `Edit data files: ${name.toLowerCase()}?`,
      text: `From now on, labels, saved views and ids are written so. ${text}`,
      action: `Use ${name.toLowerCase()}`,
      onConfirm: async () => {
        try {
          onSettings(await api.setLibrary({ data_file_edits }));
        } catch (e) {
          toast((e as Error).message, "error");
        }
      },
    });
  };
  return (
    <Setting
      id="library.data_file_edits"
      name="Edit data files"
      help="How LBD changes a finished data file: its id, a saved view, its labels. In place takes about 10 ms at any size; if LBD is stopped meanwhile, Repair puts the file right, but a power cut at that moment can still damage it. Copy and swap writes a complete copy and puts it in the file's place, so a power cut leaves the old file or the new one, both whole; it needs room on the disk for the copy and takes about 1 s per GB."
    >
      <Segmented<DataFileEdits> name="data-file-edits" label="Edit data files" value={value} onChange={choose} options={[["in_place", "In place"], ["copy_and_swap", "Copy and swap"]]} />
    </Setting>
  );
}

/** A plugin's colours over the Theme (plan 30, 3c): shown when a plugin that is on has a theme, or
 * one was chosen. "LBD's own" keeps LBD's colours. A chosen theme that can't be used says why. */
function PluginThemeSetting({ state, onSettings }: { state: AppState; onSettings: (s: AppState) => void }) {
  const toast = useToast();
  const p = state.plugin_theme;
  if (!p || (p.themes.length === 0 && !p.chosen)) return null;
  const choose = async (id: string) => {
    try {
      const s = await api.setPluginTheme(id);
      applyPluginTheme(s.plugin_theme?.theme ?? null);
      onSettings(s);
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };
  const listed = p.themes.some((t) => t.id === p.chosen);
  return (
    <Setting id="plugin_theme" name="Colours" sub help={p.note ?? "A plugin's colours over the theme: its light colours in Light, its dark ones (if it has some) in Dark. Figures keep their own colours."}>
      <select aria-label="Colours" value={p.chosen ?? ""} onChange={(e) => void choose(e.target.value)}>
        <option value="">LBD's own</option>
        {p.chosen && !listed && <option value={p.chosen}>{`${p.chosen} (not available)`}</option>}
        {p.themes.map((t) => (
          <option key={t.id} value={t.id}>{`${t.title} (${t.plugin})`}</option>
        ))}
      </select>
    </Setting>
  );
}

/** Where each open folder is kept, with the question to change it (FolderAdd.tsx). */
function FolderKindsSetting({ state, onSettings, onAsk }: { state: AppState; onSettings: (s: AppState) => void; onAsk: (r: ConfirmRequest) => void }) {
  return (
    <Setting id="folder_kinds" name="Where each folder is kept" help="LBD opens no file by itself in a folder kept online only, and says how much is sent again before it changes many files in a synced one.">
      {state.roots.length === 0 ? (
        <span className="muted small">No folders yet: add one in the Library.</span>
      ) : (
        <ul className="folder-kinds">
          {state.roots.map((r) => (
            <li key={r}>
              <span title={r}>{baseName(r) || r}</span>
              <button
                className="link"
                title={`${r}: click to change where it is kept`}
                onClick={() =>
                  onAsk(
                    changeKindRequest(r, state.folder_kinds[r] ?? null, async (k) => {
                      const { folder_kinds } = await api.setFolderKind(r, k);
                      onSettings({ ...state, folder_kinds });
                    }),
                  )
                }
              >
                {state.folder_kinds[r] ? FOLDER_KINDS[state.folder_kinds[r]].name : "not set"}
              </button>
            </li>
          ))}
        </ul>
      )}
    </Setting>
  );
}
