// Open in Figure asks what goes with it (plan 20.2 points 5, 7, 9): the panel's data selection is
// always taken; the zoom, a map's colour range, a 3D angle and a matrix's range only when ticked
// (off at first, remembered); looks are never taken (the figure's style decides) and what a
// figure can't draw is named. When the file's Figure tab has unsaved changes, the dialog says that
// opening replaces them, as one step Undo takes back; Cancel keeps them (no choice that does nothing, plan 21.5p).

import { useEffect, useRef, useState } from "react";

import { useFocusReturn } from "./overlay";

import type { PlotSpec } from "./api";

/** What an Explore panel hands over (ExploreTab builds it). */
export interface Handover {
  /** "panel 2", or "" for a single panel. */
  panel: string;
  /** The data selection, always taken: every data key, null where the panel has none (so the
   *  file's saved view doesn't fill it in). */
  spec: Record<string, unknown>;
  /** The data selection in words. */
  dataText: string;
  /** Taken when ticked. */
  optional: { id: string; label: string; detail: string; patch: PlotSpec }[];
  /** Never taken: the panel's looks (named). */
  looks: string[];
  /** Can't be drawn in a figure: operations, hidden traces … (named). */
  cannot: string[];
}

const CHOICES_KEY = "lbd-open-in-figure";

function remembered(): Record<string, boolean> {
  try {
    return JSON.parse(localStorage.getItem(CHOICES_KEY) ?? "{}");
  } catch {
    return {};
  }
}

/** The spec the figure starts from: the data, and the chosen extras merged in, group by group (`axes`, `mappable`, `kwargs`, `lbd`). */
export function handedSpec(h: Handover, chosen: Record<string, boolean>): Record<string, unknown> {
  const out: Record<string, unknown> = { ...h.spec };
  for (const o of h.optional) {
    if (!chosen[o.id]) continue;
    for (const [k, v] of Object.entries(o.patch)) {
      const now = out[k];
      out[k] = now && typeof now === "object" && v && typeof v === "object" ? { ...(now as object), ...(v as object) } : v;
    }
  }
  return out;
}

interface Props {
  handover: Handover;
  /** The Figure tab of this file has unsaved changes. */
  unsaved: boolean;
  onOpen: (spec: Record<string, unknown>) => void;
  onCancel: () => void;
}

export function OpenInFigureDialog({ handover: h, unsaved, onOpen, onCancel }: Props) {
  const [chosen, setChosen] = useState<Record<string, boolean>>(() => {
    const r = remembered();
    return Object.fromEntries(h.optional.map((o) => [o.id, !!r[o.id]]));
  });
  const ref = useRef<HTMLDialogElement>(null);
  useFocusReturn(ref);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  const open = () => {
    try {
      localStorage.setItem(CHOICES_KEY, JSON.stringify({ ...remembered(), ...chosen }));
    } catch {
      /* not remembered: they start unticked next time */
    }
    onOpen(handedSpec(h, chosen));
  };
  return (
    <dialog
      ref={ref}
      className="confirm-dialog open-in-figure"
      aria-label={`Open ${h.panel || "this plot"} in the Figure page`}
      onCancel={(e) => {
        e.preventDefault();
        onCancel();
      }}
      // Enter anywhere but on a button presses the main button (F-1217: it ticked the first box)
      onKeyDown={(e) => {
        if (e.key !== "Enter" || e.ctrlKey || e.altKey || e.metaKey || (e.target as HTMLElement).tagName === "BUTTON") return;
        e.preventDefault();
        open();
      }}
    >
        <h3>Open {h.panel || "this plot"} in the Figure page</h3>
        <section>
          <h4>Always taken</h4>
          <p className="small">✓ Data: {h.dataText}</p>
        </section>
        {h.optional.length > 0 && (
          <section>
            <h4>Choose</h4>
            {h.optional.map((o) => (
              <label key={o.id} className="check">
                <input type="checkbox" checked={!!chosen[o.id]} onChange={(e) => setChosen((c) => ({ ...c, [o.id]: e.target.checked }))} />
                {o.label} <span className="muted small">{o.detail}</span>
              </label>
            ))}
          </section>
        )}
        {(h.looks.length > 0 || h.cannot.length > 0) && (
          <section>
            <h4>Not taken</h4>
            {h.looks.length > 0 && <p className="small">Looks (the figure's style decides): {h.looks.join(", ")}</p>}
            {h.cannot.length > 0 && <p className="small">Can't be drawn in a figure: {h.cannot.join(" · ")}</p>}
          </section>
        )}
        {unsaved && (
          <section role="note" aria-label="The Figure tab has unsaved changes">
            <h4>The Figure tab of this file has unsaved changes</h4>
            <p className="small">Open in Figure replaces them (Undo there brings them back); Cancel keeps the figure as it is.</p>
          </section>
        )}
        <div className="dialog-buttons">
          <button onClick={onCancel}>Cancel</button>
          <button className="primary" onClick={open} autoFocus>
            Open in Figure
          </button>
        </div>
    </dialog>
  );
}
