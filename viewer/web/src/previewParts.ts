// "Show every part" under the Styles page's preview (plan 32, item 5): parts a style can turn off
// still have settings for how they look (the grid's colour, the minor ticks' size …), which a
// preview without them can't show. A ticked part is drawn in the preview even where the style
// turns it off: the page sets its settings on top of the style it sends for the picture, so the
// style itself, the files and the Figure page never see them. Its colour, width, size … come
// from the style as it is.

import type { JsonObject } from "./api";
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

/** The style drawn in the preview: `style` with the ticked parts turned on. */
export function withParts(style: JsonObject, ticked: ReadonlySet<string>): JsonObject {
  let out = style;
  for (const p of PREVIEW_PARTS) if (ticked.has(p.id)) out = deepMerge(out, p.on(style));
  return out;
}
