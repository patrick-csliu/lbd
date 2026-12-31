import { FirstStart, firstStartNeeded } from "./FirstStart";
import { setDateZone } from "./libraryColumns";
import { setAutoUnits } from "./units";
import { onOpenCalibration, setCalibrations, takeFirstSight, usePrintScale } from "./printScale";
import { ClipboardEvent, CSSProperties, DragEvent, FormEvent, KeyboardEvent, MouseEvent, SyntheticEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { DEFAULT_MEASUREMENTS, MeasurementsContext, notifyInBackground, useLiveState } from "./MeasuringStatus";
import { onFinished } from "./watch";
import { OpenInFigureDialog } from "./OpenInFigure";
import type { Handover } from "./OpenInFigure";
import { api, ApiError, AppState, onRequestsWaiting, onViewerUnreachable, baseName, fileKind, figureShows, isLive, LibraryQuery, OpenDataIn, SidebarScope, OpenFilesIn, PageCommand, PageEntry, PlotSpec, TabState, Theme, viewerUrl, Workspace, openNewPage, newBlankPage, BLOCKED_PAGE } from "./api";
import FilesSidebar from "./FilesSidebar";
import { isSection, lastSection, onOpenSettingsAt, SettingsDialog, SettingsSection } from "./SettingsDialog";
import { UpdateReminder } from "./Updates";
import { DRAWER_MEDIA, useMedia } from "./useMedia";
import { useFocusReturn, useFocusTrap } from "./overlay";
import { useResizable, widestContent } from "./resizable";
import { useActiveInView, useWheelSideways } from "./useWheelSideways";
import { SidebarToggle } from "./SidebarToggle";
import { Icon } from "./icons";
import { loadLibraryQuery, saveLibraryQuery } from "./libraryQuery";
import FileView from "./FileView";
import LibraryPage from "./LibraryPage";
import ExploreTab, { setFirstViewKeys, setFollowDefault, setKeepParts, setNewPanels, setPointSize } from "./ExploreTab";
import ImageView from "./ImageView";
import StyleFileView from "./StyleFileView";
import StylesPage from "./StylesPage";
import { STYLE_FILES_EVENT } from "./StyleUsers";
import SdkPage from "./SdkPage";
import { ToastProvider, useToast } from "./toast";
import { ConfirmDialog, ConfirmRequest, ContextMenu, MenuAt, menuAt, MenuEntry } from "./menu";
import { attention, PageInfo, usePage } from "./pages";
import { labelsChanged } from "./labelEvents";
import { jobsChanged } from "./JobsButton";
import { statusCountsChanged } from "./plugins/statusCounts";
import { filePages, notInFigure, notInFigureMessage, openInPageEntries, pageLists, pluginPages, pluginsChanged, pluginsNow, readerTakes, readPlugins, SHOW_IN_LIBRARY, usePlugins } from "./plugins/plugins";
import type { PluginPage } from "./plugins/plugins";
import { docsUrl } from "./help";
import { applyPluginTheme, applyTheme } from "./theme";
import { fileEntries, renameRequest } from "./fileActions";
import { tabTexts } from "./fileName";
import { useFileTitles } from "./fileTitles";
import { AppMenu } from "./plugins/AppMenu";
import { KeyboardShortcutsHost, pluginKeysChanged, usePluginKeys } from "./KeyboardShortcuts";
import { PartShown, PluginViewBody, useViews } from "./plugins/PluginParts";
import { PluginScreen, PluginWindows } from "./plugins/PluginScreen";
import type { PluginView } from "./plugins/PluginParts";
import { ActivityBar, PinButton, SideBackdrop, SideView, useViewPlaces } from "./ActivityBar";
import type { BarItem, Place } from "./ActivityBar";
import { crashAnswered, crashAsked, CrashQuestions } from "./plugins/CrashQuestion";
import type { CrashAsk } from "./plugins/CrashQuestion";
import { StatusBar } from "./StatusBar";
import { useFoldLevel } from "./ui/FitLine";
import { FileTabStrip, tabMenuItems, useTabSelection } from "./FileTabs";
import type { Lock, Tab } from "./FileTabs";
import "./plugins/plugins.css";

// The three workspaces (find files, explore data, make figures), two pages of settings, and the
// plugins' own pages (plan 30d, 2c: `plugin:<plugin id>/<page name>`, plugins.ts pluginPages).
type PluginKey = `plugin:${string}`;
type Page = Workspace | "styles" | "sdk" | PluginKey;
const isPluginKey = (p: string): p is PluginKey => p.startsWith("plugin:");
/** The settings pages, on the right of the top bar (in its ⋯ menu when the window is narrow). */
const SETTINGS_PAGES: [Page, string][] = [
  ["styles", "Styles"],
  ["sdk", "Language modules"],
];

// Width of the Files sidebar: dragged by the user, remembered in this browser.
const SIDEBAR_KEY = "lbd-sidebar-width";
const SIDEBAR_DEFAULT = 300;
const SIDEBAR_MIN = 180;
// Whether this browser tab shows the Files sidebar (per tab: hide it in one of two windows).
const FOLDERS_SHOWN_KEY = "lbd-folders-shown";
// The workspace this browser tab shows, so reloading the page stays there (per tab).
const WORKSPACE_KEY = "lbd-workspace";

/** The page this browser tab starts on (16.14): after a reload, the one it showed; opened for a
 * file (`?open=`, `?claim=`), the workspace that file goes to, so the Library never flashes
 * first; otherwise the Library. */
function loadPage(): Page {
  try {
    const p = sessionStorage.getItem(WORKSPACE_KEY);
    if (p === "library" || p === "explore" || p === "figure" || p === "styles" || p === "sdk" || (p && isPluginKey(p))) return p;
  } catch {
    /* storage unavailable: from the address */
  }
  const url = new URL(window.location.href);
  const open = url.searchParams.get("open"), where = url.searchParams.get("in");
  if (where === "explore" || where === "figure") return where;
  if (url.searchParams.get("claim")) return "explore";
  if (open) return fileKind(open) !== "lbd" && figureShows(open) ? "figure" : "explore";   // the setting may still say Figure
  return "library";
}

// The Files sidebar's list, and the data files opened lately (per browser tab).
const SCOPE_KEY = "lbd-sidebar-scope";
// a plugin page's own list, once chosen there (plan 35 §11); until then its `files_list`
const PAGE_SCOPES_KEY = "lbd-sidebar-scope-pages";
const RECENT_KEY = "lbd-recent";
const RECENT_MAX = 30;

function loadSession(key: string, fallback: string): string {
  try {
    return sessionStorage.getItem(key) ?? fallback;
  } catch {
    return fallback;
  }
}

function saveSession(key: string, value: string) {
  try {
    sessionStorage.setItem(key, value);
  } catch {
    /* storage unavailable: just not kept over a reload */
  }
}

function parseList(text: string): string[] {
  try {
    const v = JSON.parse(text);
    return Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : [];
  } catch {
    return [];
  }
}

function loadFoldersShown(): boolean {
  try {
    return sessionStorage.getItem(FOLDERS_SHOWN_KEY) !== "no";
  } catch {
    return true;
  }
}

let tabIds = 0;
const newTab = (path: string, pinned: boolean): Tab => ({ path, pinned, id: ++tabIds });

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;

/** Run a request; if it didn't reach the viewer (a network error, not a refusal), try once more. */
async function retryOnce<T>(request: () => Promise<T>): Promise<T> {
  try {
    return await request();
  } catch (e) {
    if (e instanceof ApiError) throw e;
    return request();
  }
}

/** Where the tab menu is open, for which tab (null: the bar's menu, for all tabs), and the other
 *  pages it listed when it opened. */
interface TabMenu {
  x: number;
  y: number;
  path: string | null;
  pages: PageEntry[];
}

/** A promise with its resolve function: "wait until this page is registered". */
function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((r) => (resolve = r));
  return { promise, resolve };
}

export default function App() {
  return (
    <ToastProvider>
      <Shell />
    </ToastProvider>
  );
}

function Shell() {
  const toast = useToast();
  const [state, setState] = useState<AppState | null>(null);
  if (state) setDateZone(state.library.date_zone); // before the lists draw their dates
  if (state) setAutoUnits(state.auto_units); // the plots' units that take a prefix, before numbers are written
  if (state) setNewPanels(state.explore.new_panels); // panels a new file opens with (16.45)
  if (state) setFirstViewKeys(state.explore_first_view); // what Explore takes from a saved view (20.2)
  if (state) setKeepParts(state.explore.keep); // what a file opened again brings back (16.44)
  if (state) setFollowDefault(state.explore.when_data_changes !== "keep"); // a new panel follows its data (19.13)
  if (state) setPointSize(state.explore.point_size); // open panels redraw when Size of points changes (F-1712)
  const [fatal, setFatal] = useState<string | null>(null);
  // The viewer stopped while this page was open (F-409, plan 23 decision 13): the page stays as it
  // was, read-only, under a banner, so nothing shown is lost (unsaved settings can be copied).
  const [stopped, setStopped] = useState<string | null>(null);
  const [page, setPageNow] = useState<Page>(loadPage);
  // A page that may be holding unsaved work (the Styles page) can hold up leaving it: it asks, and
  // goes on with `go` once the user chose (plan 20.21, bug 1). Returns true when leaving is fine now.
  const leaveGuard = useRef<((go: () => void) => boolean) | null>(null);
  const setPage = (p: Page) => {
    if (p !== "styles" && leaveGuard.current && !leaveGuard.current(() => setPageNow(p))) return;
    setPageNow(p);
  };
  useEffect(() => {
    try {
      sessionStorage.setItem(WORKSPACE_KEY, page);
    } catch {
      /* storage unavailable: a reload shows Explore */
    }
  }, [page]);
  // Explore tabs: a file shown in Explore. They don't own their file (Explore never writes to it),
  // so unlike Figure tabs they need no agreement from the other pages.
  const [exploreTabs, setExploreTabs] = useState<Tab[]>([]);
  const exploreTabsRef = useRef(exploreTabs); // for the viewer's messages, which come at any time
  exploreTabsRef.current = exploreTabs;
  const [exploreActive, setExploreActive] = useState<string | null>(null);
  const [exploreMenu, setExploreMenu] = useState<{ x: number; y: number; path: string } | null>(null);
  // Explore: each open file's title (its tab shows it; the file name is in the tooltip), and the list of all tabs
  const [exploreTitles, setExploreTitles] = useState<Record<string, string>>({});
  const [exploreList, setExploreList] = useState<MenuAt | null>(null);
  const exploreStrip = useRef<HTMLDivElement>(null);
  const figureStrip = useRef<HTMLDivElement>(null);
  const [libraryPath, setLibraryPath] = useState<string | null>(null);
  const [tabs, setTabs] = useState<Tab[]>([]);
  // A plugin's page with files (plan 30d, 2c): its own row of tabs, by page key. Its files follow
  // Figure's rule: a file is open in one browser tab at a time (acquired, released, moved). A file
  // open both here and in Figure (or on two plugin pages) of this browser tab is released when the
  // last of them closes it.
  const [pageTabs, setPageTabs] = useState<Record<string, Tab[]>>({});
  const pageTabsRef = useRef(pageTabs);
  pageTabsRef.current = pageTabs;
  const [pageActive, setPageActive] = useState<Record<string, string | null>>({});
  const [pageRecent, setPageRecent] = useState<Record<string, string[]>>({});
  const [pageMenu, setPageMenu] = useState<(TabMenu & { key: string }) | null>(null);
  // the tabs' texts: one rule for both pages, chosen in ⚙ Settings → Display (28.27): the title
  // (tabs of equal titles told apart by their file names) or the file name; the other one is in
  // the tooltip. Every browser tab follows the setting (it is the viewer's).
  const tabNames = state?.display?.tab_names ?? "title";
  const figureTitles = useFileTitles(tabs.map((t) => t.path));
  const exploreTabText = tabTexts(exploreTabs.map((t) => ({ path: t.path, title: exploreTitles[t.path] })), tabNames);
  const figureTabText = tabTexts(tabs.map((t) => ({ path: t.path, title: figureTitles[t.path] })), tabNames);
  const [active, setActive] = useState<string | null>(null);
  const [styleRevision, setStyleRevision] = useState(0);
  const [tabMenu, setTabMenu] = useState<TabMenu | null>(null);
  const closeTabMenu = useCallback(() => setTabMenu(null), []);
  const [confirm, setConfirm] = useState<ConfirmRequest | null>(null);
  const [locks, setLocks] = useState<Map<string, Lock>>(new Map());
  // Figure's tabs chosen with Ctrl/⌘+click, Shift+click (FileTabs.tsx), and a plugin page's
  const { selected, setSelected, click: clickTabOf } = useTabSelection();
  const pageSelection = useTabSelection();
  const [foldersShown, setFoldersShown] = useState(loadFoldersShown);
  // this browser tab's Library filters: the Library page and the Files sidebar share them
  const [libraryQuery, setLibraryQuery] = useState<LibraryQuery>(loadLibraryQuery);
  useEffect(() => saveLibraryQuery(libraryQuery), [libraryQuery]);
  // the Files sidebar's list (shared by Explore and Figure), and the data files opened lately
  const [sidebarScope, setSidebarScope] = useState<SidebarScope>(() => loadSession(SCOPE_KEY, "library") as SidebarScope);
  useEffect(() => saveSession(SCOPE_KEY, sidebarScope), [sidebarScope]);
  const [pageScopes, setPageScopes] = useState<Record<string, SidebarScope>>(() => {
    try {
      return JSON.parse(loadSession(PAGE_SCOPES_KEY, "{}")) ?? {};
    } catch {
      return {};
    }
  });
  useEffect(() => saveSession(PAGE_SCOPES_KEY, JSON.stringify(pageScopes)), [pageScopes]);
  const [recent, setRecent] = useState<string[]>(() => parseList(loadSession(RECENT_KEY, "[]")));
  useEffect(() => saveSession(RECENT_KEY, JSON.stringify(recent)), [recent]);
  useEffect(() => {
    for (const p of [active, exploreActive])
      if (p && fileKind(p) === "lbd") setRecent((r) => (r[0] === p ? r : [p, ...r.filter((x) => x !== p)].slice(0, RECENT_MAX)));
  }, [active, exploreActive]);
  // ⚙ Settings: the section shown, or null (closed); #settings/<section> in the address opens it
  // (a plugin's page: #settings/plugin:<id>, plan 35 §4)
  const [settingsSection, setSettingsSection] = useState<SettingsSection | null>(() => {
    const m = /^#settings(?:\/([\w:-]+))?$/.exec(window.location.hash);
    return m ? (isSection(m[1]) ? m[1] : lastSection()) : null;
  });
  const openSettings = useCallback((section?: SettingsSection) => setSettingsSection(section ?? lastSection()), []);
  useEffect(() => onOpenSettingsAt(openSettings), [openSettings]);   // a plugin's links (its card, the crash question)
  // Ctrl+, (⌘, on macOS) opens the settings, as in most programs (F-1217)
  useEffect(() => {
    const onKey = (e: globalThis.KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && e.key === ",") {
        e.preventDefault();
        openSettings();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [openSettings]);
  // "100% (print size)" (printScale.ts): the screens' calibrations, and "Calibrate this screen" links
  useEffect(() => setCalibrations(state?.display?.screens), [state?.display]);
  // a screen seen for the first time without a calibration keeps the automatic approximate one
  // (28.19), so 100 % stays the same size through a zoom there too; again after a Reset
  const printScreen = usePrintScale();
  useEffect(() => {
    const first = takeFirstSight();
    if (!first) return;
    api
      .setDisplay({ screens: { [first.key]: first.calibration } })
      .then(setState)
      .catch((e) => toast(`This screen's approximate size for 100 % couldn't be kept: ${(e as Error).message}`, "error"));
  }, [printScreen.key, printScreen.physical, printScreen.kept, state?.display, toast]);
  useEffect(() => onOpenCalibration(() => openSettings("display")), [openSettings]);
  useEffect(() => {
    const onHash = () => {
      const m = /^#settings(?:\/([\w:-]+))?$/.exec(window.location.hash);
      if (m) setSettingsSection(isSection(m[1]) ? m[1] : lastSection());
    };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);
  const closeSettings = useCallback(() => {
    setSettingsSection(null);
    if (window.location.hash.startsWith("#settings")) history.replaceState(null, "", window.location.pathname + window.location.search);
  }, []);
  const pageRef = useRef<HTMLDivElement>(null);
  const sidebarRef = useRef<HTMLElement>(null);
  // the Files sidebar's width: dragged at its edge, double-click fits the longest name
  const sidebar = useResizable({
    key: SIDEBAR_KEY,
    initial: SIDEBAR_DEFAULT,
    min: SIDEBAR_MIN,
    container: pageRef,
    fit: () => widestContent(sidebarRef.current, ".tree .row-label, .files-row .files-name", 48),
  });
  const sidebarWidth = sidebar.width;

  // The other open pages (from the viewer's page list, kept current): "Move to Page N".
  const [otherPages, setOtherPages] = useState<PageEntry[]>([]);
  const otherPagesRef = useRef(otherPages);
  otherPagesRef.current = otherPages;
  // The latest tabs and locks for async handlers (commands arrive at any time).
  const tabsRef = useRef(tabs);
  tabsRef.current = tabs;
  const locksRef = useRef(locks);
  locksRef.current = locks;
  /** Whether a place of this browser tab other than `except` ("figure", or a plugin page's key)
   * holds the file: then closing it there doesn't give it back to the viewer. */
  const heldHere = useCallback((path: string, except: string) => {
    if (except !== "figure" && tabsRef.current.some((t) => t.path === path)) return true;
    return Object.entries(pageTabsRef.current).some(([k, ts]) => k !== except && ts.some((t) => t.path === path));
  }, []);
  // Unsaved settings of each data tab (reported by FileView), and the ones moved-in tabs start with.
  const tabStates = useRef(new Map<string, TabState>());
  const initialStates = useRef(new Map<string, TabState>());
  const [figureStarts, setFigureStarts] = useState<Record<string, number>>({}); // a new start: the figure is made anew
  // Settings handed to a Figure tab that is open already (Open in Figure, "Replace them"): one
  // undoable step there, so Undo brings the replaced changes back (21.5p, F-015).
  const [handed, setHanded] = useState<Record<string, { seq: number; state: TabState }>>({});

  const stateRef = useRef(state);
  stateRef.current = state;
  const shownWarnings = useRef(new Set<string>());
  const refreshState = useCallback(async () => {
    try {
      const s = await api.state();
      setState(s);
      applyTheme(s.theme);
      applyPluginTheme(s.plugin_theme?.theme ?? null); // a plugin's colours, or LBD's own (plan 30, 3c)
      for (const w of s.warnings) {
        if (!shownWarnings.current.has(w)) {
          shownWarnings.current.add(w);
          toast(w, "error");
        }
      }
    } catch (e) {
      if (e instanceof ApiError && e.status === 403) {
        setFatal("This page has no valid session. Open the viewer again from its shortcut or by opening an .lbd file.");
      } else {
        setFatal(`Can't reach the viewer: ${(e as Error).message}. It may have been closed.`);
      }
    }
  }, [toast]);

  useEffect(() => {
    refreshState();
  }, [refreshState]);

  // Tell the server this tab is open; it shuts down a while after the last tab closes.
  useEffect(() => {
    // Three missed heartbeats in a row (30 s) mean the viewer has stopped or the session is gone.
    let failures = 0;
    const beat = () =>
      api
        .heartbeat()
        .then(() => {
          failures = 0;
        })
        .catch((e) => {
          failures += 1;
          if (failures >= 3) {
            window.clearInterval(id); // nothing more to say to it
            setStopped(
              e instanceof ApiError && e.status === 403
                ? "The viewer was started again since this page opened, so this page can't reach it any more."
                : "The viewer has stopped.",
            );
          }
        });
    beat();
    const id = window.setInterval(beat, 10_000);
    // A request that didn't reach the viewer (F-2003: a save said only "Failed to fetch" for the
    // 20–30 s until the heartbeats noticed): ask at once, twice half a second apart (not a hiccup).
    let checking = false;
    onViewerUnreachable(() => {
      if (checking) return;
      checking = true;
      const stoppedNow = () => {
        window.clearInterval(id);
        setStopped("The viewer has stopped.");
      };
      api
        .heartbeat()
        .catch(() => new Promise((r) => window.setTimeout(r, 500)).then(() => api.heartbeat()))
        .then(
          () => undefined,
          (e) => (e instanceof ApiError ? undefined : stoppedNow()), // an answer (403): the heartbeats say it
        )
        .finally(() => {
          checking = false;
        });
    });
    return () => {
      window.clearInterval(id);
      onViewerUnreachable(null);
    };
  }, []);

  // Requests waiting for a free connection to the viewer (F-1800): say why everything waits.
  useEffect(() => {
    onRequestsWaiting((text) => toast(text, "warning"));
    return () => onRequestsWaiting(null);
  }, [toast]);

  // ---- tabs (rule 1: a file is open in one page only, so opening asks the viewer first) --------

  const pageInfo = useRef<PageInfo | null>(null);
  const [pageReady] = useState(() => deferred<PageInfo>());

  /** Show data files in Explore tabs (a preview tab, or kept ones when `pinned`). */
  const showInExplore = useCallback((data: string[], pinned: boolean) => {
    if (!data.length) return;
    setPage("explore");
    setExploreTabs((prev) => {
      let next = pinned ? prev : prev.filter((t) => t.pinned || data.includes(t.path));
      for (const path of data) {
        next = next.some((t) => t.path === path)
          ? next.map((t) => (t.path === path ? { ...t, pinned: t.pinned || pinned } : t))
          : [...next, newTab(path, pinned)];
      }
      return next;
    });
    setExploreActive(data[data.length - 1]);
  }, []);

  /** A file being measured never opens on the Figure page, nor one only a plugin's reader shows
   *  (F-3201: it came as a broken image): every way into Figure meets here
   *  (openTab before it asks the viewer for the file, addTabs for files given to this page).
   *  Such files go to Explore instead, with a message saying why. `given`: the viewer gave this
   *  page the files (an older viewer could), so they are given back. Returns the other files. */
  const keepInExplore = useCallback(
    (paths: string[], pinned: boolean, given: boolean): string[] => {
      const stay = paths.filter((p) => notInFigure(p) !== null);
      if (!stay.length) return paths;
      const page = pageInfo.current;
      if (given && page) for (const p of stay) api.release(page.id, p).catch(() => undefined); // already given back: fine
      showInExplore(stay, pinned);
      for (const p of stay) toast(notInFigureMessage(p));
      return paths.filter((p) => !stay.includes(p));
    },
    [showInExplore, toast],
  );

  /** Add tabs locally (the viewer already agreed this page owns them). */
  const addTabs = useCallback((given: string[], pinned: boolean) => {
    const paths = keepInExplore(given, pinned, true);
    if (!paths.length) return;
    setPage("figure");
    setTabs((prev) => {
      let next = prev;
      for (const path of paths) {
        const i = next.findIndex((t) => t.path === path);
        if (i >= 0) next = next.map((t) => (t.path === path ? { ...t, pinned: t.pinned || pinned } : t));
        else next = [...next, newTab(path, pinned)];
      }
      return next;
    });
    setActive(paths[paths.length - 1]);
  }, [keepInExplore]);

  /** Remove tabs locally (after releasing them, or because they moved or were deleted). */
  const dropTabs = useCallback((paths: string[]) => {
    const gone = new Set(paths);
    setTabs((prev) => {
      const next = prev.filter((t) => !gone.has(t.path));
      setActive((a) => (a && gone.has(a) ? (next.length ? next[next.length - 1].path : null) : a));
      return next;
    });
    setSelected((prev) => new Set([...prev].filter((p) => !gone.has(p))));
    setLocks((prev) => new Map([...prev].filter(([p]) => !gone.has(p))));
    for (const p of paths) {
      tabStates.current.delete(p);
      initialStates.current.delete(p);
    }
  }, []);

  /** Tell the viewer this page closed these files, then remove the tabs. */
  // files being closed here, until the viewer knows and their tabs are gone
  const closing = useRef(new Map<string, Promise<void>>());
  const closeTabs = useCallback(
    async (paths: string[]) => {
      const moving = paths.filter((p) => locksRef.current.get(p)?.transfer);
      if (moving.length) toast(`${plural(moving.length, "file")} being moved to another page can't be closed right now.`, "error");
      const page = pageInfo.current;
      const closable = paths.filter((p) => !moving.includes(p));
      let closed = () => {};
      const done = new Promise<void>((resolve) => (closed = resolve));
      for (const p of closable) closing.current.set(p, done);
      try {
        for (const p of closable) if (page && !heldHere(p, "figure")) await api.release(page.id, p).catch(() => undefined);
        dropTabs(closable);
      } finally {
        for (const p of closable) if (closing.current.get(p) === done) closing.current.delete(p);
        closed();
      }
    },
    [dropTabs, heldHere, toast],
  );

  /** "Already open in Page N": offer to show it there instead of opening a second copy. */
  const askShowElsewhere = useCallback((path: string, owner: number) => {
    setConfirm({
      title: `Already open in Page ${owner}`,
      text: `${baseName(path)} is open in Page ${owner}. A file is open in one page at a time, so its unsaved changes can't conflict.`,
      action: `Show it in Page ${owner}`,
      onConfirm: async () => {
        await api.showElsewhere(path);
      },
    });
  }, []);

  // A double-click opens a file three times (click, click, double-click). Only the newest opening
  // asks: a late answer to an earlier one would bring the question back after it was closed.
  const openings = useRef(0);

  /** Open a file from this page: single-click (preview) or double-click (kept). */
  const openTab = useCallback(
    async (path: string, pinned: boolean) => {
      if (!keepInExplore([path], pinned, false).length) return; // shown in Explore, never asked for as a Figure file
      const goes = closing.current.get(path);
      if (goes) await goes; // its tab is on the way out: closed first, then opened afresh
      else if (tabsRef.current.some((t) => t.path === path)) return addTabs([path], pinned);
      await pageReady.promise;
      const page = pageInfo.current!; // the latest registration (it changes after sleep)
      const opening = ++openings.current;
      try {
        const r = await api.acquire(page.id, path);
        if (r.owner !== undefined) return opening === openings.current ? askShowElsewhere(r.path, r.owner) : undefined;
        if (!pinned) {
          // the next single-click replaces the preview tab
          const previews = tabsRef.current.filter((t) => !t.pinned && t.path !== r.path).map((t) => t.path);
          await closeTabs(previews);
        }
        addTabs([r.path], pinned);
      } catch (e) {
        // the viewer refuses a file being measured (409; e.g. it was renamed meanwhile): Explore shows it
        if (e instanceof ApiError && e.status === 409 && isLive(path)) {
          toast(e.message);
          showInExplore([path], pinned);
        } else toast((e as Error).message, "error");
      }
    },
    [addTabs, askShowElsewhere, closeTabs, keepInExplore, pageReady, showInExplore, toast],
  );

  const selectFile = useCallback((path: string) => openTab(path, false), [openTab]);
  const openFile = useCallback((path: string) => openTab(path, true), [openTab]);
  const openInNewBrowserTab = useCallback(
    (path: string) => {
      if (tabsRef.current.some((t) => t.path === path)) {
        toast(`${baseName(path)} is open in this page. To take it to a new page, right-click its tab → Move.`, "error");
        return;
      }
      void openNewPage(viewerUrl({ open: path })).then((ok) => ok || toast(BLOCKED_PAGE, "error"));
    },
    [toast],
  );

  // ---- a plugin's page with files (plan 30d, 2c): its tabs follow Figure's rules -------------------

  /** Add tabs to a plugin's page locally (the viewer already agreed this browser tab owns them). */
  const addPageTabs = (key: PluginKey, paths: string[], pinned: boolean) => {
    if (!paths.length) return;
    setPageNow(key);
    setPageTabs((all) => {
      let next = all[key] ?? [];
      if (!pinned) next = next.filter((t) => t.pinned || paths.includes(t.path));
      for (const path of paths)
        next = next.some((t) => t.path === path) ? next.map((t) => (t.path === path ? { ...t, pinned: t.pinned || pinned } : t)) : [...next, newTab(path, pinned)];
      return { ...all, [key]: next };
    });
    setPageActive((a) => ({ ...a, [key]: paths[paths.length - 1] }));
    setPageRecent((all) => {
      const r = all[key] ?? [];
      const p = paths[paths.length - 1];
      return { ...all, [key]: [p, ...r.filter((x) => x !== p)].slice(0, RECENT_MAX) };
    });
  };

  /** Remove tabs from every plugin page locally (moved away, trashed, their plugin turned off). */
  const dropPageTabs = (paths: string[], only?: string) => {
    const gone = new Set(paths);
    setPageTabs((all) => {
      const next = Object.fromEntries(Object.entries(all).map(([k, ts]) => [k, only && k !== only ? ts : ts.filter((t) => !gone.has(t.path))]));
      setPageActive((a) =>
        Object.fromEntries(Object.entries(a).map(([k, p]) => [k, p && gone.has(p) && (!only || k === only) ? (next[k]?.at(-1)?.path ?? null) : p])),
      );
      return next;
    });
  };

  /** Close tabs of a plugin page: the viewer is told unless another place here holds the file. */
  const closePageTabs = async (key: string, paths: string[]) => {
    const moving = paths.filter((p) => locksRef.current.get(p)?.transfer);
    if (moving.length) toast(`${plural(moving.length, "file")} being moved to another page can't be closed right now.`, "error");
    const closable = paths.filter((p) => !moving.includes(p));
    const page = pageInfo.current;
    // the others of this page first, so the file counts as held here no more
    dropPageTabs(closable, key);
    pageTabsRef.current = { ...pageTabsRef.current, [key]: (pageTabsRef.current[key] ?? []).filter((t) => !closable.includes(t.path)) };
    for (const p of closable) if (page && !heldHere(p, key)) await api.release(page.id, p).catch(() => undefined);
  };

  /** Open a file on a plugin's page (a click: the preview tab; a double-click, Open in: kept). A
   * file being measured opens in Explore, as for Figure. */
  const openPageTab = async (key: PluginKey, path: string, pinned: boolean) => {
    if (isLive(path)) {
      showInExplore([path], pinned);
      toast(`${baseName(path)} is a measurement that hasn't finished: it opens in Explore.`);
      return;
    }
    if ((pageTabsRef.current[key] ?? []).some((t) => t.path === path) || heldHere(path, key)) return addPageTabs(key, [path], pinned);
    await pageReady.promise;
    const page = pageInfo.current!;
    const opening = ++openings.current;
    try {
      const r = await api.acquire(page.id, path);
      if (r.owner !== undefined) return opening === openings.current ? askShowElsewhere(r.path, r.owner) : undefined;
      if (!pinned) {
        const previews = (pageTabsRef.current[key] ?? []).filter((t) => !t.pinned && t.path !== r.path).map((t) => t.path);
        await closePageTabs(key, previews);
      }
      addPageTabs(key, [r.path], pinned);
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  // The plugin pages' tab functions are made anew at each render; callbacks kept across renders
  // (useCallback, useMemo, effects) call the latest through this ref, so none runs an old one.
  const pageFns = useRef({ addPageTabs, dropPageTabs, closePageTabs, openPageTab });
  pageFns.current = { addPageTabs, dropPageTabs, closePageTabs, openPageTab };

  // ---- Explore tabs ------------------------------------------------------------------------------

  /** Show data files in Explore (a single click: the preview tab; a double-click: kept). Other
   *  files (images, style files) open in Figure, which shows them. */
  const openExplore = useCallback(
    (paths: string[], pinned: boolean) => {
      // a file a plugin's reader opens goes to Explore too, read-only (it went to Figure as an image)
      const data = paths.filter((p) => fileKind(p) === "lbd" || readerTakes(p));
      const other = paths.filter((p) => !data.includes(p));
      for (const p of other) openTab(p, pinned);
      showInExplore(data, pinned);
    },
    [openTab, showInExplore],
  );

  // the mouse wheel over either page's tab row scrolls it sideways (plan 29, item 2)
  useWheelSideways(exploreStrip);
  useWheelSideways(figureStrip);
  // the active tab (opened, chosen in the ⋯ list, moved to with the keyboard) is scrolled into view,
  // again when the tabs' texts change (a title arrives after the tab: the tabs get wider)
  const exploreTexts = Object.values(exploreTabText).join("|");
  const figureTexts = Object.values(figureTabText).join("|");
  useActiveInView(exploreStrip, [exploreActive, exploreTabs.length, exploreTexts, page]);
  useActiveInView(figureStrip, [active, tabs.length, figureTexts, page]);
  const closeExplore = useCallback((paths: string[]) => {
    const gone = new Set(paths);
    setExploreTabs((prev) => {
      const next = prev.filter((t) => !gone.has(t.path));
      setExploreActive((a) => (a && gone.has(a) ? (next.length ? next[next.length - 1].path : null) : a));
      return next;
    });
  }, []);

  /** Open a file in a chosen workspace (menus, "Open in Explore" / "Open in Figure"). From an Explore
   *  panel (`handover`), the dialog asks first what goes with it (20.2 points 5, 9). */
  const [handing, setHanding] = useState<{ path: string; handover: Handover } | null>(null);
  const figureFrom = useCallback(
    (path: string, spec: Record<string, unknown>, from: string) => {
      if (isLive(path)) return void openTab(path, true); // goes to Explore, saying why
      // the panel's data as unsaved changes over the file's saved view; the figure's own preset and
      // style changes go (the dialog asked when there were any)
      const state: TabState = { preset: null, override: {}, spec: spec as PlotSpec, from };
      if (tabsRef.current.some((t) => t.path === path)) {
        setHanded((old) => ({ ...old, [path]: { seq: (old[path]?.seq ?? 0) + 1, state } }));
      } else {
        initialStates.current.set(path, state);
        setFigureStarts((old) => ({ ...old, [path]: (old[path] ?? 0) + 1 }));
      }
      setPage("figure");
      openTab(path, true);
    },
    [openTab],
  );
  const openIn = useCallback(
    (path: string, where: string, handover?: Handover) => {
      if (isPluginKey(where)) void pageFns.current.openPageTab(where, path, true);
      else if (where === "explore") openExplore([path], true);
      else if (isLive(path)) openTab(path, true); // goes to Explore, saying why
      else if (handover) setHanding({ path, handover });
      else {
        setPage("figure");
        openTab(path, true);
      }
    },
    // setPage and setHanding only set state (setPage asks the Styles page's guard, a ref)
    [openExplore, openTab],
  );
  const figureUnsaved = (path: string) => {
    const now = tabStates.current.get(path) ?? initialStates.current.get(path);
    return !!now && (Object.keys(now.spec ?? {}).length > 0 || Object.keys(now.override ?? {}).length > 0 || now.preset !== null);
  };
  // Reloading or closing the browser tab while a Figure tab has unsaved changes asks first, with
  // the browser's own question (21.5l): the tabs and their changes aren't restored after a reload.
  const figureUnsavedRef = useRef(figureUnsaved);
  figureUnsavedRef.current = figureUnsaved;
  useEffect(() => {
    const onLeave = (e: BeforeUnloadEvent) => {
      if (!tabsRef.current.some((t) => figureUnsavedRef.current(t.path))) return;
      e.preventDefault();
      e.returnValue = ""; // older browsers ask only with this set
    };
    window.addEventListener("beforeunload", onLeave);
    return () => window.removeEventListener("beforeunload", onLeave);
  }, []);

  // Closing tabs by hand (×, Close, Close others, Close all) asks first when a Figure tab among
  // them has unsaved changes (F-1401), as reloading the browser tab does: they aren't kept.
  const askCloseTabs = useCallback(
    (paths: string[]) => {
      const unsaved = paths.filter((p) => figureUnsavedRef.current(p));
      if (!unsaved.length) return void closeTabs(paths);
      const names = unsaved.length === 1 ? baseName(unsaved[0]) : plural(unsaved.length, "tab");
      setConfirm({
        title: unsaved.length === 1 ? "Close a tab with unsaved changes?" : "Close tabs with unsaved changes?",
        text:
          `${names} ${unsaved.length === 1 ? "has" : "have"} changes not saved in the file; closing drops them. ` +
          "To keep them, choose Cancel and use Save view first.",
        action: "Close without saving",
        danger: true,
        onConfirm: async () => {
          await closeTabs(paths);
        },
      });
    },
    [closeTabs],
  );

  // A file renamed: its tab, unsaved settings and lock follow the new name.
  const fileRenamed = useCallback((oldPath: string, newPath: string) => {
    setExploreTabs((prev) => prev.map((t) => (t.path === oldPath ? { ...t, path: newPath } : t)));
    setExploreActive((a) => (a === oldPath ? newPath : a));
    setLibraryPath((a) => (a === oldPath ? newPath : a));
    setTabs((prev) => prev.map((t) => (t.path === oldPath ? { ...t, path: newPath } : t)));
    setActive((a) => (a === oldPath ? newPath : a));
    setRecent((r) => [...new Set(r.map((p) => (p === oldPath ? newPath : p)))]);
    const renamedIn = <T,>(all: Record<string, T>, f: (v: T) => T) => Object.fromEntries(Object.entries(all).map(([k, v]) => [k, f(v)]));
    setPageTabs((all) => renamedIn(all, (ts) => ts.map((t) => (t.path === oldPath ? { ...t, path: newPath } : t))));
    setPageActive((all) => renamedIn(all, (a) => (a === oldPath ? newPath : a)));
    setPageRecent((all) => renamedIn(all, (r) => r.map((p) => (p === oldPath ? newPath : p))));
    setSelected((prev) => new Set([...prev].map((p) => (p === oldPath ? newPath : p))));
    setLocks((prev) => new Map([...prev].map(([p, l]) => [p === oldPath ? newPath : p, l])));
    // A Figure tab stays as it is (its key is the tab's id, F-2001): its open windows and Undo
    // stay. Its records here follow the new name.
    const moveKey = <T,>(old: Record<string, T>): Record<string, T> => {
      if (!(oldPath in old)) return old;
      const { [oldPath]: value, ...rest } = old;
      return { ...rest, [newPath]: value };
    };
    setFigureStarts(moveKey);
    setHanded(moveKey);
    const state = tabStates.current.get(oldPath) ?? initialStates.current.get(oldPath);
    tabStates.current.delete(oldPath);
    initialStates.current.delete(oldPath);
    if (state) {
      tabStates.current.set(newPath, state);
      initialStates.current.set(newPath, state);
    }
  }, []);

  // A measurement shown here finished: its tabs move to the finished file (as a rename), and say so.
  const measurementsRef = useRef(DEFAULT_MEASUREMENTS);
  measurementsRef.current = state?.measurements ?? DEFAULT_MEASUREMENTS;
  useEffect(
    () =>
      onFinished((old, now) => {
        fileRenamed(old, now);
        const text = `Finished: now ${baseName(now)}`;
        toast(text);
        notifyInBackground(measurementsRef.current, "LBD: a measurement finished", text);
      }),
    [fileRenamed, toast],
  );

  // ---- moving tabs to another page (rule 4: a two-step hand-off, nothing lost or doubled) -----

  const lockTabs = useCallback((paths: string[], lock: Lock | null) => {
    setLocks((prev) => {
      const next = new Map(prev);
      for (const p of paths) {
        if (lock) next.set(p, lock);
        else next.delete(p);
      }
      return next;
    });
  }, []);

  const moveTabs = useCallback(
    async (paths: string[], to: { page: string; number: number } | null, where?: PluginKey) => {
      const page = pageInfo.current;
      if (!page || !paths.length) return;
      if (to && !otherPagesRef.current.some((p) => p.page === to.page)) {
        toast(`Page ${to.number} was closed; the files stay here.`, "error");
        return;
      }
      // In a browser a new page must be opened right away, in the click, or the browser blocks it;
      // LBD's own window opens one when asked (openNewPage), after the move has started.
      const win = to ? null : newBlankPage();
      if (win === undefined) {
        toast("The browser blocked the new page. Allow pop-ups for the viewer, or move the files to an open page.", "error");
        return;
      }
      const states: { [path: string]: TabState } = {};
      for (const p of paths) {
        // a plugin page's tab travels with its page's key: the receiving browser tab shows it there
        const s = where ? ({ where } as unknown as TabState) : tabStates.current.get(p);
        if (s) states[p] = s;
      }
      // Lock first: the other page may take the files before the request below even returns.
      lockTabs(paths, { reason: `Moving to ${to ? `Page ${to.number}` : "a new page"}…`, transfer: "starting" });
      try {
        const transfer = await api.startTransfer(page.id, paths, states, to ? to.page : null);
        if (win) {
          win.location.href = viewerUrl({ claim: transfer.id });
          watchNewTab(win, transfer.id, paths[0], transfer.timeout);
        } else if (!to && !(await openNewPage(viewerUrl({ claim: transfer.id })))) {
          await api.cancelTransfer(transfer.id, "LBD couldn't open a new window").catch(() => undefined);
          throw new Error("LBD couldn't open a new window; the files stay here.");
        }
      } catch (e) {
        lockTabs(paths, null);
        win?.close();
        toast(to ? `The files couldn't be moved to Page ${to.number}: ${(e as Error).message}` : (e as Error).message, "error");
      }
    },
    [lockTabs, toast],
  );

  /** A new page closed before it took the files: cancel the move at once, instead of
   *  waiting for its timeout. The watch ends when the move ends (the tab is unlocked or gone). */
  const watchNewTab = (win: Window, transfer: string, path: string, timeout: number) => {
    const until = Date.now() + (timeout + 2) * 1000;
    const id = window.setInterval(() => {
      const moving = locksRef.current.get(path)?.transfer;
      if (!moving || Date.now() > until) return window.clearInterval(id);
      if (!win.closed) return;
      window.clearInterval(id);
      api.cancelTransfer(transfer, "the new page was closed").catch(() => undefined); // already over: fine
    }, 500);
  };

  /** Take moved files: claim them with their unsaved settings, confirm, then show them. */
  const receiveTransfer = useCallback(
    async (page: PageInfo, id: string) => {
      try {
        const claimed = await retryOnce(() => api.claimTransfer(id, page.id));
        await retryOnce(() => api.completeTransfer(id, page.id)); // asking again gives the same answer
        const whereOf = (p: string) => (claimed.states[p] as unknown as { where?: string } | undefined)?.where;
        const toPages = claimed.paths.filter((p) => isPluginKey(whereOf(p) ?? ""));
        for (const [p, s] of Object.entries(claimed.states)) if (!toPages.includes(p)) initialStates.current.set(p, s);
        for (const p of toPages) pageFns.current.addPageTabs(whereOf(p) as PluginKey, [p], true);
        addTabs(claimed.paths.filter((p) => !toPages.includes(p)), true);
        const from = claimed.from ? ` from Page ${claimed.from}` : "";
        toast(`${plural(claimed.paths.length, "file")} arrived${from}.`);
        attention(`${plural(claimed.paths.length, "file")} arrived`);
      } catch (e) {
        toast(`The files couldn't be moved here: ${(e as Error).message}`, "error");
      }
    },
    [addTabs, toast],
  );

  // ---- commands from the viewer, one at a time, in order (pages.ts) -------------------------

  const onCommand = useCallback(
    async (page: PageInfo, command: PageCommand) => {
      const data = command.data;
      switch (command.kind) {
        case "open": {
          // Double-clicked files (Explorer, Finder): confirm, then show the ones granted.
          const result = await api.pageAck(page.id, command.id).catch((e) => {
            toast((e as Error).message, "error");
            return null;
          });
          if (!result) return;
          // files being measured: not granted (never Figure files), they open in Explore
          const live = result.explore ?? [];
          if ((stateRef.current ?? (await api.state())).open_data_in === "explore") {
            // Explore doesn't keep files: give back what was granted for the data files.
            const data = result.granted.filter((p) => fileKind(p) === "lbd" || readerTakes(p));
            for (const p of data) await api.release(page.id, p).catch(() => undefined);
            addTabs(result.granted.filter((p) => !data.includes(p)), true);
            openExplore([...data, ...live], true);
          } else {
            addTabs(result.granted, true);
            keepInExplore(live, true, false); // saying why they aren't in Figure
          }
          for (const [p, n] of Object.entries(result.elsewhere)) toast(`${baseName(p)} is already open in Page ${n}.`);
          for (const p of result.busy) toast(`${baseName(p)} is being moved between pages; try again in a moment.`, "error");
          const opened = result.granted.length + live.length;
          if (opened) {
            setDrawerOpen(false); // a file kept open: the Files slide-over has done its job (F-1811)
            attention(`${plural(opened, "file")} opened`);
          }
          return;
        }
        case "show": {
          const path = data.path as string | null;
          if (path) {
            // a plugin page's file: shown on that page (plan 30d, 2c)
            const onPage = Object.entries(pageTabsRef.current).find(([, ts]) => ts.some((t) => t.path === path));
            if (onPage && !tabsRef.current.some((t) => t.path === path)) {
              setPageNow(onPage[0] as PluginKey);
              setPageActive((a) => ({ ...a, [onPage[0]]: path }));
            } else addTabs([path], true);
            setDrawerOpen(false);
          }
          attention(path ? `${baseName(path)}` : "LBD Viewer");
          return;
        }
        case "transfer":
          setDrawerOpen(false);
          return receiveTransfer(page, data.id as string);
        case "pages_changed":
          // The open pages changed (one came, went, or opened files): the Move menu follows.
          setOtherPages((data.pages as unknown as PageEntry[]).filter((p) => p.page !== page.id));
          return;
        case "transfer_done": {
          // The other page took the files: close them here (no release: they belong there now).
          const moved = data.paths as string[];
          dropTabs(moved);
          pageFns.current.dropPageTabs(moved);
          toast(`Moved ${plural(moved.length, "file")} to Page ${data.to}.`);
          return;
        }
        case "transfer_cancelled": {
          // Not taken in time, or the other page closed: the files stay here, usable again.
          const kept = (data.paths as string[]).filter((p) => tabsRef.current.some((t) => t.path === p) || heldHere(p, "figure"));
          lockTabs(kept, null);
          if (kept.length) toast(`The move was cancelled (${data.reason}); the files stay here.`, "error");
          return;
        }
        case "event":
          if (data.event === "renamed") fileRenamed(data.old as string, data.new as string);
          else if (data.event === "trashed") {
            // its Figure tab and its Explore tab alike (F-2002: an Explore tab stayed open)
            const path = data.path as string;
            const open = tabsRef.current.some((t) => t.path === path) || exploreTabsRef.current.some((t) => t.path === path) || heldHere(path, "figure");
            closeExplore([path]);
            dropTabs([path]);
            pageFns.current.dropPageTabs([path]);
            if (open) toast(`${baseName(path)} was moved to the Recycle Bin / Trash; its tab was closed.`);
          } else if (data.event === "labels_changed") labelsChanged((data.paths as string[] | null) ?? null);
          else if (data.event === "roots_changed" || data.event === "settings_changed") await refreshState();
          else if (data.event === "jobs_changed") jobsChanged();
          else if (data.event === "status_counts_changed") statusCountsChanged(); // plan 35 §18
          else if (data.event === "plugins_changed") {
            pluginsChanged(data.revision as number);
            void refreshState(); // a plugin's theme comes or goes with it (plan 30, 3c)
          }
          else if (data.event === "plugin_keys_changed") pluginKeysChanged();
          else if (data.event === "plugin_crashed") crashAsked(data as unknown as CrashAsk);
          else if (data.event === "plugin_crash_answered") crashAnswered(data.question as number);
          else if (data.event === "styles_changed") {
            await refreshState();
            setStyleRevision((n) => n + 1);
          }
      }
    },
    // the plugin pages' functions through pageFns; setPageNow, setPageActive, setDrawerOpen are setters
    [addTabs, closeExplore, dropTabs, fileRenamed, heldHere, keepInExplore, lockTabs, openExplore, receiveTransfer, refreshState, toast],
  );

  // Registered as a page: open what the address asks for, or (after sleep) re-check the tabs.
  const onRegistered = useCallback(
    async (page: PageInfo, again: boolean) => {
      pageInfo.current = page;
      pageReady.resolve(page);
      if (again) {
        // Dropped while asleep: the plugins may have changed meanwhile (read again), and another
        // page may have opened some of these files.
        pluginsChanged();
        const held = [...tabsRef.current, ...Object.values(pageTabsRef.current).flat()];
        for (const t of held.filter((t, i) => held.findIndex((x) => x.path === t.path) === i)) {
          try {
            const r = await api.acquire(page.id, t.path);
            if (r.owner !== undefined)
              lockTabs([t.path], { reason: `${baseName(t.path)} is now open in Page ${r.owner}; this copy can't be saved. Close it.` });
            else lockTabs([t.path], null);
          } catch (e) {
            lockTabs([t.path], { reason: `${(e as Error).message}. Close this tab.` });
          }
        }
        return;
      }
      const url = new URL(window.location.href);
      const open = url.searchParams.get("open");
      const claim = url.searchParams.get("claim");
      const where = url.searchParams.get("in");
      url.searchParams.delete("open");
      url.searchParams.delete("claim");
      url.searchParams.delete("in");
      url.searchParams.delete("library"); // the Library filters it came with: already taken (loadLibraryQuery)
      window.history.replaceState(null, "", url.toString());
      if (claim) await receiveTransfer(page, claim);
      if (open) {
        // A data file goes to the workspace asked for, else to the one set in the settings (Explore by default).
        const ws = where ?? (stateRef.current ?? (await api.state())).open_data_in;
        // any other ending may be a plugin's reader's: known once the plugins are read
        if (!figureShows(open)) await readPlugins();
        if (ws === "explore" && (fileKind(open) === "lbd" || readerTakes(open))) openExplore([open], true);
        else await openTab(open, true);
      }
    },
    [lockTabs, openExplore, openTab, pageReady, receiveTransfer],
  );

  const onCommandFailed = useCallback(
    (command: PageCommand, error: unknown) =>
      toast(`A message from the viewer (${command.kind}) couldn't be handled: ${(error as Error).message}`, "error"),
    [toast],
  );

  const pageMe = usePage({ onCommand, onRegistered, onCommandFailed });

  // ---- tab bar: selection, menu ---------------------------------------------------------------

  const clickTab = (e: MouseEvent, path: string) => clickTabOf(e, path, tabs.map((t) => t.path), active, setActive);

  /** Open the tab menu: for one tab (`path`; right-click on it or on its file's header), or for
   *  all tabs (null; right-click on the empty part of the bar, or its ⋯ button). */
  const openTabMenu = (e: MouseEvent | KeyboardEvent, path: string | null) => {
    e.preventDefault();
    e.stopPropagation();
    const { x, y } = menuAt(e, []);
    setTabMenu({ x, y, path, pages: otherPagesRef.current });
  };

  const askRenameTab = useCallback(
    (path: string) => setConfirm(renameRequest(path, (newPath) => fileRenamed(path, newPath), toast)),
    [fileRenamed, toast],
  );

  // The tab menu (FileTabs.tsx tabMenuItems): the tab or the selected tabs, its file, all tabs.
  const tabMenuShown = useMemo<MenuAt | null>(() => {
    if (!tabMenu) return null;
    const items = tabMenuItems({
      all: tabs.map((t) => t.path),
      path: tabMenu.path,
      selected,
      listedPages: tabMenu.pages,
      livePages: otherPages,
      locks,
      heldElsewhere: (p) => heldHere(p, "figure"),
      close: askCloseTabs,
      move: (paths, to) => void moveTabs(paths, to),
      fileEntries: (path) => fileEntries(path, state?.platform ?? "", toast, () => askRenameTab(path)),
    });
    return items && { x: tabMenu.x, y: tabMenu.y, items };
  }, [tabMenu, otherPages, tabs, selected, locks, askCloseTabs, moveTabs, state?.platform, toast, askRenameTab, heldHere, pageTabs]);   // pageTabs: heldHere reads them

  // ---- the left and right bars of work pages (plan 30 §3b 3a; ActivityBar.tsx) ------------------
  // Work pages (Library, Explore, Figure) have a left bar: LBD's Files on Explore and Figure, then
  // the plugins' views for the page; a right bar holds plugins' views only. A bar with no view for
  // the page is hidden: without plugins the Library has no bar and no page the right one. The left
  // bar's Files icon opens and closes the Files sidebar (it replaced the tab bar's toggle).
  //
  // Files opens beside the page in a wide window and floats over it (a drawer) in a narrow one
  // (below 1280 px), or in a wide one when Settings → Display → Files view (or its pin) says "over
  // the page": then it slides over the content when asked for and closes again (Esc, a click
  // beside it, a file kept open); the choice made beside the page is kept for it.
  const drawerMode = useMedia(DRAWER_MEDIA);
  const filesView = state?.display?.files_view ?? "beside";
  const filesFloat = drawerMode || filesView === "over";
  const [drawerOpen, setDrawerOpen] = useState(false);
  // a switch to a page with no file open there shows the Files bar (16.15): floating, the drawer
  const drawerOnSwitch = useRef(false);
  useEffect(() => {
    setDrawerOpen(drawerOnSwitch.current);
    drawerOnSwitch.current = false;
  }, [filesFloat, page]);
  useEffect(() => {
    if (!drawerOpen) return;
    // an Esc a menu in the drawer already used doesn't close the drawer too (F-1903)
    const onKey = (e: globalThis.KeyboardEvent) => e.key === "Escape" && !e.defaultPrevented && setDrawerOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [drawerOpen]);
  const filesOpen = filesFloat ? drawerOpen : foldersShown;
  // a plugin's page (plan 30d, 2c): a work page with the left bar, with Files when it says so
  const plugins = usePlugins();
  const myPages = pluginPages(plugins.on);
  const pluginPage: PluginPage | null = myPages.find((p) => p.key === page) ?? null;
  const filesPage = pluginPage && pluginPage.part.kind === "work" && pluginPage.part.files ? pluginPage : null;
  const hasFiles = page === "explore" || page === "figure" || filesPage !== null;
  const isWork = page === "library" || hasFiles || pluginPage?.part.kind === "work";

  // A plugin turned off (or gone): its pages close; their files are given back (plan 30d, 2c).
  const pageKeys = myPages.map((p) => p.key).join("|");
  useEffect(() => {
    if (plugins.revision < 0 || plugins.problem !== null) return; // not read yet: nothing to judge
    const known = new Set(pageKeys.split("|"));
    for (const [key, ts] of Object.entries(pageTabsRef.current))
      if (!known.has(key) && ts.length) void pageFns.current.closePageTabs(key, ts.map((t) => t.path));
    if (isPluginKey(page) && !known.has(page)) setPageNow("library");
  }, [pageKeys, plugins.revision, plugins.problem, page]);

  // A plugin page's tab menu: Figure's (FileTabs.tsx tabMenuItems), with Open in Explore for a data
  // file; a file also open in Figure or on another page here moves from there.
  const pageMenuShown = useMemo<MenuAt | null>(() => {
    if (!pageMenu) return null;
    const { key } = pageMenu;
    const items = tabMenuItems({
      all: (pageTabs[key] ?? []).map((t) => t.path),
      path: pageMenu.path,
      selected: pageSelection.selected,
      listedPages: pageMenu.pages,
      livePages: otherPages,
      locks,
      heldElsewhere: (p) => heldHere(p, key),
      close: (paths) => void pageFns.current.closePageTabs(key, paths),
      move: (paths, to) => void moveTabs(paths, to, key as PluginKey),
      fileEntries: (path) => [
        ...(fileKind(path) === "lbd" ? [{ label: "Open in Explore", onClick: () => openIn(path, "explore") }] : []),
        ...fileEntries(path, state?.platform ?? "", toast, () => askRenameTab(path)),
      ],
    });
    return items && { x: pageMenu.x, y: pageMenu.y, items };
  }, [pageMenu, pageTabs, tabs, pageSelection.selected, otherPages, locks, heldHere, moveTabs, openIn, state?.platform, toast, askRenameTab]);   // tabs: heldHere reads them
  // a plugin page's selected tabs are its own: another page starts with none
  const pageSelect = pageSelection.setSelected;
  useEffect(() => pageSelect(new Set()), [filesPage?.key, pageSelect]);
  const pageTitles = useFileTitles((filesPage ? (pageTabs[filesPage.key] ?? []) : []).map((t) => t.path));
  // its row scrolls with the wheel and keeps the active tab in view, as Figure's does
  const pageStrip = useRef<HTMLDivElement>(null);
  useWheelSideways(pageStrip);
  useActiveInView(pageStrip, [filesPage?.key, filesPage ? pageActive[filesPage.key] : null, (filesPage ? pageTabs[filesPage.key] : undefined)?.length, page]);
  const pageTabText = tabTexts((filesPage ? (pageTabs[filesPage.key] ?? []) : []).map((t) => ({ path: t.path, title: pageTitles[t.path] })), tabNames);
  // the plugins' views for this page (from their manifests; a view whose plugin is turned off is
  // gone at once). One view open at a time per bar: a plugin's view on the left replaces Files.
  const leftViews = useViews("left", page);
  const rightViews = useViews("right", page);
  const [leftView, setLeftView] = useState<string | null>(null);
  const [rightView, setRightView] = useState<string | null>(null);
  const leftPluginView = leftViews.find((v) => v.key === leftView) ?? null;
  const rightPluginView = rightViews.find((v) => v.key === rightView) ?? null;
  const sidebarShown = hasFiles && !leftPluginView && filesOpen;
  const leftItems: BarItem[] = [
    ...(hasFiles ? [{ id: "files", title: "Files", icon: <Icon name="files" /> }] : []),
    ...leftViews.map(barItem),
  ];
  const rightItems = rightViews.map(barItem);
  // where a plugin's view opens: as it prefers, or as its pin says (this browser); every view
  // floats in a narrow window, and the right bar's always
  const [viewPlaces, setViewPlace] = useViewPlaces();
  const leftPlace: Place = !leftPluginView || drawerMode ? "float" : (viewPlaces[leftPluginView.key] ?? leftPluginView.view.prefers);
  const frameRef = useRef<HTMLDivElement>(null);
  useFocusReturn(sidebarRef, filesFloat && drawerOpen);       // the drawer closed: back to its opener
  useFocusTrap(sidebarRef, filesFloat && drawerOpen);         // open: Tab stays in it (F-1910)

  /** Show or hide the Files sidebar (remembered per browser tab while it is beside the page). */
  const setFilesOpen = (open: boolean) => {
    if (filesFloat) {
      setDrawerOpen(open);
      return;
    }
    try {
      sessionStorage.setItem(FOLDERS_SHOWN_KEY, open ? "yes" : "no");
    } catch {
      /* storage unavailable: not remembered */
    }
    setFoldersShown(open);
  };
  const toggleFolders = () => {
    setLeftView(null);
    setFilesOpen(!sidebarShown);
  };
  /** A click in the left bar: Files, a plugin's view (it takes Files' place), or null (close). */
  const openLeft = (id: string | null) => {
    if (id === "files") {
      setLeftView(null);
      setFilesOpen(true);
    } else if (id === null) {
      if (leftPluginView) setLeftView(null);
      else setFilesOpen(false);
    } else {
      if (sidebarShown) setFilesOpen(false);
      setLeftView(id);
    }
  };
  const closeLeftView = useCallback(() => setLeftView(null), []);
  const closeRightView = useCallback(() => setRightView(null), []);
  /** The pin of the Files view (a wide window): beside the page or over it, which is the setting
   * Settings → Display → Files view; Files stays open in its new place. */
  const setFilesPlace = async (place: Place) => {
    const where = place === "float" ? "over" : "beside";
    if (where === "over") drawerOnSwitch.current = true;     // the drawer opens as the place changes
    else {
      try {
        sessionStorage.setItem(FOLDERS_SHOWN_KEY, "yes");
      } catch {
        /* storage unavailable: not remembered */
      }
      setFoldersShown(true);
    }
    setState((s) => s && { ...s, display: { ...s.display, files_view: where } });
    try {
      setState(await api.setDisplay({ files_view: where }));
    } catch (e) {
      toast(`The Files view's place wasn't saved: ${(e as Error).message}`, "error");
      await refreshState();
    }
  };

  /** Go to a page; a page with Files and no file open there shows Files, to choose one (16.15).
   * Hiding it again works until the next switch. */
  const goTo = (p: Page) => {
    const empty =
      (p === "explore" && exploreTabs.length === 0) ||
      (p === "figure" && tabs.length === 0) ||
      (isPluginKey(p) && filePages(plugins.on).some((x) => x.key === p) && !(pageTabs[p]?.length));
    if (empty && p !== page) {
      setLeftView(null);
      if (filesFloat) drawerOnSwitch.current = true;
      else if (!foldersShown) setFilesOpen(true);
    }
    setPage(p);
  };

  // the Figure page's link to Styles → Files using it… (plan 30 §3c item 5; StyleUsers.tsx)
  useEffect(() => {
    const open = () => setPage("styles");
    window.addEventListener(STYLE_FILES_EVENT, open);
    return () => window.removeEventListener(STYLE_FILES_EVENT, open);
  }, [setPage]);

  /** ☰ → Open a file… (plan 35 §1.1): the system's Open dialog (data files first, then what the
   * plugins' readers open), then the file in Explore, as a double-click on it opens it: a file in
   * your folders as from the Library, one outside them as from the file system, one only a
   * plugin's reader opens by that reader. Without a dialog here (501), a box for its path. */
  const [openAsk, setOpenAsk] = useState<ConfirmRequest | null>(null);    // its path box, on every page
  const openFiles = async () => {
    const show = async (path: string) => {
      // a file only a plugin's reader opens is known as one once the plugins are read (just after
      // the page loads): else it would go to Figure as an image
      if (pluginsNow().revision < 0) await readPlugins();
      setDrawerOpen(false);
      openExplore([path], true);
    };
    try {
      const saying = window.setTimeout(() => toast("The Open dialog is open (it may be behind this browser window).", "info"), 1500);
      const r = await api.pickOpenFile().finally(() => window.clearTimeout(saying));
      if (r.path) await show(r.path);
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 501)) return void toast((e as Error).message, "error");
      setOpenAsk({
        title: "Open a file",
        text: `${(e as Error).message[0].toUpperCase()}${(e as Error).message.slice(1)}: it opens in Explore.`,
        action: "Open",
        input: { value: "", check: (v) => (v.trim() ? null : "Type the file's path.") },
        onConfirm: async (v) => show((await api.open(v.trim())).path),
      });
    }
  };

  // new files shown in the Library (a conversion's message): found by their names
  useEffect(() => {
    const on = (e: Event) => {
      const names = (e as CustomEvent<string[]>).detail.slice(0, 20).map((p) => `"${baseName(p)}"`);
      setLibraryQuery((old) => ({ ...old, q: `name:${names.join(",")}` }));
      setPage("library");
    };
    window.addEventListener(SHOW_IN_LIBRARY, on);
    return () => window.removeEventListener(SHOW_IN_LIBRARY, on);
  }, []);

  // the keys given to plugins' functions work on the page shown (plan 35 §1; KeyboardShortcuts.tsx)
  usePluginKeys(page, page === "explore" ? exploreActive : page === "figure" ? active : filesPage ? pageActive[filesPage.key] ?? null : null);

  // A plugin's page in the top bar (plan 35 §3.2): a work page in the left group after Figure, a
  // settings-like page in the right group after Language modules; the tooltip says whose it is.
  const workPages = myPages.filter((p) => p.part.kind === "work");
  const settingsPages = myPages.filter((p) => p.part.kind !== "work");
  const pageButton = (p: PluginPage) => (
    <button key={p.key} aria-current={page === p.key ? "page" : undefined} className={page === p.key ? "active" : ""} title={`A page of ${p.plugin.name}`} onClick={() => goTo(p.key as PluginKey)}>
      {p.part.title}
    </button>
  );

  // Where the bar has no room (measured: it depends on the plugins' pages and their names, F-3200), the
  // plugins' pages fold into a ⋯ menu first, then the name and the spaces (.compact), then the settings pages and Help too (21.5j: no sideways
  // scroll). Library, Explore and Figure never fold (plan 35 §3.2).
  const topbar = useRef<HTMLElement>(null);
  const folded = useFoldLevel(topbar, 3, [...myPages.map((p) => p.part.title), state?.platform ?? "", pageMe?.number ?? ""].join("|"));
  const narrowBar = folded === 3;
  const [topMenu, setTopMenu] = useState<MenuAt | null>(null);
  const topMenuItems: MenuEntry[] = [
    ...(narrowBar ? SETTINGS_PAGES.map(([p, label]) => ({ label: page === p ? `${label} (shown)` : label, onClick: () => goTo(p) })) : []),
    ...(narrowBar && myPages.length ? ["-" as const] : []),
    ...myPages.map((p) => ({ label: page === p.key ? `${p.part.title} (shown)` : p.part.title, title: `A page of ${p.plugin.name}`, onClick: () => goTo(p.key as PluginKey) })),
    ...(narrowBar ? (["-", { label: "Help", title: "Open the documentation (works offline)", onClick: () => void window.open(docsUrl(), "_blank", "noopener") }] as MenuEntry[]) : []),
  ];

  // The ⚙ choices show at once; the viewer's answer (or a refusal, with the old value) follows.
  const setTheme = async (theme: Theme) => {
    applyTheme(theme); // the other pages follow when the viewer tells them
    setState((s) => s && { ...s, theme });
    try {
      setState(await api.setTheme(theme));
    } catch (e) {
      toast((e as Error).message, "error");
      await refreshState();
    }
  };

  const setOpenFilesIn = async (where: OpenFilesIn) => {
    setState((s) => s && { ...s, open_files_in: where });
    try {
      setState(await api.setOpenFilesIn(where));
      toast(where === "viewer" ? "Files opened from Explorer / Finder now open in this viewer." : "Files opened from Explorer / Finder now open in new pages.");
    } catch (e) {
      toast((e as Error).message, "error");
      await refreshState();
    }
  };

  const setLibraryReadHeaders = async (on: boolean) => {
    setState((s) => s && { ...s, library: { ...s.library, read_headers: on } });
    try {
      setState(await api.setLibrary({ read_headers: on }));
      toast(on ? "The Library now reads each data file's details." : "The Library now lists names, sizes and file dates only.");
    } catch (e) {
      toast((e as Error).message, "error");
      await refreshState();
    }
  };

  const setOpenDataIn = async (where: OpenDataIn) => {
    setState((s) => s && { ...s, open_data_in: where });
    try {
      setState(await api.setOpenDataIn(where));
      toast(`Data files opened from Explorer / Finder now open in ${where === "explore" ? "Explore" : "Figure"}.`);
    } catch (e) {
      toast((e as Error).message, "error");
      await refreshState();
    }
  };

  /** The list of all Explore tabs (show one) and Close all: the ⋯ button and a right-click on
   * the empty part of the tab bar. */
  const showExploreList = (x: number, y: number) =>
    setExploreList({
      x,
      y,
      items: [
        ...exploreTabs.map((t) => ({
          label: `${t.path === exploreActive ? "✓ " : " "}${exploreTabText[t.path] ?? baseName(t.path)}`,
          onClick: () => setExploreActive(t.path),
        })),
        "-" as const,
        { label: "Close all", onClick: () => closeExplore(exploreTabs.map((t) => t.path)) },
      ],
    });

  // The Explore tab menu: this tab, all tabs, and its file.
  const exploreMenuShown = useMemo<MenuAt | null>(() => {
    if (!exploreMenu) return null;
    const { path } = exploreMenu;
    const all = exploreTabs.map((t) => t.path);
    const items: MenuEntry[] = [
      { label: "Close", onClick: () => closeExplore([path]) },
      { label: "Close others", onClick: () => closeExplore(all.filter((p) => p !== path)), disabled: all.length < 2 },
      { label: "Close all", onClick: () => closeExplore(all) },
      "-",
      { label: "Open in Figure", onClick: () => openIn(path, "figure"), disabled: notInFigure(path) !== null, title: notInFigure(path) ?? undefined },
      ...openInPageEntries(path, openIn),
      {
        label: "Open in a new page",
        onClick: () => void openNewPage(viewerUrl({ open: path, in: "explore" })).then((ok) => ok || toast(BLOCKED_PAGE, "error")),
      },
      "-",
      ...fileEntries(path, state?.platform ?? "", toast, () => setConfirm(renameRequest(path, (n) => fileRenamed(path, n), toast))),
    ];
    return { x: exploreMenu.x, y: exploreMenu.y, items };
  }, [exploreMenu, exploreTabs, closeExplore, openIn, state?.platform, toast, fileRenamed]);

  // the first start: only its questions, and nothing else starts (no folder is read) until they are answered
  if (state && firstStartNeeded(state) === "all") {
    return (
      <div className="app">
        <FirstStart state={state} onSettings={setState} />
      </div>
    );
  }

  if (fatal) {
    return (
      <div className="fatal">
        <h1>LBD Viewer</h1>
        <p>{fatal}</p>
      </div>
    );
  }

  return (
    <MeasurementsContext.Provider value={state?.measurements ?? DEFAULT_MEASUREMENTS}>
    <div className={stopped ? "app viewer-stopped" : "app"} {...(stopped ? READ_ONLY : {})}>
      {stopped && <StoppedBanner text={stopped} />}
      <header className={folded >= 2 ? "topbar compact" : "topbar"} ref={topbar}>
        <AppMenu onPage={(p) => goTo(p as Page)} onSettings={(s) => openSettings(s as SettingsSection)} onOpenFile={() => void openFiles()} docsUrl={docsUrl()} />
        <div className="brand">
          <span className="logo" aria-hidden>
            <svg viewBox="0 0 32 32" width="20" height="20">
              <rect width="32" height="32" rx="6" fill="var(--accent)" />
              <path d="M6 22 L12 14 L17 18 L26 8" stroke="white" strokeWidth="3" fill="none" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </span>
          <span className="brand-name">LBD Viewer</span>
          {pageMe && (
            <span className="page-badge" title="This page's number among the viewer's open pages (for Move to)">
              Page {pageMe.number}
            </span>
          )}
        </div>
        <nav className="pages" role="tablist" aria-label="Workspaces">
          {(
            [
              ["library", "Library", "Find files: folders, contents"],
              ["explore", "Explore", "Look at data: zoom, read values"],
              ["figure", "Figure", "Make figures: styles, export"],
            ] as [Page, string, string][]
          ).map(([p, label, title]) => (
            <button key={p} role="tab" aria-selected={page === p} className={page === p ? "active" : ""} title={title} onClick={() => goTo(p)}>
              {label}
            </button>
          ))}
        </nav>
        {/* the plugins' work pages after Figure, behind a thin line (plan 35 §3.2); without room in ⋯ */}
        {folded === 0 && workPages.length > 0 && (
          <>
            <span className="pages-sep" aria-hidden />
            <nav className="pages plugin-pages" aria-label="Plugin pages">
              {workPages.map((p) => pageButton(p))}
            </nav>
          </>
        )}
        <nav className="pages secondary" aria-label="Settings pages">
          {!narrowBar &&
            SETTINGS_PAGES.map(([p, label]) => (
              <button key={p} aria-current={page === p ? "page" : undefined} className={page === p ? "active" : ""} onClick={() => goTo(p)}>
                {label}
              </button>
            ))}
          {/* the plugins' settings-like pages, after LBD's, behind a thin line (plan 35 §3.2) */}
          {folded === 0 && settingsPages.length > 0 && <span className="pages-sep" aria-hidden />}
          {folded === 0 && settingsPages.map((p) => pageButton(p))}
          {(narrowBar || (folded > 0 && myPages.length > 0)) && (
            <button
              className={"top-more" + ((narrowBar && (page === "styles" || page === "sdk")) || pluginPage ? " active" : "")}
              aria-label="More pages"
              title={[...(narrowBar ? ["Styles", "Language modules"] : []), ...(myPages.length ? ["the plugins' pages"] : []), ...(narrowBar ? ["Help"] : [])].join(", ").replace(/^./, (c) => c.toUpperCase())}
              aria-haspopup="menu"
              aria-expanded={topMenu !== null}
              onClick={(e) => setTopMenu(topMenu ? null : menuAt(e, topMenuItems))}
            >
              <Icon name="more" />
            </button>
          )}
        </nav>
        {/* drawn from the pages now: a plugin page that comes or goes while it is open shows */}
        {topMenu && <ContextMenu menu={{ ...topMenu, items: topMenuItems }} onClose={() => setTopMenu(null)} />}
        {state && (
          <div className="settings">
            <button className="icon" title={`Settings (${state.platform === "darwin" ? "⌘," : "Ctrl+,"})`} aria-label="Settings" aria-haspopup="dialog" aria-expanded={settingsSection !== null} onClick={() => openSettings()}>
              ⚙
            </button>
            {settingsSection && (
              <SettingsDialog
                state={state}
                section={settingsSection}
                onSection={setSettingsSection}
                onClose={closeSettings}
                onSettings={setState}
                setTheme={setTheme}
                setOpenFilesIn={setOpenFilesIn}
                setOpenDataIn={setOpenDataIn}
                setReadHeaders={setLibraryReadHeaders}
              />
            )}
            <UpdateReminder onOpenAbout={() => openSettings("about")} />
            {firstStartNeeded(state) && <FirstStart state={state} onSettings={setState} />}
          </div>
        )}
        {!narrowBar && (
          <a className="help-button" href={docsUrl()} target="_blank" rel="noopener" title="Open the documentation (works offline)">
            Help
          </a>
        )}
      </header>

      {/* Work pages between their bars (ActivityBar.tsx): the Library, and Explore and Figure (one
          .page, kept while hidden: it holds their tabs and the Files sidebar they share). */}
      <div
        ref={frameRef}
        className={"work-frame" + (leftItems.length ? " has-left-bar" : "") + (rightItems.length ? " has-right-bar" : "")}
        hidden={!isWork}
      >
      {leftItems.length > 0 && (
        <ActivityBar side="left" items={leftItems} open={leftPluginView ? leftPluginView.key : sidebarShown ? "files" : null} onOpen={openLeft} />
      )}
      {leftPluginView && (
        <SideView
          side="left"
          title={leftPluginView.view.title}
          plugin={leftPluginView.plugin}
          place={leftPlace}
          pin={drawerMode ? undefined : <PinButton place={leftPlace} what={leftPluginView.view.title} onChange={(p) => setViewPlace(leftPluginView.key, p)} />}
          onClose={closeLeftView}
          container={frameRef}
        >
          <PluginViewBody plugin={leftPluginView.plugin} view={leftPluginView.view} />
        </SideView>
      )}
      {leftPluginView && leftPlace === "float" && <SideBackdrop onClose={closeLeftView} />}
      {page === "library" && state && (
        <LibraryPage
          state={state}
          query={libraryQuery}
          onQuery={setLibraryQuery}
          selected={libraryPath}
          onSelect={setLibraryPath}
          onRootsChanged={(roots, kinds) => setState({ ...state, roots, ...(kinds ? { folder_kinds: kinds } : {}) })}
          onLibrarySettings={setState}
          onOpenIn={openIn}
          onOpenInNewBrowserTab={openInNewBrowserTab}
          onRenamed={fileRenamed}
          onDeleted={(path) => {
            closeExplore([path]);
            closeTabs([path]);
            setLibraryPath((a) => (a === path ? null : a));
          }}
        />
      )}
      <div
        className={"page" + (filesFloat ? " drawer-mode" : sidebarShown ? "" : " no-folders")}
        hidden={!hasFiles}
        ref={pageRef}
        style={{ "--sidebar-width": `${sidebarWidth}px` } as CSSProperties}
      >
        {filesFloat && sidebarShown && <div className="drawer-backdrop" onClick={() => setDrawerOpen(false)} aria-hidden="true" />}
        <aside className="sidebar" ref={sidebarRef} hidden={!sidebarShown}>
          {state && (
            <FilesSidebar
              hideButton={
                <>
                  {!drawerMode && <PinButton place={filesView === "over" ? "float" : "push"} what="Files" onChange={(p) => void setFilesPlace(p)} />}
                  <SidebarToggle open onToggle={toggleFolders} what="Files" />
                </>
              }
              onSettings={setState}
              workspace={page === "explore" ? "explore" : "figure"}
              kinds={filesPage?.part.file_kinds}
              filesList={filesPage?.part.files_list}
              emptyFolders={filesPage?.part.empty_folders}
              onFilesSettings={() => openSettings("sidebar")}
              state={state}
              query={libraryQuery}
              scope={filesPage ? (pageScopes[filesPage.key] ?? filesPage.part.files_list ?? "library") : sidebarScope}
              onScope={filesPage ? (s) => setPageScopes((m) => ({ ...m, [filesPage.key]: s })) : setSidebarScope}
              recent={filesPage ? (pageRecent[filesPage.key] ?? []).filter((p) => pageLists(filesPage.part, p)) : recent}
              activePath={filesPage ? (pageActive[filesPage.key] ?? null) : page === "explore" ? exploreActive : active}
              onSelect={
                filesPage ? (path) => void openPageTab(filesPage.key as PluginKey, path, false) : page === "explore" ? (path) => openExplore([path], false) : selectFile
              }
              onOpen={(path) => {
                if (filesPage) void openPageTab(filesPage.key as PluginKey, path, true);
                else if (page === "explore") openExplore([path], true);
                else openFile(path);
                setDrawerOpen(false); // kept open as a tab: the drawer has done its job
              }}
              onEditInLibrary={() => setPage("library")}
              onOpenInNewBrowserTab={openInNewBrowserTab}
              onRenamed={fileRenamed}
              onDeleted={(path) => {
                closeExplore([path]);
                closeTabs([path]);
                dropPageTabs([path]);
              }}
              onOpenIn={openIn}
            />
          )}
        </aside>
        {sidebarShown && !filesFloat && (
          <div
            className="sidebar-handle"
            aria-label="Width of the Files sidebar"
            title="Drag to change the width · Double-click: fit the longest name"
            {...sidebar.handle}
          />
        )}
        <main className="main" hidden={page !== "explore"}>
          <div
            className="tabbar"
            onContextMenu={(e) => {
              // the empty part of the bar (a tab has its own menu): all tabs, Close all
              if (!exploreTabs.length || (e.target as HTMLElement).closest(".tab")) return;
              e.preventDefault();
              showExploreList(e.clientX, e.clientY);
            }}
          >
            <div className="tabs" role="tablist" aria-label="Files in Explore" ref={exploreStrip}
                 onKeyDown={(e) => {
                   // one Tab stop for the strip: ← → move between the tabs
                   if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
                   const i = exploreTabs.findIndex((t) => t.path === exploreActive);
                   const next = exploreTabs[(i + (e.key === "ArrowRight" ? 1 : -1) + exploreTabs.length) % exploreTabs.length];
                   if (next) {
                     setExploreActive(next.path);
                     e.preventDefault();
                     window.setTimeout(() => exploreStrip.current?.querySelector<HTMLElement>(".tab.active .tab-label")?.focus(), 0);
                   }
                 }}>
              {exploreTabs.map((t) => (
                <div
                  key={t.path}
                  data-file={baseName(t.path)}
                  className={"tab" + (t.path === exploreActive ? " active" : "") + (t.pinned ? "" : " preview")}
                  title={`${exploreTitles[t.path] ? `${exploreTitles[t.path]}\n` : ""}${t.path}${t.pinned ? "" : "\nPreview: double-click to keep it open"}\nRight-click: close, open in Figure`}
                  onContextMenu={(e) => {
                    e.preventDefault();
                    setExploreMenu({ ...menuAt(e, []), path: t.path });
                  }}
                >
                  <button
                    role="tab"
                    aria-selected={t.path === exploreActive}
                    tabIndex={t.path === exploreActive ? 0 : -1}
                    className="tab-label"
                    onClick={() => setExploreActive(t.path)}
                    onDoubleClick={() => openExplore([t.path], true)}
                  >
                    {measuredMark(t.path)}
                    {exploreTabText[t.path]}
                  </button>
                  <button className="tab-close" tabIndex={-1} aria-label={`Close ${baseName(t.path)}`} title="Close this tab" onClick={() => closeExplore([t.path])}>
                    <Icon name="close" />
                  </button>
                </div>
              ))}
            </div>
            {exploreTabs.length > 0 && (
              <button
                className="tabs-more"
                title="All tabs: show one, close all"
                aria-label="All Explore tabs"
                aria-haspopup="menu"
                onClick={(e) => {
                  const r = e.currentTarget.getBoundingClientRect();
                  showExploreList(r.right - 260, r.bottom);
                }}
              >
                <Icon name="more" />
              </button>
            )}
          </div>
          {exploreList && <ContextMenu menu={exploreList} onClose={() => setExploreList(null)} />}
          {exploreMenuShown && <ContextMenu menu={exploreMenuShown} onClose={() => setExploreMenu(null)} />}
          {exploreTabs.length === 0 && <EmptyMain hasRoots={!!state?.roots.length} where="explore" onShowFiles={sidebarShown ? undefined : toggleFolders} />}
          {exploreTabs.map((t) => (
            <div key={t.path} className="tab-body" hidden={t.path !== exploreActive}>
              {/* a plugin's part in a hidden tab asks its plugin nothing (plan 30d review) */}
              <PartShown.Provider value={page === "explore" && t.path === exploreActive}>
              <ExploreTab
                path={t.path}
                onTitle={(title) => setExploreTitles((old) => (old[t.path] === title ? old : { ...old, [t.path]: title }))}
                onOpenInFigure={(handover) => openIn(t.path, "figure", handover)}
                onError={(m) => toast(m, "error")}
                onMenu={(e) => {
                  e.preventDefault();
                  setExploreMenu({ ...menuAt(e, []), path: t.path });
                }}
              />
              </PartShown.Provider>
            </div>
          ))}
        </main>
        <main className="main" hidden={page !== "figure"}>
          {/* The open-files bar. Right-click on a tab: that tab's menu; anywhere else on the bar,
              or the ⋯ button (always visible, outside the part that scrolls): the menu for all tabs. */}
          <FileTabStrip
            tabs={tabs}
            active={active}
            selected={selected}
            locks={locks}
            texts={figureTabText}
            titles={figureTitles}
            stripRef={figureStrip}
            onClick={clickTab}
            onKeep={openFile}
            onClose={(path) => askCloseTabs([path])}
            onMenu={openTabMenu}
          />
          {tabMenuShown && <ContextMenu menu={tabMenuShown} onClose={closeTabMenu} />}
          {confirm && <ConfirmDialog request={confirm} onClose={() => setConfirm(null)} />}
          {tabs.length === 0 && <EmptyMain hasRoots={!!state?.roots.length} where="figure" onShowFiles={sidebarShown ? undefined : toggleFolders} />}
          {state &&
            tabs.map((t) => (
              <div key={t.id} className="tab-body" hidden={t.path !== active}>
                <PartShown.Provider value={page === "figure" && t.path === active}>
                {fileKind(t.path) === "image" ? (
                  <ImageView path={t.path} onError={(m) => toast(m, "error")} />
                ) : fileKind(t.path) === "style" ? (
                  <StyleFileView
                    path={t.path}
                    previewPath={tabs.find((x) => fileKind(x.path) === "lbd" && !isLive(x.path))?.path ?? null}
                    onImported={async () => {
                      await refreshState();
                      setStyleRevision((n) => n + 1);
                    }}
                    onError={(m) => toast(m, "error")}
                  />
                ) : (
                  <FileView
                    key={figureStarts[t.path] ?? 0}
                    path={t.path}
                    plotted={t.pinned}
                    onPlot={() => openFile(t.path)}
                    styles={state.styles}
                    defaultStyle={state.default_style}
                    styleRevision={styleRevision}
                    onError={(m) => toast(m, "error")}
                    initialState={initialStates.current.get(t.path)}
                    handed={handed[t.path]}
                    onStateChange={(s) => tabStates.current.set(t.path, s)}
                    onMenu={(e) => openTabMenu(e, t.path)}
                    locked={locks.get(t.path)?.reason ?? null}
                    onOpenInExplore={() => openIn(t.path, "explore")}
                  />
                )}
                </PartShown.Provider>
              </div>
            ))}
        </main>
        {filesPage && (
          <main className="main" key={filesPage.key}>
            <FileTabStrip
              tabs={pageTabs[filesPage.key] ?? []}
              active={pageActive[filesPage.key] ?? null}
              selected={pageSelection.selected}
              locks={locks}
              texts={pageTabText}
              titles={pageTitles}
              label={`Files in ${filesPage.part.title}`}
              stripRef={pageStrip}
              onClick={(e, path) =>
                pageSelection.click(e, path, (pageTabs[filesPage.key] ?? []).map((t) => t.path), pageActive[filesPage.key] ?? null, (p) =>
                  setPageActive((a) => ({ ...a, [filesPage.key]: p })),
                )
              }
              onKeep={(path) => void openPageTab(filesPage.key as PluginKey, path, true)}
              onClose={(path) => void closePageTabs(filesPage.key, [path])}
              onMenu={(e, path) => {
                e.preventDefault();
                e.stopPropagation();
                setPageMenu({ ...menuAt(e, []), key: filesPage.key, path, pages: otherPagesRef.current });
              }}
            />
            {pageMenuShown && <ContextMenu menu={pageMenuShown} onClose={() => setPageMenu(null)} />}
            {!(pageTabs[filesPage.key]?.length) ? (
              <PluginPageBody page={filesPage} file={null} onShowFiles={sidebarShown ? undefined : toggleFolders} />
            ) : (
              <PluginPageBody page={filesPage} file={pageActive[filesPage.key] ?? null} />
            )}
          </main>
        )}
      </div>
      {pluginPage && !filesPage && pluginPage.part.kind === "work" && (
        <div className="page single plugin-page">
          <PluginPageBody page={pluginPage} file={null} />
        </div>
      )}
      {/* the right bar: plugins' views only, always floating over the page (plan 30 §3b 3a.6);
          the Inspector of Explore and Figure then sits just inside its icons */}
      {rightPluginView && <SideBackdrop onClose={closeRightView} />}
      {rightPluginView && (
        <SideView side="right" title={rightPluginView.view.title} plugin={rightPluginView.plugin} place="float" onClose={closeRightView} container={frameRef}>
          <PluginViewBody plugin={rightPluginView.plugin} view={rightPluginView.view} />
        </SideView>
      )}
      {rightItems.length > 0 && <ActivityBar side="right" items={rightItems} open={rightPluginView ? rightPluginView.key : null} onOpen={setRightView} />}
      </div>

      {page === "styles" && state && (
        <div className="page single">
          <StylesPage
            previewPath={
              tabs.find((t) => t.path === active && fileKind(t.path) === "lbd" && !isLive(t.path))?.path ??
              tabs.find((t) => fileKind(t.path) === "lbd" && !isLive(t.path))?.path ??
              null
            }
            onChanged={async () => {
              await refreshState();
              setStyleRevision((n) => n + 1);
            }}
            styleRevision={styleRevision}
            leaveGuard={leaveGuard}
          />
        </div>
      )}
      {page === "sdk" && (
        <div className="page single">
          <SdkPage />
        </div>
      )}
      {pluginPage && pluginPage.part.kind === "settings" && (
        <div className="page single plugin-page">
          <PluginPageBody page={pluginPage} file={null} />
        </div>
      )}
      <StatusBar onPage={(p) => goTo(p as Page)} onLibrarySearch={(q) => {
        setLibraryQuery((old) => ({ ...old, q }));
        goTo("library");
      }} />
      <CrashQuestions />
      <KeyboardShortcutsHost />
      {openAsk && <ConfirmDialog request={openAsk} onClose={() => setOpenAsk(null)} />}
      {/* plan 35 §8: ☰ → Tools opens a window for the file open on the page; a file closed closes its windows */}
      <PluginWindows
        on={plugins.on}
        file={page === "explore" ? exploreActive : page === "figure" ? active : filesPage ? pageActive[filesPage.key] ?? null : null}
        files={[...exploreTabs, ...tabs, ...Object.values(pageTabs).flat()].map((t) => t.path)}
      />
      {handing && (
        <OpenInFigureDialog
          handover={handing.handover}
          unsaved={figureUnsaved(handing.path)}
          onCancel={() => setHanding(null)}
          onOpen={(spec) => {
            const { path, handover } = handing;
            setHanding(null);
            figureFrom(path, spec, handover.panel ? `Explore, ${handover.panel}` : "Explore");
          }}
        />
      )}
    </div>
    </MeasurementsContext.Provider>
  );
}

/** A plugin's view as an icon of a bar. */
function barItem(v: PluginView): BarItem {
  return { id: v.key, title: v.view.title, plugin: v.plugin, iconOf: v.view.icon ? { kind: "views", name: v.view.name } : null };
}

/** A plugin page's content: its own (`ui`, shown sandboxed) comes with a later part of plan 30;
 * until then LBD shows the page's frame, naming the page, its plugin and the file shown. */
/** A plugin's page: its title and the file open on it (a page with files), then the plugin's own
 *  screen, sandboxed (PluginScreen.tsx, plan 30e). */
function PluginPageBody({ page, file, onShowFiles }: { page: PluginPage; file: string | null; onShowFiles?: () => void }) {
  const lists = page.part.files;
  return (
    <div className="plugin-page-body">
      <div className="plugin-page-head">
        <h2>{page.part.title}</h2>
        {file ? (
          <span>
            Open here: <strong>{baseName(file)}</strong>
          </span>
        ) : lists ? (
          <>
            <span className="muted">No file open. Click a file in the Files sidebar to show it here, and double-click it to keep it open.</span>
            {onShowFiles && (
              <button className="primary" onClick={onShowFiles}>
                Show files
              </button>
            )}
          </>
        ) : null}
      </div>
      <PluginScreen plugin={page.plugin} part={page.part} file={file} />
    </div>
  );
}

function EmptyMain({ hasRoots, where, onShowFiles }: { hasRoots: boolean; where: "explore" | "figure"; onShowFiles?: () => void }) {
  return (
    <div className="empty">
      <h2>No file open</h2>
      {hasRoots ? (
        <>
          {where === "explore" ? (
            <p>Click a file in the Files sidebar to look at it, and double-click it to keep it open. Zoom with the wheel; click a point to read its value.</p>
          ) : (
            <p>Click a file in the Files sidebar to see what is inside it, and double-click it to plot it.</p>
          )}
          {onShowFiles && (
            <button className="primary" onClick={onShowFiles}>
              Show files
            </button>
          )}
        </>
      ) : (
        <p>
          Add a folder that contains <code>.lbd</code> files in the <strong>Library</strong> (<strong>+ Add folder</strong>). You can also
          double-click an <code>.lbd</code> file on your computer to open it here.
        </p>
      )}
    </div>
  );
}

/** "● " before the name of a file being measured (name.lbd.writing). */
function measuredMark(path: string) {
  return isLive(path) ? <MeasuredMark path={path} /> : null;
}

/** The dot follows the state the file's status line shows (F-1222: it stayed green after
 *  "Stopped before finishing"): green while measured, amber with no sign lately, red once stopped. */
function MeasuredMark({ path }: { path: string }) {
  const state = useLiveState(path);
  const [cls, words] =
    state === "stopped" ? ["stopped", "stopped before finishing"] : state === "silent" ? ["silent", "no sign lately"] : ["", "being measured"];
  return (
    <span className={"tab-measuring" + (cls ? ` ${cls}` : "")} title={words[0].toUpperCase() + words.slice(1)} aria-label={words}>
      ●{" "}
    </span>
  );
}


// ---- the viewer stopped under this page (F-409) ------------------------------------------------

const STOPPED_CSS = `
.viewer-stopped button, .viewer-stopped select, .viewer-stopped input[type="checkbox"],
.viewer-stopped input[type="radio"], .viewer-stopped input[type="range"], .viewer-stopped [role="tab"],
.viewer-stopped [role="button"], .viewer-stopped a { pointer-events: none; }
.viewer-stopped .stopped-banner, .viewer-stopped .stopped-banner * { pointer-events: auto; }
.stopped-banner { flex: none; display: flex; gap: 8px; align-items: baseline; flex-wrap: wrap;
  padding: 8px 12px; background: var(--danger-soft); color: var(--text); border-bottom: 1px solid var(--danger);
  font-size: 13px; line-height: 1.45; }
.stopped-banner strong { color: var(--danger); }
`;

/** Keys that change nothing: copying, selecting, moving around. Everything else is stopped. */
function readOnlyKey(e: KeyboardEvent): boolean {
  const k = e.key.toLowerCase();
  if ((e.ctrlKey || e.metaKey) && (k === "c" || k === "a" || k === "f")) return true;
  return ["arrowleft", "arrowright", "arrowup", "arrowdown", "home", "end", "pageup", "pagedown", "shift", "control",
    "meta", "alt", "tab"].includes(k);
}

function inBanner(e: SyntheticEvent): boolean {
  return (e.target as HTMLElement | null)?.closest?.(".stopped-banner") != null;
}

/** Handlers on the page while the viewer is stopped: it can be read and copied from, not changed. */
const READ_ONLY = {
  onClickCapture: (e: MouseEvent) => {
    if (!inBanner(e)) {
      e.preventDefault();
      e.stopPropagation();
    }
  },
  onKeyDownCapture: (e: KeyboardEvent) => {
    if (!readOnlyKey(e)) {
      e.preventDefault();
      e.stopPropagation();
    }
  },
  onBeforeInputCapture: (e: FormEvent) => e.preventDefault(),
  onPasteCapture: (e: ClipboardEvent) => e.preventDefault(),
  onCutCapture: (e: ClipboardEvent) => e.preventDefault(),
  onDropCapture: (e: DragEvent) => e.preventDefault(),
  onContextMenuCapture: (e: MouseEvent) => e.stopPropagation(), // the browser's own menu (Copy), not the page's
};

function StoppedBanner({ text }: { text: string }) {
  return (
    <div className="stopped-banner" role="alert">
      <style>{STOPPED_CSS}</style>
      <strong>{text}</strong>
      <span>
        Start it again (open a file, or run <code>lbd-view</code>): it opens in a new page. This page stays as it
        was, read-only, so you can still read and copy from it; nothing on disk was at risk.
      </span>
    </div>
  );
}
