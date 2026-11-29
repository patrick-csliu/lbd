// Where the shared plot controls (DataForm, the plot types' *Controls.tsx) read and write a view's
// settings. Both pages hold a view of lbd_view 2 (plan 28a §4): a plot type's own choices in
// `lbd.<kind>`, the Figure page's log scales in `axes.xscale` …, Equal axes in `axes.aspect` with
// `axes.adjustable`. The looks that are style settings (Grid, Show points) are read and written
// through a StyleLook: the Figure page's over the file's style, Explore's over the panel's own
// looks. A patch is merged path by path (figureState.viewWith): undefined removes a setting.
// (Kept apart from plotKinds.ts, which imports the controls.)

import type { Json, JsonObject, PlotSpec } from "./api";

/** The style a picture is drawn with, a setting at a time (path: ["rcparams", "axes.grid"]). */
export interface StyleLook {
  /** As drawn: the page's own setting over the layers below it. */
  at: (path: string[]) => Json | undefined;
  /** Without the page's own: what an emptied setting takes. */
  below: (path: string[]) => Json | undefined;
  /** Set the page's own (undefined: the value below again). */
  set: (path: string[], value: Json | undefined) => void;
}

/** Set a style look to `value`: the own setting goes when the value below is that already. */
export function setLook(look: StyleLook, path: string[], value: Json): void {
  look.set(path, JSON.stringify(look.below(path)) === JSON.stringify(value) ? undefined : value);
}

/** A plot type's own choices in the spec a page shows (`lbd.<kind>`). */
export function ownChoices(spec: PlotSpec, kind: string): JsonObject {
  const own = spec.lbd?.[kind];
  return own && typeof own === "object" && !Array.isArray(own) ? own : {};
}

/** The patch that sets some of a plot type's own choices (undefined: back to the type's default). */
export function ownPatch(kind: string, patch: Record<string, Json | undefined>): PlotSpec {
  return { lbd: { [kind]: patch as JsonObject } };
}

/** The Figure page's log scale of an axis ("x", "y" or "right"): `axes.xscale` … */
export function scaleOf(spec: PlotSpec, axis: "x" | "y" | "right"): string | undefined {
  return axis === "right" ? spec.right_axes?.yscale : (spec.axes?.[`${axis}scale`] as string | undefined);
}

/** The patch that sets a log scale on the Figure page (undefined: linear, the default). */
export function scalePatch(axis: "x" | "y" | "right", log: boolean): PlotSpec {
  const value = log ? ("log" as const) : undefined;
  return axis === "right" ? { right_axes: { yscale: value } } : { axes: { [`${axis}scale`]: value } };
}

/** Equal axes (plan 28a D8): `axes.aspect` "equal" with `axes.adjustable` "datalim", together. */
export function equalOf(spec: PlotSpec): { on: boolean; json: Json | null } {
  const aspect = spec.axes?.aspect;
  const adjustable = spec.axes?.adjustable;
  if (aspect === undefined && adjustable === undefined) return { on: false, json: null };
  if (aspect === "equal" && adjustable === "datalim") return { on: true, json: null };
  if (aspect === "auto" && adjustable === undefined) return { on: false, json: null };
  // a value the tick can't show: said as it is stored (only what is set), and left as it is
  // until the tick is changed (recheck R-11: a part not set showed as null)
  return { on: false, json: { ...(aspect !== undefined ? { aspect } : {}), ...(adjustable !== undefined ? { adjustable } : {}) } as Json };
}

export function equalPatch(on: boolean): PlotSpec {
  return { axes: on ? { aspect: "equal", adjustable: "datalim" } : { aspect: undefined, adjustable: undefined } };
}
