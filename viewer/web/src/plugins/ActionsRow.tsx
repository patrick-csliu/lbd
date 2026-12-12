// The Library's selected files: their actions, on one line right under the file's head (plan 35 §12,
// plan 36 D). LBD's own Convert to .lbd when a converter takes them, then the actions you starred, or
// the two you used last; **All (N) ▾** lists every one, grouped by plugin, with their stars and, from
// ten on, a search. One file: its file actions (they get its path); several: the actions on selected
// files (they get every path). Nothing without plugins.

import { useRef, useState, useSyncExternalStore } from "react";
import { createPortal } from "react-dom";

import { FilterBox } from "../ui/FilterBox";
import { useOutsideClose } from "../menu";
import { overlayRoot } from "../overlay";
import { useToast } from "../toast";
import { FitLine } from "../ui/FitLine";
import { askConvert } from "./ConvertDialog";
import { convertersFor, convertersTip, offeredFor } from "./PluginParts";
import { asksFirst, withoutDots } from "./pluginMenus";
import { runAndSay, usePlugins } from "./plugins";
import type { Plugin } from "./plugins";

/** One action as the row and its list show it. */
interface Action {
  /** "<plugin id>/<kind>/<name>": what a star and the last used are kept by */
  id: string;
  title: string;
  plugin: Plugin;
  tip: string;
  run: () => void;
}

const SHOWN = 2;            // the last used ones on the line, while none is starred
const SEARCH_FROM = 10;     // the list has a search from this many on

// ---- the stars and the last used, kept in this browser -------------------------------------------

const KEYS = { starred: "lbd-actions-starred", used: "lbd-actions-used" } as const;
const heard = new Set<() => void>();
function kept(which: keyof typeof KEYS): string[] {
  try {
    const v = JSON.parse(localStorage.getItem(KEYS[which]) ?? "[]");
    return Array.isArray(v) ? v.filter((x) => typeof x === "string") : [];
  } catch {
    return []; // storage unavailable or not ours: none
  }
}
function keep(which: keyof typeof KEYS, ids: string[]) {
  try {
    localStorage.setItem(KEYS[which], JSON.stringify(ids));
  } catch {
    /* storage unavailable: not remembered */
  }
  heard.forEach((f) => f());
}
export const starredActions = () => kept("starred");
const star = (id: string) => keep("starred", kept("starred").includes(id) ? kept("starred").filter((x) => x !== id) : [...kept("starred"), id]);
/** An action was run (from the row, its list or a right-click menu). */
export const actionUsed = (id: string) => keep("used", [id, ...kept("used").filter((x) => x !== id)].slice(0, 20));
function useKept(which: keyof typeof KEYS): string[] {
  const text = useSyncExternalStore(
    (f) => {
      heard.add(f);
      window.addEventListener("storage", f); // another tab's star
      return () => {
        heard.delete(f);
        window.removeEventListener("storage", f);
      };
    },
    () => kept(which).join("\n"),
  );
  return text ? text.split("\n") : [];
}

// ---- the row -------------------------------------------------------------------------------------

export function PluginActionsBox({ paths }: { paths: string[] }) {
  const { on } = usePlugins();
  const toast = useToast();
  const starred = useKept("starred"), used = useKept("used");
  const button = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  const converters = convertersFor(on, paths);
  const all: Action[] = offeredFor(on, paths, converters.length > 0).flatMap(({ plugin, kind, parts }) =>
    parts.map((a) => {
      const id = `${plugin.id}/${kind}/${a.name}`;
      return {
        id,
        title: withoutDots(a.title),
        plugin,
        tip: [a.help, plugin.name, asksFirst(a.title) ? "asks before it starts" : ""].filter(Boolean).join(" · "),
        run: () => {
          actionUsed(id);
          void runAndSay(toast, plugin, kind, a, {}, paths);
        },
      };
    }),
  );
  if (converters.length === 0 && all.length === 0) return null;
  const at = (ids: string[]) => ids.flatMap((id) => all.filter((a) => a.id === id));
  const few = all.length + (converters.length ? 1 : 0) <= SHOWN;
  const mine = few ? all : at(starred).length ? at(starred) : [...at(used), ...all.filter((a) => !used.includes(a.id))].slice(0, SHOWN);
  const items = [
    ...(converters.length
      ? [{ key: "convert", node: <button className="small" title={`${convertersTip(converters)} · asks before it starts`} onClick={() => void askConvert(toast, paths)}>Convert to .lbd</button> }]
      : []),
    ...mine.map((a) => ({ key: a.id, node: <button className="small" title={a.tip} onClick={a.run}>{mine.some((b) => b !== a && b.title === a.title) ? `${a.title} (${a.plugin.name})` : a.title}</button> })),
  ];
  return (
    <div className="plugin-actions" role="group" aria-label="Actions">
      <span className="muted small">Actions</span>
      <FitLine
        items={items}
        moreWidth={84}
        more={(hidden) =>
          mine.length < all.length || hidden.length > 0 ? (
            <button ref={button} className="small plugin-actions-all" aria-haspopup="dialog" aria-expanded={open} onClick={() => setOpen(!open)}>
              All ({all.length + (converters.length ? 1 : 0)}) ▾
            </button>
          ) : null
        }
      />
      {open && button.current && (
        <AllActions
          at={button.current.getBoundingClientRect()}
          opener={button}
          actions={all}
          convert={converters.length ? () => void askConvert(toast, paths) : null}
          starred={starred}
          onClose={() => setOpen(false)}
        />
      )}
    </div>
  );
}

/** Every action, by plugin: a click runs one, its star puts it on the line. */
function AllActions({ at, opener, actions, convert, starred, onClose }: {
  at: DOMRect;
  opener: React.RefObject<HTMLButtonElement | null>;
  actions: Action[];
  convert: (() => void) | null;
  starred: string[];
  onClose: () => void;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const onKeyDown = useOutsideClose(ref, onClose, opener);
  const [query, setQuery] = useState("");
  const [root] = useState(overlayRoot);
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const found = actions.filter((a) => words.every((w) => `${a.title} ${a.plugin.name}`.toLowerCase().includes(w)));
  const plugins = [...new Set(found.map((a) => a.plugin))];
  const width = Math.min(320, window.innerWidth - 16);
  const below = window.innerHeight - at.bottom - 12;
  const done = (f: () => void) => {
    onClose();
    f();
  };
  return createPortal(
    <div
      ref={ref}
      className="actions-list"
      role="dialog"
      aria-label="All actions"
      onKeyDown={onKeyDown}
      style={{ width, left: Math.max(8, Math.min(at.left, window.innerWidth - width - 8)), ...(below > 220 ? { top: at.bottom + 4, maxHeight: below } : { bottom: window.innerHeight - at.top + 4, maxHeight: at.top - 12 }) }}
    >
      {actions.length >= SEARCH_FROM && <FilterBox placeholder="Find an action" label="Find an action" value={query} onChange={setQuery} />}
      {convert && !words.length && (
        <button className="actions-entry" onClick={() => done(convert)}>
          Convert to .lbd
        </button>
      )}
      {plugins.map((p) => (
        <section key={p.id} aria-label={p.name}>
          <div className="muted small actions-plugin">{p.name}</div>
          {found.filter((a) => a.plugin === p).map((a) => (
            <div key={a.id} className="actions-line">
              <button className="actions-entry" title={a.tip} onClick={() => done(a.run)}>
                {a.title}
              </button>
              <button className="star-icon" aria-pressed={starred.includes(a.id)} aria-label={`Star ${a.title}`} title={starred.includes(a.id) ? "On the line (click: take it off)" : "Show it on the line"} onClick={() => star(a.id)}>
                {starred.includes(a.id) ? "★" : "☆"}
              </button>
            </div>
          ))}
        </section>
      ))}
      {!found.length && <p className="muted small">No action matches.</p>}
    </div>,
    root,
  );
}
