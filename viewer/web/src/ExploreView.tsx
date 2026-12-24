import { flushSync } from "react-dom";
import {
  CSSProperties,
  KeyboardEvent as ReactKeyboardEvent,
  MutableRefObject,
  PointerEvent as ReactPointerEvent,
  ReactNode,
  useCallback,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import NumberRange from "./NumberRange";
import { NO_VALUE } from "./curveAxes";
import { kindOf, useKindOf } from "./plotKinds";
import { notInFigure, setPluginOn, usePlugins } from "./plugins/plugins";
import {
  api,
  AnalysisRow,
  ApiError,
  Cause,
  CursorAsk,
  CursorRead,
  CursorsAnswer,
  Cut,
  ExploreFrame,
  ExploreFrameMeta,
  ExploreOpen,
  FileInfo,
  Histogram,
  Op,
  OpsInfo,
  PlotSpec,
  ReduceStat,
  SyncKeys,
  SideBins,
  Sides,
} from "./api";
import { AxisUnit, leftLimits, onAxis, RightAxis, rightLimits, toRight } from "./axisNumbers";
import { labelPlaces, between, CursorsState, findRange, HELP, item, readText, si } from "./cursors";
import { ConfirmDialog, ConfirmRequest, ContextMenu, MenuAt, MenuEntry, Popover } from "./menu";
import type { ExportSource } from "./ExportDialog";
import type { PictureWhat } from "./clipboard";
import { SummaryProgress } from "./SummaryProgress";
import { cancelledText, MemoryAsk, memoryAsk, MemoryQuestion } from "./MemoryQuestion";
import { changesNumbers, notApplied, numberSettings } from "./Operations";
import { OPEN_SECTION_EVENT } from "./ExploreTab";
import { Icon } from "./icons";
import { CloseButton } from "./ui/buttons";
import { ShowInOutput } from "./OutputPanel";
import { PlotMessages, PlotProblem, ReportIt, withoutFileName } from "./ui/messages";
import type { PlotMessage } from "./ui/messages";
import { useToast } from "./toast";
import type { AnalysisDrawn, AnalysisLink } from "./plugins/AnalysisPanel";
import type { PanelDrawn } from "./api";

/** The timing line under the plot (server and drawing times) is for developers: ?debug in the address. */
const DEBUG = (() => {
  try {
    return new URLSearchParams(window.location.search).has("debug");
  } catch {
    return false;
  }
})();

/**
 * The Explore view (preview): a file's plot drawn by the server's matplotlib (explore.py), made
 * interactive here.
 *
 * - The server sends a picture of a view plus the mapping between its pixels and the data.
 * - Zooming and panning move the current picture at once (a stretched preview) and ask for a sharp
 *   one; only the newest view is asked for, so the picture never lags behind a queue.
 * - Cursors, the highlighted trace and the zoom box are drawn here, on a layer over the picture,
 *   from the data positions the server gave.
 * - Cursors sit on the stored data: the server snaps them and reads them out (reading.py), never
 *   the picture. One answer holds the positions, the numbers and (maps) the cuts through cursor
 *   1, and they are drawn together, so the cursor, its numbers and the cuts never disagree. A new
 *   picture with cuts is shown together with the cuts for its view.
 */

type Lim = [number, number];
/** What part of the data the view shows (its zoom). */
export interface View {
  xlim: Lim;
  ylim: Lim;
  [more: string]: unknown; // what a plot type adds to a view (3D bars: the angle)
}

/** How a 3D plot is seen: in degrees, and its zoom. It is part of the view, as limits are. */
export interface Angle {
  elev: number;
  azim: number;
  zoom: number;
}

const TURN_PER_PX = 0.4;
const ZOOM_3D: Lim = [0.5, 3];
const held = (v: number, [lo, hi]: Lim) => Math.min(hi, Math.max(lo, v));
const withinTurn = (azim: number) => ((((azim + 180) % 360) + 360) % 360) - 180;
const angleOf = (v: View | null) => v?.angle as Angle | undefined;
const sameAngle = (a?: Angle, b?: Angle) => !a || !b || (Math.abs(a.elev - b.elev) < 1e-6 && Math.abs(a.azim - b.azim) < 1e-6 && Math.abs(a.zoom - b.zoom) < 1e-6);

/** How the data is shown, never what (explore.py `apply`): kept in LBD's database, not the file. */
export interface ViewSettings {
  select?: Record<string, number[]>; // the traces drawn (curves) or making the map; absent: all
  cmap?: string;
  invert?: boolean;
  xscale?: "linear" | "log";
  yscale?: "linear" | "log";
  cscale?: "linear" | "log";
  clim?: [number | null, number | null];
  ops?: Op[]; // operations on the data shown (operations.py), in order
  ops_on?: boolean; // false: all of them off (the list kept)
  equations?: { x?: string; y?: string; z?: string }; // after the operations (equations.py)
  crange?: "slice" | "all"; // a map with a slider: colours from the slice shown or from every slice (crange.py)
  side_bins?: number; // a scatter plot's side histograms: bins on each side, 2 to 100; absent: Auto
  /** The panel's own looks, by matplotlib's name (plan 28a §6): `axes.grid` (Grid), `lines.marker`
   *  (Show points: "." or "None"); absent: as the plot type starts (the server's `looks`). */
  rcparams?: { "axes.grid"?: boolean; "lines.marker"?: string };
}
interface Size {
  w: number;
  h: number;
}

/** A picture's geometry in CSS pixels: the plot area and the view it shows. */
interface Mapping {
  plot: [number, number, number, number]; // left, top, width, height
  view: View;
  xscale: string;
  yscale: string;
}

const fwd = (scale: string, v: number) => (scale === "log" ? Math.log10(v) : v);
const back = (scale: string, v: number) => (scale === "log" ? 10 ** v : v);

function toPx(m: Mapping, x: number, y: number): [number, number] {
  const [l, t, w, h] = m.plot;
  const x0 = fwd(m.xscale, m.view.xlim[0]), x1 = fwd(m.xscale, m.view.xlim[1]);
  const y0 = fwd(m.yscale, m.view.ylim[0]), y1 = fwd(m.yscale, m.view.ylim[1]);
  return [l + ((fwd(m.xscale, x) - x0) / (x1 - x0)) * w, t + h - ((fwd(m.yscale, y) - y0) / (y1 - y0)) * h];
}

const ANALYSIS_EDGE = "rgba(255,255,255,0.85)";
// Max, Min and Peak by name, and why one waiting for a picture is given up (said once)
const FIND_NAMES = { max: "Max", min: "Min", peak: "Peak" } as const;
const CANT_DRAW = "the picture of this plot couldn't be drawn.";

/** An analysis's curve: dashed in its row's colour on a light edge, through `toPx`'s points. */
function strokeAnalysisCurve(ctx: CanvasRenderingContext2D, c: Pick<AnalysisRow["curves"][number], "x" | "y" | "label">, color: string, toPx: (x: number, y: number) => [number, number], thin = false, plain = false, solid = false) {
  ctx.beginPath();
  let pen = false;
  c.x.forEach((x, i) => {
    const y = c.y[i];
    if (x === null || y === null) return void (pen = false);
    const [px, py] = toPx(x, y);
    if (pen) ctx.lineTo(px, py);
    else ctx.moveTo(px, py);
    pen = true;
  });
  ctx.lineJoin = "round";
  ctx.setLineDash([]);
  if (plain) {
    // one of many: thin and without an edge, in its full colour; the data shows between the dashes (without the data: solid)
    ctx.strokeStyle = color;
    ctx.setLineDash(solid ? [] : [5, 4]);
    ctx.lineWidth = 1.25;
    ctx.stroke();
    ctx.setLineDash([]);
    return;
  }
  ctx.strokeStyle = ANALYSIS_EDGE;
  ctx.lineWidth = 4;
  ctx.stroke();
  ctx.setLineDash(solid ? [] : thin ? [2, 3] : [6, 3]);
  ctx.strokeStyle = color;
  ctx.lineWidth = thin ? 1.25 : 1.75;
  ctx.stroke();
  ctx.setLineDash([]);
}

/** The analysis row at `t` (the nearest row's coordinate), for a map's cut through cursor 1. */
function analysisRowAt(d: AnalysisDrawn, t: number): AnalysisRow | null {
  let best: AnalysisRow | null = null;
  for (const row of d.rows) if (row.t !== null && (best === null || Math.abs(row.t - t) < Math.abs(best.t! - t))) best = row;
  return best;
}

/** A plugin's analysis on the plot (plan 30, 3a): each row's curves and marks in its trace's
 *  colour, on a light edge as the cursors are. Curves on a curve plot; on a map, the marks at their
 *  row (a ridge of points), and the curves in the cut through cursor 1 (`paintCuts`). Run across
 *  the traces, a map's rows are its columns: each mark at its column, its x up the map; on a curve
 *  plot, its x is another axis than the plot's: nothing is drawn (the panel says so). */
function paintAnalysis(ctx: CanvasRenderingContext2D, m: Mapping, d: AnalysisDrawn | null) {
  if (!d || (d.along !== "x" && d.kind !== "heatmap")) return;
  const edge = ANALYSIS_EDGE;
  const across = d.along === "traces";
  for (const row of d.rows) {
    const color = row.color ?? "#333";
    if (d.kind === "curve") for (const c of row.curves) strokeAnalysisCurve(ctx, c, color, (x, y) => toPx(m, x, y));
    for (const k of row.marks) {
      if (k.x === null) continue;
      if (across && row.t === null) continue;
      // across the traces on a map: the row is a column (at row.t), the mark's x a place up it
      const [mx, y] = across ? [row.t!, k.x] : [k.x, k.y ?? (d.kind === "heatmap" ? row.t : null)];
      ctx.beginPath();
      if (y === null || y === undefined) {
        // a mark at x only: a short tick at the bottom and top of the plot
        const [px] = toPx(m, mx, m.view.ylim[0]);
        const [, top, , h] = m.plot;
        ctx.moveTo(px, top);
        ctx.lineTo(px, top + 10);
        ctx.moveTo(px, top + h - 10);
        ctx.lineTo(px, top + h);
      } else {
        const [px, py] = toPx(m, mx, y);
        ctx.moveTo(px, py - 6);
        ctx.lineTo(px + 6, py);
        ctx.lineTo(px, py + 6);
        ctx.lineTo(px - 6, py);
        ctx.closePath();
      }
      ctx.strokeStyle = edge;
      ctx.lineWidth = 4;
      ctx.stroke();
      ctx.strokeStyle = color;
      ctx.lineWidth = 2;
      ctx.stroke();
    }
  }
}

/** The colour of an analysis tab's results (a fit): its own, apart from the data's. */
const RESULT_COLOR = "#d9480f";

/** An analysis tab's results (plan 36): its curves over the data (the one curve the tab is about thicker and on
 *  top; all of them alike where it is about all), a map model's contour lines, and its places over a map (a hollow one: to look at). Where a run would start: thinner and paler. */
function paintResults(ctx: CanvasRenderingContext2D, m: Mapping, d: PanelDrawn | null, kind: string) {
  if (!d) return;
  ctx.save();
  if (d.start) ctx.globalAlpha = 0.65;
  const at = (x: number, y: number) => toPx(m, x, y);
  if (kind === "heatmap") for (const c of d.lines) strokeAnalysisCurve(ctx, { ...c, label: "" }, RESULT_COLOR, at, d.start);
  else
    for (const here of [false, true])
      for (const c of d.curves) if ((c.here !== false) === here) strokeAnalysisCurve(ctx, { ...c, label: "" }, (d.alone && c.color) || RESULT_COLOR, at, d.start, !here, d.alone);
  if (kind === "heatmap")
    for (const p of d.points) {
      const [px, py] = toPx(m, p.x, p.y);
      ctx.beginPath();
      ctx.arc(px, py, 2.75, 0, 2 * Math.PI);
      ctx.lineWidth = 3;
      ctx.strokeStyle = ANALYSIS_EDGE;
      ctx.stroke();
      ctx.lineWidth = 1.25;
      ctx.strokeStyle = ctx.fillStyle = RESULT_COLOR;
      if (p.state === 0) ctx.fill();
      ctx.stroke();
    }
  ctx.restore();
}

/** The axis a place of the picture (CSS pixels) is on: the strip of its numbers and label, as long as the plot's
 *  side (left of it y, under it x; `right`: a right-hand axis is there, which moves with the left one), or
 *  null. The wheel, a drag, a double-click and the pointer all ask this. */
function axisAt(m: Mapping, x: number, y: number, right: boolean): "x" | "y" | null {
  const [l, t, w, h] = m.plot;
  if (x >= l && x <= l + w && y > t + h) return "x";
  if (y >= t && y <= t + h && (x < l || (right && x > l + w))) return "y";
  return null;
}
const AXIS_TIP = "Wheel: zoom this axis · drag: move it · double-click: show all of it";

function toData(m: Mapping, px: number, py: number): [number, number] {
  const [l, t, w, h] = m.plot;
  const x0 = fwd(m.xscale, m.view.xlim[0]), x1 = fwd(m.xscale, m.view.xlim[1]);
  const y0 = fwd(m.yscale, m.view.ylim[0]), y1 = fwd(m.yscale, m.view.ylim[1]);
  return [back(m.xscale, x0 + ((px - l) / w) * (x1 - x0)), back(m.yscale, y0 + ((t + h - py) / h) * (y1 - y0))];
}

function frameMapping(meta: ExploreFrameMeta): Mapping {
  const d = meta.dpr;
  return {
    plot: [meta.plot[0] / d, meta.plot[1] / d, meta.plot[2] / d, meta.plot[3] / d],
    view: { xlim: meta.xlim, ylim: meta.ylim },
    xscale: meta.xscale,
    yscale: meta.yscale,
  };
}

/** Zoom a range by `f` (below 1: in) around the point `at`, in the axis' own scale (log or not). */
function zoomRange(lim: Lim, at: number, f: number, scale: string): Lim {
  const a = fwd(scale, lim[0]), b = fwd(scale, lim[1]), u = fwd(scale, at);
  return [back(scale, u - (u - a) * f), back(scale, u + (b - u) * f)];
}

function shiftRange(lim: Lim, by: number, scale: string): Lim {
  return [back(scale, fwd(scale, lim[0]) + by), back(scale, fwd(scale, lim[1]) + by)];
}

/** Whether none of the data is in view (its range and the view don't meet, along x or y). */
const outOfView = (m: ExploreFrameMeta) =>
  !m.angle && ([[m.xlim, m.full[0]], [m.ylim, m.full[1]]] as [Lim, readonly number[]][]).some(([v, f]) => Math.max(...v) < Math.min(...f) || Math.min(...v) > Math.max(...f));

/** Whether a zoom lies mostly on the data: at least a tenth of it. */
const onData = (a: Lim, b: readonly number[]) => {
  const lo = Math.max(Math.min(...a), Math.min(...b)), hi = Math.min(Math.max(...a), Math.max(...b));
  return hi > lo && (hi - lo) / Math.abs(a[1] - a[0]) >= 0.1;
};
const moreOf = (v: View) => Object.fromEntries(Object.entries(v).filter(([k]) => k !== "xlim" && k !== "ylim"));
/** A range that can be drawn: two finite numbers, lowest first. */
const usableLim = (l: readonly number[] | undefined | null) => !!l && Number.isFinite(l[0]) && Number.isFinite(l[1]) && l[0] < l[1];
const same = (a: View | null, b: View | null) =>
  !!a && !!b && JSON.stringify(moreOf(a)) === JSON.stringify(moreOf(b)) && a.xlim[0] === b.xlim[0] && a.xlim[1] === b.xlim[1] && a.ylim[0] === b.ylim[0] && a.ylim[1] === b.ylim[1];


interface Props {
  info: FileInfo;
  /** What to plot (values, kind, axes, slices, complex mode): changing it redraws in the same session. */
  spec: PlotSpec;
  /** No value is ticked: an empty plot that says so. */
  empty?: boolean;
  /** The file's version on disk: a new one reads the file again. */
  version: string | null;
  /** The file isn't there (deleted, moved, renamed outside LBD): the last picture stays, nothing
   *  is asked of the server until it is back (F-1609). */
  gone?: boolean;
  /** The plot settings as the server resolved them (defaults filled in, slices described). */
  onOpened: (o: ExploreOpen) => void;
  /** A change of the plot was refused (what is shown stays): why. True: the panel takes the change back. */
  onRefused?: (why: string) => boolean;
  onError: (msg: string) => void;
  /** How the data is shown: chosen traces, colour map, scales, colour range. */
  settings: ViewSettings;
  /** How a pixel shows several map cells. */
  stat: ReduceStat;
  /** A new number: draw the same view again (a setting the server reads changed: Size of points). */
  redraw?: number;
  /** The zoom to start with (remembered), or null: all the data. */
  initialView: View | null;
  /** The view now (each new picture), to be remembered. */
  onView: (v: View) => void;
  /** Follow the data (19.13): after a change (an operation, a slider, other traces, a new version of
   * the file) show all of the new data; off: the view stays as it is. Zooming turns it off,
   * a double-click on Reset view turns it on (onFollowData). */
  followData: boolean;
  onFollowData: (on: boolean) => void;
  /** The cursors to show (remembered, or set in the Cursors section); snapped ones come back by onCursors. */
  cursors: CursorsState;
  onCursors: (c: CursorsState) => void;
  /** The cursors' read-outs, for the Cursors section. */
  onReading: (a: CursorsAnswer | null) => void;
  /** Filled in here: what the Cursors section and the menu can ask for. */
  actions: MutableRefObject<ExploreActions | null>;
  /** Move the first slider by one step (keys [ and ]). */
  onStepSlider: (by: number) => void;
  /** Show a map's row or column (through cursor 1) as a curve in this tab. */
  onShowCut: (which: "row" | "column", cursor: CursorRead) => void;
  /** The operations' state with each picture (which applied, what the plot shows). */
  onOpsInfo: (info: OpsInfo | null) => void;
  /** Another panel's zoom to follow (several panels, synchronized); a new `seq` applies it. */
  follow?: Follow | null;
  /** The user changed the view here (zoom, pan, typed limits; null: show everything). */
  onUserView?: (v: View | null) => void;
  /** With each picture: what this view must share with another to follow its zoom, and where all its data is. */
  onSync?: (s: (SyncKeys & { full: [Lim, Lim]; shown?: ExploreFrameMeta["shown"]; labels?: ExploreFrameMeta["labels"] }) | null) => void;
  /** With each picture of a map with a slider: where its colours come from (crange.py). */
  onCrange?: (c: ExploreFrameMeta["crange"]) => void;
  /** Getting data out (plan 5): the entries of this panel's Data menu (also in the right-click menu). */
  dataItems?: () => MenuEntry[];
  /** The left of the panel's toolbar: its number and name (and what drags it). */
  title?: ReactNode;
  /** The panel being worked on (one panel: always): only it shows the "click the plot" hint. */
  active?: boolean;
  /** More entries for the panel's ⋯ menu (duplicate, remove …). */
  panelItems?: () => MenuEntry[];
  /** The plot couldn't be opened (the reason), so the controls can say so. */
  onFailed?: (msg: string) => void;
  /** A picture of this version of the file is shown (or it failed): live updates are paced by it (19.15). */
  onShown?: (version: string | null) => void;
  /** What a plot Explore can't draw offers instead: Figure, or the values as curves. */
  onOpenInFigure?: () => void;
}

/** Limits pushed from another panel: x, y or both. */
export interface Follow {
  xlim?: Lim;
  ylim?: Lim;
  /** Everything is shown: an axis not given shows all of this panel's data. */
  all?: boolean;
  seq: number;
}

/** What the Cursors section (and the menu) can ask the view to do. */
export interface ExploreActions {
  find: (what: "max" | "min" | "peak") => void;
  saveCut: (which: "row" | "column" | "trace") => void;
  showCut: (which: "row" | "column") => void;
  /** Cursor i to a typed stored value along x or y (snapped to the data). */
  typed: (i: number, axis: "x" | "y", stored: number) => void;
  /** Remove both cursors (with Undo). */
  remove: () => void;
  /** Remove cursor 2 only (cursor 1 stays). */
  removeSecond: () => void;
  /** Show (or hide) the mouse and keys help. */
  help: () => void;
  /** A map's values counted with these view settings (the contrast control). */
  histogram: (settings: ViewSettings) => Promise<Histogram | null>;
  /** Operation `index`'s delay (s) or rotation (°), from the data between the cursors (else in
   *  view), on cursor 1's trace (else all shown). */
  calculate: (what: "delay" | "rotation", index: number) => Promise<number>;
  /** A 3D plot: another angle (null: the default one). */
  setAngle: (a: Partial<Angle> | null) => void;
  /** What Save as CSV needs from this panel: its session, its view now and its kind. */
  exportSource: () => ExportSource | null;
  /** The same for a cut through cursor 1 (null: no cursor here, or another kind of plot). */
  cutSource: (which: "row" | "column" | "trace") => ExportSource | null;
  /** What Copy picture takes from this panel: its canvases and the area they fill on the page
   *  ("screen": the plot with cursors and cuts; "plot": the plot alone). */
  snapshot: (what: PictureWhat) => { canvases: HTMLCanvasElement[]; area: Element } | null;
  /** A plugin's analysis on this panel (plan 30, 3a): its requests, the view and cursors, its drawing. */
  analysis: AnalysisLink;
}

const CURSOR_COLORS = ["#e0001b", "#0057d9"];
const STRIPS_NEED_PX = 180; // the plot's height below which the cuts or side histograms are left out (F-1510)
const GRAB_PX = 7; // how near a cursor the mouse must be to drag it

const askOf = (c: CursorRead): CursorAsk => ({ x: c.x, y: c.y, ...(c.trace !== undefined ? { trace: c.trace } : {}), ...(c.free ? { free: true } : {}) });
/** Moving two cursors together (at a and b) by `want`: as far as both stay within lo…hi. */
const shiftWithin = (want: number, lo: number, hi: number, a: number, b: number) =>
  Math.min(Math.max(want, Math.max(Math.min(lo, hi) - a, Math.min(lo, hi) - b)), Math.min(Math.max(lo, hi) - a, Math.max(lo, hi) - b));
const cursorsKey = (type: string, at: CursorAsk[], cuts: boolean, on: boolean, every?: boolean, atLine?: string) =>
  JSON.stringify({ type, cuts, on, every: every !== false, atLine: atLine ?? "interpolated", at: at.map((a) => [a.x, a.y, a.trace ?? null, !!a.free]) });

/** The number under the mouse on each axis, as the axis writes it: "x = 5.025 GHz, y = −48 mV"; with a
 *  right-hand axis the two vertical ones are called left and right. */
function mouseText([x, y]: [number, number], meta: ExploreFrameMeta): string {
  const [w, h] = [meta.plot[2] / meta.dpr, meta.plot[3] / meta.dpr];
  const ylog = meta.yscale === "log", right = meta.right;
  const unit = (axis: "x" | "y"): AxisUnit | undefined => meta.shown?.[axis];
  const atX = `x = ${onAxis(x, meta.xlim, w, unit("x"), meta.xscale === "log")}`;
  const atY = onAxis(y, meta.ylim, h, unit("y"), ylog);
  return right ? `${atX}, left = ${atY}, right = ${onAxis(toRight(right, y), rightLimits(right, meta.ylim), h, right, ylog)}` : `${atX}, y = ${atY}`;
}

/** Two plot settings that differ only in the slider positions (the view is kept then). */
function onlySlicesDiffer(a: PlotSpec, b: PlotSpec): boolean {
  return JSON.stringify({ ...a, index: undefined }) === JSON.stringify({ ...b, index: undefined });
}

export default function ExploreView({
  info,
  spec,
  empty = false,
  version,
  gone = false,
  onOpened,
  onRefused,
  onError,
  settings,
  stat,
  redraw = 0,
  initialView,
  onView,
  cursors,
  onCursors,
  onReading,
  actions,
  onStepSlider,
  onShowCut,
  onOpsInfo,
  follow = null,
  onUserView,
  followData,
  onFollowData,
  onSync,
  onCrange,
  dataItems,
  title,
  active = true,
  panelItems,
  onFailed,
  onShown,
  onOpenInFigure,
}: Props) {
  const onFailedRef = useRef(onFailed);
  onFailedRef.current = onFailed;
  const onShownRef = useRef(onShown);
  onShownRef.current = onShown;
  const versionRef = useRef(version);
  versionRef.current = version;
  const goneRef = useRef(gone);
  goneRef.current = gone;
  const toast = useToast();
  const limitsButton = useRef<HTMLButtonElement>(null);
  const [limitsOpen, setLimitsOpen] = useState(false);
  // Pictures travel as raw pixels (fastest on this computer; "png" is the server's other choice).
  const format = "raw" as const;
  const [size, setSize] = useState<Size | null>(null);
  const sizeRef = useRef(size);
  sizeRef.current = size;
  // The panel's box as it is now (`size` follows it): while the picture for another box is on its
  // way, the old one is stretched to this one (plan 41; before, shrunk only: plan 29, item 12b)
  const [hostBox, setHostBox] = useState<Size | null>(null);
  // the box the picture on show was asked for
  const drawnFor = useRef<Size | null>(null);
  // how much the picture is stretched as shown, across and down (1: as drawn); the mouse's places
  // are divided by it
  const shownScale = useRef({ x: 1, y: 1 });
  const [opened, setOpened] = useState<ExploreOpen | null>(null);
  const [status, setStatus] = useState("Opening…");
  const [error, setErrorText] = useState<string | null>(null);
  // the problem's cause (plan 30 §3d.2): "your file" offers Report it
  const [errorCause, setErrorCause] = useState<Cause | undefined>(undefined);
  // a plugin's failure (a plugin step of this plot): Show in Output beside it (plan 30 §3b)
  const [errorPlugin, setErrorPlugin] = useState<{ id: string; call: number | null } | undefined>(undefined);
  const setError = (e: unknown) => {
    setErrorText(e === null ? null : e instanceof Error ? e.message : String(e));
    setErrorCause(e instanceof ApiError ? e.cause : undefined);
    setErrorPlugin(e instanceof ApiError && e.plugin ? { id: e.plugin.id, call: e.plugin.call } : undefined);
  };
  const [ask, setAsk] = useState<MemoryAsk | null>(null); // more than the free memory: Try anyway? (20.7, 20.9)
  const [meta, setMeta] = useState<ExploreFrameMeta | null>(null);
  const [timing, setTiming] = useState<string>("");
  const [reading, setReading] = useState<CursorsAnswer | null>(null);
  const [mouse, setMouse] = useState<[number, number] | null>(null);
  const [help, setHelp] = useState(false);
  const [menu, setMenu] = useState<MenuAt | null>(null);
  const [confirm, setConfirm] = useState<ConfirmRequest | null>(null);
  const [note, setNote] = useState<string | null>(null);
  // notes about what is drawn (a variable sweep against its point number …): a Warning of their own,
  // never mixed with the short messages above ("Saved …"), as on the Figure page (plan 29, item 10h)
  // (plan 30 §3d.1: they float at the panel's top right, closed by × or by a countdown)
  const [plotNotes, setPlotNotes] = useState<PlotMessage[]>([]);
  const notesScope = `explore:${useId()}:${info.path}`;
  const [cutHover, setCutHover] = useState<string | null>(null);

  const onErrorRef = useRef(onError);
  onErrorRef.current = onError;
  const onOpenedRef = useRef(onOpened);
  onOpenedRef.current = onOpened;
  const onRefusedRef = useRef(onRefused);
  onRefusedRef.current = onRefused;
  const specRef = useRef(spec);
  // the last drawn plot's resolved spec and kind (another kind or swapped axes always show all, 20.14)
  const resolvedRef = useRef<(PlotSpec & { kind?: string }) | null>(null);
  specRef.current = spec;
  const settingsRef = useRef(settings);
  settingsRef.current = settings;
  const onViewRef = useRef(onView);
  onViewRef.current = onView;
  const initialViewRef = useRef(initialView); // used by the first opening only
  const showAll = useRef(false); // the next picture shows all the data (its limits come from the server)
  // An axis that now measures something else (its equation changed, or an operation changed its
  // label or unit): the next picture shows all of it; the other axis keeps its zoom.
  const resetAxes = useRef({ x: false, y: false });
  // What the axes of the last picture handled showed (F-1502, F-1503): every new picture is
  // compared with it, whatever changed (its sync keys: each axis' quantity with its stored unit).
  // Another unit prefix (V → mV) changes nothing: the numbers drawn are the file's (D1); another
  // quantity (FFT: time → frequency): the cursors go, and the view follows the switch.
  const axesSeen = useRef<ExploreFrameMeta["sync"] | null>(null);
  // A zoom remembered from before, shown with operations or equations on: whether it lies on the
  // data is known only from the first picture (the session opens on the stored data, F-1513).
  const checkOnData = useRef(false);
  const clearCursorsRef = useRef<() => void>(() => {});
  const host = useRef<HTMLDivElement>(null);
  const picture = useRef<HTMLCanvasElement>(null);
  const overlay = useRef<HTMLCanvasElement>(null);
  const frameCanvas = useRef<HTMLCanvasElement | null>(null); // the last picture, for previews
  const frame = useRef<ExploreFrame | null>(null);
  // the plot settings (openedSpecKey) the picture shown was drawn with, and a Max/Min/Peak asked
  // before the picture of the settings asked for came: found on that picture once it is shown
  const frameSpec = useRef<string | null>(null);
  const refusedSpec = useRef<string | null>(null); // the plot settings whose picture was refused (not asked again by itself)
  const pendingFind = useRef<{ name: string; run: () => void } | null>(null);
  /** A Max/Min/Peak waiting for a picture that won't come: said once, never dropped silently. */
  const dropFind = useCallback((why: string) => {
    const p = pendingFind.current;
    if (!p) return;
    pendingFind.current = null;
    setNote(`${p.name} wasn't found: ${why}`);
  }, []);
  const session = useRef<string | null>(null);
  const wanted = useRef<View | null>(null);
  const inflight = useRef(false);
  const dirty = useRef(false); // a picture is needed although the view didn't change
  const reopen = useRef<(quiet?: boolean) => void>(() => {});
  // A session closed on the server (unused for 10 minutes, or the viewer restarted): opened again
  // once, however many requests found it closed; they all wait for the same reopening (16.38).
  const reopening = useRef<Promise<string | null> | null>(null);
  const reopened = useRef<((sid: string | null) => void) | null>(null);
  const reopenOnce = useCallback((): Promise<string | null> => {
    if (!reopening.current) {
      reopening.current = new Promise<string | null>((resolve) => {
        reopened.current = resolve;
        reopen.current(true);
      }).finally(() => {
        reopening.current = null;
      });
    }
    return reopening.current;
  }, []);
  /** A request to this panel's server session. If the server closed it (404), it is opened again
   * quietly ("Drawing…") and the request repeated on the new one, so a click, key or zoom made
   * after a long pause isn't lost. Gives the session the answer came from, to drop answers of an
   * old session. */
  const onSession = useCallback(
    async <T,>(sid: string, ask: (sid: string) => Promise<T>): Promise<[string, T]> => {
      try {
        return [sid, await ask(sid)];
      } catch (e) {
        if (!(e instanceof ApiError && e.status === 404)) throw e;
        const now = session.current && session.current !== sid ? session.current : await reopenOnce();
        if (!now) throw e;
        return [now, await ask(now)];
      }
    },
    [reopenOnce],
  );
  const statRef = useRef(stat);
  statRef.current = stat;
  const formatRef = useRef(format);
  formatRef.current = format;
  const cursorsRef = useRef(cursors);
  cursorsRef.current = cursors;
  const onCursorsRef = useRef(onCursors);
  onCursorsRef.current = onCursors;
  const onReadingRef = useRef(onReading);
  onReadingRef.current = onReading;
  const onOpsInfoRef = useRef(onOpsInfo);
  onOpsInfoRef.current = onOpsInfo;
  const followRef = useRef(follow);
  followRef.current = follow;
  const onUserViewRef = useRef(onUserView);
  onUserViewRef.current = onUserView;
  const followDataRef = useRef(followData);
  followDataRef.current = followData;
  const onFollowDataRef = useRef(onFollowData);
  onFollowDataRef.current = onFollowData;
  // A map's colour range held while the panel keeps its view (19.13): sent as a fixed range
  const heldClim = useRef<[number, number] | null>(null);
  const sentSettings = () => {
    const s = settingsRef.current, c = heldClim.current;
    return !followDataRef.current && c && !s.clim ? { ...s, clim: c } : s;
  };
  const onSyncRef = useRef(onSync);
  onSyncRef.current = onSync;
  const onCrangeRef = useRef(onCrange);
  onCrangeRef.current = onCrange;
  const crangeTimer = useRef(0);
  const kindRef = useRef<string | null>(null);
  kindRef.current = opened?.kind ?? null;
  const readingRef = useRef<CursorsAnswer | null>(null); // the cursors on screen: the last answer
  const answered = useRef(""); // cursorsKey of the last answer: an echo of it asks nothing
  const cursorBusy = useRef(false);
  const cursorNext = useRef<CursorAsk[] | null>(null);
  // Cursors are asked for by a move and with each new picture, and the two can overlap (the first
  // cursor brings the cuts, so a picture follows it): a picture asks for where the cursors are going
  // (the move on its way), and an answer older than the one shown is dropped, so a move right after
  // a click is never undone.
  const cursorWish = useRef<CursorAsk[] | null>(null);
  const cursorAsks = useRef({ asked: 0, shown: 0 });
  // Counts the times cursors were switched off or removed: an answer asked for before that
  // (with a new picture, or a move) is dropped, so it never brings them back.
  const cursorsGone = useRef(0);
  const drag = useRef<number | null>(null); // the cursor being dragged
  const dragFrom = useRef<CursorAsk[] | null>(null); // moving both: where they were when the drag began
  const stage = useRef<HTMLDivElement>(null);
  const topCut = useRef<HTMLCanvasElement>(null);
  const rightCut = useRef<HTMLCanvasElement>(null);
  const box = useRef<{ x0: number; y0: number; x1: number; y1: number } | null>(null);
  const pan = useRef<{ x: number; y: number; view: View; axis?: "x" | "y" } | null>(null);
  const turning = useRef<{ x: number; y: number; angle: Angle; moved: boolean } | null>(null); // a 3D plot: left drag
  const picked = useRef<[number, number] | null>(null); // a 3D plot: where the bar read is, CSS pixels
  const analysisDrawn = useRef<AnalysisDrawn | null>(null); // a plugin's analysis: its curves and marks (plan 30, 3a)
  const resultsDrawn = useRef<PanelDrawn | null>(null); // an analysis tab's results (plan 36)
  const down = useRef<{ x: number; y: number } | null>(null);

  // The mapping of what is on screen: the last picture, whose axes and data always belong
  // together (pictures are shown whole, never stretched ahead of the server).
  const current = useCallback((): Mapping | null => {
    const f = frame.current;
    return f ? frameMapping(f.meta) : null;
  }, []);
  // While the user zooms or pans, pictures are drafts (data at half resolution: faster); the
  // sharp picture is asked for once the mouse rests.
  const moving = useRef(false);
  const restTimer = useRef(0);

  // ---- drawing (picture: the server's picture, moved to the wanted view; overlay: our marks)

  const paintOverlay = useCallback(() => {
    const c = overlay.current, m = current();
    if (!c) return;
    const ctx = c.getContext("2d")!;
    const dpr = window.devicePixelRatio || 1;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, c.width, c.height);
    if (!m) return;
    if (kindOf(kindRef.current).axes === "3d") {
      // no cursors in 3D: a ring on the bar that was clicked, until the picture turns
      if (picked.current) {
        const [x, y] = picked.current;
        ctx.beginPath();
        ctx.arc(x, y, 7, 0, 2 * Math.PI);
        ctx.lineWidth = 4;
        ctx.strokeStyle = "rgba(255,255,255,0.85)";
        ctx.stroke();
        ctx.lineWidth = 2;
        ctx.strokeStyle = CURSOR_COLORS[0];
        ctx.stroke();
      }
      return;
    }
    const [l, t, w, h] = m.plot;
    ctx.save();
    ctx.beginPath();
    ctx.rect(l, t, w, h);
    ctx.clip();
    const r = readingRef.current;
    const [cl, ct] = [l, t];
    paintAnalysis(ctx, m, analysisDrawn.current);
    paintResults(ctx, m, resultsDrawn.current, kindRef.current ?? "");
    // every mark twice: a wider edge first, then its colour, so a cursor shows on any background
    // (a blue cursor on a blue map); the edge is solid under a dashed line. Every picture is drawn
    // on white, in either theme (F-1805), so the edge is light.
    const edge = "rgba(255,255,255,0.85)";
    // the cursors' traces: in their own colour, thicker, on a halo (F-1216: drawn near-black, they
    // looked like another trace and hid the one under them on the dark theme)
    r?.cursors.forEach((c) => {
      if (!c?.line) return;
      ctx.beginPath();
      let pen = false;
      for (const pt of c.line) {
        if (!pt) {
          pen = false;
          continue;
        }
        const [x, y] = toPx(m, pt[0], pt[1]);
        if (pen) ctx.lineTo(x, y);
        else ctx.moveTo(x, y);
        pen = true;
      }
      ctx.lineJoin = "round";
      ctx.strokeStyle = edge;
      ctx.lineWidth = 6;
      ctx.stroke();
      ctx.strokeStyle = c.line_color ?? "#333";
      ctx.lineWidth = 2.5;
      ctx.setLineDash(c.line_dash ?? []); // a dashed curve stays dashed, as in the legend (F-3108)
      ctx.stroke();
      ctx.setLineDash([]);
    });
    // a chosen cell or bar is marked by its box, not by lines through it
    const cellMark = kindOf(kindRef.current).cursorMark === "cell" && r?.type === "cross";
    const both = !cellMark && r && r.cursors.length === 2 && r.cursors[0] && r.cursors[1] ? [r.cursors[0], r.cursors[1]] : null;
    if (both) {
      // the range between the two cursors
      const [ax, ay] = toPx(m, both[0].x, both[0].y);
      const [bx, by] = toPx(m, both[1].x, both[1].y);
      ctx.fillStyle = "rgba(0,87,217,0.10)";
      if (r!.type === "vertical") ctx.fillRect(Math.min(ax, bx), ct, Math.abs(bx - ax), h);
      else if (r!.type === "horizontal") ctx.fillRect(cl, Math.min(ay, by), w, Math.abs(by - ay));
      else ctx.fillRect(Math.min(ax, bx), Math.min(ay, by), Math.abs(bx - ax), Math.abs(by - ay));
    }
    const edged = (color: string, width: number, path: () => void, dash: number[] = []) => {
      ctx.beginPath();
      path();
      ctx.setLineDash([]);
      ctx.strokeStyle = edge;
      ctx.lineWidth = width + 2;
      ctx.stroke();
      ctx.setLineDash(dash);
      ctx.strokeStyle = color;
      ctx.lineWidth = width;
      ctx.stroke();
      ctx.setLineDash([]);
    };
    const places: ([number, number] | null)[] = (r?.cursors ?? []).map((c) => (c ? (toPx(m, c.x, c.y) as [number, number]) : null));
    r?.cursors.forEach((c, i) => {
      if (!c) return;
      const [x, y] = places[i]!;
      const color = CURSOR_COLORS[i];
      const active = cursorsRef.current.active === i && r.cursors.length === 2;
      if (!cellMark) edged(
        color,
        active ? 2 : 1.25,
        () => {
          if (r.type !== "horizontal") {
            ctx.moveTo(x, ct);
            ctx.lineTo(x, ct + h);
          }
          if (r.type !== "vertical") {
            ctx.moveTo(cl, y);
            ctx.lineTo(cl + w, y);
          }
        },
        r.type === "cross" ? [5, 4] : [],
      );
      if (c.cell && r.type === "cross") {
        const [ax, ay] = toPx(m, c.cell[0], c.cell[1]);
        const [bx, by] = toPx(m, c.cell[2], c.cell[3]);
        if (cellMark || (Math.abs(bx - ax) > 8 && Math.abs(by - ay) > 8)) edged(color, cellMark ? 2 : 1.25, () => ctx.rect(Math.min(ax, bx), Math.min(ay, by), Math.abs(bx - ax), Math.abs(by - ay)));
      }
      if (!cellMark && (r.type !== "horizontal" || kindRef.current === "heatmap")) edged(color, 2, () => ctx.arc(x, y, 6, 0, 2 * Math.PI));
    });
    // where a vertical or horizontal cursor meets each trace
    r?.cursors.forEach((c) =>
      c?.points?.forEach((p) => {
        const [x, y] = toPx(m, p.x, p.y);
        ctx.beginPath();
        ctx.arc(x, y, 3.5, 0, 2 * Math.PI);
        ctx.fillStyle = p.color;
        ctx.fill();
        ctx.lineWidth = 1.5;
        ctx.strokeStyle = edge;
        ctx.stroke();
      }),
    );
    // the numbers: small badges, placed so they are never on top of each other
    const badges = labelPlaces(places, [l, t, w, h], r?.type ?? "cross");
    for (const b of badges) {
      ctx.beginPath();
      ctx.roundRect(b.x - b.w / 2, b.y - b.h / 2, b.w, b.h, b.h / 2);
      ctx.fillStyle = edge;
      ctx.lineWidth = 3;
      ctx.strokeStyle = edge;
      ctx.stroke();
      b.cursors.forEach((n, k) => {
        const part = b.w / b.cursors.length;
        ctx.save();
        ctx.beginPath();
        ctx.roundRect(b.x - b.w / 2, b.y - b.h / 2, b.w, b.h, b.h / 2);
        ctx.clip();
        ctx.fillStyle = CURSOR_COLORS[n];
        ctx.fillRect(b.x - b.w / 2 + k * part, b.y - b.h / 2, part, b.h);
        ctx.fillStyle = "#fff";
        ctx.font = "bold 11px system-ui, sans-serif";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(String(n + 1), b.x - b.w / 2 + (k + 0.5) * part, b.y + 0.5);
        ctx.restore();
      });
    }
    c.dataset.badges = JSON.stringify(badges);
    ctx.restore();
    const b = box.current;
    if (b) {
      ctx.strokeStyle = "#1f5fbf";
      ctx.fillStyle = "rgba(31,95,191,0.12)";
      ctx.lineWidth = 1;
      const x = Math.min(b.x0, b.x1), y = Math.min(b.y0, b.y1);
      ctx.fillRect(x, y, Math.abs(b.x1 - b.x0), Math.abs(b.y1 - b.y0));
      ctx.strokeRect(x + 0.5, y + 0.5, Math.abs(b.x1 - b.x0), Math.abs(b.y1 - b.y0));
    }
    const sides = frame.current?.meta.sides;
    if (sides) paintSides(topCut.current, rightCut.current, m, sides, readingRef.current);
    else paintCuts(topCut.current, rightCut.current, m, readingRef.current, analysisDrawn.current, resultsDrawn.current);
  }, [current]);

  const paint = useCallback(() => {
    const c = picture.current, f = frame.current, src = frameCanvas.current;
    if (!c || !f || !src) return;
    const ctx = c.getContext("2d")!;
    if (c.width !== f.meta.width || c.height !== f.meta.height) {
      c.width = f.meta.width;
      c.height = f.meta.height;
    }
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.drawImage(src, 0, 0);
    paintOverlay();
  }, [paintOverlay]);

  // A picture of another size: its strips (cuts, histograms) get their new size from `meta` in
  // this render, so they are painted again now, at that size (painted before, they kept the old
  // bitmap: 338 px shown in 218 px, 16.37).
  useLayoutEffect(() => {
    paintOverlay();
  }, [meta?.plot?.[2], meta?.plot?.[3], paintOverlay]); // eslint-disable-line react-hooks/exhaustive-deps

  // ---- asking for pictures: one at a time, always the newest view

  const request = useCallback(() => {
    const sid = session.current, v = wanted.current, sz = sizeRef.current;
    if (inflight.current || !sid || (!v && !showAll.current)) return;
    if (goneRef.current) {
      dirty.current = true; // asked once the file is back
      return;
    }
    inflight.current = true;
    dirty.current = false;
    const all = showAll.current;
    const specAsked = openedSpecKey.current;
    const reset = { ...resetAxes.current };
    const sizeNow = sz ? { width: sz.w, height: sz.h, dpr: window.devicePixelRatio || 1 } : {};
    // null: all of that axis (the server's whole range); so is a range that isn't two numbers (a
    // zoom on a log axis whose view reached 0: F-1506), never sent as it is
    const view = all || !v ? { xlim: null, ylim: null } : { xlim: reset.x || !usableLim(v.xlim) ? null : v.xlim, ylim: reset.y || !usableLim(v.ylim) ? null : v.ylim };
    const askedSize = sz;
    let refused = false; // the server refused this picture: not asked again until something changes (F-1506)
    api
      .exploreRender(sid, {
        ...view,
        ...(v ? moreOf(v) : {}),
        stat: statRef.current,
        format: formatRef.current,
        settings: sentSettings(),
        draft: moving.current,
        data: !resultsDrawn.current?.alone,
        ...sizeNow,
      })
      .then(async (f) => {
        if (session.current !== sid) return;
        // A zoom remembered from before, with operations on: on the data as it is drawn now?
        if (checkOnData.current) {
          checkOnData.current = false;
          const w = wanted.current;
          if (!all && w && !(onData(w.xlim, f.meta.full[0]) && onData(w.ylim, f.meta.full[1]))) {
            showAll.current = true;
            dirty.current = true;
            return; // asked again: all of it
          }
        }
        // What the axes show, compared with the last picture whatever changed (an operation, an
        // equation, another value, a slider step, a complex mode: F-1502, F-1503), by the server's
        // sync keys: each axis' quantity with its stored unit. The numbers drawn are the file's, so
        // another unit prefix (V → mV) changes nothing here: the view and the cursors stay on the
        // same numbers (plan 28a, D1). Another quantity (FFT: time → frequency, normalize): the
        // cursors (at the old numbers) go; following the data, that axis is shown whole; keeping
        // the view (Follow off, 19.13), its numbers stay as they are.
        const was = axesSeen.current, now = f.meta.sync;
        axesSeen.current = now;
        if (was && now && was.x !== undefined && now.x !== undefined && (was.x !== now.x || was.y !== now.y)) {
          const other = { x: was.x !== now.x, y: was.y !== now.y };
          if (cursorsRef.current.at.length) {
            clearCursorsRef.current();
            setNote(`Cursors removed: the ${other.x ? "horizontal" : "vertical"} axis shows another quantity now.`);
          }
          if (!all && followDataRef.current && ((other.x && !reset.x) || (other.y && !reset.y))) {
            resetAxes.current = { x: resetAxes.current.x || other.x, y: resetAxes.current.y || other.y };
            dirty.current = true;
            return; // asked again (finally), with that axis whole
          }
        }
        const whole = { x: !all && view.xlim === null, y: !all && view.ylim === null }; // an axis asked whole
        if (whole.x || whole.y) {
          resetAxes.current = { x: resetAxes.current.x && !reset.x, y: resetAxes.current.y && !reset.y };
          const w = wanted.current;
          wanted.current = { ...(w ? moreOf(w) : {}), xlim: whole.x || !w ? f.meta.xlim : w.xlim, ylim: whole.y || !w ? f.meta.ylim : w.ylim };
        }
        const at = cursorWish.current ?? cursorsRef.current.at;
        if (at.length && cursorsRef.current.on) {
          // the cursors for this picture's view: shown together with it (cuts follow the view)
          await askCursors(at, frameMapping(f.meta)).catch(() => undefined);
          if (session.current !== sid) return;
        }
        frame.current = f;
        frameSpec.current = specAsked;
        refusedSpec.current = null;
        const later = pendingFind.current;
        if (later && !specOnItsWay.current && specAsked === openedSpecKey.current) {
          pendingFind.current = null;
          later.run();
        }
        onShownRef.current?.(versionRef.current);
        // the colour range to hold while the view is kept (19.13): the one drawn while following
        if (followDataRef.current || !heldClim.current) heldClim.current = f.meta.clim_shown ?? null;
        // a 3D plot just chosen: its first picture says the angle to turn from
        if (f.meta.angle && wanted.current && !angleOf(wanted.current)) wanted.current = { ...wanted.current, angle: f.meta.angle };
        if (all && showAll.current) {
          // all the data was asked for: the server said where that is
          showAll.current = false;
          wanted.current = { xlim: f.meta.xlim, ylim: f.meta.ylim, ...(f.meta.angle ? { angle: f.meta.angle } : {}) };
        }
        // (equal axes: the view asked for is kept, not the wider one shown, so a slider moving or a
        // new size never widens it again and again: 16.49)
        onViewRef.current({ xlim: f.meta.xlim, ylim: f.meta.ylim, ...(f.meta.angle ? { angle: f.meta.angle } : {}) });
        onOpsInfoRef.current(f.meta.ops ?? null);
        // null: nothing to share; `shown`: the prefixes the axes show (the colour range's boxes);
        // `labels`: the axes as drawn (what a note names them by)
        onSyncRef.current?.(f.meta.sync?.x !== undefined ? { ...(f.meta.sync as SyncKeys), full: f.meta.full, shown: f.meta.shown, labels: f.meta.labels } : null);
        onCrangeRef.current?.(f.meta.crange ?? null);
        if (f.meta.crange?.state === "working" && !crangeTimer.current) {
          // every slice's colour range is being worked out: the same view again in a moment
          crangeTimer.current = window.setTimeout(() => {
            crangeTimer.current = 0;
            dirty.current = true;
            if (f.meta.crange?.grow) showAll.current = true; // the plot's limits are still growing
            if (session.current === sid) request();
          }, 700);
        }
        if (f.meta.notes?.length) onErrorRef.current(f.meta.notes.join(" "));
        let src = frameCanvas.current;
        if (!src) src = frameCanvas.current = document.createElement("canvas");
        src.width = f.meta.width;
        src.height = f.meta.height;
        const sctx = src.getContext("2d")!;
        if (f.image instanceof ImageData) sctx.putImageData(f.image, 0, 0);
        else sctx.drawImage(f.image, 0, 0);
        // the cuts coming or going: strips, box and picture change in one frame (see the cuts' effect)
        const change = cutsChange.current;
        if (change && Math.abs(f.meta.width / f.meta.dpr - change.w) <= 1 && Math.abs(f.meta.height / f.meta.dpr - change.h) <= 1) {
          window.clearTimeout(change.timer);
          cutsChange.current = null;
          drawnFor.current = askedSize ?? { w: f.meta.width / f.meta.dpr, h: f.meta.height / f.meta.dpr };
          flushSync(() => {
            setShownCuts(change.want);
            setMeta(f.meta);
          });
        }
        // the new size and place (meta) in the same frame as the new picture: set after it, the
        // picture showed for a frame at the old one's size (a third jump after a layout change)
        drawnFor.current = askedSize ?? { w: f.meta.width / f.meta.dpr, h: f.meta.height / f.meta.dpr };
        flushSync(() => setMeta(f.meta));
        paint();
        setError(null);
        setAsk(null);
        setStatus("");
        const ms = f.meta.ms;
        setTiming(
          `server ${ms.total ?? "?"} ms (reduce ${ms.reduce} · draw ${ms.draw} · encode ${ms.encode} · waited ${ms.wait}) · ` +
            `asked → shown ${Math.round(f.roundTripMs)} ms · ${f.meta.width}×${f.meta.height} px`,
        );
      })
      .catch((e) => {
        if (e instanceof ApiError && e.status === 409 && e.plugin?.failure === "stopped" && dirty.current) return; // a newer picture stopped a plugin's step of this one: the newer is asked (below)
        if (e instanceof ApiError && e.status === 404) {
          if (session.current === sid) reopenOnce(); // the picture is asked for again once it is open
          // the old session's answer, come after the reopening: the new session's own request was
          // held back by this one (one at a time), so it is asked now (below)
          else dirty.current = true;
          return;
        }
        // refused: the message stays and nothing is asked again by itself (asked again, the same
        // view and settings were refused again, hundreds of times a second: F-1506); the next
        // change the user makes asks anew. The view kept is what was last shown.
        refused = true;
        if (wanted.current) {
          showAll.current = false;
          resetAxes.current = { x: false, y: false };
        }
        const q = memoryAsk(e, (permit) => {
          if (permit) api.permitOnce(sid);
          dirty.current = true;
          request();
        });
        if (specAsked === openedSpecKey.current && !specOnItsWay.current) {
          refusedSpec.current = specAsked;
          if (!q) dropFind(CANT_DRAW); // (asked first: a Max waits for the answer)
        }
        if (q) setAsk(q);
        else setError(e);
        setStatus("");
      })
      .finally(() => {
        inflight.current = false;
        if (session.current !== sid) {
          if (session.current && dirty.current) request(); // reopened meanwhile: on the new session
          return;
        }
        if (refused && wanted.current === v && sizeRef.current === askedSize && !dirty.current) return;
        const f = frame.current, sz = sizeRef.current, w = wanted.current;
        const stale =
          f &&
          (!same(w && { xlim: w.xlim, ylim: w.ylim }, f.meta.equal && f.meta.asked ? { xlim: f.meta.asked[0], ylim: f.meta.asked[1] } : { xlim: f.meta.xlim, ylim: f.meta.ylim }) ||
            !sameAngle(angleOf(w), f.meta.angle) ||
            (sz && Math.abs(f.meta.width / f.meta.dpr - sz.w) > 1) ||
            (f.meta.draft && !moving.current)); // a draft, and the mouse rests: the sharp picture
        if (session.current === sid && (wanted.current || showAll.current) && (stale || dirty.current || showAll.current)) request();
      });
  }, [paint, dropFind]);

  // ---- cursors: asked for, snapped by the server, drawn when the answer is here

  /** Ask for these cursor positions as seen in view `m`; the answer is what is drawn. */
  const askCursors = useCallback((at: CursorAsk[], m: Mapping): Promise<void> => {
    const sid = session.current, st = cursorsRef.current, gone = cursorsGone.current;
    // a plot type without cursors (3D bars: a click reads a bar, F-611): nothing to ask for
    if (!sid || !at.length || !kindOf(kindRef.current).cursorTypes.length) return Promise.resolve();
    const cuts = st.cuts && !!kindOf(kindRef.current).strips;
    const n = ++cursorAsks.current.asked;
    return onSession(sid, (id) =>
      api.exploreCursors(id, { cursors: at, type: st.type, xlim: m.view.xlim, ylim: m.view.ylim, width: m.plot[2], height: m.plot[3], cuts, every: st.every !== false, at_line: st.at_line ?? "interpolated", together: !!st.together }),
    )
      .then(([used, a]) => {
        if (session.current !== used || cursorsGone.current !== gone || n < cursorAsks.current.shown) return;
        cursorAsks.current.shown = n;
        readingRef.current = a;
        setReading(a);
        onReadingRef.current(a);
        const snapped = a.cursors.filter((c): c is CursorRead => !!c).map(askOf);
        answered.current = cursorsKey(st.type, snapped, st.cuts, st.on, st.every, st.at_line);
        // remembered where they are now (compared with what is remembered, not with what was asked: a
        // move to an exact point, as Max makes, is a change too)
        if (cursorsKey(st.type, cursorsRef.current.at, st.cuts, st.on, st.every, st.at_line) !== answered.current) {
          // at once, not at the next render: a picture on its way asks for the cursors it finds here
          cursorsRef.current = { ...cursorsRef.current, at: snapped, active: Math.min(cursorsRef.current.active, Math.max(snapped.length - 1, 0)) as 0 | 1 };
          onCursorsRef.current(cursorsRef.current);
        }
      });
  }, []);

  /** Move the cursors (newest wins: while one answer is on its way, only the latest wish waits). */
  const moveCursors = useCallback(
    (at: CursorAsk[]) => {
      cursorNext.current = cursorWish.current = at;
      const pump = () => {
        const m = current();
        if (cursorBusy.current || !cursorNext.current || !m) return;
        const next = cursorNext.current;
        cursorNext.current = null;
        cursorBusy.current = true;
        askCursors(next, m)
          .then(() => paintOverlay())
          // the plot is still shown: the cursor's own trouble, said where its numbers go (F-1204)
          .catch((e) => setNote(`The cursor couldn't be placed: ${e instanceof Error ? e.message : String(e)}`))
          .finally(() => {
            if (cursorWish.current === next) cursorWish.current = null; // there (or it couldn't be)
            cursorBusy.current = false;
            pump();
          });
      };
      pump();
    },
    [askCursors, current, paintOverlay],
  );

  const clearCursors = useCallback(() => {
    cursorsGone.current++;
    cursorNext.current = cursorWish.current = null;
    readingRef.current = null;
    answered.current = cursorsKey(cursorsRef.current.type, [], cursorsRef.current.cuts, cursorsRef.current.on, cursorsRef.current.every, cursorsRef.current.at_line);
    setReading(null);
    onReadingRef.current(null);
    // at once, not at the next render: a picture on its way asks for the cursors it finds here
    cursorsRef.current = { ...cursorsRef.current, at: [], active: 0 };
    onCursorsRef.current(cursorsRef.current);
    paintOverlay();
  }, [paintOverlay]);
  clearCursorsRef.current = clearCursors;

  // Pointing at a dot on a cursor line names its trace and the number read there; at an axis, what the
  // mouse does there.
  useEffect(() => {
    const c = overlay.current;
    if (!c) return;
    const move = (e: globalThis.MouseEvent) => {
      const m = current(), r = readingRef.current;
      const box = c.getBoundingClientRect();
      let text = "";
      for (const cur of r?.cursors ?? []) {
        for (const p of (m && cur?.points) || []) {
          const [x, y] = toPx(m!, p.x, p.y);
          const s = shownScale.current;
          if (Math.hypot(x - (e.clientX - box.left) / s.x, y - (e.clientY - box.top) / s.y) > 6) continue;
          const row = cur!.table?.rows.find((q) => q.trace === p.trace);
          text = row ? `${p.label}: ${si(row.value, row.unit ?? cur!.table!.unit)}` : `${p.label}: ${si(p.x, cur!.crossings?.x_unit ?? "")}`;
        }
      }
      const s = shownScale.current;
      if (!text && m && kindOf(kindRef.current).axes !== "3d" && axisAt(m, (e.clientX - box.left) / s.x, (e.clientY - box.top) / s.y, !!frame.current?.meta.right)) text = AXIS_TIP;
      if (c.title !== text) c.title = text;
    };
    c.addEventListener("mousemove", move);
    return () => c.removeEventListener("mousemove", move);
  }, [current]);

  // A view that ends (another plot, back to the map) takes its read-outs with it.
  useEffect(() => () => onReadingRef.current(null), []);

  // Cursors set elsewhere (remembered, typed, another type, cuts or cursors on or off): ask for
  // them. Off: hidden, but kept, so they come back as they were.
  const cursorsNow = cursorsKey(cursors.type, cursors.at, cursors.cuts, cursors.on, cursors.every, cursors.at_line);
  const haveFrame = !!meta;
  useEffect(() => {
    if (!haveFrame || cursorsNow === answered.current) return;
    const st = cursorsRef.current;
    if (!st.on) {
      cursorsGone.current++;
      cursorNext.current = cursorWish.current = null;
      readingRef.current = null;
      answered.current = cursorsNow;
      setReading(null);
      onReadingRef.current(null);
      paintOverlay();
      return;
    }
    if (!st.at.length) {
      if (readingRef.current) clearCursors();
      return;
    }
    moveCursors(cursorsRef.current.at);
  }, [cursorsNow, haveFrame, moveCursors, clearCursors, paintOverlay]);

  /** The user is zooming or panning: drafts until the mouse rests for a moment. */
  const markMoving = useCallback(() => {
    moving.current = true;
    window.clearTimeout(restTimer.current);
    restTimer.current = window.setTimeout(() => {
      moving.current = false;
      dirty.current = true;
      request();
    }, 150);
  }, [request]);
  useEffect(() => () => window.clearTimeout(restTimer.current), []);

  /** Show this view, or all the data (null). */
  const showView = useCallback(
    (v: View | null) => {
      const full = frame.current?.meta.full, start = frame.current?.meta.default_angle;
      wanted.current = v ?? (full ? { xlim: full[0], ylim: full[1], ...(start ? { angle: start } : {}) } : null);
      if (start) {
        picked.current = null;
        paintOverlay();
      }
      paint();
      request();
    },
    [paint, request, paintOverlay],
  );
  /** The user shows this view (or all the data): panels that follow this one are told. A zoom
   * of the user's own turns Follow the data off; showing everything leaves it as it was, unless
   * `follow` (a double-click on Reset view) turns it on (20.14). */
  const setView = useCallback(
    (v: View | null, follow = false) => {
      if (v === null) heldClim.current = null; // all of the data: its own colour range too
      showView(v);
      onUserViewRef.current?.(v);
      if (v !== null && followDataRef.current) onFollowDataRef.current(false);
      if (v === null && follow && !followDataRef.current) onFollowDataRef.current(true);
    },
    [showView],
  );

  // Another panel's zoom (synchronized panels): shown here as if moved here, never echoed back.
  const followSeq = follow?.seq;
  useEffect(() => {
    const f = followRef.current, full = frame.current?.meta.full;
    const v = f?.all && full ? { xlim: full[0], ylim: full[1] } : wanted.current;
    if (!f || !v) return;
    markMoving(); // drafts while the other panel moves, the sharp picture when it rests
    showView({ xlim: f.xlim ?? v.xlim, ylim: f.ylim ?? v.ylim });
  }, [followSeq, showView, markMoving]);

  // The box as laid out now, read before the screen is painted (a layout that changes with the
  // picture, as the cuts coming or going, is never shown with the box of the frame before)
  useLayoutEffect(() => {
    const el = host.current;
    if (!el) return;
    const w = el.clientWidth, h = el.clientHeight;
    setHostBox((old) => (old && old.w === w && old.h === h ? old : { w, h }));
  });

  // ---- the session: opened for this file, plot settings and panel size; closed when they change

  useEffect(() => {
    const el = host.current;
    if (!el) return;
    let timer = 0;
    // The size now, and again (settled for a moment) whenever the panel is resized; the server
    // then draws the same view at the new size.
    const measure = () =>
      setSize((old) => {
        const w = el.clientWidth, h = el.clientHeight;
        return old && old.w === w && old.h === h ? old : { w, h };
      });
    const boxNow = () =>
      setHostBox((old) => {
        const w = el.clientWidth, h = el.clientHeight;
        return old && old.w === w && old.h === h ? old : { w, h };
      });
    // The first size is measured once the layout has settled, so the first session is opened for
    // the final size. Later, a change after a quiet moment (a side bar shown or hidden, another
    // Inspector tab) is measured at once, so the picture for the new room comes as soon as it can
    // (waiting 250 ms first left the old picture in the new room that much longer); while the size
    // keeps changing (a window or a divider dragged) it is measured again once it settles.
    const settled = () => {
      timer = 0;
      measure();
    };
    const later = () => {
      boxNow();
      if (!timer) measure();
      window.clearTimeout(timer);
      timer = window.setTimeout(settled, 250);
    };
    boxNow();
    timer = window.setTimeout(settled, 250);
    const ro = new ResizeObserver(later);
    ro.observe(el);
    return () => {
      ro.disconnect();
      window.clearTimeout(timer);
    };
  }, []);

  // Cuts on or off: the strips take room from the plot. The picture for the new room is asked for at
  // once and the old layout stays until it is here, so everything changes together (not the strips
  // first, the picture half a second later). A picture that takes long doesn't hold it up.
  const firstValueNow = info.values.find((v) => v.name === (spec.values ?? [])[0]) ?? info.values.find((v) => v.shape.length > 0);
  const kindOfPanel = opened?.kind ?? spec.kind ?? (firstValueNow && firstValueNow.shape.filter((n) => n > 1).length >= 2 ? "heatmap" : "curve");
  const kindRow = useKindOf(kindOfPanel); // (drawn again when the server's row of a plugin's type arrives)
  const stripsNow = meta?.strips !== undefined && opened?.kind === kindOfPanel ? meta.strips : kindOf(kindOfPanel).strips;
  // a short panel (six panels at 960 × 800: F-1510): the strips would leave the plot no room, so
  // they are left out, and the line under the toolbar says so
  const [stageH, setStageH] = useState(0);
  useEffect(() => {
    const el = stage.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setStageH(el.clientHeight));
    ro.observe(el);
    setStageH(el.clientHeight);
    return () => ro.disconnect();
  }, []);
  const noRoomForStrips = stageH > 0 && stageH < STRIPS_NEED_PX;
  // the cuts are through the cursors: until there is one, their room is the plot's (F-3105); histograms need none
  const stripsAsked = !!stripsNow && cursors.cuts && (stripsNow === "histograms" || (cursors.on && cursors.at.length > 0));
  const wantCuts = stripsAsked && !noRoomForStrips;
  const [shownCuts, setShownCuts] = useState(wantCuts);
  const cutsChange = useRef<{ want: boolean; w: number; h: number; timer: number } | null>(null);
  const cutsKind = useRef(kindOfPanel);
  useLayoutEffect(() => {
    const sameKind = cutsKind.current === kindOfPanel;
    cutsKind.current = kindOfPanel;
    const waiting = cutsChange.current;
    if (waiting) {
      window.clearTimeout(waiting.timer);
      cutsChange.current = null;
    }
    const box = stage.current, plot = host.current;
    if (wantCuts === shownCuts) {
      if (waiting && plot) setSize({ w: plot.clientWidth, h: plot.clientHeight }); // changed back meanwhile
      return;
    }
    if (!sameKind || !frame.current || !box) {
      setShownCuts(wantCuts);
      return;
    }
    // the strips' sizes, as in styles.css (.explore-tab .explore-stage.with-cuts)
    const W = box.clientWidth, H = box.clientHeight;
    const w = wantCuts ? W - Math.min(96, 0.22 * W) : W;
    const h = wantCuts ? H - Math.min(96, Math.max(36, 0.22 * H)) : H;
    const timer = window.setTimeout(() => {
      cutsChange.current = null;
      setShownCuts(wantCuts);
    }, 1000);
    cutsChange.current = { want: wantCuts, w: Math.round(w), h: Math.round(h), timer };
    setSize({ w: Math.round(w), h: Math.round(h) });
  }, [wantCuts, shownCuts, kindOfPanel]);
  useEffect(() => () => window.clearTimeout(cutsChange.current?.timer), []);

  const specKey = JSON.stringify(spec);
  const openedSpecKey = useRef<string | null>(null); // the plot settings the session shows
  // one settings request at a time (newest wins): quick slider steps answered out of order left
  // the page, and the session, at the step before the last (macOS CI)
  const specOnItsWay = useRef(false);
  const specKeyRef = useRef(specKey);
  specKeyRef.current = specKey;
  const everOpened = useRef(false); // a session was opened here before (a new version of the file now)
  const [opens, setOpens] = useState(0); // a session opened: plot settings changed meanwhile are sent then
  const [openKey, setOpenKey] = useState(0); // open the file again (a new version the session can't add itself)
  const openedVersion = useRef<string | null>(null); // the file's version the session holds
  const openFailed = useRef(false); // the last opening was refused: other plot settings open it again
  // No value is ticked (plan 45): the plot is empty, nothing is asked of the server; the next value
  // ticked is sent as any other change. A panel empty from the start is opened then.
  const emptyRef = useRef(empty);
  emptyRef.current = empty;
  const [started, setStarted] = useState(!empty);
  useEffect(() => {
    if (!empty) setStarted(true);
  }, [empty]);
  const haveSize = !!size && size.w >= 50 && size.h >= 50 && started;
  const tooSmall = !!size && !haveSize && started; // measured, and less than a plot needs: said, not "Opening…" for ever (F-1510)
  useEffect(() => {
    const size = sizeRef.current;
    if (!haveSize || !size) return;
    let cancelled = false;
    let sid: string | null = null;
    // A new version of the file: following the data, show all of it (19.14); else keep the view.
    const byVersion = everOpened.current;
    everOpened.current = true;
    const keepView = followDataRef.current && byVersion ? null : wanted.current ?? initialViewRef.current;
    initialViewRef.current = null;
    const open = (quiet = false) => {
      setStatus(quiet ? "Drawing…" : "Opening… (large files take a moment: the data is read and prepared)");
      const s = specRef.current;
      openedSpecKey.current = JSON.stringify(s);
      const asked = versionRef.current;
      api
        .exploreOpen(info.path, s, size.w, size.h, window.devicePixelRatio || 1)
        .then((o) => {
          if (cancelled) {
            api.exploreClose(o.session).catch(() => {});
            return;
          }
          sid = o.session;
          session.current = o.session;
          openedVersion.current = asked;
          reopened.current?.(o.session); // requests that found the old session closed go on with this one
          reopened.current = null;
          setOpens((k) => k + 1);
          setOpened(o);
          resolvedRef.current = { ...o.spec, kind: o.kind };
          onOpenedRef.current(o);
          // notes about what is drawn (a variable sweep against its point number …): in the panel, not a red toast
          setPlotNotes(notesOf(o, info.name));
          // the zoom to keep, else all the data as the server finds it (with the view settings applied)
          // (a zoom remembered from before can miss the data as it is drawn now: all of it then)
          // opened again after the server closed it (16.38): the view asked for now, not the first one
          const keepNow = quiet ? wanted.current ?? keepView : keepView;
          // kept as it is when the user keeps the view (Follow off, a new version: 19.13); a zoom
          // remembered from before that misses the data shows all of it
          const exact = byVersion && !followDataRef.current;
          // `o.full` is the stored data's range: with operations or equations on, the first
          // picture says where the data shown is (F-1513: a zoom made after an operation)
          const later = !exact && changesNumbers(settingsRef.current);
          const usable = keepNow && (exact || later || (onData(keepNow.xlim, o.full[0]) && onData(keepNow.ylim, o.full[1]))) ? keepNow : null;
          checkOnData.current = !!usable && later;
          wanted.current = usable;
          showAll.current = !usable;
          request();
        })
        .catch((e) => {
          reopened.current?.(null);
          reopened.current = null;
          if (!cancelled) {
            const msg = e instanceof Error ? e.message : String(e);
            const q = memoryAsk(e, (permit) => {
              if (permit) api.permitOnce(info.path);
              open();
            });
            if (q) setAsk(q);
            else setError(e);
            setStatus("");
            openFailed.current = !q;
            if (!q) onFailedRef.current?.(msg);
            onShownRef.current?.(versionRef.current); // nothing to wait for
          }
        });
    };
    reopen.current = open;
    open();
    return () => {
      cancelled = true;
      session.current = null;
      frame.current = null;
      frameSpec.current = null;
      refusedSpec.current = null;
      dropFind("the file was opened again before its picture came.");
      if (sid) api.exploreClose(sid).catch(() => {});
    };
    // The view (zoom) is kept when the file is read again (a new version the session couldn't add).
  }, [info.path, openKey, haveSize, request, dropFind]);

  // A plugin turned on or off: a panel of a plugin's plot type is opened again, so off says so and on
  // brings it back (F-3202). The first reading of the plugins (from revision -1) changes nothing.
  const { revision: pluginRevision, on: pluginsOn, all: pluginsAll } = usePlugins();
  // (asked for, or as last shown, or the saved view's)
  const typeShown = spec.kind && spec.kind !== "auto" ? spec.kind : (opened?.kind ?? info.plot?.kind);
  const typeOf = typeShown?.includes(":") ? typeShown.split(":")[0] : null;
  const offPlugin = typeOf && !pluginsOn.some((p) => p.id === typeOf) ? pluginsAll.find((p) => p.id === typeOf) : undefined;
  const drawnRevision = useRef(pluginRevision);
  useEffect(() => {
    const was = drawnRevision.current;
    drawnRevision.current = pluginRevision;
    if (was < 0 || was === pluginRevision) return;
    if (![specRef.current.kind, resolvedRef.current?.kind].some((k) => k?.includes(":"))) return;
    openFailed.current = false;
    setError(null);
    setOpenKey((k) => k + 1);
  }, [pluginRevision]);

  // A new version of a file being measured (19.15): the session adds only the new rows and the
  // picture is drawn again (following the data: all of it; else the view stays); when it can't
  // (a summary, operations, an axis group, another change), the file is opened again.
  useEffect(() => {
    const sid = session.current;
    if (!sid || openedVersion.current === null || version === openedVersion.current) return;
    if (!version) {
      setOpenKey((k) => k + 1);
      return;
    }
    let live = true;
    api
      .exploreExtend(sid, version)
      .then((r) => {
        if (!live || session.current !== sid) return;
        if (!r.extended) {
          setOpenKey((k) => k + 1);
          return;
        }
        openedVersion.current = version;
        setOpened((o) => (o ? { ...o, full: r.full } : o));
        if (followDataRef.current) {
          wanted.current = null;
          showAll.current = true;
        }
        request();
      })
      .catch(() => live && setOpenKey((k) => k + 1));
    return () => {
      live = false;
    };
  }, [version, opens, request]);

  // Other plot settings: the same session draws them. Moving a slider keeps the zoom; anything
  // else (another value, kind, axis, complex mode) starts from the whole data. Settings changed
  // while the session was being opened are sent once it is open.
  useEffect(() => {
    const sid = session.current;
    if (!sid && !empty && openFailed.current && openedSpecKey.current !== specKey) {
      // the file couldn't be opened with the settings before: opened again with these (F-1516)
      openFailed.current = false;
      setError(null);
      setOpenKey((k) => k + 1);
      return;
    }
    if (!sid || empty || openedSpecKey.current === specKey || specOnItsWay.current) return;
    const before = JSON.parse(openedSpecKey.current ?? "{}") as PlotSpec;
    openedSpecKey.current = specKey;
    specOnItsWay.current = true;
    /** The answer came: a newer wish (changed meanwhile) is sent now; true if so (this answer is old). */
    const sendNewer = () => {
      specOnItsWay.current = false;
      if (session.current !== sid || specKeyRef.current === specKey || emptyRef.current) return false;
      setOpens((k) => k + 1); // the effect runs again and sends the newest settings
      return true;
    };
    setStatus("Drawing…");
    api
      .exploreSpec(sid, specRef.current)
      .then((o) => {
        if (session.current !== sid || sendNewer()) return;
        setOpened(o);
        onOpenedRef.current(o);
        if (o.warnings.length) setPlotNotes(notesOf(o, info.name)); // over the panel, not a red toast (plan 30 §3d.1)
        const slicesOnly = onlySlicesDiffer(before, specRef.current);
        if (!slicesOnly) heldClim.current = null; // another plot: its own colour range
        // Another plot type or swapped axes always show all of the data; any other change keeps
        // the view exactly while Follow the data is off (20.14: another value, axis, slider,
        // complex mode, a plot type's own choices); following the data, all of it.
        // (compared as drawn: the resolved spec of the last picture and of this one)
        const was = resolvedRef.current, now = o.spec;
        const swapped = !!was?.x && !!was?.y && was.x !== was.y && was.x === now.y && was.y === now.x;
        const forced = !!was && (was.kind !== o.kind || swapped);
        resolvedRef.current = { ...now, kind: o.kind };
        const keep = !forced && !followDataRef.current && wanted.current;
        const more = wanted.current && kindOf(o.kind).axes === "3d" ? moreOf(wanted.current) : {};       // a 3D plot's angle stays
        if (keep) wanted.current = keep;
        else {
          // all of the data as shown: the server's range after this panel's operations, equations
          // and scales (asked with no limits), never `o.full`, the stored data's range (F-1500)
          wanted.current = { ...more, xlim: o.full[0], ylim: o.full[1] };
          // (a 3D plot has no range to reset, only its angle, which stays: asked as it is)
          showAll.current = kindOf(o.kind).axes !== "3d";
          resetAxes.current = { x: false, y: false };
        }
        dirty.current = true; // the last picture shows the old settings, even where the view is the same
        request();
      })
      .catch((e) => {
        specOnItsWay.current = false;
        if (e instanceof ApiError && e.status === 404 && session.current === sid) {
          reopenOnce(); // opened again with these settings
          return;
        }
        const q = memoryAsk(e, (permit) => {
          if (permit) api.permitOnce(sid);
          openedSpecKey.current = JSON.stringify(before); // sent again (the effect below)
          setOpens((k) => k + 1);
        });
        // refused: what is shown stays, and so do the controls that made it (F-3305: the old value looked
        // chosen over "This plot can't be shown", until the plot type was changed)
        if (!q && e instanceof ApiError && e.status === 400 && session.current === sid && frame.current && specKeyRef.current === specKey) {
          openedSpecKey.current = JSON.stringify(before);
          if (onRefusedRef.current?.(e.message)) {
            setStatus("");
            return;
          }
          openedSpecKey.current = specKey;
        }
        if (!q) dropFind(CANT_DRAW);
        if (q) setAsk(q);
        else setError(e);
        setStatus("");
      });
  }, [specKey, request, opens, reopenOnce, dropFind]);

  // Other view settings (chosen traces, colours, scales): the same session draws them. A new
  // x or y scale shows all the data (the old limits may not exist on a log axis).
  const settingsKey = JSON.stringify(settings);
  const shownSettings = useRef(settingsKey);
  useEffect(() => {
    if (shownSettings.current === settingsKey) return;
    const before = JSON.parse(shownSettings.current) as ViewSettings;
    shownSettings.current = settingsKey;
    if ((before.xscale ?? "linear") !== (settings.xscale ?? "linear") || (before.yscale ?? "linear") !== (settings.yscale ?? "linear"))
      showAll.current = true;
    // following the data: every change (operations, equations, traces …) shows all of the new data (19.13)
    if (followDataRef.current) showAll.current = true;
    // a new equation for x or y: that axis measures something else now
    // other operations or equations: other numbers, so the colour range held for the old ones
    // goes (F-1206: a zoomed map kept the stored numbers' range: one flat colour)
    const otherNumbers = JSON.stringify(numberSettings(before)) !== JSON.stringify(numberSettings(settings));
    if (otherNumbers) heldClim.current = null;
    // a plugin's step of the picture being drawn: stopped, so the newer one comes soon (plan 30, 3a)
    if (otherNumbers && inflight.current && session.current && numberSettings(before).ops.some((o) => o.plugin))
      api.exploreStopPlugin(session.current).catch(() => undefined);
    const eb = before.equations ?? {}, ea = settings.equations ?? {};
    const ex = (eb.x ?? "") !== (ea.x ?? ""), ey = (eb.y ?? "") !== (ea.y ?? "");
    if (ex || ey) {
      // that axis shown whole, whatever Follow says (its old limits were in the old numbers, which
      // are almost never right for the new ones: F-1505); the other axis keeps its zoom
      resetAxes.current = { x: resetAxes.current.x || ex, y: resetAxes.current.y || ey };
      if (cursorsRef.current.at.length) clearCursorsRef.current();
    }
    dirty.current = true;
    if (session.current) request();
  }, [settingsKey, settings, request]);

  // A new panel size: the same view, drawn for it.
  useEffect(() => {
    if (session.current) request();
  }, [size, request]);

  // The file is back (F-1609): what was asked meanwhile.
  useEffect(() => {
    if (!gone && dirty.current && session.current) request();
  }, [gone, request]);

  // A new reduction or picture format (or Size of points): the same view again.
  useEffect(() => {
    dirty.current = true;
    if (session.current) request();
  }, [stat, format, redraw, request]);

  // ---- mouse

  const cssPoint = (e: { clientX: number; clientY: number }): [number, number] => {
    const r = overlay.current!.getBoundingClientRect(), s = shownScale.current; // (a stretched picture: plan 41)
    return [(e.clientX - r.left) / s.x, (e.clientY - r.top) / s.y];
  };

  /** The axis under a place of the picture (the 3D plots have none: the mouse turns them). */
  const axisUnder = (m: Mapping, x: number, y: number) => (kindOf(kindRef.current).axes === "3d" ? null : axisAt(m, x, y, !!frame.current?.meta.right));

  useEffect(() => {
    const c = overlay.current;
    if (!c) return;
    const onWheel = (e: WheelEvent) => {
      const m = current();
      if (!m || !wanted.current) return;
      e.preventDefault();
      const angle = angleOf(wanted.current);
      if (angle && kindOf(kindRef.current).axes === "3d") {
        markMoving();
        showView({ ...wanted.current, angle: { ...angle, zoom: held(angle.zoom * Math.exp(-e.deltaY * 0.0015), ZOOM_3D) } });
        return;
      }
      const [px, py] = cssPoint(e);
      const [x, y] = toData(m, px, py);
      const f = Math.exp(e.deltaY * 0.0015);
      const v = wanted.current, axis = axisUnder(m, px, py); // over an axis: only that one
      markMoving();
      setView({
        xlim: axis === "y" || (!axis && e.altKey) ? v.xlim : zoomRange(v.xlim, x, f, m.xscale),
        ylim: axis === "x" || (!axis && e.shiftKey) ? v.ylim : zoomRange(v.ylim, y, f, m.yscale),
      });
    };
    c.addEventListener("wheel", onWheel, { passive: false });
    return () => c.removeEventListener("wheel", onWheel);
  }, [current, setView, showView, markMoving]);

  /** The cursor (index) under the mouse, if any: its mark, or its line for vertical / horizontal. */
  const cursorAt = (x: number, y: number): number | null => {
    const r = readingRef.current, m = current();
    if (!r || !m) return null;
    let best: number | null = null, bestD = GRAB_PX;
    r.cursors.forEach((c, i) => {
      if (!c) return;
      const [cx, cy] = toPx(m, c.x, c.y);
      const d = r.type === "vertical" ? Math.abs(x - cx) : r.type === "horizontal" ? Math.abs(y - cy) : Math.hypot(x - cx, y - cy);
      if (d <= bestD) [best, bestD] = [i, d];
    });
    return best;
  };

  /** Cursor i to the mouse position (snapped by the server; Alt: free). Cursor 2 needs cursor 1. */
  const placeCursor = (i: number, x: number, y: number, free: boolean, keepTrace: boolean) => {
    const m = current();
    if (!m || !cursorsRef.current.on) return; // cursors off: a click does nothing
    const [dx, dy] = toData(m, x, y);
    const r = readingRef.current;
    const now = (r?.cursors ?? []).filter((c): c is CursorRead => !!c).map(askOf);
    const from = dragFrom.current;
    if (from?.length === 2 && cursorsRef.current.together && drag.current === i) {
      // both move: the same shift from where the drag began, stopping at the data's edge
      const [[x0, x1], [y0, y1]] = frame.current?.meta.full ?? [[-Infinity, Infinity], [-Infinity, Infinity]];
      const type = cursorsRef.current.type;
      const sx = type === "horizontal" ? 0 : shiftWithin(dx - from[i].x, x0, x1, from[0].x, from[1].x);
      const sy = type === "vertical" ? 0 : shiftWithin(dy - from[i].y, y0, y1, from[0].y, from[1].y);
      moveCursors(from.map((c) => ({ ...c, x: c.x + sx, y: c.y + sy })));
      return;
    }
    const wish: CursorAsk = { x: dx, y: dy, ...(free ? { free: true } : {}) };
    if (keepTrace && now[i]?.trace !== undefined) wish.trace = now[i].trace;
    const at = now.length ? [...now] : [];
    if (i === 1 && !at.length) i = 0;
    at[i] = wish;
    if (i === 1) onCursorsRef.current({ ...cursorsRef.current, active: 1 });
    else if (at.length < 2) onCursorsRef.current({ ...cursorsRef.current, active: 0 });
    moveCursors(at.slice(0, 2));
  };

  // ---- a map's cuts: a drag (or a click) in the cut above moves a cursor across only (x), in the
  // cut beside it up and down only (y) (plan 28 item 18). Scatter's side histograms move nothing.

  /** The cursors a drag in the cut along `along` can move: none, or which (a vertical line moves
   *  only along x, a horizontal one only along y, a crosshair both). */
  const cutMovable = (along: "x" | "y"): boolean => {
    const r = readingRef.current, st = cursorsRef.current;
    if (!r || !st.on || frame.current?.meta.sides || kindOf(kindRef.current).strips !== "cuts") return false;
    if (!r.cursors.some((c) => !!c)) return false;
    return r.type === "cross" || (r.type === "vertical") === (along === "x");
  };

  /** The mouse's place along a cut (the plot's numbers), and in that cut's pixels. */
  const alongCut = (e: { clientX: number; clientY: number; currentTarget: HTMLCanvasElement }, along: "x" | "y") => {
    const m = current();
    if (!m) return null;
    const rect = e.currentTarget.getBoundingClientRect();
    const lim = along === "x" ? m.view.xlim : m.view.ylim, scale = along === "x" ? m.xscale : m.yscale;
    const len = along === "x" ? rect.width : rect.height;
    const px = along === "x" ? e.clientX - rect.left : rect.bottom - e.clientY; // from the low end
    const a = fwd(scale, lim[0]), b = fwd(scale, lim[1]);
    const toPxAlong = (v: number) => ((fwd(scale, v) - a) / (b - a)) * len;
    return { value: back(scale, a + (px / len) * (b - a)), px, toPxAlong };
  };

  /** Cursor i to `value` along x or y, the other coordinate kept (snapped by the server). With
   *  Move both cursors together, both by the same amount, stopping at the data's edge. */
  const moveAlongCut = (i: number, along: "x" | "y", value: number) => {
    const now = (readingRef.current?.cursors ?? []).filter((c): c is CursorRead => !!c).map((c) => ({ x: c.x, y: c.y }));
    if (!now[i]) return;
    const from = dragFrom.current;
    if (from?.length === 2 && cursorsRef.current.together) {
      const [[x0, x1], [y0, y1]] = frame.current?.meta.full ?? [[-Infinity, Infinity], [-Infinity, Infinity]];
      const [lo, hi] = along === "x" ? [x0, x1] : [y0, y1];
      const s = shiftWithin(value - from[i][along], lo, hi, from[0][along], from[1][along]);
      moveCursors(from.map((c) => ({ x: c.x, y: c.y, [along]: c[along] + s })));
      return;
    }
    now[i] = { ...now[i], [along]: value };
    moveCursors(now.slice(0, 2));
  };

  const cutDrag = useRef<{ i: number; along: "x" | "y" } | null>(null);

  const onCutPointerDown = (along: "x" | "y") => (e: ReactPointerEvent<HTMLCanvasElement>) => {
    if (e.button !== 0 || !cutMovable(along)) return;
    const place = alongCut(e, along), r = readingRef.current;
    if (!place || !r) return;
    // the cursor whose mark in this cut is nearest the mouse
    let i = 0, best = Infinity;
    r.cursors.forEach((c, k) => {
      if (!c) return;
      const d = Math.abs(place.toPxAlong(along === "x" ? c.x : c.y) - place.px);
      if (d < best) [i, best] = [k, d];
    });
    e.currentTarget.setPointerCapture(e.pointerId);
    cutDrag.current = { i, along };
    dragFrom.current = r.cursors.filter((c): c is CursorRead => !!c).map((c) => ({ x: c.x, y: c.y }));
    onCursorsRef.current((cursorsRef.current = { ...cursorsRef.current, active: i as 0 | 1 }));
    moveAlongCut(i, along, place.value); // a click moves it there, as a drag would
  };

  const onCutPointerMove = (along: "x" | "y") => (e: ReactPointerEvent<HTMLCanvasElement>) => {
    const d = cutDrag.current;
    if (d && d.along === along) {
      const place = alongCut(e, along);
      if (place) moveAlongCut(d.i, along, place.value);
      return;
    }
    e.currentTarget.style.cursor = cutMovable(along) ? (along === "x" ? "ew-resize" : "ns-resize") : "";
  };

  const onCutPointerUp = () => {
    cutDrag.current = null;
    dragFrom.current = null;
  };

  const onPointerDown = (e: ReactPointerEvent<HTMLCanvasElement>) => {
    const [x, y] = cssPoint(e);
    (e.target as HTMLCanvasElement).setPointerCapture(e.pointerId);
    (e.target as HTMLCanvasElement).focus({ preventScroll: true });
    setMenu(null);
    const angle = angleOf(wanted.current);
    if (e.button === 0 && angle && kindOf(kindRef.current).axes === "3d") {
      down.current = { x, y };
      turning.current = { x, y, angle, moved: false };
      return;
    }
    if (e.button === 0) {
      const hit = cursorAt(x, y);
      if (hit !== null && !e.shiftKey) {
        drag.current = hit;
        dragFrom.current = (readingRef.current?.cursors ?? []).filter((c): c is CursorRead => !!c).map(askOf);
        // at once, not at the next render: the answer of a drag's move keeps the active one (F-1217)
        onCursorsRef.current((cursorsRef.current = { ...cursorsRef.current, active: hit as 0 | 1 }));
        return;
      }
      down.current = { x, y };
      const m = current(), axis = m && axisUnder(m, x, y);
      if (axis && wanted.current) pan.current = { x, y, view: wanted.current, axis }; // an axis is moved, never a box or a cursor
      else box.current = { x0: x, y0: y, x1: x, y1: y };
    } else if ((e.button === 1 || e.button === 2) && wanted.current) {
      e.preventDefault();
      down.current = { x, y };
      pan.current = { x, y, view: wanted.current };
    }
  };

  const onPointerMove = (e: ReactPointerEvent<HTMLCanvasElement>) => {
    const [x, y] = cssPoint(e);
    const m = current();
    const three = kindOf(kindRef.current).axes === "3d";
    if (three) {
      (e.target as HTMLCanvasElement).style.cursor = "grab";
      const t = turning.current, v = wanted.current;
      if (!t || !v) return;
      if (!t.moved && Math.abs(x - t.x) < 4 && Math.abs(y - t.y) < 4) return; // not a turn yet: a click
      t.moved = true;
      picked.current = null;
      markMoving();
      showView({ ...v, angle: { ...t.angle, azim: withinTurn(t.angle.azim - (x - t.x) * TURN_PER_PX), elev: held(t.angle.elev + (y - t.y) * TURN_PER_PX, [-90, 90]) } });
      paintOverlay();
      return;
    }
    if (m) setMouse(toData(m, x, y));
    if (drag.current !== null) {
      placeCursor(drag.current, x, y, e.altKey, !e.altKey);
      return;
    }
    const axis = m && !box.current && !pan.current && cursorAt(x, y) === null ? axisUnder(m, x, y) : null;
    if (axis) (e.target as HTMLCanvasElement).style.cursor = axis === "x" ? "ew-resize" : "ns-resize";
    else if (!box.current && !pan.current) {
      (e.target as HTMLCanvasElement).style.cursor = cursorAt(x, y) !== null ? (readingRef.current?.type === "vertical" ? "ew-resize" : readingRef.current?.type === "horizontal" ? "ns-resize" : "move") : "";   // "": LBD's own cross, from the style sheet
    }
    if (box.current) {
      box.current = { ...box.current, x1: x, y1: y };
      paintOverlay();
    } else if (pan.current && m) {
      const p = pan.current, [, , w, h] = m.plot;
      const vx = fwd(m.xscale, p.view.xlim[1]) - fwd(m.xscale, p.view.xlim[0]);
      const vy = fwd(m.yscale, p.view.ylim[1]) - fwd(m.yscale, p.view.ylim[0]);
      if (Math.abs(x - p.x) < 3 && Math.abs(y - p.y) < 3) return; // not a pan yet (a right-click?)
      markMoving();
      setView({
        xlim: p.axis === "y" ? p.view.xlim : shiftRange(p.view.xlim, (-(x - p.x) / w) * vx, m.xscale),
        ylim: p.axis === "x" ? p.view.ylim : shiftRange(p.view.ylim, ((y - p.y) / h) * vy, m.yscale),
      });
    }
  };

  const onPointerUp = (e: ReactPointerEvent<HTMLCanvasElement>) => {
    const [x, y] = cssPoint(e);
    const b = box.current, d = down.current, m = current(), p = pan.current;
    const t = turning.current;
    turning.current = null;
    if (t) {
      down.current = null;
      if (!t.moved) pickBar(x, y);
      return;
    }
    box.current = null;
    down.current = null;
    pan.current = null;
    if (drag.current !== null) {
      drag.current = null;
      return;
    }
    if (p && d && Math.abs(x - d.x) < 3 && Math.abs(y - d.y) < 3 && e.button === 2) {
      openMenu(e.clientX, e.clientY, x, y);
      return;
    }
    if (b && d && m && wanted.current) {
      const wx = Math.abs(x - d.x), wy = Math.abs(y - d.y);
      if (wx < 4 && wy < 4) {
        paintOverlay();
        placeCursor(e.shiftKey ? 1 : 0, x, y, e.altKey, false);
        return;
      }
      const [ax, ay] = toData(m, Math.min(d.x, x), Math.max(d.y, y));
      const [bx, by] = toData(m, Math.max(d.x, x), Math.min(d.y, y));
      const v = wanted.current;
      // A flat box zooms one axis only.
      setView({ xlim: wx >= 4 ? [ax, bx] : v.xlim, ylim: wy >= 4 ? [ay, by] : v.ylim });
    }
    paintOverlay();
  };

  /** A double-click on an axis: all of that axis, the other keeps its zoom. Follow the data stays as it is (as
   *  for Reset view). */
  const onAxisDoubleClick = (e: { clientX: number; clientY: number }) => {
    const m = current(), v = wanted.current, full = frame.current?.meta.full;
    const axis = m && axisUnder(m, ...cssPoint(e));
    if (!axis || !v || !full) return;
    const next = axis === "x" ? { ...v, xlim: full[0] } : { ...v, ylim: full[1] };
    resetAxes.current = { ...resetAxes.current, [axis]: true }; // the server says where all of it is
    showView(next);
    onUserViewRef.current?.(next);
  };

  /** A 3D plot: the bar at this place, from the server (no cursor lines: its numbers are in the Cursors tab). */
  const pickBar = (x: number, y: number) => {
    const sid = session.current, dpr = frame.current?.meta.dpr ?? 1;
    if (!sid) return;
    onSession(sid, (id) => api.explorePick(id, x * dpr, y * dpr))
      .then(([used, { pick: p }]) => {
        if (session.current !== used) return;
        picked.current = p ? [p.at[0] / dpr, p.at[1] / dpr] : null;
        const item = (role: "x" | "y", label: string, text: string) => ({ role, name: role, label, unit: "", value: null, text });
        const a: CursorsAnswer | null = p && {
          type: "cross",
          cursors: [{ x: 0, y: 0, free: false, index: p.index, items: [item("y", p.row_label, p.row), item("x", p.column_label, p.column), { role: "z", name: "value", label: p.label, unit: p.unit, value: p.value }] }],
        };
        readingRef.current = a;
        setReading(a);
        onReadingRef.current(a);
        paintOverlay();
      })
      .catch((e) => setError(e));
  };

  // ---- what the Cursors section, the menu and the keys ask for

  const find = useCallback(
    (what: "max" | "min" | "peak", which: 0 | 1 = 0) => {
      const sid = session.current, m = current(), r = readingRef.current;
      if (!sid) return;
      if (!m || specOnItsWay.current || frameSpec.current !== openedSpecKey.current) {
        // the picture of the plot asked for isn't shown yet (another plot type just chosen): its
        // view is what is searched, so this waits for it (the picture before has other axes)
        const name = FIND_NAMES[what];
        if (!specOnItsWay.current && refusedSpec.current !== null && refusedSpec.current === openedSpecKey.current) {
          setNote(`${name} wasn't found: ${CANT_DRAW}`); // the picture was refused already: none comes by itself
          return;
        }
        pendingFind.current = { name, run: () => findRef.current(what, which) };
        return;
      }
      const [c1, c2] = r?.cursors ?? [];
      if (which === 1 && !c1) which = 0; // cursor 2 needs cursor 1
      // by the cursors' shape (cursors.ts `findRange`); cursor 2 (Shift) searches as if it weren't there
      const range = findRange(kindRef.current ?? "", r?.type ?? cursorsRef.current.type, c1 ?? null, which === 0 ? (c2 ?? null) : null);
      const xlim = range.x === "between" ? [Math.min(c1!.x, c2!.x), Math.max(c1!.x, c2!.x)] : (m.view.xlim as number[]);
      const ylim = range.y === "between" ? [Math.min(c1!.y, c2!.y), Math.max(c1!.y, c2!.y)] : (m.view.ylim as number[]);
      onSession(sid, (id) => api.exploreFind(id, what, xlim, ylim, range.trace, range.cuts.length ? { at: range.at!, cuts: range.cuts } : undefined))
        .then(([, p]) => {
          const found = { x: p.x, y: p.y, ...(p.trace !== undefined ? { trace: p.trace } : {}) };
          if (which === 1) {
            moveCursors([askOf(c1!), found]);
            onCursorsRef.current((cursorsRef.current = { ...cursorsRef.current, active: 1 }));
            return;
          }
          const rest = (r?.cursors ?? []).slice(1).filter((c): c is CursorRead => !!c).map(askOf);
          moveCursors([found, ...rest]);
          onCursorsRef.current({ ...cursorsRef.current, active: 0 });
        })
        .catch((e) => setNote(e instanceof Error ? e.message : String(e)));
    },
    [current, moveCursors, onSession],
  );
  const findRef = useRef(find);
  findRef.current = find;

  const saveCut = useCallback(
    (which: "row" | "column" | "trace") => {
      const sid = session.current, c = readingRef.current?.cursors[0];
      if (!sid || !c) return;
      onSession(sid, (id) => api.exploreSaveCut(id, which, c.index, c.trace))
        .then(async ([used, { path }]) => {
          const cut = Math.max(path.lastIndexOf("/"), path.lastIndexOf("\\")) + 1;
          const dir = path.slice(0, cut), name = path.slice(cut);
          const what = which === "trace" ? "this trace" : `this ${which}`;
          try {
            // the system's Save dialog says where; only without one (501) the name is typed below
            const picked = await api.pickSave(info.path, name, "lbd", `Save ${what} as a new file`);
            const where = picked.path;
            if (where === null) return;
            const [, saved] = await onSession(used, (id) => api.exploreSaveCut(id, which, c.index, c.trace, where));
            setNote(`Saved ${saved.path}`);
            return;
          } catch (e) {
            if (!(e instanceof ApiError && e.status === 501)) throw e;
          }
          setConfirm({
            title: `Save ${what} as a new file`,
            text: `The stored data of ${what}, in a new .lbd file in the same folder, with notes on where it came from. ${info.name} is not changed.`,
            action: "Save",
            input: {
              value: name,
              selectEnd: name.length - 4,
              check: (v) => (!v.trim() ? "Give the file a name." : !v.toLowerCase().endsWith(".lbd") ? "The name must end in .lbd." : /[\\/:*?"<>|]/.test(v) ? "A name can't contain \\ / : * ? \" < > |" : null),
            },
            onConfirm: async (v) => {
              const [, saved] = await onSession(used, (id) => api.exploreSaveCut(id, which, c.index, c.trace, dir + v.trim()));
              setNote(`Saved ${saved.path}`);
            },
          });
        })
        .catch((e) => setNote(e instanceof Error ? e.message : String(e)));
    },
    [info.name, info.path, onSession],
  );

  const setAngle = (a: Partial<Angle> | null) => {
    const v = wanted.current, now = angleOf(v), start = frame.current?.meta.default_angle;
    if (!v || !now || !start) return;
    picked.current = null;
    showView({ ...v, angle: a ? { ...now, ...a, azim: withinTurn(a.azim ?? now.azim) } : start });
    paintOverlay();
  };

  actions.current = {
    setAngle,
    find,
    saveCut,
    showCut: (which) => {
      const c = readingRef.current?.cursors[0];
      if (c) onShowCut(which, c);
    },
    typed: (i, axis, stored) => {
      const r = readingRef.current;
      if (!r) return;
      const now = r.cursors.filter((c): c is CursorRead => !!c).map(askOf);
      if (!now[i]) return;
      now[i] = { ...now[i], [axis]: stored, free: false }; // the plot draws the file's numbers (D1)
      if (axis === "y") delete now[i].trace; // another height: the nearest trace there
      moveCursors(now);
    },
    remove: () => {
      const before = cursorsRef.current;
      if (!before.at.length) return;
      clearCursors();
      toast("Cursors removed.", "info", { label: "Undo", onClick: () => onCursorsRef.current(before) });
    },
    removeSecond: () => {
      const c1 = readingRef.current?.cursors[0];
      if (!c1) return;
      moveCursors([askOf(c1)]);
      onCursorsRef.current({ ...cursorsRef.current, active: 0 });
    },
    help: () => setHelp((h) => !h),
    histogram: (st) => (session.current ? onSession(session.current, (id) => api.exploreHistogram(id, st)).then(([, h]) => h) : Promise.resolve(null)),
    calculate: async (what, index) => {
      const sid = session.current, m = current(), r = readingRef.current;
      if (!sid || !m) throw new Error("the plot isn't open yet");
      const [c1, c2] = r?.cursors ?? [];
      const xlim = c1 && c2 ? [Math.min(c1.x, c2.x), Math.max(c1.x, c2.x)] : [...m.view.xlim];
      const [, res] = await onSession(sid, (id) => api.exploreCalculate(id, what, index, xlim, kindRef.current === "curve" ? c1?.trace : undefined));
      return res.value;
    },
    cutSource: (which) => {
      const c = readingRef.current?.cursors[0], s = actions.current?.exportSource();
      if (!c || !s || (which === "trace") !== (s.kind === "curve")) return null;
      return { ...s, cut: { which, index: c.index ?? {}, ...(c.trace !== undefined ? { trace: c.trace } : {}) } };
    },
    exportSource: () => {
      const sid = session.current, m = frame.current?.meta, kind = kindRef.current;
      return sid && kind ? { session: sid, view: m ? { xlim: [...m.xlim], ylim: [...m.ylim] } : null, kind, file: info.path } : null;
    },
    snapshot: (what) => {
      const pic = picture.current;
      if (!pic || !pic.width) return null;
      if (what === "plot" || !stage.current) return { canvases: [pic], area: pic };
      const more = [overlay.current, topCut.current, rightCut.current].filter((c): c is HTMLCanvasElement => !!c);
      return { canvases: [pic, ...more], area: stage.current };
    },
    analysis: {
      call: async <T,>(fn: (session: string) => Promise<T>) => {
        // the plot opening again (its file changed on disk, e.g. after Keep in file): wait for it a little
        for (let waited = 0; !session.current && waited < 10000; waited += 100) await new Promise((ok) => setTimeout(ok, 100));
        const sid = session.current;
        if (!sid) throw new Error("the plot isn't open yet");
        return onSession(sid, fn).then(([, r]) => r);
      },
      context: () => {
        const m = frame.current?.meta, r = readingRef.current;
        const xs = (r?.cursors ?? []).filter((c): c is CursorRead => !!c).map((c) => c.x);
        const c1 = r?.cursors[0];
        return { xlim: m ? ([m.xlim[0], m.xlim[1]] as [number, number]) : null, cursorsX: xs, ...(c1?.trace !== undefined ? { trace: c1.trace } : {}) };
      },
      show: (d) => {
        analysisDrawn.current = d;
        paintOverlay();
      },
      showResults: (d) => {
        const other = !!resultsDrawn.current?.alone !== !!d?.alone;
        resultsDrawn.current = d;
        paintOverlay();
        if (other) {
          dirty.current = true; // the picture again, with or without the data
          request();
        }
      },
    },
  };

  const openMenu = (clientX: number, clientY: number, x: number, y: number) => {
    const r = readingRef.current, c1 = r?.cursors[0];
    const map = kindRef.current === "heatmap";
    const items: MenuEntry[] = [
      { label: "Cursor 1 here", onClick: () => placeCursor(0, x, y, false, false) },
      { label: "Cursor 2 here", onClick: () => placeCursor(1, x, y, false, false), disabled: !c1 },
      "-",
      ...(kindOf(kindRef.current).findButtons
        ? ([
            { label: "Max", onClick: () => find("max") },
            { label: "Min", onClick: () => find("min") },
            { label: "Peak (farthest from the median)", onClick: () => find("peak") },
          ] as MenuEntry[])
        : []),
      { label: "Remove cursors", onClick: clearCursors, disabled: !c1 },
      "-",
      ...(map
        ? ([
            { label: "Show row as curve", onClick: () => c1 && onShowCut("row", c1), disabled: !c1 || !!c1.cuts_why, title: c1?.cuts_why },
            { label: "Show column as curve", onClick: () => c1 && onShowCut("column", c1), disabled: !c1 || !!c1.cuts_why, title: c1?.cuts_why },
            { label: "Save row as .lbd…", onClick: () => saveCut("row"), disabled: !c1 || !!c1.cuts_why, title: c1?.cuts_why },
            { label: "Save column as .lbd…", onClick: () => saveCut("column"), disabled: !c1 || !!c1.cuts_why, title: c1?.cuts_why },
          ] as MenuEntry[])
        : kindRef.current === "curve"
          ? ([{ label: "Save trace as .lbd…", onClick: () => saveCut("trace"), disabled: !c1 }] as MenuEntry[])
          : []),
      "-",
      ...(dataItems ? ([...dataItems(), "-"] as MenuEntry[]) : []),
      { label: "Show everything", onClick: () => setView(null) },
      { label: "Mouse and keys… (?)", onClick: () => setHelp(true) },
    ];
    setMenu({ x: clientX, y: clientY, items });
  };

  const onKeyDown = (e: ReactKeyboardEvent<HTMLCanvasElement>) => {
    const r = readingRef.current, st = cursorsRef.current, m = current();
    const now = (r?.cursors ?? []).filter((c): c is CursorRead => !!c).map(askOf);
    const step = (dx: number, dy: number) => {
      if (!now.length) return;
      const i = Math.min(st.active, now.length - 1);
      // both move along x, and along y on a map (on curves up and down choose the active cursor's trace)
      const both = st.together && now.length === 2 && (kindRef.current === "heatmap" || dy === 0);
      if (both) moveCursors(now.map((c) => ({ ...c, free: false, step: [dx, dy] as [number, number] })));
      else {
        now[i] = { ...now[i], free: false, step: [dx, dy] };
        moveCursors(now);
      }
    };
    const k = e.key;
    // with Ctrl, Alt or ⌘ a key is the browser's (zoom, print, Back: F-1900); Shift is ours
    if (e.ctrlKey || e.altKey || e.metaKey) return;
    // keys every plot has, 3D ones too (F-1908): the keys list, the plot's menu, Esc, K
    if (k === "?") {
      setHelp((h) => !h);
      e.preventDefault();
      return;
    }
    if (k === "ContextMenu" || (k === "F10" && e.shiftKey)) {
      // the plot's menu by keys (F-1907): at cursor 1, else in the middle of the plot
      const mm = current(), box = overlay.current?.getBoundingClientRect();
      if (mm && box) {
        const c1 = r?.cursors[0];
        const [x, y] = c1 && kindOf(kindRef.current).axes !== "3d" ? toPx(mm, c1.x, c1.y) : [mm.plot[0] + mm.plot[2] / 2, mm.plot[1] + mm.plot[3] / 2];
        openMenu(box.left + x * shownScale.current.x, box.top + y * shownScale.current.y, x, y);
      }
      e.preventDefault();
      return;
    }
    const angle = angleOf(wanted.current);
    if (angle && kindOf(kindRef.current).axes === "3d") {
      if (k === "Escape") {
        if (help) setHelp(false);
        else if (picked.current) {
          // the bar read: let go (a click picks one)
          picked.current = null;
          readingRef.current = null;
          setReading(null);
          onReadingRef.current(null);
          paintOverlay();
        } else return;
        e.preventDefault();
        return;
      }
      const by = e.shiftKey ? 15 : 5;
      if (k === "ArrowLeft" || k === "ArrowRight") setAngle({ azim: angle.azim + (k === "ArrowLeft" ? by : -by) });
      else if (k === "ArrowUp" || k === "ArrowDown") setAngle({ elev: held(angle.elev + (k === "ArrowUp" ? by : -by), [-90, 90]) });
      else if (k === "Home" || k === "0") setAngle(null);
      else if (k === "[" || k === "]") onStepSlider(k === "[" ? -1 : 1);
      else return;
      e.preventDefault();
      return;
    }
    if (k === "ArrowLeft" || k === "ArrowRight") step((k === "ArrowLeft" ? -1 : 1) * (e.shiftKey ? 10 : 1), 0);
    else if (k === "ArrowUp" || k === "ArrowDown") step(0, (k === "ArrowUp" ? 1 : -1) * (e.shiftKey ? 10 : 1));
    // the other cursor active: A (Tab moves the focus on, as everywhere: F-1901)
    else if ((k === "a" || k === "A") && now.length === 2) onCursorsRef.current({ ...st, active: st.active === 0 ? 1 : 0 });
    // M, N, P: cursor 1 to the max, min, peak; with Shift cursor 2 (F-1217; it needs cursor 1)
    else if ((k === "m" || k === "M") && kindOf(kindRef.current).findButtons) find("max", e.shiftKey ? 1 : 0);
    else if ((k === "n" || k === "N") && kindOf(kindRef.current).findButtons) find("min", e.shiftKey ? 1 : 0);
    else if ((k === "p" || k === "P") && kindOf(kindRef.current).findButtons) find("peak", e.shiftKey ? 1 : 0);
    else if (k === "[" || k === "]") onStepSlider(k === "[" ? -1 : 1);
    else if ((k === "+" || k === "=" || k === "-" || k === "_") && m && wanted.current) {
      const f = k === "-" || k === "_" ? 1.25 : 0.8, v = wanted.current, c = r?.cursors[0];
      const ax = c ? c.x : back(m.xscale, (fwd(m.xscale, v.xlim[0]) + fwd(m.xscale, v.xlim[1])) / 2);
      const ay = c ? c.y : back(m.yscale, (fwd(m.yscale, v.ylim[0]) + fwd(m.yscale, v.ylim[1])) / 2);
      setView({ xlim: zoomRange(v.xlim, ax, f, m.xscale), ylim: zoomRange(v.ylim, ay, f, m.yscale) });
    } else if (k === "Home" || k === "0") setView(null);
    else if ((k === "c" || k === "C") && stripsNow) onCursorsRef.current({ ...st, cuts: !st.cuts });
    else if (k === "k" || k === "K") onCursorsRef.current({ ...st, on: !st.on });
    else if (k === "Escape") {
      if (box.current) {
        box.current = null;
        down.current = null;
        paintOverlay();
      } else if (help) setHelp(false);
      else if (limitsOpen) setLimitsOpen(false);
      else if (document.querySelector("dialog[open], .context-menu, .popover-open")) return; // closing those, not the cursors
      else if (st.at.length) {
        const before = st;
        clearCursors();
        toast("Cursors removed.", "info", { label: "Undo", onClick: () => onCursorsRef.current(before) });
      }
    } else return;
    e.preventDefault();
  };

  useEffect(() => paintOverlay(), [reading, cursors.active, paintOverlay]);

  // ---- layout

  // A picture drawn for another box than the panel has now (a side bar or the Inspector opened or
  // closed, the window resized): until the new picture comes (0.15 s or so), it is stretched to the
  // new box, across and down apart, so the plot's frame is about where the new picture puts it and
  // the plot changes size once, not moved first and resized later (plan 41; was shrunk, centred:
  // plan 29, 12b). The cursors, cuts and drag area follow it as shown (the same stretch, the
  // mouse's places divided by it). Compared with the box it was asked for, not its own size, so a
  // picture the server drew smaller than asked is never stretched for good.
  const drawnW = meta ? meta.width / meta.dpr : 0, drawnH = meta ? meta.height / meta.dpr : 0;
  const askedBox = drawnFor.current;
  // (a pixel or two, from rounding, isn't stretched)
  const otherBox = !!meta && !!hostBox && !!askedBox && hostBox.w > 0 && hostBox.h > 0 && askedBox.w > 0 && askedBox.h > 0 &&
    (Math.abs(hostBox.w - askedBox.w) > 2 || Math.abs(hostBox.h - askedBox.h) > 2);
  const stretch = otherBox && hostBox && askedBox ? { x: hostBox.w / askedBox.w, y: hostBox.h / askedBox.h } : null;
  shownScale.current = stretch ?? { x: 1, y: 1 };
  const cssSize: CSSProperties = meta
    ? { width: drawnW, height: drawnH, ...(stretch ? { transform: `scale(${stretch.x}, ${stretch.y})`, transformOrigin: "0 0" } : {}) }
    : {};
  const showCuts = shownCuts;
  const plotCss = meta ? meta.plot.map((v, i) => (v / meta.dpr) * (stretch ? (i % 2 === 0 ? stretch.x : stretch.y) : 1)) : null;
  const c1 = reading?.cursors[0] ?? null, c2 = reading?.cursors[1] ?? null;

  return (
    <div className="explore">
      <div className="explore-toolbar">
        {title}
        <span className="spacer" />
        {meta && notApplied(settings.ops, settings.ops_on, meta.ops) > 0 && (
            <button
              className="link ops-not-applied"
              title="Some operations or equations don't run on this plot type: see Processing"
              onClick={() => window.dispatchEvent(new CustomEvent(OPEN_SECTION_EVENT, { detail: "processing" }))}
            >
              ⚠ {notAppliedText(notApplied(settings.ops, settings.ops_on, meta.ops), Object.values(meta.ops?.equations ?? {}).some((q) => q.error))}
            </button>
        )}
        {meta && (
          <span className={"explore-note" + (meta.reduced ? " reduced" : "")} title={meta.reduced
              ? `${meta.note}: more data than pixels, so each pixel shows several stored values. Zoom in to see every one; choose what a pixel shows in Display → Several cells per pixel. Cursors, Max / Min / Peak and the CSV always use the stored values.`
              : `${meta.note}: every stored value has its own pixels.`}>
            {meta.note}
          </span>
        )}
        <button
          className="ib"
          aria-label="Follow the data"
          aria-pressed={followData}
          onClick={() => {
            if (!followData) setView(null, true); // on again: all of the data now
            else onFollowDataRef.current(false);
          }}
          title={
            followData
              ? "Follow the data (on): after a change (an operation, a slider, other traces, new data) all of it is shown. Click to keep the view instead"
              : "Follow the data (off): the view stays as it is when the data changes, to compare before and after. Click to show all of the data again"
          }
        >
          <Icon name="follow" />
        </button>
        <button
          className="ib"
          onClick={() => (kindOf(kindRef.current).axes === "3d" ? setAngle(null) : setView(null))}
          onDoubleClick={() => setView(null, true)}
          aria-label="Reset view"
          title="Reset view: all the data (key 0). Double-click: all the data, and follow it again"
        >
          <Icon name="reset" />
        </button>
        {meta && kindOf(kindOfPanel).axes === "2d" && (
          <button ref={limitsButton} className="ib" aria-label="Limits" aria-expanded={limitsOpen} aria-pressed={limitsOpen} onClick={() => setLimitsOpen((o) => !o)} title="Limits: type the range shown">
            <Icon name="limits" />
          </button>
        )}
        {opened && stripsNow && (
          <button
            className="ib"
            aria-label={stripsNow === "histograms" ? "Histograms" : "Cuts"}
            aria-pressed={cursors.cuts}
            disabled={!cursors.on && stripsNow !== "histograms"}
            onClick={() => onCursorsRef.current({ ...cursorsRef.current, cuts: !cursorsRef.current.cuts })}
            title={stripsNow === "histograms" ? "Histograms of the points in view, beside the plot (key C)" : "Cuts: the rows and columns through the cursors, beside the map once there is a cursor (key C)"}
          >
            <Icon name="cuts" />
          </button>
        )}
        {dataItems && (
          <button
            className="ib"
            aria-haspopup="menu"
            aria-label="Data"
            title="Data: save the numbers shown as CSV, copy or save the picture"
            onClick={(e) => {
              const r = e.currentTarget.getBoundingClientRect();
              setMenu({ x: r.left, y: r.bottom, items: dataItems() });
            }}
          >
            <Icon name="download" />
          </button>
        )}
        <button
          className="ib"
          aria-haspopup="menu"
          aria-label="Panel menu"
          title="More: mouse and keys, panel"
          onClick={(e) => {
            const r = e.currentTarget.getBoundingClientRect();
            setMenu({ x: r.right - 200, y: r.bottom, items: [{ label: "Mouse and keys… (?)", onClick: () => setHelp(true) }, ...(panelItems ? ["-" as const, ...panelItems()] : [])] });
          }}
        >
          <Icon name="more" />
        </button>
        {meta && limitsOpen && (
          // placed on the window, under its button (above it when there's no room): never cut by
          // a short panel's edge (F-1813)
          <div className="explore-float" style={floatUnder(limitsButton.current, 240)}>
          <Popover className="explore-limits" label="Limits" onClose={() => setLimitsOpen(false)} opener={limitsButton}>
            <NumberRange
              label="Horizontal"
              detail={meta.labels?.x}
              value={meta.xlim}
              log={meta.xscale === "log"}
              factor={meta.shown?.x?.factor}
              onChange={(v) => setView({ xlim: [v[0] ?? meta.full[0][0], v[1] ?? meta.full[0][1]], ylim: wanted.current?.ylim ?? meta.ylim })}
            />
            <NumberRange
              label={meta.right ? "Left" : "Vertical"}
              detail={meta.labels?.y}
              value={meta.ylim}
              log={meta.yscale === "log"}
              factor={meta.shown?.y?.factor}
              onChange={(v) => setView({ xlim: wanted.current?.xlim ?? meta.xlim, ylim: [v[0] ?? meta.full[1][0], v[1] ?? meta.full[1][1]] })}
            />
            {meta.right && <RightLimits axis={meta.right} meta={meta} onLeft={(ylim) => setView({ xlim: wanted.current?.xlim ?? meta.xlim, ylim })} />}
          </Popover>
          </div>
        )}
      </div>
      {/* the cursors' numbers: a row per cursor, the panel's full width (the height changes only
          when cursor 2 comes or goes, never while a cursor moves); the full text in the tooltip */}
      <div className={"explore-readout" + (c2 ? " two" : "")} aria-live="polite">
        <div className="readout-row">
          {c1 ? (
            <CursorLine n={1} c={c1} other={c2} />
          ) : !kindRow.cursorTypes.length && kindRow.axes !== "3d" ? null : cursors.on ? (
            active && <span className="muted small">Click the plot to read a stored value.</span>
          ) : (
            <span className="muted small">No cursor type chosen: a click does nothing (choose one in the Cursors tab, or press K).</span>
          )}
          {meta?.data === false && c1 && <span className="muted small">of the data (hidden)</span>}
          {cutHover && <span className="small">{cutHover}</span>}
          {noRoomForStrips && stripsAsked && (
            <span className="muted small" role="status" title="Make the panel taller (a larger window, or fewer panels) to see them">
              {stripsNow === "histograms" ? "Histograms" : "Cuts"} left out: too little room
            </span>
          )}
          {mouse && meta && kindOf(kindOfPanel).axes === "2d" && (
            // beside the cursors' numbers, never over the picture; not read aloud while the mouse moves
            <span className="mouse-at muted small" aria-hidden="true">
              {mouseText(mouse, meta)}
            </span>
          )}
          {note && (
            <span className="small" role="status" title={note}>
              {note}{" "}
              <button className="link" onClick={() => setNote(null)}>
                OK
              </button>
            </span>
          )}
        </div>
        {c2 && (
          <div className="readout-row">
            <CursorLine n={2} c={c2} other={c1} />
            {c1 && (
              <span className="explore-pick small delta" title={between(c1, c2).map((d) => `Δ${d.label} = ${si(d.delta, d.deltaUnit)}, mean ${si(d.mean, d.unit)}`).join(" · ")}>
                {between(c1, c2).map((d) => (
                  <span key={d.role} className="range-part">
                    Δ{d.label} = {si(d.delta, d.deltaUnit)}
                  </span>
                ))}
              </span>
            )}
          </div>
        )}
      </div>
      {ask && (
        <MemoryQuestion
          ask={ask}
          onTry={() => {
            setAsk(null);
            setStatus("Drawing…");
            ask.retry(ask.kind === "memory");
          }}
          onCancel={() => {
            setAsk(null);
            setError(cancelledText(ask));
          }}
        />
      )}
      {meta?.hidden && meta.hidden.length > 0 && !empty && (
        <div className="explore-hidden" role="status">
          {meta.hidden.map((h) => (
            <div key={h}>{h}</div>
          ))}
        </div>
      )}
      <div ref={stage} className={"explore-stage" + (showCuts ? " with-cuts" : "")}>
        <PlotMessages items={plotNotes} scope={notesScope} where={`Explore · ${info.name}`} path={info.path} className="explore-plot-notes" />
        {showCuts && (
          <div className="explore-cut explore-cut-top">
            <canvas
              ref={topCut}
              style={plotCss ? { left: plotCss[0], width: plotCss[2], height: "calc(100% - 6px)" } : {}}
              onMouseMove={(e) => setCutHover(frame.current?.meta.sides ? sideValue(e, "x", current(), frame.current.meta.sides) : cutValue("row", e, "x", current(), reading))}
              onPointerDown={onCutPointerDown("x")}
              onPointerMove={onCutPointerMove("x")}
              onPointerUp={onCutPointerUp}
              onMouseLeave={() => setCutHover(null)}
            />
          </div>
        )}
        {showCuts && <div className="explore-cut-corner" />}
      <div className="explore-host" ref={host}>
        {empty && (
          <div className="explore-nothing" role="status">
            <div className="explore-empty">{NO_VALUE}</div>
          </div>
        )}
        {error && !ask && !empty && (
          <PlotProblem className="explore-error">
            <strong>This plot can't be shown{offPlugin ? `: its plot type is of the plugin ${offPlugin.name}, which is off` : ""}.</strong>
            <span className="small plot-problem-why">{error.charAt(0).toUpperCase() + error.slice(1)}</span>
            {errorCause === "your file" && <ReportIt path={info.path} message={error} />}
            {errorPlugin && <ShowInOutput error={{ plugin: errorPlugin }} />}
            {onOpenInFigure && (
              <div className="error-actions">
                {offPlugin && (
                  <button className="primary" onClick={() => void setPluginOn(offPlugin.id, true).catch((e) => toast((e as Error).message, "error"))}>
                    Turn it on
                  </button>
                )}
                <button onClick={onOpenInFigure} disabled={!!notInFigure(info.path)} title={notInFigure(info.path) ?? undefined}>
                  Open in Figure
                </button>
              </div>
            )}
          </PlotProblem>
        )}
        {tooSmall && !meta && <div className="explore-status muted">Too little room for this plot: make the window larger, or show fewer panels.</div>}
        {status && !tooSmall && !empty && <div className="explore-status muted">{status}</div>}
        {status && <SummaryProgress path={info.path} />}
        {meta && !meta.empty && !status && !tooSmall && !empty && outOfView(meta) && (
          // a kept view (Follow the data off) over other numbers, after an operation: never a blank plot without a word
          <div className="explore-empty out-of-view" role="status">
            The data is outside what is in view.{" "}
            <button className="small" onClick={() => setView(null)}>
              Show all
            </button>
          </div>
        )}
        {meta?.empty && !status && !empty && (
          <div className="explore-empty" role="status">
            {meta.empty}
          </div>
        )}
        <canvas ref={picture} className={"explore-picture " + (opened?.kind ?? "")} style={cssSize} />
        <canvas
          ref={overlay}
          className="explore-overlay"
          width={meta ? Math.round((meta.width / meta.dpr) * (window.devicePixelRatio || 1)) : 0}
          height={meta ? Math.round((meta.height / meta.dpr) * (window.devicePixelRatio || 1)) : 0}
          style={cssSize}
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerUp}
          onDoubleClick={onAxisDoubleClick}
          onPointerLeave={() => setMouse(null)}
          onContextMenu={(e) => e.preventDefault()}
          onKeyDown={onKeyDown}
          tabIndex={0}
          aria-label="Plot: click for a cursor, drag to zoom, ? for all mouse actions and keys"
        />
        {help && (
          // on the window, from the plot's top right, as tall as the window allows (F-1813, F-1215:
          // a short panel showed five rows)
          <div className="explore-float" style={floatOver(host.current)}>
          <Popover className="explore-help" label="Mouse and keys" onClose={() => setHelp(false)}>
            <CloseButton what="the mouse and keys list" onClick={() => setHelp(false)} />
            <table>
              <tbody>
                {HELP.map(([k, v]) => (
                  <tr key={k}>
                    <th>{k}</th>
                    <td>{v}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Popover>
          </div>
        )}
      </div>
        {showCuts && (
          <div className="explore-cut explore-cut-right">
            <canvas
              ref={rightCut}
              style={plotCss ? { top: plotCss[1], height: plotCss[3], width: "calc(100% - 6px)" } : {}}
              onMouseMove={(e) => setCutHover(frame.current?.meta.sides ? sideValue(e, "y", current(), frame.current.meta.sides) : cutValue("column", e, "y", current(), reading))}
              onPointerDown={onCutPointerDown("y")}
              onPointerMove={onCutPointerMove("y")}
              onPointerUp={onCutPointerUp}
              onMouseLeave={() => setCutHover(null)}
            />
          </div>
        )}
      </div>
      {timing && DEBUG && <div className="muted small mono">{timing}</div>}
      {menu && <ContextMenu menu={menu} onClose={() => setMenu(null)} />}
      {confirm && <ConfirmDialog request={confirm} onClose={() => setConfirm(null)} />}
    </div>
  );
}

/** Where a box opened by a button goes on the window: under the button, its right edge at the
 *  button's (above it when less than `room` px are left below). */
function floatUnder(button: HTMLElement | null, room: number): CSSProperties {
  const r = button?.getBoundingClientRect();
  if (!r) return {};
  const right = Math.max(4, window.innerWidth - r.right);
  return window.innerHeight - r.bottom < room && r.top > window.innerHeight - r.bottom
    ? { right, bottom: window.innerHeight - r.top + 2, maxHeight: r.top - 6 }
    : { right, top: r.bottom + 2, maxHeight: window.innerHeight - r.bottom - 6 };
}

/** A box over an element, from its top right, as tall as the window allows below that. */
function floatOver(el: HTMLElement | null): CSSProperties {
  const r = el?.getBoundingClientRect();
  if (!r) return {};
  const top = Math.max(4, Math.min(r.top + 12, window.innerHeight - 220));
  return { right: Math.max(4, window.innerWidth - r.right + 12), top, maxHeight: window.innerHeight - top - 8 };
}

/** "1 operation not applied"; with an equation among them "2 operations or equations not
 *  applied" (F-1512: an equation was counted as an operation). */
function notAppliedText(n: number, equation: boolean): string {
  return `${n} ${n === 1 ? (equation ? "equation" : "operation") : equation ? "operations or equations" : "operations"} not applied`;
}

/** The right-hand axis' limits, typed in its own numbers. Both vertical axes share one picture, so the
 *  left one moves with them (and the other way round), which a line says. */
function RightLimits({ axis, meta, onLeft }: { axis: RightAxis; meta: ExploreFrameMeta; onLeft: (ylim: Lim) => void }) {
  const now = rightLimits(axis, meta.ylim), full = rightLimits(axis, meta.full[1]);
  return (
    <>
      <NumberRange
        label="Right"
        detail={axis.label}
        value={now}
        log={meta.yscale === "log"}
        factor={axis.factor}
        onChange={(v) => onLeft(leftLimits(axis, [v[0] ?? full[0], v[1] ?? full[1]], now, meta.ylim))}
      />
      <span className="muted small">The left and the right axis move together.</span>
    </>
  );
}

/** One cursor's numbers under the plot: its value first, then where it is. */
function CursorLine({ n, c, other }: { n: number; c: CursorRead; other?: CursorRead | null }) {
  const z = item(c, "z") ?? item(c, "y");
  const rest = c.items.filter((i) => i !== z);
  const text = (i: typeof z & object) => readText(i, other); // as many digits as tell the two cursors apart (F-1514)
  const full = `${z ? text(z) : ""} at ${rest.map(text).join(", ")}`;
  return (
    <div className="explore-pick" title={full}>
      <span className="cursor-tag" style={{ color: CURSOR_COLORS[n - 1] }}>
        {n}
      </span>{" "}
      {z && <strong>{text(z)}</strong>} at {rest.map(text).join(", ")}
      {c.free && <span className="muted small"> (free position; the nearest stored value)</span>}
      {c.stored && (
        <span className="muted small">
          {" "}
          (stored: {c.stored.label} = {si(c.stored.value, c.stored.unit)})
        </span>
      )}
    </div>
  );
}

/** The value of a cut under the mouse, as text. */
function cutValue(which: "row" | "column", e: { clientX: number; clientY: number; currentTarget: HTMLCanvasElement }, along: "x" | "y", m: Mapping | null, r: CursorsAnswer | null): string | null {
  const cut = r?.cuts?.[which], cut2 = r?.cuts2?.[which];
  if (!cut || !m || !r || !r.cursors[0]) return null;
  const rect = e.currentTarget.getBoundingClientRect();
  const lim = along === "x" ? m.view.xlim : m.view.ylim, scale = along === "x" ? m.xscale : m.yscale;
  const f = along === "x" ? (e.clientX - rect.left) / rect.width : 1 - (e.clientY - rect.top) / rect.height;
  const at = back(scale, fwd(scale, lim[0]) + f * (fwd(scale, lim[1]) - fwd(scale, lim[0])));
  const nearest = (k: Cut) => {
    let best = -1, d = Infinity;
    k.pos.forEach((p, i) => {
      if (Math.abs(p - at) < d && k.z[i] !== null) [best, d] = [i, Math.abs(p - at)];
    });
    return best;
  };
  const best = nearest(cut);
  if (best < 0) return null;
  const zi = item(r.cursors[0], "z"), ai = item(r.cursors[0], along);
  if (!zi || !ai) return null;
  const value = (k: Cut, i: number) => `${zi.label} = ${si(k.z[i]!, zi.unit)}`;
  // across the rows of a variable sweep each entry has its own place on the other axis
  const other = item(r.cursors[0], along === "x" ? "y" : "x");
  const own = cut.at?.[best];
  const place = `at ${ai.label} = ${si(cut.pos[best], ai.unit)}` + (own !== undefined && other ? `, ${other.label} = ${si(own, other.unit)}` : "");
  const name = along === "x" ? "Row" : "Column";
  if (!cut2) return `${name}: ${value(cut, best)} ${place}`;
  const best2 = nearest(cut2);
  return `${name} 1: ${value(cut, best)} · ${name} 2: ${best2 < 0 ? "empty" : value(cut2, best2)} ${place}`;
}

/** Draw the cuts through the cursors: the rows above the map (along x), the columns beside it
 *  (along y), on exactly the map's axes, in the cursors' colours when there are two. Their value
 *  axis, shared by both, fits the part in view. */
/** What is under the mouse in a strip of histograms: the bin's range and its points. */
function sideValue(e: { clientX: number; clientY: number; currentTarget: HTMLCanvasElement }, along: "x" | "y", m: Mapping | null, sides: Sides): string | null {
  if (!m) return null;
  const rect = e.currentTarget.getBoundingClientRect();
  const lim = along === "x" ? m.view.xlim : m.view.ylim, scale = along === "x" ? m.xscale : m.yscale;
  const f = along === "x" ? (e.clientX - rect.left) / rect.width : 1 - (e.clientY - rect.top) / rect.height;
  const at = back(scale, fwd(scale, lim[0]) + f * (fwd(scale, lim[1]) - fwd(scale, lim[0])));
  const s = sides[along];
  const i = s.edges.findIndex((edge, k) => k + 1 < s.edges.length && at >= edge && at <= s.edges[k + 1]);
  if (i < 0) return null;
  const range = `${s.label} ${si(s.edges[i], s.unit, 4)} to ${si(s.edges[i + 1], s.unit, 4)}`;
  if (s.counts.length === 1) return `${range}: ${s.counts[0][i]} points`;
  return `${range}: ${s.counts.map((c, g) => `${sides.labels[g]} ${c[i]}`).join(", ")} points`;
}

/** The histograms of the points in view, in the strips: on the plot's own axes, counts from 0. One
 *  group as bars, several as outlines in their colours; the highest count is written, as a cut's range. */
function paintSides(top: HTMLCanvasElement | null, right: HTMLCanvasElement | null, m: Mapping, sides: Sides, r: CursorsAnswer | null) {
  const dpr = window.devicePixelRatio || 1;
  const draw = (c: HTMLCanvasElement | null, s: SideBins, along: "x" | "y") => {
    if (!c) return;
    const w = c.clientWidth, h = c.clientHeight;
    if (c.width !== Math.round(w * dpr) || c.height !== Math.round(h * dpr)) {
      c.width = Math.round(w * dpr);
      c.height = Math.round(h * dpr);
    }
    const ctx = c.getContext("2d")!;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    const style = getComputedStyle(c);
    const ink = style.color || "#222";
    ctx.strokeStyle = style.borderColor || "#ccc";
    ctx.lineWidth = 1;
    ctx.strokeRect(0.5, 0.5, w - 1, h - 1);
    const lim = along === "x" ? m.view.xlim : m.view.ylim, scale = along === "x" ? m.xscale : m.yscale;
    const a = fwd(scale, lim[0]), b = fwd(scale, lim[1]);
    const len = along === "x" ? w : h, span = (along === "x" ? h : w) - 6;
    const posPx = (p: number) => ((fwd(scale, p) - a) / (b - a)) * len;
    const most = Math.max(1, ...s.counts.flat());
    const point = (u: number, v: number): [number, number] => (along === "x" ? [u, h - 3 - v] : [3 + v, h - u]);
    ctx.save();
    ctx.beginPath();
    ctx.rect(0, 0, w, h);
    ctx.clip();
    s.counts.forEach((counts, g) => {
      const colour = /^#0{3,6}$/.test(sides.colours[g] ?? "") ? ink : sides.colours[g] ?? ink; // black: the page's ink (dark theme)
      ctx.beginPath();
      ctx.moveTo(...point(posPx(s.edges[0]), 0));
      counts.forEach((n, i) => {
        const v = (n / most) * span;
        ctx.lineTo(...point(posPx(s.edges[i]), v));
        ctx.lineTo(...point(posPx(s.edges[i + 1]), v));
      });
      ctx.lineTo(...point(posPx(s.edges[s.edges.length - 1]), 0));
      if (s.counts.length === 1) {
        ctx.fillStyle = colour;
        ctx.globalAlpha = 0.7;
        ctx.fill();
        ctx.globalAlpha = 1;
      } else {
        ctx.strokeStyle = colour;
        ctx.lineWidth = 1.25;
        ctx.stroke();
      }
    });
    r?.cursors.forEach((cr, i) => {
      if (!cr) return;
      const u = posPx(along === "x" ? cr.x : cr.y);
      ctx.strokeStyle = CURSOR_COLORS[i];
      ctx.setLineDash([4, 3]);
      ctx.beginPath();
      ctx.moveTo(...point(u, -3));
      ctx.lineTo(...point(u, span + 3));
      ctx.stroke();
      ctx.setLineDash([]);
    });
    ctx.restore();
    ctx.fillStyle = ink;
    ctx.font = "10px system-ui, sans-serif";
    if (along === "x") ctx.fillText(String(most), 4, 11);
    else {
      ctx.save();
      ctx.translate(w - 3, h - 4);
      ctx.rotate(-Math.PI / 2);
      ctx.fillText(String(most), 0, 0);
      ctx.restore();
    }
  };
  draw(top, sides.x, "x");
  draw(right, sides.y, "y");
}

function paintCuts(top: HTMLCanvasElement | null, right: HTMLCanvasElement | null, m: Mapping, r: CursorsAnswer | null, analysis: AnalysisDrawn | null = null, results: PanelDrawn | null = null) {
  const dpr = window.devicePixelRatio || 1;
  const draw = (c: HTMLCanvasElement | null, cut: Cut | undefined, cut2: Cut | undefined, along: "x" | "y") => {
    if (!c) return;
    const w = c.clientWidth, h = c.clientHeight;
    if (c.width !== Math.round(w * dpr) || c.height !== Math.round(h * dpr)) {
      c.width = Math.round(w * dpr);
      c.height = Math.round(h * dpr);
    }
    const ctx = c.getContext("2d")!;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    const style = getComputedStyle(c);
    const ink = style.color || "#222";
    ctx.strokeStyle = style.borderColor || "#ccc";
    ctx.lineWidth = 1;
    ctx.strokeRect(0.5, 0.5, w - 1, h - 1);
    if (!cut || !r) return;
    const lim = along === "x" ? m.view.xlim : m.view.ylim, scale = along === "x" ? m.xscale : m.yscale;
    const a = fwd(scale, lim[0]), b = fwd(scale, lim[1]);
    const len = along === "x" ? w : h;
    const posPx = (p: number) => ((fwd(scale, p) - a) / (b - a)) * len;
    const ends = [cut, ...(cut2 ? [cut2] : [])].flatMap((k) => k.range).filter((v): v is number => v !== null);
    if (!ends.length) return;
    let [lo, hi] = [Math.min(...ends), Math.max(...ends)];
    if (lo === hi) [lo, hi] = [lo - 0.5, hi + 0.5];
    const pad = (hi - lo) * 0.08;
    const span = along === "x" ? h : w;
    const valPx = (v: number) => 3 + ((v - (lo! - pad)) / (hi! - lo! + 2 * pad)) * (span - 6);
    ctx.save();
    ctx.beginPath();
    ctx.rect(0, 0, w, h);
    ctx.clip();
    const curve = (k: Cut, colour: string) => {
      ctx.strokeStyle = colour;
      ctx.lineWidth = 1.25;
      ctx.beginPath();
      let pen = false;
      k.pos.forEach((p, i) => {
        const z = k.z[i];
        if (z === null) {
          pen = false;
          return;
        }
        const u = posPx(p), v = valPx(z);
        const [x, y] = along === "x" ? [u, h - v] : [v, h - u];
        if (pen) ctx.lineTo(x, y);
        else ctx.moveTo(x, y);
        pen = true;
      });
      ctx.stroke();
    };
    curve(cut, cut2 ? CURSOR_COLORS[0] : ink);
    if (cut2) curve(cut2, CURSOR_COLORS[1]);
    // a plugin's analysis of a map (plan 30, 3a): the curves of the row cursor 1's cut goes through
    // (along x: the cut along x; across the traces: the cut up the map)
    const c1 = r.cursors[0];
    if (analysis && analysis.kind === "heatmap" && c1 && (analysis.along === "x") === (along === "x")) {
      const row = analysisRowAt(analysis, along === "x" ? c1.y : c1.x);
      for (const ac of row?.curves ?? [])
        strokeAnalysisCurve(ctx, ac, row!.color ?? ink, (p, z) => {
          const u = posPx(p), v = valPx(z);
          return along === "x" ? [u, h - v] : [v, h - u];
        });
    }
    // an analysis tab's curve of the row the cut along x goes through
    if (along === "x")
      for (const c of results?.curves ?? [])
        strokeAnalysisCurve(ctx, { ...c, label: "" }, RESULT_COLOR, (p, z) => [posPx(p), h - valPx(z)], results!.start);
    // where the cursors are along this cut
    r.cursors.forEach((cr, i) => {
      if (!cr) return;
      const u = posPx(along === "x" ? cr.x : cr.y);
      ctx.strokeStyle = CURSOR_COLORS[i];
      ctx.setLineDash([4, 3]);
      ctx.beginPath();
      if (along === "x") {
        ctx.moveTo(u, 0);
        ctx.lineTo(u, h);
      } else {
        ctx.moveTo(0, h - u);
        ctx.lineTo(w, h - u);
      }
      ctx.stroke();
      ctx.setLineDash([]);
    });
    ctx.restore();
    // the value range in view, in the value's unit
    const zi = item(r.cursors[0], "z");
    if (zi) {
      ctx.fillStyle = ink;
      ctx.font = "10px system-ui, sans-serif";
      const t = (v: number) => si(v, zi.unit, 4);
      // on an edge in the card's colour, so a curve running under a number doesn't cross it (F-3121)
      ctx.strokeStyle = style.getPropertyValue("--panel") || "#fff";
      ctx.lineWidth = 4;
      ctx.lineJoin = "round";
      const write = (text: string, x: number, y: number) => {
        ctx.strokeText(text, x, y);
        ctx.fillText(text, x, y);
      };
      if (along === "x") {
        write(t(hi), 4, 11);
        write(t(lo), 4, h - 4);
      } else {
        ctx.save();
        ctx.translate(w - 3, h - 4);
        ctx.rotate(-Math.PI / 2);
        write(t(hi), 0, 0);
        ctx.restore();
        ctx.save();
        ctx.translate(11, h - 4);
        ctx.rotate(-Math.PI / 2);
        write(t(lo), 0, 0);
        ctx.restore();
      }
    }
  };
  draw(top, r?.cuts?.row, r?.cuts2?.row, "x");
  draw(right, r?.cuts?.column, r?.cuts2?.column, "y");
}

/** A plot's notes from the server's answer, each with its cause, without the file's own name in
 * front (the page shows it). */
function notesOf(o: { warnings: string[]; causes?: Record<string, PlotMessage["cause"]> }, fileName: string): PlotMessage[] {
  return o.warnings.map((w) => ({ text: withoutFileName(w, fileName), cause: o.causes?.[w] }));
}
