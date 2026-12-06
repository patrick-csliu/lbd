import { createContext, KeyboardEvent, MouseEvent, useCallback, useContext, useEffect, useMemo, useState, useSyncExternalStore } from "react";
import { api, baseName, DirListing, FileKind, fileKind, isLive, joinPath, LIVE_FIGURE_TIP, SearchResult } from "./api";
import { ConfirmDialog, ConfirmRequest, ContextMenu, isMenuKey, MenuAt, menuAt, MenuEntry, systemNames } from "./menu";
import { useToast } from "./toast";
import { pluginFileEntries } from "./plugins/PluginParts";
import { useDiskVersion } from "./watch";
import { fileEntries, renameRequest, trashRequest } from "./fileActions";
import { NO_FILTERS } from "./libraryQuery";
import { FilterBox } from "./ui/FilterBox";
import { openInPageEntries } from "./plugins/plugins";

interface Props {
  roots: string[];
  activePath: string | null;
  platform: string;
  /** go to where folders are added and removed (the Library) */
  onManageFolders: () => void;
  onSelect: (path: string) => void;
  onOpen: (path: string) => void;
  /** Open the file in a new browser tab (menu, Ctrl/⌘+click, middle-click). */
  onOpenInNewBrowserTab: (path: string) => void;
  onRenamed: (oldPath: string, newPath: string) => void;
  onDeleted: (path: string) => void;
  /** Open a file in a chosen workspace (its right-click menu): Explore, Figure or a plugin's page. */
  onOpenIn?: (path: string, where: string) => void;
  /** the kinds of file listed (default: data, style and image files; Explore lists data files
   *  only; a plugin's page its `file_kinds`, which may name endings of its own, such as ".demo") */
  kinds?: string[];
  /** "hide": folders that hold none of `kinds` (in them or below them) aren't shown (a plugin
   *  page's `empty_folders`, plan 35 §11); "show" (default): every folder */
  emptyFolders?: "show" | "hide";
}

/** How often the folders' answers are asked again while the page is shown (a file added or
 *  removed shows or hides its folder): the server then only reads the folders' times. */
export const LOOK_AGAIN_EVERY = 10000;

interface Look {
  holds: boolean | null;
  error: string | null;
}

/**
 * `empty_folders = "hide"` (plan 35 §11): whether each folder holds a file of the page's kinds, in
 * it or below it, asked of the server folder by folder in the background (two at a time); the tree
 * shows a folder once the answer is yes, or when it couldn't be looked through (marked).
 */
class FolderLooker {
  private answers = new Map<string, Look>();
  private queue: string[] = [];
  private waiting = new Set<string>();
  private running = 0;
  private listeners = new Set<() => void>();
  private version = 0;
  private stopped = false;
  constructor(private kinds: string[]) {}

  /** Ask (again) about a folder; its old answer stays until the new one comes. */
  ask(path: string) {
    if (this.stopped || this.waiting.has(path)) return;
    this.waiting.add(path);
    this.queue.push(path);
    this.pump();
    this.changed();
  }
  /** Ask about every folder asked so far again. */
  again() {
    for (const p of [...this.answers.keys()]) this.ask(p);
  }
  answer(path: string): Look | undefined {
    return this.answers.get(path);
  }
  get looking(): boolean {
    return this.waiting.size > 0;
  }
  /** While the tree is shown (React may stop and start it again, as in development). */
  start() {
    this.stopped = false;
    this.again();
  }
  /** The tree is gone: the folders not asked yet aren't asked. */
  stop() {
    this.stopped = true;
    this.queue.forEach((p) => this.waiting.delete(p));
    this.queue = [];
  }
  subscribe = (f: () => void) => {
    this.listeners.add(f);
    return () => void this.listeners.delete(f);
  };
  snapshot = () => this.version;
  private changed() {
    this.version++;
    this.listeners.forEach((f) => f());
  }
  private pump() {
    while (this.running < 2 && this.queue.length && !this.stopped) {
      const path = this.queue.shift()!;
      this.running++;
      api
        .holds(path, this.kinds)
        .then((a) => this.answers.set(path, a))
        .catch((e) => this.answers.set(path, { holds: null, error: (e as Error).message }))
        .finally(() => {
          this.waiting.delete(path);
          this.running--;
          this.changed();
          this.pump();
        });
    }
  }
}

/** The tree's looker (with `emptyFolders = "hide"`), for the folders deep inside it. */
const LookerContext = createContext<FolderLooker | null>(null);

/** Re-render when the looker's answers change. */
function useLooker(looker: FolderLooker | null): void {
  const none = useCallback(() => () => undefined, []);
  useSyncExternalStore(looker ? looker.subscribe : none, looker ? looker.snapshot : () => 0);
}

/** The kinds of file the tree lists (Props.kinds), for the folders deep inside it. */
const KindsContext = createContext<string[] | null>(null);

/** The endings among `kinds` (a plugin page's own file types): the folder listing adds them. */
const endingsOf = (kinds: string[] | null) => (kinds ?? []).filter((k) => k.startsWith("."));

/** Whether a listed file is one of `kinds` (null: every kind LBD lists). */
function listed(kinds: string[] | null, f: { name: string; type: string }): boolean {
  if (!kinds) return f.type !== "other";
  if (f.type !== "other") return kinds.includes(f.type);
  const name = f.name.toLowerCase();
  return endingsOf(kinds).some((e) => name.endsWith(e.toLowerCase()));
}
/** Star or unstar a data file (Space, as in every list: F-1912), for the rows deep inside the tree. */
const StarContext = createContext<((path: string) => void) | null>(null);

/** What a row is, for its right-click menu: only files can be renamed or moved to the trash. */
type RowKind = "root" | "dir" | "file";
type OnMenu = (e: MouseEvent | KeyboardEvent, path: string, kind: RowKind) => void;

const EXPANDED_KEY = "lbd-expanded";

function loadExpanded(): Set<string> {
  try {
    return new Set(JSON.parse(localStorage.getItem(EXPANDED_KEY) ?? "[]"));
  } catch {
    return new Set();
  }
}

function saveExpanded(s: Set<string>) {
  try {
    localStorage.setItem(EXPANDED_KEY, JSON.stringify([...s]));
  } catch {
    /* storage unavailable: expansion just isn't remembered */
  }
}

export default function FolderPanel(props: Props) {
  const { roots, activePath, platform, onManageFolders, onSelect, onOpen, onOpenInNewBrowserTab, onRenamed, onDeleted, onOpenIn, kinds } = props;
  const shown = (k: FileKind) => !kinds || kinds.includes(k);
  const hide = props.emptyFolders === "hide" && !!kinds?.length;
  const kindsKey = (kinds ?? []).join("|");
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const looker = useMemo(() => (hide ? new FolderLooker(kinds!) : null), [hide, kindsKey]);
  useLooker(looker);
  useEffect(() => {
    if (!looker) return;
    looker.start();
    const id = window.setInterval(() => !document.hidden && looker.again(), LOOK_AGAIN_EVERY);
    return () => {
      window.clearInterval(id);
      looker.stop();
    };
  }, [looker]);
  const toast = useToast();
  const names = systemNames(platform);
  const [expanded, setExpanded] = useState<Set<string>>(() => {
    const s = loadExpanded();
    roots.forEach((r) => s.add(r));
    return s;
  });
  const [refreshKey, setRefreshKey] = useState(0);
  // a folder added since (in the Library) starts unfolded, as the ones there were at first
  const [known, setKnown] = useState(roots);
  useEffect(() => {
    const added = roots.filter((r) => !known.includes(r));
    if (added.length) setExpanded((prev) => new Set([...prev, ...added]));
    setKnown(roots);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [roots]);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResult[] | null>(null);
  const [menu, setMenu] = useState<MenuAt | null>(null);
  const [confirm, setConfirm] = useState<ConfirmRequest | null>(null);
  const closeMenu = useCallback(() => setMenu(null), []);

  const toggle = useCallback((path: string) => {
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(path)) next.delete(path);
      else next.add(path);
      saveExpanded(next);
      return next;
    });
  }, []);

  const collapseAll = () => {
    const none = new Set<string>();
    saveExpanded(none);
    setExpanded(none);
  };

  const refresh = () => {
    setRefreshKey((k) => k + 1);
    looker?.again();
  };

  // ---- right-click menu

  const askRename = (path: string) =>
    setConfirm(
      renameRequest(
        path,
        (newPath) => {
          onRenamed(path, newPath);
          refresh();
        },
        toast,
      ),
    );

  const askTrash = async (path: string) => {
    const name = baseName(path);
    setConfirm(
      await trashRequest(path, platform, async () => {
        await api.trashFile(path);
        onDeleted(path);
        refresh();
        toast(`Moved ${name} to the ${names.trash}`);
      }),
    );
  };

  /** Space on a data file: its star on or off, as in the Library (the file's row there says
   *  whether it has one); a file the Library hasn't read yet is said so. */
  const toggleStar = async (path: string) => {
    const name = baseName(path);
    try {
      const row = (await api.libraryList(NO_FILTERS, 0, 1, [path])).rows[0];
      if (!row) {
        toast(`${name} isn't in the Library yet, so it can't be starred; try again in a moment.`, "error");
        return;
      }
      const r = await api.librarySetLabels([path], { star: !row.star });
      for (const n of r.notes) toast(n, "info");
      toast(row.star ? `Removed the star from ${name}` : `Starred ${name}`);
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  const openMenu: OnMenu = (e, path, kind) => {
    e.preventDefault();
    e.stopPropagation();
    const items: MenuEntry[] = fileEntries(path, platform, toast);
    if (kind === "root") items.push("-", { label: "Manage folders in Library", onClick: onManageFolders });
    if (kind === "file" && onOpenIn && fileKind(path) === "lbd")
      items.unshift(
        { label: "Open in Explore", onClick: () => onOpenIn(path, "explore") },
        { label: "Open in Figure", onClick: () => onOpenIn(path, "figure"), disabled: isLive(path), title: isLive(path) ? LIVE_FIGURE_TIP : undefined },
        ...openInPageEntries(path, onOpenIn),
        "-",
      );
    else if (kind === "file" && onOpenIn && openInPageEntries(path, onOpenIn).length)
      items.unshift(...openInPageEntries(path, onOpenIn), "-");   // a plugin page's own kind of file
    if (kind === "file")
      items.push(
        { label: "Open in a new browser tab", onClick: () => onOpenInNewBrowserTab(path) },
        "-",
        { label: "Rename…", onClick: () => askRename(path) },
        { label: `Move to ${names.trash}…`, onClick: () => askTrash(path), danger: true },
        ...pluginFileEntries(toast, path), // plan 30d: a plugin's entries, after all of LBD's
      );
    setMenu(menuAt(e, items));
  };

  // Filter box: search all roots recursively (debounced).
  useEffect(() => {
    const q = query.trim();
    if (!q) {
      setResults(null);
      return;
    }
    let cancelled = false;
    const id = window.setTimeout(async () => {
      const problems: string[] = [];
      const all = await Promise.all(
        roots.map((r) =>
          api.search(r, q).catch((e) => {
            problems.push(`Couldn't search ${r}: ${(e as Error).message}`);
            return null;
          }),
        ),
      );
      if (cancelled) return;
      const found = all.filter((x): x is SearchResult => x !== null);
      for (const res of found) {
        if (res.errors.length)
          problems.push(`${res.errors.length} item(s) in ${res.root} couldn't be read, so the results may be incomplete (first: ${res.errors[0].path}: ${res.errors[0].error}).`);
      }
      problems.forEach((p) => toast(p, "error"));
      setResults(found);
    }, 250);
    return () => {
      cancelled = true;
      window.clearTimeout(id);
    };
  }, [query, roots, refreshKey]);

  /** ⋯: what is done to the whole tree */
  const treeMenu = (e: MouseEvent) =>
    setMenu(
      menuAt(e, [
        { label: "Fold all folders", onClick: collapseAll, disabled: roots.length === 0 },
        { label: "Read the folders again", onClick: refresh },
        "-",
        { label: "Manage folders in Library", onClick: onManageFolders },
      ]),
    );

  return (
    <div className="folders">
      {roots.length > 0 ? (
        <div className="filter-row">
          <FilterBox className="filter" value={query} onChange={setQuery} placeholder="Find files in all folders…" label="Find files in all folders" />
          <button className="icon subtle" title="Fold all, read again, manage folders" aria-label="Folder tree menu" onClick={treeMenu}>
            ⋯
          </button>
        </div>
      ) : (
        <p className="muted small pad">
          No folders yet.{" "}
          <button className="link" onClick={onManageFolders}>
            Add one in the Library
          </button>
        </p>
      )}

      <KindsContext.Provider value={kinds ?? null}>
      <LookerContext.Provider value={looker}>
      <StarContext.Provider value={toggleStar}>
      <div className="tree" role="tree">
        {results
          ? results.map((r) => (
              <div key={r.root} className="search-group">
                <div className="search-root" title={r.root}>
                  {baseName(r.root)}
                </div>
                {r.results.filter((f) => shown(f.type)).length === 0 && <div className="muted small pad">No matches</div>}
                {r.results.filter((f) => shown(f.type)).map((f) => (
                  <FileRow key={f.path} path={f.path} label={f.rel} kind={f.type} active={f.path === activePath} onSelect={onSelect} onOpen={onOpen} onOpenNew={onOpenInNewBrowserTab} onMenu={openMenu} depth={0} />
                ))}
                {r.truncated && <div className="muted small pad">More matches not shown; refine the filter.</div>}
              </div>
            ))
          : roots.map((root) => (
              <div key={root} className="root">
                <div className="root-row" onContextMenu={(e) => openMenu(e, root, "root")} onKeyDown={(e) => isMenuKey(e) && openMenu(e, root, "root")}>
                  <button className="twisty" onClick={() => toggle(root)} aria-expanded={expanded.has(root)} aria-label={expanded.has(root) ? "Collapse" : "Expand"}>
                    {expanded.has(root) ? "▾" : "▸"}
                  </button>
                  <span className="root-name row-label" title={root} onClick={() => toggle(root)}>
                    {baseName(root)}
                  </span>
                </div>
                {expanded.has(root) && (
                  <DirNode path={root} depth={1} expanded={expanded} toggle={toggle} refreshKey={refreshKey} activePath={activePath} onSelect={onSelect} onOpen={onOpen} onOpenNew={onOpenInNewBrowserTab} onMenu={openMenu} />
                )}
              </div>
            ))}
        {looker?.looking && !results && (
          <div className="muted small pad looking" role="status">
            Looking through folders…
          </div>
        )}
      </div>
      </StarContext.Provider>
      </LookerContext.Provider>
      </KindsContext.Provider>
      {menu && <ContextMenu menu={menu} onClose={closeMenu} />}
      {confirm && <ConfirmDialog request={confirm} onClose={() => setConfirm(null)} />}
    </div>
  );
}

interface DirProps {
  path: string;
  depth: number;
  expanded: Set<string>;
  toggle: (p: string) => void;
  refreshKey: number;
  activePath: string | null;
  onSelect: (p: string) => void;
  onOpen: (p: string) => void;
  onOpenNew: (p: string) => void;
  onMenu: OnMenu;
}

function DirNode({ path, depth, expanded, toggle, refreshKey, activePath, onSelect, onOpen, onOpenNew, onMenu }: DirProps) {
  const [listing, setListing] = useState<DirListing | null>(null);
  const [error, setError] = useState<string | null>(null);
  const kinds = useContext(KindsContext);
  const looker = useContext(LookerContext);
  useLooker(looker);
  // Files that another program adds, removes or rewrites show up by themselves: the folder is
  // listed again when its signature on disk differs from the listing shown.
  const disk = useDiskVersion("dir", path);
  const stale = !!listing && typeof disk.version === "string" && disk.version !== listing.signature;
  const [reloads, setReloads] = useState(0);
  useEffect(() => {
    if (stale) setReloads((n) => n + 1);
  }, [stale, disk.version]);

  useEffect(() => {
    let cancelled = false;
    api
      .list(path, endingsOf(kinds))
      .then((l) => !cancelled && (setListing(l), setError(null)))
      .catch((e) => !cancelled && setError((e as Error).message));
    return () => {
      cancelled = true;
    };
  }, [path, refreshKey, reloads, endingsOf(kinds).join("|")]);
  // empty_folders = "hide": each subfolder asked about (again, when the listing is read again)
  useEffect(() => {
    if (looker && listing) listing.dirs.forEach((name) => looker.ask(joinPath(path, name)));
  }, [looker, listing, path]);

  if (error) return <div className="muted small" style={{ paddingLeft: depth * 14 + 8 }}>{error}</div>;
  if (!listing) return <div className="muted small" style={{ paddingLeft: depth * 14 + 8 }}>Loading…</div>;
  const files = listing.files.filter((f) => listed(kinds, f));
  // hiding: a folder shows once it holds the kinds, or marked when it couldn't be looked through
  const dirs = looker ? listing.dirs.filter((name) => looker.answer(joinPath(path, name))?.holds !== false && looker.answer(joinPath(path, name)) !== undefined) : listing.dirs;
  const stillLooking = !!looker && listing.dirs.some((name) => looker.answer(joinPath(path, name)) === undefined);
  if (stillLooking && !dirs.length && !files.length && !listing.errors.length) return null;
  if (!dirs.length && !files.length && !listing.errors.length)
    return <div className="muted small" style={{ paddingLeft: depth * 14 + 8 }}>{kinds?.length === 1 && kinds[0] === "lbd" ? "No data files here" : !kinds || kinds.every((k) => ["lbd", "style", "image"].includes(k)) ? "No data, style or image files here" : "No files of the kinds listed here"}</div>;

  return (
    <>
      {dirs.map((name) => {
        const p = joinPath(path, name);
        const open = expanded.has(p);
        const unread = looker?.answer(p)?.holds === null ? looker.answer(p)?.error : null;
        return (
          <div key={p}>
            <div
              className="dir-row"
              style={{ paddingLeft: depth * 14 }}
              title={unread ? `${p}\nLBD couldn't look through all of this folder, so it is shown: ${unread}` : p}
              onClick={() => toggle(p)}
              onContextMenu={(e) => onMenu(e, p, "dir")}
              onKeyDown={(e) => {
                if (isMenuKey(e)) onMenu(e, p, "dir");
                else if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  toggle(p);
                }
              }}
              role="treeitem"
              tabIndex={0}
              aria-expanded={open}
            >
              <span className="twisty">{open ? "▾" : "▸"}</span>
              <span className="dir-name row-label">
                {unread ? <span className="mark-conflict" aria-label="couldn't be looked through">⚠ </span> : null}
                {name}
              </span>
            </div>
            {open && <DirNode path={p} depth={depth + 1} expanded={expanded} toggle={toggle} refreshKey={refreshKey} activePath={activePath} onSelect={onSelect} onOpen={onOpen} onOpenNew={onOpenNew} onMenu={onMenu} />}
          </div>
        );
      })}
      {files.map((f) => {
        const p = joinPath(path, f.name);
        return <FileRow key={p} path={p} label={f.name} kind={f.type} active={p === activePath} onSelect={onSelect} onOpen={onOpen} onOpenNew={onOpenNew} onMenu={onMenu} depth={depth} />;
      })}
      {listing.errors.map((e) => (
        <div key={`err-${e.name}`} className="file-row unreadable" style={{ paddingLeft: depth * 14 + 16 }} title={`${e.name}: ${e.error}`}>
          <span className="file-icon" aria-hidden>
            ⚠
          </span>
          <span className="row-label">
            {e.name} <span className="muted small">({e.error})</span>
          </span>
        </div>
      ))}
    </>
  );
}

const KIND_ICON: Record<FileKind | "other", string> = { lbd: "◧", style: "✎", image: "▣", other: "▢" };
const KIND_HINT: Record<FileKind | "other", string> = {
  lbd: "Click: details · Double-click or Enter: keep open · Space: star · Ctrl+click: new browser tab",
  style: "Style file · Click: preview",
  image: "Image · Click: view",
  other: "A file of a plugin's page · Click: show · Double-click: keep open",
};

function FileRow(props: {
  path: string;
  label: string;
  kind?: FileKind | "other";
  active: boolean;
  depth: number;
  onSelect: (p: string) => void;
  onOpen: (p: string) => void;
  onOpenNew: (p: string) => void;
  onMenu: OnMenu;
}) {
  const { path, label, active, depth, onSelect, onOpen, onOpenNew, onMenu } = props;
  const kind = props.kind ?? fileKind(path);
  const star = useContext(StarContext);
  const toast = useToast();
  return (
    <div
      className={"file-row" + (active ? " active" : "") + ` kind-${kind}`}
      style={{ paddingLeft: depth * 14 + 16 }}
      role="treeitem"
      tabIndex={0}
      title={`${path}
${KIND_HINT[kind]} · Right-click: more`}
      onClick={(e) => (e.ctrlKey || e.metaKey ? onOpenNew(path) : onSelect(path))}
      onAuxClick={(e) => e.button === 1 && (e.preventDefault(), onOpenNew(path))}
      onMouseDown={(e) => e.button === 1 && e.preventDefault() /* no autoscroll on middle-click */}
      onDoubleClick={() => onOpen(path)}
      onContextMenu={(e) => onMenu(e, path, "file")}
      onKeyDown={(e) => {
        if (isMenuKey(e)) onMenu(e, path, "file");
        else if (e.key === "Enter") onOpen(path);
        else if (e.key === " ") {
          // Space stars, as in every list (F-1912); a click previews, Enter keeps the file open
          e.preventDefault();
          if (kind === "lbd" && star) star(path);
          else toast("Only data files have a star. Click to look at this file, Enter to keep it open.", "info");
        }
      }}
    >
      <span className="file-icon" aria-hidden>
        {KIND_ICON[kind]}
      </span>
      <span className="row-label">{label}</span>
    </div>
  );
}
