// Where the shared plot controls (DataForm, the plot types' *Controls.tsx) read and write a view's
// settings. The Figure page's view is a view of lbd_view 2 (plan 28a §4): a plot type's own
// choices in `lbd.<kind>`, the log scales in `axes.xscale` …, the looks that are style settings in
// the file's style (rcparams). Explore's own plot state keeps its keys (`options`, `x_scale` …)
// until lane B moves Explore to the view's paths: these helpers are the only place that knows the
// difference. (Kept apart from plotKinds.ts, which imports the controls.)

import type { Json, JsonObject, PlotSpec } from "./api";

/** The style a Figure-page picture is drawn with, a setting at a time (path: ["rcparams", "axes.grid"]). */
export interface StyleLook {
  /** As drawn: the file's own style over the layers below it. */
  at: (path: string[]) => Json | undefined;
  /** Without the file's own: what an emptied setting takes. */
  below: (path: string[]) => Json | undefined;
  /** Set the file's own (undefined: the value below again). */
  set: (path: string[], value: Json | undefined) => void;
}

/** Set a style look to `value`: the file's own setting goes when the value below is that already. */
export function setLook(look: StyleLook, path: string[], value: Json): void {
  look.set(path, JSON.stringify(look.below(path)) === JSON.stringify(value) ? undefined : value);
}

/** A plot type's own choices in the spec a page shows. */
export function ownChoices(spec: PlotSpec, kind: string, page: "explore" | "figure"): JsonObject {
  const own = page === "figure" ? spec.lbd?.[kind] : spec.options;
  return own && typeof own === "object" && !Array.isArray(own) ? own : {};
}

/** The patch that sets some of a plot type's own choices (undefined: back to the type's default). */
export function ownPatch(spec: PlotSpec, kind: string, page: "explore" | "figure", patch: Record<string, Json | undefined>): PlotSpec {
  if (page === "figure") return { lbd: { [kind]: patch as JsonObject } };
  const next: Record<string, Json | undefined> = { ...(spec.options ?? {}), ...patch };
  for (const k of Object.keys(next)) if (next[k] === undefined) delete next[k];
  return { options: next as JsonObject };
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
export function equalOf(spec: PlotSpec, page: "explore" | "figure"): { on: boolean; json: Json | null } {
  if (page === "explore") return { on: !!spec.options?.equal, json: null };
  const aspect = spec.axes?.aspect;
  const adjustable = spec.axes?.adjustable;
  if (aspect === undefined && adjustable === undefined) return { on: false, json: null };
  if (aspect === "equal" && adjustable === "datalim") return { on: true, json: null };
  if (aspect === "auto" && adjustable === undefined) return { on: false, json: null };
  // a value the tick can't show: said, and left as it is until the tick is changed
  return { on: false, json: { aspect: aspect ?? null, adjustable: adjustable ?? null } };
}

export function equalPatch(spec: PlotSpec, page: "explore" | "figure", on: boolean): PlotSpec {
  if (page === "explore") return { options: { ...(spec.options ?? {}), equal: on } };
  return { axes: on ? { aspect: "equal", adjustable: "datalim" } : { aspect: undefined, adjustable: undefined } };
}
