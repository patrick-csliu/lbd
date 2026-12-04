// The Library's columns from plugins (plan 30e, 3d; server: plugin_library.py). A plugin's extractor
// fills them from each file's header; the user chooses them in the column titles' menu, after LBD's
// own columns. They are kept in their own setting (library.plugin_columns), so LBD's own columns
// and their checks stay as they are. Without a plugin column chosen the Library looks as before.

import { useEffect, useSyncExternalStore } from "react";

import { api } from "./api";
import type { LibraryRow, PluginColumn, PluginColumns } from "./api";
import { usePlugins } from "./plugins/plugins";

const EMPTY: PluginColumns & { loaded: boolean } = { available: [], shown: [], notes: [], loaded: false };
let store: PluginColumns & { loaded: boolean } = EMPTY;
const listeners = new Set<() => void>();
let asked = false;
const said = new Set<string>(); // notes already shown in this browser tab

function set(next: PluginColumns) {
  store = { ...next, loaded: true };
  listeners.forEach((f) => f());
}

/** Read the columns again (the plugins changed, or a column was chosen in another tab). */
export async function readPluginColumns(): Promise<void> {
  try {
    set(await api.libraryPluginColumns());
  } catch (e) {
    // the Library still works with LBD's own columns, and says why these aren't shown
    set({ available: [], shown: [], notes: [`The Library's columns from plugins couldn't be read: ${(e as Error).message}`] });
  }
}

/** The columns from plugins: offered, shown (each with its width) and notes; read again whenever
 *  the plugins change (turned on or off, added, removed). */
export function usePluginColumns(): PluginColumns & { loaded: boolean } {
  const plugins = usePlugins();
  useEffect(() => {
    void readPluginColumns();
  }, [plugins]);
  if (!asked) {
    asked = true;
    void readPluginColumns();
  }
  return useSyncExternalStore(
    (f) => {
      listeners.add(f);
      return () => void listeners.delete(f);
    },
    () => store,
    () => store,
  );
}

/** The notes not shown yet in this browser tab (each once). */
export function newNotes(cols: PluginColumns): string[] {
  const fresh = cols.notes.filter((n) => !said.has(n));
  fresh.forEach((n) => said.add(n));
  return fresh;
}

/** Choose the shown columns (in order, with their widths); every tab's list follows. */
export async function setPluginColumns(columns: { id: string; width: number | null }[]): Promise<void> {
  set(await api.setLibraryPluginColumns(columns));
}

/** A row's text in a plugin column: its value with the column's unit; "⚠" when the plugin failed. */
export function pluginCellText(r: LibraryRow, c: PluginColumn): string {
  const v = r.plugin_values?.[c.id];
  if (!v) return "";
  if (v.error !== undefined) return "⚠";
  return v.number !== null && v.unit ? `${v.text} ${v.unit}` : v.text;
}

/** Its tooltip: the whole text, or the plugin's words when it failed for this file. */
export function pluginCellTip(r: LibraryRow, c: PluginColumn): string | undefined {
  const v = r.plugin_values?.[c.id];
  if (!v) return undefined;
  if (v.error !== undefined) return `${v.error} (the plugin's log has more: Output panel)`;
  return pluginCellText(r, c);
}

/** A plugin column's title tooltip: where it comes from. */
export function pluginColumnTip(c: PluginColumn): string {
  return `${c.title}: a column from the plugin ${c.plugin_name}${c.help ? ` (${c.help})` : ""}`;
}
