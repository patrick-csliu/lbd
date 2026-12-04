// The style forms' fields over a style of version 4 (plan 28a §6, rule 3), kept apart from the
// form so they can be tested with plain Node (tests/styleFields.test.mjs).
//
// What is stored is always matplotlib's (`rcparams`, `kwargs`) or LBD's own (`lbd`); a form may
// show it in LBD's words and units. Each field here reads one or more stored paths and writes them
// back; the display translates only for display:
// - Width and Height in mm ↔ `rcparams["figure.figsize"]` in inches (each writes the whole pair);
// - Font ↔ the first entry of `font.family` (writes the whole list, the other entries as they are);
// - Ticks ↔ `xtick.direction` and `ytick.direction` together ("mixed" when they differ);
// - Where (the legend) ↔ `legend.loc` inside the plot, `kwargs.legend.loc` beside it;
// - Point size ↔ `kwargs.scatter.s` (an area in pt²) as a diameter in pt;
// - Colours ↔ `axes.prop_cycle` as stored (a text): the server reads it into a table of entries and
//   writes a table back (CycleTable.tsx, plan 29 item 5); the browser never reads the text.
// A stored value a field can't show (e.g. `legend.loc: "(0.5, 0.5)"`) is shown as "set in JSON:
// <value>" and left as it is until the field is changed.

import type { CallEntry, KindSetsItself, RcParamEntry, StyleCatalogue } from "./api";
// ".ts": these modules are also run by plain Node (the unit tests), which needs the extension
import { getAt, setAt } from "./styleLayers.ts";
import type { Json, JsonObject, Layer } from "./styleLayers.ts";

/** 1 mm in inches, as LBD's Python computes it (`MM = 1 / 25.4`): the same float for the same mm. */
export const MM = 1 / 25.4;

/** matplotlib's own defaults as the lowest layer of a form: what a setting no style sets draws with. */
export function matplotlibLayer(catalogue: StyleCatalogue): Layer {
  const rcparams: JsonObject = {};
  for (const item of catalogue.rcparams) if (item.class === "allowed") rcparams[item.key] = item.default as Json;
  return { name: "matplotlib", value: { rcparams } };
}

/** Where a field's value comes from, for several stored paths: the changes if any path is set in
 * them, else the highest layer that sets one. */
export interface Found {
  /** The values at the paths, as drawn (the changes over the layers). */
  values: (Json | undefined)[];
  /** The values without the changes (what an emptied field takes). */
  below: (Json | undefined)[];
  /** "changed", a layer's name, or "" (nowhere). */
  from: string;
  /** The highest layer below the changes that sets a path. */
  belowFrom: string;
}

export function found(layers: Layer[], changes: JsonObject, paths: string[][]): Found {
  const below: (Json | undefined)[] = paths.map(() => undefined);
  let belowFrom = "";
  for (const layer of layers) {
    paths.forEach((p, i) => {
      const v = getAt(layer.value, p);
      if (v !== undefined) {
        below[i] = v;
        belowFrom = layer.name;
      }
    });
  }
  const mine = paths.map((p) => getAt(changes, p));
  const changed = mine.some((v) => v !== undefined);
  return { values: mine.map((v, i) => (v !== undefined ? v : below[i])), below, from: changed ? "changed" : belowFrom, belowFrom };
}

/** A JSON value in a sentence ("set in JSON: …"). */
export function jsonText(v: Json | undefined): string {
  return v === undefined ? "" : JSON.stringify(v);
}

// ---- the common settings -------------------------------------------------------------------

/** What a common field shows: a value it can show (a number, text or yes/no), or `json` for a
 * stored value it can't (shown as "set in JSON: <value>"). */
export type Shown = { value: number | string | boolean | string[] | null } | { json: Json };

/** One write of a field: a stored path and its value (undefined: removed from the changes). */
export interface Write {
  path: string[];
  value: Json | undefined;
}

export type CommonInput = "number" | "choice" | "text" | "bool" | "cycle";

/** A common setting in LBD's words (plan 28a §6), over one or more stored paths. */
export interface CommonField {
  id: string;
  label: string;
  /** What it stores, in matplotlib's words: the help under the field. */
  help: string;
  paths: string[][];
  input: CommonInput;
  /** Bounds in the shown unit. */
  bounds?: [number, number];
  /** The list a choice offers: from the server's lists, or written here. */
  list?: "cmaps" | "markers" | "legend" | "ticks" | "fontsizes" | "show";
  /** Shown only for these plot types (missing: all). */
  kinds?: string[];
  /** Fields of one row with this title (the legend). */
  row?: string;
  show: (values: (Json | undefined)[]) => Shown;
  /** The writes for a value typed or chosen (`value` in the shown unit); `values` as drawn now.
   * A string return is a problem: nothing is written, the field says it. */
  write: (value: number | string | boolean | string[], values: (Json | undefined)[], below: (Json | undefined)[]) => Write[] | string;
}

const isNumber = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
const isPair = (v: unknown): v is [number, number] => Array.isArray(v) && v.length === 2 && v.every(isNumber);

/** Inches to mm for display: 85 mm, not 84.99999999999999 (rounded to 9 decimals, as `size_mm`). */
export function mmOf(inches: number): number {
  return Math.round(inches * 25.4 * 1e9) / 1e9;
}

/** The legend's places: inside the plot (the rcParam `legend.loc`), and beside it (matplotlib's
 * figure legend, `kwargs.legend.loc`: the only values it takes, D4). */
export const LEGEND_INSIDE = ["best", "upper right", "upper left", "lower left", "lower right", "right", "center left", "center right", "lower center", "upper center", "center"];
export const LEGEND_OUTSIDE: Record<string, string> = { "outside right": "outside right upper", "outside top": "outside upper center" };
export const FONT_SIZE_NAMES = ["xx-small", "x-small", "small", "medium", "large", "x-large", "xx-large", "smaller", "larger"];

/** A font size as matplotlib takes it: a number of pt or a name ("medium"); the text typed. */
function fontSize(t: string): number | string {
  const n = Number(t.trim());
  return t.trim() !== "" && Number.isFinite(n) ? n : t.trim();
}

const rc = (key: string) => ["rcparams", key];

/** What a form field writes, named as stored and linked to its row in LBD's Help (plan 32,
 * item 2): a matplotlib user knows it at once, anyone else can read about it there. The anchors
 * are made by `scripts/mkdocs_hooks.py` (`rcparams_table`, `calls_table`, `style_table`) by the
 * same rule; `tests/scripts/test_style_targets.py` checks that every Common field's has its row. */
export interface Target {
  /** "matplotlib", "LBD's call" or "LBD": how the line names where it is stored */
  kind: "matplotlib" | "LBD's call" | "LBD" | "plugin";
  /** as stored: `axes.prop_cycle`, `kwargs.scatter.s`, `lbd.legend.show` */
  name: string;
  /** the Help page and the row's anchor */
  page: string;
  anchor: string;
}

export function targetOf(path: string[]): Target {
  const [where, a, b] = path;
  if (where === "rcparams") return { kind: "matplotlib", name: a, page: "styles/rcparams.html", anchor: `rc-${a}` };
  // a plugin's drawing addition (`drawings`) or plot options (`lbd.<kind>.plugins.<name>`, plan 30):
  // named as the view stores it; Help has the plugins' page, not a row per plugin
  if (where === "drawings" || (where === "lbd" && b === "plugins")) return { kind: "plugin", name: where === "drawings" ? a : path[3], page: "viewer/plugins.html", anchor: "plot-types-and-drawing-from-plugins" };
  if (where === "kwargs") return { kind: "LBD's call", name: ["kwargs", a, b].filter(Boolean).join("."), page: "styles/settings.html", anchor: `kw-${a}` };
  return { kind: "LBD", name: path.join("."), page: "styles/settings.html", anchor: `lbd-${a}-${b}` };
}

/** A field's targets by kind, in the order the field lists them, each name once. */
export function targetsOf(paths: string[][]): [Target["kind"], Target[]][] {
  const out = new Map<Target["kind"], Target[]>();
  for (const t of paths.map(targetOf)) {
    const list = out.get(t.kind) ?? [];
    if (!list.some((x) => x.name === t.name)) list.push(t);
    out.set(t.kind, list);
  }
  return Array.from(out);
}

function plain(v: Json | undefined, ok: (x: Json) => boolean): Shown {
  if (v === undefined) return { value: null };
  return ok(v) ? { value: v as number | string | boolean } : { json: v };
}

function sizeField(id: string, label: string, i: 0 | 1, other: string): CommonField {
  return {
    id,
    label,
    help: `Width and height are one setting, in inches: changing this writes both numbers, the ${other} as shown.`,
    paths: [rc("figure.figsize")],
    input: "number",
    bounds: [10, 1000],
    show: ([v]) => (v === undefined ? { value: null } : isPair(v) ? { value: mmOf(v[i]) } : { json: v }),
    write: (mm, [v]) => {
      if (!isPair(v)) return "figure.figsize is set in JSON to something else than two numbers: change it there";
      const next: [number, number] = [v[0], v[1]];
      next[i] = (mm as number) * MM;
      return [{ path: rc("figure.figsize"), value: next }];
    },
  };
}

function rcField(id: string, label: string, key: string, input: CommonInput, extra: Partial<CommonField> = {}): CommonField {
  const ok = input === "number" ? isNumber : input === "bool" ? (x: Json) => typeof x === "boolean" : (x: Json) => typeof x === "string";
  return {
    id,
    label,
    help: "",
    paths: [rc(key)],
    input,
    show: ([v]) => plain(v, ok),
    write: (value) => [{ path: rc(key), value: value as Json }],
    ...extra,
  };
}

/** The settings most figures change, in LBD's words: the Styles page's "Common" group and "All
 * style settings…" (and the Figure page's Style section, lane D). */
export const COMMON: CommonField[] = [
  sizeField("width", "Width (mm)", 0, "height"),
  sizeField("height", "Height (mm)", 1, "width"),
  {
    id: "font",
    label: "Font",
    help: "A list of fonts tried in turn: this is its first one. Writes the whole list, the others as they are.",
    paths: [rc("font.family")],
    input: "text",
    show: ([v]) => (v === undefined ? { value: null } : typeof v === "string" ? { value: v } : Array.isArray(v) && v.length && v.every((x) => typeof x === "string") ? { value: v[0] as string } : { json: v }),
    write: (name, [v]) => {
      const rest = Array.isArray(v) ? (v.slice(1) as Json[]) : [];
      return [{ path: rc("font.family"), value: [String(name).trim(), ...rest] }];
    },
  },
  rcField("font-size", "Font size (pt)", "font.size", "number", { bounds: [3, 60] }),
  rcField("title-size", "Title size", "axes.titlesize", "text", { list: "fontsizes", help: "pt, or a size from the font size (medium, large …)", show: ([v]) => plain(v, (x) => typeof x === "string" || isNumber(x)), write: (t) => [{ path: rc("axes.titlesize"), value: fontSize(String(t)) }] }),
  rcField("label-size", "Axis label size", "axes.labelsize", "text", { list: "fontsizes", help: "Both axes: pt, or a size from the font size (medium, large …)", show: ([v]) => plain(v, (x) => typeof x === "string" || isNumber(x)), write: (t) => [{ path: rc("axes.labelsize"), value: fontSize(String(t)) }] }),
  rcField("line-width", "Line width (pt)", "lines.linewidth", "number", { bounds: [0, 50], kinds: ["curve"] }),
  rcField("markers", "Markers", "lines.marker", "choice", { list: "markers", kinds: ["curve"], help: "A marker on every point of a curve (None: no markers)" }),
  rcField("marker-size", "Marker size (pt)", "lines.markersize", "number", { bounds: [0, 100], kinds: ["curve"] }),
  {
    id: "point-size",
    label: "Point size (pt)",
    help: "The points' diameter. Stored as matplotlib's scatter argument s, an area in pt² (the diameter squared).",
    paths: [["kwargs", "scatter", "s"]],
    input: "number",
    bounds: [0, 100],
    kinds: ["scatter"],
    show: ([v]) => (v === undefined ? { value: null } : isNumber(v) && v >= 0 ? { value: Math.round(Math.sqrt(v) * 1e9) / 1e9 } : { json: v }),
    write: (d) => [{ path: ["kwargs", "scatter", "s"], value: Math.round((d as number) * (d as number) * 1e9) / 1e9 }],
  },
  rcField("frame-width", "Frame width (pt)", "axes.linewidth", "number", { bounds: [0, 50] }),
  {
    id: "ticks",
    label: "Ticks",
    help: "Both axes: writes both settings.",
    paths: [rc("xtick.direction"), rc("ytick.direction")],
    input: "choice",
    list: "ticks",
    show: ([x, y]) => {
      if (x === undefined && y === undefined) return { value: null };
      if (typeof x !== "string" || typeof y !== "string") return { json: [x ?? null, y ?? null] };
      return { value: x === y ? x : "mixed" };
    },
    write: (d) => (d === "mixed" ? "Choose in, out or inout" : [{ path: rc("xtick.direction"), value: d as string }, { path: rc("ytick.direction"), value: d as string }]),
  },
  rcField("grid", "Grid", "axes.grid", "bool"),
  rcField("cmap", "Colour map", "image.cmap", "choice", { list: "cmaps", kinds: ["heatmap", "matrix", "scatter", "bars3d"] }),
  {
    id: "colours",
    label: "Property cycle",
    help: "What curves, points and bars take in turn, one row each: colour, line style, marker … With more curves than entries, the colour map gives their colours. Written as cycler('color', [...]) + cycler('linestyle', [...]) + …",
    paths: [rc("axes.prop_cycle")],
    input: "cycle",
    show: ([v]) => (v === undefined ? { value: null } : typeof v === "string" ? { value: v } : { json: v }),
    write: (text) => [{ path: rc("axes.prop_cycle"), value: String(text) }],
  },
  rcField("dpi", "DPI (PNG/JPG)", "savefig.dpi", "number", { bounds: [50, 2400], help: "The resolution of exported pictures" }),
  {
    id: "legend-show",
    label: "Show",
    help: "LBD's own choice: automatic shows a legend for 2 to Max entries curves.",
    paths: [["lbd", "legend", "show"]],
    input: "choice",
    list: "show",
    row: "Legend",
    show: ([v]) => plain(v, (x) => x === "automatic" || x === "on" || x === "off"),
    write: (v) => [{ path: ["lbd", "legend", "show"], value: v as string }],
  },
  {
    id: "legend-where",
    label: "Where",
    help: "Inside the plot: legend.loc (kwargs.legend.loc is then null when a layer below puts the legend beside the plot). Beside it (outside right, outside top): matplotlib's figure legend, kwargs.legend.loc.",
    paths: [rc("legend.loc"), ["kwargs", "legend", "loc"]],
    input: "choice",
    list: "legend",
    row: "Legend",
    show: ([inside, outside]) => {
      if (outside !== undefined && outside !== null) {
        const name = Object.keys(LEGEND_OUTSIDE).find((k) => LEGEND_OUTSIDE[k] === outside);
        return name ? { value: name } : { json: outside };
      }
      if (inside === undefined) return { value: null };
      return typeof inside === "string" && LEGEND_INSIDE.includes(inside) ? { value: inside } : { json: inside };
    },
    write: (place, _values, below) => {
      const p = String(place);
      // beside the plot: this layer gives no inside place of its own, so one style never gives
      // both (refused, plan 28a recheck R-5); the layers below keep theirs
      if (LEGEND_OUTSIDE[p]) return [
        { path: ["kwargs", "legend", "loc"], value: LEGEND_OUTSIDE[p] },
        { path: rc("legend.loc"), value: undefined },
      ];
      // over a layer that puts it beside the plot, null says "no figure legend" (back inside)
      const besideBelow = below[1] !== undefined && below[1] !== null;
      return [
        { path: rc("legend.loc"), value: p },
        { path: ["kwargs", "legend", "loc"], value: besideBelow ? null : undefined },
      ];
    },
  },
  rcField("legend-frame", "Frame", "legend.frameon", "bool", { row: "Legend", help: "A box around the legend" }),
  rcField("legend-size", "Text size", "legend.fontsize", "text", { row: "Legend", list: "fontsizes", help: "pt, or a size from the font size (medium, small …)", show: ([v]) => plain(v, (x) => typeof x === "string" || isNumber(x)), write: (t) => [{ path: rc("legend.fontsize"), value: fontSize(String(t)) }] }),
];

/** The changes with a field's writes applied. */
export function applyWrites(changes: JsonObject, writes: Write[]): JsonObject {
  return writes.reduce((c, w) => setAt(c, w.path, w.value), changes);
}

/** The changes without a field's paths (the value below again). */
export function resetField(changes: JsonObject, field: CommonField): JsonObject {
  return field.paths.reduce((c, p) => setAt(c, p, undefined), changes);
}

/** The choices of a common field's list (the server's lists for colour maps and markers). */
export function choicesOf(field: CommonField, lists: { cmaps: string[]; markers: string[] } | null): string[] {
  switch (field.list) {
    case "legend":
      return [...LEGEND_INSIDE, ...Object.keys(LEGEND_OUTSIDE)];
    case "ticks":
      return ["in", "out", "inout"];
    case "show":
      return ["automatic", "on", "off"];
    case "fontsizes":
      return FONT_SIZE_NAMES;
    case "cmaps":
      return lists?.cmaps ?? [];
    case "markers":
      return lists?.markers ?? [];
  }
  return [];
}

// ---- every rcParam ---------------------------------------------------------------------------

/** How a field shows an rcParam's value: the text in its box, or null when the value is not one
 * the field's kind can show (shown as "set in JSON: <value>"). */
export function rcText(item: Pick<RcParamEntry, "kind" | "choices">, v: Json | undefined): string | null {
  if (v === undefined) return "";
  const k = item.kind;
  if (k === "bool") return typeof v === "boolean" ? String(v) : null;
  if (k === "choice") return (item.choices ?? []).some((c) => JSON.stringify(c) === JSON.stringify(v)) ? String(v) : null;
  if (k === "number" || k === "integer" || k === "number_or_none" || k === "integer_or_none") return isNumber(v) ? String(v) : null;
  if (k === "text_list" || k === "number_list" || k === "integer_list") {
    if (!Array.isArray(v)) return typeof v === "string" ? v : null;
    return v.every((x) => typeof x === "string" || isNumber(x)) && !v.some((x) => typeof x === "string" && x.includes(",")) ? v.join(", ") : null;
  }
  if (k === "fontsize" || k === "fontweight") return typeof v === "string" || isNumber(v) ? String(v) : null;
  return typeof v === "string" ? v : isNumber(v) || typeof v === "boolean" ? JSON.stringify(v) : null;
}

/** The value typed into an rcParam's field, as stored (matplotlib's value): numbers for number
 * kinds, lists split at commas, a font size or weight as a number when it is one; other texts as
 * typed, or a JSON number, true/false or list when the text is one (e.g. a minor tick count). A
 * string return of `problem` says why the text can't be the setting. */
export function rcValue(item: Pick<RcParamEntry, "kind" | "bounds">, text: string): { value: Json } | { problem: string } {
  const t = text.trim();
  const k = item.kind;
  const inBounds = (n: number) => !item.bounds || (n >= item.bounds[0] && n <= item.bounds[1]);
  const range = item.bounds ? ` from ${item.bounds[0]} to ${item.bounds[1]}` : "";
  if (k === "number" || k === "integer" || k === "number_or_none" || k === "integer_or_none") {
    const n = Number(t);
    if (t === "" || !Number.isFinite(n)) return { problem: "Not a number" };
    if (k.startsWith("integer") && !Number.isInteger(n)) return { problem: "A whole number" };
    return inBounds(n) ? { value: n } : { problem: `Outside the range:${range}` };
  }
  if (k === "text_list" || k === "number_list" || k === "integer_list") {
    const parts = t.split(",").map((x) => x.trim()).filter((x) => x !== "");
    if (k === "text_list") return { value: parts };
    const nums = parts.map(Number);
    if (!parts.length || nums.some((n) => !Number.isFinite(n))) return { problem: "Numbers, separated by commas" };
    if (k === "integer_list" && nums.some((n) => !Number.isInteger(n))) return { problem: "Whole numbers, separated by commas" };
    return { value: nums };
  }
  if (k === "fontsize" || k === "fontweight") {
    const n = Number(t);
    if (t !== "" && Number.isFinite(n)) return inBounds(n) ? { value: n } : { problem: `Outside the range:${range}` };
    return { value: t };
  }
  if (k === "text" || k === "linestyle") {
    try {
      const v = JSON.parse(t) as Json;
      if (isNumber(v)) return inBounds(v) ? { value: v } : { problem: `Outside the range:${range}` };
      if (typeof v === "boolean" || Array.isArray(v)) return { value: v };
    } catch {
      // a text, as typed
    }
  }
  return { value: t };
}

/** "not allowed" / "set by LBD" for an rcParam a style can't set, or "" for one it can. */
export function rcRefusal(item: Pick<RcParamEntry, "class">): string {
  return item.class === "set_by_lbd" ? "set by LBD" : item.class === "allowed" ? "" : "not allowed";
}

/** What the plot types set themselves (the catalogue's `kinds`, lbd.plot's Kind.set_by_lbd and
 *  style_set_by_lbd), in words: "set by LBD for Matrix: <why>", for each type that sets `path` (a
 *  view path "axes.xlim", or a style path ["rcparams", "axes.grid"]). An entry for a group covers
 *  its paths. `kind`: only that plot type (the Figure page's, in view); null: every type (the
 *  Styles page: a style is for every plot type). */
export function setByLbd(kinds: KindSetsItself[] | undefined, part: "view" | "style", path: string | string[], kind: string | null): string[] {
  const p = Array.isArray(path) ? path.join(".") : path;
  const out: string[] = [];
  for (const k of kinds ?? []) {
    if (kind !== null && k.name !== kind) continue;
    const table = part === "view" ? k.set_by_lbd : k.style_set_by_lbd;
    const entry = Object.keys(table).find((e) => p === e || p.startsWith(`${e}.`));
    if (entry !== undefined) out.push(`set by LBD for ${k.title}: ${table[entry]}`);
  }
  return out;
}

/** Whether an rcParam matches the search: every word in its key, LBD's words for it or its help. */
export function rcMatches(query: string, item: Pick<RcParamEntry, "key" | "help" | "common">): boolean {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return true;
  const text = `${item.key} ${item.key.replace(/\./g, " ")} ${item.common ?? ""} ${item.help}`.toLowerCase();
  return words.every((w) => text.includes(w));
}

/** The rcParams by group, in the catalogue's order (sorted by key). */
export function rcGroups(items: RcParamEntry[]): { group: string; items: RcParamEntry[] }[] {
  const out = new Map<string, RcParamEntry[]>();
  for (const it of items) {
    if (!out.has(it.group)) out.set(it.group, []);
    out.get(it.group)!.push(it);
  }
  return Array.from(out, ([group, list]) => ({ group, items: list }));
}

// ---- the calls' arguments (kwargs) ---------------------------------------------------------------

/** A call argument's value as its box shows it: texts as typed, anything else as JSON. */
export function argText(v: Json | undefined): string {
  if (v === undefined) return "";
  return typeof v === "string" ? v : JSON.stringify(v);
}

/** The value typed for a call argument: JSON when the text is JSON (a number, true/false, null, a
 * list or object), else the text itself (a colour, a line style). */
export function argValue(text: string): Json {
  try {
    return JSON.parse(text) as Json;
  } catch {
    return text;
  }
}

/** The arguments of a call set in any layer or in the changes, in the order first seen. */
export function argsShown(call: Pick<CallEntry, "call">, layers: Layer[], changes: JsonObject): string[] {
  const names: string[] = [];
  for (const v of [...layers.map((l) => l.value), changes]) {
    const args = getAt(v, ["kwargs", call.call]);
    if (args && typeof args === "object" && !Array.isArray(args)) for (const k of Object.keys(args)) if (!names.includes(k)) names.push(k);
  }
  return names;
}
