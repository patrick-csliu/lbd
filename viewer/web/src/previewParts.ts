// "Show every part" under the Styles page's preview (plan 32, item 5): parts a style can turn off
// still have settings for how they look (the grid's colour, the minor ticks' size …), which a
// preview without them can't show. A ticked part is drawn in the preview even where the style
// turns it off: the page sets its settings on top of the style it sends for the picture, so the
// style itself, the files and the Figure page never see them. Its colour, width, size … come
// from the style as it is.

import type { JsonObject, Places } from "./api";
import { deepMerge } from "./util";

export interface PreviewPart {
  id: string;
  label: string;
  /** the settings it overrides (shown beside it, as the form's target lines) */
  paths: string[][];
  /** one name for them when they are a family (the cell keeps to one line; every name in its tooltip) */
  short?: string;
  /** the settings that turn it on, given the style as it is */
  on: (style: JsonObject) => JsonObject;
}

const rc = (key: string) => ["rcparams", key];
const ALL_TRUE = (...keys: string[]) => () => ({ rcparams: Object.fromEntries(keys.map((k) => [k, true])) });
const NO_MARKER = new Set(["None", "none", "", " "]);

export const PREVIEW_PARTS: PreviewPart[] = [
  { id: "grid", label: "Grid", paths: [rc("axes.grid")], on: ALL_TRUE("axes.grid") },
  { id: "minor", label: "Minor ticks", short: "x/ytick.minor.visible", paths: [rc("xtick.minor.visible"), rc("ytick.minor.visible")], on: ALL_TRUE("xtick.minor.visible", "ytick.minor.visible") },
  { id: "mirror", label: "Ticks top and right", paths: [rc("xtick.top"), rc("ytick.right")], on: ALL_TRUE("xtick.top", "ytick.right") },
  {
    id: "spines",
    label: "Every frame side",
    short: "axes.spines.*",
    paths: [rc("axes.spines.top"), rc("axes.spines.right"), rc("axes.spines.bottom"), rc("axes.spines.left")],
    on: ALL_TRUE("axes.spines.top", "axes.spines.right", "axes.spines.bottom", "axes.spines.left"),
  },
  { id: "legend", label: "Legend", paths: [["lbd", "legend", "show"]], on: () => ({ lbd: { legend: { show: "on" } } }) },
  { id: "legend-frame", label: "Legend frame", paths: [rc("legend.frameon")], on: ALL_TRUE("legend.frameon") },
  {
    id: "markers",
    label: "Markers",
    paths: [rc("lines.marker")],
    // a marker on every point: the style's own when it has one, else a dot ("o")
    on: (style) => {
      const m = (style.rcparams as JsonObject | undefined)?.["lines.marker"];
      const none: JsonObject = {};
      return typeof m === "string" && !NO_MARKER.has(m) ? none : { rcparams: { "lines.marker": "o" } };
    },
  },
  { id: "colorbar", label: "Colour bar", paths: [["lbd", "colorbar", "visible"]], on: () => ({ lbd: { colorbar: { visible: true } } }) },
];

/** A plugin's drawing addition or plot options in Show every part (plan 30, 3c): ticked, the
 * preview's view gets it with its default options, where the preview's plot type offers it. Drawn
 * in the plugin's drawing worker; never the style, the files or the Figure page. */
export interface ViewPart {
  id: string;
  label: string;
  paths: string[][];
  name: string;
  where: "drawings" | "plot_options";
  /** the plot types it is offered for (null: every type) */
  kinds: string[] | null;
}

/** The drawing additions and plot options the server offers (GET /api/places): none without plugins. */
export function viewParts(places: Places | null): ViewPart[] {
  if (!places) return [];
  return [
    ...places.additions.map((a): ViewPart => ({ id: `drawing ${a.name}`, label: a.title, paths: [["drawings", a.name]], name: a.name, where: "drawings", kinds: a.kinds })),
    ...places.plot_options.map((o): ViewPart => {
      const kind = o.kinds?.[0] ?? "";
      return { id: `options ${kind} ${o.name}`, label: o.title, paths: [["lbd", kind, "plugins", o.name]], name: o.name, where: "plot_options", kinds: o.kinds };
    }),
  ];
}

/** The view parts the preview draws for plot type `kind` (null: none ticked, or the type not known yet). */
export function viewWithParts(parts: ViewPart[], ticked: ReadonlySet<string>, kind: string | null): JsonObject | null {
  if (!kind) return null;
  const on = parts.filter((p) => ticked.has(p.id) && (p.kinds === null || p.kinds.includes(kind)));
  if (!on.length) return null;
  const view: JsonObject = {};
  const drawings = on.filter((p) => p.where === "drawings").map((p) => ({ type: p.name, options: {} }));
  const options = Object.fromEntries(on.filter((p) => p.where === "plot_options").map((p) => [p.name, {}]));
  if (drawings.length) view.drawings = drawings;
  if (Object.keys(options).length) view.lbd = { [kind]: { plugins: options } };
  return view;
}

/** The style drawn in the preview: `style` with the ticked parts turned on. */
export function withParts(style: JsonObject, ticked: ReadonlySet<string>): JsonObject {
  let out = style;
  for (const p of PREVIEW_PARTS) if (ticked.has(p.id)) out = deepMerge(out, p.on(style));
  return out;
}
