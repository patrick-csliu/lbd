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
  /** Keys of `spec` changed along with a choice, not by hand (withPatch): they go when the choices
   *  are the saved ones again. Kept in this page only (not when a tab moves). */
  auto?: string[];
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

// ---- one plot or another (plan 26, decision 1 b) ---------------------------------------------
// Only another plot type or another horizontal axis is "another plot": then what the saved view
// made for its plot (labels, marks, limits, ticks, curve looks) is left out, with a note; adding or
// removing values keeps them (values are compared as a set). lbd.plot's resolve_spec has the same
// rule (render.py), so a script and the page agree. What is left out is worked out from the current
// choices against the saved view each time, never stored as removals in the changes, so a choice
// set back gives the saved view again (F-1404).

/** Saved settings made for their plot: left out while another plot is shown. The title stays: it
 *  names the figure, whatever plot draws it (as lbd.plot's KIND_FREE_KEYS). */
export const PLOT_OWN_KEYS = ["x_label", "y_label", "z_label", "right_label", "annotations", "limits", "ticks", "curves", "select"] as const;
/** Saved settings of one plot type: left out while another type is shown (with PLOT_OWN_KEYS).
 *  The values, complex mode, log scales, title and the types' own options stay. */
const KIND_OWN_KEYS: string[] = ["x", "y", "series", "index", "color", "all", "right", "right_scale", ...PLOT_OWN_KEYS];
/** The limits and ticks that mean something else in another complex mode (dB, phase …). */
const COMPLEX_PARTS = ["y", "right", "color"];
/** The choices of what is plotted; a change of one may change other settings with it (F-1404). */
const CHOICE_KEYS = ["kind", "values", "x", "y", "series", "complex"];
/** A setting the same as missing (its default). */
const DEFAULTS: Record<string, unknown> = { kind: "auto", x_scale: "linear", y_scale: "linear" };

export interface LeftOut {
  /** Another plot type or horizontal axis than the saved view's. */
  otherPlot: boolean;
  /** The saved settings not used, whole. */
  keys: string[];
  /** Parts of the saved limits and ticks not used (another complex mode): {limits: ["y"]}. */
  parts: Record<string, string[]>;
  /** The saved complex mode, when `parts` are for another one. */
  complexWas: string | null;
}

/** What of the saved view is left out under these changes. `savedX`: the horizontal axis the saved
 *  view draws when it names none (automatic). */
export function leftOut(saved: Record<string, unknown>, changes: Record<string, unknown>, savedX?: string | null): LeftOut {
  const savedKind = saved.kind && saved.kind !== "auto" ? saved.kind : undefined;
  const kind = changes.kind;
  const otherKind = savedKind !== undefined && kind !== undefined && kind !== null && kind !== savedKind;
  const sx = (saved.x as string | undefined) ?? savedX ?? undefined;
  const otherX = !otherKind && sx !== undefined && changes.x !== undefined && changes.x !== null && changes.x !== sx;
  const own: readonly string[] = otherKind ? KIND_OWN_KEYS : otherX ? PLOT_OWN_KEYS : [];
  const keys: string[] = own.filter((k) => saved[k] !== undefined && !(k in changes));
  // a complex mode of one plot type only (the I/Q plane of scatter plots) doesn't go to another type
  if (otherKind && (saved.complex === "iq" || saved.complex === "re_im") && !("complex" in changes)) keys.push("complex");
  const parts: Record<string, string[]> = {};
  const was = (saved.complex as string | undefined) ?? "abs";
  const now = "complex" in changes ? ((changes.complex as string | null) ?? "abs") : was;
  if (now !== was) {
    for (const key of ["limits", "ticks"]) {
      const part = saved[key];
      if (keys.includes(key) || key in changes || !part || typeof part !== "object") continue;
      const axes = COMPLEX_PARTS.filter((a) => a in (part as Record<string, unknown>));
      if (axes.length) parts[key] = axes;
    }
  }
  return { otherPlot: otherKind || otherX, keys, parts, complexWas: Object.keys(parts).length ? was : null };
}

/** The saved view with the changes over it, without what is left out. */
export function shownSpec<T = Record<string, unknown>>(saved: Record<string, unknown>, changes: Record<string, unknown>, out: LeftOut): T {
  const s = specWith(saved, changes) as Record<string, unknown>;
  for (const k of out.keys) delete s[k];
  for (const [key, axes] of Object.entries(out.parts)) {
    const kept = Object.fromEntries(Object.entries(s[key] as Record<string, unknown>).filter(([a]) => !axes.includes(a)));
    if (Object.keys(kept).length) s[key] = kept;
    else delete s[key];
  }
  return s as unknown as T;
}

/** The changes without what changes nothing: a setting set to its saved value (values as a set,
 *  a default as missing), a removal of a setting the saved view doesn't have. */
export function tidy(saved: Record<string, unknown>, changes: Record<string, unknown>): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(changes)) {
    const s = saved[k];
    if (v === undefined) continue;
    if (v === null ? s === undefined || (k in DEFAULTS && s === DEFAULTS[k]) : same(v, s)) continue;
    if (k in DEFAULTS && v === DEFAULTS[k] && s === undefined) continue;
    if (k === "values" && Array.isArray(v) && Array.isArray(s) && sameSet(v, s)) continue;
    out[k] = v;
  }
  return out;
}

function sameSet(a: unknown[], b: unknown[]): boolean {
  return a.length === b.length && a.every((x) => b.some((y) => same(x, y)));
}

/**
 * A change of the plot settings (`patch`: undefined removes a key) over the changes `c`.
 * `live`: the page's own rules for what goes with it (a curve's look with its curve, limits of a
 * part the plot no longer has), given the settings before and after.
 *
 * A change of a choice (plot type, values, axes, series, complex mode) may change other settings
 * with it: those are remembered (`auto`), and when the choices are back to the saved ones they go,
 * so the saved view is shown again (F-1404). Another plot type drops this page's own settings of
 * the old type (axes, series, colours …); the saved ones are left out while the type differs
 * (leftOut), so they come back with the saved type.
 */
export function withPatch(
  saved: Record<string, unknown>,
  c: Changes,
  patch: Record<string, unknown>,
  live: (before: Record<string, unknown>, spec: Record<string, unknown>) => Record<string, unknown>,
): Changes {
  const choice = CHOICE_KEYS.some((k) => patch[k] !== undefined && patch[k] !== null);
  const auto = new Set(c.auto ?? []);
  const merged: Record<string, unknown> = { ...c.spec };
  for (const [k, v] of Object.entries(patch)) {
    if (v === undefined || v === null) {
      if (choice && "kind" in patch && KIND_OWN_KEYS.includes(k)) {
        delete merged[k];                                 // the old type's: the saved one is left out
        auto.delete(k);
        continue;
      }
      merged[k] = null;
      if (choice) auto.add(k);
      else auto.delete(k);                                // cleared by hand
    } else {
      merged[k] = v;
      auto.delete(k);
    }
  }
  const after = live(c.spec, merged);
  for (const k of new Set([...Object.keys(after), ...Object.keys(merged)])) if (!same(after[k], merged[k])) auto.add(k);
  let spec = tidy(saved, after);
  if (choice && !CHOICE_KEYS.some((k) => k in spec && !auto.has(k))) {
    for (const k of auto) delete spec[k];                 // the choices are the saved ones again
    auto.clear();
    spec = tidy(saved, spec);
  }
  for (const k of [...auto]) if (!(k in spec)) auto.delete(k);
  const next: Changes = { ...c, spec };
  if (auto.size) next.auto = [...auto];
  else delete next.auto;
  return next;
}

/**
 * The changes made while Save view was writing, over the view it saved (F-1400): `sent` are the
 * changes that were saved (over `oldSaved`), `now` the changes when the save answered; the result
 * holds what changed since the click, over `newSaved` (the file's new saved view).
 */
export function rebase(oldSaved: Record<string, unknown>, sent: Record<string, unknown>, now: Record<string, unknown>, newSaved: Record<string, unknown>): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const k of new Set([...Object.keys(sent), ...Object.keys(now)])) {
    if (same(sent[k], now[k])) continue;                     // saved as it is now
    out[k] = k in now ? now[k] : oldSaved[k] ?? null;        // changed, or taken back (Undo) since
  }
  return tidy(newSaved, out);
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
