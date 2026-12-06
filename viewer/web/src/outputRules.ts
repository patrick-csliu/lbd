// The Output panel's pure rules (plan 30 §3d.3, plan 35 §7), kept apart from the panel so plain
// Node tests them (tests/outputRules.test.mjs): line order, the filter box's words, which view holds
// a line, and the choices an opening with new warnings or errors makes.

import type { LogLevel, LogLine, OutputView } from "./api";

/** Ids order the lines: their time, then their place among the lines of that millisecond. */
export function idKey(id: string): [string, number] {
  const [t, k] = id.split("#");
  return [t, Number(k) || 0];
}
export function newer(a: string, b: string | null): boolean {
  if (b === null) return true;
  const [ta, ka] = idKey(a);
  const [tb, kb] = idKey(b);
  return ta > tb || (ta === tb && ka > kb);
}

/** The filter box's words: "text" keeps lines with it, "!text" leaves them out; several, comma-separated. */
export function matches(text: string, filter: string): boolean {
  const parts = filter.split(",").map((p) => p.trim()).filter(Boolean);
  const want = parts.filter((p) => !p.startsWith("!")).map((p) => p.toLowerCase());
  const not = parts.filter((p) => p.startsWith("!") && p.length > 1).map((p) => p.slice(1).toLowerCase());
  const t = text.toLowerCase();
  return (!want.length || want.some((w) => t.includes(w))) && !not.some((w) => t.includes(w));
}

/** Whether a view holds a line (the views of /api/output: causes, or one plugin's lines). */
export function viewHolds(v: OutputView, l: LogLine): boolean {
  if (v.plugin) return l.plugin === v.plugin;
  if (v.causes === null) return true;
  return !l.plugin && v.causes.includes(l.cause);
}

export interface Choices {
  view: string;
  shown: ReadonlySet<LogLevel>;
  filter: string;
  onlyCall: number | null;
  clearedAt: string | null;
}

/** Opening the closed panel with new warnings or errors (plan 35 §7): the choices that show all of
 * them, changing only what hides one. The view: kept if it holds them all, else the first that does
 * (All holds every line); Warning and Error turned on; the search and "only this call" cleared only
 * if they hide one; Clear kept for the lines before them. */
export function openingChoices(c: Choices, fresh: LogLine[], views: OutputView[], lines: LogLine[]): Choices {
  if (!fresh.length) return c;
  const holdsAll = (v: OutputView | undefined) => !!v && fresh.every((l) => viewHolds(v, l));
  const current = views.find((v) => v.id === c.view);
  const view = holdsAll(current) ? c.view : (views.find((v) => v.id !== "all" && holdsAll(v)) ?? views.find((v) => v.id === "all"))?.id ?? "all";
  const shown = new Set(c.shown);
  shown.add("Warning");
  shown.add("Error");
  const filter = fresh.every((l) => matches(`${l.text} ${l.detail}`, c.filter)) ? c.filter : "";
  const onlyCall = view === c.view && fresh.every((l) => l.call === c.onlyCall) ? c.onlyCall : null;
  let clearedAt = c.clearedAt;
  if (clearedAt !== null && !fresh.every((l) => newer(l.id, clearedAt))) {
    const at = lines.findIndex((l) => l.id === fresh[0].id);
    clearedAt = at > 0 ? lines[at - 1].id : null;
  }
  return { view, shown, filter, onlyCall, clearedAt };
}
