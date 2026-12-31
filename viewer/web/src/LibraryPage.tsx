import { ConvertibleNote } from "./plugins/ConvertDialog";
import { PluginActionsBox } from "./plugins/ActionsRow";
import { setLibrarySelection, usePlugins } from "./plugins/plugins";
import type React from "react";
import { useAskFirst } from "./askFirst";
import { CSSProperties, Dispatch, KeyboardEvent, MouseEvent, ReactNode, SetStateAction, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import {
  api,
  ApiError,
  AppState,
  AttentionEntry,
  baseName,
  finishedName,
  isLive,
  isRescue,
  LIVE_FIGURE_TIP,
  FileInfo,
  formatBytes,
  LabelKind,
  LabelNode,
  LibraryColumn,
  LibraryFacets,
  LibraryFolder,
  LibraryQuery,
  LibraryRow,
  LibrarySettings,
  MissingLabels,
  RootSummary,
  Preview,
  PreviewMode,
  SameId,
  SearchParse,
  SearchPart,
} from "./api";
import { attentionText, BoxReading, choiceText, datesChosen, datesText, isInside, readBox, samePath, withChoice, withEdits, withoutPart, withPart, withValues } from "./searchText";
import { ChoiceKeys, choiceKeys, clickChoice } from "./listChoice";
import { SearchBox, SearchChips, TypedFilters } from "./SearchBox";
import { docsUrl } from "./help";
import { FileDetails, FileFacts } from "./FileView";
import { SortButtons } from "./SortButtons";
import { AwayNotice, LeftBehindNote, REMOVE_ROOT_EVENT, useFolderCheck, useLibraryAsk, WatchingNote } from "./LibraryCheck";
import { needsRepair, RepairButton } from "./repair";
import { LabelsEditor } from "./LabelsEditor";
import { ConfirmDialog, ConfirmRequest, ContextMenu, isMenuKey, MenuAt, menuAt, MenuEntry } from "./menu";
import { fileEntries } from "./fileActions";
import { useToast } from "./toast";
import { useFileActions } from "./libraryActions";
import { FileHead } from "./ui/FileHead";
import { PathLine } from "./ui/PathLine";
import { ColumnResizer, dragBorder } from "./ui/ColumnResizer";
import { FoldCount, FoldMark } from "./ui/Fold";
import { Note, Problem, Warning } from "./ui/messages";
import { FilterBox } from "./ui/FilterBox";
import ExportDialog from "./ExportDialog";
import { LabelChip } from "./LabelChip";
import { Setting } from "./settingsUi";
import { labelPath, shortLabel } from "./labelText";
import { whereItGoes } from "./labelPath";
import { newNotes, pluginCellText, pluginCellTip, pluginColumnTip, setPluginColumns, usePluginColumns } from "./pluginColumns";
import type { FolderKind, PluginColumn } from "./api";
import { changeKindRequest, FOLDER_KINDS, FolderAdd } from "./FolderAdd";
import { cellText, cellTip, chosenColumns as chosenColumnsOf, COLUMNS, createdText, dateZoneName, DEFAULT_COLUMNS, writtenText, gridTemplate, localTime, MIN_COL, shortDay, shortMoment, Widths } from "./libraryColumns";
import { borderMoved } from "./columnWidths";
import { columnWidthQuestion, reorder, useColumnMove } from "./columnDrag";
import { DRAWER_MEDIA, ONE_PANE_MEDIA, useMedia } from "./useMedia";
import { useFocusReturn, useFocusTrap } from "./overlay";
import { useResizable, widestContent } from "./resizable";
import { SidebarToggle } from "./SidebarToggle";
import { NO_FILTERS, useSearchParse } from "./libraryQuery";
import { keepFacets, keptFacets, placeKey, rememberedPlace, rememberedSize, rememberPlace, rememberSize } from "./libraryPlace";
import { MeasuringStatus } from "./MeasuringStatus";
import { useDiskVersion } from "./watch";
import { PAGE, useLibraryRows, useLibraryStatus } from "./libraryRows";
import { fileBeside, mainName, placeParts } from "./fileName";

/**
 * The Library workspace: every data file under the open folders, as one list (Labber's Log
 * Browser). Left: the open folders (with counts, and All folders) and a date tree; middle: the
 * list, with search, sortable columns and the keyboard; right: the selected file.
 *
 * The list comes from LBD's index of the files (library.py), never from walking the disk: a page of
 * rows at a time (only what is on screen, plus a margin), so thousands of files scroll smoothly.
 * The index checks the folders by itself; the page asks every 2 s whether it changed
 * (`generation`) and then shows the new rows, keeping the selection and the scroll position.
 *
 * Labels (plan 8b): a star, a project, users, tags and a comment per file, kept in a small file in
 * each folder (labels.py), never in the data file. Several files can be selected (Ctrl / Shift /
 * Ctrl+A) and labelled at once; Space stars them. Files that are the same measurement in two
 * places (copies) share their labels; copies that differ are explained in plain words, and the
 * user decides what they are.
 *
 * Previews (plan 8c): a picture of the selected file on the right, drawn by the server
 * (previews.py) as Explore first shows the file, or as chosen in Explore. While stepping with the
 * arrow keys, the rows near the selection are drawn ahead. The list can show pictures instead of
 * rows ("Pictures"): the same files, selection and keys, as a grid.
 */

interface Props {
  state: AppState;
  /** this browser tab's Library filters (App keeps them: the Files sidebar shows the same list) */
  query: LibraryQuery;
  onQuery: Dispatch<SetStateAction<LibraryQuery>>;
  selected: string | null;
  onSelect: (path: string | null) => void;
  onRootsChanged: (roots: string[], kinds?: Record<string, FolderKind>) => void;
  onLibrarySettings: (s: AppState) => void;
  onOpenIn: (path: string, where: string) => void;
  onOpenInNewBrowserTab: (path: string) => void;
  onRenamed: (oldPath: string, newPath: string) => void;
  onDeleted: (path: string) => void;
}

const ROW_H = 28; // px: every row has this height (the list is windowed)
const CARD_W = 220, CARD_MIN = 180, CARD_BASE = 188, CARD_LINE = 18; // px: a picture of the picture view with its name (at least this wide), and each line under it
const NEAR = 5; // rows above and below the selection whose previews are drawn ahead
const DOUBLE_CLICK_MS = 400; // one pane: the selected file opens over the list this long after a click (F-1801)
// month names: the date tree's months (its entries are still written year-month-day in the search)
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
// Whether this browser tab shows the Library's filters in a wide window.
const FILTERS_KEY = "lbd-library-filters-shown";
const HELP_COPIES = docsUrl("viewer/library.html", "copies-and-the-same-measurement");
const CONFLICT_TIP = "Looks like a copy of another file, but the two differ — click for details";
const UNREADABLE_TIP = "This file can't be read, so it can't be opened: see why below";


/** "newest first", "A to Z", "largest first" …: a sort's order in words. */
/** A column the list shows: one of LBD's, or one from a plugin (plan 30e, 3d: `plugin` set). */
type ShownColumn = { id: string; title: string; width: string; min: number; plugin?: PluginColumn };

function orderWords(sort: string, order: "asc" | "desc"): string {
  if (sort === "date" || sort === "modified") return order === "desc" ? "newest first" : "oldest first";
  if (sort === "size" || sort === "sweep" || sort === "copies") return order === "desc" ? "largest first" : "smallest first";
  if (sort === "star") return order === "desc" ? "starred first" : "starred last";
  return order === "asc" ? "A to Z" : "Z to A";
}

/** The path of the first folder in the trees for which `same` holds. */
function findPath(trees: LibraryFolder[], same: (path: string) => boolean): string | null {
  for (const t of trees) {
    if (same(t.path)) return t.path;
    const inner = findPath(t.children, same);
    if (inner) return inner;
  }
  return null;
}

function findFolder(trees: LibraryFolder[], path: string): LibraryFolder | null {
  for (const t of trees) {
    if (t.path === path) return t;
    const inner = findFolder(t.children, path);
    if (inner) return inner;
  }
  return null;
}

/** The id in a search (a whole one, also inside a pasted line, or its start or end), lower case, or null. */
function idInSearch(q: string): string | null {
  const text = q.toLowerCase();
  const whole = /\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b/.exec(text);
  if (whole) return whole[0];
  return /^[0-9a-f]{8}[0-9a-f-]*$/.test(text.trim()) ? text.trim() : null;
}

/** Whether an id is the one searched for (its start or end: the server's rule). */
function idIs(id: string | null | undefined, searched: string): boolean {
  return !!id && (id.startsWith(searched) || id.endsWith(searched));
}

/** Found through its parent's id: the file searched for is the one it was made from. */
function madeFromSearched(r: LibraryRow, q: string): boolean {
  const id = idInSearch(q);
  return !!id && idIs(r.parent_id, id) && !idIs(r.id, id);
}

const MOST_ROWS = 1000; // the server's most in one answer
const MOST_PATHS = 16000; // characters of paths in one request's address

/** The rows of these files, among those `query` finds: asked for in parts, so that thousands of
 *  paths don't make an address too long to send. */
async function rowsOf(query: LibraryQuery, paths: string[]): Promise<LibraryRow[]> {
  const out: LibraryRow[] = [];
  for (let from = 0, to = 0; from < paths.length; from = to) {
    for (let size = 0; to < paths.length && to - from < MOST_ROWS; to++) {
      size += encodeURIComponent(paths[to]).length;
      if (size > MOST_PATHS && to > from) break;
    }
    const part = paths.slice(from, to);
    out.push(...(await api.libraryList(query, 0, part.length, part)).rows);
  }
  return out;
}

export default function LibraryPage(props: Props) {
  const { state, query: asked, onQuery, selected, onSelect, onRootsChanged, onLibrarySettings, onOpenIn, onOpenInNewBrowserTab, onRenamed, onDeleted } = props;
  const toast = useToast();
  const settings: LibrarySettings = state.library;
  // the filters on the left: a column of their own in a wide window (it can be hidden, per
  // browser tab), else a drawer over the list; in a narrow window, one pane at a time
  const drawerMode = useMedia(DRAWER_MEDIA);
  const onePane = useMedia(ONE_PANE_MEDIA);
  const [filtersDocked, setFiltersDocked] = useState(() => {
    try {
      return sessionStorage.getItem(FILTERS_KEY) !== "no";
    } catch {
      return true;
    }
  });
  const [filtersOpen, setFiltersOpen] = useState(false); // the drawer
  useEffect(() => setFiltersOpen(false), [drawerMode]);
  const filtersShown = drawerMode ? filtersOpen : filtersDocked;
  const detailPane = useRef<HTMLElement>(null);
  // the widths of the filters and of the selected file: dragged at their edges, remembered
  const pageRef = useRef<HTMLDivElement>(null);
  const filtersPane = useRef<HTMLElement>(null);
  const filtersWidth = useResizable({
    key: "lbd-library-filters-width",
    initial: 250,
    min: 180,
    maxShare: 0.4,
    container: pageRef,
    fit: () => widestContent(filtersPane.current, ".library-folder .folder-name", 56),
  });
  const detailWidth = useResizable({
    key: "lbd-library-detail-width",
    // a laptop's window (1366 px, or less at 125 % / 150 %): less for the file, so the list keeps
    // Name, Date and Sweep size (F-1215)
    initial: () => Math.round(window.innerWidth * (window.innerWidth < 1400 ? 0.3 : 0.38)),
    min: 300,
    maxShare: 0.7,
    side: "right",
    container: pageRef,
  });
  const toggleFilters = () => {
    if (drawerMode) setFiltersOpen((o) => !o);
    else
      setFiltersDocked((d) => {
        try {
          sessionStorage.setItem(FILTERS_KEY, d ? "no" : "yes");
        } catch {
          /* storage unavailable: not remembered */
        }
        return !d;
      });
  };
  // one pane at a time: the selected file shows over the list until ← Back (or Esc)
  const [detailOpen, setDetailOpen] = useState(false);
  // closed (Esc, a click beside it, ← Back): the focus goes back to what opened it (F-1903)
  useFocusReturn(filtersPane, drawerMode && filtersOpen);
  useFocusTrap(filtersPane, drawerMode && filtersOpen);        // open: Tab stays in it (F-1910)
  useFocusReturn(detailPane, onePane && detailOpen);
  useEffect(() => {
    if (!filtersOpen && !(onePane && detailOpen)) return;
    const onKey = (e: globalThis.KeyboardEvent) => {
      // an Esc a menu or pop-up inside already used closes only that (F-1903)
      if (e.key !== "Escape" || e.defaultPrevented) return;
      if (filtersOpen) setFiltersOpen(false);
      else setDetailOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [filtersOpen, onePane, detailOpen]);
  const chosenColumns: ShownColumn[] = chosenColumnsOf(settings.columns);
  // the columns from plugins (plan 30e, 3d): after LBD's own, kept in their own setting
  const pluginCols = usePluginColumns();
  const pluginShown: ShownColumn[] = pluginCols.shown.map((c) => ({ id: c.id, title: c.title, width: "minmax(80px, 1fr)", min: 80, plugin: c }));
  useEffect(() => {
    for (const n of newNotes(pluginCols)) toast(n, "warning");
  }, [pluginCols, toast]);
  // a list sorted by a plugin's column that isn't shown now (its plugin off): by date meanwhile
  const query: LibraryQuery =
    pluginCols.loaded && asked.sort.startsWith("plugins.") && !pluginCols.shown.some((c) => c.id === asked.sort) ? { ...asked, sort: "date", order: "desc" } : asked;
  // widths dragged at the titles' edges: shown at once, saved when the mouse is let go
  const [liveWidths, setLiveWidths] = useState<Widths | null>(null);
  const savedPluginWidths: Widths = Object.fromEntries(pluginCols.shown.filter((c) => c.width).map((c) => [c.id, c.width!]));
  const widths: Widths = liveWidths ?? { ...(settings.column_widths ?? {}), ...savedPluginWidths };
  useEffect(() => setLiveWidths(null), [settings.column_widths, pluginCols]);

  // ---- what is listed
  // the filters belong to this browser tab (App): the Files sidebar lists the same files
  // one search state, the text (plan 22.4): the left boxes write their parts into it and show the
  // parts typed the way they write them (searchText.ts); the server reads it (search.py)
  const { q, sort, order } = query;
  const patch = (p: Partial<LibraryQuery>) => onQuery((old) => ({ ...old, ...p }));
  const setQ = (v: string) => patch({ q: v });
  /** every filter off (the sort stays) */
  const clearAll = () => {
    setTyped("");
    onQuery((old) => ({ ...NO_FILTERS, sort: old.sort, order: old.order }));
  };
  const [typed, setTyped] = useState(q); // the search box; `q` follows it a moment after typing stops
  const typedNow = useRef(typed);
  typedNow.current = typed;
  useEffect(() => {
    const id = window.setTimeout(() => typed.trim() !== q && setQ(typed.trim()), 200);
    return () => window.clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [typed]);
  useEffect(() => {
    // the search changed elsewhere (a box, a chip's ×, another page's filters): show it in the box
    setTyped((t) => (t.trim() === q ? t : q));
  }, [q]);
  const queryKey = JSON.stringify(query);
  const { parsed, error: parseError } = useSearchParse(q);
  const parse = parsed?.text === q ? parsed.parse : null; // (null while the new text is being read)
  const shownParse = parsed?.parse ?? null; // what the boxes show: the last answer until the new one comes
  /** Change the search as a box or a chip does: `change` gets the text in the box now (also words
   *  typed a moment ago) with its parts, and gives the new text. */
  const editSearch = async (change: (text: string, parts: SearchParse) => string) => {
    const text = typedNow.current.trim();
    try {
      const parts = parsed?.text === text ? parsed.parse : await api.libraryParse(text);
      const next = change(text, parts).trim();
      setTyped(next);
      setQ(next);
    } catch (e) {
      toast(`The search couldn't be changed: ${(e as Error).message}`, "error");
    }
  };
  const windows = state.platform === "win32";
  const boxes = {
    project: readBox(shownParse, "project"),
    user: readBox(shownParse, "user"),
    tag: readBox(shownParse, "tag"),
    in: readBox(shownParse, "in"),
    date: readBox(shownParse, "date"),
    starred: readBox(shownParse, "starred"),
    attention: readBox(shownParse, "attention"),
  };
  // ★ follows a click at once (a check box can't wait for the server to read the new text)
  const [wantIs, setWantIs] = useState<{ starred?: boolean }>({});
  useEffect(() => {
    if (parse) setWantIs({}); // the new text read: the boxes show it
  }, [parse]);
  const starred = wantIs.starred ?? !!boxes.starred.own;
  const conflicts = boxes.attention.ticked.includes("conflict");

  // ---- the index: changes (generation), progress
  const { status, generation, refresh } = useLibraryStatus(true);
  const folderCheck = useFolderCheck(refresh);
  // ☰ → File → Check folders now, Add a folder… (plan 30d, 2b): the Library's own tools
  useLibraryAsk("check", folderCheck.check);
  const [addAsked, setAddAsked] = useState(0);
  useLibraryAsk("add-folder", () => {
    if (drawerMode) setFiltersOpen(true);
    else if (!filtersDocked) toggleFilters();
    setAddAsked((n) => n + 1);
  });

  // ---- facets: folders with counts, the date tree. The last answer is kept for this browser tab
  // (libraryPlace.ts): coming back shows it at once, and asks again only if the index changed.
  const facetsKey = JSON.stringify([q, state.roots]);
  const [facets, setFacets] = useState<LibraryFacets | null>(() => keptFacets(facetsKey)?.facets ?? null);
  useEffect(() => {
    const kept = keptFacets(facetsKey);
    if (kept && kept.generation === generation) return void setFacets(kept.facets);
    let live = true;
    api
      .libraryFacets(q)
      .then((f) => {
        keepFacets(facetsKey, generation, f);
        if (live) setFacets(f);
      })
      .catch((e) => live && toast((e as Error).message, "error"));
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [facetsKey, generation, toast]);
  // the folders the search is in (in:"…" or several joined by OR), as the folder tree writes them
  const treeFolder = (path: string): string => {
    const seen = facets ? findPath(facets.folders, (p) => samePath(p, path, windows)) : null;
    return seen ?? path;
  };
  const folders = boxes.in.ticked.map(treeFolder);

  // ---- the left boxes write into the search (and untick: remove their part). Each filter list
  // chooses its entries by one rule (listChoice.ts) and writes them as one part (plan 28 items 7, 8).
  /** The labels chosen in Project, Users or Tags: any of them (a file has one project: any of those). */
  const setLabels = (kind: "project" | "user" | "tag", labels: string[]) =>
    editSearch((text, parts) => withChoice(text, readBox(parts, kind).own, choiceText(kind, labels)));
  /** A crossed-out label clicked (typed -tag:"x"): its part removed. */
  const uncrossLabel = (kind: "project" | "user" | "tag", label: string) =>
    editSearch((text, parts) => {
      const crossed = readBox(parts, kind).crossed.find((c) => c.value === label);
      return crossed ? withValues(text, crossed.part, crossed.part.values.filter((v) => v !== label)) : text;
    });
  /** The folders chosen in the folder tree (each with the folders inside it); none: every folder. */
  const setFolders = (chosen: string[]) => editSearch((text, parts) => withChoice(text, readBox(parts, "in").own, choiceText("in", chosen)));
  /** The years, months and days chosen in the date tree (`days`: every day it has); none: any date. */
  const setDates = (chosen: string[], days: string[]) => editSearch((text, parts) => withChoice(text, readBox(parts, "date").own, datesText(chosen, days)));
  /** The entries chosen in "Needs attention" (plan 29, item 3): their words joined by OR. */
  const setAttention = (entries: string[]) => editSearch((text, parts) => withChoice(text, readBox(parts, "attention").own, attentionText(entries)));
  /** A crossed-out entry clicked (typed -is:stopped): that word taken out of its part. */
  const uncrossAttention = (entry: string) =>
    editSearch((text, parts) => {
      const crossed = readBox(parts, "attention").crossed.find((c) => c.value === entry);
      if (!crossed) return text;
      const rest = crossed.part.values.filter((v) => v.toLowerCase() !== entry && !(entry === "unreadable" && v.toLowerCase() === "damaged"));
      return withValues(text, crossed.part, rest);
    });
  /** ★ Starred only: `is:starred`. */
  const setIs = (word: "starred", on: boolean) => {
    setWantIs((w) => ({ ...w, [word]: on }));
    return editSearch((text, parts) => {
      const own = readBox(parts, word).own;
      if (on) return own ? text : withPart(text, `is:${word}`);
      return own ? withoutPart(text, own) : text;
    });
  };
  /** A chip's ×: its part out of the search (the box that showed it unticks). */
  const removePart = (part: SearchPart) =>
    editSearch((text, parts) => {
      const same = parts.parts.find((p) => p.start === part.start && p.text === part.text);
      return same ? withoutPart(text, same) : text;
    });

  // ---- the rows: pages of PAGE rows, asked for when they come into view
  const scroller = useRef<HTMLDivElement>(null);
  const headRef = useRef<HTMLDivElement>(null);
  // the list's window: made again at the remembered place and size (libraryPlace.ts), so the rows
  // it asks for (or has kept) first are the ones it shows
  const [view, setView] = useState(() => ({
    top: rememberedPlace(placeKey(queryKey, settings.list_view === "pictures"))?.top ?? 0,
    ...(rememberedSize() ?? { height: 600, width: 800 }),
  }));
  // the place to go back to (libraryPlace.ts), until the rows there have arrived: the list is
  // then scrolled there once, so it doesn't jump twice (plan 29, item 1)
  const goingBack = useRef<{ top: number; shown: string | null } | null>(null);
  const measure = (el: HTMLElement) => {
    rememberSize(el.clientHeight, el.clientWidth);
    setView({ top: goingBack.current?.top ?? el.scrollTop, height: el.clientHeight, width: el.clientWidth });
  };
  // rows, or pictures in a grid: how many items per line, and a line's height
  const pictures = settings.list_view === "pictures";
  // as many pictures per line as fit at CARD_W, or one more when they then stay at least CARD_MIN
  // wide: the picture fills its card's width, so no empty strip beside it (F-1220)
  const perLine = pictures ? Math.max(1, Math.floor(view.width / CARD_W), Math.floor(view.width / CARD_MIN)) : 1;
  const cardFields = settings.card_fields ?? ["date"];
  const cardH = CARD_BASE + CARD_LINE * cardFields.length; // the same for every card: only those in view are drawn
  const lineH = pictures ? cardH : ROW_H;
  const head = pictures ? 0 : ROW_H; // the column titles above the rows
  // every chosen column, always: they share the list's width (plan 28, item 14); then the plugins' (3d)
  const columns: ShownColumn[] = [...chosenColumns, ...pluginShown];
  // the file name beside a title that differs from it (F-1212), unless its own column shows it or
  // the column titles' menu turned it off (plan 28, item 9)
  const fileColumnShown = columns.some((c) => c.id === "file");
  const fileAfterTitle = settings.file_beside && !fileColumnShown;

  // a search shown before (in this browser tab): back to where the list was; a new one: from the top
  const place = placeKey(queryKey, pictures);
  // (layout effects: with the rows kept, the list is at its place before it is first drawn)
  useLayoutEffect(() => {
    const back = rememberedPlace(place);
    goingBack.current = back;
    if (back === null && scroller.current) scroller.current.scrollTop = 0;
    setView((v) => ({ ...v, top: back?.top ?? 0 }));
  }, [place]);

  const firstPage = Math.max(0, Math.floor((Math.floor(view.top / lineH) * perLine) / PAGE));
  const lastPage = Math.floor(((Math.floor((view.top + view.height) / lineH) + 1) * perLine) / PAGE) + 1;
  const { total, rowAt, indexOf, loadedRows, listError, problems: listProblems, pages } = useLibraryRows(query, generation, firstPage, lastPage, true);
  // going back to a remembered place: once the page that holds it is there, scroll there; then the
  // selected file, if it was in view and that place doesn't show it now (another window size), into view
  useLayoutEffect(() => {
    const back = goingBack.current;
    const el = scroller.current;
    if (back === null || !el || total === null) return;
    const first = Math.min(Math.max(0, total - 1), Math.floor(back.top / lineH) * perLine);
    if (total > 0 && rowAt(first) === undefined) return; // not there yet
    goingBack.current = null;
    el.scrollTop = back.top;
    const i = back.shown !== null && back.shown === selected ? indexOf(selected) : -1;
    if (i >= 0) {
      const rowTop = Math.floor(i / perLine) * lineH, bottom = rowTop + lineH + head;
      if (rowTop < el.scrollTop) el.scrollTop = Math.max(0, rowTop);
      else if (bottom > el.scrollTop + el.clientHeight) el.scrollTop = bottom - el.clientHeight;
    }
    measure(el);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [total, pages]);

  // ---- several selected files (Ctrl / Shift / Ctrl+A); `selected` is the one last clicked
  const [chosen, setChosen] = useState<string[]>([]);
  useEffect(() => {
    setChosen((c) => (selected && c.includes(selected) ? c : selected ? [selected] : []));
  }, [selected]);
  // selected files the list doesn't show now (a search took them out, F-1208): their rows are
  // asked for by path, so their labels stay on the right and a change still reaches them
  // the selected file was followed to its new name after a rename outside LBD (F-1609)
  const [followedTo, setFollowedTo] = useState<{ from: string; to: string } | null>(null);
  const [outside, setOutside] = useState<{ rows: Map<string, LibraryRow>; leftOut: Set<string> }>({ rows: new Map(), leftOut: new Set() });
  const notListed = [...new Set([...(selected ? [selected] : []), ...chosen])].filter((p) => indexOf(p) < 0);
  const notListedKey = notListed.join("\n");
  useEffect(() => {
    if (!notListed.length) return void setOutside((o) => (o.rows.size || o.leftOut.size ? { rows: new Map(), leftOut: new Set() } : o));
    let live = true;
    Promise.all([
      rowsOf(query, notListed), // those the search finds (on a page not read yet)
      rowsOf({ ...NO_FILTERS, sort, order }, notListed),
    ])
      .then(([found, every]) => {
        if (!live) return;
        const inSearch = new Set(found.map((x) => x.path));
        setOutside({ rows: new Map(every.map((x) => [x.path, x])), leftOut: new Set(notListed.filter((p) => !inSearch.has(p))) });
      })
      .catch(() => undefined); // the list itself says when the index can't be read
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [notListedKey, queryKey, generation]);
  const rowOf = (path: string | null): LibraryRow | null => {
    if (!path) return null;
    const i = indexOf(path);
    return (i >= 0 ? rowAt(i) : undefined) ?? outside.rows.get(path) ?? null;
  };
  const selectedRow = rowOf(selected);
  /** How many of the selected files the search leaves out of the list (they stay selected). */
  const leftOut = chosen.length > 1 ? chosen.filter((p) => outside.leftOut.has(p)).length : selected && outside.leftOut.has(selected) ? 1 : 0;
  const chosenRows = (): LibraryRow[] => chosen.map(rowOf).filter((r): r is LibraryRow => r !== null);
  // the selected files, for a plugin's action on them started from ☰ → Tools (plan 30d)
  useEffect(() => setLibrarySelection(chosen.length > 1 ? chosen : selected ? [selected] : []), [chosen, selected]);
  // the newest click: a range still being read when another one comes is dropped
  const clicks = useRef(0);
  useEffect(() => void ++clicks.current, [queryKey]);
  /** The files from row `lo` to row `hi`: the pages between them that were never scrolled to are read. */
  const chooseRange = async (lo: number, hi: number) => {
    const click = clicks.current;
    const here = Array.from({ length: hi - lo + 1 }, (_, k) => rowAt(lo + k));
    if (here.every((x) => x !== undefined)) return setChosen(here.map((x) => x!.path));
    try {
      const range: LibraryRow[] = [];
      while (range.length < hi - lo + 1) {
        const { rows: more } = await api.libraryList(query, lo + range.length, Math.min(MOST_ROWS, hi - lo + 1 - range.length));
        if (click !== clicks.current) return;
        if (!more.length) break; // fewer files than a moment ago
        range.push(...more);
      }
      setOutside((o) => ({ ...o, rows: new Map([...o.rows, ...range.map((x) => [x.path, x] as const)]) }));
      setChosen(range.map((x) => x.path));
    } catch (err) {
      if (click === clicks.current) toast(`The files between the two clicked couldn't be selected: ${(err as Error).message}`, "error");
    }
  };
  const clickRow = (e: MouseEvent, r: LibraryRow) => {
    clicks.current++;
    setShowMissing(false); // a file clicked is shown, as always, even over the missing files (plan 28, item 4)
    if (e.ctrlKey || e.metaKey) {
      if (!chosen.includes(r.path)) {
        setChosen([...chosen, r.path]);
        onSelect(r.path);
        return;
      }
      const left = chosen.filter((x) => x !== r.path);
      setChosen(left);
      if (selected === r.path) onSelect(left.at(-1) ?? null); // the panel shows one that is still selected
    } else if (e.shiftKey && selected) {
      const a = indexOf(selected), b = indexOf(r.path);
      if (a >= 0 && b >= 0) {
        void chooseRange(Math.min(a, b), Math.max(a, b));
      } else {
        setChosen([r.path]); // the one clicked before isn't listed any more: from here on
        onSelect(r.path);
      }
    } else {
      setChosen([r.path]);
      onSelect(r.path);
      // one pane at a time: the file over the list, once a double-click's time has passed without
      // a second click (F-1801): the second click of a double-click explores the file, and never
      // lands in the panel's fields
      window.clearTimeout(openTimer.current);
      if (onePane) openTimer.current = window.setTimeout(() => setDetailOpen(true), DOUBLE_CLICK_MS);
      else setDetailOpen(true);
    }
  };
  /** No file selected (plan 35 §15): a click on the list's empty space, or Esc in the list. */
  const clearSelection = () => {
    window.clearTimeout(openTimer.current);
    clicks.current++;
    setChosen([]);
    onSelect(null);
    setDetailOpen(false);
  };
  /** A click on the list itself: on its empty space (below the last row or picture, or where no
   *  file is listed), not on a row, a picture, a column title or its scroll bar, it clears the
   *  selection, as Windows Explorer and macOS Finder do. */
  const onListClick = (e: MouseEvent<HTMLDivElement>) => {
    const el = e.currentTarget;
    const t = e.target as HTMLElement;
    const empty = t === el || t.classList.contains("library-rows") || t.classList.contains("library-cards") || t.classList.contains("library-empty");
    if (!empty || e.ctrlKey || e.metaKey || e.shiftKey || pointing) return;
    const box = el.getBoundingClientRect();
    if (e.clientX - box.left >= el.clientLeft + el.clientWidth || e.clientY - box.top >= el.clientTop + el.clientHeight) return; // its scroll bar
    if (chosen.length === 0 && selected === null) return;
    clearSelection();
  };
  const openTimer = useRef(0);
  useEffect(() => () => window.clearTimeout(openTimer.current), []);
  /** A row's double-click: explore it (the panel a first click would open stays closed). */
  const exploreRow = (r: LibraryRow) => {
    window.clearTimeout(openTimer.current);
    if (r.away) return toast(awayWords(r.away), "error"); // said, not tried (plan 29 item 4)
    onOpenIn(r.path, "explore");
  };

  // ---- labels and identities: what the right column, the menu and the keys change
  const [pointing, setPointing] = useState<MissingLabels | null>(null); // missing labels waiting for a file
  const [showMissing, setShowMissing] = useState(false);
  const onScroll = () => {
    const el = scroller.current;
    if (!el) return;
    if (goingBack.current === null) rememberPlace(place, el.scrollTop, selectedInView(el)); // (not while going back to it)
    measure(el);
  };
  /** The selected file, if its row is in the list's window now. */
  const selectedInView = (el: HTMLElement): string | null => {
    const i = indexOf(selected);
    if (i < 0) return null;
    const rowTop = Math.floor(i / perLine) * lineH + head;
    return rowTop >= el.scrollTop && rowTop + lineH <= el.scrollTop + el.clientHeight ? selected : null;
  };
  useEffect(() => {
    const el = scroller.current;
    if (el && goingBack.current === null) rememberPlace(place, el.scrollTop, selectedInView(el));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected]);
  useEffect(() => {
    const el = scroller.current;
    if (!el) return;
    const ro = new ResizeObserver(() => measure(el));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  /** Select row i (keys): asks for its page if needed, and scrolls it into view. */
  const selectIndex = (i: number) => {
    if (total === null || i < 0 || i >= total) return;
    const r = rowAt(i);
    setShowMissing(false);
    if (r) onSelect(r.path);
    const el = scroller.current;
    if (el) {
      const top = Math.floor(i / perLine) * lineH, bottom = top + lineH + head;
      if (top < el.scrollTop) el.scrollTop = Math.max(0, top);
      else if (bottom > el.scrollTop + el.clientHeight) el.scrollTop = bottom - el.clientHeight;
      measure(el);
    }
  };

  // the previews of the rows near the selection are drawn ahead, so stepping shows them at once
  useEffect(() => {
    const i = indexOf(selected);
    if (i < 0 || settings.previews === "off") return;
    const near: string[] = [];
    for (let k = 1; k <= NEAR; k++)
      for (const j of [i + k, i - k]) {
        const r = rowAt(j);
        if (r && !r.error) near.push(r.path);
      }
    if (near.length) api.libraryPreviewWant(near, false).catch(() => undefined); // only ahead of time: no need to tell
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected, pages, settings.previews]);

  const setListView = async (v: LibrarySettings["list_view"]) => {
    try {
      onLibrarySettings(await api.setLibrary({ list_view: v }));
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  // ---- menus and dialogs
  const [menu, setMenu] = useState<MenuAt | null>(null);
  const [confirm, setConfirm] = useState<ConfirmRequest | null>(null);
  const closeMenu = useCallback(() => setMenu(null), []);
  const [savingCsv, setSavingCsv] = useState<string | null>(null); // Save as CSV open for this file

  const { run, runLabels, saving, label, toggleStar, askTrash, askNewMeasurement, menuEntries } = useFileActions({
    platform: state.platform,
    login: state.login,
    refresh,
    setConfirm,
    onOpenIn,
    onSaveCsv: setSavingCsv,
    onOpenInNewBrowserTab,
    onRenamed,
    onDeleted,
  });

  const rowMenu = (e: MouseEvent | KeyboardEvent, r: LibraryRow) => {
    e.preventDefault();
    const many = chosen.includes(r.path) && chosen.length > 1;
    if (!many) {
      setChosen([r.path]);
      setShowMissing(false);
      onSelect(r.path);
    }
    setMenu(menuAt(e, menuEntries(many ? chosenRows() : [r], r)));
  };

  // ---- managing labels (the left column): new, rename, move, remove; drag and drop
  const KIND_WORD: Record<LabelKind, string> = { project: "project", users: "user", tags: "tag" };
  const kindNodes = (kind: LabelKind) => (kind === "project" ? facets?.projects : kind === "users" ? facets?.users : facets?.tags) ?? [];
  const groups = (kind: LabelKind, except?: string) =>
    flatten(kindNodes(kind))
      .map(({ node }) => node.label)
      .filter((l) => !except || (l !== except && !l.startsWith(except + "/")));
  const filesWord = (n: number) => (n === 1 ? "1 file" : `${n} files`);
  const checkName = (v: string) => (!v.trim() ? "Type a name" : /(^\/|\/$|\/\/)/.test(v.trim()) ? "A name can't start or end with /" : null);
  const manage: LabelManagement = {
    create: (kind, parent) => {
      const roots = state.roots;
      const known = new Set(groups(kind));
      setConfirm({
        title: `New ${KIND_WORD[kind]}`,
        text: `It is kept even before a file has it; give it to files later (their labels, or drag files onto it). Type its whole path to nest it: "Qubit A/Device 3"; the suggestions show what is there.`,
        action: "Make it",
        choices: roots.length > 1 ? [{ label: "Kept in", value: roots[0], options: roots.map((r) => ({ value: r, label: baseName(r) })) }] : [],
        input: {
          value: parent ? `${parent}/` : "",
          labels: kindNodes(kind),
          check: (v) =>
            v.trim().endsWith("/") && v.trim().length > 1
              ? `Type the new ${KIND_WORD[kind]}'s name after "${labelPath(v.trim().slice(0, -1))} ›", or choose a group to go into`
              : checkName(v) ?? (known.has(v.trim()) ? `There is a ${KIND_WORD[kind]} "${v.trim()}" already` : null),
          hint: (v) => `A new ${KIND_WORD[kind]} ${whereItGoes(v.trim())}.`,
        },
        onConfirm: (v, [root]) => runLabels(api.libraryLabelCreate(kind, v.trim(), root), `Made the ${KIND_WORD[kind]} "${v.trim()}"`),
      });
    },
    menu: (e, kind, node) => {
      e.preventDefault();
      const word = KIND_WORD[kind];
      const parent = node.label.includes("/") ? node.label.slice(0, node.label.lastIndexOf("/")) : "";
      const withCount = async (count: () => Promise<{ files: number }>, ask: (n: number) => void) => {
        try {
          ask((await count()).files);
        } catch (err) {
          toast((err as Error).message, "error");
        }
      };
      setMenu(
        menuAt(e, [
          { label: `New ${word} under it…`, onClick: () => manage.create(kind, node.label) },
          {
            label: "Rename…",
            onClick: () =>
              withCount(() => api.libraryLabelRename(kind, node.label, node.label, true), (n) =>
                setConfirm({
                  title: `Rename the ${word} "${shortLabel(node.label, 60)}"`,
                  text: `It is renamed on ${filesWord(n)}${node.children.length ? ", with the labels inside it" : ""}.`,
                  action: "Rename",
                  input: { value: lastPart(node.label), check: (v) => checkName(v) ?? (v.includes("/") ? "Use Move into… to put it into another group" : null) },
                  onConfirm: (v) => runLabels(api.libraryLabelRename(kind, node.label, parent ? `${parent}/${v.trim()}` : v.trim()).then((r) => ({ notes: r.notes }))),
                }),
              ),
          },
          {
            label: "Move into…",
            onClick: () =>
              withCount(() => api.libraryLabelRename(kind, node.label, node.label, true), (n) =>
                setConfirm({
                  title: `Move the ${word} "${shortLabel(node.label, 60)}"`,
                  text: `It moves on ${filesWord(n)}${node.children.length ? ", with the labels inside it" : ""}. Type the group to move it into (empty: the top level).`,
                  action: "Move",
                  input: {
                    value: parent ? `${parent}/` : "",
                    labels: withoutLabel(kindNodes(kind), node.label),
                    check: (v) => {
                      const into = v.trim().replace(/\/+$/, "");
                      return into === node.label || into.startsWith(node.label + "/") ? "Not into itself" : /(^\/|\/\/)/.test(into) ? "A name can't start with /" : null;
                    },
                    hint: (v) => {
                      const into = v.trim().replace(/\/+$/, "");
                      return `It becomes "${labelPath(into ? `${into}/${node.name}` : node.name)}".`;
                    },
                  },
                  onConfirm: (v) => {
                    const into = v.trim().replace(/\/+$/, "");
                    const to = into ? `${into}/${node.name}` : node.name;
                    if (to !== node.label) return runLabels(api.libraryLabelRename(kind, node.label, to).then((r) => ({ notes: r.notes })));
                  },
                }),
              ),
          },
          "-",
          {
            label: "Remove from all files…",
            danger: true,
            onClick: () =>
              withCount(() => api.libraryLabelRemove(kind, node.label, true), (n) =>
                setConfirm({
                  title: `Remove the ${word} "${shortLabel(node.label, 60)}"?`,
                  text: `It is taken off ${filesWord(n)}${node.children.length ? ", with the labels inside it" : ""}, and no longer kept. The data files aren't touched.`,
                  action: "Remove",
                  danger: true,
                  onConfirm: () => runLabels(api.libraryLabelRemove(kind, node.label).then((r) => ({ notes: r.notes }))),
                }),
              ),
          },
        ]),
      );
    },
    dropLabel: (kind, from, to) => {
      const target = to ? `${to}/${lastPart(from)}` : lastPart(from);
      if (target === from || (to && (to === from || to.startsWith(from + "/")))) return;
      api
        .libraryLabelRename(kind, from, target, true)
        .then((r) =>
          setConfirm({
            title: `Move the ${KIND_WORD[kind]} "${from}"?`,
            text: `${to ? `Into "${to}"` : "To the top level"}: it becomes "${target}" on ${filesWord(r.files)}.`,
            action: "Move",
            onConfirm: () => runLabels(api.libraryLabelRename(kind, from, target).then((x) => ({ notes: x.notes }))),
          }),
        )
        .catch((err) => toast((err as Error).message, "error"));
    },
    dropFiles: (kind, target, paths) =>
      setConfirm({
        title: kind === "project" ? `Set the project of ${filesWord(paths.length)}?` : `Give the ${KIND_WORD[kind]} "${target}" to ${filesWord(paths.length)}?`,
        text: kind === "project" ? `Their project becomes "${target}"; a project they have now is replaced.` : undefined,
        action: kind === "project" ? "Set the project" : `Give the ${KIND_WORD[kind]}`,
        onConfirm: () => label(paths, kind === "project" ? { project: target } : kind === "tags" ? { add_tags: [target] } : { add_users: [target] }),
      }),
  };

  const setColumns = async (cols: LibraryColumn[]) => {
    try {
      onLibrarySettings(await api.setLibrary({ columns: cols }));
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  const setLibraryColumns = async (changes: Partial<LibrarySettings>) => {
    try {
      onLibrarySettings(await api.setLibrary(changes));
    } catch (e) {
      setLiveWidths(null);
      toast((e as Error).message, "error");
    }
  };
  /** The columns from plugins shown, with their widths (`ws`: new widths by id), in this order. */
  const savePluginColumns = async (order: PluginColumn[], ws: Widths = {}) => {
    try {
      await setPluginColumns(order.map((c) => ({ id: c.id, width: ws[c.id] ?? c.width ?? null })));
    } catch (e) {
      setLiveWidths(null);
      toast((e as Error).message, "error");
    }
  };
  /** Save widths: LBD's columns' in its setting, the plugins' columns' in theirs (plan 30e, 3d). */
  const saveWidths = (ws: Widths) => {
    const own = Object.fromEntries(Object.entries(ws).filter(([id]) => !id.startsWith("plugins.")));
    const theirs = Object.fromEntries(Object.entries(ws).filter(([id]) => id.startsWith("plugins.")));
    void setLibraryColumns({ column_widths: { ...(settings.column_widths ?? {}), ...own } });
    if (Object.keys(theirs).length && pluginCols.shown.length) void savePluginColumns(pluginCols.shown, theirs);
  };
  /** Move a shown column to `to` (among the shown ones); columns not shown keep their places. A
   *  column from a plugin moves among those (they stay after LBD's own). */
  const moveColumn = (id: string, to: number) => {
    if (id.startsWith("plugins.")) {
      const own = chosenColumns.length;
      const from = pluginCols.shown.findIndex((c) => c.id === id);
      if (from >= 0) void savePluginColumns(reorder(pluginCols.shown, from, Math.max(0, Math.min(pluginCols.shown.length - 1, to - own))));
      return;
    }
    const shown = chosenColumns.map((c) => c.id);
    const from = shown.indexOf(id as LibraryColumn);
    if (from < 0) return;
    const next = reorder(shown, from, to);
    let k = 0;
    setColumns(settings.columns.map((c) => (shown.includes(c) ? (next[k++] as LibraryColumn) : c)));
  };
  const columnMove = useColumnMove(headRef, moveColumn);
  /** Each column's smallest width: its title's first letter and the title's padding, so a
   *  narrow column still says which it is and its border can be found (plan 28, item 14). */
  const titleMins = useMemo((): Widths => {
    const ctx = document.createElement("canvas").getContext("2d");
    if (!ctx) return {};
    ctx.font = `600 12px ${getComputedStyle(document.body).fontFamily}`; // as .library-head
    return Object.fromEntries(COLUMNS.map((c) => [c.id, Math.ceil(16 + ctx.measureText(c.title.slice(0, 1)).width + 3)]));
  }, []);
  const minsNow = () => columns.map((c) => titleMins[c.id] ?? MIN_COL);
  /** Every shown column's width in px now, as the titles are drawn. */
  const widthsNow = (): number[] =>
    columns.map((c) => headRef.current?.querySelector<HTMLElement>(`[data-col="${c.id}"]`)?.getBoundingClientRect().width ?? c.min);
  const asWidths = (ws: number[]): Widths => Object.fromEntries(columns.map((c, k) => [c.id, Math.max(1, Math.round(ws[k]))]));
  /** The list's width: the room the columns have (they never scroll sideways). */
  const listRoom = () => headRef.current?.clientWidth ?? view.width;
  /** Column `i` made `want` px wide (plan 32, item 9): only it, the columns after it keep their
   *  widths and move, the room freed or taken at the right end (`withNeighbour`: it trades width
   *  with the next column instead); every shown column's width is saved, in px. */
  const setColumnWidth = (i: number, want: number, withNeighbour = false) =>
    saveWidths(asWidths(borderMoved(widthsNow(), i, want, withNeighbour, minsNow(), listRoom())));
  /** Drag a column's right edge: this column only, or with Shift its neighbour too (dragBorder). */
  const resizeColumn = (e: React.PointerEvent<HTMLElement>, i: number) =>
    dragBorder(
      e,
      widthsNow(),
      i,
      minsNow(),
      listRoom(),
      (ws) => setLiveWidths({ ...widths, ...asWidths(ws) }),
      (ws) => saveWidths(asWidths(ws)),
    );
  /** Double-click an edge: the column as wide as its title (text, sort arrow, padding), not its
   *  contents, which differ from row to row. */
  const titleWidth = (i: number) => {
    const cell = headRef.current?.querySelector<HTMLElement>(`[data-col="${columns[i].id}"]`);
    const button = cell?.querySelector<HTMLElement>("button");
    if (!cell || !button) return;
    const css = getComputedStyle(cell);
    setColumnWidth(i, Math.ceil(button.scrollWidth + parseFloat(css.paddingLeft) + parseFloat(css.paddingRight) + 2));
  };

  /** ⋯ in the picture view: what each picture shows (a setting: the same in every browser tab) */
  const cardMenu = (e: MouseEvent) => {
    const tick = (on: boolean, label: string) => `${on ? "✓" : "\u2003"} ${label}`;
    const main = settings.card_main ?? "title", fields = settings.card_fields ?? ["date"];
    setMenu(
      menuAt(e, [
        { label: tick(main === "title", "Name: the title"), onClick: () => setLibraryColumns({ card_main: "title" }) },
        { label: tick(main === "file", "Name: the file name"), onClick: () => setLibraryColumns({ card_main: "file" }) },
        "-",
        { label: "Fields", onClick: () => undefined, disabled: true },
        ...COLUMNS.filter((c) => c.id !== "name").map((c) => ({
          label: tick(fields.includes(c.id), c.id === "star" ? "★ Star" : c.title),
          onClick: () => setLibraryColumns({ card_fields: fields.includes(c.id) ? fields.filter((x) => x !== c.id) : [...fields, c.id] }),
        })),
      ]),
    );
  };
  const columnMenu = (e: MouseEvent | KeyboardEvent) => {
    e.preventDefault();
    const at = (e.target as HTMLElement).closest<HTMLElement>("[data-col]")?.dataset.col;
    const i = at ? columns.findIndex((c) => c.id === at) : -1;
    const title = (id: string) => (id === "star" ? "★ Star" : columns.find((c) => c.id === id)?.title ?? COLUMNS.find((c) => c.id === id)?.title ?? id);
    // the columns the plugins that are on offer (plan 30e, 3d): after LBD's own, ticked when shown
    const offered: MenuEntry[] = pluginCols.available.length
      ? [
          "-",
          { label: "From plugins", onClick: () => undefined, disabled: true },
          ...pluginCols.available.map((c) => {
            const on = pluginCols.shown.some((s) => s.id === c.id);
            return {
              label: `${on ? "✓" : "\u2003"} ${c.title} (${c.plugin_name})`,
              onClick: () => void savePluginColumns(on ? pluginCols.shown.filter((s) => s.id !== c.id) : [...pluginCols.shown, c]),
            };
          }),
        ]
      : [];
    const moves: MenuEntry[] =
      i >= 0
        ? [
            { label: `Move ${title(at!)} left`, disabled: i === 0, onClick: () => moveColumn(at!, i - 1) },
            { label: `Move ${title(at!)} right`, disabled: i === columns.length - 1, onClick: () => moveColumn(at!, i + 1) },
            { label: `Move ${title(at!)} to the start`, disabled: i === 0, onClick: () => moveColumn(at!, 0) },
            {
              label: `Width of ${title(at!)}…`,                // the key way to dragging its edge (F-1907)
              onClick: () => {
                const c = columns[i];
                const now = headRef.current?.querySelector<HTMLElement>(`[data-col="${c.id}"]`)?.getBoundingClientRect().width ?? c.min;
                setConfirm(columnWidthQuestion(title(c.id), now, titleMins[c.id] ?? MIN_COL, (w) => setColumnWidth(i, w)));
              },
            },
            "-",
          ]
        : [];
    // from the keys (Shift+F10 on a title): under that title
    const under = "key" in e ? (e.target as HTMLElement).getBoundingClientRect() : null;
    const place = (m: MenuAt): MenuAt => (under ? { ...m, x: under.left, y: under.bottom } : m);
    setMenu(
      place(menuAt(e, [
        ...moves,
        { label: "Columns shown", onClick: () => undefined, disabled: true },
        "-",
        ...COLUMNS.map((c) => {
          const on = settings.columns.includes(c.id);
          return {
            label: `${on ? "✓" : "\u2003"} ${title(c.id)}`,
            disabled: on && settings.columns.length === 1, // at least one column
            onClick: () => setColumns(on ? settings.columns.filter((x) => x !== c.id) : [...settings.columns, c.id]), // a new one at the end
          };
        }),
        ...offered,
        "-",
        {
          // the grey file name after a title that differs from it; the File name column shows it instead
          label: `${settings.file_beside ? "✓" : "\u2003"} File name after the title`,
          disabled: settings.columns.includes("file"),
          onClick: () => setLibraryColumns({ file_beside: !settings.file_beside }),
        },
        "-",
        {
          label: "Reset columns (order and widths)",
          onClick: () => setLibraryColumns({ columns: [...DEFAULT_COLUMNS], column_widths: {} }),
        },
      ])),
    );
  };

  const sortBy = (c: LibraryQuery["sort"]) => {
    if (c === sort) patch({ order: order === "asc" ? "desc" : "asc" });
    else patch({ sort: c, order: c === "date" || c === "size" || c === "modified" || c === "sweep" ? "desc" : "asc" });
  };

  const onListKey = (e: KeyboardEvent) => {
    // a key on a column title (a button inside the list) is that button's: Enter sorts, Space too,
    // the menu key opens the columns menu (F-1902), never the selected file's action
    if (e.target !== e.currentTarget && (e.target as HTMLElement).closest("button, input, textarea, select")) {
      if (isMenuKey(e) && (e.target as HTMLElement).closest(".library-head")) columnMenu(e);
      return;
    }
    const i = indexOf(selected);
    const page = scroller.current ? Math.max(1, Math.floor(scroller.current.clientHeight / lineH) - 1) * perLine : perLine;
    if (e.key.startsWith("Arrow")) setChosen([]); // keys move one selection
    if (e.key === "ArrowDown") selectIndex(i < 0 ? 0 : Math.min((total ?? 1) - 1, i + perLine));
    else if (e.key === "ArrowUp") selectIndex(Math.max(0, i - perLine));
    else if (e.key === "ArrowRight" && pictures) selectIndex(i < 0 ? 0 : i + 1);
    else if (e.key === "ArrowLeft" && pictures) selectIndex(Math.max(0, i - 1));
    else if (e.key === "Home") selectIndex(0);
    else if (e.key === "End" && total) selectIndex(total - 1);
    else if (e.key === "PageDown") selectIndex(Math.min((total ?? 1) - 1, Math.max(0, i) + page));
    else if (e.key === "PageUp") selectIndex(Math.max(0, i - page));
    else if (e.key === "Enter" && selected) onOpenIn(selected, e.shiftKey ? "figure" : "explore");
    else if (e.key === " ") toggleStar(chosenRows());
    else if ((e.ctrlKey || e.metaKey) && (e.key === "a" || e.key === "A")) setChosen(loadedRows().map((r) => r.path));
    else if (e.key === "Escape" && pointing) setPointing(null);
    else if (e.key === "Escape" && !e.defaultPrevented && (chosen.length > 0 || selected !== null)) clearSelection(); // §15
    else if (isMenuKey(e) && selectedRow) rowMenu(e, selectedRow);
    else return;
    e.preventDefault();
  };

  // ---- the status line
  // the files in the chosen folders (a folder chosen inside another chosen one counts once), else in all
  const outerFolders = folders.filter((f) => !folders.some((g) => g !== f && isInside(f, g, windows)));
  const folderCounts = facets ? outerFolders.map((f) => findFolder(facets.folders, f)?.count) : [];
  const all = !folders.length
    ? facets?.folders.reduce((n, f) => n + f.count, 0)
    : folderCounts.every((n) => n !== undefined)
      ? folderCounts.reduce<number>((n, c) => n + (c ?? 0), 0)
      : undefined;
  const filtered = !!q;
  // the filters of the search (its parts with a field), on the button that shows the boxes
  const filterCount = parse ? parse.parts.filter((p) => p.field !== null).length : 0;
  // a narrow list (a phone's width) writes the day only, as the Files sidebar does: the names get the room (F-3107)
  const shortDates = view.width > 0 && view.width < 440;
  const gridColumns = gridTemplate(shortDates ? columns.map((c) => (c.id === "date" ? { ...c, width: "94px", min: 94 } : c)) : columns, widths, titleMins, view.width);

  return (
    <div
      ref={pageRef}
      style={{ "--filters-width": `${filtersWidth.width}px`, "--detail-width": `${detailWidth.width}px` } as CSSProperties}
      className={
        "page library" +
        (drawerMode ? " drawer-mode" : filtersDocked ? "" : " no-filters") +
        (onePane ? " one-pane" + (detailOpen && (selected || chosen.length > 1 || showMissing) ? " detail-open" : "") : "")
      }
    >
      {drawerMode && filtersOpen && <div className="drawer-backdrop" onClick={() => setFiltersOpen(false)} aria-hidden="true" />}
      {!drawerMode && filtersDocked && (
        <div className="pane-handle filters-handle" aria-label="Width of the sidebar" title="Drag to change the width · Double-click: fit the longest name" {...filtersWidth.handle} />
      )}
      {!onePane && (
        <div className="pane-handle detail-handle" aria-label="Width of the selected file" title="Drag to change the width" {...detailWidth.handle} />
      )}
      <aside className="library-left" ref={filtersPane} aria-label="Filters: folders, dates and labels" hidden={!filtersShown}>
        <LibraryFolders
          addAsked={addAsked}
          hideButton={<SidebarToggle open onToggle={toggleFilters} what="folders, dates, labels" />}
          roots={state.roots}
          facets={facets}
          chosen={folders}
          typed={boxes.in.typed}
          onFolders={(f, keys) => {
            setFolders(f);
            if (!keys.add && !keys.range) setFiltersOpen(false);
          }}
          onRootsChanged={onRootsChanged}
          kinds={state.folder_kinds}
          platform={state.platform}
          onMenu={setMenu}
          onConfirm={setConfirm}
        />
        <DateTree
          dates={facets?.dates ?? {}}
          ticked={boxes.date.ticked}
          filtered={!!q}
          typed={boxes.date.typed}
          onDates={(d, days, keys) => {
            setDates(d, days);
            if (!keys.add && !keys.range) setFiltersOpen(false);
          }}
        />
        <LabelFilters
          facets={facets}
          boxes={boxes}
          starred={starred}
          onLabels={setLabels}
          onUncross={uncrossLabel}
          onStarred={(on) => setIs("starred", on)}
          onAttention={setAttention}
          onUncrossAttention={uncrossAttention}
          onMissing={() => setShowMissing(true)}
          manage={manage}
          filtered={!!q}
        />
      </aside>

      <section className="library-middle" aria-label="Files">
        <div className="library-search-row">
          {!filtersShown && <SidebarToggle open={false} onToggle={toggleFilters} what="folders, dates, labels" count={filterCount} />}
          <SearchBox
            className="library-search"
            value={typed}
            onChange={setTyped}
            parsed={parsed}
            error={parseError}
            more={typed.trim() === q ? listProblems : undefined}
            placeholder={settings.read_headers ? "Search names, descriptions, values, metadata… (ⓘ: fields, without, or)" : "Search file names…"}
            label="Search the files"
            grows
          />
          {folderCheck.button}
        </div>
        {/* the status notes wrap on the left; List / Pictures stay at the row's right end, at its
            first line, as the notes come and go (plan 28, item 13; the search row never moves, F-1220) */}
        <div className="library-status-row">
          <div className="library-status small" role="status">
            <span>
              {total === null ? "…" : filtered && all !== undefined && total !== all ? `${total} of ${all} files` : `${total} file${total === 1 ? "" : "s"}`}
            </span>
            {!pictures && !columns.some((c) => c.id === sort) && (
              // the list is sorted by a column it can't show now (too narrow): it says so (F-1215)
              <span className="muted library-order" title="Click a column title to sort by it; make the list wider to see this column">
                by {COLUMNS.find((c) => c.id === sort)?.title ?? pluginCols.shown.find((c) => c.id === sort)?.title ?? sort}, {orderWords(sort, order)}
              </span>
            )}
            <SearchChips parts={parse?.parts ?? []} onRemove={removePart} />
            {filtered && (
              <button className="link small" onClick={clearAll}>
                Clear all
              </button>
            )}
            {chosen.length > 1 && <span className="muted">{chosen.length} selected</span>}
            {!settings.read_headers && <span className="muted">names only: reading files' details is off in ⚙</span>}
            {saving && (
              <span className="muted" title="A change waits its turn (up to 15 s) while another program changes labels in the same folder">
                Saving labels…
              </span>
            )}
            {status?.indexing && (
              <span className="muted">
                Indexing {status.done.toLocaleString()} of {status.total.toLocaleString()}…
              </span>
            )}
            {status?.previews && status.previews.mode === "all" && status.previews.drawing > 0 && status.previews.total > 0 && (
              <span className="muted" title="Previews of every file are drawn in the background (⚙ Settings → Library)">
                Drawing previews {status.previews.drawn.toLocaleString()} of {status.previews.total.toLocaleString()}…
              </span>
            )}
            <WatchingNote watching={status?.watching} />
            <LeftBehindNote left={status?.left_behind} watching={status?.watching} platform={state.platform} setConfirm={setConfirm} onMoved={refresh} />
            <ConvertibleNote convertible={status?.convertible} onExplore={(path) => onOpenIn(path, "explore")} />
            {status && status.errors.length > 0 && (
              <span className="warn" title={status.errors.map((e) => `${e.path}: ${e.error}`).join("\n")}>
                {status.errors.length} folder(s) or file(s) couldn't be read (point here for which)
              </span>
            )}
          </div>
          <span className="list-view-tools">
            {pictures && <SortButtons sort={sort} order={order} onSort={sortBy} />}
            {pictures && (
              <button className="icon subtle" title="What each picture shows: the name, and which fields" aria-label="What each picture shows" onClick={cardMenu}>
                ⋯
              </button>
            )}
            <span className="list-view-switch" role="group" aria-label="Show the files as">
              <button className={pictures ? "" : "on"} aria-pressed={!pictures} onClick={() => setListView("list")} title="The files as rows">
                List
              </button>
              <button className={pictures ? "on" : ""} aria-pressed={pictures} onClick={() => setListView("pictures")} title="The files as pictures">
                Pictures
              </button>
            </span>
          </span>
        </div>
        {/* over the list's top, not above it: closing it moves no row under the pointer (F-1220) */}
        {/* (before what Check folders now found, which floats over what is below it) */}
        <AwayNotice away={status?.unreachable} onCheck={folderCheck.check} checking={false} onRootsChanged={onRootsChanged} />
        {folderCheck.result && <div className="library-float-note">{folderCheck.result}</div>}
        {listError && <Problem>{listError}</Problem>}
        {!!facets?.conflicts && !conflicts && (
          <Warning className="library-conflicts">
            ⚠ {facets.conflicts === 1 ? "1 file looks like a copy of another file but differs" : `${facets.conflicts} files look like copies of each other but differ`}
            {status?.indexing ? " (still counting: the folders are being read)" : ""}.{" "}
            <button className="link" onClick={() => setAttention(["conflict"])}>
              Show them
            </button>
          </Warning>
        )}
        {pointing && (
          <Note className="library-pointing">
            Click the file the labels of <strong>{pointing.name}</strong> belong to.{" "}
            <button className="link" onClick={() => setPointing(null)}>
              Cancel
            </button>
          </Note>
        )}

        <div
          className={"library-list" + (pictures ? " pictures" : "")}
          ref={scroller}
          onScroll={onScroll}
          onKeyDown={onListKey}
          onClick={onListClick}
          tabIndex={0}
          role="grid"
          aria-label="Data files"
          aria-rowcount={total ?? undefined}
        >
          {pictures ? (
            <div className="library-cards" style={{ height: Math.ceil((total ?? 0) / perLine) * cardH }}>
              {Array.from({ length: Math.max(0, Math.min(total ?? 0, (lastPage + 1) * PAGE) - firstPage * PAGE) }, (_, k) => {
                const i = firstPage * PAGE + k;
                const top = Math.floor(i / perLine) * cardH;
                if (top + cardH < view.top - cardH || top > view.top + view.height + cardH) return null;
                const width = view.width / perLine;
                const r = rowAt(i);
                if (!r) return <div key={`empty-${i}`} className="library-card loading" style={{ top, left: (i % perLine) * width, width, height: cardH }} />;
                const on = r.path === selected || chosen.includes(r.path);
                return (
                  <PictureCard
                    key={r.path}
                    row={r}
                    generation={generation}
                    selected={on}
                    main={settings.card_main ?? "title"}
                    fields={cardFields}
                    style={{ top, left: (i % perLine) * width, width, height: cardH }}
                    onClick={(e) => {
                      clickRow(e, r);
                      scroller.current?.focus({ preventScroll: true });
                    }}
                    onDoubleClick={() => exploreRow(r)}
                    onContextMenu={(e) => rowMenu(e, r)}
                  />
                );
              })}
            </div>
          ) : (
          <>
          <div
            ref={headRef}
            className={"library-head" + (columnMove.dragging ? " moving" : "")}
            role="row"
            style={{ gridTemplateColumns: gridColumns }}
            onContextMenu={columnMenu}
            title={"Click: sort · drag a title: move the column · drag its edge: its width · right-click (or Shift+F10): choose the columns"}
          >
            {columns.map((c, i) => (
              <div
                key={c.id}
                data-col={c.id}
                role="columnheader"
                aria-sort={sort === c.id ? (order === "asc" ? "ascending" : "descending") : "none"}
                className={(columnMove.dragging === c.id ? "col-dragging" : "") + (columnMove.drop === i ? " col-drop-before" : "") + (columnMove.drop === columns.length && i === columns.length - 1 ? " col-drop-after" : "")}
                onPointerDown={(e) => columnMove.start(e, c.id)}
              >
                <button className="link" title={c.plugin ? pluginColumnTip(c.plugin) : c.id === "date" ? (dateZoneName() ? `In ${dateZoneName()} (Settings → Library)` : "As written in each file (Settings → Library)") : undefined} onClick={() => !columnMove.wasDrag() && sortBy(c.id as LibraryQuery["sort"])}>
                  {c.title}
                  {sort === c.id ? (order === "asc" ? " ▴" : " ▾") : ""}
                </button>
                <ColumnResizer
                  column={c.title}
                  neighbour={i < columns.length - 1}
                  onPointerDown={(e) => resizeColumn(e, i)}
                  onStep={(d, withNeighbour) => setColumnWidth(i, widthsNow()[i] + d, withNeighbour)}
                  onDoubleClick={() => titleWidth(i)}
                />
              </div>
            ))}
          </div>
          <div className="library-rows" style={{ height: (total ?? 0) * ROW_H }}>
            {Array.from({ length: Math.max(0, Math.min(total ?? 0, (lastPage + 1) * PAGE) - firstPage * PAGE) }, (_, k) => {
              const i = firstPage * PAGE + k;
              const top = i * ROW_H;
              if (top + ROW_H < view.top - ROW_H * 5 || top > view.top + view.height + ROW_H * 5) return null;
              const r = rowAt(i);
              if (!r)
                return (
                  <div key={`empty-${i}`} className="library-row loading" style={{ top, gridTemplateColumns: gridColumns }} role="row" aria-rowindex={i + 1}>
                    <div className="muted">…</div>
                  </div>
                );
              return (
                <div
                  key={r.path}
                  className={
                    "library-row" +
                    (r.path === selected || chosen.includes(r.path) ? " selected" : "") +
                    (r.error ? " unreadable" : "") +
                    (r.away ? " away" : "") +
                    (r.star ? " starred" : "") +
                    (r.conflict ? " conflict" : "")
                  }
                  style={{ top, gridTemplateColumns: gridColumns }}
                  role="row"
                  aria-rowindex={i + 1}
                  aria-selected={r.path === selected || chosen.includes(r.path)}
                  title={r.error ? `Can't be read: ${r.error}` : r.conflict ? CONFLICT_TIP : r.path}
                  onClick={(e) => {
                    if (pointing) {
                      const entry = pointing;
                      setPointing(null);
                      run(api.libraryMissingResolve(entry, r.path), `The labels of ${entry.name} now belong to ${r.name}`);
                      return;
                    }
                    clickRow(e, r);
                    scroller.current?.focus({ preventScroll: true });
                  }}
                  onDoubleClick={() => exploreRow(r)}
                  onContextMenu={(e) => rowMenu(e, r)}
                  draggable
                  onDragStart={(e) => {
                    // onto a label on the left: the selected files (this one when it isn't selected)
                    const paths = chosen.includes(r.path) ? chosen : [r.path];
                    e.dataTransfer.setData(DRAG_FILES, JSON.stringify(paths));
                    e.dataTransfer.effectAllowed = "copy";
                  }}
                >
                  {columns.map((c) => (
                    <div
                      key={c.id}
                      role="gridcell"
                      className={c.plugin ? "cell-plugin" : `cell-${c.id}` + (c.id === "date" && r.date_from_file ? " muted" : "")}
                      title={c.plugin ? pluginCellTip(r, c.plugin) : cellTip(r, c.id as LibraryColumn)}
                    >
                      {c.plugin ? pluginCellText(r, c.plugin) : null}
                      {c.id === "name" && r.error ? (
                        <span className="mark-conflict" aria-label="can't be read">
                          ⚠{" "}
                        </span>
                      ) : null}
                      {c.id === "name" && r.conflict ? (
                        <span className="mark-conflict" title={CONFLICT_TIP} aria-label="differs from its copy">
                          ⚠{" "}
                        </span>
                      ) : null}
                      {c.id === "name" && r.away ? (
                        <span className="mark-away small" title={`Its folder ${r.away} can't be reached now: it stays listed as it was, and can't be opened until it is back`}>
                          not reachable ·{" "}
                        </span>
                      ) : null}
                      {c.id === "name" && r.star ? <span className="mark-star" aria-label="starred">★ </span> : null}
                      {c.id === "name" && madeFromSearched(r, q) ? <span className="mark-made-from muted small" title="This file was made from the file with the id searched for">made from this file · </span> : null}
                      {c.plugin ? null : c.id === "project" || c.id === "users" || c.id === "tags" ? <LabelCells labels={c.id === "project" ? (r.project ? [r.project] : []) : r[c.id]} /> : c.id === "date" && shortDates ? shortDay(createdText(r)) : cellText(r, c.id as LibraryColumn)}
                      {c.id === "name" && fileAfterTitle && fileBeside(r.title, r.path) ? (
                        <span className="mark-file muted small" title="The file name (the title differs from it)">
                          {" "}
                          · {r.name}
                        </span>
                      ) : null}
                      {c.id === "name" && r.writing ? <WritingMark writing={r.writing} /> : null}
                      {c.id === "name" && r.copies > 0 && !r.conflict ? (
                        <span className="mark-copies muted small" title="The same measurement is also elsewhere (labels are shared)">
                          {" "}
                          {r.copies + 1} copies
                        </span>
                      ) : null}
                    </div>
                  ))}
                </div>
              );
            })}
          </div>
          </>
          )}
          {total === 0 && (
            <div className="library-empty muted">
              {state.roots.length === 0
                ? "No folders yet: add one under Folders (+ Add folder)."
                : filtered
                  ? (
                      <>
                        {idInSearch(q) ? "No file with this id in the open folders. Add the folder that holds it (+ Add folder)." : "No file matches the search."}{" "}
                        <button className="link" onClick={clearAll}>
                          Clear the search
                        </button>
                      </>
                    )
                  : status?.indexing || !status?.scans
                    ? "Looking for data files…"
                    : "No data files (.lbd) in this folder."}
            </div>
          )}
        </div>
      </section>

      <section className="library-detail" ref={detailPane} aria-label="The selected file">
        {onePane && (
          <button className="link back" onClick={() => setDetailOpen(false)}>
            ← Back to the list
          </button>
        )}
        {showMissing ? (
          <MissingPanel
            generation={generation}
            onClose={() => setShowMissing(false)}
            onPoint={(m) => {
              setPointing(m);
              setShowMissing(false);
            }}
            onDiscardAll={async () => {
              try {
                const d = await api.libraryDiscardMissing(true);
                const away = status?.unreachable?.filter((f) => f.open) ?? [];
                setConfirm({
                  title: `Discard the labels of all ${d.discarded} missing files?`,
                  danger: true,
                  action: "Discard all",
                  body: (
                    <div className="remove-summary">
                      <p>They are taken out of their folders' label files:</p>
                      <ul>
                        {d.folders.map((f) => (
                          <li key={f.folder}>
                            <code>{f.folder}</code>: {f.count === 1 ? "1 file" : `${f.count} files`}
                          </li>
                        ))}
                      </ul>
                      {away.length > 0 && (
                        <Warning>
                          {away.map((f) => baseName(f.folder)).join(", ")} can't be reached now: a missing file may be there. Check again once {away.length === 1 ? "it is" : "they are"} back before
                          discarding.
                        </Warning>
                      )}
                      <p>The data files keep the labels written into them: a file found again later gets them back. This can't be undone.</p>
                    </div>
                  ),
                  onConfirm: () => run(api.libraryDiscardMissing(false), "Discarded the labels of the missing files"),
                });
              } catch (e) {
                toast((e as Error).message, "error");
              }
            }}
            onDiscard={(m) =>
              setConfirm({
                title: "Discard these labels?",
                text: `The labels of ${m.name} (its file can't be found) are removed from ${m.folder}. The data files are not touched.`,
                action: "Discard",
                danger: true,
                onConfirm: () => run(api.libraryMissingResolve(m, null)),
              })
            }
          />
        ) : chosen.length > 1 ? (
          <div className="file-view">
            <FileHead title={`${chosen.length} files selected`} />
            {leftOut > 0 && (
              <p className="library-left-out small muted" role="note">
                {leftOut === chosen.length ? "None of them is" : `${leftOut} of them ${leftOut === 1 ? "isn't" : "aren't"}`} in the list now: the
                search leaves {leftOut === 1 ? "it" : "them"} out. They stay selected; a change here reaches every one.
              </p>
            )}
            <PluginActionsBox paths={chosen} />
            <LabelsEditor rows={chosenRows()} facets={facets} login={state.login} onChange={(c) => label(chosenRows().map((r) => r.path), c)} />
          </div>
        ) : selected ? (
          <SelectedFile
            path={selected}
            row={selectedRow}
            generation={generation}
            onOpenIn={onOpenIn}
            preview={!pictures}
            onFollow={(to) => {
              setFollowedTo({ from: selected, to });
              setChosen([to]);
              onSelect(to);
            }}
            star={selectedRow && !selectedRow.error ? { on: selectedRow.star, toggle: () => label([selectedRow.path], { star: !selectedRow.star }) } : undefined}
            labels={
              selectedRow && !selectedRow.error ? (
                <LabelsEditor compact rows={[selectedRow]} facets={facets} login={state.login} onChange={(c) => label([selectedRow.path], c)} />
              ) : undefined
            }
            actions={selectedRow && !selectedRow.error ? <PluginActionsBox paths={[selectedRow.path]} /> : undefined}
            status={
              selectedRow?.writing && (
                <WritingBox
                  row={selectedRow}
                  onRecovered={(path) => {
                    setChosen([path]);
                    onSelect(path);
                  }}
                />
              )
            }
          >
            {followedTo?.to === selected && (
              <p className="library-followed small" role="note">
                {folderOf(followedTo.from) === folderOf(followedTo.to) ? "Renamed outside LBD" : "Moved outside LBD"}: it was{" "}
                <code>{baseName(followedTo.from)}</code>, now <code>{baseName(followedTo.to)}</code>
                {folderOf(followedTo.from) === folderOf(followedTo.to) ? "" : ` in ${folderOf(followedTo.to)}`}.
              </p>
            )}
            {leftOut > 0 && (
              <p className="library-left-out small muted" role="note">
                Not in the list now: the search leaves this file out. It stays selected until you click another one.
              </p>
            )}
            {selectedRow && !selectedRow.error && (
              <>
                {selectedRow.labels_problem && (
                  <Warning className="library-labels-note">
                    Labels not yet in the data file: {selectedRow.labels_problem} They are kept in the folder's label file, and
                    written into the data file as soon as it can be changed.
                  </Warning>
                )}
                {(selectedRow.copies > 0 || !!selectedRow.conflict) && (
                  <SameIdBox
                    row={selectedRow}
                    generation={generation}
                    onShow={(path) => {
                      // the other copy may be in another folder: every folder, not only copies that differ
                      editSearch((text, parts) => {
                        const own = [readBox(parts, "in").own, readBox(parts, "attention").own];
                        return withEdits(text, own.filter((p): p is SearchPart => !!p).map((part) => ({ part, written: null })));
                      });
                      setChosen([path]);
                      onSelect(path);
                    }}
                    onNew={() => askNewMeasurement(selectedRow)}
                    onSame={() => run(api.libraryResolve(selectedRow.path, "same"), "They count as the same measurement again")}
                    onTrash={() => askTrash(selectedRow.path)}
                  />
                )}
              </>
            )}
          </SelectedFile>
        ) : (
          <div className="empty">
            <h2>No file selected</h2>
            <p>Click a file to see what is inside it; double-click (or Enter) to explore it. ↑ ↓ step through the list.</p>
          </div>
        )}
      </section>
      {menu && <ContextMenu menu={menu} onClose={closeMenu} />}
      {confirm && <ConfirmDialog request={confirm} onClose={() => setConfirm(null)} />}
      {savingCsv && <ExportDialog sources={[]} file={savingCsv} onClose={() => setSavingCsv(null)} onSaved={(paths) => toast(`Saved ${paths.join(", ")}`)} />}
    </div>
  );
}

// ---- left: the open folders, with counts

/** How every filter list chooses, said where a name is pointed at. */
const CHOICE_TIP = "Click: only this · Ctrl+click (⌘ on macOS): add or take away · Shift+click: from the last clicked to here";

/** A filter list's clicks by the one rule (listChoice.ts). `entry(k)` gives an entry's name button
 *  its props and puts the entry into the list's order as it is drawn: a name is drawn before the
 *  entries inside it, and folded entries' insides aren't drawn, so the order is the order shown. */
function useListClick(chosen: string[], onChoose: (chosen: string[], keys: ChoiceKeys) => void) {
  const anchor = useRef<string | null>(null);
  const order: string[] = [];
  const entry = (k: string, instead?: () => void) => {
    order.push(k);
    return {
      // Shift+click on a name would also select the text up to it: not in a filter list
      onMouseDown: (e: MouseEvent) => e.shiftKey && e.preventDefault(),
      onClick: (e: MouseEvent) => {
        if (instead) return instead();
        const keys = choiceKeys(e);
        const next = clickChoice(chosen, order, anchor.current, k, keys);
        anchor.current = next.anchor;
        onChoose(next.chosen, keys);
      },
    };
  };
  /** Every entry unchosen (All folders, Any date): the next Shift+click starts afresh. */
  const clear = () => {
    anchor.current = null;
  };
  return { entry, clear };
}

function LibraryFolders({
  addAsked,
  hideButton,
  roots,
  facets,
  chosen,
  typed,
  onFolders,
  onRootsChanged,
  kinds,
  platform,
  onMenu,
  onConfirm,
}: {
  /** grows when ☰ → File → Add a folder… asks: the Add folder form opens */
  addAsked: number;
  /** the button that hides the sidebar (in its first heading) */
  hideButton: ReactNode;
  roots: string[];
  facets: LibraryFacets | null;
  /** the chosen folders, as the tree writes their paths (none: all folders) */
  chosen: string[];
  /** parts of the search about folders this tree can't show (typed: "+ 1 typed filter") */
  typed: number;
  /** the folders chosen now (none: all), and the keys held at the click */
  onFolders: (chosen: string[], keys: ChoiceKeys) => void;
  onRootsChanged: (roots: string[], kinds?: Record<string, FolderKind>) => void;
  /** where each open folder is kept, of those that were said */
  kinds: Record<string, FolderKind>;
  platform: string;
  onMenu: (m: MenuAt) => void;
  onConfirm: (r: ConfirmRequest) => void;
}) {
  const toast = useToast();
  const [adding, setAdding] = useState(roots.length === 0);
  const pathInput = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (addAsked) setAdding(true);
  }, [addAsked]);
  // the path box gets the focus once it is shown (after the menu that asked gave its focus back)
  useEffect(() => {
    if (addAsked && adding) window.setTimeout(() => pathInput.current?.focus(), 0);
  }, [addAsked, adding]);
  const [open, setOpen] = useState<Set<string>>(new Set());
  const trees = facets?.folders ?? roots.map((r) => ({ path: r, name: baseName(r), count: 0, children: [] }));
  const total = facets?.total ?? 0;
  const windows = platform === "win32";
  const list = useListClick(chosen, onFolders);
  const none: ChoiceKeys = { add: false, range: false };
  const isChosen = (path: string) => chosen.includes(path);
  const only = (path: string) => chosen.length === 1 && chosen[0] === path;

  const addRoot = async (path: string, kind: FolderKind) => {
    onRootsChanged((await api.addRoot(path, kind)).roots, { ...kinds, [path]: kind });
    setAdding(false);
  };
  const setKind = async (path: string, kind: FolderKind) => {
    onRootsChanged(roots, (await api.setFolderKind(path, kind)).folder_kinds);
    toast(`${baseName(path)}: ${FOLDER_KINDS[kind].short}. ${FOLDER_KINDS[kind].does}`);
  };
  const removeRoot = async (path: string) => {
    onRootsChanged((await api.removeRoot(path)).roots);
    // the chosen folders in it leave the search with it
    const kept = chosen.filter((c) => !isInside(c, path, windows));
    if (kept.length < chosen.length) onFolders(kept, none);
  };
  /** Ask first, saying what leaves the Library with it (nothing on disk changes). */
  const askRemove = async (f: LibraryFolder) => {
    let s: RootSummary;
    try {
      s = await api.rootSummary(f.path);
    } catch (e) {
      toast((e as Error).message, "error");
      return;
    }
    const n = (k: number, one: string, many = one + "s") => `${k} ${k === 1 ? one : many}`;
    const only = s.labels_only_here;
    const onlyText = [
      only.project.length && n(only.project.length, "project"),
      only.users.length && n(only.users.length, "user"),
      only.tags.length && n(only.tags.length, "tag"),
    ].filter(Boolean);
    onConfirm({
      title: `Remove "${f.name}" from the Library?`,
      danger: true,
      action: "Remove",
      body: (
        <div className="remove-summary">
          <p className="dialog-path small muted">{f.path}</p>
          <ul>
            <li>
              <strong>{n(s.files, "file")}</strong> {s.files === 1 ? "leaves" : "leave"} the Library and the Files sidebar{s.labelled ? ` (${s.labelled} of them with labels)` : ""}.
            </li>
            {onlyText.length > 0 && <li>{onlyText.join(", ")} that only these files have are no longer listed.</li>}
            {s.pages > 0 && <li>{n(s.pages, "open browser tab shows", "open browser tabs show")} files in it; they can no longer read them.</li>}
            {s.inside.length > 0 && <li>{n(s.inside.length, "folder")} inside it that you added separately stay.</li>}
          </ul>
          <p>Nothing on disk is changed: the files and their labels stay in the folder, and come back if you add it again.</p>
        </div>
      ),
      onConfirm: () => removeRoot(f.path),
    });
  };
  // the notice of a folder that can't be found asks the same (AwayNotice: Remove from the Library…)
  useEffect(() => {
    const ask = (e: Event) => {
      const path = (e as CustomEvent<string>).detail;
      void askRemove({ path, name: baseName(path), count: 0, children: [] });
    };
    window.addEventListener(REMOVE_ROOT_EVENT, ask);
    return () => window.removeEventListener(REMOVE_ROOT_EVENT, ask);
  });
  const folderMenu = (e: MouseEvent | KeyboardEvent, f: LibraryFolder, isRoot: boolean) => {
    e.preventDefault();
    e.stopPropagation();
    onMenu(
      menuAt(e, [
        ...fileEntries(f.path, platform, toast),
        { label: only(f.path) ? "Show all folders" : "Show only this folder", onClick: () => onFolders(only(f.path) ? [] : [f.path], none) },
        ...(isRoot
          ? ([{ label: `Kept: ${kinds[f.path] ? FOLDER_KINDS[kinds[f.path]].short : "not said"}…`, title: "Where this folder is kept: only here, synced, or online only", onClick: () => onConfirm(changeKindRequest(f.path, kinds[f.path] ?? null, (k) => setKind(f.path, k))) }] as MenuEntry[])
          : []),
        ...(isRoot ? (["-", { label: "Remove from the Library…", danger: true, onClick: () => askRemove(f) }] as MenuEntry[]) : []),
      ]),
    );
  };
  const toggle = (path: string) =>
    setOpen((o) => {
      const n = new Set(o);
      if (n.has(path)) n.delete(path);
      else n.add(path);
      return n;
    });

  // open folders start unfolded (their key in `open` folds them); the folders inside start folded
  const unfolded = (f: LibraryFolder, isRoot: boolean) => (isRoot ? !open.has("-" + f.path) : open.has(f.path));
  const node = (f: LibraryFolder, depth: number, isRoot: boolean) => (
    <li key={f.path} role="treeitem" aria-expanded={f.children.length ? unfolded(f, isRoot) : undefined} aria-selected={isChosen(f.path)}>
      <div
        className={"library-folder" + (isChosen(f.path) ? " active" : "") + (isRoot ? " root" : "")}
        style={indent(depth)}
        onContextMenu={(e) => folderMenu(e, f, isRoot)}
        onKeyDown={(e) => isMenuKey(e) && folderMenu(e, f, isRoot)}
      >
        {f.children.length ? (
          <button className="link twisty" aria-label={(unfolded(f, isRoot) ? "Fold " : "Unfold ") + f.name} onClick={() => toggle(isRoot ? "-" + f.path : f.path)}>
            <FoldMark open={unfolded(f, isRoot)} />
          </button>
        ) : (
          <span className="twisty" />
        )}
        <button className="link folder-name" title={`${f.path}\n${CHOICE_TIP}\nRight-click (or ⋯) for more`} {...list.entry(f.path)}>
          {isRoot && <FolderIcon />}
          {f.name}
        </button>
        <button className="link row-more" aria-label={`More for ${f.name}`} title="More: show in the file manager, copy the path, remove from the Library" onClick={(e) => folderMenu(e, f, isRoot)}>
          ⋯
        </button>
        <span className="count">{f.count}</span>
      </div>
      {f.children.length > 0 && unfolded(f, isRoot) && <ul role="group" style={guide(depth)}>{f.children.map((c) => node(c, depth + 1, false))}</ul>}
    </li>
  );

  return (
    <div className="library-folders">
      <div className="panel-head">
        <h2>
          Folders <TypedFilters count={typed} />
        </h2>
        <div className="actions">
          <button onClick={() => setAdding((a) => !a)} aria-expanded={adding}>
            + Add folder
          </button>
          {hideButton}
        </div>
      </div>
      {adding && (
        <div className="add-folder">
          <FolderAdd taken={roots} onAdd={addRoot} input={pathInput} narrow />
        </div>
      )}
      <ul className="library-tree" role="tree" aria-label="Folders" aria-multiselectable="true">
        <li role="treeitem" aria-selected={chosen.length === 0}>
          <div className={"library-folder" + (chosen.length === 0 ? " active" : "")} style={{ paddingLeft: 8 }}>
            <span className="twisty" />
            <button
              className="link folder-name"
              onClick={() => {
                list.clear();
                onFolders([], none);
              }}
            >
              All folders
            </button>
            <span className="row-more" aria-hidden="true" />
            <span className="count">{total}</span>
          </div>
        </li>
        {trees.map((t) => node(t, 0, true))}
      </ul>
    </div>
  );
}

/** The folder picture in front of an open folder's name. */
function FolderIcon() {
  return (
    <svg className="folder-icon" width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.4" aria-hidden="true">
      <path d="M1.8 3.5h4l1.5 1.5h6.9v8H1.8z" />
    </svg>
  );
}

/** A tree row's indent at `depth`, and the guide line of the group under a row at `depth` (at
 * the middle of that row's twisty; styles.css draws it). */
function indent(depth: number): CSSProperties {
  return { paddingLeft: 8 + depth * 16 };
}
function guide(depth: number): CSSProperties {
  return { "--d": depth } as CSSProperties;
}

// ---- left: the date tree (year → month → day), from each file's `created`

/** The date tree with the chosen date in it ("2026", "2026-03" or "2026-03-14"), with 0 where no
 *  file has it. */
function withDate(dates: LibraryFacets["dates"], date: string): LibraryFacets["dates"] {
  const [y, m, d] = date.split("-");
  if (!y || !/^\d{4}$/.test(y)) return dates;
  const out: LibraryFacets["dates"] = { ...dates, [y]: { ...(dates[y] ?? {}) } };
  if (m) {
    out[y][m] = { ...(out[y][m] ?? {}) };
    if (d && out[y][m][d] === undefined) out[y][m][d] = 0;
  }
  return out;
}

/** Every year, month and day of the date tree, newest first as it shows them (folded or not). */
function dateEntries(dates: LibraryFacets["dates"]): string[] {
  const out: string[] = [];
  const newest = (o: object) => Object.keys(o).sort().reverse();
  for (const y of newest(dates)) {
    out.push(y);
    for (const m of newest(dates[y])) {
      out.push(`${y}-${m}`);
      for (const d of newest(dates[y][m])) out.push(`${y}-${m}-${d}`);
    }
  }
  return out;
}

function DateTree({
  dates: found,
  ticked,
  filtered,
  typed,
  onDates,
}: {
  dates: LibraryFacets["dates"];
  /** the date box's ticks (searchText.ts readBox): entries, or a range `from..to` */
  ticked: string[];
  filtered: boolean;
  typed: number;
  /** the entries chosen now (none: any date), every day the tree has, and the keys held at the click */
  onDates: (chosen: string[], days: string[], keys: ChoiceKeys) => void;
}) {
  const [open, setOpen] = useState<Set<string>>(new Set());
  // a chosen year, month or day stays in the tree, with 0, when no file of the search has it
  // (F-1209): it can be seen, and unticked, where it was ticked
  const dates = ticked.filter((t) => !t.includes("..")).reduce(withDate, found);
  const entries = dateEntries(dates);
  const chosen = datesChosen(ticked, entries);
  const days = entries.filter((e) => e.length === 10);
  const list = useListClick(chosen, (next, keys) => onDates(next, days, keys));
  // the year and month a chosen entry is in are unfolded, so it is seen (not a chosen month
  // itself: a click doesn't change the order a Shift+click's range counts in)
  const chosenKey = chosen.join(" ");
  useEffect(() => {
    if (!chosenKey) return;
    const outer = chosenKey.split(" ").flatMap((c) => {
      const [y, m, d] = c.split("-");
      return [...(m ? [y] : []), ...(d ? [`${y}-${m}`] : [])];
    });
    setOpen((o) => new Set([...o, ...outer]));
  }, [chosenKey]);
  const toggle = (k: string) =>
    setOpen((o) => {
      const n = new Set(o);
      if (n.has(k)) n.delete(k);
      else n.add(k);
      return n;
    });
  const pick = (k: string) => ({ title: CHOICE_TIP, ...list.entry(k) });
  const isChosen = (k: string) => chosen.includes(k);
  const years = Object.keys(dates).sort().reverse();
  const sum = (o: { [k: string]: number | { [k: string]: number } }): number =>
    Object.values(o).reduce<number>((n, v) => n + (typeof v === "number" ? v : sum(v)), 0);
  return (
    <div className="library-dates">
      <div className="panel-head">
        <h2>
          Date <TypedFilters count={typed} />
        </h2>
        {ticked.length > 0 && (
          <button
            className="link small"
            onClick={() => {
              list.clear();
              onDates([], days, { add: false, range: false });
            }}
          >
            Any date
          </button>
        )}
      </div>
      {years.length === 0 ? (
        <p className="muted small pad">{filtered ? "None in these results." : "No dates here."}</p>
      ) : (
        <ul className="library-tree" role="tree" aria-label="Dates" aria-multiselectable="true">
          {years.map((y) => (
            <li key={y} role="treeitem" aria-expanded={open.has(y)} aria-selected={isChosen(y)}>
              <div className={"library-folder" + (isChosen(y) ? " active" : "")} style={indent(0)}>
                <button className="link twisty" aria-label={(open.has(y) ? "Fold " : "Unfold ") + y} onClick={() => toggle(y)}>
                  <FoldMark open={open.has(y)} />
                </button>
                <button className="link folder-name" {...pick(y)}>
                  {y}
                </button>
                <span className="count">{sum(dates[y])}</span>
              </div>
              {open.has(y) && (
                <ul role="group" style={guide(0)}>
                  {Object.keys(dates[y])
                    .sort()
                    .reverse()
                    .map((m) => {
                      const ym = `${y}-${m}`;
                      return (
                        <li key={ym} role="treeitem" aria-expanded={open.has(ym)} aria-selected={isChosen(ym)}>
                          <div className={"library-folder" + (isChosen(ym) ? " active" : "")} style={indent(1)}>
                            <button className="link twisty" aria-label={(open.has(ym) ? "Fold " : "Unfold ") + `${MONTHS[Number(m) - 1]} ${y}`} onClick={() => toggle(ym)}>
                              <FoldMark open={open.has(ym)} />
                            </button>
                            <button className="link folder-name" {...pick(ym)}>
                              {MONTHS[Number(m) - 1]}
                            </button>
                            <span className="count">{sum(dates[y][m])}</span>
                          </div>
                          {open.has(ym) && (
                            <ul role="group" style={guide(1)}>
                              {Object.keys(dates[y][m])
                                .sort()
                                .reverse()
                                .map((d) => {
                                  const ymd = `${ym}-${d}`;
                                  return (
                                    <li key={ymd} role="treeitem" aria-selected={isChosen(ymd)}>
                                      <div className={"library-folder" + (isChosen(ymd) ? " active" : "")} style={indent(2)}>
                                        <span className="twisty" />
                                        <button className="link folder-name" aria-label={`${Number(d)} ${MONTHS[Number(m) - 1]} ${y}`} {...pick(ymd)}>
                                          {Number(d)}
                                        </button>
                                        <span className="count">{dates[y][m][d]}</span>
                                      </div>
                                    </li>
                                  );
                                })}
                            </ul>
                          )}
                        </li>
                      );
                    })}
                </ul>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

// ---- right: the selected file

const WRITING_TIP = {
  measuring: "Being written by a measurement on this computer right now: it grows as data comes in.",
  elsewhere: "Being written by a measurement on another computer, synced here: it grows as the sync brings data.",
  silent: "Measured on another computer, but no sign of it came for a while: it probably stopped, or the sync is paused.",
  stopped: "Its measurement stopped before finishing (a crash, an error, or a script that ended without closing it). " +
    "Recover makes it an .lbd file with everything it holds.",
};
const WRITING_TEXT = {
  measuring: "measuring…",
  elsewhere: "measuring elsewhere…",
  silent: "no sign lately",
  stopped: "stopped before finishing",
};

/** "measuring…", "measuring elsewhere…", "no sign lately" or "stopped before finishing", next to a
 *  file being written (name.lbd.writing). */
function WritingMark({ writing }: { writing: Exclude<LibraryRow["writing"], null> }) {
  return (
    <span className={`mark-writing ${writing} small`} title={WRITING_TIP[writing]}>
      {" "}
      {WRITING_TEXT[writing]}
    </span>
  );
}

/** The folder a file is in, as written in its path. */
function folderOf(path: string): string {
  return path.slice(0, path.length - baseName(path).length).replace(/[\\/]+$/, "");
}

/** What a file being written is: its status line (MeasuringStatus: progress, Recover). */
const RESCUE_TIP = "A rescue file isn't an .lbd file: Recover… makes it one, then it opens like any file";

function WritingBox({ row, onRecovered }: { row: LibraryRow; onRecovered: (path: string) => void }) {
  return (
    <div className={`writing-box ${row.writing}`}>
      <MeasuringStatus path={row.path} onRecovered={(p, copy) => !copy && onRecovered(p)} />
      {row.finished_as && (
        <p className="small">
          This measurement is also here finished, as <code>{baseName(row.finished_as)}</code>
          {folderOf(row.finished_as) === folderOf(row.path) ? "" : ` (in ${folderOf(row.finished_as)})`}: this
          file is probably what was left of it while it was measured (a synced folder can bring it late). Recover isn't needed; once you
          have checked the finished file, this one can go.
        </p>
      )}
      {/* nothing measured: the red "can't be read" box says so, once (plan 29, item 12a) */}
      {row.error_kind !== "nothing-measured" && (
        <p className="small muted">
        {row.writing === "stopped" ? (
          <>
            Its measurement ended without finishing it. <strong>Recover…</strong> makes it{" "}
            <code>{finishedName(baseName(row.path))}</code> with everything it holds.
          </>
        ) : (
          <>
            This file is being written by a measurement and becomes{" "}
            <code>{finishedName(baseName(row.path))}</code> when it finishes. LBD doesn't change, rename or recycle it
            meanwhile.
          </>
        )}
        </p>
      )}
    </div>
  );
}

/** A rescue file (name.lbd.rescue): what it is, and Recover…, which makes it an .lbd file again
 *  when its data can make one (plan 28, item 23). Nothing is deleted: the rescue file goes to the
 *  Recycle Bin once the new file reads back. */
function RescueBox({ path, rescue, onRecovered }: { path: string; rescue: NonNullable<FileInfo["rescue"]>; onRecovered: (path: string) => void }) {
  const toast = useToast();
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const can = rescue.problems.length === 0;
  const recover = async () => {
    setBusy(true);
    try {
      const r = await api.recoverRescue(path);
      toast(`Recovered as ${baseName(r.path)}` + (r.beside ? `, beside ${baseName(r.path).replace(/ \(rescued( \d+)?\)\.lbd$/, ".lbd")}` : ""));
      if (r.kept) toast(r.kept, "warning");
      r.warnings.forEach((w) => toast(w, "warning"));
      onRecovered(r.path);
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(false);
      setAsking(false);
    }
  };
  return (
    <Warning className="rescue-box">
      <p>
        <strong>A save that failed:</strong> this is the data that couldn't be saved.
      </p>
      <p className="small">{rescue.note}</p>
      <div className="error-actions">
        {asking ? (
          <>
            <span className="small">
              Make it <code>{rescue.becomes}</code>
              {rescue.beside ? " (the existing file is kept)" : ""}? The rescue file then goes to the Recycle Bin.
            </span>{" "}
            <button className="primary" disabled={busy} onClick={recover}>
              {busy ? "Recovering…" : "Recover"}
            </button>
            <button disabled={busy} onClick={() => setAsking(false)}>
              Cancel
            </button>
          </>
        ) : (
          <button
            className="primary"
            disabled={!can}
            title={can ? `Makes it ${rescue.becomes}, an .lbd file with everything it holds` : "Its data can't make an .lbd file as it is: fix it in a script (see above)"}
            onClick={() => setAsking(true)}
          >
            Recover…
          </button>
        )}
      </div>
    </Warning>
  );
}

function SelectedFile({
  path,
  row,
  generation,
  onOpenIn,
  preview = true,
  star,
  labels,
  actions,
  status,
  onFollow,
  children,
}: {
  path: string;
  row: LibraryRow | null;
  generation: number;
  onOpenIn: (path: string, where: string) => void;
  /** show its preview (not in the picture view: the list shows the pictures) */
  preview?: boolean;
  /** its star, as a button in front of the title */
  star?: { on: boolean; toggle: () => void };
  /** its labels, beside the preview (under the description, date and size) */
  labels?: ReactNode;
  /** what the plugins can do with it, under its head */
  actions?: ReactNode;
  /** what is happening to the file (a measurement writing it): shown above its preview */
  status?: ReactNode;
  /** the file is gone from its place but the list has it (by its id) at `newPath`: select that */
  onFollow?: (newPath: string) => void;
  children?: ReactNode;
}) {
  const [info, setInfo] = useState<FileInfo | null>(null);
  const [error, setError] = useState<string | null>(null);
  const toast = useToast();
  const [readAgain, setReadAgain] = useState(0); // after Repair: read it again now
  // gone from its place (a measurement finished and was renamed, or the file was moved): not a
  // bad file; the next list says where it is (16.54)
  const [gone, setGone] = useState(false);
  // watched while shown: a measurement that finishes here is followed to its finished file, as
  // open tabs are (App's onFinished renames the selection)
  useDiskVersion("file", path);
  // read again when the file changed (its row's size or time) or another file is shown
  const version = row ? `${row.size}-${row.mtime}-${row.read}` : "";
  useEffect(() => {
    let live = true;
    setError(null);
    setGone(false);
    api
      .libraryFile(path)
      .then((i) => {
        if (!live) return;
        setInfo(i);
      })
      .catch((e) => {
        if (!live) return;
        setInfo(null);
        if (e instanceof ApiError && e.status === 404) setGone(true);
        else setError((e as Error).message);
      });
    return () => {
      live = false;
    };
    // `generation`: a file read here (headers off) fills its row; asking again is cheap (indexed)
  }, [path, version, row === null ? generation : 0, readAgain]);
  const shown = info && info.path === path ? info : null;
  // the file's id, kept while it is shown: when it is gone from its place, the list may have it
  // under another name (renamed or moved outside LBD), found by its id (F-1609)
  const idOf = useRef<{ path: string; id: string | null }>({ path, id: null });
  if (idOf.current.path !== path) idOf.current = { path, id: null };
  const knownId = row?.id ?? shown?.id ?? null;
  if (knownId) idOf.current.id = knownId;
  const [followed, setFollowed] = useState<"looking" | "none" | null>(null);
  useEffect(() => {
    setFollowed(null);
    // (a file whose folder can't be reached now isn't gone: it isn't followed elsewhere)
    if (!gone || row?.away) return;
    const id = idOf.current.id;
    if (!id || !onFollow) return void setFollowed("none");
    let live = true;
    setFollowed("looking");
    api
      .libraryList({ ...NO_FILTERS, q: `id:${id}`, sort: "name", order: "asc" }, 0, 20)
      .then((r) => {
        if (!live) return;
        const others = r.rows.filter((x) => x.path !== path && x.id === id);
        // the same folder first (a rename), else elsewhere (a move); a copy elsewhere isn't it
        const here = others.find((x) => folderOf(x.path) === folderOf(path)) ?? (others.length === 1 ? others[0] : undefined);
        if (here) onFollow(here.path);
        else setFollowed("none");
      })
      .catch(() => live && setFollowed("none"));
    return () => {
      live = false;
    };
    // `generation`: the list changed: it may have found the file by now
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [gone, path, generation]);
  const date = row ? writtenText(row, true) : shown?.created ?? "";
  return (
    <div className="file-view library-file">
      {/* the file's head as on every page (FileHead, plan 29 item 10a), with its star; the file name
          is in the path line (F-1212) */}
      <FileHead
        lead={
          star && (
            <button className={"star-icon" + (star.on ? " on" : "")} aria-pressed={star.on} aria-label={star.on ? "Starred (click: unstar)" : "Star"} title="Star (Space in the list)" onClick={star.toggle}>
              {star.on ? "★" : "☆"}
            </button>
          )
        }
        title={mainName(shown?.title || row?.title, path)}
        actions={
          <>
            {/* a file that can't be read can't be opened either: said, not offered (F-1211) */}
            <button className="primary" onClick={() => onOpenIn(path, "explore")} disabled={!!row?.error || isRescue(path) || !!row?.away} title={row?.away ? awayWords(row.away) : row?.error ? UNREADABLE_TIP : isRescue(path) ? RESCUE_TIP : undefined}>
              Open in Explore
            </button>
            <button
              onClick={() => onOpenIn(path, "figure")}
              disabled={isLive(path) || !!row?.error || isRescue(path) || !!row?.away}
              title={row?.away ? awayWords(row.away) : row?.error ? UNREADABLE_TIP : isRescue(path) ? RESCUE_TIP : isLive(path) ? LIVE_FIGURE_TIP : undefined}
            >
              Open in Figure
            </button>
          </>
        }
      />
      {/* the date and the path under the head, always (the narrow right column has no room for
          the path in it; the file name is in the path, F-1212) */}
      <div className="file-sub small">
        {date && (
          <span className="file-date" title={row?.date_from_file ? `The file's own date: the file has no date of its own${row.read ? "" : " read yet"}` : undefined}>
            {date}
            {row?.date_from_file ? <span className="muted"> (file date)</span> : null}
          </span>
        )}
        <PathLine path={path} />
      </div>
      {actions}
      {(error || row?.error) && (
        <Problem className="library-read-problem">
          <strong>This file can't be read.</strong> {plainReadError(error ?? row?.error ?? "", row?.error ? row.error_kind : null)}
          {needsRepair(error ?? row?.error) && (
            <div className="error-actions">
              <RepairButton
                path={path}
                onRepaired={() => {
                  toast(`Repaired ${baseName(path)}`);
                  setReadAgain((n) => n + 1);
                }}
                onError={(m) => toast(m, "error")}
              />
            </div>
          )}
          <details className="small">
            <summary>Details</summary>
            <code className="path">{error ?? row?.error}</code>
          </details>
        </Problem>
      )}
      {row?.away && (
        <Warning className="library-away-note">
          {awayWords(row.away)} What it shows is what the Library knew of it.
        </Warning>
      )}
      {/* what LBD's reader said reading it, in its words (plan 28, item 22) */}
      {shown && shown.warnings?.length > 0 && (
        <Warning className="file-warnings" items={shown.warnings} label="What LBD said reading this file" title={(n) => `⚠ ${n} note${n === 1 ? "" : "s"} from reading this file`} />
      )}
      {shown?.rescue && <RescueBox path={path} rescue={shown.rescue} onRecovered={(p) => onFollow?.(p)} />}
      {status}
      <div className="file-top">
        {preview && !row?.error && !isRescue(path) && !row?.away && <PreviewBox path={path} version={`${version}-${generation}`} stopped={row?.writing === "stopped"} />}
        <div className="file-facts">
          {shown && <FileFacts info={shown} />}
          {labels}
        </div>
      </div>
      {children}
      {gone && !error && !row?.away && (
        <p className="muted" role="status">
          {followed === "none"
            ? "It isn't here any more: renamed, moved or deleted outside LBD, and the list has no file with its id. Pick it again in the list once it is back."
            : "This file isn't at this place any more (renamed, moved, or its measurement finished): looking for it in the list…"}
        </p>
      )}
      {!shown && !error && !gone && !row?.away && <p className="muted">Reading…</p>}
      {shown && <FileDetails info={shown} metaFilter layout="library" />}
    </div>
  );
}

/** Why a file in a folder that can't be reached now can't be opened (plan 29 item 4). */
function awayWords(folder: string): string {
  return `${baseName(folder)} can't be reached now (deleted, offline or moved?): this file can't be opened until it is back.`;
}

/** What a read error means, in plain words (the technical message stays under Details). */
function plainReadError(e: string, kind: LibraryRow["error_kind"]): string {
  // the kind the Library's index told from what the reader found (plan 29, item 3), first
  if (kind === "nothing-measured") return "Nothing was measured into it: its measurement stopped before its first point, or hasn't written one yet. There is nothing to show or recover.";
  if (kind === "left-open") return "A program stopped while writing or changing it, so HDF5 still marks it as open for writing. Its data is most likely intact: Recover or Repair puts it right.";
  if (kind === "cut-off") return "It is damaged or incomplete (it ends early, e.g. a copy that didn't finish): copy it again from where it came from, or use a backup.";
  if (kind === "newer") return "It was written by a newer LBD, in a format this version can't read: update LBD.";
  // read now on its own (no kind from the index): as before
  // a file being written that stopped before its first point: the reader's words (plan 28, item 24)
  if (/nothing was measured yet/i.test(e)) return e.replace(/^.*?: nothing/, "Nothing") + ".";
  if (needsRepair(e)) return "A program stopped while changing it, so HDF5 still marks it as open for writing. Its data is most likely intact: Repair puts it right.";
  if (/is open for writing in/i.test(e)) return "Another program has it open for writing; close it there, then look again.";
  if (/truncated|eof|end of file|unable to (synchronously )?open file/i.test(e))
    return "It is damaged or incomplete (it ends early, e.g. a copy that didn't finish): copy it again from where it came from, or use a backup.";
  if (/not inside one of your folders/i.test(e)) return "It is no longer inside one of your folders.";
  if (/no such file|not found|not a file|doesn't exist/i.test(e)) return "It isn't there any more.";
  if (/permission|access is denied/i.test(e)) return "This computer's user may not read it: ask whoever manages the folder, or copy it somewhere you may read.";
  return "It isn't an .lbd file this version of LBD can read: replace it with a good copy (a backup), or move it out of the folder.";
}

// ---- previews (plan 8c, previews.py)

/** The previews answered in this browser tab, by file and version (plan 32, item 7): a card or
 *  the selected file's box made again (scrolling, coming back to the Library) shows its picture,
 *  or why it can't have one, at once, without asking again (one being drawn, or previews off, is asked
 *  for again). The oldest are let go beyond PICTURES_KEPT; a picture still on screen stays drawn
 *  (the browser has it). */
const keptPictures = new Map<string, { preview: Preview; url: string | null }>();
const PICTURES_KEPT = 400;

function keepPicture(key: string, preview: Preview, url: string | null): void {
  const before = keptPictures.get(key);
  if (before?.url && before.url !== url) URL.revokeObjectURL(before.url);
  keptPictures.delete(key); // (to the end: the newest)
  keptPictures.set(key, { preview, url });
  for (const [old, kept] of keptPictures) {
    if (keptPictures.size <= PICTURES_KEPT) break;
    keptPictures.delete(old);
    if (kept.url) URL.revokeObjectURL(kept.url);
  }
}

/** A file's preview, asked for again when `version` changes (or `nonce`: asked for again, not
 * taken from the pictures kept); asked again while it is drawn. `now`: the selected file (drawn
 * first); else a picture in view (drawn after it). */
function usePreview(path: string, version: string, now: boolean, nonce = 0): { preview: Preview | null; url: string | null; error: string | null } {
  const keyOf = (n: number) => `${path}|${version}|${n}`;
  const [got, setGot] = useState<{ path: string; preview: Preview; url: string | null } | null>(() => {
    const kept = keptPictures.get(keyOf(nonce));
    return kept ? { path, ...kept } : null;
  });
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const key = keyOf(nonce);
    const kept = keptPictures.get(key);
    if (kept && nonce === 0) return void setGot({ path, ...kept }); // drawn before: nothing to ask
    let live = true;
    let timer = 0;
    const stop = new AbortController();
    const ask = () =>
      api
        .libraryPreview(path, now, stop.signal)
        .then((p) => {
          const url = p.picture ? URL.createObjectURL(p.picture) : null;
          if (p.picture || p.state === "error" || p.state === "writing") keepPicture(key, p, url); // (not "drawing", nor "off": may change)
          if (!live) return;
          setError(null);
          setGot({ path, preview: p, url });
          if (!p.picture && p.state === "drawing") timer = window.setTimeout(ask, now ? 400 : 1500);
        })
        .catch((e) => {
          if (live && (e as Error).name !== "AbortError") setError((e as Error).message);
        });
    ask();
    return () => {
      live = false;
      stop.abort();
      window.clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, version, now, nonce]);
  const mine = got && got.path === path ? got : null; // (a new version: the old picture until it comes)
  return { preview: mine?.preview ?? null, url: mine?.url ?? null, error };
}

const dateTime = localTime; // as every date in the Library

/** The selected file's preview, with what it shows and, for a chosen one, Reset. A file being
 *  measured shows "Live" instead (`stopped`: its measurement ended without finishing it). */
function PreviewBox({ path, version, stopped = false }: { path: string; version: string; stopped?: boolean }) {
  const toast = useToast();
  const [nonce, setNonce] = useState(0);
  const { preview, url, error } = usePreview(path, version, true, nonce);
  const again = () => setNonce((n) => n + 1);
  const show = () =>
    api
      .libraryPreviewWant([path], true)
      .then(again)
      .catch((e) => toast((e as Error).message, "error"));
  const reset = () =>
    api
      .libraryPreviewReset(path)
      .then(again)
      .catch((e) => toast((e as Error).message, "error"));
  // the same as the menu's Update preview: drawn again of the file as it is now
  const update = () =>
    api
      .libraryPreviewUpdate([path], true)
      .then(again)
      .catch((e) => toast((e as Error).message, "error"));
  let inside: ReactNode;
  if (url) inside = <img src={url} alt="Preview of the file" />;
  else if (error) inside = <Problem inline>The preview couldn't be asked for: {error}</Problem>;
  else if (!preview || (!preview.picture && preview.state === "drawing")) inside = <span className="muted">Drawing the preview…</span>;
  else if (!preview.picture && preview.state === "off")
    inside = (
      <span className="muted">
        Previews are off (⚙ Settings → Library).{" "}
        <button onClick={show}>Show preview</button>
      </span>
    );
  else if (!preview.picture && preview.state === "writing")
    // a file being measured: "Live" in place of its picture, which it gets once it is finished
    inside = stopped ? (
      <span className="muted">No preview while it isn't finished; it gets one once it is recovered.</span>
    ) : (
      <span className="muted">
        <strong className="preview-live">Live</strong> — no preview while it is being measured; it gets one once it is finished.
      </span>
    );
  else if (!preview.picture)
    // a reason that already says so ("No preview while …") is shown as it is
    inside = <span className="muted">{/^no preview\b/i.test(preview.reason ?? "") ? preview.reason : `No preview: ${preview.reason}`}</span>;
  // nothing to show (being written, can't be drawn, previews off): one line, not an empty box
  if (!url && (error || (preview && !preview.picture && preview.state !== "drawing")))
    return (
      <div className="library-preview preview-none small" aria-label="Preview">
        {inside}
      </div>
    );
  return (
    <div className="library-preview" aria-label="Preview">
      <div className="preview-box" data-state={url ? "picture" : preview && !preview.picture ? preview.state : "asking"}>
        {inside}
      </div>
      {preview?.picture && <PreviewNote preview={preview} onUpdate={update} onReset={reset} />}
    </div>
  );
}

/** The one line under the selected file's picture (22.10a): when it was drawn or chosen, Update or
 *  Reset, and an ⓘ; the explanation is the line's tooltip. */
function PreviewNote({ preview, onUpdate, onReset }: { preview: Preview & { picture: Blob }; onUpdate: () => void; onReset: () => void }) {
  const chosen = preview.source === "chosen";
  const tip = chosen
    ? [
        `Chosen in Explore on ${dateTime(preview.chosen_at)}.`,
        preview.changed_since ? "It was chosen before the file last changed: choose again in Explore to show its data now." : "",
        "It stays however Explore changes. Reset shows the automatic preview again, drawn of the file as it is now.",
      ]
    : [
        `Drawn on ${dateTime(preview.drawn_at)}.`,
        preview.changed_since ? "The file changed after it was drawn." : "",
        "It stays when the file changes; Update draws it again (right-click → Update preview does the same).",
        "To show another view here: Explore → ⋯ → Use as Library picture.",
      ];
  const title = tip.filter(Boolean).join(" ");
  // a saved view that uses a plugin: previews never run plugins, so this one is drawn without it
  const { all } = usePlugins();
  const needs = (!chosen && preview.needs) || [];
  const needsNames = needs.map((id) => all.find((p) => p.id === id)?.name ?? id).join(", ");
  return (
    <div className="preview-about small muted" title={title} data-drawn-at={chosen ? undefined : preview.drawn_at}>
      <span className="preview-about-when">{chosen ? `Chosen in Explore ${shortMoment(preview.chosen_at, false)}` : `Drawn ${shortMoment(preview.drawn_at, true)}`}</span>
      {preview.changed_since && <span className="warn">file changed since</span>}
      {needs.length > 0 && (
        <span className="warn" title={`Its saved view uses ${needsNames} (a plugin). Library previews never run plugins, so this picture is drawn without the saved view; Figure draws it whole where the plugin is on.`}>
          needs {needsNames}
        </span>
      )}
      <span aria-hidden="true">·</span>
      {chosen ? (
        <button className="link" onClick={onReset}>
          Reset
        </button>
      ) : (
        <button className="link" onClick={onUpdate}>
          Update
        </button>
      )}
      <span className="preview-about-info" role="img" aria-label="About this picture" title={title}>
        ⓘ
      </span>
    </div>
  );
}

/** A file in the picture view: its preview, name, the chosen fields and marks. */
function PictureCard({
  row,
  generation,
  selected,
  main,
  fields,
  style,
  onClick,
  onDoubleClick,
  onContextMenu,
}: {
  row: LibraryRow;
  generation: number;
  selected: boolean;
  main: "title" | "file";
  fields: LibraryColumn[];
  style: React.CSSProperties;
  onClick: (e: MouseEvent) => void;
  onDoubleClick: () => void;
  onContextMenu: (e: MouseEvent) => void;
}) {
  const { preview, url } = usePreview(row.path, `${row.size}-${row.mtime}-${generation}`, false);
  const name = main === "file" ? row.name : row.title || row.name;
  return (
    <div
      className={"library-card" + (selected ? " selected" : "") + (row.error ? " unreadable" : "") + (row.conflict ? " conflict" : "")}
      style={style}
      role="row"
      aria-selected={selected}
      title={row.error ? `Can't be read: ${row.error}` : row.conflict ? CONFLICT_TIP : fileBeside(row.title, row.path) && main === "title" ? `${row.name}\n${row.path}` : row.path}
      onClick={onClick}
      onDoubleClick={onDoubleClick}
      onContextMenu={onContextMenu}
    >
      <div className="card-picture" role="gridcell">
        {url ? (
          <img src={url} alt="" />
        ) : (
          <span className="muted small" title={row.error ?? (preview && !preview.picture ? preview.reason ?? undefined : undefined)}>
            {row.error ? "Can't be read" : row.writing && row.writing !== "stopped" ? "Live" : !preview || (!preview.picture && preview.state === "drawing") ? "Drawing…" : !preview.picture && preview.state === "off" ? "Previews are off" : "No preview"}
          </span>
        )}
      </div>
      <div className="card-name" role="gridcell" title={cellTip(row, "name")}>
        {row.conflict ? <span className="mark-conflict" aria-label="differs from its copy">⚠ </span> : null}
        {row.star ? <span className="mark-star" aria-label="starred">★ </span> : null}
        {name}
        {row.writing ? <WritingMark writing={row.writing} /> : null}
      </div>
      {fields.map((f) => {
        const text = cellText(row, f);
        return (
          <div key={f} className="card-field muted small" title={cellTip(row, f)}>
            {text || "\u00a0"}
          </div>
        );
      })}
    </div>
  );
}

/** Settings → Library: which previews are drawn, and the picture cache. */
/** Settings → Library → Draw previews of: the choices (also asked at the first start). */
export const PREVIEW_CHOICES: [PreviewMode, string][] = [
  ["all", "Every file (in the background)"],
  ["nearby", "The selected file and rows near it"],
  ["off", "Only when I click Show preview"],
];

export function PreviewSettings({ settings, onSettings }: { settings: LibrarySettings; onSettings: (s: AppState) => void }) {
  const toast = useToast();
  const [cache, setCache] = useState<{ count: number; bytes: number } | null>(null);
  // the choice shows at once; the viewer's answer (or a refusal, with the old value) follows
  const [mode, setMode] = useState(settings.previews);
  useEffect(() => setMode(settings.previews), [settings.previews]);
  const measure = useCallback(() => api.libraryPreviewCache().then(setCache).catch(() => setCache(null)), []);
  useEffect(() => {
    measure();
  }, [measure]);
  const askFirst = useAskFirst();
  const apply = async (chosen: PreviewMode) => {
    setMode(chosen);
    try {
      onSettings(await api.setLibrary({ previews: chosen }));
    } catch (e) {
      setMode(settings.previews);
      toast((e as Error).message, "error");
    }
  };
  // every file: drawn in the background, one after another: asked first, with how many (18.7)
  const choose = (chosen: PreviewMode) => {
    if (chosen !== "all" || settings.previews === "all") return void apply(chosen);
    api
      .libraryFacets("")
      .then((f) => f.total)
      .catch(() => null)
      .then((total) =>
        askFirst({
          title: "Draw previews of every file?",
          text:
            `LBD draws a picture of ${total === null ? "every file" : `each of the ${total.toLocaleString()} files`} in your open folders, ` +
            "one after another in the background, using one processor core while it draws. A large file takes a few seconds.",
          action: "Draw them",
          onConfirm: () => apply(chosen),
        }),
      );
  };
  // emptying deletes the pictures kept: asked first (18.7)
  const empty = () =>
    askFirst({
      title: "Empty the picture cache?",
      text: `${cache ? `${cache.count.toLocaleString()} picture${cache.count === 1 ? "" : "s"} (${formatBytes(cache.bytes)}) are deleted` : "The pictures kept are deleted"}; previews are drawn again as needed. Previews you chose in Explore are kept.`,
      action: "Empty",
      danger: true,
      onConfirm: async () => {
        try {
          const { freed } = await api.libraryPreviewClear();
          toast(`Emptied the picture cache (${formatBytes(freed)}); previews are drawn again as needed.`);
          measure();
        } catch (e) {
          toast((e as Error).message, "error");
        }
      },
    });
  const choices = PREVIEW_CHOICES;
  return (
    <>
      <Setting
        id="library.previews"
        name="Draw previews of"
        help={
          !settings.read_headers
            ? `"Every file" needs "Read each file's details" on: drawing every preview reads every file${settings.previews === "all" ? "; until then, the selected file and the rows near it are drawn" : ""}.`
            : "Every file: previews show at once, but every file is read."
        }
      >
        <select aria-label="Draw previews of" value={mode === "all" && !settings.read_headers ? "nearby" : mode} onChange={(e) => choose(e.target.value as PreviewMode)}>
          {choices.map(([value, label]) => (
            <option key={value} value={value} disabled={value === "all" && !settings.read_headers}>
              {label}
            </option>
          ))}
        </select>
      </Setting>
      <Setting id="library.cache" name="Picture cache" help="Drawn again as needed. Previews you chose in Explore are kept.">
        <span className="settings-value">{cache ? `${cache.count.toLocaleString()} picture${cache.count === 1 ? "" : "s"} · ${formatBytes(cache.bytes)}` : "…"}</span>
        <button onClick={empty} disabled={!cache || cache.count === 0}>
          Empty
        </button>
      </Setting>
    </>
  );
}

// ---- left: projects, users and tags (nested), starred, copies that differ, missing labels

/** What can be done to the labels in the left column: made, renamed, moved, removed; dropped. */
export interface LabelManagement {
  /** + New (under `parent`, or at the top level) */
  create: (kind: LabelKind, parent?: string) => void;
  /** right-click (or the menu key) on a label */
  menu: (e: MouseEvent | KeyboardEvent, kind: LabelKind, node: LabelNode) => void;
  /** a label dropped on another (into it) or on its heading (`to` null: to the top level) */
  dropLabel: (kind: LabelKind, from: string, to: string | null) => void;
  /** files dragged from the list onto a label: given it */
  dropFiles: (kind: LabelKind, label: string, paths: string[]) => void;
}

const DRAG_LABEL = "application/x-lbd-label";
/** The label kinds folded away in the sidebar (this browser). */
const FOLDED_KEY = "lbd-library-folded-labels";
/** "Find a label…" is shown from this many labels (all kinds). */
const FIND_FROM = 15;
export const DRAG_FILES = "application/x-lbd-files";

function LabelFilters(props: {
  facets: LibraryFacets | null;
  /** what each box shows of the search (searchText.ts readBox) */
  boxes: Record<"project" | "user" | "tag" | "starred" | "attention", BoxReading>;
  /** ★ Starred only ticked (at once after a click) */
  starred: boolean;
  /** the labels chosen now in one tree (none: no filter of that kind) */
  onLabels: (kind: "project" | "user" | "tag", labels: string[]) => void;
  /** a crossed-out label clicked (typed -tag:"x"): its part removed */
  onUncross: (kind: "project" | "user" | "tag", label: string) => void;
  onStarred: (s: boolean) => void;
  /** the entries chosen now in "Needs attention" */
  onAttention: (entries: string[]) => void;
  /** a crossed-out entry clicked (typed -is:stopped): its "without" taken out */
  onUncrossAttention: (entry: string) => void;
  onMissing: () => void;
  manage: LabelManagement;
  /** a search is on: an empty box says "None in these results", not "No tags yet" */
  filtered: boolean;
}) {
  const { facets, boxes, manage, filtered } = props;
  const { starred } = props;
  const [find, setFind] = useState("");
  const [folded, setFolded] = useState<FoldedPart[]>(() => {
    try {
      return JSON.parse(localStorage.getItem(FOLDED_KEY) ?? "[]");
    } catch {
      return [];
    }
  });
  const fold = (kind: FoldedPart) =>
    setFolded((f) => {
      const next = f.includes(kind) ? f.filter((k) => k !== kind) : [...f, kind];
      try {
        localStorage.setItem(FOLDED_KEY, JSON.stringify(next));
      } catch {
        /* storage unavailable: not remembered */
      }
      return next;
    });
  const foldProps = (kind: LabelKind) => ({ find, folded: folded.includes(kind), onFold: () => fold(kind) });
  const labelCount = facets ? flatten(facets.projects).length + flatten(facets.users).length + flatten(facets.tags).length : 0;
  return (
    <div className="library-labels">
      <div className="panel-head">
        <h2>
          Labels <TypedFilters count={boxes.starred.typed} />
        </h2>
      </div>
      <div className="library-label-switches">
        <label className="check">
          <input type="checkbox" checked={starred} onChange={(e) => props.onStarred(e.target.checked)} />★ Starred only
          <span className="count">{facets?.starred ?? 0}</span>
        </label>
        {!!facets?.missing && (
          <button className="link" onClick={props.onMissing} title="Labels whose file was renamed, moved or deleted outside LBD">
            Missing files: {facets.missing}
          </button>
        )}
      </div>
      {/* shown from FIND_FROM labels, and while it holds text: a hidden box never filters (F-1209) */}
      {(labelCount > FIND_FROM || !!find) && (
        <div className="label-find">
          <FilterBox value={find} onChange={setFind} placeholder="Find a label…" label="Find a label" />
        </div>
      )}
      <LabelTree kind="project" title="Project" empty={filtered ? "" : "No projects yet"} nodes={facets?.projects ?? []} box={boxes.project} onLabels={(l) => props.onLabels("project", l)} onUncross={(l) => props.onUncross("project", l)} manage={manage} {...foldProps("project")} />
      <LabelTree kind="users" title="Users" empty={filtered ? "" : "No users yet"} nodes={facets?.users ?? []} box={boxes.user} onLabels={(l) => props.onLabels("user", l)} onUncross={(l) => props.onUncross("user", l)} manage={manage} {...foldProps("users")} />
      <LabelTree kind="tags" title="Tags" empty={filtered ? "" : "No tags yet"} nodes={facets?.tags ?? []} box={boxes.tag} onLabels={(l) => props.onLabels("tag", l)} onUncross={(l) => props.onUncross("tag", l)} manage={manage} {...foldProps("tags")} />
      <NeedsAttention counts={facets?.attention ?? null} box={boxes.attention} onChoose={props.onAttention} onUncross={props.onUncrossAttention} folded={folded.includes("attention")} onFold={() => fold("attention")} />
    </div>
  );
}

/** The parts of the Labels column that fold (remembered in this browser). */
type FoldedPart = LabelKind | "attention";

/** The entries of "Needs attention" (plan 29, item 3), in their order; `under`: folded under "Can't
 *  be read", which chooses them all at once. */
const ATTENTION: { entry: AttentionEntry; name: string; tip: string; under?: true }[] = [
  { entry: "conflict", name: "⚠ Copies that differ", tip: "Files that look like copies of each other (the same id) but differ (is:conflict)" },
  { entry: "unreadable", name: "⚠ Can't be read", tip: "Every file the Library can't read, whatever the reason (is:unreadable)" },
  { entry: "left-open", name: "Left open (repair)", under: true, tip: "HDF5 still marks it as open for writing after its program stopped: Recover or Repair puts it right (unreadable:left-open)" },
  { entry: "cut-off", name: "Cut off", under: true, tip: "The file ends early (cut while copied, downloaded or synced): copy it again from where it came from (unreadable:cut-off)" },
  { entry: "newer", name: "Needs a newer LBD", under: true, tip: "Written in a newer major format: update LBD (unreadable:newer)" },
  { entry: "nothing-measured", name: "Nothing measured", under: true, tip: "Its measurement stopped before its first point: there is nothing in it (unreadable:nothing-measured)" },
  { entry: "other", name: "Other", under: true, tip: "Every other reason, e.g. the file breaks the LBD format: fix the program that wrote it (unreadable:other)" },
  { entry: "stopped", name: "Stopped before finishing", tip: "Measurements that ended without finishing: Recover makes them .lbd files (is:stopped)" },
  { entry: "silent", name: "No sign lately", tip: "Measured on another computer that hasn't given a sign for a while (is:silent)" },
];

/**
 * "Needs attention" (plan 29, item 3): the kinds of file that need a look, under the label trees.
 * Not labels, but like them it filters the list: clicks as in every filter list, chosen entries
 * highlighted with ✓, ⊘ for a typed "without". An entry with no file isn't shown, nor the fold when
 * nothing needs attention (unless one of its entries is chosen).
 */
function NeedsAttention({
  counts,
  box,
  onChoose,
  onUncross,
  folded,
  onFold,
}: {
  counts: Record<AttentionEntry, number> | null;
  box: BoxReading;
  onChoose: (entries: string[]) => void;
  onUncross: (entry: string) => void;
  folded: boolean;
  onFold: () => void;
}) {
  const [kindsOpen, setKindsOpen] = useState(false);
  const chosen = box.ticked;
  const crossed = box.crossed.map((c) => c.value);
  const choice = useListClick(chosen, (c) => onChoose(c));
  const marked = (e: string) => chosen.includes(e) || crossed.includes(e);
  const count = (e: AttentionEntry) => counts?.[e] ?? 0;
  const shown = ATTENTION.filter((a) => count(a.entry) > 0 || marked(a.entry));
  if (!shown.length) return null;
  // the files that need attention: those that can't be read, copies that differ, the measurements
  const total = count("conflict") + count("unreadable") + count("stopped") + count("silent");
  const kindsShown = kindsOpen || shown.some((a) => a.under && marked(a.entry));
  /** An entry's row; `inside`: the rows under it, made after its own (the list's order for Shift+click). */
  const row = (a: (typeof ATTENTION)[number], inside?: () => ReactNode) => {
    const isChosen = chosen.includes(a.entry);
    const isCrossed = crossed.includes(a.entry);
    const click = choice.entry(a.entry, isCrossed ? () => onUncross(a.entry) : undefined);
    const under = inside?.();
    const parent = a.entry === "unreadable" && shown.some((x) => x.under);
    return (
      <li key={a.entry} role="treeitem" aria-selected={isChosen} aria-expanded={parent ? kindsShown : undefined}>
        <div className={"library-folder" + (isChosen ? " active" : "")} style={indent(a.under ? 1 : 0)} data-entry={a.entry}>
          {parent ? (
            <button className="link twisty" aria-label={(kindsShown ? "Fold" : "Unfold") + " the kinds of can't be read"} onClick={() => setKindsOpen(!kindsShown)}>
              <FoldMark open={kindsShown} />
            </button>
          ) : (
            <span className="twisty" />
          )}
          <button className={"link folder-name" + (isCrossed ? " crossed" : "")} {...click} title={isCrossed ? "Without these files (typed in the search) — click to remove that part" : `${a.tip}. ${CHOICE_TIP}`}>
            {isChosen && <span className="tree-check" aria-hidden="true">✓ </span>}
            {isCrossed && <span className="tree-without" aria-hidden="true">⊘ </span>}
            <span className="label-name">{a.name}</span>
          </button>
          <span className="count">{count(a.entry)}</span>
        </div>
        {under}
      </li>
    );
  };
  const kinds = shown.filter((a) => a.under);
  return (
    <div className={"library-label-tree library-attention" + (folded ? " folded" : "")}>
      <div className="label-tree-head">
        <h3>
          <button className="link label-tree-title" aria-expanded={!folded} onClick={onFold} title={folded ? "Show the files that need attention" : "Fold them away"}>
            <FoldMark open={!folded} />
            Needs attention
            <FoldCount n={total} />
          </button>
          <TypedFilters count={box.typed} />
        </h3>
      </div>
      {folded ? (
        chosen.length + crossed.length > 0 && (
          <div className="label-tree-chosen">
            {chosen.map((c) => (
              <LabelChip key={c} label={ATTENTION.find((a) => a.entry === c)?.name ?? c} max={30} removeLabel={`Not only ${c}`} onRemove={() => onChoose(chosen.filter((x) => x !== c))} />
            ))}
            {crossed.map((c) => (
              <LabelChip key={"⊘" + c} prefix="⊘" label={ATTENTION.find((a) => a.entry === c)?.name ?? c} max={30} removeLabel={`Not without ${c}`} onRemove={() => onUncross(c)} />
            ))}
          </div>
        )
      ) : (
        <ul className="library-tree" role="tree" aria-label="Needs attention" aria-multiselectable="true">
          {shown
            .filter((a) => !a.under)
            .map((a) =>
              row(a, () =>
                a.entry === "unreadable" && kindsShown && kinds.length > 0 ? (
                  <ul role="group" style={guide(0)}>
                    {kinds.map((k) => row(k))}
                  </ul>
                ) : null,
              ),
            )}
        </ul>
      )}
    </div>
  );
}

/** A label's own name: its last part ("Device 3" of "Qubit A/Device 3"). */
function lastPart(label: string): string {
  return label.slice(label.lastIndexOf("/") + 1);
}

function LabelTree({
  kind,
  title,
  empty,
  nodes,
  box,
  onLabels,
  onUncross,
  manage,
  find,
  folded,
  onFold,
}: {
  kind: LabelKind;
  title: string;
  /** said when there is no label of this kind ("" under a search: "None in these results") */
  empty: string;
  nodes: LabelNode[];
  /** what this box shows of the search: ticked labels, crossed-out ones (⊘), typed parts it can't show */
  box: BoxReading;
  /** the labels chosen now (none: no filter of this kind) */
  onLabels: (labels: string[]) => void;
  /** a crossed-out label clicked: its typed "without" part removed */
  onUncross: (label: string) => void;
  manage: LabelManagement;
  /** the "Find a label" text: only matching labels (and the ones they are in) are shown */
  find: string;
  folded: boolean;
  onFold: () => void;
}) {
  const [open, setOpen] = useState<Set<string>>(new Set());
  const [more, setMore] = useState<Set<string>>(new Set()); // levels showing all their labels ("" : the top)
  const [over, setOver] = useState<string | null>(null); // where a drag would drop ("" : the heading)
  const toggle = (k: string) =>
    setOpen((o) => {
      const n = new Set(o);
      if (n.has(k)) n.delete(k);
      else n.add(k);
      return n;
    });
  const dragged = (e: React.DragEvent): { label?: { kind: LabelKind; label: string }; files?: string[] } => {
    try {
      const l = e.dataTransfer.getData(DRAG_LABEL);
      if (l) return { label: JSON.parse(l) };
      const f = e.dataTransfer.getData(DRAG_FILES);
      if (f) return { files: JSON.parse(f) };
    } catch {
      /* something else was dropped */
    }
    return {};
  };
  const accepts = (e: React.DragEvent) => e.dataTransfer.types.includes(DRAG_LABEL) || e.dataTransfer.types.includes(DRAG_FILES);
  const dropTarget = (target: string | null) => ({
    onDragOver: (e: React.DragEvent) => {
      if (!accepts(e)) return;
      e.preventDefault();
      setOver(target ?? "");
    },
    onDragLeave: () => setOver(null),
    onDrop: (e: React.DragEvent) => {
      setOver(null);
      const d = dragged(e);
      e.preventDefault();
      if (d.label && d.label.kind === kind && d.label.label !== target) manage.dropLabel(kind, d.label.label, target);
      else if (d.files?.length && target) manage.dropFiles(kind, target, d.files);
    },
  });
  // a label is shown when it, or a label inside it, matches the "Find a label" text; found ones are unfolded
  const needle = find.trim().toLowerCase();
  const matches = (n: LabelNode): boolean => !needle || n.label.toLowerCase().includes(needle) || n.children.some(matches);
  const chosen = box.ticked;
  const crossed = box.crossed.map((c) => c.value);
  const choice = useListClick(chosen, onLabels);
  const holdsChosen = (n: LabelNode): boolean => [...chosen, ...crossed].some((c) => c === n.label || c.startsWith(n.label + "/"));
  const isOpen = (n: LabelNode) => (needle ? n.children.some(matches) : open.has(n.label));
  /** At most SHOWN rows per level (the most used, kept A→Z; chosen ones always), then "Show N more…". */
  const level = (list: LabelNode[], parent: string, depth: number): ReactNode[] => {
    const found = list.filter(matches);
    let shown = found;
    if (!needle && found.length > SHOWN && !more.has(parent)) {
      const top = new Set([...found].sort((a, b) => b.count - a.count).slice(0, SHOWN).map((n) => n.label));
      shown = found.filter((n) => top.has(n.label) || holdsChosen(n));
    }
    const rows = shown.map((n) => node(n, depth));
    if (shown.length < found.length)
      rows.push(
        <li key={"more:" + parent} role="none">
          <button className="link small tree-more" style={indent(depth)} onClick={() => setMore((m) => new Set([...m, parent]))}>
            Show {found.length - shown.length} more…
          </button>
        </li>,
      );
    return rows;
  };
  const node = (n: LabelNode, depth: number): ReactNode => (
    <li key={n.label} role="treeitem" aria-selected={chosen.includes(n.label)} aria-expanded={n.children.length ? isOpen(n) : undefined}>
      <div
        className={"library-folder" + (chosen.includes(n.label) ? " active" : "") + (over === n.label ? " drop-here" : "") + (n.count === 0 ? " unused" : "")}
        style={indent(depth)}
        draggable
        onDragStart={(e) => {
          e.dataTransfer.setData(DRAG_LABEL, JSON.stringify({ kind, label: n.label }));
          e.dataTransfer.effectAllowed = "move";
        }}
        onContextMenu={(e) => manage.menu(e, kind, n)}
        onKeyDown={(e) => isMenuKey(e) && manage.menu(e, kind, n)}
        title={`${labelPath(n.label)} · right-click: new, rename, move, remove · drag onto another label to move it into it`}
        {...dropTarget(n.label)}
      >
        {n.children.length ? (
          <button className="link twisty" aria-label={(isOpen(n) ? "Fold " : "Unfold ") + n.label} onClick={() => toggle(n.label)}>
            <FoldMark open={isOpen(n)} />
          </button>
        ) : (
          <span className="twisty" />
        )}
        <button
          className={"link folder-name" + (crossed.includes(n.label) ? " crossed" : "")}
          {...choice.entry(n.label, crossed.includes(n.label) ? () => onUncross(n.label) : undefined)}
          title={crossed.includes(n.label) ? `Without this ${word} (typed in the search) — click to remove that part` : CHOICE_TIP}
        >
          {chosen.includes(n.label) && <span className="tree-check" aria-hidden="true">✓ </span>}
          {crossed.includes(n.label) && <span className="tree-without" aria-hidden="true">⊘ </span>}
          <span className="label-name">{n.name}</span>
        </button>
        <span className="count">{n.count}</span>
      </div>
      {n.children.length > 0 && isOpen(n) && (
        <ul role="group" style={guide(depth)}>
          {level(n.children, n.label, depth + 1)}
        </ul>
      )}
    </li>
  );
  const word = kind === "users" ? "user" : kind === "tags" ? "tag" : "project";
  // the labels, not the groups they are in (F-1607): 800 tags in 20 groups is "Tags · 800"
  const total = flatten(nodes).filter(({ node }) => node.children.length === 0).length;
  const hidden = folded && !needle;
  return (
    <div className={"library-label-tree" + (hidden ? " folded" : "")}>
      <div className={"label-tree-head" + (over === "" ? " drop-here" : "")} {...dropTarget(null)} title="Drop a label here to move it to the top level">
        <h3>
          <button className="link label-tree-title" aria-expanded={!hidden} onClick={onFold} title={hidden ? `Show the ${title.toLowerCase()}` : `Fold the ${title.toLowerCase()} away`}>
            <FoldMark open={!hidden} />
            <LabelKindIcon kind={kind} />
            {title}
            <FoldCount n={total} />
          </button>
          <TypedFilters count={box.typed} />
        </h3>
        <button className="link small label-new" onClick={() => manage.create(kind)} aria-label={`New ${title.toLowerCase()}`} title={`A new ${word}, kept even before a file has it`}>
          + New
        </button>
      </div>
      {hidden ? (
        chosen.length + crossed.length > 0 && (
          <div className="label-tree-chosen">
            {chosen.map((c) => (
              <LabelChip key={c} label={c} max={30} removeLabel={`Not only ${word} ${c}`} onRemove={() => onLabels(chosen.filter((l) => l !== c))} />
            ))}
            {crossed.map((c) => (
              <LabelChip key={"⊘" + c} prefix="⊘" label={c} max={30} removeLabel={`Not without ${word} ${c}`} onRemove={() => onUncross(c)} />
            ))}
          </div>
        )
      ) : nodes.length ? (
        nodes.some(matches) ? (
          <ul className="library-tree" role="tree" aria-label={title} aria-multiselectable="true">
            {level(nodes, "", 0)}
          </ul>
        ) : (
          <p className="muted small pad label-empty">No {title.toLowerCase()} match.</p>
        )
      ) : empty ? (
        <p className="muted small pad label-empty">
          {empty}. <strong>+ New</strong>, or set one on a file.
        </p>
      ) : (
        <p className="muted small pad label-empty">None in these results.</p>
      )}
    </div>
  );
}

/** At most this many labels per level before "Show N more…". */
const SHOWN = 12;

/** The small picture in front of Project, Users and Tags. */
function LabelKindIcon({ kind }: { kind: LabelKind }) {
  const common = { width: 13, height: 13, viewBox: "0 0 16 16", fill: "none", stroke: "currentColor", strokeWidth: 1.5, "aria-hidden": true, className: "label-kind-icon" } as const;
  if (kind === "users")
    return (
      <svg {...common}>
        <circle cx="8" cy="5.5" r="2.8" />
        <path d="M2.5 14c.6-3 2.8-4.5 5.5-4.5s4.9 1.5 5.5 4.5" />
      </svg>
    );
  if (kind === "tags")
    return (
      <svg {...common}>
        <path d="M2 2.5h5.5l6.5 6.5-5 5-6.5-6.5z" />
        <circle cx="5.3" cy="5.8" r="1" />
      </svg>
    );
  return (
    <svg {...common}>
      <path d="M1.8 3.5h4l1.5 1.5h6.9v8H1.8z" />
    </svg>
  );
}

// ---- right: the labels of one or several files

/** A tree without one label (and what is inside it): where it can move to. */
function withoutLabel(nodes: LabelNode[], label: string): LabelNode[] {
  return nodes.filter((n) => n.label !== label).map((n) => ({ ...n, children: withoutLabel(n.children, label) }));
}

/** Every label of a tree, with its depth: the picker's list. */
function flatten(nodes: LabelNode[], depth = 0): { node: LabelNode; depth: number }[] {
  return nodes.flatMap((n) => [{ node: n, depth }, ...flatten(n.children, depth + 1)]);
}

// ---- right: the same measurement in another place (copies, or copies that differ)

function SameIdBox({
  row,
  generation,
  onShow,
  onNew,
  onSame,
  onTrash,
}: {
  row: LibraryRow;
  generation: number;
  onShow: (path: string) => void;
  onNew: () => void;
  onSame: () => void;
  onTrash: () => void;
}) {
  const [same, setSame] = useState<SameId | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    api
      .librarySame(row.path)
      .then((s) => live && (setSame(s), setError(null)))
      .catch((e) => live && setError((e as Error).message));
    return () => {
      live = false;
    };
  }, [row.path, row.size, row.mtime, row.conflict, generation]);
  if (error) return <Problem>{error}</Problem>;
  if (!same || !same.others.length) return null;
  const help = (
    <a href={HELP_COPIES} target="_blank" rel="noopener">
      What is this?
    </a>
  );
  if (!same.conflict)
    return (
      <div className="library-copies" role="note" aria-label="Copies">
        {same.others.map((o) => (
          <div key={o.path}>
            Also at: <span className="path small">{o.path}</span> (an identical copy; labels are shared){" "}
            <button className="link" onClick={() => onShow(o.path)}>
              Show it
            </button>
          </div>
        ))}
        {help}
      </div>
    );
  return (
    <div className="library-conflict" role="region" aria-label="Copies of one measurement that differ">
      <h3>⚠ Copies of one measurement that differ</h3>
      <p>
        LBD gives every measurement a hidden identity when it is first saved, so it can recognise the same measurement in two places (a backup, a
        shared folder). {same.others.length === 1 ? "These two files have" : `These ${same.others.length + 1} files have`} the same identity, but
        their contents are no longer the same — one was probably changed after it was copied. {help}
      </p>
      {/* one row per copy, so any number of copies stays readable (plan 28, item 3): its place on
          one line, then only what differs from this file */}
      <ul className="conflict-files small" aria-label="The copies">
        <li className="conflict-copy this">
          <div className="conflict-copy-head">
            <strong>This file</strong>
            <CopyPlace path={row.path} />
          </div>
          <div className="muted">
            {formatBytes(row.size)} · changed {localTime(row.mtime)}
            {same.others.every((o) => !o.newer) ? <strong> (the newest)</strong> : null}
          </div>
        </li>
        {same.others.map((o) => (
          <li key={o.path} className="conflict-copy">
            <div className="conflict-copy-head">
              <CopyPlace path={o.path} />
              <button className="link" onClick={() => onShow(o.path)}>
                Show it
              </button>
            </div>
            {o.data_same !== null && <strong>{o.data_same ? "The measured data is the same." : "The measured data differs."}</strong>}
            <div className="conflict-differs">{copyDiffers(o, row)}</div>
          </li>
        ))}
      </ul>
      <p className="small">What would you like to do? Nothing changes until you choose.</p>
      <ul className="conflict-actions">
        <li>
          <button onClick={onNew}>Make this a new measurement</button>
          <span className="small">
            {" "}
            This file gets its own identity; it is written into this file only, and the other file is not touched. Its labels are kept and stop
            following the other file's.
          </span>
        </li>
        <li>
          <button onClick={onSame}>They are the same measurement</button>
          <span className="small"> Nothing is written into either file; LBD remembers it, and their labels follow each other again.</span>
        </li>
        <li>
          <button onClick={onTrash}>Move this one to the Recycle Bin…</button>
          <span className="small"> You can get it back from there.</span>
        </li>
      </ul>
    </div>
  );
}

/** A copy's place on one line: its folder shortened in the middle (the start cut, the last folder
 *  and the file name kept), the whole path on hover. */
function CopyPlace({ path }: { path: string }) {
  const { head, last, name } = placeParts(path);
  return (
    <span className="copy-place path" title={path}>
      <span className="copy-place-head">{head}</span>
      <span className="copy-place-last">{last}</span>
      <span className="copy-place-name">{name}</span>
    </span>
  );
}

/** What differs between another copy and this file beside the measured data, in words, its
 *  size where that differs, and when it was changed (and whether it is the newer one). */
function copyDiffers(o: SameId["others"][number], me: LibraryRow): string {
  const parts = [];
  if (o.differs.length) parts.push(`Different: ${o.differs.join(", ")}`);
  if (o.size !== me.size) parts.push(`size ${formatBytes(o.size)}`);
  if (o.mtime !== me.mtime) parts.push(`changed ${localTime(o.mtime)}${o.newer ? " (newer)" : " (older)"}`);
  return parts.join(" · ");
}

// ---- right: labels whose file can't be found

function MissingPanel({
  generation,
  onClose,
  onPoint,
  onDiscard,
  onDiscardAll,
}: {
  generation: number;
  onClose: () => void;
  onPoint: (m: MissingLabels) => void;
  onDiscard: (m: MissingLabels) => void;
  /** Discard all: asks first, with a count per folder */
  onDiscardAll: () => void;
}) {
  const [missing, setMissing] = useState<MissingLabels[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    api
      .libraryMissing()
      .then((r) => live && setMissing(r.missing))
      .catch((e) => live && setError((e as Error).message));
    return () => {
      live = false;
    };
  }, [generation]);
  return (
    <div className="file-view library-missing" aria-label="Missing files">
      <FileHead
        title="Labels of files that can't be found"
        actions={
          <>
            {missing && missing.length > 1 && (
              <button className="danger" onClick={onDiscardAll}>
                Discard all…
              </button>
            )}
            <button onClick={onClose}>Close</button>
          </>
        }
      />
      <p className="small">
        These files were probably renamed, moved or deleted outside LBD. Point each to its file (it may have a new name or folder), or discard its
        labels. A file you point to gets these labels, in its folder's label file at once and in the file itself about 2 s later, as for any
        label; its data is never changed.
      </p>
      <p className="small muted">Moved to a folder not in the Library? Add that folder, and its labels follow.</p>
      {error && <Problem>{error}</Problem>}
      {missing && missing.length === 0 && <p className="muted">None: every labelled file was found.</p>}
      <ul className="missing-list">
        {(missing ?? []).map((m) => (
          <li key={`${m.folder}|${m.id ?? m.name}`}>
            <div>
              <strong>{m.name}</strong> <span className="muted small path">in {m.folder}</span>
            </div>
            <div className="small">
              {[m.star ? "★" : "", m.project ? `project ${m.project}` : "", ...m.users.map((u) => `user ${u}`), ...m.tags.map((t) => `tag ${t}`), m.comment ? `“${m.comment}”` : ""]
                .filter(Boolean)
                .join(" · ")}
            </div>
            <div className="row-controls">
              <button onClick={() => onPoint(m)}>Point to a file…</button>
              <button className="danger" onClick={() => onDiscard(m)}>
                Discard
              </button>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** The labels of one file in a list cell: small chips on one line (the cell clips the rest; the
 * whole list is in the tooltip). */
function LabelCells({ labels }: { labels: string[] }) {
  if (!labels.length) return null;
  return (
    <span className="cell-chips" title={labels.map(labelPath).join("\n")}>
      {labels.map((l) => (
        <LabelChip key={l} label={l} max={28} small />
      ))}
    </span>
  );
}
