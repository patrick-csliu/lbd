import { useSyncExternalStore } from "react";
import type { ComponentType } from "react";
import type { CursorType, FileInfo, KindInfo, PlotSpec, ValueInfo } from "./api";
import type { StyleLook } from "./plotOwn";
import type { Angle, ViewSettings } from "./ExploreView";
import { kindRow as bars } from "./BarsControls";
import { kindRow as bars3d } from "./Bars3dControls";
import { CurveDisplay } from "./CurveControls";
import { GroupMapDisplay } from "./GroupMapControls";
import { kindRow as histogram } from "./HistogramControls";
import { kindRow as matrix } from "./MatrixControls";
import { kindRow as scatter } from "./ScatterControls";

/**
 * What the page knows about each plot type. A type's row lives in its own `*Controls.tsx`
 * (`kindRow`), so a new type edits nothing here, in ExploreTab or in FileView. A type the page
 * has no row of (one registered later, e.g. by a plugin) gets its row from the server
 * (`/api/kinds` `row`, learned by `learnKinds`), with no controls of its own.
 */

export interface KindControlsProps {
  info: FileInfo;
  spec: PlotSpec; // as asked for
  resolved: PlotSpec; // with the defaults filled in
  update: (patch: PlotSpec) => void;
  settings?: ViewSettings; // Explore's view settings
  updateSettings?: (patch: ViewSettings) => void;
  page: "explore" | "figure";
  angle?: Angle | null; // a 3D plot in Explore: its view's angle
  setAngle?: (a: Partial<Angle> | null) => void; // null: the default angle
  /** The Figure page: the style the figure is drawn with, for the looks that are style settings
   *  (Grid → rcparams axes.grid, Show points → rcparams lines.marker; plan 28a §6). */
  look?: StyleLook;
}

export interface PlotKind {
  kind: string;
  explore: boolean; // Explore can show it
  controls: ComponentType<KindControlsProps> | null; // its Data part (what is plotted); null: none of its own
  display?: ComponentType<KindControlsProps>; // its Display part (how it looks, 16.47): under Display
  cursorTypes: CursorType[];
  strips: "cuts" | "histograms" | null; // beside the plot
  openInFigure: boolean;
  cursorMark: "lines" | "cell"; // lines through the cursor, or the box of the chosen cell or bar
  axes: "2d" | "3d"; // 3d: no zoom box, pan or limits
  syncs: boolean; // shares its x and y with other panels
  findButtons: boolean; // Max, Min and Peak
  ownData?: boolean; // its controls choose the values, axes and complex mode
  scales?: ("x" | "y")[]; // the log scales it offers (missing: both)
  shapeOps?: boolean; // only operations that keep the shape; no equations
  equalAxes?: false; // its shape is its own: Equal axes is left when it is chosen
  noAxes?: boolean; // no Horizontal axis to choose: its controls say what is shown
  starting?: (info: FileInfo, first: ValueInfo | undefined) => PlotSpec; // the settings a new plot starts with
}

const ALL_CURSORS: CursorType[] = ["cross", "vertical", "horizontal"];
const common = { explore: true, controls: null, cursorTypes: ALL_CURSORS, openInFigure: true, cursorMark: "lines", axes: "2d", syncs: true, findButtons: true } as const;

const BUILT_IN: PlotKind[] = [
  { ...common, kind: "curve", display: CurveDisplay, strips: null },
  { ...common, kind: "heatmap", display: GroupMapDisplay, strips: "cuts" },
];

const OWN = [matrix, bars, bars3d, histogram, scatter].filter((k): k is PlotKind => k !== null);

export const PLOT_KINDS: PlotKind[] = [...BUILT_IN.filter((k) => !OWN.some((o) => o.kind === k.kind)), ...OWN];

/** The rows the server sent for types this page has no row of (`learnKinds`), and how often one
 * changed: the controls drawn from a row (`useKindOf`) are drawn again then. */
const LEARNED = new Map<string, PlotKind>();
let learned = 0;
const followers = new Set<() => void>();

/** Keep the server's rows of the types this page has no row of (from `/api/kinds`). */
export function learnKinds(kinds: KindInfo[]): void {
  const before = JSON.stringify([...LEARNED]);
  for (const k of kinds) {
    if (PLOT_KINDS.some((p) => p.kind === k.name)) continue;
    const r = k.row;
    LEARNED.set(k.name, {
      ...common,
      kind: k.name,
      explore: k.explore,
      openInFigure: k.figure,
      ...(r ? { cursorTypes: r.cursor_types, strips: r.strips, syncs: r.syncs, axes: r.axes, scales: r.scales, findButtons: r.find } : { strips: null }),
    });
  }
  if (JSON.stringify([...LEARNED]) === before) return;
  learned += 1;
  followers.forEach((f) => f());
}

/** A plot type's row; a type this page doesn't know gets the server's (`learnKinds`), else a curve's. */
export const kindOf = (kind: string | null | undefined): PlotKind =>
  PLOT_KINDS.find((k) => k.kind === kind) ?? (kind ? LEARNED.get(kind) : undefined) ?? BUILT_IN[0];

/** `kindOf` for a component: drawn again when the server's row of a type arrives (F-3211: a saved
 * plugin type was drawn with a curve's controls until something else changed). */
export function useKindOf(kind: string | null | undefined): PlotKind {
  useSyncExternalStore(
    (f) => {
      followers.add(f);
      return () => followers.delete(f);
    },
    () => learned,
  );
  return kindOf(kind);
}
