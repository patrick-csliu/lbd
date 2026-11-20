// The value layers of the style form (StyleForm.tsx, plan 20.21a, 20a §7.3, §11.10), kept apart
// so they can be tested with plain Node (tests/styleLayers.test.mjs).
//
// A figure's style is built from layers, each over the one before: LBD's built-in defaults, the
// preset (or the style saved in the file), the file's own changes, and the changes being made now.
// The form shows each setting's value and where it comes from; a setting left empty takes the
// layers below ("from preset"), while `null` written in the changes means "automatic" (for
// settings that have an automatic value, such as a title's size: the font size).

export type Json = string | number | boolean | null | Json[] | { [k: string]: Json };
export type JsonObject = { [k: string]: Json };

/** One layer: what it is called in the form ("preset", "file" …) and its (partial) settings. */
export interface Layer {
  name: string;
  value: JsonObject;
}

/** The value at a path, or undefined when a part of the path isn't there. */
export function getAt(obj: Json | undefined, path: string[]): Json | undefined {
  let v: Json | undefined = obj;
  for (const k of path) {
    if (v === null || typeof v !== "object" || Array.isArray(v) || !(k in v)) return undefined;
    v = (v as JsonObject)[k];
  }
  return v;
}

/** A copy of `obj` with the value at `path` set, or removed when `value` is undefined (objects
 * left empty by the removal go too). */
export function setAt(obj: JsonObject, path: string[], value: Json | undefined): JsonObject {
  if (!path.length) return (value as JsonObject) ?? {};
  const [k, ...rest] = path;
  const out: JsonObject = { ...obj };
  if (!rest.length) {
    if (value === undefined) delete out[k];
    else out[k] = value;
    return out;
  }
  const inner = out[k] !== null && typeof out[k] === "object" && !Array.isArray(out[k]) ? (out[k] as JsonObject) : {};
  const next = setAt(inner, rest, value);
  if (Object.keys(next).length) out[k] = next;
  else delete out[k];
  return out;
}

/** Where a setting's value comes from: the changes (`changed`), else the highest layer that has
 * it; `inherited` is what it would be without the changes. `fallback`: a second path to look at
 * in every layer when a layer lacks `path` (an x-axis setting falls back on the shared axis'). */
export interface Source {
  value: Json | undefined;
  from: string;               // "changed", a layer's name, or "" (nowhere)
  inherited: Json | undefined;
  inheritedFrom: string;
}

export function sourceOf(layers: Layer[], changes: JsonObject, path: string[], fallback?: string[]): Source {
  let inherited: Json | undefined;
  let inheritedFrom = "";
  // the shared setting first (lowest), then the specific one, layer by layer from the bottom
  for (const layer of layers) {
    const shared = fallback ? getAt(layer.value, fallback) : undefined;
    if (shared !== undefined) {
      inherited = shared;
      inheritedFrom = layer.name;
    }
  }
  for (const layer of layers) {
    const own = getAt(layer.value, path);
    if (own !== undefined) {
      inherited = own;
      inheritedFrom = layer.name;
    }
  }
  const mine = getAt(changes, path);
  if (mine !== undefined) return { value: mine, from: "changed", inherited, inheritedFrom };
  return { value: inherited, from: inheritedFrom, inherited, inheritedFrom };
}

/** How many settings the changes set (leaves; a list counts as one; maps' entries one each). */
export function countSet(v: Json | undefined): number {
  if (v === null || typeof v !== "object" || Array.isArray(v)) return v === undefined ? 0 : 1;
  return Object.values(v).reduce<number>((n, x) => n + countSet(x), 0);
}

/** Whether a setting matches the search: every word in its path, title or description. */
export function matches(query: string, path: string[], title: string, description = ""): boolean {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return true;
  const text = `${path.join(".")} ${path.join(" ")} ${title} ${description}`.toLowerCase().replace(/_/g, " ");
  return words.every((w) => text.includes(w.replace(/_/g, " ")));
}

const NAMES: Record<string, string> = { dpi: "DPI", xaxis: "X axis", yaxis: "Y axis", facecolor: "Background", rcparams: "Other matplotlib settings (rcparams)", bars3d: "3D bars", cmap: "Colour map", anchor: "Position" };

/** A setting's name for people, from its key ("size_pt" → "Size (pt)"); the schema's titles are
 * pydantic's own spelling of the key ("Width Mm"), so they aren't used. */
export function titleOf(key: string): string {
  if (NAMES[key]) return NAMES[key];
  const units: Record<string, string> = { pt: "pt", mm: "mm", pct: "%" };
  const m = key.match(/^(.*)_(pt|mm|pct)$/);
  const base = m ? m[1] : key;
  const words = base.replace(/_/g, " ").trim();
  const text = words.charAt(0).toUpperCase() + words.slice(1);
  return m ? `${text} (${units[m[2]]})` : text;
}

// Named colours of matplotlib's tab palette and the CN cycle references, for the colour swatches.
const TAB: Record<string, string> = {
  "tab:blue": "#1f77b4", "tab:orange": "#ff7f0e", "tab:green": "#2ca02c", "tab:red": "#d62728", "tab:purple": "#9467bd",
  "tab:brown": "#8c564b", "tab:pink": "#e377c2", "tab:gray": "#7f7f7f", "tab:grey": "#7f7f7f", "tab:olive": "#bcbd22",
  "tab:cyan": "#17becf",
};

/** A CSS colour for a matplotlib colour text (`C1` from `cycle`, `tab:blue`, `#rrggbbaa`, names,
 * grey levels like "0.5"), or null when it can't be shown. */
export function swatch(text: string, cycle: string[] = []): string | null {
  const t = text.trim();
  const c = t.match(/^C(\d+)$/);
  if (c) return cycle.length ? swatch(cycle[Number(c[1]) % cycle.length]) : null;
  if (TAB[t]) return TAB[t];
  if (/^#([0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$/.test(t)) return t;
  if (/^(0(\.\d+)?|1(\.0+)?)$/.test(t)) {
    const g = Math.round(Number(t) * 255);
    return `rgb(${g} ${g} ${g})`;
  }
  if (/^[a-zA-Z]+$/.test(t)) return t.toLowerCase();     // CSS knows matplotlib's named colours
  return null;
}
