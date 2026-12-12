// The plugins' entries in LBD's menus (plan 36 D): one rule for every menu they come into, so a menu
// stays short with many plugins and says whose each entry is.
import type { MenuEntry } from "../menu";

/** One plugin's entries for a menu. */
export interface PluginEntries {
  plugin: { id: string; name: string };
  entries: Exclude<MenuEntry, "-">[];
}

/** This many entries of plugins still stand one under the other, each with its plugin's name. */
const FLAT_MOST = 3;

/** A few entries: in the menu itself, the plugin's name greyed after each; more: a submenu per plugin. */
export function pluginEntries(groups: PluginEntries[]): MenuEntry[] {
  const some = groups.filter((g) => g.entries.length > 0);
  if (some.reduce((n, g) => n + g.entries.length, 0) <= FLAT_MOST) return some.flatMap((g) => g.entries.map((e) => ({ ...e, hint: e.hint ?? g.plugin.name })));
  return some.map((g) => ({ label: g.plugin.name, items: g.entries }));
}

/** A button's words: a title without the "…" that says a dialog follows (its tooltip says so). */
export const withoutDots = (title: string): string => title.replace(/\s*(…|\.\.\.)$/, "");

/** Whether a title says that a dialog or window follows. */
export const asksFirst = (title: string): boolean => withoutDots(title) !== title;
