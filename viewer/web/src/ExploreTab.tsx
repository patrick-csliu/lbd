import { AnalysisPanel } from "./plugins/AnalysisPanel";
import { AnalysisTab, DrawResults, PanelResults, useAnalysisTabs } from "./plugins/AnalysisTab";
import type { PanelView } from "./plugins/AnalysisTab";
import { aboutOneCurve, changeResults, resultsOf } from "./plugins/analysisStore";
import { FollowResults } from "./plugins/FollowResults";
import type { Leading } from "./plugins/FollowResults";
import type { AnalysisLink, PanelAnalysis } from "./plugins/AnalysisPanel";
import { askConvert } from "./plugins/ConvertDialog";
import { drawnAxes, drawnAxesOf } from "./api";
import { CSSProperties, DragEvent, KeyboardEvent, MouseEvent, MutableRefObject, ReactNode, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useResizable } from "./resizable";
import NumberRange from "./NumberRange";
import { kept, KEEP_DEFAULTS, KeepParts } from "./keep";
import { LabelsEditor } from "./LabelsEditor";
import { onLabelsChanged } from "./labelEvents";
import type { LabelChanges, LibraryFacets, LibraryRow } from "./api";
import { needsRepair, RepairButton } from "./repair";
import { api, CursorRead, isLive, CursorsAnswer, ExploreFrameMeta, ExploreOpen, FileInfo, JsonObject, OpsInfo, PlotSpec, ReduceStat, ResultsOf, SyncKeys } from "./api";
import type { Json } from "./api";
import { viewAt, viewWith } from "./figureState";
import { equalOf, equalPatch, ownChoices } from "./plotOwn";
import type { StyleLook } from "./plotOwn";
import { columnSi } from "./units";
import { PlotKindSelect } from "./PlotKindSelect";
import Operations, { loadOperations, notApplied, numberSettings, operationTitle } from "./Operations";
import Contrast from "./Contrast";
import CursorPanel, { OtherPanel } from "./CursorPanel";
import { kindOf, useKindOf } from "./plotKinds";
import { notInFigure } from "./plugins/plugins";
import { DataForm } from "./DataForm";
import { NO_VALUE, afterEmpty, chooseCurves, curveAxes } from "./curveAxes";
import { CursorsState, NO_CURSORS } from "./cursors";
import ExploreView, { Angle, ExploreActions, Follow, View, ViewSettings } from "./ExploreView";
import ExportDialog, { ExportSource } from "./ExportDialog";
import { around, compose, copyPng, pageBackground, pictureChoice, rememberPictureChoice, savePng } from "./clipboard";
import type { MenuEntry } from "./menu";
import AxisSelect from "./AxisSelect";
import type { Handover } from "./OpenInFigure";
import { FileDetails } from "./FileView";
import { Segmented } from "./settingsUi";
import { Icon } from "./icons";
import { copyPath } from "./fileActions";
import { useDiskVersion } from "./watch";
import { ContextMenu, MenuAt, menuAt } from "./menu";
import { useFocusReturn, useFocusTrap } from "./overlay";
import { useToast } from "./toast";
import { MeasuringStatus } from "./MeasuringStatus";
import { FileHead } from "./ui/FileHead";
import { Note, Problem } from "./ui/messages";
import { SidePanel, usePanelPlace, useSidePanel } from "./ui/SidePanel";
import { Fold, useFolds } from "./ui/Fold";
import { HelpLink } from "./help";
import { RemoveButton } from "./ui/buttons";
import { NotSavedCount, ValueGroups } from "./ui/ValueGroups";
import { SidebarToggle } from "./SidebarToggle";

/**
 * One file in the Explore workspace: its header, what to plot (values, kind, axes, slices,
 * complex mode), how to show it (chosen traces, colours, scales) and the interactive view.
 *
 * Explore never writes into the file. What it shows is remembered in LBD's database instead, per
 * file: reopening the file shows the same again. Without a remembered view it starts from the
 * file's saved figure settings for what to plot (they describe the data).
 *
 * When the file changes on disk and only grew (the same axes and values, more data), the view
 * stays as it is (cursors included); anything else starts afresh, with a note saying why.
 *
 * "Use as Library picture" (the header's ⋯ menu) draws the panels as shown once, on the server, as
 * the file's picture in the Library; only the picture is kept, so later changes here don't change it.
 */

interface Props {
  path: string;
  onOpenInFigure: (handover?: Handover) => void; // the panel's data and what may go with it (20.2 points 5, 9)
  onError: (msg: string) => void;
  onMenu?: (e: MouseEvent) => void;
  /** The file's title, once read (its tab shows it). */
  onTitle?: (title: string) => void;
}

/** One panel's plot, as remembered. */
/** Live updates (19.15): the shortest time between two, and the longest wait for a picture. */
const PACE_MIN_MS = 2000;
const PACE_STALL_MS = 30_000;

export interface PanelState {
  /** Stable while the panel exists (React key, sync and cursor bookkeeping). */
  id: string;
  spec: PlotSpec;
  settings: ViewSettings;
  stat: ReduceStat;
  view: View | null;
  cursors: CursorsState;
  /** The list of traces / rows unfolded (undefined: folded while all are shown). */
  listOpen?: boolean;
  /** After "row / column as curve": the map to go back to. */
  back?: PlotSpec;
  /** Follow the data (19.13): after a change, show all of the new data (undefined: the setting). */
  follow?: boolean;
  /** The plugin's analysis last run here (plan 30, 3a): its plugin, version, name and form. */
  analysis?: PanelAnalysis;
  /** The analyses added to this panel under Processing ("<plugin id>/<name>"). */
  analyses?: string[];
}

/** What is remembered for a file (LBD's database, never the file; catalog.py `upgrade`): its
 * panels, which one is active, the layout and what is synchronized. The server upgrades older
 * records (one plot) to this shape. */
export interface Remembered {
  version: 2;
  /** the file's version when this was remembered: a kept zoom is dropped once the file changed (16.44) */
  file_version?: string;
  panels: PanelState[];
  active: number;
  layout: "side" | "stacked";
  sync: { x: boolean; y: boolean; sliders: boolean; cursors: boolean };
}

/** At most this many panels (each is a plot drawn by the server). */
export const MAX_PANELS = 6;
/** How many panels a file opened for the first time gets (Settings → Explore, 16.45); App sets it
 * from the viewer's settings. */
let newPanels = 1;
// What Explore takes from a file's saved figure view, the first time only (20.2; the server's list)
let firstViewKeys: string[] = ["values", "kind", "complex", "x", "y", "series", "index", "all", "color", "axes.xscale", "axes.yscale"];
export function setFirstViewKeys(keys: string[] | undefined) {
  if (keys?.length) firstViewKeys = keys;
}
export function setNewPanels(n: number) {
  newPanels = Math.min(Math.max(Math.round(n) || 1, 1), MAX_PANELS);
}
/** Whether a new panel follows its data (Settings → Explore → When the data changes, 19.13). */
let followDefault = true;
export function setFollowDefault(on: boolean) {
  followDefault = on;
}
/** Settings → Explore → Size of points: open panels draw again when it changes (F-1712; the server
 *  reads it at each picture). App calls this with the setting, as the setters above. */
let pointSize: string | null = null;
const pointSizeListeners = new Set<() => void>();
export function setPointSize(size: string) {
  if (pointSize !== null && pointSize !== size) {
    pointSize = size;
    pointSizeListeners.forEach((f) => f());
  }
  pointSize = size;
}
/** The parts of a file's view brought back when it is opened again (Settings → Explore, 16.44). */
let keepParts: KeepParts = KEEP_DEFAULTS;
export function setKeepParts(k: KeepParts) {
  keepParts = { ...KEEP_DEFAULTS, ...k };
}
// Drag and drop: a value from the side bar, a panel by its title bar.
const DRAG_VALUE = "application/x-lbd-value";
const DRAG_PANEL = "application/x-lbd-panel";

const newId = () => Math.random().toString(36).slice(2, 10);

// A measurement shown here finished (F-609): its tab moves to the finished file (App: a rename,
// so the tab is made anew). What the tab showed as it closed is kept here a moment, and the tab
// of the finished file takes it as it was (panels, zoom, cursors, Follow the data) once the
// server says that file is this measurement's end (POST /api/changes, by the file's id), not
// the parts Settings keep for a file opened again.
const ENDED_KEEP_MS = 30_000;
const endedLive = new Map<string, { rec: Remembered; at: number }>();
const isWritingPath = (p: string) => p.toLowerCase().endsWith(".lbd.writing");

/** The view a measurement's tab showed when it closed, if `path` is that measurement's finished file. */
async function carriedFrom(path: string): Promise<Remembered | null> {
  const now = Date.now();
  for (const [old, e] of endedLive) if (now - e.at > ENDED_KEEP_MS) endedLive.delete(old);
  const olds = [...endedLive.keys()].filter((old) => old !== path);
  if (!olds.length || isWritingPath(path)) return null;
  const r = await api.changes(olds, []).catch(() => null);
  const old = olds.find((o) => r?.finished?.[o] === path);
  if (!old) return null;
  const rec = endedLive.get(old)!.rec;
  endedLive.delete(old);
  return rec;
}
// A new panel: a map with a slider takes its colours from every slice (plan 11); panels remembered
// from before (no `crange`) keep their slice's range.
// It takes Follow the data from the setting now (F-1712): a later change of the setting is for new
// panels only, as the setting says, and never flips an open panel's switch.
const freshPanel = (spec: PlotSpec): PanelState => ({ id: newId(), spec, settings: { crange: "all" }, stat: "max", view: null, cursors: NO_CURSORS, follow: followDefault });

/** A file opened for the first time: panel 1 from the file's saved figure view, then one panel
 * per other value with axes, up to the setting's number (Settings → Explore: 1 by default). */
function fresh(info: FileInfo): Remembered {
  const start = startView(info);
  const first = start.spec;
  const names = info.values.filter((v) => v.shape.length > 0).map((v) => v.name);
  if (names.length > 1 && !first.values) first.values = [names[0]];
  const inFirst = first.values ?? names.slice(0, 1); // the server's default: the first value with axes
  const rest = names.filter((name) => !inFirst.includes(name)).slice(0, newPanels - 1);
  return {
    version: 2,
    panels: [{ ...freshPanel(first), settings: start.settings }, ...rest.map((name) => freshPanel({ values: [name] }))],
    active: 0,
    layout: "side",
    sync: { x: true, y: false, sliders: true, cursors: true },
  };
}

/** Rows and columns of the panel grid. */
function gridOf(n: number, layout: Remembered["layout"]): [number, number] {
  if (n <= 1) return [1, 1];
  if (n <= 3) return layout === "side" ? [1, n] : [n, 1];
  if (n === 4) return [2, 2];
  return layout === "side" ? [2, 3] : [3, 2];
}

/** What a panel's view reports while it is open (not remembered). */
interface Live {
  resolved: ExploreOpen | null;
  reading: CursorsAnswer | null;
  opsInfo: OpsInfo | null;
  /** With the last picture: what it must share with another panel to follow its zoom, and where its data is. */
  sync: (SyncKeys & { full: [[number, number], [number, number]]; shown?: ExploreFrameMeta["shown"]; labels?: ExploreFrameMeta["labels"] }) | null;
  /** The panel couldn't open its plot: why (the controls say so instead of "Opening…"). */
  failed?: string | null;
  /** A map with a slider: where its colours come from, and how far every slice's range is. */
  crange?: ExploreFrameMeta["crange"];
}
const NO_LIVE: Live = { resolved: null, reading: null, opsInfo: null, sync: null, failed: null };

/** Two ranges together. */
const union = (a: [number, number], b: [number, number]): [number, number] => [Math.min(a[0], b[0]), Math.max(a[1], b[1])];

/** A remembered panel with the keys a later LBD added filled in. */
function filledPanel(st: Partial<PanelState>): PanelState {
  return {
    id: st.id ?? newId(),
    spec: st.spec ?? {},
    settings: st.settings ?? {},
    stat: st.stat ?? "max",
    view: st.view ?? null,
    cursors: { ...NO_CURSORS, ...(st.cursors ?? {}) },
    ...(st.listOpen !== undefined ? { listOpen: st.listOpen } : {}),
    ...(st.back ? { back: st.back } : {}),
    ...(st.follow !== undefined ? { follow: st.follow } : {}),
    ...(st.analysis ? { analysis: st.analysis } : {}),
    ...(st.analyses?.length ? { analyses: st.analyses } : {}),
  };
}

const CMAPS = ["viridis", "plasma", "magma", "cividis", "gray", "RdBu", "twilight"];
// Plot settings after which earlier chosen traces (and cursor positions) no longer mean the same.
const RESETS_SELECTION = ["kind", "values", "x", "y", "series"];

/** The paths of the first-view list (the server's) that are Explore's own view settings: the log
 *  scales. The others are the data choices, taken into the panel's plot. */
const SCALE_SETTINGS: Record<string, "xscale" | "yscale"> = { "axes.xscale": "xscale", "axes.yscale": "yscale" };
const dataKeys = () => firstViewKeys.filter((k) => !(k in SCALE_SETTINGS));

/** What to plot first (20.2): the data choices of the file's saved figure view (the server's
 * list), never its looks. The log scales go to Explore's own view settings. A choice Explore can't
 * use is left to the automatic one, with a note. */
function startView(info: FileInfo): { spec: PlotSpec; settings: ViewSettings; notes: string[] } {
  const out: PlotSpec = {};
  const settings: ViewSettings = { crange: "all" };
  const notes: string[] = [];
  const saved = info.plot ?? {};
  for (const k of dataKeys()) {
    const v = viewAt(saved, k);
    if (v !== undefined) (out as Record<string, unknown>)[k] = v;
  }
  for (const [path, setting] of Object.entries(SCALE_SETTINGS)) if (viewAt(saved, path) === "log") settings[setting] = "log";
  if (out.kind !== undefined && (out.kind === "auto" || !kindOf(out.kind).explore)) {
    if (out.kind !== "auto") notes.push(`The file's saved view is a ${String(out.kind)} plot, which Explore doesn't show; the automatic plot type is used.`);
    delete out.kind;
  }
  if (out.complex === "iq" && out.kind !== "scatter") delete out.complex;
  // a slider position counted from the end (-1: the last point, as the file's saved view may say:
  // F-1002) as the position it means
  if (out.index) {
    const lengthOf = (a: string) => info.axes.find((x) => x.name === a)?.length ?? 0;
    out.index = Object.fromEntries(Object.entries(out.index).map(([a, i]) => [a, typeof i === "number" && i < 0 && i >= -lengthOf(a) ? lengthOf(a) + i : i]));
  }
  return { spec: out, settings, notes };
}

// A plot type's own choices (`lbd.<kind>`) that are looks (the figure's style decides) and their
// names; those a figure can't draw (computed: Explore only, 20.18).
const OWN_LOOKS: Record<string, string> = { layout: "bars' layout", numbers: "numbers on the plot", digits: "digits", cells: "cells" };
const COMPUTED: Record<string, string> = { stat: "a statistic over All", errors: "error bars", row_sums: "row sums", sides: "side histograms" };
const rounded = (v: number) => Number(v.toPrecision(12));
const short = (v: number) => String(Number(v.toPrecision(4)));
/** "4.5–5 GHz": a range of the file's numbers with their unit, one prefix for both. */
const rangeText = (lo: number, hi: number, unit: string) => {
  const col = columnSi([lo, hi], unit, 4);
  return `${col.show(lo)}–${col.show(hi)}${col.unit ? ` ${col.unit}` : ""}`;
};

/** The stored unit of the last picture's axes ("Hz", or "" without a unit), from what the server
 *  says each axis is (SyncKeys): x and a map's y as their label "Frequency (Hz)", the vertical
 *  axis of curves and points as the unit alone. */
function storedUnits(sync: Live["sync"], kind: string): { x: string; y: string } {
  const inBrackets = (label: string | undefined) => /\(([^()]*)\)\s*$/.exec(label ?? "")?.[1] ?? "";
  return { x: inBrackets(sync?.x), y: kind === "heatmap" ? inBrackets(sync?.y) : (sync?.y ?? "") };
}

/** What Open in Figure hands over (20.2 points 5, 9), as a view's paths (plan 28a §4): the panel's
 * data selection (every data key of the first-view list, null where the panel has none, so the
 * file's saved view doesn't fill it in) with its log scales and Equal axes, optional extras (the
 * file's numbers, as Explore draws them: D1), and what isn't taken, named. */
function handoverOf(info: FileInfo, r: ExploreOpen, panel: PanelState, live: Live, label: string): Handover {
  const s = r.spec as Record<string, unknown>;
  const settings = panel.settings;
  const spec: Record<string, unknown> = {};
  // an explicit empty choice ("none": one curve, no colours; []: no axis whole) is a choice, not
  // automatic: the resolved spec leaves it out, the panel's own settings have it (B4)
  const asked = panel.spec as Record<string, unknown>;
  const explicitEmpty = (v: unknown) => v === "none" || (Array.isArray(v) && v.length === 0);
  for (const k of dataKeys()) spec[k] = s[k] ?? (explicitEmpty(asked[k]) ? asked[k] : null);
  spec.kind = r.kind;
  // Explore's log scales are view settings; linear: null, so a saved log scale doesn't stay
  const axes: Record<string, unknown> = { xscale: settings.xscale === "log" ? "log" : null, yscale: settings.yscale === "log" ? "log" : null };
  if (equalOf(r.spec).on) Object.assign(axes, { aspect: "equal", adjustable: "datalim" }); // one unit as long both ways: the figure draws it too
  spec.axes = axes;
  const cannot: string[] = [];
  if (r.kind === "histogram") {
    spec.kind = null;                                           // figures draw the stored numbers (20.18)
    cannot.push("a histogram (it counts the values: the figure shows the file's plot)");
  }
  const own = ownChoices(r.spec, r.kind) as Record<string, unknown>;
  for (const [k, name] of Object.entries(COMPUTED)) if (own[k]) cannot.push(name);
  const opsOn = settings.ops_on !== false;
  const ops = opsOn ? (settings.ops ?? []) : [];
  // named as the Processing list names them (F-1512), not by their ids
  if (ops.length) cannot.push(`operations: ${ops.map((o) => operationTitle(o.op)).join(", ")}`);
  const eqs = opsOn ? Object.entries(settings.equations ?? {}).filter(([, v]) => v) : [];
  if (eqs.length) cannot.push(`equations (${eqs.map(([k]) => k).join(", ")})`);
  const hidden = Object.entries(settings.select ?? {}).filter(([, v]) => Array.isArray(v));
  if (hidden.length) cannot.push("the traces chosen in Explore (all are shown)");
  if (settings.cscale === "log") cannot.push("the map's log colour scale");
  // the looks as drawn: the panel's own Grid and Show points over what the type starts with
  const look = exploreLook(settings, r.looks, () => undefined);
  const looks: string[] = [];
  if (look.at(["rcparams", "axes.grid"]) === true) looks.push("Grid");
  const marker = look.at(["rcparams", "lines.marker"]);
  if (typeof marker === "string" && !["", "None", "none", " "].includes(marker)) looks.push("Show points");
  looks.push(...Object.entries(OWN_LOOKS).filter(([k]) => own[k] !== undefined && own[k] !== false).map(([, n]) => n));
  if (settings.cmap) looks.push(`colour map ${settings.cmap}`);
  if (settings.invert) looks.push("inverted colours");

  // the extras, off at first: in the file's numbers, as the panel draws them
  const optional: Handover["optional"] = [];
  const changed = ops.length > 0 || eqs.length > 0;            // other numbers than the stored ones
  const view = panel.view;
  if (view && live.sync && !changed && (r.kind === "curve" || r.kind === "heatmap" || r.kind === "scatter")) {
    const [x0, x1] = view.xlim, [y0, y1] = view.ylim;
    const unit = storedUnits(live.sync, r.kind);
    optional.push({
      id: "zoom",
      label: "Zoom → axis limits",
      detail: `x ${rangeText(x0, x1, unit.x)}, y ${rangeText(y0, y1, unit.y)}`,
      patch: { axes: { xlim: [rounded(x0), rounded(x1)], ylim: [rounded(y0), rounded(y1)] } },
    });
  }
  const clim = settings.clim;
  if (r.kind === "heatmap" && clim && clim[0] !== null && clim[1] !== null && !changed) {
    optional.push({ id: "crange", label: "Colour range → colour limits", detail: `${short(clim[0])}…${short(clim[1])}`, patch: { mappable: { clim: [rounded(clim[0]), rounded(clim[1])] } } });
  }
  const angle = view?.angle as Angle | undefined;
  if (r.kind === "bars3d" && angle) {
    optional.push({
      id: "angle",
      label: "3D angle",
      detail: `elev ${Math.round(angle.elev)}°, azim ${Math.round(angle.azim)}°`,
      patch: { kwargs: { view_init: { elev: angle.elev, azim: angle.azim }, set_box_aspect: { zoom: angle.zoom } } },
    });
  }
  if (r.kind === "matrix" && own.range) optional.push({ id: "range", label: "The matrix's range", detail: String(own.range), patch: { lbd: { matrix: { range: own.range as string } } } });

  // the data in words
  const name = (n: string) => info.values.find((v) => v.name === n)?.label || info.axes.find((a) => a.name === n)?.label || n;
  // the values named as the plot names them (`|S21| (dB)`, from the server's own label function: F-1223)
  const parts = [r.data_labels?.length ? r.data_labels.join(", ") : `${((s.values as string[] | undefined) ?? []).map(name).join(", ")}${s.complex && s.complex !== "abs" ? ` (${s.complex})` : ""}`];
  if (s.x) parts.push(`against ${name(String(s.x))}`);
  if (s.series && s.series !== "none") parts.push(`one curve per ${name(String(s.series))}`);
  if (s.y && r.kind !== "curve") parts.push(`vertical ${name(String(s.y))}`);
  if (axes.xscale === "log") parts.push("log x");
  if (axes.yscale === "log") parts.push("log y");
  return { panel: label, spec, dataText: parts.join(", "), optional, looks, cannot };
}

/** A file's shape, to tell data added (same names and axes, longer) from a different file. */
function grewOnly(before: FileInfo, now: FileInfo): boolean {
  const axes = new Map(now.axes.map((a) => [a.name, a.length]));
  if (before.axes.some((a) => !axes.has(a.name) || axes.get(a.name)! < a.length)) return false;
  const values = new Map(now.values.map((v) => [v.name, v]));
  // (a plugin's values come and go with its results: plan 35 §9)
  return before.values.filter((v) => !v.plugin).every((v) => values.get(v.name)?.axes.join() === v.axes.join() && values.get(v.name)?.dtype === v.dtype);
}

export default function ExploreTab({ path, onOpenInFigure, onError, onMenu, onTitle }: Props) {
  // the list of operations, read once (Open in Figure names them: operationTitle); asked for
  // without a state of its own here, so its answer redraws nothing. If it can't be read, the
  // Operations section says so (it asks again).
  useEffect(() => void loadOperations().catch(() => undefined), []);
  const [info, setInfo] = useState<FileInfo | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [readAgain, setReadAgain] = useState(0); // after Repair: open it again
  const [choosing, setChoosing] = useState(false); // drawing the Library preview
  const toast = useToast();
  const [updating, setUpdating] = useState<string | null>(null);
  const [rec, setRec] = useState<Remembered | null>(null); // what the view shows (remembered)
  // What each panel's view reports while it is open (not remembered), by panel id.
  const [drawn, setLiveMap] = useState<Record<string, Live>>({});
  // a panel with no value ticked (plan 45) shows none: its last answer without its values, its cursors unread
  const live = useMemo(() => {
    const none = (rec?.panels ?? []).filter((p) => p.spec.values?.length === 0 && drawn[p.id]?.resolved);
    if (!none.length) return drawn;
    const out = { ...drawn };
    for (const { id } of none) {
      const was = drawn[id].resolved!;
      out[id] = { ...drawn[id], reading: null, resolved: { ...was, spec: { ...was.spec, values: [], curves_of: undefined, slices: [] } } };
    }
    return out;
  }, [drawn, rec]);
  const liveRef = useRef(live);
  liveRef.current = live;
  const infoRef = useRef(info);
  infoRef.current = info;
  const setLive = useCallback((id: string, patch: Partial<Live>) => setLiveMap((m) => ({ ...m, [id]: { ...(m[id] ?? NO_LIVE), ...patch } })), []);
  // Zoom pushed to panels that follow another (synchronized axes), by panel id.
  const [follows, setFollows] = useState<Record<string, Follow>>({});
  const followSeq = useRef(0);
  const [viewKey, setViewKey] = useState(0); // a new one starts every panel's view afresh
  const [panelKeys, setPanelKeys] = useState<Record<string, number>>({}); // … or one panel's
  const restart = useCallback((id: string) => setPanelKeys((k) => ({ ...k, [id]: (k[id] ?? 0) + 1 })), []);
  const [looks, setLooks] = useState(0); // Size of points changed: every panel draws again (F-1712)
  useEffect(() => {
    const again = () => setLooks((k) => k + 1);
    pointSizeListeners.add(again);
    return () => void pointSizeListeners.delete(again);
  }, []);
  const actionRefs = useRef<Record<string, MutableRefObject<ExploreActions | null>>>({});
  const actionsOf = (id: string) => (actionRefs.current[id] ??= { current: null });
  const [exporting, setExporting] = useState<ExportSource[] | null>(null); // Save as CSV open: panel asked, then the others
  const [wholeCsv, setWholeCsv] = useState(false); // Save the whole file as CSV open
  const [picture, setPicture] = useState(pictureChoice); // Copy picture: what, and which panels
  const setPictureChoice = (c: typeof picture) => {
    setPicture(c);
    rememberPictureChoice(c);
  };
  /** The picture of panel `id` (or all panels, as laid out), from what is on screen now. */
  const pictureOf = (id: string): HTMLCanvasElement | null => {
    const ids = picture.all && rec ? rec.panels.map((q) => q.id) : [id];
    const shots = ids.map((i) => actionsOf(i).current?.snapshot(picture.what) ?? null).filter((x) => !!x);
    if (!shots.length) return null;
    const areas = shots.map((s) => s!.area);
    return compose(shots.flatMap((s) => s!.canvases), around(areas), pageBackground(areas[0]));
  };
  const copyPicture = async (id: string) => {
    const c = pictureOf(id);
    if (!c) return onError("The plot isn't drawn yet.");
    try {
      await copyPng(c);
      toast("Picture copied: paste it into slides, a chat or your notes.");
    } catch (e) {
      onError(`${(e as Error).message}.`);
    }
  };
  const dataItems = (id: string): MenuEntry[] => {
    const several = (rec?.panels.length ?? 0) > 1;
    const mark = (on: boolean) => (on ? "● " : "○ ");
    return [
      {
        label: "Save as CSV…",
        onClick: () => {
          const ids = [id, ...(rec?.panels ?? []).filter((q) => q.id !== id).map((q) => q.id)];
          const number = (i: string) => (rec?.panels ?? []).findIndex((q) => q.id === i) + 1;
          const sources = ids.map((i): ExportSource | null => {
            const s = actionsOf(i).current?.exportSource() ?? null;
            return s && { ...s, name: `Panel ${number(i)}` };
          });
          if (!sources[0]) return onError("The plot isn't open yet.");
          setExporting(sources.filter((x): x is ExportSource => !!x));
        },
      },
      "-",
      { label: picture.all && several ? "Copy picture of all panels" : "Copy picture", onClick: () => void copyPicture(id) },
      {
        label: "Save picture as PNG…",
        onClick: () => {
          const c = pictureOf(id);
          if (!c) return onError("The plot isn't drawn yet.");
          const name = `${infoRef.current?.name.replace(/\.lbd$/i, "") ?? "picture"}.png`;
          savePng(c, path, name)
            .then((saved) => saved && toast(`Saved ${saved}`, "info"))
            .catch((e) => onError((e as Error).message));
        },
      },
      { label: mark(picture.what === "screen") + "Picture as on screen (cursors, cuts)", onClick: () => setPictureChoice({ ...picture, what: "screen" }) },
      { label: mark(picture.what === "plot") + "Picture of the plot only", onClick: () => setPictureChoice({ ...picture, what: "plot" }) },
      ...(several
        ? ([
            { label: mark(!picture.all) + "Picture of this panel", onClick: () => setPictureChoice({ ...picture, all: false }) },
            { label: mark(picture.all) + "Picture of all panels", onClick: () => setPictureChoice({ ...picture, all: true }) },
          ] as MenuEntry[])
        : []),
    ];
  };
  const disk = useDiskVersion("file", path);
  const gone = disk.version === null; // checked, and not there: shown as it was, no pictures asked (F-1609)
  /** What is remembered, with the file's version (a kept zoom is used only on the same file, 16.44). */
  const withVersion = (r: Remembered): Remembered => ({ ...r, file_version: infoRef.current?.version ?? r.file_version });
  const onErrorRef = useRef(onError);
  onErrorRef.current = onError;
  const failingSince = useRef<number | null>(null);

  // First: the file's description and what LBD remembers for it.
  useEffect(() => {
    let live = true;
    (async () => {
      try {
        const [i, r, carried] = await Promise.all([api.file(path, true), api.remembered(path), carriedFrom(path)]);
        if (!live) return;
        setInfo(i);
        onTitle?.(i.title || i.name);
        if (carried) {
          // the measurement shown here finished: the same view, on the finished file (F-609)
          setRec({ ...carried, file_version: i.version ?? carried.file_version });
          return;
        }
        if (r.note) onErrorRef.current(r.note);
        // a remembered view (upgraded by the server; panels may lack later keys), else a start from the file
        const st = r.state as unknown as Remembered | null;
        // only the parts the settings keep (16.44); the saved view itself is left as it is
        const view = st?.panels?.length
          ? kept({ ...st, panels: st.panels.map(filledPanel), active: Math.min(st.active ?? 0, st.panels.length - 1) },
                 fresh(i), keepParts, i.version ?? null)
          : fresh(i);
        // a panel whose switch isn't kept takes the setting as it opens (F-1712)
        setRec({ ...view, panels: view.panels.map((p) => (p.follow === undefined ? { ...p, follow: followDefault } : p)) });
        // the first time: what of the saved figure view Explore couldn't use says so (20.2)
        if (!st?.panels?.length) startView(i).notes.forEach((n) => onErrorRef.current(n));
      } catch (e) {
        if (live) setLoadError((e as Error).message);
      }
    })();
    return () => {
      live = false;
    };
  }, [path, readAgain]);

  // Live updates paced (plan 19, 19.15): a new version is applied only once a panel has shown the
  // last one (or it failed; at most 30 s), and at most every max(2 s, 2 × that update's time, from
  // applying it to its first picture), so a file written fast never makes the panels redraw
  // without a stop, and a slow picture never has the next one asked for while it is drawn.
  const update = useRef<{ version: string | null; at: number; took: number | null }>({ version: null, at: 0, took: null });
  const [paced, setPaced] = useState(0); // another look at the newest version: an update shown, a wait over
  const onShown = useCallback((v: string | null) => {
    const u = update.current;
    if (u.took === null && v === u.version) {
      u.took = Date.now() - u.at;
      setPaced((k) => k + 1);
    }
  }, []);
  // The file changed on disk: read its description again. Data only added: keep the view;
  // otherwise start afresh and say why. A file still being written is tried again for 10 s.
  useEffect(() => {
    if (!info || typeof disk.version !== "string" || disk.version === info.version) return;
    const u = update.current, now = Date.now();
    const drawing = u.version === info.version && u.took === null;
    const wait = drawing ? u.at + PACE_STALL_MS - now : u.version === info.version ? u.at + Math.max(PACE_MIN_MS, 2 * (u.took ?? 0)) - now : 0;
    if (wait > 0) {
      const t = window.setTimeout(() => setPaced((k) => k + 1), wait);
      return () => window.clearTimeout(t);
    }
    let live = true;
    api
      .file(path, true)
      .then((now) => {
        if (!live) return;
        failingSince.current = null;
        setUpdating(null);
        update.current = { version: now.version ?? null, at: Date.now(), took: null };
        if (!grewOnly(info, now)) {
          onErrorRef.current(`${now.name} was rewritten with other contents, so its Explore view starts afresh.`);
          setRec(fresh(now));
          setViewKey((k) => k + 1);
        }
        setInfo(now);
      })
      .catch((e) => {
        if (!live) return;
        failingSince.current ??= Date.now();
        if (Date.now() - failingSince.current > 10_000) setUpdating(`Can't read the new version: ${(e as Error).message}`);
        else setUpdating("Updating…");
      });
    return () => {
      live = false;
    };
  }, [disk.version, info, path, paced]);

  // Remember what is shown, a moment after the last change (and when the tab closes).
  const recRef = useRef(rec);
  recRef.current = rec;
  useEffect(() => {
    if (!rec) return;
    const t = window.setTimeout(() => api.remember(path, withVersion(rec)).catch(() => undefined), 1000);
    return () => window.clearTimeout(t);
  }, [rec, path]);
  useEffect(
    () => () => {
      if (!recRef.current) return;
      if (isWritingPath(path)) endedLive.set(path, { rec: recRef.current, at: Date.now() }); // F-609: may have finished
      api.remember(path, withVersion(recRef.current)).catch(() => undefined);
    },
    [path],
  );

  /** Change one panel (by id); the same object back means no change (nothing to remember). */
  /** Each panel as it was before the changes its plot hasn't answered yet: what a refused change goes back to. */
  const shownBefore = useRef<Record<string, PanelState>>({});
  const updatePanel = useCallback(
    (id: string, f: (p: PanelState) => PanelState) =>
      setRec((r) => {
        if (!r) return r;
        let changed = false;
        const panels = r.panels.map((p) => {
          if (p.id !== id) return p;
          const q = f(p);
          changed ||= q !== p;
          return q;
        });
        return changed ? { ...r, panels } : r;
      }),
    [],
  );

  /** With the cursors synchronized, they are shared: the active panel leads, and the panels with
   * the same x get its cursors' x (type, on, which is active); each keeps its own y or trace and
   * snaps the cursor to its own data. What the others report back changes only themselves. */
  const sharedKey = useRef("");
  const shareCursors = useCallback((id: string, c: CursorsState) => {
    const r = recRef.current, me = liveRef.current[id]?.sync;
    if (!r || r.panels.length < 2 || !r.sync.cursors || r.panels[r.active]?.id !== id || !me) return;
    const key = JSON.stringify({ id, type: c.type, on: c.on, active: c.active, xs: c.at.map((a) => a.x), ys: c.at.map((a) => a.y) });
    if (key === sharedKey.current) return;
    sharedKey.current = key;
    setRec((rr) => {
      if (!rr) return rr;
      let changed = false;
      const panels = rr.panels.map((q) => {
        const theirs = liveRef.current[q.id];
        if (q.id === id || theirs?.sync?.x !== me.x) return q;
        const own = q.cursors.at, curve = theirs.resolved?.kind !== "heatmap";
        const mid = q.view ? (q.view.ylim[0] + q.view.ylim[1]) / 2 : 0;
        // maps on the same vertical axis too (two values of one file): the same row as the leader
        const sameRow = !curve && liveRef.current[id]?.resolved?.kind === "heatmap" && !!theirs.sync?.y && theirs.sync.y === me.y;
        const at = c.at.map((a, k) => {
          const trace = own[k]?.trace ?? (curve ? 0 : undefined); // curves: on a trace, so the x is kept
          return { x: a.x, y: sameRow ? a.y : own[k]?.y ?? mid, ...(trace !== undefined ? { trace } : {}) };
        });
        changed = true;
        return { ...q, cursors: { ...q.cursors, type: c.type, on: c.on, active: c.active, at } };
      });
      return changed ? { ...rr, panels } : rr;
    });
  }, []);

  /** The other panels' sliders for the axes in `moved` go to the same positions as panel `id`'s. */
  const syncSliders = useCallback((id: string, moved: Record<string, number>) =>
          setRec((r) => {
            if (!r) return r;
            let changed = false;
            const panels = r.panels.map((q) => {
              // its sliders; until its plot is open, its values' axes (an index for a drawn axis is ignored)
              const opened = liveRef.current[q.id]?.resolved;
              const sliced = new Set(
                opened
                  ? (opened.spec.slices ?? []).map((sl) => sl.axis)
                  : (q.spec.values ?? []).flatMap((name) => {
                      const v = infoRef.current?.values.find((x) => x.name === name);
                      return v ? drawnAxesOf(v) : [];
                    }),
              );
              const same = Object.entries(moved).filter(([a, i]) => q.id !== id && sliced.has(a) && q.spec.index?.[a] !== i);
              if (!same.length) return q;
              changed = true;
              return { ...q, spec: { ...q.spec, index: { ...(q.spec.index ?? {}), ...Object.fromEntries(same) } } };
            });
            return changed ? { ...r, panels } : r;
          }),
  [],
  );

  /** What a panel's controls and view change in it. */
  const panelApi = useCallback(
    (id: string) => {
      const updateSpec = (patch: PlotSpec) => {
        updatePanel(id, (s) => {
          const reset = RESETS_SELECTION.some((k) => k in patch);
          // (a plot type with a shape of its own refuses Equal axes, and the change to it with them)
          if (patch.kind && kindOf(patch.kind).equalAxes === false && s.spec.axes) patch = { ...patch, axes: { ...patch.axes, ...equalPatch(false).axes } };
          // the curves ticked are Explore's own view setting: a patch that says them changes them there
          const { select, ...plot } = patch;
          const spec = viewWith<PlotSpec>(s.spec, plot); // path by path (`lbd.bars.stat`, `axes.aspect`): undefined removes
          if (JSON.stringify(spec) !== JSON.stringify(s.spec)) shownBefore.current[id] ??= s;
          return {
            ...s,
            spec,
            settings: "select" in patch ? { ...s.settings, select } : reset ? { ...s.settings, select: undefined } : s.settings,
            cursors: reset ? { ...s.cursors, at: [], active: 0 } : s.cursors,
            back: reset ? undefined : s.back,
          };
        });
        // the curve chosen in an analysis's tab was of the plot before (its place along another axis)
        if (RESETS_SELECTION.some((k) => k in patch)) changeResults(path, (r) => (r.at ? { at: null } : {}));
        // Synchronized sliders: the same position in every panel with a slider for that axis.
        const moved = patch.index;
        if (moved && recRef.current?.sync.sliders && recRef.current.panels.length > 1) syncSliders(id, moved);
      };
      return {
        updateSpec,
        updateSettings: (patch: ViewSettings) => updatePanel(id, (s) => ({ ...s, settings: { ...s.settings, ...patch } })),
        onCursors: (cursors: CursorsState) => {
          changeResults(path, (r) => (r.at ? { at: null } : {}));     // the cursor chooses the curve again
          updatePanel(id, (s) => ({ ...s, cursors }));
          shareCursors(id, cursors);
        },
        onView: (view: View) => updatePanel(id, (s) => (JSON.stringify(s.view) !== JSON.stringify(view) ? { ...s, view } : s)),
        onFollowData: (on: boolean) => updatePanel(id, (s) => ((s.follow ?? followDefault) !== on ? { ...s, follow: on } : s)),
        onStat: (stat: ReduceStat) => updatePanel(id, (s) => ({ ...s, stat })),
        onListOpen: (listOpen: boolean) => updatePanel(id, (s) => ({ ...s, listOpen })),
        onAnalyses: (analyses: string[]) => updatePanel(id, (s) => ({ ...s, analyses: analyses.length ? analyses : undefined })),
        onAnalysis: (analysis: PanelAnalysis) => updatePanel(id, (s) => ({ ...s, analysis })),
        // Keys [ and ]: the first slider one step.
        onStepSlider: (by: number) => {
          const r = liveRef.current[id]?.resolved?.spec, sl = r?.slices?.[0];
          if (!r || !sl) return;
          const i = Math.min(Math.max(sl.index + by, 0), sl.length - 1);
          if (i !== sl.index) updateSpec({ index: { ...(r.index ?? {}), [sl.axis]: i } });
        },
        // A map's row or column through cursor 1, as a curve in this panel (the map is kept to go back to).
        onShowCut: (which: "row" | "column", cursor: CursorRead) => {
          const r = liveRef.current[id]?.resolved?.spec;
          if (!r?.x || !r.y) return;
          const fixed = which === "row" ? r.y : r.x;
          // a variable sweep's map: the curve on its real axes through that step or place (16.10)
          const along = cursor.curves?.[which];
          if (r.levels && !along) return;
          const shown = along
            ? { x: along.x, index: { ...(r.index ?? {}), ...along.index } }
            : { x: which === "row" ? r.x : r.y, index: { ...(r.index ?? {}), [fixed]: cursor.index[fixed] } };
          updatePanel(id, (s) => ({
            ...s,
            back: s.spec,
            spec: { ...s.spec, kind: "curve", ...shown, y: undefined, series: "none" },
            settings: { ...s.settings, select: undefined },
            cursors: { ...s.cursors, at: [], active: 0 },
            view: null,
          }));
          restart(id);
        },
        onBack: () => {
          updatePanel(id, (s) => (s.back ? { ...s, spec: s.back, back: undefined, cursors: { ...s.cursors, at: [], active: 0 }, view: null } : s));
          restart(id);
        },
      };
    },
    [updatePanel, restart, shareCursors, syncSliders, path],
  );

  // ---- the panels: add, remove, duplicate, reorder, make active

  const setActive = useCallback((i: number) => setRec((r) => (r && r.active !== i && i < r.panels.length ? { ...r, active: i } : r)), []);
  const addPanel = useCallback(
    (spec: PlotSpec, beside = false) =>                 // beside: the active panel stays the active one
      setRec((r) => (r && r.panels.length < MAX_PANELS ? { ...r, panels: [...r.panels, freshPanel(spec)], active: beside ? r.active : r.panels.length } : r)),
    [],
  );
  // An analysis made values for the file (plan 35 §9): its value list read again, so panels of them
  // have their controls.
  const valuesMade = useCallback(async () => {
    try {
      const now = await api.file(path, true);
      setInfo((old) => (old && old.version === now.version ? { ...old, values: now.values } : old));
    } catch {
      // the list stays as it was; a panel of the new values still opens (and says what it can't show)
    }
  }, [path]);
  const removePanel = useCallback(
    (i: number) =>
      setRec((r) => {
        if (!r || r.panels.length <= 1) return r;
        const active = r.active > i ? r.active - 1 : Math.min(r.active, r.panels.length - 2);
        return { ...r, panels: r.panels.filter((_, k) => k !== i), active };
      }),
    [],
  );
  const duplicatePanel = useCallback(
    (i: number) =>
      setRec((r) => {
        if (!r || r.panels.length >= MAX_PANELS) return r;
        const copy = { ...r.panels[i], id: newId() };
        return { ...r, panels: [...r.panels.slice(0, i + 1), copy, ...r.panels.slice(i + 1)], active: i + 1 };
      }),
    [],
  );
  const movePanel = useCallback(
    (from: number, to: number) =>
      setRec((r) => {
        if (!r || from === to) return r;
        const activeId = r.panels[r.active].id;
        const panels = [...r.panels];
        const [p] = panels.splice(from, 1);
        panels.splice(to, 0, p);
        return { ...r, panels, active: panels.findIndex((q) => q.id === activeId) };
      }),
    [],
  );
  /** A value added to panel i (curves: drawn with the others; maps: shown instead). */
  const valueToPanel = useCallback(
    (name: string, i: number) => {
      const r = recRef.current, p = r?.panels[i];
      if (!p) return;
      const open = liveRef.current[p.id]?.resolved, kind = open?.kind;
      const values = open?.spec.values ?? p.spec.values ?? [];
      if (values.includes(name)) return;
      const now = infoRef.current, v = now?.values.find((x) => x.name === name);
      // as ticking it in the form does (curveAxes.ts)
      const spec = open && { ...open.spec, kind };
      const curves = now && spec && kind === "curve" ? curveAxes(now, spec, p.settings.select) : null;
      panelApi(p.id).updateSpec(
        kind === "heatmap" || kind === "matrix"
          ? { values: [name], x: undefined, y: undefined }
          : now && spec && v && !values.length
            ? afterEmpty(spec, p.settings.select, v)
            : curves && v && curves.fits(v)
              ? curves.add(name)
              : { values: [...values, name] },
      );
      setActive(i);
    },
    [panelApi, setActive],
  );
  const [menu, setMenu] = useState<MenuAt | null>(null);
  // the controls drawer (narrow windows) and the inspector (its tab remembered in this browser)
  const [ctlOpen, setCtlOpen] = useState(false);
  // the drawer over the panels (its backdrop shown): Tab stays in it, Esc closes it, the focus
  // goes back to ⚙ Controls (F-1910, overlay.ts)
  const ctlRef = useRef<HTMLElement>(null);
  const scrimRef = useRef<HTMLDivElement>(null);
  useFocusTrap(ctlRef, ctlOpen, { backdrop: scrimRef, onEscape: () => setCtlOpen(false) });
  useFocusReturn(ctlRef, ctlOpen);
  // the analyses with a tab of their own (plan 36: a fitting plugin's Fit), for the active panel's plot
  const activePanel = rec?.panels[rec.active];
  // (a panel of results, a parameter over the swept axes: the tab is about the panel of the curves they are of)
  const aboutPanel = rec && info && activePanel ? (sourceOf(info, rec.panels, live, activePanel.id) ?? activePanel) : activePanel;
  const analysisTabs = useAnalysisTabs(aboutPanel ? live[aboutPanel.id]?.resolved?.kind : undefined);
  // the Inspector (ui/SidePanel, plan 29 items 10c and 8): open at first, on Cursors the very first
  // time; then as left, its tab and size remembered in this browser (Explore's own, apart from Figure's)
  const insp = useSidePanel(INSPECTOR_KEY, { openFirst: true, firstTab: "cursors", tabs: [...INSPECTOR_TABS.map(([t]) => t), ...analysisTabs.map((t) => `analysis:${t.tab}`)], page: "explore" });
  // The controls column is resized at its inner edge; double-click goes back to the default (the
  // size the layout gives, from styles.css). The Inspector has its own handle (SidePanel).
  const bodyRef = useRef<HTMLDivElement | null>(null);
  const [bodyEl, setBodyEl] = useState<HTMLDivElement | null>(null);
  const { place: inspPlace, short: inspShort } = usePanelPlace(bodyEl);
  const sizeOf = (sel: string, tall = false) => () => {
    const r = bodyRef.current?.querySelector<HTMLElement>(sel)?.getBoundingClientRect();
    return r ? (tall ? r.height : r.width) : tall ? 190 : 260;
  };
  const ctlSize = useResizable({ key: "lbd-explore-ctl-w", initial: sizeOf(".explore-controls"), min: 200, maxShare: 0.4,
                                 maxOfContainer: true, side: "left", container: bodyRef, resetOnDoubleClick: true });
  const bodySizes = {
    ...(ctlSize.chosen ? { "--ctl-w": `${ctlSize.width}px` } : {}),
  } as CSSProperties;
  // the panels' width: side by side panels narrower than SIDE_BY_SIDE_PX are stacked instead
  const gridRef = useRef<HTMLDivElement>(null);
  const [gridWidth, setGridWidth] = useState(0);
  useEffect(() => {
    const el = gridRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setGridWidth(el.clientWidth));
    ro.observe(el);
    setGridWidth(el.clientWidth);
    return () => ro.disconnect();
  });

  /** Panel `id`'s view changed by the user: the panels that share its x (and y, if synchronized)
   * follow. Showing everything shows all the data of the panels that follow each other. */
  const onUserView = useCallback((id: string, v: View | null) => {
    const r = recRef.current, me = liveRef.current[id]?.sync;
    if (!r || r.panels.length < 2 || !me || (!r.sync.x && !r.sync.y)) return;
    const others = r.panels.filter((q) => q.id !== id);
    const sameX = (q: PanelState) => r.sync.x && liveRef.current[q.id]?.sync?.x === me.x;
    const sameY = (q: PanelState) => r.sync.y && liveRef.current[q.id]?.sync?.y === me.y;
    const groupFull = (same: (q: PanelState) => boolean, k: 0 | 1) =>
      others.filter(same).reduce<[number, number]>((acc, q) => union(acc, liveRef.current[q.id]!.sync!.full[k]), me.full[k]);
    const next: Record<string, Follow> = {};
    for (const q of r.panels) {
      const f: Follow = { seq: ++followSeq.current, ...(v ? {} : { all: true }) };
      if (v) {
        if (q.id === id) continue;
        if (sameX(q)) f.xlim = v.xlim;
        if (sameY(q)) f.ylim = v.ylim;
      } else {
        // everything: the data of every panel that follows this one (this one included)
        if (q.id === id || sameX(q)) f.xlim = r.sync.x ? groupFull(sameX, 0) : undefined;
        if (q.id === id || sameY(q)) f.ylim = r.sync.y ? groupFull(sameY, 1) : undefined;
      }
      if (f.xlim || f.ylim) next[q.id] = f;
    }
    if (Object.keys(next).length) setFollows((old) => ({ ...old, ...next }));
  }, []);

  /** Turn a sync on or off; turned on, the other panels line up with the active one at once
   * (not only from the next zoom, slider move or click). */
  const toggleSync = (k: keyof Remembered["sync"]) => {
    const r = recRef.current;
    if (!r) return;
    const on = !r.sync[k];
    setRec((rr) => rr && { ...rr, sync: { ...rr.sync, [k]: on } });
    const act = r.panels[r.active];
    if (!on || !act) return;
    window.setTimeout(() => {                         // after the new setting is in recRef
      if (k === "x" || k === "y") onUserView(act.id, act.view);
      else if (k === "sliders") syncSliders(act.id, act.spec.index ?? {});
      else {
        sharedKey.current = "";
        shareCursors(act.id, act.cursors);
      }
    }, 0);
  };

  const chooseAsPreview = async () => {
    if (!rec) return;
    setChoosing(true);
    try {
      const panels = rec.panels.map((p) => ({ spec: p.spec, settings: p.settings, stat: p.stat, view: p.view }));
      const answer = await api.libraryPreviewChoose(path, panels, gridOf(rec.panels.length, rec.layout), null);
      toast("Library picture updated: the Library now shows these panels for this file.");
      for (const w of answer.warnings) toast(w, "warning");
    } catch (e) {
      onError((e as Error).message);
    } finally {
      setChoosing(false);
    }
  };

  /** Start afresh; the view before can come back (Undo) while the toast shows. */
  const forget = async () => {
    if (!info || !rec) return;
    const before = rec;
    await api.forget(path).catch((e) => onError((e as Error).message));
    setRec(fresh(info));
    setViewKey((k) => k + 1);
    toast("Reset all: this file's view starts afresh.", "info", {
      label: "Undo",
      onClick: () => {
        setRec(before);
        setViewKey((k) => k + 1);
      },
    });
  };

  if (loadError) {
    // A file that can't be read: a plain sentence and what can be done; the details folded.
    const damaged = /truncated|eof|signature|unable to (synchronously )?open|not an hdf5|can't read/i.test(loadError);
    return (
      <div className="file-view explore-tab explore-failed">
        <Problem>
          <strong>
            {needsRepair(loadError)
              ? "A program stopped while changing this file, so HDF5 still marks it as open for writing. Its data is most likely intact: Repair puts it right."
              : damaged
                ? "This file is damaged or incomplete (it may end early)."
                : "Explore can't open this file."}
          </strong>
          <div className="error-actions">
            {needsRepair(loadError) && (
              <RepairButton
                path={path}
                onRepaired={() => {
                  setLoadError(null);
                  setReadAgain((n) => n + 1);
                }}
                onError={onError}
              />
            )}
            <button onClick={() => api.reveal(path).catch((e) => onError(e.message))}>Show in folder</button>
          </div>
          <details>
            <summary>Details</summary>
            <p className="small mono">{loadError}</p>
          </details>
        </Problem>
      </div>
    );
  }
  if (!info || !rec) return <div className="file-view muted pad">Loading…</div>;
  const plottable = info.values.filter((v) => v.shape.length > 0);
  const n = rec.panels.length;
  const several = n > 1;
  const act = rec.panels[rec.active] ?? rec.panels[0];
  const actLive = live[act.id] ?? NO_LIVE;
  // the active panel's plot goes to the Figure page, asking what goes with it (20.2 points 5, 9)
  const openFigure = () => {
    if (act.spec.values?.length === 0) return toast(`${NO_VALUE.slice(0, -1)}: tick one first.`, "info");
    const r = actLive.resolved;
    if (!r) return onOpenInFigure(undefined);
    onOpenInFigure(handoverOf(info, r, act, actLive, several ? `panel ${rec.active + 1}` : ""));
  };
  const actApi = panelApi(act.id);
  const actActions = actionsOf(act.id);
  const resolved = actLive.resolved;
  // side by side would make each panel too narrow here: stacked, for this size only
  const tooNarrow = several && rec.layout === "side" && gridWidth > 0 && gridWidth / gridOf(n, "side")[1] < SIDE_BY_SIDE_PX;
  // (stacked, four panels and more are two wide: one wide where even that is too narrow, as on a phone)
  const stacked = gridOf(n, "stacked");
  const oneWide = gridWidth > 0 && gridWidth / stacked[1] < ONE_WIDE_PX;
  const [rows, cols] = tooNarrow || rec.layout === "stacked" ? (oneWide ? [n, 1] : stacked) : gridOf(n, rec.layout);
  // each panel's least height; below it the Inspector under them folds first, then the panels scroll (F-3105)
  const leastHeight = rows > 2 ? 200 : 220;
  const byName = new Map(info.values.map((v) => [v.name, v]));
  const titleOf = (p: PanelState) =>
    (live[p.id]?.resolved?.spec.values ?? p.spec.values ?? [plottable[0]?.name ?? ""])
      .map((name) => {
        const v = byName.get(name);
        // (a plugin's result says which it is of: a centre of the fit along x, or along y)
        return v ? `${v.label || v.name}${v.unit ? ` (${unitText(v.unit)})` : ""}${v.group ? ` · ${v.group.title}` : ""}` : name;
      })
      .join(", ") || "No value";
  const full = n >= MAX_PANELS;
  // The other panels at the same x as the active one (their read-outs at the shared cursor).
  const othersAtX: OtherPanel[] = rec.panels
    .map((p, i) => ({ p, i }))
    .filter(({ p }) => p.id !== act.id && live[p.id]?.sync && live[p.id]?.sync?.x === live[act.id]?.sync?.x)
    .map(({ p, i }) => ({ n: i + 1, title: titleOf(p), reading: live[p.id]?.reading ?? null }));
  /** Why panel p doesn't follow the active panel's zoom, if it doesn't: decided on the sync keys
   *  (the stored unit), said with the axes' labels as drawn ("Frequency (GHz)"). */
  const notSynced = (p: PanelState): string | null => {
    const mine = live[p.id]?.sync, theirs = live[act.id]?.sync;
    if (mine?.x === undefined || theirs?.x === undefined || mine.x === theirs.x) return null;
    return `x not synced: ${mine.labels?.x || mine.x || "?"}, not ${theirs.labels?.x || theirs.x || "?"}`;
  };
  const addMenu = (e: MouseEvent) => {
    const r = (e.currentTarget as HTMLElement).getBoundingClientRect();
    setMenu({
      x: r.left,
      y: r.bottom,
      items: [
        ...plottable.map((v) => ({
          label: `${v.label || v.name}${v.unit ? ` (${unitText(v.unit)})` : ""}`,
          disabled: full,
          onClick: () => addPanel({ values: [v.name] }),
        })),
        "-" as const,
        { label: "Open all", onClick: openAll, disabled: full || !notShown.length },
      ],
    });
  };
  // Open all (16.45): a panel for each value with axes not shown yet, up to MAX_PANELS
  const notShown = plottable.filter((v) => !rec.panels.some((p) => (p.spec.values ?? []).includes(v.name)));
  const openAll = () => {
    const room = MAX_PANELS - rec.panels.length;
    const added = notShown.slice(0, room);
    setRec((r) => r && { ...r, panels: [...r.panels, ...added.map((v) => freshPanel({ values: [v.name] }))], active: r.panels.length });
    const left = notShown.length - added.length;
    if (left > 0) toast(`${MAX_PANELS} panels at most: ${left} value${left === 1 ? "" : "s"} left out (${notShown.slice(room).map((v) => v.label || v.name).join(", ")}).`);
  };
  const panelEntries = (i: number): MenuEntry[] => [
    { label: "Move left", onClick: () => movePanel(i, i - 1), disabled: i === 0 },
    { label: "Move right", onClick: () => movePanel(i, i + 1), disabled: i === n - 1 },
    "-",
    { label: "Duplicate panel", onClick: () => duplicatePanel(i), disabled: full },
    { label: "Remove panel", onClick: () => removePanel(i), disabled: n <= 1, danger: true },
  ];
  const panelMenu = (e: MouseEvent, i: number) => {
    e.preventDefault();
    setMenu(menuAt(e, panelEntries(i)));
  };
  const valueMenu = (e: MouseEvent, name: string) => {
    e.preventDefault();
    setMenu(
      menuAt(e, [
        { label: "Show in a new panel", onClick: () => addPanel({ values: [name] }), disabled: full },
        { label: "Show only this value here", onClick: () => actApi.updateSpec({ values: [name], x: undefined, y: undefined, series: undefined }) },
      ]),
    );
  };
  const headMenu = (e: MouseEvent) => {
    const r = (e.currentTarget as HTMLElement).getBoundingClientRect();
    setMenu({
      x: r.right - 240,
      y: r.bottom,
      items: [
        { label: choosing ? "Drawing the Library picture…" : "Use as Library picture", disabled: choosing, onClick: () => void chooseAsPreview() },
        { label: "Copy path", onClick: () => void copyPath(info.path, toast) },
        { label: "Save the whole file as CSV…", onClick: () => setWholeCsv(true) },
        "-",
        { label: "Reset all", onClick: () => void forget() },
      ],
    });
  };
  // Keys 1–6 make a panel active (when no box has the focus).
  const onKeyDown = (e: KeyboardEvent) => {
    const t = e.target as HTMLElement;
    if (!several || /^(INPUT|SELECT|TEXTAREA)$/.test(t.tagName) || e.ctrlKey || e.metaKey || e.altKey) return;
    const k = Number(e.key);
    if (Number.isInteger(k) && k >= 1 && k <= n) {
      setActive(k - 1);
      (document.querySelectorAll(`[data-panel-index="${k - 1}"] .explore-overlay`)[0] as HTMLElement | undefined)?.focus();
      e.preventDefault();
    }
  };
  const dropOn = (e: DragEvent, i: number | null) => {
    const value = e.dataTransfer.getData(DRAG_VALUE), from = e.dataTransfer.getData(DRAG_PANEL);
    if (!value && from === "") return;
    e.preventDefault();
    if (value) {
      if (i === null) addPanel({ values: [value] });
      else valueToPanel(value, i);
    } else if (i !== null) movePanel(Number(from), i);
  };
  const allowDrop = (e: DragEvent) => {
    if (e.dataTransfer.types.includes(DRAG_VALUE) || e.dataTransfer.types.includes(DRAG_PANEL)) e.preventDefault();
  };
  /** What a panel shows, for the analyses in a tab: its values, the places of its curve, its plot. */
  const viewOf = (id: string, l: Live): PanelView => {
    const spec = l.resolved!.spec, c1 = l.reading?.cursors[0];
    const at = { ...(spec.index ?? {}), ...(c1?.index ?? {}) };
    delete at[spec.x ?? ""];
    const picked = Object.fromEntries(Object.entries(c1?.index ?? {}).filter(([a]) => a !== spec.x && !spec.slices?.some((s) => s.axis === a)));
    const p = rec.panels.find((q) => q.id === id);
    return {
      id,
      kind: l.resolved!.kind,
      cursor: !!c1,
      picked: c1 ? JSON.stringify(picked) : null,
      link: analysisLink(actionsOf(id), addPanel, valuesMade),
      values: (spec.values ?? []).filter((v) => !v.includes("/")),
      at: Object.fromEntries(Object.entries(at).filter((e): e is [string, number] => typeof e[1] === "number")),
      x: spec.x ?? null,
      settings: { select: p?.settings.select ?? null, ops: p?.settings.ops ?? null, ops_on: p?.settings.ops_on ?? null, equations: p?.settings.equations ?? null } as unknown as JsonObject,
      key: JSON.stringify([l.resolved!.session, spec.x, spec.y, spec.series, spec.complex, spec.values, info.version]),
    };
  };
  /** A panel shows the curve at `to`: its sliders move there, and the curve is drawn if it wasn't (the tab
   *  works on the curve you see). The place on the curves' own axis is kept for the tab (`at`). */
  const goToCurve = (id: string, to: Record<string, number>) => {
    const spec = live[id]?.resolved?.spec, p = rec.panels.find((q) => q.id === id);
    if (!spec || !p) return;
    const now = Object.entries(resultsOf(path).shown).find(([k, s]) => k.startsWith(`${id}|`) && s.all)?.[1].at;
    if (now && Object.entries(to).some(([a, i]) => now[a] !== undefined && now[a] !== i)) aboutOneCurve(path);
    const sliders = new Set((spec.slices ?? []).map((s) => s.axis));
    const moved = Object.fromEntries(Object.entries(to).filter(([a, i]) => sliders.has(a) && spec.index?.[a] !== i));
    const rest = Object.fromEntries(Object.entries(to).filter(([a]) => !sliders.has(a)));
    if (live[id]?.resolved?.kind === "heatmap" && spec.y && rest[spec.y] !== undefined) {
      // a map shows its row at cursor 1 (on the fitted place along x, where there is one)
      const known = Object.entries(resultsOf(path).shown).find(([k, s]) => k.startsWith(`${id}|`) && s.all)?.[1];
      const y = known?.all?.axes.find((a) => a.name === spec.y)?.data[rest[spec.y]];
      if (y !== undefined && y !== null) {
        const xlim = p.view?.xlim;
        const x = known!.points.find((q) => q.index === rest[spec.y!])?.x ?? p.cursors.at[0]?.x ?? (xlim ? (xlim[0] + xlim[1]) / 2 : 0);
        updatePanel(id, (s) => ({ ...s, cursors: { ...s.cursors, type: "cross", at: [{ x, y }, ...s.cursors.at.slice(1)] } }));
        delete rest[spec.y];
      }
    }
    if (JSON.stringify(resultsOf(path).at) !== JSON.stringify(rest)) changeResults(path, () => ({ at: Object.keys(rest).length ? rest : null }));
    const api = panelApi(id);
    if (Object.keys(moved).length) api.updateSpec({ index: { ...(spec.index ?? {}), ...moved } });
    // (a scatter plot's points aren't chosen curve by curve)
    for (const [axis, i] of live[id]?.resolved?.kind === "scatter" ? [] : Object.entries(rest)) {
      const chosen = p.settings.select?.[axis];
      if (chosen && !chosen.includes(i)) api.updateSettings({ select: { ...p.settings.select, [axis]: [...chosen, i].sort((a, b) => a - b) } });
    }
  };
  // Panels of results (a fitted parameter over the swept axes) and the panel of the curves they are of follow each
  // other: the active one leads, so they can't chase each other.
  const source = sourceOf(info, rec.panels, live, act.id);
  const about = source ?? act;
  const aboutLive = live[about.id] ?? NO_LIVE;
  const besides = resultPanels(info, rec.panels, live, about.id);
  const leading: Leading = source
    ? { lead: "point", to: source.id, at: pointOf(live[act.id], info) }
    : { lead: "curve", from: act.id, panels: besides.map((q) => q.id) };
  const addBeside = (value: string, map: boolean) => {
    const here = besides[0];
    const spec: PlotSpec = { values: [value], kind: map ? "heatmap" : "curve" };
    if (here) panelApi(here.id).updateSpec({ values: [value] });
    else if (full) toast(`At most ${MAX_PANELS} panels: remove one first.`, "info");
    else addPanel(spec, true);
  };
  const nameOf = (name: string) => info.axes.find((a) => a.name === name)?.label || info.values.find((v) => v.name === name)?.label || name;
  const unitOf = (name: string | null | undefined) => info.axes.find((a) => a.name === name)?.unit ?? "";
  const cursorPanel = resolved && (
    <CursorPanel
      kind={resolved.kind}
      noCutOut={resolved.spec.levels ? (actLive.reading?.cursors[0]?.cuts_why ?? "") : ""}
      cursors={act.cursors}
      onCursors={actApi.onCursors}
      reading={actLive.reading}
      actions={actActions}
      onBack={act.back ? actApi.onBack : null}
      others={rec.sync.cursors ? othersAtX : []}
      file={{ path: info.path, name: info.name, id: info.id }}
      onSaveCut={(which) => {
        // the active panel's cut first, then the other panels' (the dialog says which can join)
        const ids = [act.id, ...rec.panels.filter((q) => q.id !== act.id).map((q) => q.id)];
        const sources = ids.map((i): ExportSource | null => {
          const s = actionsOf(i).current?.cutSource(which) ?? null;
          return s && { ...s, name: `Panel ${rec.panels.findIndex((q) => q.id === i) + 1}` };
        });
        if (!sources[0]) return onError("Place cursor 1 first.");
        setExporting(sources.filter((x): x is ExportSource => !!x));
      }}
    />
  );
  return (
    <div className={"explore-tab" + (ctlOpen ? " controls-open" : "")} onKeyDown={onKeyDown}>
      <FileHead
        title={info.title || info.name}
        path={info.path}
        onContextMenu={onMenu}
        status={
          isLive(info.path) ? (
            <MeasuringStatus path={info.path} />
          ) : !info.read_only ? (
            <NotSavedCount values={info.values} />
          ) : (
            info.read_only && (
              <span className="file-read-only small" title={info.read_only.note}>
                read-only ·{" "}
                <button className="link small" onClick={() => void askConvert(toast, [info.path])}>
                  Convert to .lbd…
                </button>
              </span>
            )
          )
        }
        actions={
          <>
            <button className="primary" onClick={openFigure} disabled={!!notInFigure(info.path)} title={notInFigure(info.path) ?? "Make a figure of this file: styles and export"}>
              Open in Figure
            </button>
            <button className="ib" aria-label="Show in folder" title="Show in folder" onClick={() => api.reveal(info.path).catch((e) => onError(e.message))}>
              <Icon name="folder" />
            </button>
            <button className="ib" aria-label="File info" title="About this file: its description and details (the Inspector's About tab)" onClick={() => insp.show("about")}>
              <Icon name="info" />
            </button>
            <button className="ib" aria-label="Labels" title="Labels: star, project, users, tags, comment" onClick={() => insp.show("labels")}>
              <Icon name="tag" />
            </button>
            <button className="ib" aria-label="More" aria-haspopup="menu" title="More: Library picture, Reset all" onClick={headMenu}>
              <Icon name="more" />
            </button>
          </>
        }
      />
      {updating && <Note className="disk-note">{updating}</Note>}
      {gone && !updating && (
        // the same words as the Figure page (F-1609: "This plot can't be shown" instead)
        <Note className="disk-note">The file is gone (deleted, moved, or being written again). This shows it as it was, and updates when it is back.</Note>
      )}
      {plottable.length === 0 ? (
        <div className="explore-body numbers">
          <div className="numbers-only" role="status">
            <p>This file has only single numbers, so there is nothing to explore:</p>
            <ul>
              {info.values.map((v) => (
                <li key={v.name}>
                  {v.label || v.name} = {v.text ?? "?"}
                </li>
              ))}
            </ul>
          </div>
          <FileDetails info={info} metaFilter layout="library" />
        </div>
      ) : (
        <div
          className={`explore-body panel-${inspPlace}`}
          ref={(el) => {
            bodyRef.current = el;
            setBodyEl(el);
          }}
          style={bodySizes}
        >
          <div className="explore-scrim" ref={scrimRef} onClick={() => setCtlOpen(false)} />
          <div className="ex-handle ctl-handle" aria-label="Width of the controls" title="Drag to change the width · Double-click: the default" {...ctlSize.handle} />
          <aside className="explore-controls" ref={ctlRef} aria-label="Controls">
            <ExploreControls
              heading={several ? `Panel ${rec.active + 1}: ${titleOf(act)}` : null}
              info={info}
              resolved={resolved}
              asked={act.spec}
              settings={act.settings}
              stat={act.stat}
              onStat={actApi.onStat}
              listOpen={act.listOpen}
              opsInfo={actLive.opsInfo}
              failed={actLive.failed}
              onOpenInFigure={openFigure}
              angle={act.view?.angle as Angle | undefined}
              colourFactor={actLive.sync?.shown?.color?.factor}
              setAngle={(a) => actActions.current?.setAngle(a)}
              calculate={(what, index) => actActions.current?.calculate(what, index) ?? Promise.reject(new Error("the plot isn't open yet"))}
              analysis={(kind) => (
                <AnalysisPanel
                  key={act.id}
                  kind={kind}
                  link={analysisLink(actActions, addPanel, valuesMade)}
                  remembered={act.analysis}
                  onRemember={actApi.onAnalysis}
                  added={act.analyses ?? []}
                  onAdded={actApi.onAnalyses}
                  positions={(actLive.resolved?.spec.slices ?? []).reduce((n, sl) => n * sl.length, 1)}
                  selected={kind === "heatmap" ? actLive.reading?.cursors[0]?.at?.[1] : actLive.reading?.cursors[0]?.trace}
                />
              )}
              onListOpen={actApi.onListOpen}
              updateSpec={actApi.updateSpec}
              updateSettings={actApi.updateSettings}
              onValueMenu={valueMenu}
              onAsCurves={(name) => (full ? toast(`At most ${MAX_PANELS} panels: remove one first.`, "info") : addPanel({ values: [name], kind: "curve" }))}
              crange={actLive.crange ?? null}
              sidesOn={act.cursors.cuts}
              contrast={
                resolved?.kind === "heatmap" ? (
                  <Contrast
                    load={() => actActions.current?.histogram(act.settings) ?? Promise.resolve(null)}
                    loadKey={JSON.stringify([resolved.session, resolved.spec, act.settings.select ?? null, act.settings.cscale ?? null, info.version, act.settings.crange ?? null, live[act.id]?.crange?.state ?? null, numberSettings(act.settings)])}
                    clim={act.settings.clim ?? [null, null]}
                    onClim={(c) => actApi.updateSettings({ clim: c })}
                  />
                ) : null
              }
            />
          </aside>
          <div className="panels">
            <div className="panel-bar" onDragOver={allowDrop} onDrop={(e) => dropOn(e, null)}>
              <SidebarToggle open={ctlOpen} onToggle={() => setCtlOpen((o) => !o)} name="the controls" what="what to plot, display, processing" className="controls-toggle" />
              <button onClick={addMenu} title={full ? `At most ${MAX_PANELS} panels` : "Show a value in a new panel (or drag a value here)"}>
                + Panel ▾
              </button>
              {several && (
                <span className="segmented-icons" role="radiogroup" aria-label="Layout">
                  {(["side", "stacked"] as const).map((l) => (
                    <button
                      key={l}
                      className="ib"
                      role="radio"
                      aria-checked={rec.layout === l}
                      aria-label={l === "side" ? "side by side" : "stacked"}
                      title={l === "side" ? "Side by side" : "Stacked"}
                      onClick={() => setRec((r) => r && { ...r, layout: l })}
                    >
                      <Icon name={l === "side" ? "side" : "stacked"} />
                    </button>
                  ))}
                </span>
              )}
              {several && (
                <span className="panel-sync" title="What the panels share: zoom along x or y, the sliders, the cursors">
                  {(["x", "y", "sliders", "cursors"] as const).map((k) => (
                    <button
                      key={k}
                      className="chip toggle-chip"
                      role="checkbox"
                      aria-checked={rec.sync[k]}
                      aria-label={`Sync ${k}`}
                      title={SYNC_TIPS[k]}
                      onClick={() => toggleSync(k)}
                    >
                      <Icon name="link" /> {k}
                    </button>
                  ))}
                </span>
              )}
              {tooNarrow && <span className="muted small stack-note" title="Stacked for now: side by side each panel would be too narrow. Hide the Inspector or the files, or widen the window">too narrow</span>}
              <span className="spacer" />
              <DrawResults path={path} kind={resolved?.kind} panels={rec.panels.map((p) => p.id)}>
                <button className="ib" aria-label="Mouse and keys" title="Mouse and keys (?)" onClick={() => actActions.current?.help()}>
                  <Icon name="help" />
                </button>
              </DrawResults>
            </div>
            <div
              ref={gridRef}
              className={"panel-grid" + (several ? " several" : "") + (rows > 1 ? " rows" : "")}
              style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))`, gridTemplateRows: `repeat(${rows}, minmax(${leastHeight}px, 1fr))` }}
            >
              {rec.panels.map((p, i) => {
                const pa = panelApi(p.id);
                const note = rec.sync.x && i !== rec.active ? notSynced(p) : null;
                return (
                  <section
                    key={p.id}
                    className={"panel" + (several && i === rec.active ? " active" : "")}
                    data-panel-index={i}
                    aria-label={several ? `Panel ${i + 1}` : undefined}
                    onPointerDownCapture={() => setActive(i)}
                    onDragOver={allowDrop}
                    onDrop={(e) => dropOn(e, i)}
                  >
                    {live[p.id]?.resolved && <PanelResults path={path} panel={viewOf(p.id, live[p.id])} starting={p.id === about.id && insp.open && insp.tab.startsWith("analysis:")} />}
                    <ExploreView
                      empty={p.spec.values?.length === 0}
                      key={`${viewKey}-${panelKeys[p.id] ?? 0}`}
                      active={!several || i === rec.active}
                      info={info}
                      spec={p.spec}
                      version={info.version}
                      gone={gone}
                      onOpened={(o) => {
                        delete shownBefore.current[p.id];
                        setLive(p.id, { resolved: o, failed: null });
                      }}
                      onRefused={(why) => {
                        const was = shownBefore.current[p.id];
                        delete shownBefore.current[p.id];
                        if (!was) return false;
                        updatePanel(p.id, () => was);
                        toast(`${why.charAt(0).toUpperCase() + why.slice(1)}. The plot stays as it was.`, "error");
                        return true;
                      }}
                      onFailed={(m) => setLive(p.id, { failed: m })}
                      onShown={onShown}
                      onError={(m) => (several ? onError(`Panel ${i + 1}: ${m}`) : onError(m))}
                      settings={p.settings}
                      stat={p.stat}
                      redraw={looks}
                      initialView={p.view}
                      onView={pa.onView}
                      followData={p.follow ?? followDefault}
                      onFollowData={pa.onFollowData}
                      cursors={p.cursors}
                      onCursors={pa.onCursors}
                      onReading={(a) => setLive(p.id, { reading: a })}
                      actions={actionsOf(p.id)}
                      onStepSlider={pa.onStepSlider}
                      onShowCut={pa.onShowCut}
                      onOpsInfo={(o) => setLive(p.id, { opsInfo: o })}
                      follow={follows[p.id] ?? null}
                      onUserView={(v) => onUserView(p.id, v)}
                      dataItems={() => dataItems(p.id)}
                      onOpenInFigure={openFigure}
                      panelItems={() => panelEntries(i)}
                      title={
                        <div
                          className="panel-title"
                          draggable={several}
                          onDragStart={(e) => e.dataTransfer.setData(DRAG_PANEL, String(i))}
                          onContextMenu={several ? (e) => panelMenu(e, i) : undefined}
                          title={several ? `${titleOf(p)}\nDrag to move this panel; right-click for more` : titleOf(p)}
                        >
                          {several && <span className="panel-num">{i + 1}</span>}
                          <span className="panel-name">{titleOf(p)}</span>
                          {note && <span className="panel-note muted small" title={note}>{note}</span>}
                          {several && (
                            <RemoveButton what={`panel ${i + 1}`} title="Remove this panel" onClick={() => removePanel(i)} />
                          )}
                        </div>
                      }
                      onSync={(sy) => {
                        const old = liveRef.current[p.id]?.sync;
                        if (!old || JSON.stringify(old) !== JSON.stringify(sy)) setLive(p.id, { sync: sy });
                      }}
                      onCrange={(c) => {
                        if (JSON.stringify(liveRef.current[p.id]?.crange ?? null) !== JSON.stringify(c ?? null)) setLive(p.id, { crange: c });
                      }}
                    />
                  </section>
                );
              })}
            </div>
          </div>
          <SidePanel
            name="the Inspector"
            storageKey={INSPECTOR_KEY}
            state={insp}
            place={inspPlace}
            short={inspShort}
            area={bodyEl}
            width={300}
            height={190}
            // (an analysis's tab stays: it is what the parameters beside the curve were asked from)
            keep={several && !insp.tab.startsWith("analysis:") ? PANEL_BAR_PX + rows * (leastHeight + PANEL_GAP_PX) : 0}
            className="explore-inspector"
            tabs={[
              { id: "about", label: "About", content: () => <FileDetails info={info} part="about" /> },
              { id: "cursors", label: "Cursors", content: () => (act.spec.values?.length === 0 ? <p className="muted small">{NO_VALUE}</p> : null) ?? cursorPanel ?? <p className="muted small">Opening…</p> },
              { id: "file", label: "Values & axes", content: () => <FileDetails info={info} layout="library" part="tables" /> },
              { id: "meta", label: "Metadata", content: () => <FileDetails info={info} metaFilter layout="library" part="meta" /> },
              { id: "labels", label: "Labels", content: () => <FileLabels path={path} /> },
              ...(resolved
                ? analysisTabs.map(({ tab, offered }) => ({
                    id: `analysis:${tab}`,
                    label: tab,
                    room: 350,
                    content: () => (act.spec.values?.length === 0 ? <p className="muted small">{NO_VALUE}</p> : (
                      <AnalysisTab
                        path={path}
                        tab={tab}
                        offered={offered}
                        panel={aboutLive.resolved ? viewOf(about.id, aboutLive) : viewOf(act.id, actLive)}
                        labels={nameOf}
                        units={{ x: unitOf((aboutLive.resolved ?? resolved).spec.x) }}
                        axesOf={(value) => axesOfValue(info, value)}
                        onAlong={(x) => {
                          const shown = aboutLive.resolved ?? resolved;
                          const { x: was, y } = shown.spec;
                          panelApi(about.id).updateSpec(shown.kind === "heatmap" && x === y ? { x, y: was } : { x, y: undefined, series: undefined, select: undefined });
                        }}
                        onAt={(to) => goToCurve(about.id, to)}
                        beside={besides[0]?.spec.values?.[0] ?? null}
                        onBeside={(value, map) => (value ? addBeside(value, map) : besides.forEach((q) => removePanel(rec.panels.indexOf(q))))}
                        resultsOf={source ? null : (valueOf(info, act.spec.values?.[0])?.group?.of ?? null)}
                        onSource={(of) => addPanel({ values: [of.value], kind: of.across ? "heatmap" : "curve", x: of.along, ...(of.across ? { y: of.across } : {}) }, true)}
                        onValues={() => void valuesMade()}
                      />
                    )),
                  }))
                : []),
            ]}
            // plan 30d: the plugins' tabs for Explore (from their manifests), while they are on
            plugins={{ page: "explore", path }}
          />
        </div>
      )}
      <FollowResults path={path} follow={leading} goTo={goToCurve} mark={(id, spec, cursor) => {
        const q = rec.panels.find((p) => p.id === id);
        if (!q) return;
        const r = live[id]?.resolved?.spec;
        const index = Object.fromEntries(Object.entries(spec).filter(([a, i]) => r?.slices?.some((s) => s.axis === a) && r.index?.[a] !== i));
        if (Object.keys(index).length) panelApi(id).updateSpec({ index: { ...(r?.index ?? {}), ...index } });
        if (cursor) updatePanel(id, (s) => ({ ...s, cursors: { ...s.cursors, type: "cross", at: [cursor], active: 0 } }));
      }} live={live} />
      {menu && <ContextMenu menu={menu} onClose={() => setMenu(null)} />}
      {exporting && (
        <ExportDialog
          sources={exporting}
          onClose={() => setExporting(null)}
          onSaved={(paths) => toast(`Saved ${paths.join(", ")}`)}
        />
      )}
      {wholeCsv && <ExportDialog sources={[]} file={path} onClose={() => setWholeCsv(false)} onSaved={(paths) => toast(`Saved ${paths.join(", ")}`)} />}
    </div>
  );
}

type InspectorTab = "about" | "cursors" | "file" | "meta" | "labels";
const INSPECTOR_TABS: [InspectorTab, string][] = [
  ["about", "About"],
  ["cursors", "Cursors"],
  ["file", "Values & axes"],
  ["meta", "Metadata"],
  ["labels", "Labels"],
];
/** The panel bar's sync chips: what each shares between panels. */
const SYNC_TIPS = {
  x: "x: panels with the same horizontal axis (label and unit) zoom and pan together along it; their vertical axes stay their own",
  y: "y: panels with the same vertical axis zoom and pan together along it (curves: the same unit; maps: the same axis)",
  sliders:
    "sliders: a slider chooses the step of an axis that isn't drawn. " +
    "Panels with a slider of the same axis show the same step: moving one moves the others (by stored step)",
  cursors: "cursors: panels with the same horizontal axis share the cursors' positions (each reads its own value there)",
} as const;
const INSPECTOR_KEY = "lbd-explore-inspector";
const SIDE_BY_SIDE_PX = 380; // a panel's least width side by side
const ONE_WIDE_PX = 260; // stacked two wide, a panel narrower than this: one wide
const PANEL_BAR_PX = 48; // the bar above the panels, with the margins around both (styles.css .panels)
const PANEL_GAP_PX = 8;

/** Units as written for people: V^2 → V², Hz^-1 → Hz⁻¹. */
export function unitText(unit: string): string {
  const sup: Record<string, string> = { "0": "⁰", "1": "¹", "2": "²", "3": "³", "4": "⁴", "5": "⁵", "6": "⁶", "7": "⁷", "8": "⁸", "9": "⁹", "-": "⁻" };
  return unit.replace(/\^(-?\d+)/g, (_, p: string) => [...p].map((c) => sup[c] ?? c).join(""));
}

// ---- what to plot, and how ------------------------------------------------------------------------

interface ControlsProps {
  /** "Panel 2: Q" when there are several panels. */
  heading: string | null;
  /** A map with a slider: where its colours come from, and how far every slice's range is. */
  crange?: ExploreFrameMeta["crange"];
  info: FileInfo;
  resolved: ExploreOpen | null;
  /** What the panel asks for (its own plot settings): what the controls show when it was refused. */
  asked: PlotSpec;
  settings: ViewSettings;
  updateSpec: (patch: PlotSpec) => void;
  updateSettings: (patch: ViewSettings) => void;
  children?: ReactNode;
  /** The contrast control (maps), in the Colour section. */
  contrast?: ReactNode;
  listOpen?: boolean;
  onListOpen: (open: boolean) => void;
  opsInfo: OpsInfo | null;
  calculate: (what: "delay" | "rotation", index: number) => Promise<number>;
  /** A value's right-click menu (new panel, only this value). */
  onValueMenu: (e: MouseEvent, name: string) => void;
  /** A value this plot type can't draw, as curves in a panel of its own. */
  onAsCurves: (name: string) => void;
  /** How a pixel shows several map cells (Display). */
  stat: ReduceStat;
  onStat: (s: ReduceStat) => void;
  /** The plot couldn't be opened: why. */
  failed?: string | null;
  onOpenInFigure: () => void;
  angle?: Angle;
  setAngle: (a: Partial<Angle> | null) => void;
  /** The strips beside the plot are shown (a scatter plot: its side histograms). */
  sidesOn?: boolean;
  /** A map's colour bar: numbers shown per file number (its unit prefix), for the colour range's boxes. */
  colourFactor?: number;
  /** Processing → Analysis for the plot type shown (plan 30, 3a): nothing without a plugin's. */
  analysis?: (kind: string) => ReactNode;
}

const valueOf = (info: FileInfo, name: string | undefined) => info.values.find((v) => v.name === name);

/** The panel showing the curves that the results drawn in panel `id` are of, or null: `id` draws none, or no panel
 *  shows them (in that direction). */
function sourceOf(info: FileInfo, panels: PanelState[], live: Record<string, Live>, id: string): PanelState | null {
  const of = valueOf(info, live[id]?.resolved?.spec.values?.[0])?.group?.of;
  if (!of) return null;
  return panels.find((q) => showsCurvesOf(live[q.id]?.resolved?.spec, of)) ?? null;
}
const showsCurvesOf = (spec: PlotSpec | undefined, of: ResultsOf) => !!spec?.values?.includes(of.value) && spec.x === of.along && (!of.across || spec.y === of.across);

/** The panels of results of the curves panel `id` shows. */
function resultPanels(info: FileInfo, panels: PanelState[], live: Record<string, Live>, id: string): PanelState[] {
  const spec = live[id]?.resolved?.spec;
  return panels.filter((q) => {
    // (as asked: a panel just added isn't open yet)
    const of = q.id === id ? null : valueOf(info, (q.spec.values ?? live[q.id]?.resolved?.spec.values)?.[0])?.group?.of;
    return !!of && showsCurvesOf(spec, of);
  });
}

/** The point chosen in a panel of results: its sliders' places and cursor 1's, by axis. */
function pointOf(l: Live | undefined, info: FileInfo): Record<string, number> {
  const spec = l?.resolved?.spec, axes = new Set(valueOf(info, spec?.values?.[0])?.axes ?? []);
  const at = { ...(spec?.index ?? {}), ...(l?.reading?.cursors[0]?.index ?? {}) };
  const sliders = new Set((spec?.slices ?? []).map((s) => s.axis));
  return Object.fromEntries(Object.entries(at).filter(([a, i]) => typeof i === "number" && axes.has(a) && (sliders.has(a) || l?.reading?.cursors[0]?.index[a] !== undefined)));
}

/** The axes of a value that have more than one point, with their words: the directions it can be analysed
 *  in, and what is left over. */
function axesOfValue(info: FileInfo, value: string): { name: string; label: string; length: number }[] {
  const v = info.values.find((x) => x.name === value) ?? info.values.find((x) => x.name === value.replace(/\.[^.]*$/, ""));
  return (v?.axes ?? []).flatMap((name) => {
    const a = info.axes.find((x) => x.name === name);
    return a && a.length > 1 ? [{ name, label: a.label || name, length: a.length }] : [];
  });
}

/** A panel's analysis link (its ExploreView's `actions.analysis`), the panel fixed: a drawing
 *  cleared later goes from the panel it was drawn on. */
function analysisLink(ref: MutableRefObject<ExploreActions | null>, addPanel: (spec: PlotSpec) => void,
                      valuesMade: () => Promise<void>): AnalysisLink {
  return {
    call: (fn) => ref.current?.analysis.call(fn) ?? Promise.reject(new Error("the plot isn't open yet")),
    context: () => ref.current?.analysis.context() ?? { xlim: null, cursorsX: [] },
    show: (d) => ref.current?.analysis.show(d),
    showResults: (d) => ref.current?.analysis.showResults?.(d),
    // plan 35 §9: a value an analysis made, as a panel of its own (its plot type: the data's for a
    // value on the data's points, else what LBD chooses for its axes)
    openPanel: (values, kind) => addPanel(kind ? { values, kind } : { values }),
    valuesMade,
  };
}

/** A panel's looks as a StyleLook (plotOwn.ts) for the shared Display controls: `rcparams.<name>`
 *  read from the panel's own (`settings.rcparams`) over `below` (what the plot type starts with). */
function exploreLook(settings: ViewSettings, below: ExploreOpen["looks"] | undefined, updateSettings: (patch: ViewSettings) => void): StyleLook {
  type Own = NonNullable<ViewSettings["rcparams"]>;
  const name = (path: string[]) => (path[0] === "rcparams" && path.length === 2 ? (path[1] as keyof Own) : null);
  const lower = (path: string[]) => {
    const k = name(path);
    return k ? (below?.[k] as Json | undefined) : undefined;
  };
  return {
    at: (path) => {
      const k = name(path);
      return k ? ((settings.rcparams?.[k] as Json | undefined) ?? lower(path)) : undefined;
    },
    below: lower,
    set: (path, value) => {
      const k = name(path);
      if (!k) return;
      const own: Record<string, Json> = { ...(settings.rcparams ?? {}) };
      if (value === undefined) delete own[k];
      else own[k] = value;
      updateSettings({ rcparams: Object.keys(own).length ? (own as Own) : undefined });
    },
  };
}

/** The most bins of a side histogram (as the server's `scatter.SIDE_BINS`: a strip is about this many pixels). */
const SIDE_BINS_MOST = 100;

/** Display → Side histograms: Bins (plan 26 item 6): Auto (empty) or a number from 2 to 100, the
 * same on both sides. Kept with the panel's view (the catalog), never in the file. */
function SideBins({ bins, onBins }: { bins: number | undefined; onBins: (bins: number | undefined) => void }) {
  const [text, setText] = useState(bins === undefined ? "" : String(bins));
  useEffect(() => setText(bins === undefined ? "" : String(bins)), [bins]);
  const n = Number(text);
  const fine = text.trim() === "" || (Number.isInteger(n) && n >= 2 && n <= SIDE_BINS_MOST);
  return (
    <label className="field">
      <span>Side histograms: Bins</span>
      <input
        aria-label="Side histograms: Bins"
        inputMode="numeric"
        placeholder="Auto"
        value={text}
        aria-invalid={!fine}
        title={`Empty: Auto, chosen from the points in view. Otherwise a whole number, 2 to ${SIDE_BINS_MOST}, on both sides.`}
        onChange={(e) => {
          const t = e.target.value;
          setText(t);
          const v = Number(t);
          if (t.trim() === "") onBins(undefined);
          else if (Number.isInteger(v) && v >= 2 && v <= SIDE_BINS_MOST) onBins(v);
        }}
      />
      {!fine && <Problem inline>A whole number from 2 to {SIDE_BINS_MOST}, or empty for Auto.</Problem>}
    </label>
  );
}

/** The sections of the controls that are open (this browser); Data is open at first. */
const SECTIONS_KEY = "lbd-explore-sections";
/** Ask the panel's controls to open a section, e.g. "processing". */
export const OPEN_SECTION_EVENT = "lbd-explore-open-section";

function ExploreControls({ heading, info, resolved, asked, settings, updateSpec, updateSettings, children, contrast, listOpen, onListOpen, opsInfo, calculate, onValueMenu, onAsCurves, stat, onStat, failed, onOpenInFigure, crange, angle, setAngle, sidesOn, colourFactor, analysis }: ControlsProps) {
  // the sections: Data open at first; another part of the panel can open one (the note line's
  // "N operations not applied", 20.15)
  const [sections, setSection] = useFolds(SECTIONS_KEY, { data: true }, OPEN_SECTION_EVENT);
  const row = useKindOf(resolved?.kind ?? asked.kind);
  if (!resolved)
    return failed || asked.values?.length === 0 ? (
      // the controls that can fix it stay (F-1516): the reason in view, the values and the plot
      // type of what was asked; the rest comes back once a plot is shown
      <div className="controls">
        {heading && <h2 className="panel-heading">{heading}</h2>}
        {failed && asked.values?.length !== 0 && (
          <Problem className="controls-problem">
            <strong>This plot can't be shown:</strong> {failed.charAt(0).toUpperCase() + failed.slice(1)}
          </Problem>
        )}
        <label className="field">
          <span>Plot type</span>
          <PlotKindSelect path={info.path} value={asked.kind ?? ""} first={asked.values?.[0]} offered={info.values.map((v) => v.name).join("|")} page="explore" onChoose={(k) => updateSpec({ kind: k })} />
        </label>
        <fieldset className="field">
          <legend>Values</legend>
          <ValueGroups values={info.values.filter((v) => v.shape.length > 0)} on={(n) => (asked.values ?? []).includes(n)} render={(v) => {
              const on = (asked.values ?? []).includes(v.name);
              return (
                <label key={v.name} className="check">
                  <input
                    type="checkbox"
                    checked={on}
                    onChange={(e) => updateSpec({ values: e.target.checked ? [...(asked.values ?? []), v.name] : (asked.values ?? []).filter((n) => n !== v.name) })}
                  />
                  {v.label || v.name}
                  {v.unit ? ` (${unitText(v.unit)})` : ""}
                </label>
              );
            }} />
        </fieldset>
        <button onClick={onOpenInFigure} disabled={!!notInFigure(info.path)} title={notInFigure(info.path) ?? undefined}>
          Open in Figure
        </button>
      </div>
    ) : (
      <div className="controls muted small">Opening…</div>
    );
  const r = resolved.spec;
  const kind = resolved.kind;
  const Display = kindOf(kind).display; // the plot type's look options (16.47)
  const values = r.values ?? [];
  const byName = new Map(info.values.map((v) => [v.name, v]));
  // a variable sweep's curves: the axes and values as drawn, on their real axes (16.41)
  const real = r.real_axes;
  const label = (name: string) => {
    const a = real?.axes.find((x) => x.name === name) ?? drawnAxes(info).find((x) => x.name === name) ?? byName.get(name);
    return a ? (a.label || a.name).replace(/ \(point number\)$/, r.levels || real ? "" : " (point number)") : name;
  };
  const anyComplex = values.some((n) => byName.get(n)?.complex);
  const along = (r as PlotSpec & { along?: string }).along ?? r.x;
  // the traces that can be chosen: one per position of the series axis (curves) or map row
  const traceAxis = kind === "curve" ? r.series : kind === "heatmap" ? r.y : undefined;
  // curves of values with series axes of their own (plan 43): one list per axis
  const traceAxes = [
    ...new Set(
      [traceAxis, ...(kind === "curve" ? Object.values(r.curves_of ?? {}).map((c) => c.series) : [])].filter(
        (a): a is string => !!a && a !== "none",
      ),
    ),
  ];
  const scales = row.scales ?? ["x", "y"];
  const clim = settings.clim ?? [null, null];

  // Grid and Show points (plan 28a §6): the panel's own looks (its view settings' rcparams), over the
  // looks this plot type starts with (the server's `looks`: Settings → Explore, else Explore's style)
  const look = exploreLook(settings, resolved.looks, updateSettings);
  const opsCount = (settings.ops ?? []).length + Object.values(settings.equations ?? {}).filter(Boolean).length;
  // operations and equations that don't run on this plot type (20.15): seen without opening the section
  const notRun = notApplied(settings.ops, settings.ops_on, opsInfo);
  return (
    <div className="controls">
      {heading && <h2 className="panel-heading">{heading}</h2>}
      <Fold kind="card" name="data" title="Data" help={<HelpLink page="viewer/explore.html" topic="Explore's controls" />} open={!!sections.data} onToggle={setSection}>
      <DataForm
        page="explore"
        info={info}
        kind={kind}
        spec={r}
        select={settings.select}
        update={updateSpec}
        kindProps={{ settings, updateSettings, angle, setAngle, look }}
        asCurves={onAsCurves}
        valueProps={(v, why) => ({
          draggable: true,
          onDragStart: (e) => e.dataTransfer.setData(DRAG_VALUE, v.name),
          onContextMenu: (e) => onValueMenu(e, v.name),
          title:
            why === "third"
              ? "A third unit: clicking shows it here instead (or right-click: in another panel)"
              : why === "other-axes"
                ? "Different axis: clicking shows it here instead (or right-click: in another panel)"
                : "Drag onto a panel to show it there; right-click for more",
        })}
        afterControls={(crange?.from === "histogram" || crange?.from === "scatter") && crange.state === "working" && <p className="small muted">Counting… {Math.round((crange.fraction ?? 0) * 100)} %</p>}
        afterSlices={
          traceAxes.length ? (
            <>
              {traceAxes.map((axis) => (
                <AxisSelect
                  key={axis}
                  path={info.path}
                  version={info.version}
                  axis={axis}
                  title={kind === "curve" ? `Curves shown (${label(axis)})` : `Rows in the map (${label(axis)})`}
                  chosen={settings.select?.[axis] ?? null}
                  onChange={(chosen) => updateSettings({ select: chooseCurves(settings.select, axis, chosen) })}
                  open={axis === traceAxis ? listOpen : undefined}
                  onOpen={axis === traceAxis ? onListOpen : undefined}
                />
              ))}
            </>
          ) : null
        }
      />

      </Fold>

      {(scales.length > 0 || kind === "heatmap" || Display) && (
      <Fold kind="card" name="display" title="Display" help={<HelpLink page="viewer/explore.html" anchor="scales-colours-and-limits" topic="scales, colours and limits" />} open={!!sections.display} onToggle={setSection}
               badge={settings.xscale === "log" || settings.yscale === "log" || settings.cscale === "log" ? "log" : undefined}>
      {Display && <Display info={info} spec={r} resolved={r} update={updateSpec} settings={settings} updateSettings={updateSettings} page="explore" angle={angle} setAngle={setAngle} look={look} />}
      {kind === "scatter" && sidesOn && <SideBins bins={settings.side_bins} onBins={(b) => updateSettings({ side_bins: b })} />}
      <fieldset className="field">
        <legend>Scales</legend>
        {scales.includes("x") && (
        <label className="check">
          <input type="checkbox" checked={settings.xscale === "log"} onChange={(e) => updateSettings({ xscale: e.target.checked ? "log" : "linear" })} />
          Log x
        </label>
        )}
        {scales.includes("y") && (
        <label className="check">
          <input type="checkbox" checked={settings.yscale === "log"} onChange={(e) => updateSettings({ yscale: e.target.checked ? "log" : "linear" })} />
          Log y
        </label>
        )}
        {kind === "heatmap" && (
          <label className="check">
            <input type="checkbox" checked={settings.cscale === "log"} onChange={(e) => updateSettings({ cscale: e.target.checked ? "log" : "linear" })} />
            Log colour
          </label>
        )}
      </fieldset>
            {kind === "heatmap" && (
        <fieldset className="field">
          <legend>Colour</legend>
          <div className="row-controls">
            <select aria-label="Colour map" value={settings.cmap ?? ""} onChange={(e) => updateSettings({ cmap: e.target.value || undefined })}>
              <option value="">(the style's)</option>
              {CMAPS.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
            <label className="check">
              <input type="checkbox" checked={!!settings.invert} onChange={(e) => updateSettings({ invert: e.target.checked })} />
              Invert
            </label>
          </div>
          {(r.slices ?? []).length > 0 && (
            <div className="field crange-field">
              <span>Colour range over</span>
              <Segmented
                name="crange"
                label="Colour range over"
                value={settings.crange ?? "slice"}
                options={[
                  ["slice", "This slice", "Each slider position has its own colour range: every step shows its full contrast, but a colour means another number at each step"],
                  ["all", "All slices", "The range of every slider position: a colour means the same number at every step, so moving the slider shows the change"],
                ]}
                onChange={(v) => updateSettings({ crange: v })}
              />
              {crange?.state === "working" && (
                <span className="muted small" role="status">
                  Working out every slice's range: {Math.round((crange.fraction ?? 0) * 100)} % of {crange.slices} slices; until then this slice's.
                </span>
              )}
              {crange?.state === "failed" && <Problem inline>{crange.error}</Problem>}
            </div>
          )}
          <NumberRange
            label="Colour range"
            value={clim}
            log={settings.cscale === "log"}
            factor={colourFactor}
            onChange={(v) => updateSettings({ clim: v[0] === null && v[1] === null ? undefined : v })}
          />
          {contrast}
        </fieldset>
      )}
      {kind === "heatmap" && !r.levels && (
        <label className="field" title="When a screen pixel stands for several cells, what it shows">
          <span>Several cells per pixel</span>
          <select aria-label="Several cells per pixel" value={stat} onChange={(e) => onStat(e.target.value as ReduceStat)}>
            <option value="max">max (peaks stay)</option>
            <option value="min">min (dips stay)</option>
            <option value="mean">mean</option>
          </select>
        </label>
      )}
      </Fold>
      )}

      <Fold kind="card" name="processing" title="Processing" help={<HelpLink page="viewer/operations.html" topic="operations and equations" />} open={!!sections.processing} onToggle={setSection}
               badge={opsCount ? `${opsCount} on${notRun ? ` · ${notRun} not applied` : ""}` : undefined}>
      {<Operations
        kind={kind}
        xLabel={label(along ?? r.x ?? "x")}
        tracesLabel={r.y ? label(r.y) : traceAxis && traceAxis !== "none" && values.length === 1 ? label(traceAxis) : null}
        noEquations={row.shapeOps || kind === "scatter"}
        ops={settings.ops ?? []}
        on={settings.ops_on !== false}
        info={opsInfo}
        onChange={(ops) => updateSettings({ ops: ops.length ? ops : undefined, ...(ops.length ? {} : { ops_on: undefined }) })}
        onOn={(on) => updateSettings({ ops_on: on ? undefined : false })}
        complexValues={anyComplex}
        calculate={calculate}
        equations={settings.equations ?? {}}
        onEquations={(e) =>
          updateSettings({
            equations: e.x || e.y || e.z ? e : undefined,
            // a new z equation: typed colour limits are in the old numbers, so the colours follow the new values
            ...((e.z ?? "") !== (settings.equations?.z ?? "") ? { clim: undefined } : {}),
          })
        }
      />}
      {analysis?.(kind)}

      </Fold>
      {children}
    </div>
  );
}

/** The Labels tab (16.31): the file's star and labels, edited as in the Library (the Library sees
 * a change at once: it is the same index). A file outside the Library's folders has no labels. */
export function FileLabels({ path }: { path: string }) {
  const toast = useToast();
  const [row, setRow] = useState<LibraryRow | null | undefined>(undefined);
  const [reader, setReader] = useState<string | null>(null); // plan 30e: opened through a plugin's reader
  const [facets, setFacets] = useState<LibraryFacets | null>(null);
  const [login, setLogin] = useState("");
  const load = useCallback(() => {
    api
      .libraryFile(path)
      .then((f) => {
        setReader(f.read_only ? f.read_only.plugin_name : null);
        setRow(f.row);
      })
      .catch((e) => toast((e as Error).message, "error"));
    api.libraryFacets("").then(setFacets).catch(() => setFacets(null));
  }, [path, toast]);
  useEffect(() => {
    load();
    api.state().then((s) => setLogin(s.login)).catch(() => undefined);
  }, [load]);
  useEffect(() => onLabelsChanged(() => load()), [load]); // changed in another page too (F-2009)
  if (row === undefined) return <p className="muted small">Reading the labels…</p>;
  if (reader !== null)
    return (
      <p className="small read-only-labels">
        This file is opened read-only through {reader}: it has no labels. Convert it to .lbd to label it.{" "}
        {/* plan 35 §13: converted from here (a new .lbd file next to it; the dialog asks which converter) */}
        <button className="small" onClick={() => void askConvert(toast, [path])}>
          Convert to .lbd…
        </button>
      </p>
    );
  if (row === null)
    return <p className="small">This file isn't in the Library's folders; its labels are shown once its folder is added.</p>;
  const change = async (c: LabelChanges) => {
    try {
      const r = await api.librarySetLabels([path], c);
      for (const n of r.notes) toast(n, "info");
    } catch (e) {
      toast((e as Error).message, "error");
    }
    load();
  };
  return (
    <div className="explore-labels details">
      <button className={"star-button" + (row.star ? " on" : "")} aria-pressed={row.star} onClick={() => change({ star: !row.star })} title="Star">
        {row.star ? "★ Starred" : "☆ Star"}
      </button>
      <LabelsEditor compact rows={[row]} facets={facets} login={login} onChange={change} />
    </div>
  );
}
