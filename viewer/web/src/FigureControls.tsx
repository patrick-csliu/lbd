// The Figure page's controls (plan 20.20, mockup planning/mockups/20-figure-page.html): five folding
// sections — Data, Axes, Curves, Annotations, Style — and the View line above them. Data and Axes
// open by default; the others remember whether they are open (in this browser).

import { useRef, useState } from "react";
import { applyOnEnter } from "./overlay";
import type { ReactNode } from "react";

import { api } from "./api";
import type { FileInfo, JsonObject, PlotSpec, RenderResult } from "./api";
import { AnnotationsSection } from "./AnnotationsSection";
import type { Placing } from "./AnnotationsSection";
import { AxesRanges } from "./AxesRanges";
import { CurvesSection, curvesBadge } from "./CurvesSection";
import { DataForm } from "./DataForm";
import { HelpLink } from "./help";
import { JsonWindow } from "./JsonWindow";
import { kindOf } from "./plotKinds";
import { useEditorWords } from "./JsonWindow";
import { StyleCommon } from "./StyleCommon";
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
  /** A mark being placed by clicking on the figure (Annotations' Add), or null. */
  placing: Placing | null;
  onPlace: (p: Placing | null) => void;
}

export function FigureControls({ info, resolved, update, styles, defaultStyle, preset, setPreset, style, setStyle, setStyleAt, result, placing, onPlace }: FigureControlsProps) {
  const [open, setOpen] = useSections();
  const controlsRef = useRef<HTMLDivElement>(null);
  // the Curves section's link to where the legend is placed and shown: open Style, show its Legend row
  const openStyleSection = () => {
    setOpen("style", true);
    window.setTimeout(() => controlsRef.current?.querySelector("[role=group][aria-label=Legend]")?.scrollIntoView({ block: "center" }), 50);
  };
  const [jsonStyle, setJsonStyle] = useState(false);
  const [jsonAnn, setJsonAnn] = useState(false);
  const [allStyle, setAllStyle] = useState(false);
  const words = useEditorWords();
  const { layers } = useBaseLayers(preset, defaultStyle, info.style_name, info.style_base ?? null);

  if (!resolved) return <div className="controls muted small">Preparing…</div>;
  const kind = resolved.kind ?? "auto";
  const KindDisplay = kindOf(kind).display; // the plot type's look options (16.47)
  const annotations = resolved.annotations ?? [];
  const look = preset ?? (result?.style_saved ? `${info.style_name ?? "the file's"} (saved in the file)` : info.style_name ?? defaultStyle);


  return (
    <div className="controls figure-controls" ref={controlsRef}>
      <Section name="data" title={<>Data <HelpLink page="viewer/plotting.html" topic="plot controls" /></>} open={!!open.data} onToggle={setOpen}>
        <DataForm page="figure" info={info} kind={kind} spec={resolved} update={update} scales />
        {KindDisplay && (
          // the plot type's look options; empty for most maps, then not shown at all
          <div className="kind-display" role="group" aria-label="Display">
            <KindDisplay info={info} spec={resolved} resolved={resolved} update={update} page="figure" />
          </div>
        )}
      </Section>

      <Section name="axes" title="Axes" badge="labels · limits · ticks" open={!!open.axes} onToggle={setOpen}>
        {(
          [
            ["title", "Title"],
            ["x_label", "Horizontal label"],
            ["y_label", "Vertical label"],
            ...(kind === "curve" && (resolved.values ?? []).length > 1 ? [["right_label", "Right label"]] : []),
            ...(kind === "heatmap" || kind === "matrix" || (kind === "scatter" && resolved.color) ? [["z_label", "Colour bar label"]] : []),
          ] as [keyof PlotSpec, string][]
        ).map(([key, label]) => (
          // keyed on the current value so Undo and Back to saved view refresh the uncontrolled input
          <label key={`${key}:${(resolved[key] as string | undefined) ?? ""}`} className="field">
            <span>{label}</span>
            <input
              defaultValue={(resolved[key] as string | undefined) ?? ""}
              placeholder="automatic"
              onBlur={(e) => e.target.value !== ((resolved[key] as string | undefined) ?? "") && update({ [key]: e.target.value || undefined } as PlotSpec)}
              onKeyDown={(e) => e.key === "Enter" && applyOnEnter(e)}
            />
          </label>
        ))}
        <p className="muted small">Units are added automatically.</p>
        <AxesRanges spec={resolved} update={update} />
      </Section>

      {kind === "curve" && (
        <Section name="curves" title="Curves" badge={curvesBadge(resolved)} open={!!open.curves} onToggle={setOpen}>
          <CurvesSection spec={resolved} update={update} onLegend={openStyleSection} />
        </Section>
      )}

      <Section name="annotations" title="Annotations" badge={annotations.length || undefined} open={!!open.annotations || !!placing} onToggle={setOpen}>
        <AnnotationsSection spec={resolved} update={update} placing={placing} onPlace={onPlace} onJson={() => setJsonAnn(true)} canPlace={!!resolved.frame && !!resolved.shown?.x && !!resolved.shown?.y} />
      </Section>

      <Section name="style" title={<>Style <HelpLink page="styles/settings.html" topic="style settings" /></>} badge={look} open={!!open.style} onToggle={setOpen}>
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
        <StyleCommon kind={kind} style={style} layers={layers} schema={words?.schema ?? null} lists={words?.words ?? null} setStyleAt={setStyleAt} />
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
          hint="This file's own settings, on top of the preset (the Styles page's keys). Ctrl+Space suggests."
        />
      )}
      {jsonAnn && (
        <JsonWindow
          id="file-annotations-json"
          title="Annotations"
          holds="annotations"
          value={annotations}
          check={(v) => api.checkAnnotations(v)}
          onApply={(v) => update({ annotations: (v as unknown[]).length ? (v as PlotSpec["annotations"]) : undefined })}
          onClose={() => setJsonAnn(false)}
          hint="matplotlib methods or patches (units shown on the axes), or marks (the data's own unit). Ctrl+Space suggests."
        />
      )}
    </div>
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
