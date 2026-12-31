import { flushSync } from "react-dom";
import { PluginExportButtons } from "./plugins/PluginParts";
import { FilePluginResults } from "./plugins/FilePluginResults";
import { FileEarlier } from "./FileEarlier";
import { drawnAxesOf } from "./api";
import { applyOnEnter } from "./overlay";
import { needsRepair, RepairButton } from "./repair";
import { ADD, callFrom } from "./AnnotationsSection";
import type { Placing } from "./AnnotationsSection";
import { FigureControls, ViewLine } from "./FigureControls";
import { StyleDiffers, withLegendAt } from "./StyleCommon";
import { JsonWindow } from "./JsonWindow";
import { MemoryAsk, memoryAsk, MemoryQuestion } from "./MemoryQuestion";
import { changesAnything, leftOut, NO_CHANGES, pathClass, pathNames, rebase, redo, same, shownSpec, step, styleChanges, styleWith, tidy, undo, viewAt, viewChanges, viewWith, withPatch, withPaths, without } from "./figureState";
import type { Changes, History } from "./figureState";
import { setAt } from "./styleLayers";
import type { Json as LayerJson, JsonObject as LayerJsonObject } from "./styleLayers";
import { clockTime } from "./libraryColumns";
import { MouseEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import { api, ApiError, AxisInfo, Cause, AxisValues, baseName, figurePng, FileInfo, formatBytes, Json, JsonObject, lastDownloadWarnings, PlotSpec, RenderResult, Slice, TabState, ValueInfo } from "./api";
import { isEmptyObject } from "./util";
import { copyPng } from "./clipboard";
import { ConfirmDialog, ConfirmRequest } from "./menu";
import { useToast } from "./toast";
import { copyPath } from "./fileActions";
import { Icon } from "./icons";
import { useDiskVersion } from "./watch";
import { forAnotherComplexMode, forAnotherPlot, inPageWords } from "./pageWords";
import { openCalibration, printLabel, usePrintScale } from "./printScale";
import { nothingTicked } from "./curveAxes";
import { useSteps } from "./SliceSteps";
import { FileHead } from "./ui/FileHead";
import { FilterBox } from "./ui/FilterBox";
import { NotSaved, valueGroups } from "./ui/ValueGroups";
import { FoldMark } from "./ui/Fold";
import { SidePanel, usePanelPlace, useSidePanel } from "./ui/SidePanel";
import { FileLabels } from "./ExploreTab";
import { Fold, useFolds } from "./ui/Fold";
import { ShowInOutput } from "./OutputPanel";
import { contributions, pluginsNow, setPluginOn, usePlugins } from "./plugins/plugins";
import { Note, PlotMessages, PlotProblem, Problem, ReportIt, Warning, withoutFileName } from "./ui/messages";
import type { PlotMessage } from "./ui/messages";
import { TabBoundary } from "./TabBoundary";
import { columnSi, shownUnit, takesPrefix, si } from "./units"; // columnSi: FileDetails' From / To (F-1605)

interface Props {
  path: string;
  plotted: boolean;
  onPlot: () => void;
  styles: string[];
  defaultStyle: string;
  styleRevision: number;
  onError: (msg: string) => void;
  /** Unsaved settings this tab starts with (it was moved here from another page). */
  initialState?: TabState;
  /** Settings handed over while the tab is open (Open in Figure): a new `seq` makes them one undoable step. */
  handed?: { seq: number; state: TabState };
  /** Reports the unsaved settings, so they can travel when the tab moves to another page. */
  onStateChange?: (state: TabState) => void;
  /** Why this tab can't be saved right now (being moved, or open in another page), or null. */
  locked?: string | null;
  /** Right-click on the file's header: the same menu as its tab. */
  onMenu?: (e: MouseEvent) => void;
  /** Open this file in the Explore workspace. */
  onOpenInExplore?: () => void;
}

export const COMPLEX_MODES: [string, string][] = [
  ["abs", "Magnitude"],
  ["db", "Magnitude (dB)"],
  ["phase", "Phase (rad)"],
  ["phase_deg", "Phase (°)"],
  ["phase_unwrap", "Phase, unwrapped (rad)"],
  ["phase_deg_unwrap", "Phase, unwrapped (°)"],
  ["real", "Real part"],
  ["imag", "Imaginary part"],
  ["iq", "I/Q plane (real vs imaginary)"],
];

// The zooms; 100 % is the printed size where this screen is calibrated (printScale.ts, plan 22.11).
const ZOOMS: [string, string][] = [
  ["fit", "Fit"],
  ["1", "100%"],
  ["1.5", "150%"],
  ["2", "200%"],
];
// A changed file that can't be read (still being written) is tried again for this long.
const GIVE_UP_AFTER = 10_000;

export default function FileView(props: Props) {
  const { path, plotted, onPlot, styles, defaultStyle, styleRevision, onError, initialState, handed, onStateChange, locked, onMenu, onOpenInExplore } = props;
  const toast = useToast();
  const [info, setInfo] = useState<FileInfo | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  // The unsaved changes over the saved view, with undo and redo over all of them (20.2 point 7,
  // 20a §6, §7.2); a key set to null removes a saved setting (figureState.ts).
  const started: Changes = { spec: (initialState?.spec ?? {}) as Record<string, unknown>, preset: initialState?.preset ?? null, override: (initialState?.override ?? {}) as JsonObject };
  const [history, setHistory] = useState<History<Changes>>({ past: [], now: started, future: [] });
  const changes = history.now;
  const from = useRef<{ label: string; changes: Changes } | null>(initialState?.from ? { label: initialState.from, changes: started } : null);
  // The changes of the last figure that could be drawn, and whether the newest ones were refused
  // (F-017): a refused change stays in the history (Undo takes it back), but the next change starts
  // from the last figure that could be drawn, so one refused setting doesn't stay under every later change.
  // While the newest changes are refused, the controls show (and build on) the last figure drawn,
  // the figure shown under the error.
  const lastGood = useRef<Changes | null>(null);
  const refused = useRef<Changes | null>(null);
  const [refusedNow, setRefusedNow] = useState<Changes | null>(null);
  // What the figure on show was drawn from: Save view saves it only while it is what the controls
  // say (F-004), not while a newer change is still being drawn or was refused.
  const [drawnFrom, setDrawnFrom] = useState<{ spec: PlotSpec; style: JsonObject; preset: string | null } | null>(null);
  const base = (now: Changes) => (refused.current === now && lastGood.current ? lastGood.current : now);
  const change = useCallback((fn: (c: Changes) => Changes) => setHistory((h) => step(h, fn(base(h.now)))), []); // eslint-disable-line react-hooks/exhaustive-deps
  const restart = useCallback((c: Changes = NO_CHANGES) => {
    from.current = null;
    setHistory({ past: [], now: c, future: [] });
  }, []);
  const [confirm, setConfirm] = useState<ConfirmRequest | null>(null);
  // Settings handed over from Explore while this tab is open: they replace the changes in one
  // step (Undo brings the replaced ones back), and the View line says where they came from.
  const handedSeq = useRef(handed?.seq ?? 0);
  useEffect(() => {
    if (!handed || handed.seq === handedSeq.current) return;
    handedSeq.current = handed.seq;
    const next: Changes = { spec: (handed.state.spec ?? {}) as Record<string, unknown>, preset: null, override: {} };
    from.current = handed.state.from ? { label: handed.state.from, changes: next } : null;
    lastGood.current = null;
    refused.current = null;
    setHistory((h) => step(h, next));
  }, [handed]);

  // Keep the App informed of the unsaved settings and the file version they were made on (they
  // move along with the tab).
  const onStateChangeRef = useRef(onStateChange);
  onStateChangeRef.current = onStateChange;
  const shownVersion = info ? info.version : initialState?.version;
  useEffect(() => {
    onStateChangeRef.current?.({ spec: changes.spec as PlotSpec, preset: changes.preset, override: changes.override, version: shownVersion, from: from.current?.label });
  }, [changes, shownVersion]);
  // The settings as they are now, for code that runs later (a reload after a change on disk).
  const unsavedRef = useRef(changes);
  unsavedRef.current = changes;
  const [result, setResult] = useState<RenderResult | null>(null);
  const [renderError, setRenderError] = useState<string | null>(null);
  // its cause (plan 30 §3d.2): "your file" offers Report it
  const [renderCause, setRenderCause] = useState<Cause | undefined>(undefined);
  // a plugin's failure (its plugin and call): Show in Output beside the words (plan 30 §3b)
  const [renderPlugin, setRenderPlugin] = useState<{ id: string; call: number | null } | undefined>(undefined);
  // the refusal came with a plugin turned on or off, not with a change of yours (30h recheck N3): the
  // same settings drew before, so it says so, with no Undo (which would take back your last change)
  const [renderByPlugin, setRenderByPlugin] = useState(false);
  // the plugins' revision the last figure was drawn with
  const lastGoodPlugins = useRef(0);
  const [busy, setBusy] = useState(false);
  const [zoom, setZoom] = useState("fit");
  const printScale = usePrintScale();
  const [showInfo, setShowInfo] = useState(true);
  // the Inspector (ui/SidePanel, plan 29 items 10c and 8): closed at first (the figure keeps the
  // room), on About the very first time; then as left, remembered in this browser (Figure's own)
  const panel = useSidePanel(PANEL_KEY, { openFirst: false, firstTab: "about", tabs: PANEL_TABS, page: "figure" });
  // Zoom: Fit shows the whole figure, its width and height (F-1215): the room in the figure's box
  const [figEl, setFigEl] = useState<HTMLDivElement | null>(null);
  const [figBox, setFigBox] = useState({ w: 0, h: 0 });
  useEffect(() => {
    if (!figEl) return;
    const measure = (now: boolean) => {
      if (!figEl.clientWidth) return; // a hidden tab: keep the last size
      const cs = getComputedStyle(figEl);
      const w = figEl.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight) - 2;
      const h = figEl.clientHeight - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom) - 2;
      const set = () => setFigBox((b) => (b.w === w && b.h === h ? b : { w, h }));
      // A new room (a side bar, the Inspector, the window): the figure's new width is set before
      // the browser paints, so it moves and takes its new size in one step. Set in the next
      // render, it showed a frame at the old width in the new place first (a quick double jump).
      if (now) flushSync(set);
      else set();
    };
    const ro = new ResizeObserver(() => measure(true));
    ro.observe(figEl);
    measure(false);
    return () => ro.disconnect();
  }, [figEl]);
  const [bodyEl, setBodyEl] = useState<HTMLDivElement | null>(null);
  const { place, short } = usePanelPlace(bodyEl);
  const renderSeq = useRef(0);
  // this tab's name for its figures (the server drops an older one still waiting: plan 41, A1)
  const figureKey = useRef(`figure-${Math.random().toString(36).slice(2)}`);
  const [placing, setPlacing] = useState<Placing | null>(null);
  const [showDiffers, setShowDiffers] = useState(false);
  // View as JSON… (plan 35 §10: at the View line's end)
  const [jsonView, setJsonView] = useState(false);

  const loadInfo = useCallback(async () => {
    try {
      setInfo(await api.file(path));
      setLoadError(null);
    } catch (e) {
      setLoadError((e as Error).message);
    }
  }, [path]);

  useEffect(() => {
    loadInfo();
  }, [loadInfo]);

  // ---- the file changed on disk (another program rewrote it; see watch.ts)
  // The tab shows the new data by itself. Unsaved settings are dropped (they were made for the
  // data before), with a message. Reading can fail while the file is being written: the
  // previous version stays shown and it tries again, for up to GIVE_UP_AFTER.
  const disk = useDiskVersion("file", path);
  const saving = useRef(false); // our own Save view / Remove saved view: not a change from outside
  const [savingNow, setSavingNow] = useState(false); // shown on the View line while it runs (F-023)
  const [diskNote, setDiskNote] = useState<{ kind: "updated" | "updating" | "gone" | "failed"; text: string } | null>(null);
  const failing = useRef<{ version: string; since: number } | null>(null);
  const [retry, setRetry] = useState(0);
  // Every version this tab has shown. A check that ran before our own save answers with the
  // version before it; that is old news, not a change.
  const shownVersions = useRef(new Set<string>());
  if (info?.version) shownVersions.current.add(info.version);

  const dropUnsaved = useCallback(
    (shown: FileInfo, why: string) => {
      if (!changesAnything(unsavedRef.current, shown.plot as Record<string, unknown> | null, shown.style)) return;
      restart();
      toast(`${baseName(path)} ${why}, so your unsaved plot settings were dropped.`, "warning");
    },
    [path, toast, restart],
  );

  useEffect(() => {
    if (!info || saving.current) return;
    if (disk.error) {
      setDiskNote({ kind: "failed", text: `Can't check this file for changes: ${disk.error}` });
      return;
    }
    if (disk.version === undefined) return; // not checked yet
    if (disk.version === null) {
      setDiskNote({ kind: "gone", text: "The file is gone (deleted, moved, or being written again). This shows it as it was, and updates when it is back." });
      return;
    }
    if (shownVersions.current.has(disk.version)) {
      setDiskNote((n) => (n && n.kind !== "updated" ? null : n));
      return;
    }
    const version = disk.version;
    if (failing.current?.version !== version) failing.current = null;
    let cancelled = false;
    let again: number | undefined;
    api.file(path).then(
      (fresh) => {
        if (cancelled) return;
        failing.current = null;
        dropUnsaved(info, "was changed on disk and has been reloaded");
        setInfo(fresh);
        setDiskNote({ kind: "updated", text: `Updated ${clockTime(Date.now() / 1000, true)}: the file was changed on disk.` });
      },
      (e) => {
        if (cancelled) return;
        failing.current ??= { version, since: Date.now() };
        if (Date.now() - failing.current.since < GIVE_UP_AFTER) {
          setDiskNote({ kind: "updating", text: "The file was changed on disk; reading the new version…" });
          again = window.setTimeout(() => setRetry((n) => n + 1), 1000);
        } else {
          setDiskNote({
            kind: "failed",
            text: `The file was changed on disk, but the new version can't be read: ${(e as Error).message} ` +
              "This shows the previous version; it updates when the file is written again.",
          });
        }
      },
    );
    return () => {
      cancelled = true;
      window.clearTimeout(again);
    };
  }, [disk, info, retry, path, dropUnsaved]);

  // A file that couldn't be opened (e.g. it was half written) is tried again when it changes.
  useEffect(() => {
    if (loadError && typeof disk.version === "string") loadInfo();
  }, [disk.version]); // eslint-disable-line react-hooks/exhaustive-deps

  // A tab moved here from another page brings its unsaved settings; if the file changed since
  // they were made, they no longer fit and are dropped.
  const checkedMoved = useRef(false);
  useEffect(() => {
    if (!info || checkedMoved.current) return;
    checkedMoved.current = true;
    const madeOn = initialState?.version;
    if (madeOn && info.version && madeOn !== info.version) dropUnsaved(info, "was changed on disk while this tab was being moved");
  }, [info, initialState, dropUnsaved]);

  // ---- what is shown: the saved view with the changes over it, sent whole (20a §7.2)
  // without their versions (lbd_view 2, lbd_style 4): the server stamps them on what is saved, so
  // a file's own style of no settings is none, and the JSON windows show the settings only
  const savedSpec = useMemo(() => unstamped(info?.plot, "lbd_view"), [info?.plot]);
  const savedStyle = useMemo(() => unstamped(info?.style, "lbd_style") as JsonObject, [info?.style]);
  // Another plot than the saved one: only another plot type or another horizontal axis (plan 26,
  // decision 1 b; values are the same plot, compared as a set). The saved labels, calls, limits
  // and curve looks were made for that plot, so they are left out, with a note; another complex
  // mode leaves out the saved vertical and colour limits (figureState.ts `leftOut`, by the paths of
  // view_paths.json, the same rule as lbd.plot's resolve_spec). The horizontal axis a saved view
  // draws by itself: from a figure of the saved view's plot type and axis.
  const savedX = useRef<string | null>(null);
  // the saved view as drawn (its settings with what it leaves automatic filled in), for F-1225
  const savedDrawn = useRef<{ version: string | null; spec: PlotSpec } | null>(null);
  // a tab that starts with changes (Open in Figure, a moved tab) draws the saved view once, unseen,
  // to know it (F-1225: a figure from Explore that is the saved view says so), after the figure on
  // show: both at once would each take the other's time (two drawings side by side), and only the
  // figure is waited for
  const [, setSavedKnown] = useState(0);
  const figureShown = !!result;
  useEffect(() => {
    if (!info || !plotted || !figureShown || savedDrawn.current?.version === info.version || !initialState?.spec || !Object.keys(initialState.spec).length) return;
    let gone = false;
    api.renderSaved(path, (info.plot ?? {}) as PlotSpec, (info.style ?? {}) as JsonObject).then(
      (r) => {
        if (gone) return;
        savedDrawn.current = { version: info.version, spec: r.spec };
        setSavedKnown((n) => n + 1);
      },
      () => undefined, // not known: the View line says "from Explore"
    );
    return () => {
      gone = true;
    };
  }, [info?.version, plotted, figureShown]); // eslint-disable-line react-hooks/exhaustive-deps
  const out = leftOut(savedSpec, changes.spec, savedX.current);
  const otherPlot = !!info?.plot && out.otherPlot;
  // the note and Save view's question name what was made for that plot (not its data choices)
  const forThatPlot = pathNames(out.paths.filter((p) => pathClass(p) === "plot_own"));
  const shownOf = (spec: Record<string, unknown>) => shownSpec<PlotSpec>(savedSpec, spec, leftOut(savedSpec, spec, savedX.current));
  const wholeSpec = useMemo(() => shownOf(changes.spec), [info, changes.spec, JSON.stringify(out)]); // eslint-disable-line react-hooks/exhaustive-deps
  const wholeStyle = useMemo(() => styleWith(savedStyle, changes.override), [info, changes.override]); // eslint-disable-line react-hooks/exhaustive-deps

  // Re-render whenever the view settings change (debounced; stale responses are dropped). The first
  // figure of a tab is asked for at once: there is nothing yet to wait for more changes on.
  // Single numbers (values without axes) aren't plotted; a file with nothing else shows a list,
  // unless its saved view draws them (bars of single numbers, as lbd.plot draws it: F-1417). Its
  // numbers are listed in Data then.
  const onlyNumbers = !!info && info.values.every((v) => drawnAxesOf(v).length === 0) && !(info.plot?.kind === "bars" && (info.plot.values ?? []).length > 0);
  // The memory question (F-212): the picture or an export needs more than the free memory.
  const [memoryAsk_, setMemoryAsk] = useState<MemoryAsk | null>(null);
  const [memoryTry, setMemoryTry] = useState(0);

  // A plugin turned on or off (plan 30h, finding 7): a figure that uses one (its view names a
  // plugin's part, or its last picture was drawn with one) is drawn again, so off means gone and
  // on brings it back, the note going with the picture. Other figures aren't asked again.
  const pluginRevision = usePlugins().revision;
  const usesPlugins = PLUGIN_REF.test(JSON.stringify([wholeSpec, info?.plot ?? null, result?.spec ?? null]));
  const pluginsDrawn = usesPlugins ? pluginRevision : 0;

  // Nothing is ticked (plan 45): the figure's place is empty and says so; nothing is drawn, saved or
  // exported until a value (or a curve) is ticked again. The saved view in the file stays as it is.
  const emptyWhy = nothingTicked(wholeSpec, result?.spec, wholeSpec.select);

  useEffect(() => {
    if (!plotted || !info || onlyNumbers) return;
    const seq = ++renderSeq.current;
    if (emptyWhy) {
      setBusy(false);
      setRenderError(null);
      setRenderByPlugin(false);
      setMemoryAsk(null);
      return;
    }
    const sent = changes;
    // A newer change cancels the figure still being drawn for an older one (F-012): one at a time.
    const cancel = new AbortController();
    const id = window.setTimeout(async () => {
      setBusy(true);
      try {
        const r = await api.render(path, wholeSpec, changes.preset, wholeStyle, null, true, false, cancel.signal, { key: figureKey.current, n: seq });
        if (seq === renderSeq.current) {
          if (!("kind" in sent.spec) && !("x" in sent.spec) && !("values" in sent.spec) && typeof r.spec.x === "string") savedX.current = r.spec.x;
          if (!Object.keys(sent.spec).length && sent.preset === null && isEmptyObject(sent.override)) savedDrawn.current = { version: info.version, spec: r.spec };
          lastGood.current = sent;
          lastGoodPlugins.current = pluginsDrawn;
          refused.current = null;
          setRefusedNow(null);
          setDrawnFrom({ spec: wholeSpec, style: wholeStyle, preset: changes.preset });
          setResult(r);
          setRenderError(null);
          setRenderByPlugin(false);
          setMemoryAsk(null);
        }
      } catch (e) {
        if (cancel.signal.aborted) return;
        // the viewer stopped (api.ts ViewerUnreachable, lane P): not a refusal of the change; the
        // controls stay as they are and the stopped-viewer message speaks
        if ((e as { name?: string } | null)?.name === "ViewerUnreachable") return;
        if (seq === renderSeq.current) {
          // more than the free memory (F-212): ask, as Explore does, instead of a red error
          const q = memoryAsk(e, (permit) => {
            if (permit) api.permitOnce(`figure:${path}`);
            setMemoryTry((n) => n + 1);
          });
          if (q) return setMemoryAsk(q);
          refused.current = sent;
          setRefusedNow(sent);
          setRenderError((e as Error).message);
          setRenderByPlugin(sent === lastGood.current && pluginsDrawn !== lastGoodPlugins.current);
          setRenderCause(e instanceof ApiError ? e.cause : undefined);
          setRenderPlugin(e instanceof ApiError && e.plugin ? { id: e.plugin.id, call: e.plugin.call } : undefined);
        }
      } finally {
        if (seq === renderSeq.current) setBusy(false);
      }
    }, result ? 120 : 0);
    return () => {
      window.clearTimeout(id);
      cancel.abort();
    };
  }, [plotted, info, onlyNumbers, path, wholeSpec, wholeStyle, changes.preset, styleRevision, memoryTry, pluginsDrawn, emptyWhy]);

  const imgUrl = useMemo(() => {
    if (!result) return null;
    return URL.createObjectURL(new Blob([result.svg], { type: "image/svg+xml" }));
  }, [result]);
  useEffect(() => () => {
    if (imgUrl) URL.revokeObjectURL(imgUrl);
  }, [imgUrl]);

  // A change of the plot settings (a view's parts, path by path): undefined (automatic) removes a
  // setting. What changes along with a choice is remembered and goes when the choices are the
  // saved ones again, so a choice set back gives the saved view (F-1404; figureState.ts `withPatch`).
  const update = (patch: PlotSpec) =>
    change((c) => withPatch(savedSpec, c, patch as Record<string, unknown>, (before, spec) => withLiveLooks(before, spec, patch)));
  // A curve look belongs to its curve (F-003): a change of what is plotted (values, plot type, one
  // curve per) drops the looks of curves it no longer draws, in the same step, so Undo brings them
  // back; a look of one curve of a series goes when the series axis changes (it would move to
  // another curve). The figure's warning about a look that matches no curve stays for scripts.
  const withLiveLooks = (before: Record<string, unknown>, spec: Record<string, unknown>, patch: PlotSpec) =>
    withoutStaleParts(withoutDeadLooks(before, spec, patch), patch);
  const withoutDeadLooks = (before: Record<string, unknown>, spec: Record<string, unknown>, patch: PlotSpec) => {
    if ("lines" in patch || !["values", "kind", "series"].some((k) => k in patch)) return spec;
    const now = shownOf(spec);
    const looks = now.lines ?? [];
    if (!looks.length) return spec;
    const was = shownOf(before);
    const kind = now.kind ?? resolved?.kind;
    const values = now.values ?? resolved?.values ?? [];
    // a look of one curve of a series: gone when the series axis changes, or when several values
    // are plotted as one curve each (no series any more, plan 22, F-003)
    const oneEach = values.length > 1 && (now.series ?? "none") === "none";
    const seriesMoved = "kind" in patch || oneEach || ("series" in patch && (now.series ?? null) !== (was.series ?? resolved?.series ?? null));
    const ownMoved = (value: string) => (now.series_of?.[value] ?? null) !== (was.series_of?.[value] ?? null); // a further value's own series axis
    const kept = kind === "curve" || kind === undefined || kind === "auto"
      ? looks.filter((l) => values.includes(l.value) && (l.index === undefined || l.index === null || !(seriesMoved || ownMoved(l.value))))
      : [];
    return kept.length === looks.length ? spec : { ...spec, lines: kept.length ? kept : null };
  };
  // Settings of a part the plot no longer has (plan 22, F-021, F-022), dropped in the same step
  // (Undo brings them back): limits and ticks of the right-hand axis or the colour scale, and a
  // slider position of the axis just chosen as horizontal or vertical.
  const withoutStaleParts = (spec: Record<string, unknown>, patch: PlotSpec) => {
    const now = shownOf(spec);
    let out = spec;
    if (("x" in patch || "y" in patch) && now.index) {
      const index = Object.fromEntries(Object.entries(now.index).filter(([axis]) => axis !== now.x && axis !== now.y));
      if (Object.keys(index).length !== Object.keys(now.index).length) out = { ...out, index };
    }
    if (["kind", "values", "color", "right"].some((k) => k in patch)) {
      const kind = now.kind && now.kind !== "auto" ? now.kind : resolved?.kind;
      const values = now.values ?? resolved?.values ?? [];
      const units = new Set(values.map((n) => info?.values.find((v) => v.name === n)?.unit ?? ""));
      const gone: string[] = [];
      if (kind !== "curve" || (units.size < 2 && !(now.right ?? []).length)) gone.push(...STALE_PATHS.right);
      if (kind === "curve" || kind === "bars" || kind === "histogram" || (kind === "scatter" && !now.color)) gone.push(...STALE_PATHS.color);
      out = removing(now, out, gone);
    }
    return out;
  };
  // View as JSON…: the view as shown, replaced whole; the changes are what turns the saved view into
  // it (a saved setting left out of the text is removed, so nothing is left out by the plot rule)
  const viewOnly = (v: PlotSpec) => Object.fromEntries(Object.entries(v).filter(([k]) => k !== "lbd_view" && !DRAWN_ANSWERS.includes(k) && k !== "slices"));
  const setView = (v: PlotSpec) => change((c) => ({ ...c, spec: tidy(savedSpec, viewChanges(savedSpec, viewOnly(v))), auto: undefined }));
  // checked as Apply uses it: its calls by the server's check (it names each wrong one), then drawn
  const checkView = async (v: PlotSpec) => {
    if (v.calls !== undefined) await api.checkCalls(v.calls);
    return api.render(path, viewOnly(v) as PlotSpec, changes.preset, wholeStyle, null, true);
  };
  const setStyle = (wanted: JsonObject) => change((c) => ({ ...c, override: styleChanges(savedStyle, wanted) }));
  const setStyleAt = (p: string[], v: unknown) => setStyle(setAt(wholeStyle as LayerJsonObject, p, v as LayerJson | undefined) as JsonObject);
  const setPreset = (p: string | null) => {
    setPresetNote(null);
    change((c) => ({ ...c, preset: p }));
  };
  // A preset picked here that is deleted or renamed in another page (F-2000): a rename is followed
  // (the preset that has its name among its former names), a deletion falls back to the file's own
  // look; both with a note, so the next change draws and Save view works.
  const [presetNote, setPresetNote] = useState<string | null>(null);
  useEffect(() => {
    const p = changes.preset;
    if (!p || styles.includes(p)) return;
    let cancelled = false;
    (async () => {
      let to: string | null = null;
      for (const s of styles) {
        const d = await api.style(s).catch(() => null);
        if (d?.renamed_from?.includes(p)) to = s;
        if (to || cancelled) break;
      }
      if (cancelled) return;
      // every step of the history: Undo never goes back to a preset that is gone
      const swap = (c: Changes) => (c.preset === p ? { ...c, preset: to } : c);
      setHistory((h) => ({ past: h.past.map(swap), now: swap(h.now), future: h.future.map(swap) }));
      setPresetNote(
        to
          ? `The preset '${p}' was renamed to '${to}' in another page or tab: drawn with '${to}'.`
          : `The preset '${p}' was deleted in another page or tab: drawn with ${info?.style_name ? `the file's style '${info.style_name}'` : "the default look"} now.`,
      );
    })();
    return () => {
      cancelled = true;
    };
  }, [styles]); // eslint-disable-line react-hooks/exhaustive-deps

  // Placing a call (Annotations' Add): a click on the figure is a point in the file's numbers (the
  // frame spans ax.get_xlim()); when the call has all its points it is added; Esc cancels.
  useEffect(() => {
    if (!placing) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setPlacing(null);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [placing]);
  // Drag the legend (plan 21.2c; plan 28a §3): press on it, drop it where it should go; the style's
  // kwargs.legend.bbox_to_anchor gets the point its corner is dropped on, in parts of the plot
  // area, with rcparams legend.borderaxespad 0, so it is saved and drawn the same everywhere. The
  // figure is drawn again on drop.
  const [legendDrag, setLegendDrag] = useState<{ x: number; y: number; dx: number; dy: number; img: DOMRect; left: number; top: number } | null>(null);
  const atFraction = (e: { clientX: number; clientY: number }, img: Element) => {
    const r = img.getBoundingClientRect();
    return { fx: (e.clientX - r.left) / r.width, fy: (e.clientY - r.top) / r.height, r };
  };
  const onLegend = (fx: number, fy: number) => {
    const b = result?.spec.legend_box?.box;
    return !!b && !placing && fx >= b[0] && fx <= b[0] + b[2] && fy >= b[1] && fy <= b[1] + b[3];
  };
  const legendDown = (e: React.PointerEvent<HTMLImageElement>) => {
    const { fx, fy, r } = atFraction(e, e.currentTarget);
    if (e.button !== 0 || !onLegend(fx, fy)) return;
    e.preventDefault();
    e.currentTarget.setPointerCapture(e.pointerId);
    setLegendDrag({ x: fx, y: fy, dx: 0, dy: 0, img: r, left: e.currentTarget.offsetLeft, top: e.currentTarget.offsetTop });
  };
  const legendMove = (e: React.PointerEvent<HTMLImageElement>) => {
    const { fx, fy } = atFraction(e, e.currentTarget);
    if (legendDrag) setLegendDrag({ ...legendDrag, dx: fx - legendDrag.x, dy: fy - legendDrag.y });
    else e.currentTarget.style.cursor = onLegend(fx, fy) ? "move" : "";
  };
  const legendUp = () => {
    const drag = legendDrag;
    setLegendDrag(null);
    const lb = result?.spec.legend_box;
    const frame = result?.spec.frame;
    if (!drag || !lb || !frame || Math.hypot(drag.dx * drag.img.width, drag.dy * drag.img.height) < 3) return;
    const [bx, by, bw, bh] = lb.box;
    const [left, top, w, h] = frame.box;
    const cx = bx + drag.dx + lb.corner[0] * bw;           // the corner, dropped (picture fractions from the top left)
    const cy = by + drag.dy + lb.corner[1] * bh;
    const round = (v: number) => Math.round(v * 1000) / 1000;
    setStyle(withLegendAt(wholeStyle, [round((cx - left) / w), round(1 - (cy - top) / h)]));
  };

  const figureClick = (e: MouseEvent<HTMLImageElement>) => {
    const frame = result?.spec.frame;
    if (!placing) return;
    if (!frame) {
      // nothing fails silently (F-2200): the figure doesn't say where its axes are
      setPlacing(null);
      toast("Calls can't be placed by clicking on this plot type: add them with Edit as JSON… (Annotations).", "warning");
      return;
    }
    const r = e.currentTarget.getBoundingClientRect();
    const fx = (e.clientX - r.left) / r.width;
    const fy = (e.clientY - r.top) / r.height;
    const [left, top, w, h] = frame.box;
    const along = (t: number, [a, b]: [number, number], scale: string) =>
      scale === "log" ? 10 ** (Math.log10(a) + t * (Math.log10(b) - Math.log10(a))) : a + t * (b - a);
    const tx = (fx - left) / w;
    const ty = 1 - (fy - top) / h;
    if (tx < 0 || tx > 1 || ty < 0 || ty > 1) return;           // outside the plot area
    // a click is as exact as a pixel: rounded to about a thousandth of the axis' span (7.000 GHz, not 6.99999)
    const round = (v: number, [a, b]: [number, number], scale: string) => {
      const span = scale === "log" ? Math.abs(v) : Math.abs(b - a);
      const step = 10 ** Math.floor(Math.log10(span / 1000));
      return Number((Math.round(v / step) * step).toPrecision(12));
    };
    const sx = round(along(tx, frame.xlim, frame.xscale), frame.xlim, frame.xscale);
    const sy = round(along(ty, frame.ylim, frame.yscale), frame.ylim, frame.yscale);
    const point: [number, number] = [sx, sy];
    // a log axis whose range starts at or below 0 has no number for a click there (F-016)
    if (!point.every(Number.isFinite)) {
      toast("A click here has no position: this log axis starts at or below 0. Set its limits above 0 (Axes), or use a linear scale, to place the call.", "warning");
      return;
    }
    const next = { ...placing, points: [...placing.points, point] };
    const needs = ADD.find((a) => a.mark === placing.mark)?.clicks ?? 1;
    if (next.points.length < needs) return setPlacing(next);
    setPlacing(null);
    update({ calls: [...(resolved?.calls ?? []), callFrom(next)] });
  };

  // Undo / Redo from the keyboard, when not typing in a field (a field has its own undo)
  const viewRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = viewRef.current;
    if (!el) return;
    const onKey = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey) || e.altKey) return;
      // this tab, on show (other tabs and pages are hidden), and not typing in a field or window
      if (!el.isConnected || el.closest("[hidden]") || el.offsetParent === null) return;
      const t = e.target as HTMLElement;
      const k = e.key.toLowerCase();
      // Ctrl+S (⌘S): Save view, also from a field (what was typed applies first), once the figure
      // shows it; not in a JSON or style window, which have their own keys
      if (k === "s" && !e.shiftKey) {
        if (t.closest(".cm-editor, .floating, dialog")) return;
        e.preventDefault();
        if (!plotted || onlyNumbers) return;
        (t.closest("input, textarea, select") as HTMLElement | null)?.blur();
        saveAsked.current = true;
        setSaveAsks((n) => n + 1);
        return;
      }
      if (t.closest("input, textarea, select, .cm-editor, [contenteditable], .floating, dialog")) return;
      if (k === "z" && !e.shiftKey) setHistory(undo);
      else if (k === "y" || (k === "z" && e.shiftKey)) setHistory(redo);
      else return;
      e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });
  // a Ctrl+S waits for the figure of the last change, then saves as Save view would
  const saveAsked = useRef(false);
  const [saveAsks, setSaveAsks] = useState(0);
  const saveState = useRef<{ wait: boolean; why: string | null }>({ wait: true, why: null });
  useEffect(() => {
    if (!saveAsked.current || saveState.current.wait) return;
    saveAsked.current = false;
    if (saveState.current.why) toast(`Save view: ${saveState.current.why}.`, "warning");
    else void saveToFile();
  });
  void saveAsks;

  // Export: the system's "Save as" dialog; where there is none (501), a browser download.
  // The system's dialog is a window of its own, which may open behind the browser (F-314): while
  // it is open, say so; a second Export then points at it instead of a red error.
  const dialogOpen = useRef(false);
  const DIALOG_OPEN = "The Save dialog is open, maybe behind this browser window: finish or cancel it there first.";
  const doExport = async (fmt: string) => {
    if (dialogOpen.current) return toast(DIALOG_OPEN, "warning");
    let saying: ReturnType<typeof setTimeout> | undefined;
    try {
      let saved: string;
      let warnings: string[];
      try {
        dialogOpen.current = true;
        saying = setTimeout(() => toast("The Save dialog is open (it may be behind this browser window).", "info"), 1500);
        const r = await api.saveFigure(path, wholeSpec, changes.preset, wholeStyle, fmt, true).finally(() => {
          dialogOpen.current = false;
          clearTimeout(saying);
        });
        if (r.path === null) return; // cancelled
        saved = r.path;
        warnings = r.warnings;
      } catch (e) {
        if (e instanceof ApiError && e.status === 409 && /dialog/.test(e.message)) return toast(DIALOG_OPEN, "warning");
        const q = memoryAsk(e, (permit) => {
          if (permit) api.permitOnce(`figure:${path}`);
          void doExport(fmt);
        });
        if (q) return setMemoryAsk(q);
        if (!(e instanceof ApiError && e.status === 501)) throw e;
        toast(`${e.message}.`);
        const got = await api.exportFigure(path, wholeSpec, changes.preset, wholeStyle, fmt, true);
        if (got === null) return; // LBD's own window: its Save dialog was cancelled
        saved = got;
        warnings = lastDownloadWarnings;
      }
      if (fmt === "jpg")
        toast(`Saved ${saved}. JPG compresses with loss: thin lines and small text get blurred edges. ` +
              "For papers use PDF; for Word or slides use PNG.", "warning");
      else toast(`Saved ${saved}`);
      // notes about the export, not errors: it was saved (F-1213)
      warnings.forEach((w) => toast(w, "warning"));
    } catch (e) {
      onError((e as Error).message);
    }
  };

  // Copy picture: the exported PNG on the clipboard.
  const copyFigure = async () => {
    try {
      await copyPng(figurePng(path, wholeSpec, changes.preset, wholeStyle, true));
      toast("Picture copied: paste it into slides, a chat or your notes.");
    } catch (e) {
      onError(`${(e as Error).message}.`);
    }
  };

  // Save the view into the file: what is shown, replacing the saved view. `overwrite`: even if the
  // file changed since this tab loaded it; `asked`: replacing a saved view of another plot was confirmed.
  const saveToFile = async (overwrite = false, asked = false) => {
    if (!result || !info || saving.current) return;       // a second click while saving: one save (F-011)
    const { slices: _slices, ...savedNow } = result.spec;
    void _slices;
    // Saving another plot (another type or horizontal axis), or leaving out saved settings, asks
    // first and names what the file loses (F-1405).
    const losing = [...forThatPlot, ...pathNames(out.complexPaths)];
    // what an older LBD saved in the file (not read, not shown): saving replaces it, so it asks
    // first and says so after (recheck R-8)
    const older = info.older_parts ?? [];
    const replacing = !!info.plot && (otherPlot || losing.length > 0);
    if (!asked && (replacing || older.length)) {
      const label = (n: string | undefined) => (n ? info.axes.find((a) => a.name === n)?.label || info.values.find((v) => v.name === n)?.label || n : "automatic");
      const describe = (s: PlotSpec, x: string | undefined) => `${KIND_NAMES[s.kind ?? "auto"] ?? pluginTypeTitle(s.kind!)} over ${label(x)}`;
      const was = info.plot as PlotSpec;
      setConfirm({
        title: replacing ? "Replace the saved view?" : "Replace what an older LBD saved?",
        text: [
          replacing
            ? (otherPlot
                ? `The file's saved view is another plot (${describe(was, was.x ?? savedX.current ?? undefined)}). Replace it with this one (${describe(savedNow, savedNow.x)})?`
                : "Replace the file's saved view with this one?") +
              (losing.length ? ` The saved ${losing.join(", ")} will be removed from the file.` : "")
            : "",
          older.length ? olderText(older) : "",
        ].filter(Boolean).join(" "),
        action: "Replace",
        onConfirm: () => saveToFile(overwrite, true),
      });
      return;
    }
    saving.current = true;
    setSavingNow(true);
    try {
      const sent = changes;
      const updated = await api.saveFilePlot(path, {
        spec: savedNow,
        style: isEmptyObject(wholeStyle) ? null : wholeStyle,
        style_name: changes.preset ?? info.style_name ?? null,
        if_version: overwrite ? null : info.version,
        // a preset picked here: this computer's, saved whole (also over the file's own of that name)
        ...(changes.preset ? { style_from: "computer" as const } : {}),
        // the preset as this page drew it: changed meanwhile, the server refuses (F-2004)
        ...(result.preset_version !== undefined && !result.style_saved ? { preset_version: result.preset_version } : {}),
        // the figure on show is a plugin's plot type drawn as its fallback (marked): saved as that type
        ...(result.spec.drawn_as && savedNow.kind === result.spec.drawn_as.kind ? { drawn_as: result.spec.drawn_as.type } : {}),
      });
      setInfo(updated);
      // a change made while the save was writing stays, over the view just saved (F-1400)
      const now = unsavedRef.current;
      if (now === sent) restart();
      else
        restart({
          spec: rebase(savedSpec, sent.spec, now.spec, unstamped(updated.plot, "lbd_view")),
          preset: now.preset !== sent.preset ? now.preset : null,
          override: same(now.override, sent.override) ? {} : styleChanges(unstamped(updated.style, "lbd_style") as JsonObject, styleWith(savedStyle, now.override)),
        });
      toast("Saved this view into the file. It opens like this from now on, on any computer." +
            (older.length ? ` It replaced ${wordsAnd(older)}, made by an older LBD.` : ""));
    } catch (e) {
      if (e instanceof ApiError && e.status === 409 && e.message.includes("changed since you opened it")) {
        setConfirm({
          title: "The file was changed",
          text:
            `${baseName(path)} was changed since this tab opened it, in another page or another program. ` +
            "Overwrite replaces its saved view with yours. Reload shows the file as it is now (your unsaved " +
            "changes here are dropped). Cancel keeps your changes here, unsaved.",
          action: "Overwrite",
          danger: true,
          onConfirm: () => saveToFile(true, true),
          secondary: {
            label: "Reload",
            onClick: async () => {
              restart();
              await loadInfo();
            },
          },
        });
      } else if (e instanceof ApiError && e.status === 409 && e.message.includes("was changed meanwhile")) {
        toast(`${e.message}.`, "warning");             // the figure is drawn again with it; look, then save
      } else {
        onError((e as Error).message);
      }
    } finally {
      saving.current = false;
      setSavingNow(false);
    }
  };

  // Removing the saved view deletes the file's saved plot settings and style: it asks first
  // (F-1200), with Cancel the default button.
  const removeSaved = async (overwrite: boolean) => {
    if (saving.current) return;
    saving.current = true;
    try {
      setInfo(await api.saveFilePlot(path, { spec: null, style: null, style_name: null, if_version: overwrite ? null : info?.version }));
      restart();
      toast("Removed the saved view from the file.");
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 409 && e.message.includes("changed since you opened it"))) throw e;
      // asked once the first question has closed
      window.setTimeout(() =>
        setConfirm({
          title: "The file was changed",
          text:
            `${baseName(path)} was changed since this tab opened it, in another page or another program. ` +
            "Remove deletes the saved view it has now. Reload shows the file as it is now (your unsaved " +
            "changes here are dropped). Cancel changes nothing.",
          action: "Remove",
          danger: true,
          onConfirm: () => removeSaved(true),
          secondary: {
            label: "Reload",
            onClick: async () => {
              restart();
              await loadInfo();
            },
          },
        }),
      );
    } finally {
      saving.current = false;
    }
  };
  const clearSaved = () =>
    setConfirm({
      title: "Remove the saved view?",
      text:
        `${baseName(path)} then opens with the automatic plot, here and everywhere: its saved plot settings ` +
        "(title, labels, annotations …) and its style are deleted from the file. The data stays.",
      action: "Remove",
      danger: true,
      onConfirm: () => removeSaved(false),
    });

  if (loadError) {
    return (
      <div className="file-view">
        <Problem>
          <strong>Can't open this file.</strong> {loadError}
          {needsRepair(loadError) && (
            <div className="error-actions">
              <RepairButton path={path} onRepaired={loadInfo} onError={onError} />
            </div>
          )}
        </Problem>
      </div>
    );
  }
  if (!info) return <div className="file-view muted pad">Loading…</div>;

  // What the controls show and build on (F-005): the last answer, which fills in what is automatic,
  // with the changes made since over it, so a control shows a click at once and a second click
  // builds on the first, before the figure comes back. The answer's own keys (drawn curves, frame,
  // units shown) stay those of the last figure.
  // The figure on show is that of the current settings (or, after a refused change, of the last
  // ones drawn): its answer is the whole truth, also for what a change left automatic (a new plot
  // type's rows and columns). While a newer change is still being drawn, its settings go over it.
  const showingLastGood = refusedNow === changes && !!lastGood.current;
  const upToDate = !!drawnFrom && drawnFrom.spec === wholeSpec && drawnFrom.style === wholeStyle && drawnFrom.preset === changes.preset;
  const resolved: PlotSpec | undefined = !result
    ? emptyWhy
      ? { kind: "curve", ...wholeSpec, values: wholeSpec.values ?? [] }
      : undefined
    : upToDate || showingLastGood
      ? result.spec
      : (() => {
          // the view as shown over the last answer, path by path; what the changes remove and what
          // is left out goes (the answer's own keys stay those of the last figure)
          const s = viewWith<PlotSpec>(viewWith(result.spec as Record<string, unknown>, wholeSpec as Record<string, unknown>), changes.spec);
          const gone = [...out.paths, ...out.complexPaths].filter((p) => viewAt(wholeSpec as Record<string, unknown>, p) === undefined);
          return without<PlotSpec>(s as Record<string, unknown>, gone);
        })();
  const hasSaved = !!(info.plot || info.style || info.style_name);
  // The figure page: the page doesn't scroll, only the controls (and the File contents panel) do;
  // the head line, the View line and the figure stay put (plan 22.12).
  const figureMode = plotted && !onlyNumbers;
  // at Fit: as wide as the box allows, and no taller than it (at most 900 px wide, as before)
  const fitWidth =
    result && figBox.w > 0
      ? Math.max(80, Math.floor(Math.min(900, figBox.w, figBox.h > 40 ? (figBox.h * result.size_mm[0]) / result.size_mm[1] : Infinity)))
      : undefined;
  const fileContents = (
    <>
      <div className="info-toggle">
        <button className="link" onClick={() => setShowInfo((s) => !s)} aria-expanded={showInfo}>
          {showInfo ? "▾" : "▸"} File contents
        </button>
      </div>
      {showInfo && <FileDetails info={info} />}
    </>
  );
  // names → labels as the page shows them, for refusals and notes in the page's words (F-010)
  const labels = Object.fromEntries([...info.values, ...info.axes].map((v) => [v.name, v.label || v.name]));
  // changed: the settings differ from the saved view's, and so does the figure they draw (a figure
  // from Explore that names what the saved view leaves automatic is the saved view: F-1225)
  const sameAsSaved =
    savedDrawn.current?.version === info.version && upToDate && changes.preset === null && isEmptyObject(changes.override) && same(drawnSettings(result!.spec), drawnSettings(savedDrawn.current.spec));
  const changed = changesAnything(changes, savedSpec, savedStyle) && !sameAsSaved;
  // "from Explore" while the handed settings are in the history up to now (Undo past the hand-over
  // takes it back, F-1414) and differ from the saved view (equal: the saved view, F-1225)
  const handedIn = !!from.current && (history.now === from.current.changes || history.past.includes(from.current.changes));
  const fromShown = handedIn && changed ? from.current!.label : null;
  // why Save view can't save now (the button's state; Ctrl+S waits while the figure is drawn)
  const waiting = !renderError && !emptyWhy && (!result || !drawnFrom || drawnFrom.spec !== wholeSpec || drawnFrom.style !== wholeStyle || drawnFrom.preset !== changes.preset);
  const nothing = emptyWhy ? `${emptyWhy.slice(0, -1)}: tick one first` : undefined;
  const saveBlocked = nothing
    ? nothing
    : renderError
    ? renderByPlugin
      ? "This figure can't be drawn now: a plugin it uses was turned off"
      : "This change can't be drawn: undo it or change the setting first"
    : waiting
      ? "Wait for the figure"
      : locked ?? null;
  saveState.current = {
    wait: waiting || busy,
    why: saveBlocked ?? (changed || fromShown || !info.plot ? null : "nothing to save: this is the view saved in the file"),
  };
  // (the settings the file or your changes have over the preset: the figure isn't the preset alone, F-3117)
  const ownLook = !changes.preset && Object.values(wholeStyle ?? {}).some((v) => v !== null && typeof v === "object" && Object.keys(v as object).length > 0);
  const look = (changes.preset
    ? `'${changes.preset}'`
    : result?.style_saved
      ? `'${info.style_name ?? "the style"}' (saved in the file)`
      : `'${result?.preset || info.style_name || defaultStyle}'`) + (ownLook ? ", with its own changes" : "");
  // the plot's notes, each with its cause (the server's: `causes`; the page's own are about your
  // choices); they float over the figure's top right (plan 30 §3d.1)
  const causes: Record<string, Cause> = { ...(info.causes ?? {}), ...(result?.causes ?? {}) };
  const notes: PlotMessage[] = [
    ...(forThatPlot.length ? [forAnotherPlot(forThatPlot)] : []),
    ...(out.complexWas ? [forAnotherComplexMode(pathNames(out.complexPaths), COMPLEX_MODES.find(([m]) => m === out.complexWas)?.[1] ?? out.complexWas)] : []),
    ...(presetNote ? [presetNote] : []),
    ...(info.warnings ?? []),
    ...(!renderError && result ? result.warnings : []),
  ].map((w) => ({ text: withoutFileName(inPageWords(w, labels), info.name), cause: causes[w] }));
  // a change that can't be drawn while the last figure stays: over the figure, until undone or
  // closed (it asks you to do something, so it doesn't count down); the server wrote it in the log
  if (renderError && renderByPlugin) {
    // nothing of yours changed: a plugin it uses went (30h recheck N3); no Undo, your changes stay
    notes.unshift({
      text: `A plugin this figure uses was turned off: ${inPageWords(renderError, labels)}`,
      cause: renderCause,
      level: "error",
      logged: true,
      plugin: renderPlugin,
      action: <span className="muted small">The figure shown is the last one that could be drawn; it is drawn again when the plugin is on.</span>,
    });
  } else if (renderError && history.past.length > 0) {
    notes.unshift({
      text: `This change can't be drawn: ${inPageWords(renderError, labels)}`,
      cause: renderCause,
      level: "error",
      logged: true,
      plugin: renderPlugin,
      action: (
        <>
          <button onClick={() => setHistory(undo)}>Undo it</button>
          <span className="muted small"> The figure shown is the last one that could be drawn; your next change starts from it.</span>
        </>
      ),
    });
  }

  // the file's panel (item 10c): at the right of a wide page along the window's edge, at the
  // bottom of a narrow one under the figure (its state lives in `panel`, so moving it keeps it)
  const inspector = (
    <SidePanel
      name="the Inspector"
      storageKey={PANEL_KEY}
      state={panel}
      place={place}
      short={short}
      area={bodyEl}
      width={340}
      height={240}
      className="figure-inspector"
      tabs={[
        { id: "about", label: "About", content: () => <FileDetails info={info} part="about" /> },
        { id: "file", label: "Values & axes", content: () => <FileDetails info={info} layout="library" part="tables" /> },
        { id: "meta", label: "Metadata", content: () => <FileDetails info={info} metaFilter layout="library" part="meta" /> },
        { id: "labels", label: "Labels", content: () => <FileLabels path={info.path} /> },
      ]}
      // plan 30d: the plugins' tabs for Figure (from their manifests), while they are on
      plugins={{ page: "figure", path: info.path }}
    />
  );

  return (
    <div className={"file-view" + (figureMode ? " figure-mode" : "")} ref={viewRef}>
      <FileHead
        title={info.title || info.name}
        path={info.path}
        onContextMenu={onMenu}
        actions={
          <>
            {!plotted && (
              <button className="primary" onClick={onPlot}>
                Plot
              </button>
            )}
            {onOpenInExplore && !onlyNumbers && (
              <button className={plotted ? "primary" : ""} onClick={onOpenInExplore} title="Explore this file: zoom, pan, read values">
                Open in Explore
              </button>
            )}
            <button className="ib" aria-label="Show in folder" title="Show in folder" onClick={() => api.reveal(info.path).catch((e) => onError(e.message))}>
              <Icon name="folder" />
            </button>
            {plotted && (
              <button className="ib" aria-label="File info" title="About this file: its description and details (the Inspector's About tab)" onClick={() => panel.show("about")}>
                <Icon name="info" />
              </button>
            )}
            {plotted && (
              <button className="ib" aria-label="Labels" title="Labels: star, project, users, tags, comment" onClick={() => panel.show("labels")}>
                <Icon name="tag" />
              </button>
            )}
            {onMenu && (
              <button className="ib" aria-label="More" aria-haspopup="menu" title="More: close, move to another page, copy path, rename" onClick={onMenu}>
                <Icon name="more" />
              </button>
            )}
          </>
        }
      />
      {locked && <Warning className="figure-locked">🔒 {locked}</Warning>}
      {diskNote &&
        (diskNote.kind === "failed" ? (
          <Problem className="disk-note">{diskNote.text}</Problem>
        ) : (
          <Note className={`disk-note ${diskNote.kind}`}>{diskNote.text}</Note>
        ))}

      {plotted && onlyNumbers && (
        <div className="numbers-only" role="status">
          <p>This file has only single numbers, so there is nothing to plot:</p>
          <ul>
            {info.values.map((v) => (
              <li key={v.name}>
                {v.label || v.name} = {v.text ?? "?"}
              </li>
            ))}
          </ul>
        </div>
      )}

      {plotted && !onlyNumbers && (
        // the page under the head: the View line, controls and figure (figure-main), and the file's
        // panel along the window's right edge (or its bottom) as in Explore, from the head down
        <div className={"figure-frame " + place} ref={setBodyEl}>
          <div className="figure-main">
          <ViewLine
            saving={savingNow}
            base={info.plot ? "saved" : "automatic"}
            from={fromShown}
            changed={changed}
            changedSinceFrom={!!fromShown && !!from.current && !same(from.current.changes, changes)}
            look={look}
            canUndo={history.past.length > 0}
            canRedo={history.future.length > 0}
            onUndo={() => setHistory(undo)}
            onRedo={() => setHistory(redo)}
            onBack={() => {
              from.current = null;
              change(() => NO_CHANGES);
            }}
            onSave={() => saveToFile()}
            onRemove={clearSaved}
            saveDisabled={saveBlocked}
            // the differences are known whichever of the two draws (plan 35 §17)
            differs={info.style_name && result?.style_in_file && (result.style_differences ?? []).length > 0 ? info.style_name : null}
            onDiffers={() => setShowDiffers(true)}
            onJson={() => setJsonView(true)}
          />
          {jsonView && (
            <JsonWindow
              id="file-view-json"
              title="This view as JSON"
              holds="view"
              value={{ lbd_view: 2, ...wholeSpec }}
              check={(v) => {
                if (typeof v !== "object" || v === null || Array.isArray(v)) return Promise.reject(new Error("The view must be a JSON object { … }"));
                return checkView(v as PlotSpec);
              }}
              onApply={(v) => setView(v as PlotSpec)}
              onClose={() => setJsonView(false)}
              hint="The view saved in the file (lbd_view 2): LBD's data choices and matplotlib's settings, numbers in the file's numbers. The controls edit the same settings. Ctrl+Space suggests calls."
            />
          )}
          {showDiffers && info.style_name && (
            <StyleDiffers
              name={info.style_name}
              result={result}
              usingComputer={changes.preset === info.style_name}
              onUse={(computer) => setPreset(computer ? info.style_name : null)}
              onClose={() => setShowDiffers(false)}
            />
          )}
          {!hasSaved && !changed && null}
          {/* the figure and controls, and the File contents panel beside or under them (plan 26 item 7) */}
          <div className="figure-body">
          <div className="plot-area figure-page">
            {/* only this column scrolls (plan 22.12): the head, the View line and the figure stay put */}
            <div className="controls-col">
            <TabBoundary what="These controls" resetKey={changes} onBack={history.past.length ? { label: "Undo the last change", run: () => setHistory(undo) } : undefined}>
            <FigureControls
              info={info}
              resolved={resolved}
              update={update}
              view={wholeSpec}
              styles={styles}
              defaultStyle={defaultStyle}
              preset={changes.preset}
              setPreset={setPreset}
              style={wholeStyle}
              savedStyle={savedStyle}
              setStyle={setStyle}
              setStyleAt={setStyleAt}
              result={result}
              placing={placing}
              onPlace={setPlacing}
            />
            </TabBoundary>
            {info.values.every((v) => drawnAxesOf(v).length === 0) && (
              // a file of single numbers drawn by its saved view (F-1417): the numbers, listed
              <div className="numbers-only" role="group" aria-label="Single numbers">
                <span className="muted small">Numbers:</span>
                <ul>
                  {info.values.map((v) => (
                    <li key={v.name}>
                      {v.label || v.name} = {v.text ?? "?"}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            </div>
            <div className="figure-col sticky-preview">
              {/* the toolbar keeps its layout while a figure is drawn (F-002): "Drawing…" sits on
                  the figure, the size has a fixed width, the notes are under the figure */}
              <div className="figure-toolbar">
                <label>
                  Zoom{" "}
                  <select value={zoom} onChange={(e) => setZoom(e.target.value)}>
                    {ZOOMS.map(([v, l]) => [v, v === "1" ? printLabel(printScale.calibrated) : l]).map(([v, l]) => (
                      <option key={v} value={v}>
                        {l}
                      </option>
                    ))}
                  </select>
                </label>
                {zoom !== "fit" && !printScale.calibrated && (
                  <button className="link small" onClick={openCalibration} title="Measure this screen once, so 100% is the printed size">
                    Calibrate
                  </button>
                )}
                <span className="muted small figure-size" title={result ? `Figure size: ${result.size_mm[0]} × ${result.size_mm[1]} mm` : undefined}>
                  {result ? `${result.size_mm[0]} × ${result.size_mm[1]} mm` : ""}
                </span>
                {/* a plugin's plot type that isn't here: drawn as its fallback, marked (plan 35 §19a) */}
                {result?.spec.drawn_as && (
                  <span className="warn small drawn-as" title={result.spec.drawn_as.words}>
                    drawn as {result.spec.drawn_as.title}: {result.spec.drawn_as.off ? `${result.spec.drawn_as.needs} is turned off` : `needs ${result.spec.drawn_as.needs}`}
                    {result.spec.drawn_as.off && (
                      <button className="link small" onClick={() => void setPluginOn(result.spec.drawn_as!.off!, true).catch((e) => toast((e as Error).message, "error"))}>
                        Turn it on
                      </button>
                    )}
                  </span>
                )}
                <span className="spacer" />
                <span className="export-group" title={nothing}>
                  <span className="muted small">Export:</span>
                  <button onClick={() => doExport("pdf")} disabled={!!nothing}>PDF</button>
                  <button onClick={() => doExport("svg")} disabled={!!nothing}>SVG</button>
                  <button onClick={() => doExport("png")} disabled={!!nothing}>PNG</button>
                  <button onClick={() => doExport("jpg")} disabled={!!nothing} title={nothing ?? "Blurs thin lines and text a little; prefer PDF or PNG"}>JPG</button>
                  <button onClick={copyFigure} disabled={!!nothing} title={nothing ?? "The figure as PNG on the clipboard, as Export makes it: paste it into slides or a chat"}>
                    Copy picture
                  </button>
                  {!nothing && <PluginExportButtons from={() => ({ path, spec: wholeSpec, preset: changes.preset, style: wholeStyle, whole: true })} />}
                </span>
              </div>
              {memoryAsk_ && (
                <MemoryQuestion
                  ask={memoryAsk_}
                  onTry={() => {
                    const q = memoryAsk_;
                    setMemoryAsk(null);
                    q.retry(true);
                  }}
                  onCancel={() => setMemoryAsk(null)}
                />
              )}
              <div className={"figure" + (zoom === "fit" ? " fit" : "") + (placing ? " placing" : "")} aria-busy={busy} ref={setFigEl}>
                {/* nothing to draw: said in the figure's place (plan 30 §3d.1) */}
                {renderError && history.past.length === 0 && !renderByPlugin && (
                  <PlotProblem className="figure-problem">
                    This figure can't be drawn: {inPageWords(renderError, labels)}
                    {renderCause === "your file" && <ReportIt path={path} message={renderError} />}
                    {renderPlugin && <> <ShowInOutput error={{ plugin: renderPlugin }} /></>}
                  </PlotProblem>
                )}
                <PlotMessages items={notes} scope={`figure:${path}`} where={`Figure · ${info.name}`} path={path} className="figure-notes" />
                {busy && (
                  <span className="drawing-badge" role="status">
                    Drawing…
                  </span>
                )}
                {legendDrag && result?.spec.legend_box && (
                  <span
                    className="legend-drag"
                    aria-hidden
                    style={{
                      left: legendDrag.left + (result.spec.legend_box.box[0] + legendDrag.dx) * legendDrag.img.width,
                      top: legendDrag.top + (result.spec.legend_box.box[1] + legendDrag.dy) * legendDrag.img.height,
                      width: result.spec.legend_box.box[2] * legendDrag.img.width,
                      height: result.spec.legend_box.box[3] * legendDrag.img.height,
                    }}
                  />
                )}
                {emptyWhy && (
                  <div className="figure-nothing" role="status">
                    {emptyWhy}
                  </div>
                )}
                {imgUrl && result && !emptyWhy && (
                  <img
                    onClick={figureClick}
                    onPointerDown={legendDown}
                    onPointerMove={legendMove}
                    onPointerUp={legendUp}
                    onPointerCancel={() => setLegendDrag(null)}
                    draggable={false}
                    src={imgUrl}
                    alt={`Plot of ${(resolved?.values ?? []).join(", ")} from ${info.name}`}
                    style={zoom === "fit" ? (fitWidth ? { width: fitWidth } : undefined) : { width: result.size_mm[0] * printScale.pxPerMm * Number(zoom) }}
                  />
                )}
              </div>
            </div>
            {/* at the bottom: under the figure, at the right of the controls (as Explore's) */}
            {place === "bottom" && inspector}
          </div>
          </div>
          </div>
          {/* at the right: along the window's edge from the head down */}
          {place === "side" && inspector}
        </div>
      )}

      {!figureMode && fileContents}
      {confirm && <ConfirmDialog request={confirm} onClose={() => setConfirm(null)} />}
    </div>
  );
}

/** A plugin's part named in a view ("lbd-demo:polar"): a plugin's id is "lbd-<name>". */
const PLUGIN_REF = /"lbd-[a-z0-9_-]+:[^"]+"/;

// The plot types as Save view's question names them.
/** A plugin's plot type ("<id>:<name>") by its title, as the Plot type menu shows it. */
const pluginTypeTitle = (kind: string) =>
  contributions(pluginsNow().all, "plot_types").find(({ plugin, part }) => `${plugin.id}:${part.name}` === kind)?.part.title ?? kind;

const KIND_NAMES: Record<string, string> = { auto: "automatic", curve: "curves", heatmap: "heat map", scatter: "scatter", matrix: "matrix", bars: "bars", bars3d: "3D bars", histogram: "histogram" };
/** A drawn figure's settings, without what the drawing found (frame, axes shown …). */
/** "a", "a and b", "a, b and c". */
function wordsAnd(items: string[]): string {
  return items.length < 2 ? (items[0] ?? "") : `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}`;
}

/** Save view's question on what an older LBD saved in the file (recheck R-8): it isn't read, so
 *  it isn't shown either; saving replaces it for good. */
function olderText(older: string[]): string {
  const [them, they] = older.length > 1 ? ["them", "they"] : ["it", "it"];
  return `An older LBD saved ${wordsAnd(older)} in this file. This LBD doesn't read ${them}, and saving this view replaces ${them}: ${they} can't be brought back.`;
}

const DRAWN_ANSWERS = ["frame", "shown", "legend_box", "drawn_curves", "slices", "style_grid", "along", "real_axes", "levels", "drawn_as"];
function drawnSettings(spec: PlotSpec): Record<string, unknown> {
  return Object.fromEntries(Object.entries(spec).filter(([k]) => !DRAWN_ANSWERS.includes(k)));
}

/** A saved view or style without its version stamp. */
function unstamped(v: object | null | undefined, stamp: string): Record<string, unknown> {
  return Object.fromEntries(Object.entries(v ?? {}).filter(([k]) => k !== stamp));
}

/** The limits and ticks of a part a plot may stop having (the right-hand axis, the colour scale). */
const STALE_PATHS: Record<"right" | "color", string[]> = {
  right: ["right_axes.ylim", "right_axes.yticks", "right_axes.yticklabels"],
  color: ["mappable.clim", "kwargs.colorbar.ticks"],
};

/** The changes that set the parts of `paths` the view as shown has to null (removed), and nothing else. */
function removing(shown: PlotSpec, changes: Record<string, unknown>, paths: string[]): Record<string, unknown> {
  const present = paths.filter((p) => viewAt(shown as Record<string, unknown>, p) !== undefined);
  return present.length ? withPaths(changes, Object.fromEntries(present.map((p) => [p, null]))) : changes;
}

// ---- file details ---------------------------------------------------------------------------

// Axis values, fetched once per file version and axis (to find the point nearest a typed value).
const axisCache = new Map<string, Promise<AxisValues>>();
function axisValues(path: string, version: string | null, axis: string): Promise<AxisValues> {
  const key = `${path}\n${version}\n${axis}`;
  if (!axisCache.has(key)) {
    const p = api.axis(path, axis);
    p.catch(() => axisCache.delete(key)); // a failure is retried next time
    axisCache.set(key, p);
  }
  return axisCache.get(key)!;
}

/** The position on an axis that isn't drawn: a slider, and a box to type the axis value. A typed
 *  value goes to the nearest measured point; the box then shows that point's exact value. */
export function SliceControl({ path, version, slice: s, onIndex }: { path: string; version: string | null; slice: Slice; onIndex: (i: number) => void }) {
  // in the unit the plots show for this axis (GHz, not 5000100000 Hz), and typed in it (F-1411)
  const [scale, setScale] = useState<{ unit: string; factor: number }>({ unit: s.unit, factor: 1 });
  useEffect(() => {
    let gone = false;
    setScale({ unit: s.unit, factor: 1 });
    if (s.elements || !s.unit || !takesPrefix(s.unit)) return;
    axisValues(path, version, s.axis).then(
      ({ values }) => !gone && setScale(shownUnit(values, s.unit)),
      () => undefined, // shown as stored
    );
    return () => {
      gone = true;
    };
  }, [path, version, s.axis, s.unit, s.elements]);
  const inShown = (v: number) => Number((v / scale.factor).toPrecision(12));
  const shown = s.text ?? (s.value === null ? "" : String(inShown(s.value)));
  const [text, setText] = useState(shown);
  const [note, setNote] = useState<string | null>(null);
  useEffect(() => setText(shown), [shown]);
  // ‹ ›: one point each, holding walks on at the pace the answers come back (21.1)
  const steps = useSteps(s.index, s.length, (i) => {
    setNote(null);
    onIndex(i);
  });

  const commit = async () => {
    if (text.trim() === shown) return;
    if (s.elements) {
      // an axis with elements (format 1.2): its positions are chosen by their text
      const i = s.elements.findIndex((e) => e.toLowerCase() === text.trim().toLowerCase());
      if (i < 0) {
        setNote(`Type one of: ${s.elements.slice(0, 8).join(", ")}${s.elements.length > 8 ? ", …" : ""}`);
        setText(shown);
        return;
      }
      setNote(null);
      steps.forget();
      if (i !== s.index) onIndex(i);
      return;
    }
    const wanted = Number(text.trim().replace("−", "-")) * scale.factor;
    if (text.trim() === "" || !Number.isFinite(wanted)) {
      setNote("Type a number");
      setText(shown);
      return;
    }
    try {
      const { values } = await axisValues(path, version, s.axis);
      let best = -1;
      values.forEach((v, i) => {
        if (v !== null && (best < 0 || Math.abs(v - wanted) < Math.abs((values[best] as number) - wanted))) best = i;
      });
      if (best < 0) return setNote("This axis has no numbers");
      const finite = values.filter((v): v is number => v !== null);
      const outside = wanted < Math.min(...finite) || wanted > Math.max(...finite);
      const u = scale.unit ? ` ${scale.unit}` : "";
      setNote(outside ? `${inShown(wanted)}${u} is outside the axis (${inShown(Math.min(...finite))} … ${inShown(Math.max(...finite))}${u}): nearest end` : null);
      setText(String(inShown(values[best] as number)));
      steps.forget();
      if (best !== s.index) onIndex(best);
    } catch (e) {
      setNote((e as Error).message);
      setText(shown);
    }
  };

  return (
    <div className="field">
      <label className="slice-head">
        <span>
          {s.label}
          <span className="muted small"> (point {s.index + 1} of {s.length})</span>
        </span>
        <span className="slice-value">
          <input
            aria-label={`${s.label} value`}
            value={text}
            onChange={(e) => setText(e.target.value)}
            onBlur={commit}
            onKeyDown={(e) => e.key === "Enter" && applyOnEnter(e)}
          />
          {scale.unit}
        </span>
      </label>
      <div className="slice-row">
        <button type="button" className="slice-step" title="Previous point" aria-label={`${s.label} previous point`} {...steps.previous}>
          ‹
        </button>
        <input
          type="range"
          aria-label={`${s.label} position`}
          min={0}
          max={s.length - 1}
          value={s.index}
          onChange={(e) => {
            setNote(null);
            steps.forget();
            onIndex(Number(e.target.value));
          }}
        />
        <button type="button" className="slice-step" title="Next point" aria-label={`${s.label} next point`} {...steps.next}>
          ›
        </button>
      </div>
      {note && <span className="muted small">{note}</span>}
    </div>
  );
}

/** What is inside a data file. `metaFilter`: the metadata tree folds (nested groups) and has a
 * filter box (the Library's right column, where metadata can be long). `layout` "library": the
 * Library's selected file, whose description, date and size are shown beside the preview
 * (FileFacts): here only the tables (without columns empty in every row), the metadata in
 * columns, and at the end, folded, what wrote the file. */
/** An axis's points: a variable sweep's inner axis counts its points per step (16.42). */
function pointsText(a: AxisInfo): string {
  const v = a.variable;
  if (!v) return String(a.length);
  if (!v.per_step) return String(v.total);
  const [lo, hi] = v.per_step;
  return `${lo === hi ? lo : `${lo}–${hi}`} per step (${v.total} in all)`;
}

/** What a value's data point holds (19.16): "vector of 3: x, y, z", "2 × 2 matrix: row I, Q ×
 * column I, Q", or "shape 2 × 3 × 4", with the names of positions and dimensions the file gives. */
export function pointText(p: NonNullable<ValueInfo["point"]>): string {
  const named = (k: string | null, el: string[] | null) => [k, el?.join(", ")].filter(Boolean).join(" ");
  const parts = p.shape.map((_, k) => named(p.labels[k] ?? null, p.elements[k] ?? null));
  const what = p.shape.length === 1 ? `vector of ${p.shape[0]}` : p.shape.length === 2 ? `${p.shape.join(" × ")} matrix` : `shape ${p.shape.join(" × ")}`;
  return parts.some(Boolean) ? `${what}: ${parts.map((t) => t || "numbered").join(" × ")}` : what;
}

/** The Figure page's Inspector: its key in this browser, and its tabs (Explore's without Cursors). */
const PANEL_KEY = "lbd-figure-panel";
const PANEL_TABS = ["about", "file", "meta", "labels"];

/** The folds of the Inspector's Values & axes tab (plan 29, item 8): open at first, remembered in
 * this browser once for every file and both pages (Explore, Figure), at the right and the bottom. */
const PANEL_FOLDS_KEY = "lbd-file-panel-folds";

/**
 * What is in a file. `part`: everything ("all": the Figure page of a file it can't plot), or one
 * tab of the Inspector (ui/SidePanel): "about" (the description and the file's details),
 * "tables" (Values and Axes, each a fold), "meta" (the metadata, with its filter). The Library's
 * preview and Explore's single-numbers page use the "library" layout of "all", without folds.
 */
export function FileDetails({ info, metaFilter = false, layout = "explore", part = "all" }: { info: FileInfo; metaFilter?: boolean; layout?: "explore" | "library"; part?: "all" | "about" | "tables" | "meta" }) {
  const tables = part === "all" || part === "tables", metaShown = part === "all" || part === "meta";
  const about = part === "about" || (part === "all" && layout !== "library");
  const folding = part === "tables";
  const [folds, setFold] = useFolds(PANEL_FOLDS_KEY, { values: true, axes: true });
  const [filter, setFilter] = useState("");
  const meta = metaFilter && filter.trim() ? filterMeta(info.meta, filter.trim().toLowerCase()) : info.meta;
  const library = layout === "library";
  // the Library leaves out a column that is empty in every row (a file without units, labels …)
  const vCols = { label: !library || info.values.some((v) => v.label), unit: !library || info.values.some((v) => v.unit) };
  const aCols = { label: !library || info.axes.some((a) => a.label || a.group), unit: !library || info.axes.some((a) => a.unit) };
  const points = info.values.some((v) => v.point); // the Data point column: only when a value has one
  const [resultsOpen, setResultsOpen] = useState<string[]>([]); // the sets of results unfolded
  const valueRow = (v: ValueInfo) => (
    <tr key={v.name}>
      <td><code>{v.group ? v.name.slice(v.group.id.length + 1) : v.name}</code></td>
      {vCols.label && (
        <td data-label="Label">
          {v.label}
          {v.categories && <span className="muted small"> (categories: {v.categories.join(", ")})</span>}
        </td>
      )}
      {vCols.unit && <td data-label="Unit">{v.unit}</td>}
      <td data-label="Axes">{(v.variable?.axes ?? v.axes).join(", ") || "—"}</td>
      {points && <td data-label="Data point">{v.point ? pointText(v.point) : ""}</td>}
      <td className="num" data-label="Shape">{v.variable ? v.variable.shape : v.shape.length ? v.shape.join(" × ") : `single number: ${v.text ?? "?"}`}</td>
      <td data-label="Type">{v.dtype}</td>
    </tr>
  );
  return (
    <div className={"details" + (library ? " library" : "")}>
      {about && (part === "about" ? (
        // the whole description, wrapping (the About tab)
        <p className={"file-description" + (info.description ? "" : " muted")}>{info.description || "No description"}</p>
      ) : (
        info.description && <p>{info.description}</p>
      ))}
      {about && <dl className="props">
        <dt>Created</dt>
        <dd>{info.created ? readableDate(info.created) : "—"}</dd>
        <dt>Written by</dt>
        <dd>{writtenBy(info)}</dd>
        <DataEdited info={info} />
        <dt>Size</dt>
        <dd>{formatBytes(info.size)}</dd>
        <dt>Format</dt>
        <dd>{formatLine(info)}</dd>
        <FileId info={info} />
        {info.matplotlib && (
          <>
            <dt>View saved with</dt>
            <dd>matplotlib {info.matplotlib}</dd>
          </>
        )}
        <OlderParts info={info} />
        <FilePluginResults path={info.path} />
        <FileEarlier path={info.path} />
      </dl>}

      {tables && <>
      <TablesFold folding={folding} name="values" title="Values" count={valueGroups(info.values).own.length} open={folds.values !== false} onToggle={setFold}>
      <table>
        <thead>
          <tr>
            <th>Name</th>
            {vCols.label && <th>Label</th>}
            {vCols.unit && <th>Unit</th>}
            <th>Axes</th>
            {points && <th>Data point</th>}
            <th>Shape</th>
            <th>Type</th>
          </tr>
        </thead>
        <tbody>
          {valueGroups(info.values).own.map(valueRow)}
        </tbody>
        {valueGroups(info.values).groups.map((g) => (
          <tbody key={g.id} className="result-rows">
            <tr>
              <td colSpan={7}>
                <button className="link" aria-expanded={resultsOpen.includes(g.id)} onClick={() => setResultsOpen((o) => (o.includes(g.id) ? o.filter((x) => x !== g.id) : [...o, g.id]))}>
                  <FoldMark open={resultsOpen.includes(g.id)} /> {g.title}
                </button>{" "}
                <span className="muted small">{g.values.length} numbers{g.values[0].axes.length ? ` over ${g.values[0].axes.join(", ")}` : ""}</span> <NotSaved values={g.values} />
              </td>
            </tr>
            {resultsOpen.includes(g.id) && g.values.map(valueRow)}
          </tbody>
        ))}
      </table>
      </TablesFold>

      <TablesFold folding={folding} name="axes" title="Axes" count={info.axes.length} open={folds.axes !== false} onToggle={setFold}>
      {/* a file of single numbers: said in words, as Metadata says None (F-1608) */}
      {info.axes.length === 0 ? <p className="muted">None: {info.values.length ? "single numbers only" : "the file holds no values"}</p> : <table>
        <thead>
          <tr>
            <th>Name</th>
            {aCols.label && <th>Label</th>}
            {aCols.unit && <th>Unit</th>}
            <th>Points</th>
            <th>From</th>
            <th>To</th>
            <th>Step</th>
          </tr>
        </thead>
        <tbody>
          {info.axes.map((a) => (
            <tr key={a.name}>
              <td><code>{a.name}</code></td>
              {aCols.label && <td data-label="Label">
                {a.variable?.label ?? a.label}
                {a.variable?.depends_on && (
                  <span className="muted small" title={`The points differ from one step of ${a.variable.depends_on} to the next`}>
                    {" "}(variable sweep: depends on {a.variable.depends_on})
                  </span>
                )}
              </td>}
              {aCols.unit && <td data-label="Unit">{a.unit}</td>}
              <td className="num" data-label="Points">{pointsText(a)}</td>
              {a.elements ? (
                <td colSpan={3} data-label="Elements" title={a.elements.join(", ")}>
                  {a.elements.slice(0, 6).join(", ")}
                  {a.elements.length > 6 ? ", …" : ""}
                </td>
              ) : (
                <AxisEnds a={a} />
              )}
            </tr>
          ))}
        </tbody>
      </table>}
      </TablesFold>

      </>}
      {metaShown && <>
      {part !== "meta" && <h3>Metadata</h3>}
      {metaFilter && !isEmptyObject(info.meta) && (
        <FilterBox className="meta-filter" value={filter} onChange={setFilter} placeholder="Find in metadata…" label="Find in metadata" />
      )}
      {isEmptyObject(info.meta) ? (
        <p className="muted">None</p>
      ) : isEmptyObject(meta) ? (
        <p className="muted">Nothing in the metadata matches "{filter.trim()}".</p>
      ) : (
        <MetaTree value={meta} fold={metaFilter} />
      )}
      </>}
    </div>
  );
}

/** Values or Axes in the Inspector: a fold (tree kind) whose count shows while folded; elsewhere a
 * plain heading. */
function TablesFold({ folding, name, title, count, open, onToggle, children }: { folding: boolean; name: string; title: string; count: number; open: boolean; onToggle: (name: string, open: boolean) => void; children: ReactNode }) {
  if (!folding)
    return (
      <>
        <h3>{title}</h3>
        {children}
      </>
    );
  return (
    <Fold kind="tree" name={name} title={title} count={open ? undefined : count} open={open} onToggle={onToggle} className="tables-fold">
      {children}
    </Fold>
  );
}

/** The file's format and who reads it, in one sentence (F-1224): "file format 1.2, read by LBD Viewer
 *  2.1.0 (it reads formats up to 3.0)". A file is written with the lowest format its content
 *  needs, so its number is often lower than the newest one. */
function formatLine(info: FileInfo): string {
  const file = `file format ${info.lbd_version}`;
  // the software's version by its name, the file's as "format", so the two never read alike (plan 33 item 4)
  return info.read_by ? `${file}, read by LBD Viewer ${info.read_by.version} (it reads file formats up to ${info.read_by.format})` : file;
}

/** The writer as the file says it ("python lbd 3.0.0"), with "recovered by …" when another program recovered the file after its
 *  measurement stopped (the measuring program stays the writer). */
function writtenBy(info: FileInfo): string {
  const by = info.writer ?? "—";
  return info.recovered_by ? `${by}; recovered by ${info.recovered_by}` : by;
}

/** "Data edited 2026-12-03 14:02 (values/S21)": the file's measured data was changed on request
 *  after it was measured (spec §1.1 `edited`, plan 31); several edits: how many and the last one,
 *  every edit in the tooltip. Nothing for data as measured. */
function DataEdited({ info }: { info: FileInfo }) {
  const list = info.edited ?? [];
  if (!list.length) return null;
  const edits = list.filter((e): e is { when: string; by: string; changed: string[] } => "when" in e);
  const count = edits.length + list.reduce((n, e) => n + ("more" in e ? e.more : 0), 0);
  const last = edits[edits.length - 1];
  const one = (e: { when: string; by: string; changed: string[] }) =>
    `${readableDate(e.when)} (${e.changed.join(", ")}) by ${e.by}`;
  const text = last
    ? (count === 1 ? `${readableDate(last.when)} (${last.changed.join(", ")})`
      : `${count} times, last ${readableDate(last.when)} (${last.changed.join(", ")})`)
    : `${count} times`;
  return (
    <>
      <dt>Data edited</dt>
      <dd className="data-edited" title={["Measured data changed on request after it was measured:", ...edits.map(one)].join("\n")}>
        {text}
      </dd>
    </>
  );
}

/** The Library's selected file beside its preview: its description, when it was created, its
 * size, and folded what wrote it and its format (what the "explore" layout of FileDetails shows
 * above its tables). The file's own facts stay here, apart from its metadata (plan 28, item 6). */
export function FileFacts({ info }: { info: FileInfo }) {
  return (
    <>
      {info.description && <p className="file-description">{info.description}</p>}
      <dl className="props">
        <dt>Created</dt>
        <dd>{info.created ? readableDate(info.created) : "—"}</dd>
        <dt>Size</dt>
        <dd>{formatBytes(info.size)}</dd>
        <DataEdited info={info} />
        <FileId info={info} />
        <FilePluginResults path={info.path} />
        <FileEarlier path={info.path} />
      </dl>
      <details className="file-written">
        <summary>File (written by, format)</summary>
        <dl className="props">
          <dt>Written by</dt>
          <dd>{writtenBy(info)}</dd>
          <dt>Format</dt>
          <dd>{formatLine(info)}</dd>
          {info.matplotlib && (
            <>
              <dt>View saved with</dt>
              <dd>matplotlib {info.matplotlib}</dd>
            </>
          )}
          <OlderParts info={info} />
        </dl>
      </details>
    </>
  );
}

/** A saved view or style an older LBD wrote (plan 28a D3): not read, the figure draws without it;
 *  the line says so in words (the server's text). Nothing for a file without one. */
function OlderParts({ info }: { info: FileInfo }) {
  return (
    <>
      {info.plot_older && (
        <>
          <dt>Saved view</dt>
          <dd className="older-part">{info.plot_older}</dd>
        </>
      )}
      {info.style_older && (
        <>
          <dt>Saved style</dt>
          <dd className="older-part">{info.style_older}</dd>
        </>
      )}
    </>
  );
}

/** The measurement's id, to paste into a notebook or the Library's search (a CSV's comments
 *  name it too). Nothing for a file without one. */
function FileId({ info }: { info: FileInfo }) {
  const toast = useToast();
  if (!info.id) return null;
  return (
    <>
      <dt title="The measurement's identity: the same wherever the file is moved or copied">Id</dt>
      <dd className="file-id">
        <code>{info.id}</code>
        <button className="ib" aria-label="Copy the id" title="Copy the id" onClick={() => void copyPath(info.id!, toast)}>
          <Icon name="copy" />
        </button>
      </dd>
    </>
  );
}

/** An axis's From and To (F-1605): its first and last stored points, in the sweep's direction (a
 * variable sweep: its range over the file), written by the page's one rule for numbers with a unit
 * (units.ts: 5120310000 Hz → 5.12031 GHz), both with the prefix of the larger one. */
function AxisEnds({ a }: { a: AxisInfo }) {
  const from = a.variable ? a.variable.min : a.first ?? a.min;
  const to = a.variable ? a.variable.max : a.last ?? a.max;
  const col = columnSi([from, to], a.unit ?? "");
  const step = a.uneven ? "uneven" : a.step == null ? "" : si(a.step, a.unit ?? "", 6);
  const text = (v: number | null) => (v == null ? "—" : col.unit ? `${col.show(v)} ${col.unit}` : col.show(v));
  return (
    <>
      <td className="num axis-wide" data-label="From">{text(from)}</td>
      <td className="num axis-wide" data-label="To">{text(to)}</td>
      <td className="num axis-wide" data-label="Step">{a.variable ? "" : step}</td>
      {/* in a narrow panel the three on one line, so an axis stays short */}
      <td className="axis-narrow" data-label="Range">
        {from === to || from == null ? text(from) : `${text(from)} to ${text(to)}`}
        {!a.variable && step ? `, ${a.uneven ? "uneven steps" : `step ${step}`}` : ""}
      </td>
    </>
  );
}

/** The longest key width the keys' column grows to, in characters; a longer key wraps. */
const META_KEY_MOST = 24;

/**
 * A file's metadata (22.10b): the plain entries (key: value) first, as rows of a key column and a
 * value column (in the Library's layout flowing through columns); then each group as a block of
 * the whole width with its heading ("fridge · 1 entry") and its own entries the same way. So
 * folding or opening a group (`fold`) changes only that block's height: nothing moves sideways.
 */
function MetaTree({ value, fold = false }: { value: JsonObject; fold?: boolean }) {
  const entries = Object.entries(value);
  const isGroup = (v: Json) => isObject(v) && !isArraySummary(v);
  const plain = entries.filter(([, v]) => !isGroup(v));
  const groups = entries.filter(([, v]) => isGroup(v)) as [string, JsonObject][];
  // the keys' column: as wide as the longest key here (monospace, so in characters)
  const keyWidth = Math.min(META_KEY_MOST, Math.max(0, ...plain.map(([k]) => k.length)));
  return (
    <div className="meta">
      {plain.length > 0 && (
        <ul className="meta-plain" style={{ "--meta-key": keyWidth } as import("react").CSSProperties}>
          {plain.map(([k, v]) => (
            <li key={k}>
              <span className="meta-key">{k}</span>
              <span className="meta-val" title={`${k}: ${metaText(v)}`}>{metaText(v)}</span>
            </li>
          ))}
        </ul>
      )}
      {groups.map(([k, v]) => {
        const n = Object.keys(v).length;
        const head = (
          <>
            <span className="meta-key">{k}</span>
            <span className="meta-count"> · {n === 1 ? "1 entry" : `${n} entries`}</span>
          </>
        );
        return (
          <section className="meta-group" key={k} aria-label={k}>
            {fold ? (
              <details open>
                <summary onClick={(e) => keepInPlace(e.currentTarget)}>{head}</summary>
                <MetaTree value={v} fold />
              </details>
            ) : (
              <>
                <div className="meta-group-head">{head}</div>
                <MetaTree value={v} />
              </>
            )}
          </section>
        );
      })}
    </div>
  );
}

/** Folding a group near the end makes its side shorter, and the browser then scrolls it back,
 * moving the clicked heading away from the pointer (F-1610). The side keeps its height (room at
 * its end, until it is scrolled next) and the heading stays where it was on screen. */
function keepInPlace(summary: HTMLElement) {
  const details = summary.parentElement;
  let side: HTMLElement | null = summary.parentElement;
  while (side && !(side.scrollHeight > side.clientHeight && /(auto|scroll)/.test(getComputedStyle(side).overflowY))) side = side.parentElement;
  if (!details || !side) return;
  const scroller = side;
  const top = summary.getBoundingClientRect().top, height = details.offsetHeight, scrolled = scroller.scrollTop;
  requestAnimationFrame(() => {
    const shrink = height - details.offsetHeight;
    if (shrink > 0) {
      const own = scroller.dataset.keptRoom ? Number(scroller.dataset.ownPad) : parseFloat(getComputedStyle(scroller).paddingBottom) || 0;
      const kept = Number(scroller.dataset.keptRoom ?? 0) + shrink;
      scroller.dataset.ownPad = String(own);
      scroller.dataset.keptRoom = String(kept);
      scroller.style.paddingBottom = `${own + kept}px`;
      scroller.scrollTop = scrolled;
      const giveBack = () => {
        delete scroller.dataset.keptRoom;
        delete scroller.dataset.ownPad;
        scroller.style.paddingBottom = "";
        for (const ev of ["wheel", "touchmove", "keydown"]) scroller.removeEventListener(ev, giveBack);
      };
      for (const ev of ["wheel", "touchmove", "keydown"]) scroller.addEventListener(ev, giveBack, { once: true });
    }
    scroller.scrollTop += summary.getBoundingClientRect().top - top;
  });
}

/** The metadata whose keys or values contain `text` (lower case); a group whose key matches is kept whole. */
function filterMeta(value: JsonObject, text: string): JsonObject {
  const out: JsonObject = {};
  for (const [k, v] of Object.entries(value)) {
    if (k.toLowerCase().includes(text)) out[k] = v;
    else if (isObject(v) && !isArraySummary(v)) {
      const inner = filterMeta(v as JsonObject, text);
      if (!isEmptyObject(inner)) out[k] = inner;
    } else if (metaText(v).toLowerCase().includes(text)) out[k] = v;
  }
  return out;
}

function isObject(v: Json): boolean {
  return typeof v === "object" && v !== null && !Array.isArray(v);
}

/** The key that marks a large array's summary (server.py jsonable): starting with a NUL character,
 *  which no metadata key of a file can hold, so a group with an entry "array" stays a group (F-1302). */
const ARRAY_SUMMARY = "\u0000array";

function isArraySummary(v: Json): boolean {
  return isObject(v) && (v as JsonObject)[ARRAY_SUMMARY] === true;
}

function metaText(v: Json): string {
  if (isArraySummary(v)) {
    const o = v as JsonObject;
    return `array ${(o.shape as number[]).join(" × ")} (${o.dtype}): ${JSON.stringify(o.preview)} …`;
  }
  return typeof v === "string" ? v : JSON.stringify(v);
}

/** "2026-10-15T20:02:28+08:00" → "2026-10-15 20:02:28 +08:00" (the Library's date format). */
function readableDate(iso: string): string {
  const m = /^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}(?::\d{2})?)(?:\.\d+)?(Z|[+-]\d{2}:?\d{2})?$/i.exec(iso);
  if (!m) return iso;
  return `${m[1]} ${m[2]}${m[3] ? ` ${m[3] === "Z" || m[3] === "z" ? "UTC" : m[3]}` : ""}`;
}
