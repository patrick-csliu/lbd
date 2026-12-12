// ☰ → Keyboard shortcuts… (plan 35 §1): every key LBD knows, by page (keys.ts, the same source as
// the Explore plot's "?" list), and under each page the plugins' functions that allow a key
// (`shortcut = true`), where the user gives or takes away their keys. Only the user names keys:
// stored in LBD's settings by plugin id and function (plugin_keys.py), never in the plugin.
//
// The rules of a plugin key ("Keys belong to a page"):
// - it has Ctrl or Alt (or ⌘ on macOS), so typing in a field never runs a plugin;
// - it works only on the pages where its function's entry is offered: a file action's on the
//   Library (the one selected file), Explore and Figure (the file open there); an action's on the
//   Library (the selected files). Another page's key does nothing there;
// - one LBD uses on such a page, or on every page (Ctrl+, Esc, the browser's), or one another
//   function has, is refused when pressed, naming what has it;
// - it runs the function as its menu entry does (runAndSay: the same refusals, the same Output);
// - a plugin that is off or removed keeps its keys, greyed "plugin off", doing nothing.

import { useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore } from "react";
import type { KeyboardEvent as ReactKeyboardEvent } from "react";

import { api } from "./api";
import type { PluginKey, PluginKeysAnswer } from "./api";
import { KEY_PAGE_TITLES, KEY_SECTIONS, lbdKeyOf } from "./keys";
import type { KeyPage } from "./keys";
import { useFocusReturn } from "./overlay";
import { useToast } from "./toast";
import { CloseButton } from "./ui/buttons";
import { endsWithAny, fileActionSuffixes, librarySelection, runAndSay, usePlugins } from "./plugins/plugins";
import type { Contribution, FileActionPart, Plugin } from "./plugins/plugins";

const MAC = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform);

// ---- keys as text --------------------------------------------------------------------------------

/** A key's name by its place on the keyboard (`code`), so Shift or Alt don't change it ("K", "5",
 * "F5", "ArrowUp", ",", "Num 5"); null for a modifier pressed alone. */
export function keyName(e: { code: string; key: string }): string | null {
  const c = e.code;
  if (/^(Control|Alt|Shift|Meta|OS)(Left|Right)?$/.test(c) || ["Control", "Alt", "Shift", "Meta", "AltGraph"].includes(e.key)) return null;
  if (/^Key[A-Z]$/.test(c)) return c.slice(3);
  if (/^Digit[0-9]$/.test(c)) return c.slice(5);
  if (/^F([1-9]|1[0-9]|2[0-4])$/.test(c)) return c;
  if (/^Numpad[0-9]$/.test(c)) return `Num ${c.slice(6)}`;
  const named: Record<string, string> = {
    Comma: ",", Period: ".", Slash: "/", Semicolon: ";", Quote: "'", BracketLeft: "[", BracketRight: "]", Backslash: "\\",
    Backquote: "`", Minus: "-", Equal: "=", NumpadMultiply: "Num *", NumpadAdd: "Num +", NumpadSubtract: "Num -",
    NumpadDecimal: "Num .", NumpadDivide: "Num /", Space: "Space", Enter: "Enter", NumpadEnter: "Enter", Tab: "Tab", Escape: "Escape",
    ArrowUp: "ArrowUp", ArrowDown: "ArrowDown", ArrowLeft: "ArrowLeft", ArrowRight: "ArrowRight", Home: "Home", End: "End",
    PageUp: "PageUp", PageDown: "PageDown", Insert: "Insert", Delete: "Delete", Backspace: "Backspace",
  };
  return named[c] ?? null;
}

/** The keys pressed, as LBD stores them: "Ctrl+Alt+Shift+Meta+<key>" (only those held); null for
 * a modifier alone or a key LBD can't name. */
export function comboOf(e: { code: string; key: string; ctrlKey: boolean; altKey: boolean; shiftKey: boolean; metaKey: boolean }): string | null {
  const key = keyName(e);
  if (key === null) return null;
  return [e.ctrlKey && "Ctrl", e.altKey && "Alt", e.shiftKey && "Shift", e.metaKey && "Meta", key].filter(Boolean).join("+");
}

/** A key as shown: ⌘ for Meta, ⌥ for Alt on macOS; the arrow keys as arrows. */
export function keyText(combo: string): string {
  const arrows: Record<string, string> = { ArrowUp: "↑", ArrowDown: "↓", ArrowLeft: "←", ArrowRight: "→" };
  return combo
    .split(/\+(?=.)/)
    .map((p) => (p === "Meta" ? "⌘" : p === "Alt" && MAC ? "⌥" : arrows[p] ?? p))
    .join("+");
}

// ---- the functions that may have a key, and where --------------------------------------------------

/** The pages where a kind's entry is offered (so where its key works). */
export const KEY_PAGES_OF: Record<"actions" | "file_actions", KeyPage[]> = {
  file_actions: ["library", "explore", "figure"],
  actions: ["library"],
};

/** The pages where this function can run: one on files that aren't LBD's only where such a file can be
 *  open, Explore (read-only, by a reader) and the plugins' own pages (F-3217). */
function keyPagesOf(f: Keyable): KeyPage[] {
  if (f.kind === "file_actions" && !fileActionSuffixes(f.plugin, f.part as FileActionPart).some((s) => s.toLowerCase().endsWith(".lbd"))) return ["explore"];
  return KEY_PAGES_OF[f.kind];
}

export interface Keyable {
  plugin: Plugin;
  kind: "actions" | "file_actions";
  part: Contribution;
  /** "file_actions/<name>": its name in the settings */
  fn: string;
}

/** A plugin's functions that allow a key (`shortcut = true`), in its manifest's order. */
export function keyableFunctions(plugin: Plugin): Keyable[] {
  return (["file_actions", "actions"] as const).flatMap((kind) =>
    (plugin.parts[kind] as (Contribution & { shortcut?: boolean })[])
      .filter((p) => p.shortcut === true)
      .map((part) => ({ plugin, kind, part, fn: `${kind}/${part.name}` })),
  );
}

// ---- the keys given (the server's settings), kept current in every browser tab ---------------------

let keys: PluginKey[] = [];
let dropped: PluginKeysAnswer["dropped"] = [];
let started = false;
const listeners = new Set<() => void>();
let problem: string | null = null;

function take(a: PluginKeysAnswer) {
  keys = a.keys;
  dropped = [...dropped, ...a.dropped];
  problem = null;
  listeners.forEach((f) => f());
}

async function readKeys(): Promise<void> {
  try {
    take(await api.pluginKeys());
  } catch (e) {
    problem = `The keys of plugins' functions can't be read now (${e instanceof Error ? e.message : String(e)}); they work again once they are read.`;
    listeners.forEach((f) => f());
  }
}

/** The long poll's "plugin_keys_changed" (a key given or taken away in any browser tab). */
export function pluginKeysChanged() {
  if (started) void readKeys();
}

function useKeys(): PluginKey[] {
  return useSyncExternalStore(
    (f) => {
      if (!started) {
        started = true;
        void readKeys();
      }
      listeners.add(f);
      return () => {
        listeners.delete(f);
      };
    },
    () => keys,
  );
}

/** Give a function a key, or take it away (null); the keys as they are now. Throws with the reason. */
async function setKey(plugin: string, fn: string, key: string | null): Promise<void> {
  take(await api.setPluginKey(plugin, fn, key));
}

// ---- running a key: only on the pages where its function is offered --------------------------------

/** The plugin keys of the page shown: a key given to a function offered on `page` runs it there,
 * as its menu entry does. `file`: the file open on the page (Explore, Figure); the Library uses
 * its selection. Also says, once, a key dropped because its function no longer allows one. */
export function usePluginKeys(page: string, file: string | null) {
  const given = useKeys();
  const { on } = usePlugins();
  const toast = useToast();
  const now = useRef({ page, file, given, on, toast });
  now.current = { page, file, given, on, toast };

  useEffect(() => {
    const said = dropped.splice(0);
    for (const d of said) toast(d.text, "warning");
  });

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.repeat || !(e.ctrlKey || e.altKey || e.metaKey)) return;
      const { page, file, given, on, toast } = now.current;
      const lbdPage = page === "library" || page === "explore" || page === "figure";
      if (!lbdPage && !file) return;                       // (a plugin's page: with a file open on it)
      // not in a dialog (it is on top of the page), a floating window or an editor with its own keys
      const t = e.target instanceof Element ? e.target : null;
      if (document.querySelector("dialog[open]") || t?.closest(".floating, .cm-editor")) return;
      const combo = comboOf(e);
      const k = combo ? given.find((g) => g.key === combo) : undefined;
      if (!k) return;
      const plugin = on.find((p) => p.id === k.plugin);
      const fn = plugin && keyableFunctions(plugin).find((f) => f.fn === k.function);
      if (!plugin || !fn) return;                                                // off or gone
      if (lbdPage ? !keyPagesOf(fn).includes(page) : fn.kind !== "file_actions") return; // not offered here
      e.preventDefault();
      runKey(toast, fn, page, file);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
}

type Toast = ReturnType<typeof useToast>;

function runKey(toast: Toast, { plugin, kind, part }: Keyable, page: string, file: string | null) {
  if (kind === "actions") return void runAndSay(toast, plugin, kind, part);            // the Library's selection
  const files = page === "library" ? librarySelection() : file ? [file] : [];
  const where = page === "library" ? "select it in the Library" : `open it in ${KEY_PAGE_TITLES[page as KeyPage] ?? "this page"}`;
  if (files.length !== 1) {
    toast(`${plugin.name}: “${part.title}” works on one file: ${files.length ? `${files.length} are selected` : "none is chosen"}; ${where}.`, "warning");
    return;
  }
  const suffixes = fileActionSuffixes(plugin, part as FileActionPart);
  if (!endsWithAny(files[0], suffixes)) {
    toast(`${plugin.name}: “${part.title}” works on ${suffixes.join(", ")} files, not on ${files[0].split(/[\\/]/).pop()}.`, "warning");
    return;
  }
  void runAndSay(toast, plugin, kind, part, {}, files);
}

// ---- the window -------------------------------------------------------------------------------------

let asked: { plugin: string | null; n: number } | null = null;
const askListeners = new Set<() => void>();

/** Open ☰ → Keyboard shortcuts…; `plugin`: show that plugin's functions first (its card's link). */
export function openKeyboardShortcuts(plugin?: string) {
  asked = { plugin: plugin ?? null, n: (asked?.n ?? 0) + 1 };
  askListeners.forEach((f) => f());
}

/** The window when asked for (put once in the app). */
export function KeyboardShortcutsHost() {
  const shown = useSyncExternalStore(
    (f) => {
      askListeners.add(f);
      return () => {
        askListeners.delete(f);
      };
    },
    () => asked,
  );
  if (!shown) return null;
  return (
    <KeyboardShortcuts
      key={shown.n}
      plugin={shown.plugin}
      onClose={() => {
        asked = null;
        askListeners.forEach((f) => f());
      }}
    />
  );
}

/** One row of a plugin's function: which key, Set key… and Remove. */
interface FnRow {
  plugin: string;
  pluginName: string;
  on: boolean;
  fn: string;
  title: string;
  pages: KeyPage[];
}

function KeyboardShortcuts({ plugin: first, onClose }: { plugin: string | null; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useFocusReturn(ref);
  const given = useKeys();
  const { all, on } = usePlugins();
  const [setting, setSetting] = useState<string | null>(null);   // "<plugin> <fn>" being set
  const [said, setSaid] = useState<{ row: string; text: string } | null>(null);

  useEffect(() => {
    if (ref.current && !ref.current.open) ref.current.showModal();
  }, []);

  // every function that allows a key, of every plugin found (on or off), and the keys of plugins
  // not found now (removed), which stay until they come back
  const rows: FnRow[] = all.flatMap((p) =>
    keyableFunctions(p).map((f) => ({ plugin: p.id, pluginName: p.name, on: on.includes(p), fn: f.fn, title: f.part.title, pages: keyPagesOf(f) })),
  );
  for (const k of given)
    if (!rows.some((r) => r.plugin === k.plugin && r.fn === k.function) && !all.some((p) => p.id === k.plugin)) {
      const kind = k.function.split("/")[0] as "actions" | "file_actions";
      rows.push({ plugin: k.plugin, pluginName: k.plugin, on: false, fn: k.function, title: k.function.split("/")[1], pages: KEY_PAGES_OF[kind] ?? [] });
    }
  const keyOf = (r: FnRow) => given.find((k) => k.plugin === r.plugin && k.function === r.fn)?.key ?? null;
  const id = (r: FnRow) => `${r.plugin} ${r.fn}`;

  // opened from a plugin's card: its functions are shown, the first one's Set key… focused
  useLayoutEffect(() => {
    if (!first) return;
    // shown first: a closed dialog's buttons can't take the focus, and showModal would move it
    if (ref.current && !ref.current.open) ref.current.showModal();
    const el = ref.current?.querySelector<HTMLElement>(`[data-plugin="${CSS.escape(first)}"] button`);
    el?.scrollIntoView({ block: "center" });
    el?.focus();
  }, []);   // eslint-disable-line react-hooks/exhaustive-deps

  /** Why `combo` can't be the key of `r` (LBD's key on one of its pages, another function's), or null. */
  const refusal = (r: FnRow, combo: string): string | null => {
    const mods = combo.split("+").slice(0, -1);
    if (!MAC && mods.includes("Meta")) return "The Windows key belongs to the system: use Ctrl or Alt with a key.";
    if (!mods.some((m) => m === "Ctrl" || m === "Alt" || m === "Meta"))
      return `Use Ctrl or Alt with a key${MAC ? " (or ⌘)" : ""}, so typing in a field never runs it.`;
    for (const page of r.pages) {
      const lbd = lbdKeyOf(combo, page, MAC);
      if (lbd) return `${keyText(combo)} is LBD's key ${lbd.section.page === "everywhere" ? "on every page" : `on ${lbd.section.title}`}: ${lbd.row.what}. Choose another.`;
    }
    const other = given.find((k) => k.key === combo && !(k.plugin === r.plugin && k.function === r.fn));
    if (other) {
      const o = rows.find((x) => x.plugin === other.plugin && x.fn === other.function);
      return `${keyText(combo)} is already the key of “${o?.title ?? other.function}” of ${o?.pluginName ?? other.plugin}. Remove it there first, or choose another.`;
    }
    return null;
  };

  const capture = (r: FnRow, rowId: string) => async (e: ReactKeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Tab" && !e.ctrlKey && !e.altKey && !e.metaKey) return;      // leaves the box: cancelled
    e.preventDefault();
    e.stopPropagation();
    if (e.key === "Escape" && !e.ctrlKey && !e.altKey && !e.metaKey && !e.shiftKey) {
      setSetting(null);
      setSaid(null);
      return;
    }
    const combo = comboOf(e);
    if (combo === null) return;                       // a modifier alone: the key comes next
    const no = refusal(r, combo);
    if (no) return setSaid({ row: rowId, text: no });
    try {
      await setKey(r.plugin, r.fn, combo);
      setSetting(null);
      setSaid(null);
    } catch (err) {
      setSaid({ row: rowId, text: err instanceof Error ? err.message : String(err) });
    }
  };
  const remove = async (r: FnRow, rowId: string) => {
    try {
      await setKey(r.plugin, r.fn, null);
      setSaid(null);
    } catch (err) {
      setSaid({ row: rowId, text: err instanceof Error ? err.message : String(err) });
    }
  };

  const fnRows = (page: KeyPage) => {
    const here = rows.filter((r) => r.pages.includes(page));
    const plugins = [...new Set(here.map((r) => r.plugin))];
    return plugins.map((pid) => {
      const mine = here.filter((r) => r.plugin === pid);
      const off = !mine[0].on;
      return (
        <tbody key={pid} className={"keys-plugin" + (off ? " off" : "")} data-plugin={pid} aria-label={`${mine[0].pluginName}${off ? " (plugin off)" : ""}`}>
          <tr>
            <th colSpan={2} className="keys-plugin-name">
              {mine[0].pluginName}
              {off && <span className="muted small"> · plugin off</span>}
            </th>
          </tr>
          {mine.map((r) => {
            const key = keyOf(r);
            const rowId = `${page} ${id(r)}`;       // the same function is listed under each of its pages
            return (
              <tr key={r.fn} className="keys-fn" aria-label={r.title}>
                <td className="keys-keys">
                  {setting === rowId ? (
                    <input
                      className="keys-capture"
                      autoFocus
                      readOnly
                      aria-label={`Press the keys for ${r.title}`}
                      placeholder="Press the keys… (Esc: cancel)"
                      onKeyDown={capture(r, rowId)}
                      onBlur={() => setSetting(null)}
                    />
                  ) : key ? (
                    <kbd>{keyText(key)}</kbd>
                  ) : (
                    <span className="muted">no key</span>
                  )}
                </td>
                <td>
                  {r.title}{" "}
                  <span className="keys-fn-buttons">
                    <button type="button" className="small" onClick={() => (setSaid(null), setSetting(rowId))} aria-label={`Set key… for ${r.title}`}>
                      Set key…
                    </button>
                    {key && (
                      <button type="button" className="small" onClick={() => void remove(r, rowId)} aria-label={`Remove the key of ${r.title}`}>
                        Remove
                      </button>
                    )}
                  </span>
                  {said?.row === rowId && (
                    <span className="dialog-error keys-said" role="alert">
                      {said.text}
                    </span>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      );
    });
  };

  return (
    <dialog
      ref={ref}
      className="confirm-dialog keys-dialog"
      aria-labelledby="keys-title"
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
    >
      <div className="keys-head">
        <h3 id="keys-title">Keyboard shortcuts</h3>
        <CloseButton what="the keyboard shortcuts" onClick={onClose} />
      </div>
      <p className="small">
        Every key LBD knows, by page; a page's keys work only on that page.{MAC ? " ⌘ takes the place of Ctrl." : ""} Under a page, the functions of plugins that may
        have a key: <strong>Set key…</strong> gives one (press it, with Ctrl or Alt{MAC ? " or ⌘" : ""}), <strong>Remove</strong> takes it away. A plugin's key works on the
        pages where its function is offered, as its menu entry does.
      </p>
      {problem && <p className="dialog-error">{problem}</p>}
      <div className="keys-list">
        {KEY_SECTIONS.map((s) => (
          <section key={s.page} aria-label={s.title}>
            <h4>{s.title}</h4>
            {s.groups.map((g, i) => (
              <table key={i} className="keys-table">
                {g.title && <caption>{g.title}</caption>}
                <tbody>
                  {g.rows.map((row) => (
                    <tr key={row.keys}>
                      <th className="keys-keys">{row.keys}</th>
                      <td>{row.what}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ))}
            {s.page !== "everywhere" && rows.some((r) => r.pages.includes(s.page)) && (
              <table className="keys-table keys-plugins">
                <caption>Plugins</caption>
                {fnRows(s.page)}
              </table>
            )}
          </section>
        ))}
      </div>
    </dialog>
  );
}
