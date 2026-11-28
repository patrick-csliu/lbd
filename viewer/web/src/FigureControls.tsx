// The Figure page's controls (plan 20.20, mockup planning/mockups/20-figure-page.html; plan 28a §6):
// five folding sections — Data, Axes, Curves, Annotations, Style — and the View line above them.
// Data and Axes open by default; the others remember whether they are open (in this browser). Each
// field is bound to one stored setting of the view (lbd_view 2) or of the file's style (lbd_style
// 4); View as JSON… shows the same view, and an edit in either is an edit of both.

import { useMemo, useRef, useState } from "react";
import { applyOnEnter } from "./overlay";
import type { ReactNode } from "react";

import { api } from "./api";
import type { FileInfo, JsonObject, PlotCall, PlotSpec, RenderResult } from "./api";
import { AnnotationsSection } from "./AnnotationsSection";
import type { Placing } from "./AnnotationsSection";
import { AxesRanges, pathPatch } from "./AxesRanges";
import { CurvesSection, curvesBadge } from "./CurvesSection";
import { DataForm } from "./DataForm";
import { viewAt } from "./figureState";
import { HelpLink } from "./help";
import { JsonWindow, useEditorWords, useStyleCatalogue } from "./JsonWindow";
import { kindOf } from "./plotKinds";
import type { StyleLook } from "./plotOwn";
import { StyleCommon } from "./StyleCommon";
import { matplotlibLayer, setByLbd } from "./styleFields";
import { sourceOf } from "./styleLayers";
import { StyleWindow, useBaseLayers } from "./StyleWindow";

// ---- folding sections ---------------------------------------------------------------------

const SECTIONS_KEY = "lbd-figure-sections";
const OPEN_FIRST: Record<string, boolean> = { data: true, axes: true, curves: false, annotations: false, style: false };

function openSections(): Record<string, boolean> {
  try {
    return { ...OPEN_FIRST, ...JSON.parse(localStorage.getItem(SECTIONS_KEY) ?? "{}") };
  } catch {
    return { ...OPEN_FIRST };
  }
}

function useSections(): [Record<string, boolean>, (name: string, open: boolean) => void] {
  const [open, setOpen] = useState(openSections);
  const set = (name: string, value: boolean) => {
    setOpen((o) => {
      const next = { ...o, [name]: value };
      try {
        localStorage.setItem(SECTIONS_KEY, JSON.stringify(next));
      } catch {
        /* not remembered: they open as at first next time */
      }
      return next;
    });
  };
  return [open, set];
}

function Section({ name, title, badge, open, onToggle, children }: { name: string; title: ReactNode; badge?: ReactNode; open: boolean; onToggle: (name: string, open: boolean) => void; children: ReactNode }) {
  return (
    <details className="controls-section figure-section" open={open} onToggle={(e) => onToggle(name, (e.target as HTMLDetailsElement).open)}>
      <summary>
        {title}
        {badge !== undefined && badge !== null && badge !== "" && <span className="section-badge">{badge}</span>}
      </summary>
      <div className="section-body">{children}</div>
    </details>
  );
}


// ---- the controls ---------------------------------------------------------------------------

export interface FigureControlsProps {
  info: FileInfo;
  resolved: PlotSpec | undefined;
  update: (p: PlotSpec) => void;
  /** The view as shown (the saved one with this page's changes, what is left out left out). */
  view: PlotSpec;
  /** Replace the view as shown (View as JSON…). */
  setView: (v: PlotSpec) => void;
  /** Check a whole view before View as JSON… applies it (refused: why). */
  checkView: (v: PlotSpec) => Promise<unknown>;
  styles: string[];
  defaultStyle: string;
  /** The preset picked here, or null: the file's own look. */
  preset: string | null;
  setPreset: (p: string | null) => void;
  /** The file's own style as shown (saved, with this page's changes). */
  style: JsonObject;
  setStyle: (s: JsonObject) => void;
  /** Set one style setting (undefined: remove it). */
  setStyleAt: (path: string[], value: unknown) => void;
  result: RenderResult | null;
  /** A call being placed by clicking on the figure (Annotations' Add), or null. */
  placing: Placing | null;
  onPlace: (p: Placing | null) => void;
}

/** The label fields of the Axes section: the view's path, and the axis whose unit it shows. */
const LABELS: { path: string; label: string; axis: string | null }[] = [
  { path: "axes.title", label: "Title", axis: null },
  { path: "axes.xlabel", label: "Horizontal label", axis: "x" },
  { path: "axes.ylabel", label: "Vertical label", axis: "y" },
  { path: "right_axes.ylabel", label: "Right label", axis: "right" },
  { path: "kwargs.colorbar.label", label: "Colour bar label", axis: "color" },
];

export function FigureControls({ info, resolved, update, view, setView, checkView, styles, defaultStyle, preset, setPreset, style, setStyle, setStyleAt, result, placing, onPlace }: FigureControlsProps) {
  const [open, setOpen] = useSections();
  const controlsRef = useRef<HTMLDivElement>(null);
  // the Curves section's link to where the legend is placed and shown: open Style, show its Legend row
  const openStyleSection = () => {
    setOpen("style", true);
    window.setTimeout(() => controlsRef.current?.querySelector("[role=group][aria-label=Legend]")?.scrollIntoView({ block: "center" }), 50);
  };
  const [jsonStyle, setJsonStyle] = useState(false);
  const [jsonCalls, setJsonCalls] = useState(false);
  const [jsonView, setJsonView] = useState(false);
  const [allStyle, setAllStyle] = useState(false);
  const words = useEditorWords();
  const { catalogue, problem: noCatalogue } = useStyleCatalogue();
  const { layers } = useBaseLayers(preset, defaultStyle, info.style_name, info.style_base ?? null);
  const all = useMemo(() => (catalogue ? [matplotlibLayer(catalogue), ...layers] : layers), [catalogue, layers]);
  // the style as drawn, for the looks that are style settings (Grid, Show points) and new calls' look
  const look: StyleLook = {
    at: (p) => sourceOf(all, style, p).value,
    below: (p) => sourceOf(all, {}, p).value,
    set: (p, v) => setStyleAt(p, v),
  };

  if (!resolved) return <div className="controls muted small">Preparing…</div>;
  const kind = resolved.kind ?? "auto";
  const KindDisplay = kindOf(kind).display; // the plot type's look options (16.47)
  const calls = resolved.calls ?? [];
  const shown = resolved.shown ?? {};
  const look_ = preset ?? (result?.style_saved ? `${info.style_name ?? "the file's"} (saved in the file)` : info.style_name ?? defaultStyle);
  const labels = LABELS.filter((l) => {
    if (l.axis === "right") return kind === "curve" && !!shown.right;
    if (l.axis === "color") return !!shown.color || kind === "heatmap" || kind === "matrix" || (kind === "scatter" && !!resolved.color);
    return true;
  });
  const newLook = { frame: look.at(["rcparams", "axes.edgecolor"]), frameWidth: look.at(["rcparams", "axes.linewidth"]) };

  return (
    <div className="controls figure-controls" ref={controlsRef}>
      <div className="row view-json-row">
        <span className="spacer" />
        <button className="link small" onClick={() => setJsonView(true)} title="Every setting of this view as JSON: the same settings the controls edit">
          View as JSON…
        </button>
      </div>
      <Section name="data" title={<>Data <HelpLink page="viewer/plotting.html" topic="plot controls" /></>} open={!!open.data} onToggle={setOpen}>
        <DataForm page="figure" info={info} kind={kind} spec={resolved} update={update} scales kindProps={{ look }} />
        {KindDisplay && (
          // the plot type's look options; empty for most maps, then not shown at all
          <div className="kind-display" role="group" aria-label="Display">
            <KindDisplay info={info} spec={resolved} resolved={resolved} update={update} page="figure" look={look} />
          </div>
        )}
      </Section>

      <Section name="axes" title="Axes" badge="labels · limits · ticks" open={!!open.axes} onToggle={setOpen}>
        {labels.map((l) => (
          <LabelField key={`${l.path}:${JSON.stringify(viewAt(resolved, l.path) ?? "")}`} path={l.path} label={l.label} unit={l.axis ? shown[l.axis]?.unit : undefined} value={viewAt(resolved, l.path)} update={update} />
        ))}
        <AxesRanges spec={resolved} update={update} lbdSets={(path) => setByLbd(catalogue?.kinds, "view", path, kind)} />
      </Section>

      {kind === "curve" && (
        <Section name="curves" title="Curves" badge={curvesBadge(resolved)} open={!!open.curves} onToggle={setOpen}>
          <CurvesSection spec={resolved} update={update} onLegend={openStyleSection} />
        </Section>
      )}

      <Section name="annotations" title="Annotations" badge={calls.length || undefined} open={!!open.annotations || !!placing} onToggle={setOpen}>
        <AnnotationsSection spec={resolved} update={update} placing={placing} onPlace={onPlace} onJson={() => setJsonCalls(true)} look={newLook} canPlace={!!resolved.frame} />
      </Section>

      <Section name="style" title={<>Style <HelpLink page="styles/settings.html" topic="style settings" /></>} badge={look_} open={!!open.style} onToggle={setOpen}>
        <label className="field">
          <span>Preset or the file's style</span>
          <select value={preset ?? ""} onChange={(e) => setPreset(e.target.value || null)}>
            <option value="">{result?.style_saved ? `${info.style_name ?? "the style"} (saved in the file)` : `${info.style_name ?? defaultStyle} (${info.style_name ? "the file's" : "default"})`}</option>
            {styles.map((s) => (
              <option key={s} value={s}>
                {s}
                {s === defaultStyle ? " (default)" : ""}
              </option>
            ))}
          </select>
        </label>
        {noCatalogue && <div className="error-text small" role="alert">{noCatalogue}</div>}
        {catalogue ? (
          <StyleCommon kind={kind} catalogue={catalogue} style={style} layers={layers} lists={words?.words ?? null} setStyle={setStyle} />
        ) : (
          !noCatalogue && <p className="muted small">Loading the settings…</p>
        )}
        <div className="row">
          <button className="link" onClick={() => setAllStyle(true)} title="Every style setting, with where its value comes from">
            All style settings…
          </button>
          <span className="spacer" />
          <button className="link" onClick={() => setJsonStyle(true)} title="This file's own style settings, on top of the preset, as JSON">
            Style changes as JSON…
          </button>
        </div>
      </Section>

      {allStyle && (
        <StyleWindow
          preset={preset}
          defaultStyle={defaultStyle}
          fileStyleName={info.style_name}
          fileStyleBase={info.style_base ?? null}
          fileStyle={null}
          changes={style}
          onChange={setStyle}
          onClose={() => setAllStyle(false)}
          kind={kind}
        />
      )}
      {jsonStyle && (
        <JsonWindow
          id="file-style-json"
          title="Style changes for this file"
          holds="style"
          value={style}
          check={(v) => {
            if (typeof v !== "object" || v === null || Array.isArray(v)) return Promise.reject(new Error("The style must be a JSON object { … }"));
            return api.checkStyle(v as JsonObject);
          }}
          onApply={(v) => setStyle(v as JsonObject)}
          onClose={() => setJsonStyle(false)}
          hint="This file's own settings, on top of the preset (rcparams, kwargs, lbd, quantities). Ctrl+Space suggests."
        />
      )}
      {jsonCalls && (
        <JsonWindow
          id="file-calls-json"
          title="Annotations"
          holds="calls"
          value={calls}
          check={(v) => api.checkCalls(v)}
          onApply={(v) => update({ calls: Array.isArray(v) && v.length ? (v as PlotCall[]) : undefined })}
          onClose={() => setJsonCalls(false)}
          hint="matplotlib calls on the plot, their numbers in the file's numbers (Hz, not GHz). Ctrl+Space suggests."
        />
      )}
      {jsonView && (
        <JsonWindow
          id="file-view-json"
          title="This view as JSON"
          holds="view"
          value={{ lbd_view: 2, ...view }}
          check={(v) => {
            if (typeof v !== "object" || v === null || Array.isArray(v)) return Promise.reject(new Error("The view must be a JSON object { … }"));
            return checkView(v as PlotSpec);
          }}
          onApply={(v) => setView(v as PlotSpec)}
          onClose={() => setJsonView(false)}
          hint="The view saved in the file (lbd_view 2): LBD's data choices and matplotlib's settings, numbers in the file's numbers. The controls edit the same settings. Ctrl+Space suggests calls."
        />
      )}
    </div>
  );
}

/** A label of the Axes section: empty is automatic (the value's label with its unit as drawn);
 *  typed text is matplotlib's whole label, nothing added (plan 28a D2, §6). */
function LabelField({ path, label, unit, value, update }: { path: string; label: string; unit: string | undefined; value: unknown; update: (p: PlotSpec) => void }) {
  const typed = typeof value === "string" ? value : "";
  const inJson = value !== undefined && typeof value !== "string";
  return (
    // keyed (by the list) on the current value, so Undo and Back to saved view refresh the input
    <label className="field">
      <span>{label}</span>
      <input
        defaultValue={typed}
        placeholder={unit ? `automatic, with ${unit}` : "automatic"}
        onBlur={(e) => e.target.value !== typed && update(pathPatch({ [path]: e.target.value || null }))}
        onKeyDown={(e) => e.key === "Enter" && applyOnEnter(e)}
      />
      {typed && unit !== undefined && <small className="muted label-note">Units aren't added to typed text; this axis shows {unit || "no unit"} now.</small>}
      {inJson && <small className="set-in-json">set in JSON: {JSON.stringify(value)}</small>}
    </label>
  );
}

// ---- the View line --------------------------------------------------------------------------

export interface ViewLineProps {
  /** A save into the file is running: the line says so instead of "changed" (F-023). */
  saving?: boolean;
  /** What is shown: the saved view, automatic (nothing saved), or Explore's plot. */
  base: "saved" | "automatic";
  from: string | null;
  changed: boolean;
  /** Changed since it came from Explore (else "not saved"). */
  changedSinceFrom: boolean;
  look: string;
  canUndo: boolean;
  canRedo: boolean;
  onUndo: () => void;
  onRedo: () => void;
  onBack: () => void;
  onSave: () => void;
  onRemove: () => void;
  saveDisabled?: string | null;
  /** The style saved in the file differs from the preset of that name here (20a §11.11). */
  differs?: string | null;
  onDiffers?: () => void;
}

/** Save view's key (FileView.tsx): ⌘S on macOS, Ctrl+S elsewhere. */
const SAVE_KEY = /Mac|iPhone|iPad/.test(navigator.platform) ? "⌘S" : "Ctrl+S";

export function ViewLine(p: ViewLineProps) {
  const what = p.from ? `from ${p.from}` : p.base === "saved" ? "saved in the file" : "automatic";
  const state = p.saving
    ? "saving…"
    : p.from ? (p.changedSinceFrom ? "changed" : "not saved") : p.changed ? "changed" : p.base === "automatic" ? "nothing saved in the file" : "";
  const somethingToSave = p.changed || !!p.from || p.base === "automatic";
  return (
    <div className="view-line" role="group" aria-label="View">
      <span className="view-what">
        View: <strong>{what}</strong>
        {state && <span className="view-state"> · {state}</span>}
      </span>
      <span className="muted small view-look">Look: {p.look}</span>
      {p.differs && (
        <button className="link warn-link" onClick={p.onDiffers} title="See how they differ, and choose which one draws">
          ⚠ '{p.differs}' saved in this file differs from '{p.differs}' on this computer
        </button>
      )}
      <span className="spacer" />
      <button className="icon subtle" title="Undo (Ctrl+Z)" aria-label="Undo" disabled={!p.canUndo} onClick={p.onUndo}>
        ↶
      </button>
      <button className="icon subtle" title="Redo (Ctrl+Y)" aria-label="Redo" disabled={!p.canRedo} onClick={p.onRedo}>
        ↷
      </button>
      {/* only when there is a saved view to go back to (F-1225); Undo takes back changes otherwise */}
      {(p.changed || p.from) && p.base === "saved" && (
        <button onClick={p.onBack} title="Drop the unsaved changes and show the saved view again">
          Back to saved view
        </button>
      )}
      {/* Remove saved view never takes Save view's place (F-1200): a second click or Enter right
          after a save lands on Save view, greyed out, not on Remove; Remove asks first. */}
      {!somethingToSave && p.base === "saved" && (
        <button key="remove" className="subtle" onClick={p.onRemove} title="Remove the saved view from the file: it opens with the automatic plot (asks first)">
          Remove saved view
        </button>
      )}
      <button
        key="save"
        className="primary"
        onClick={p.onSave}
        disabled={!somethingToSave || !!p.saveDisabled}
        title={!somethingToSave ? "Nothing to save: this is the view saved in the file" : p.saveDisabled ?? `Store what is shown in the .lbd file: it opens like this everywhere (${SAVE_KEY})`}
      >
        Save view
      </button>
    </div>
  );
}
