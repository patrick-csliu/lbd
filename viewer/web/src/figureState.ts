// The Figure page's state (plan 20, 20.2 point 7, 20a §7.2, §8): the saved view (or automatic)
// with the page's unsaved changes over it. Changes are kept as they travel with a tab (TabState):
// `spec` and `override` hold only what differs. A removed setting (so clearing a field removes a
// saved one, and Save view writes it removed): in `spec` null, in `override` REMOVED (in a style,
// null is a value: "automatic"). The page draws the result
// whole (`whole: true` to the server). Kept apart for plain-Node tests (tests/figureState.test.mjs).

export type Json = string | number | boolean | null | Json[] | { [k: string]: Json };
export type JsonObject = { [k: string]: Json };

/** A plot spec with changes over it: a key in the changes replaces it, null removes it. */
export function specWith<T extends Record<string, unknown>>(saved: T | null | undefined, changes: Record<string, unknown>): T {
  const out: Record<string, unknown> = { ...(saved ?? {}) };
  for (const [k, v] of Object.entries(changes)) {
    if (v === null || v === undefined) delete out[k];
    else out[k] = v;
  }
  return out as T;
}

function isObj(v: unknown): v is JsonObject {
  return v !== null && typeof v === "object" && !Array.isArray(v);
}

/** A style setting removed by the changes (null is a value of its own in a style: automatic). */
export const REMOVED: JsonObject = { $removed: true };
function isRemoved(v: unknown): boolean {
  return isObj(v) && v.$removed === true && Object.keys(v).length === 1;
}

/** A style with changes over it, setting by setting (deep): REMOVED removes a setting. */
export function styleWith(saved: JsonObject | null | undefined, changes: JsonObject): JsonObject {
  const out: JsonObject = { ...(saved ?? {}) };
  for (const [k, v] of Object.entries(changes)) {
    if (isRemoved(v)) delete out[k];
    else if (isObj(v) && isObj(out[k])) {
      const inner = styleWith(out[k] as JsonObject, v);
      if (Object.keys(inner).length) out[k] = inner;
      else delete out[k];
    } else if (isObj(v)) {
      const inner = styleWith({}, v);
      if (Object.keys(inner).length) out[k] = inner;
    } else out[k] = v;
  }
  return out;
}

/** The changes that turn `saved` into `wanted` (style, deep): what to keep as unsaved. */
export function styleChanges(saved: JsonObject | null | undefined, wanted: JsonObject): JsonObject {
  const base = saved ?? {};
  const out: JsonObject = {};
  for (const k of new Set([...Object.keys(base), ...Object.keys(wanted)])) {
    const a = base[k];
    const b = wanted[k];
    if (b === undefined) out[k] = REMOVED;
    else if (isObj(a) && isObj(b)) {
      const inner = styleChanges(a, b);
      if (Object.keys(inner).length) out[k] = inner;
    } else if (JSON.stringify(a) !== JSON.stringify(b)) out[k] = b;
  }
  return out;
}

/** Whether two JSON values are the same (key order ignored). */
export function same(a: unknown, b: unknown): boolean {
  if (isObj(a) && isObj(b)) {
    const ka = Object.keys(a).filter((k) => a[k] !== undefined);
    const kb = Object.keys(b).filter((k) => b[k] !== undefined);
    return ka.length === kb.length && ka.every((k) => same(a[k], b[k]));
  }
  if (Array.isArray(a) && Array.isArray(b)) return a.length === b.length && a.every((x, i) => same(x, b[i]));
  return a === b;
}

/** The page's changes, as kept per tab. */
export interface Changes {
  spec: Record<string, unknown>;
  preset: string | null;
  override: JsonObject;
}

export const NO_CHANGES: Changes = { spec: {}, preset: null, override: {} };

/** Whether the changes change anything shown, over this saved view and style. */
export function changesAnything(c: Changes, savedSpec: Record<string, unknown> | null | undefined, savedStyle: JsonObject | null | undefined): boolean {
  return (
    c.preset !== null ||
    !same(specWith(savedSpec ?? {}, c.spec), savedSpec ?? {}) ||
    !same(styleWith(savedStyle ?? {}, c.override), savedStyle ?? {})
  );
}

/** Undo and redo over the whole state (20a §6): a list of states and where the page is in it. */
export interface History<T> {
  past: T[];
  now: T;
  future: T[];
}

export const HISTORY_LIMIT = 200;

export function step<T>(h: History<T>, next: T): History<T> {
  if (same(next, h.now)) return h;
  return { past: [...h.past, h.now].slice(-HISTORY_LIMIT), now: next, future: [] };
}

export function undo<T>(h: History<T>): History<T> {
  if (!h.past.length) return h;
  return { past: h.past.slice(0, -1), now: h.past[h.past.length - 1], future: [h.now, ...h.future] };
}

export function redo<T>(h: History<T>): History<T> {
  if (!h.future.length) return h;
  return { past: [...h.past, h.now], now: h.future[0], future: h.future.slice(1) };
}
