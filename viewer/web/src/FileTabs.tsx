// A row of file tabs that own their file (one browser tab at a time), and its menu: the Figure
// page's, and the same for a plugin's page with files (plan 30d review: same job, one component).
// Explore's tabs don't own their file and have their own simpler row (App.tsx).
//
// A click shows a file in the preview tab (italics), a double-click keeps it open; Ctrl/⌘+click and
// Shift+click select several tabs; × closes one; right-click (or the menu key) opens a tab's menu,
// on the empty part of the bar or its ⋯ button the menu for all tabs.

import { useRef, useState } from "react";
import type { KeyboardEvent, MouseEvent, RefObject } from "react";

import { baseName } from "./api";
import type { PageEntry } from "./api";
import { Icon } from "./icons";
import { isMenuKey } from "./menu";
import type { MenuEntry } from "./menu";

export interface Tab {
  path: string;
  pinned: boolean; // false = preview tab, replaced by the next single-click
  /** stays the same when the file is renamed: the tab's view stays as it is, with its open
   *  windows and its Undo (F-2001) */
  id: number;
}

/** Why a tab can't be used right now: being moved to another page, or open there. */
export interface Lock {
  reason: string;
  transfer?: string; // set while the tab is being moved to another page
}

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;

/** The tabs chosen with Ctrl/⌘+click and Shift+click (the menu then acts on all of them). */
export function useTabSelection() {
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const anchor = useRef<string | null>(null);
  /** A click on a tab of `order`: Ctrl/⌘ adds or takes it out, Shift selects from the last one
   *  clicked; a plain click clears the selection and shows it (`show`). */
  const click = (e: MouseEvent, path: string, order: string[], active: string | null, show: (path: string) => void) => {
    if (e.ctrlKey || e.metaKey) {
      setSelected((prev) => {
        const next = new Set(prev.size ? prev : active ? [active] : []);
        if (next.has(path)) next.delete(path);
        else next.add(path);
        return next;
      });
      anchor.current = path;
      return;
    }
    if (e.shiftKey && anchor.current) {
      const [a, b] = [order.indexOf(anchor.current), order.indexOf(path)].sort((x, y) => x - y);
      if (a >= 0) {
        setSelected(new Set(order.slice(a, b + 1)));
        return;
      }
    }
    setSelected(new Set());
    anchor.current = path;
    show(path);
  };
  return { selected, setSelected, click };
}

/** The row of tabs. `onMenu` opens the menu (it takes the event: preventDefault and
 *  stopPropagation, so the bar's own menu doesn't open too). */
export function FileTabStrip(props: {
  tabs: Tab[];
  active: string | null;
  selected: Set<string>;
  locks: Map<string, Lock>;
  /** each tab's text, and the file's title for the tooltip (the name rule: fileName.ts tabTexts) */
  texts: Record<string, string>;
  titles: Record<string, string | null | undefined>;
  /** the strip's name for screen readers (none: the page's tab row) */
  label?: string;
  stripRef?: RefObject<HTMLDivElement | null>;
  onClick: (e: MouseEvent, path: string) => void;
  onKeep: (path: string) => void;
  onClose: (path: string) => void;
  onMenu: (e: MouseEvent | KeyboardEvent, path: string | null) => void;
}) {
  const { tabs, active, selected, locks } = props;
  return (
    <div className="tabbar" onContextMenu={(e) => tabs.length > 0 && props.onMenu(e, null)}>
      <div className="tabs" role="tablist" aria-label={props.label} ref={props.stripRef}>
        {tabs.map((t) => {
          const lock = locks.get(t.path);
          const title = props.titles[t.path];
          return (
            <div
              key={t.path}
              data-file={baseName(t.path)}
              className={
                "tab" +
                (t.path === active ? " active" : "") +
                (t.pinned ? "" : " preview") +
                (selected.has(t.path) ? " selected" : "") +
                (lock ? " locked" : "")
              }
              title={`${title ? `${title}\n` : ""}${t.path}${lock ? `\n${lock.reason}` : ""}\nCtrl+click: select several · Right-click: close, move to another page`}
              onContextMenu={(e) => props.onMenu(e, t.path)}
              onKeyDown={(e) => isMenuKey(e) && props.onMenu(e, t.path)}
            >
              <button role="tab" aria-selected={t.path === active} className="tab-label" onClick={(e) => props.onClick(e, t.path)} onDoubleClick={() => props.onKeep(t.path)}>
                {lock ? (lock.transfer ? "⇢ " : "🔒 ") : ""}
                {props.texts[t.path] ?? baseName(t.path)}
              </button>
              <button className="tab-close" aria-label={`Close ${baseName(t.path)}`} title="Close this tab" onClick={() => props.onClose(t.path)}>
                <Icon name="close" />
              </button>
            </div>
          );
        })}
      </div>
      {tabs.length > 0 && (
        <button
          className="tabs-more"
          title="All tabs: close, move to another page"
          aria-label="Menu for all tabs"
          aria-haspopup="menu"
          onClick={(e) => props.onMenu(e, null)}
        >
          <Icon name="more" />
        </button>
      )}
    </div>
  );
}

/**
 * The tab menu's entries, built from the live page list, so an open menu follows pages that close
 * (their entry stays, disabled: "Page 2 was closed") or open. Pages are matched by id: a new page
 * may reuse a closed page's number. Three groups: the tab (or the selected tabs), its file, and all
 * tabs. The bar's own menu (`path` null) has the last group only, and the tab menu has it too, so
 * it is always at hand, even when the tabs fill the whole bar. Null: nothing to act on.
 */
export function tabMenuItems(o: {
  /** the row's files, in order */
  all: string[];
  /** the tab right-clicked, or null: the bar's menu */
  path: string | null;
  selected: Set<string>;
  /** the other pages listed when the menu opened, and the ones open now */
  listedPages: PageEntry[];
  livePages: PageEntry[];
  locks: Map<string, Lock>;
  /** whether another place of this browser tab holds the file too (then it moves from there) */
  heldElsewhere: (path: string) => boolean;
  close: (paths: string[]) => void;
  move: (paths: string[], to: PageEntry | null) => void;
  /** the file's own entries (Rename, Show in folder, …), for a single tab */
  fileEntries: (path: string) => MenuEntry[];
}): MenuEntry[] | null {
  const { all, path, selected, locks } = o;
  if (!all.length) return null;
  const live = new Map(o.livePages.map((p) => [p.page, p]));
  const listed = [...o.listedPages.filter((p) => !live.has(p.page)), ...o.livePages].sort((a, b) => a.number - b.number);
  /** "Move … to Page N" for each other page, and "… to a new page". */
  const moveEntries = (chosen: string[], what: string): MenuEntry[] => {
    const moving = chosen.some((p) => locks.get(p)?.transfer); // already on its way: one move at a time
    // a file also open on another page of this browser tab moves from there, or not at all (plan 30d, 2c)
    const shared = chosen.find(o.heldElsewhere);
    const why = shared ? `${baseName(shared)} is open in another place of this page too (Figure or a plugin's page): close it there first.` : undefined;
    return [
      ...listed.map((p): MenuEntry =>
        live.has(p.page)
          ? {
              label: `Move ${what ? `${what} ` : ""}to Page ${p.number}${p.files.length ? ` (${p.files.map(baseName).slice(0, 2).join(", ")}${p.files.length > 2 ? ", …" : ""})` : ""}`,
              onClick: () => o.move(chosen, p),
              disabled: moving || !!shared,
              title: why,
            }
          : { label: `Page ${p.number} was closed`, onClick: () => undefined, disabled: true },
      ),
      { label: `Move ${what ? `${what} ` : ""}to a new page`, onClick: () => o.move(chosen, null), disabled: moving || !!shared, title: why },
    ];
  };
  const allTabs: MenuEntry[] = [{ label: "Close all", onClick: () => o.close(all) }, ...moveEntries(all, all.length > 1 ? "all tabs" : "the tab")];
  if (path === null) return allTabs;

  // The menu acts on the selection if this tab is part of it, else on this tab alone.
  const chosen = selected.has(path) ? all.filter((p) => selected.has(p)) : all.includes(path) ? [path] : [];
  if (!chosen.length) return null;
  const what = chosen.length > 1 ? plural(chosen.length, "tab") : "";
  const items: MenuEntry[] = [
    { label: chosen.length > 1 ? `Close ${what}` : "Close", onClick: () => o.close(chosen) },
    { label: "Close others", onClick: () => o.close(all.filter((p) => !chosen.includes(p))), disabled: chosen.length === all.length },
    ...moveEntries(chosen, what),
  ];
  if (chosen.length === 1) items.push("-", ...o.fileEntries(path));
  if (chosen.length < all.length) items.push("-", ...allTabs); // else the first group already does it
  return items;
}
