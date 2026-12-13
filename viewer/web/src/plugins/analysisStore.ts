// The results of analyses with a tab of their own (plan 36 E; server: analysis_tab.py), for one file open in
// Explore. They belong to the file and its value, not to a card or a panel: the tab, every panel's plot
// and the tab opened again later read them here. A panel asks for what it shows (`PanelResults`,
// AnalysisTab.tsx) whenever its curve, its plot or the results change.

import { useSyncExternalStore } from "react";

import type { JsonObject, TabColumn, TabShown } from "../api";
import type { AnalysisPart, Plugin } from "./plugins";

/** One analysis offered in a tab. */
export interface Offered {
  plugin: Plugin;
  part: AnalysisPart;
}
export const offeredKey = (o: Offered) => `${o.plugin.id}/${o.part.name}`;

/** What the user set for one number in the table: held, started from, limited (stored units). */
export interface Constraint {
  start?: number;
  fixed?: number;
  low?: number;
  high?: number;
}

/** The form of one analysis for this file: what is set (the others are the defaults), the range chosen
 *  (null: what is in view), what the table's rows hold. */
export interface Form {
  params: JsonObject;
  range: [number, number] | null;
  constraints: Record<string, Constraint>;
}

/** A run going on. */
export interface Running {
  run: number;
  scope: "one" | "all";
  done: number;
  total: number;
}

/** Where an analysis would start on the curve shown: before the first run, or after another model was chosen. */
export interface Start {
  key: string;
  numbers: Record<string, number | null> | null;
  columns: TabColumn[];
  about: Record<string, string>;
  curves: TabShown["curves"];
  lines: TabShown["lines"];
}

export interface FileResults {
  /** the analysis chosen in each tab ("<plugin>/<name>") */
  chosen: Record<string, string>;
  forms: Record<string, Form>;
  scope: Record<string, "one" | "all">;
  /** the value worked on, where a panel shows several */
  value: string | null;
  /** the curve chosen in the tab's plot (its place on the curves' own axis; the sliders have theirs), until
   *  the cursor chooses another */
  at: Record<string, number> | null;
  /** draw the results on the plots */
  draw: boolean;
  running: Running | null;
  problem: { text: string; error: unknown } | null;
  /** each panel's answer, by "<panel>|<analysis>|<value>" */
  shown: Record<string, TabShown>;
  start: Start | null;
  /** grows when results were made, saved or removed: the panels ask again */
  version: number;
}

const FRESH: FileResults = { chosen: {}, forms: {}, scope: {}, value: null, at: null, draw: true, running: null, problem: null, shown: {}, start: null, version: 0 };
const files = new Map<string, FileResults>();
const listeners = new Set<() => void>();

export const resultsOf = (path: string): FileResults => files.get(path) ?? FRESH;
export function changeResults(path: string, change: (r: FileResults) => Partial<FileResults>): void {
  const now = resultsOf(path);
  files.set(path, { ...now, ...change(now) });
  listeners.forEach((f) => f());
}
export function useResults(path: string): FileResults {
  return useSyncExternalStore(
    (f) => {
      listeners.add(f);
      return () => listeners.delete(f);
    },
    () => resultsOf(path),
  );
}

// ---- the form ----------------------------------------------------------------------------------

const lastKey = (key: string) => `lbd-analysis-last:${key}`;
const OWN = ["range", "constraints"];                   // not kept for the next file: they are about this one's data
const kindOfParam = (part: AnalysisPart, name: string) => part.parameters?.[name]?.["x-lbd-kind"] as string | undefined;
/** The name of the analysis's parameter of this kind, if it has one. */
export const paramOfKind = (part: AnalysisPart, kind: "range" | "constraints") => Object.keys(part.parameters ?? {}).find((n) => kindOfParam(part, n) === kind);

/** A new form: what was used last time in this browser (the model chosen, its degree …). */
function firstForm(o: Offered): Form {
  let params: JsonObject = {};
  try {
    const kept = JSON.parse(localStorage.getItem(lastKey(offeredKey(o))) ?? "{}") as JsonObject;
    params = Object.fromEntries(Object.entries(kept).filter(([n]) => o.part.parameters?.[n] && !OWN.includes(kindOfParam(o.part, n) ?? "")));
  } catch {
    /* storage unavailable or not ours: the defaults */
  }
  return { params, range: null, constraints: {} };
}
export const formOf = (path: string, o: Offered): Form => resultsOf(path).forms[offeredKey(o)] ?? firstForm(o);
export function setForm(path: string, o: Offered, form: Form): void {
  changeResults(path, (r) => ({ forms: { ...r.forms, [offeredKey(o)]: form } }));
}
export function rememberForm(o: Offered, form: Form): void {
  try {
    localStorage.setItem(lastKey(offeredKey(o)), JSON.stringify(form.params));
  } catch {
    /* storage unavailable: not remembered */
  }
}

/** The form as the analysis's parameters: the defaults under what is set, the range (none chosen: what is
 *  in view, `view`; null: everything), the table's rows. */
export function parametersOf(o: Offered, form: Form, view: [number, number] | null): JsonObject {
  const out: JsonObject = {};
  for (const [name, schema] of Object.entries(o.part.parameters ?? {})) {
    const kind = schema["x-lbd-kind"];
    if (kind === "range") {
      const r = form.range ?? view;
      if (r) out[name] = r;
    } else if (kind === "constraints") out[name] = form.constraints as unknown as JsonObject;
    else if (form.params[name] !== undefined) out[name] = form.params[name];
    else if (schema.default !== undefined) out[name] = schema.default;
  }
  return out;
}

/** Whether results made with `made` are those of the form now. The range counts only when one is
 *  chosen: what is in view changes with every zoom and isn't a setting. */
export function sameSettings(o: Offered, form: Form, made: JsonObject): boolean {
  const now = parametersOf(o, form, null);
  const range = paramOfKind(o.part, "range");
  const left = (p: JsonObject) => JSON.stringify(Object.keys(o.part.parameters ?? {}).filter((n) => n !== range || form.range).map((n) => [n, p[n] ?? o.part.parameters?.[n]?.default ?? null]));
  return left(now) === left(made);
}

/** The form that made these results (a saved fit opened again): its range only when it wasn't all. */
export function formFrom(o: Offered, made: JsonObject): Form {
  const range = paramOfKind(o.part, "range"), held = paramOfKind(o.part, "constraints");
  return {
    params: Object.fromEntries(Object.entries(made).filter(([n]) => o.part.parameters?.[n] && n !== range && n !== held)),
    range: null,
    constraints: (held ? (made[held] as unknown as Record<string, Constraint>) : undefined) ?? {},
  };
}
