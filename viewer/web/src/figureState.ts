// The Figure page's state (plan 20, 20.2 point 7, 20a §7.2, §8; plan 28a §6): the saved view (or
// automatic) with the page's unsaved changes over it. Changes are kept as they travel with a tab
// (TabState): `spec` and `override` hold only what differs.
//
// A view (`lbd_view: 2`, plan 28a §4) is changed path by path, as a style is (styleWith /
// styleChanges): a data choice ("kind", "values" …) whole, a group's property ("axes.xlim",
// "mappable.clim") on its own, a call's argument ("kwargs.colorbar.ticks") and a plot type's own
// choice ("lbd.matrix.numbers") one level deeper, and the lists (`lines`, `calls`) whole. In the
// view's changes null removes a setting (so clearing a field removes a saved one, and Save view
// writes it removed); in a style's changes REMOVED does (in a style, null is a value: "automatic").
// The page draws the result whole (`whole: true` to the server). Kept apart for plain-Node tests
// (tests/figureState.test.mjs).

// The leave-out rule's classes, shared with lbd.plot (render.resolve_spec reads the same file).
import VIEW_PATHS from "../../../languages/python/src/lbd/plot/view_paths.json" with { type: "json" };

export type Json = string | number | boolean | null | Json[] | { [k: string]: Json };
export type JsonObject = { [k: string]: Json };
type View = Record<string, unknown>;

function isObj(v: unknown): v is Record<string, unknown> {
  return v !== null && typeof v === "object" && !Array.isArray(v);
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

// ---- a view, path by path -------------------------------------------------------------------

/** How many levels of each group are its own settings; any other key is one setting, whole. */
const DEPTH: Record<string, number> = { axes: 1, right_axes: 1, mappable: 1, kwargs: 2, lbd: 2 };

/** A view as {path: value}: "kind", "axes.xlim", "kwargs.colorbar.ticks", "lbd.matrix.numbers",
 *  "lines". In changes, null (or undefined in a patch) at a path removes it. */
export type Flat = Record<string, unknown>;

export function flatten(view: object | null | undefined): Flat {
  const out: Flat = {};
  const walk = (path: string, v: unknown, depth: number) => {
    if (depth > 0 && isObj(v)) {
      for (const [k, x] of Object.entries(v)) walk(`${path}.${k}`, x, depth - 1);
    } else out[path] = v;
  };
  for (const [k, v] of Object.entries(view ?? {})) walk(k, v, DEPTH[k] ?? 0);
  return out;
}

/** A view from its paths (the inverse of flatten); undefined values are left out. */
export function unflatten<T = View>(flat: Flat): T {
  const out: Record<string, unknown> = {};
  for (const [path, v] of Object.entries(flat)) {
    if (v === undefined) continue;
    const parts = splitPath(path);
    let at = out;
    for (const p of parts.slice(0, -1)) {
      if (!isObj(at[p])) at[p] = {};
      at = at[p] as Record<string, unknown>;
    }
    at[parts[parts.length - 1]] = v;
  }
  return out as T;
}

/** A path's parts: as deep as its group goes ("kwargs.colorbar.ticks" → three parts). */
function splitPath(path: string): string[] {
  const [head, ...rest] = path.split(".");
  const depth = DEPTH[head] ?? 0;
  if (!rest.length || depth === 0) return [path];
  return [head, ...rest.slice(0, depth - 1), rest.slice(depth - 1).join(".")].filter((p) => p !== "");
}

const under = (path: string, p: string) => p.startsWith(`${path}.`);

/** `flat` with `path` set to `value` (null or undefined: removed), and whatever was under it gone. */
function setFlat(flat: Flat, path: string, value: unknown): void {
  for (const p of Object.keys(flat)) if (under(path, p)) delete flat[p];
  if (value === null || value === undefined) delete flat[path];
  else flat[path] = value;
}

/** A view with changes over it, path by path: null (or undefined) removes a setting. */
export function viewWith<T = View>(saved: object | null | undefined, changes: object | null | undefined): T {
  const out = flatten(saved);
  const ch = flatten(changes);
  // a whole group removed first, then its own settings over it
  for (const p of Object.keys(ch).sort((a, b) => a.length - b.length)) setFlat(out, p, ch[p]);
  return unflatten<T>(out);
}

/** The changes that turn `saved` into `wanted` (a view, path by path): what to keep as unsaved. */
export function viewChanges(saved: object | null | undefined, wanted: object): View {
  const a = flatten(saved);
  const b = flatten(wanted);
  const out: Flat = {};
  for (const p of new Set([...Object.keys(a), ...Object.keys(b)])) {
    if (b[p] === undefined) out[p] = null;
    else if (!same(a[p], b[p])) out[p] = b[p];
  }
  return unflatten(out);
}

/** Set settings in a view's changes ({path: value}; null removes the saved one). */
export function withPaths(changes: View, writes: Flat): View {
  const out = flatten(changes);
  for (const [p, v] of Object.entries(writes)) {
    for (const k of Object.keys(out)) if (under(p, k)) delete out[k];
    out[p] = v;
  }
  return unflatten(out);
}

/** A view's value at a path ("axes.xlim", "kwargs.colorbar"), or undefined. */
export function viewAt(view: object | null | undefined, path: string): unknown {
  let at: unknown = view ?? {};
  for (const p of splitPath(path)) {
    if (!isObj(at)) return undefined;
    at = at[p];
  }
  return at;
}

// ---- the style --------------------------------------------------------------------------------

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
      const inner = styleWith(out[k] as JsonObject, v as JsonObject);
      if (Object.keys(inner).length) out[k] = inner;
      else delete out[k];
    } else if (isObj(v)) {
      const inner = styleWith({}, v as JsonObject);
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
      const inner = styleChanges(a as JsonObject, b as JsonObject);
      if (Object.keys(inner).length) out[k] = inner;
    } else if (JSON.stringify(a) !== JSON.stringify(b)) out[k] = b;
  }
  return out;
}

// ---- the page's changes ------------------------------------------------------------------------

/** The page's changes, as kept per tab. */
export interface Changes {
  /** Over the saved view, path by path (null: removed). */
  spec: View;
  preset: string | null;
  override: JsonObject;
  /** Paths of `spec` changed along with a choice, not by hand (withPatch): they go when the choices
   *  are the saved ones again. Kept in this page only (not when a tab moves). */
  auto?: string[];
}

export const NO_CHANGES: Changes = { spec: {}, preset: null, override: {} };

/** Whether the changes change anything shown, over this saved view and style. */
export function changesAnything(c: Changes, savedSpec: View | null | undefined, savedStyle: JsonObject | null | undefined): boolean {
  return (
    c.preset !== null ||
    !same(viewWith(savedSpec ?? {}, c.spec), savedSpec ?? {}) ||
    !same(styleWith(savedStyle ?? {}, c.override), savedStyle ?? {})
  );
}

// ---- one plot or another (plan 26, decision 1 b; plan 28a §4) ---------------------------------
// Only another plot type or another horizontal axis is "another plot": then what the saved view
// made for its plot is left out, with a note; adding or removing values keeps it (values are
// compared as a set). The classes of each path are view_paths.json's, read by lbd.plot's
// resolve_spec too, so a script and the page agree. What is left out is worked out from the
// current choices against the saved view each time, never stored as removals in the changes, so a
// choice set back gives the saved view again (F-1404).

const CLASSES = VIEW_PATHS as { kind_free: string[]; plot_own: string[]; one_complex_mode: string[] };
const listed = (path: string, entries: string[]) => entries.some((e) => path === e || under(e, path));

/** "plot_own", "kind_free" or "kind_own" (a plot type's own data choice) for a view's path. */
export function pathClass(path: string): "plot_own" | "kind_free" | "kind_own" {
  if (listed(path, CLASSES.plot_own)) return "plot_own";
  const group = path.split(".")[0];
  if (listed(path, CLASSES.kind_free) || (group === "axes" && path.includes(".") && CLASSES.kind_free.includes("axes.*"))) return "kind_free";
  return "kind_own";
}

/** Whether a path was made for one way of showing complex numbers (dB, phase …). */
export function madeForOneComplexMode(path: string): boolean {
  return listed(path, CLASSES.one_complex_mode);
}

/** The choices of what is plotted; a change of one may change other settings with it (F-1404). */
const CHOICE_KEYS = ["kind", "values", "x", "y", "series", "complex"];
/** A setting the same as missing (its default). */
const DEFAULTS: Record<string, unknown> = { kind: "auto", "axes.xscale": "linear", "axes.yscale": "linear", "right_axes.yscale": "linear" };

export interface LeftOut {
  /** Another plot type or horizontal axis than the saved view's. */
  otherPlot: boolean;
  /** The saved settings not used: made for another plot. */
  paths: string[];
  /** The saved settings not used: made for another complex mode. */
  complexPaths: string[];
  /** The saved complex mode, when `complexPaths` are for it. */
  complexWas: string | null;
}

/** What of the saved view is left out under these changes. `savedX`: the horizontal axis the saved
 *  view draws when it names none (automatic). */
export function leftOut(saved: View, changes: View, savedX?: string | null): LeftOut {
  const sf = flatten(saved);
  const cf = flatten(changes);
  const savedKind = saved.kind && saved.kind !== "auto" ? saved.kind : undefined;
  const kind = changes.kind;
  const otherKind = savedKind !== undefined && kind !== undefined && kind !== null && kind !== savedKind;
  const sx = (saved.x as string | undefined) ?? savedX ?? undefined;
  const otherX = !otherKind && sx !== undefined && changes.x !== undefined && changes.x !== null && changes.x !== sx;
  const given = (p: string) => p in cf || Object.keys(cf).some((k) => under(p, k) || under(k, p));
  const paths = Object.keys(sf).filter((p) => !given(p) && (otherKind ? pathClass(p) !== "kind_free" : otherX ? pathClass(p) === "plot_own" : false));
  // a complex mode of one plot type only (the I/Q plane of scatter plots) doesn't go to another type
  if (otherKind && (saved.complex === "iq" || saved.complex === "re_im") && !("complex" in cf)) paths.push("complex");
  const was = (saved.complex as string | undefined) ?? "abs";
  const now = "complex" in cf ? ((cf.complex as string | null) ?? "abs") : was;
  const complexPaths = now === was ? [] : Object.keys(sf).filter((p) => !paths.includes(p) && !given(p) && madeForOneComplexMode(p));
  return { otherPlot: otherKind || otherX, paths, complexPaths, complexWas: complexPaths.length ? was : null };
}

/** A view without these paths (a group left empty goes too). */
export function without<T = View>(view: object, paths: string[]): T {
  const flat = flatten(view);
  for (const p of paths) setFlat(flat, p, null);
  return unflatten<T>(flat);
}

/** The saved view with the changes over it, without what is left out. */
export function shownSpec<T = View>(saved: View, changes: View, out: LeftOut): T {
  return viewWith<T>(without(saved, [...out.paths, ...out.complexPaths]), changes);
}

/** The left-out paths in the page's words, for the notes and Save view's question. */
export function pathNames(paths: string[]): string[] {
  const names: string[] = [];
  for (const p of paths) {
    const name = PATH_NAMES.find(([prefix]) => p === prefix || under(prefix, p))?.[1] ?? p;
    if (!names.includes(name)) names.push(name);
  }
  return names;
}

const PATH_NAMES: [string, string][] = [
  ["axes.title", "title"],
  ["axes.xlabel", "horizontal label"],
  ["axes.ylabel", "vertical label"],
  ["axes.xlim", "horizontal limits"],
  ["axes.ylim", "vertical limits"],
  ["axes.xticks", "horizontal ticks"],
  ["axes.xticklabels", "horizontal ticks"],
  ["axes.yticks", "vertical ticks"],
  ["axes.yticklabels", "vertical ticks"],
  ["axes.aspect", "equal axes"],
  ["axes.adjustable", "equal axes"],
  ["right_axes.ylabel", "right label"],
  ["right_axes.ylim", "right limits"],
  ["right_axes.yticks", "right ticks"],
  ["right_axes.yticklabels", "right ticks"],
  ["right_axes", "right axis settings"],
  ["mappable.clim", "colour limits"],
  ["mappable.norm", "colour scale"],
  ["kwargs.colorbar.ticks", "colour ticks"],
  ["kwargs.colorbar.label", "colour bar label"],
  ["kwargs.colorbar", "colour bar settings"],
  ["kwargs.view_init", "3D angle"],
  ["kwargs.set_box_aspect", "3D zoom"],
  ["lines", "curve looks"],
  ["calls", "annotations"],
  ["select", "curves shown"],
  ["x", "horizontal axis"],
  ["y", "vertical axis"],
  ["series", "series axis"],
  ["series_of", "series axes of the values"],
  ["color", "colour by"],
  ["index", "slider positions"],
  ["all", "axes shown whole"],
  ["right", "right-hand axis choice"],
  ["complex", "complex mode"],
];

/** The changes without what changes nothing: a setting set to its saved value (values as a set,
 *  a default as missing), a removal of a setting the saved view doesn't have. */
export function tidy(saved: View, changes: View): View {
  return unflatten(tidyFlat(flatten(saved), flatten(changes)));
}

function tidyFlat(sf: Flat, cf: Flat): Flat {
  const out: Flat = {};
  for (const [k, v] of Object.entries(cf)) {
    const s = sf[k];
    if (v === undefined) continue;
    if (v === null) {
      if ((s === undefined && !Object.keys(sf).some((p) => under(k, p))) || (k in DEFAULTS && s === DEFAULTS[k])) continue;
    } else if (same(v, s)) continue;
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
 * A change of the plot settings (`patch`: a view's parts, undefined or null removes a setting) over
 * the changes `c`. `live`: the page's own rules for what goes with it (a curve's look with its
 * curve, limits of a part the plot no longer has), given the changes before and after.
 *
 * A change of a choice (plot type, values, axes, series, complex mode) may change other settings
 * with it: those are remembered (`auto`), and when the choices are back to the saved ones they go,
 * so the saved view is shown again (F-1404). Another plot type drops this page's own settings of
 * the old type (axes, series, colours …); the saved ones are left out while the type differs
 * (leftOut), so they come back with the saved type.
 */
export function withPatch(saved: View, c: Changes, patch: View, live: (before: View, spec: View) => View): Changes {
  const sf = flatten(saved);
  const pf = flatten(patch);
  const choice = CHOICE_KEYS.some((k) => pf[k] !== undefined && pf[k] !== null);
  const kindChange = choice && "kind" in pf;
  const auto = new Set(c.auto ?? []);
  const merged = flatten(c.spec);
  for (const [k, v] of Object.entries(pf)) {
    if (v === undefined || v === null) {
      if (kindChange && pathClass(k) !== "kind_free") {
        for (const p of Object.keys(merged)) if (p === k || under(k, p)) {
          delete merged[p];                               // the old type's: the saved one is left out
          auto.delete(p);
        }
        continue;
      }
      // a whole group removed: each of its saved and changed settings
      const inside = [...new Set([...Object.keys(sf), ...Object.keys(merged)])].filter((p) => under(k, p));
      for (const p of inside.length ? inside : [k]) {
        merged[p] = null;
        if (choice) auto.add(p);
        else auto.delete(p);                              // cleared by hand
      }
    } else {
      for (const p of Object.keys(merged)) if (under(k, p)) delete merged[p];
      merged[k] = v;
      auto.delete(k);
    }
  }
  const after = flatten(live(c.spec, unflatten(merged)));
  for (const k of new Set([...Object.keys(after), ...Object.keys(merged)])) if (!same(after[k], merged[k])) auto.add(k);
  let spec = tidyFlat(sf, after);
  if (choice && !CHOICE_KEYS.some((k) => k in spec && !auto.has(k))) {
    for (const k of auto) delete spec[k];                 // the choices are the saved ones again
    auto.clear();
    spec = tidyFlat(sf, spec);
  }
  for (const k of [...auto]) if (!(k in spec)) auto.delete(k);
  const next: Changes = { ...c, spec: unflatten(spec) };
  if (auto.size) next.auto = [...auto];
  else delete next.auto;
  return next;
}

/**
 * The changes made while Save view was writing, over the view it saved (F-1400): `sent` are the
 * changes that were saved (over `oldSaved`), `now` the changes when the save answered; the result
 * holds what changed since the click, over `newSaved` (the file's new saved view).
 */
export function rebase(oldSaved: View, sent: View, now: View, newSaved: View): View {
  const old = flatten(oldSaved);
  const s = flatten(sent);
  const n = flatten(now);
  const out: Flat = {};
  for (const k of new Set([...Object.keys(s), ...Object.keys(n)])) {
    if (same(s[k], n[k])) continue;                       // saved as it is now
    out[k] = k in n ? n[k] : old[k] ?? null;              // changed, or taken back (Undo) since
  }
  return unflatten(tidyFlat(flatten(newSaved), out));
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
