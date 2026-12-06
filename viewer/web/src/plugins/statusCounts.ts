// The counts in the plugins' status items (plan 35 §18): LBD counts each rule's Library search over
// the whole Library (server: plugin_counts.py, GET /api/plugins/status-counts) and keeps the counts
// current. This browser tab reads them when the status bar first needs them, again when the server
// says a count changed (the long poll's "status_counts_changed", App.tsx → statusCountsChanged),
// when the plugins change, and after a status item's function answered (its `Count` rules). While a
// count isn't known (`unchecked`: the Library still reading the folders after LBD starts, a pattern
// not finished) they are read again every UNKNOWN_AGAIN ms too: the server's word that it is known
// now may have come before this tab listened (review p35-install #3).

import { useSyncExternalStore } from "react";

import { api } from "../api";
import type { StatusCount, StatusCounts } from "../api";

let counts: StatusCounts | null = null;
let problem: string | null = null;
const listeners = new Set<() => void>();
let reading = false;
let again = false;
const UNKNOWN_AGAIN = 3000;
let unknownTimer: number | null = null;

async function read() {
  if (reading) {
    again = true;
    return;
  }
  reading = true;
  try {
    counts = await api.pluginStatusCounts();
    problem = null;
  } catch (e) {
    problem = `The counts can't be read now (${e instanceof Error ? e.message : String(e)}); they are read again at the next change.`;
  } finally {
    reading = false;
  }
  listeners.forEach((f) => f());
  const unknown = Object.values(counts?.plugins ?? {}).some((p) => Object.values(p.items).some((rules) => rules.some((c) => c.unchecked)));
  if (unknownTimer !== null) window.clearTimeout(unknownTimer);
  unknownTimer = unknown ? window.setTimeout(() => {
    unknownTimer = null;
    if (listeners.size > 0) void read();
  }, UNKNOWN_AGAIN) : null;
  if (again) {
    again = false;
    void read();
  }
}

/** The server said a count changed (or the plugins or a status item's rules did): read them again. */
export function statusCountsChanged() {
  if (listeners.size > 0) void read();
}

const subscribe = (f: () => void) => {
  if (listeners.size === 0) void read();
  listeners.add(f);
  return () => listeners.delete(f);
};
let snap: { counts: StatusCounts | null; problem: string | null } = { counts, problem };
const snapshot = () => {
  if (snap.counts !== counts || snap.problem !== problem) snap = { counts, problem };
  return snap;
};

/** A status item's counts (manifest rules first, then its function's), and why they can't be read. */
export function useStatusCounts(pluginId: string, item: string): { counts: StatusCount[] | null; problem: string | null } {
  const now = useSyncExternalStore(subscribe, snapshot);
  const known = now.counts?.plugins[pluginId]?.items[item] ?? null;
  return { counts: known, problem: now.problem };
}

/** The plugin's counting rules that are refused, each with which rule and why (its card says them). */
export function useStatusCountProblems(pluginId: string): string[] {
  const now = useSyncExternalStore(subscribe, snapshot);
  return now.counts?.plugins[pluginId]?.problems ?? [];
}

/** The item's text in the bar: `text` with each {name} replaced by its count ("…" while it isn't
 *  known, "?" when its search is refused or it isn't known now); `{{` and `}}` are a brace, as in
 *  the manifest's check. */
export function countedText(text: string, counts: StatusCount[] | null): string {
  return text.replace(/\{\{|\}\}|\{([^{}]+)\}/g, (whole: string, name: string | undefined) => {
    if (name === undefined) return whole[0];
    const c = counts?.find((x) => x.name === name);
    if (!c) return "…";
    if (c.refused || c.unchecked) return "?";
    return c.count === null ? "…" : String(c.count);
  });
}
