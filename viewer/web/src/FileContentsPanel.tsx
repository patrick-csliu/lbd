// The Figure page's File contents panel (plan 26 item 7): what is in the file (FileDetails, as in
// the Library) in a panel of its own, closed until asked for. With room for the figure beside it
// (about 560 px) it is a right sidebar opened by a round ‹ handle on the right edge; with less, a
// bar at the bottom (▴ File contents) that opens a bottom panel. Open or closed, the width and the
// height are remembered in this browser, not per file. Escape closes it when the focus is in it.

import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent as ReactKeyboardEvent, PointerEvent as ReactPointerEvent, ReactNode } from "react";

const KEY = "lbd-figure-contents";
/** The room the figure keeps beside an open sidebar; less: the panel opens at the bottom. */
export const FIGURE_ROOM = 560;
const WIDTH = { first: 380, least: 280 };
const HEIGHT = { first: 0.4, least: 120 };

export interface ContentsPanelState {
  open: boolean;
  /** The sidebar's width in px. */
  width: number;
  /** The bottom panel's height, as a part of the page's height. */
  height: number;
}

function remembered(): ContentsPanelState {
  try {
    const s = JSON.parse(localStorage.getItem(KEY) ?? "{}");
    return {
      open: s.open === true,
      width: typeof s.width === "number" ? s.width : WIDTH.first,
      height: typeof s.height === "number" ? s.height : HEIGHT.first,
    };
  } catch {
    return { open: false, width: WIDTH.first, height: HEIGHT.first };
  }
}

/** The panel's state, remembered in this browser (shared by every Figure tab). */
export function useContentsPanel(): [ContentsPanelState, (s: Partial<ContentsPanelState>) => void] {
  const [state, setState] = useState(remembered);
  const set = (s: Partial<ContentsPanelState>) =>
    setState((old) => {
      const next = { ...old, ...s };
      try {
        localStorage.setItem(KEY, JSON.stringify(next));
      } catch {
        /* not remembered: it starts closed next time */
      }
      return next;
    });
  return [state, set];
}

interface Props {
  side: boolean;
  state: ContentsPanelState;
  set: (s: Partial<ContentsPanelState>) => void;
  areaHeight: number;
  children: ReactNode;
}

export function FileContentsPanel({ side, state, set, areaHeight, children }: Props) {
  const handle = useRef<HTMLButtonElement>(null);
  const [drag, setDrag] = useState<{ from: number; start: number } | null>(null);
  const most = Math.max(WIDTH.least, Math.round(window.innerWidth / 2));
  const width = Math.min(most, Math.max(WIDTH.least, state.width));
  const height = Math.max(HEIGHT.least, Math.round(state.height * Math.max(areaHeight, 1)));

  // a closed panel gives the focus back to its handle
  const wasOpen = useRef(state.open);
  useEffect(() => {
    if (wasOpen.current && !state.open) handle.current?.focus();
    wasOpen.current = state.open;
  }, [state.open]);

  const onKey = (e: ReactKeyboardEvent) => {
    if (e.key !== "Escape" || !state.open) return;
    e.stopPropagation();
    set({ open: false });
  };
  const down = (e: ReactPointerEvent<HTMLDivElement>) => {
    if (e.button !== 0) return;
    e.preventDefault();
    e.currentTarget.setPointerCapture(e.pointerId);
    setDrag({ from: side ? e.clientX : e.clientY, start: side ? width : height });
  };
  const move = (e: ReactPointerEvent<HTMLDivElement>) => {
    if (!drag) return;
    if (side) set({ width: Math.min(most, Math.max(WIDTH.least, drag.start + drag.from - e.clientX)) });
    else set({ height: Math.min(0.85, Math.max(HEIGHT.least, drag.start + drag.from - e.clientY) / Math.max(areaHeight, 1)) });
  };
  const toggle = (
    <button
      ref={handle}
      type="button"
      className={side ? "contents-handle" : "contents-bar"}
      aria-expanded={state.open}
      aria-label={state.open ? "Hide file contents" : "Show file contents"}
      title={state.open ? "Hide file contents (Esc)" : "Show file contents: values, axes, metadata"}
      onClick={() => set({ open: !state.open })}
    >
      {side ? (state.open ? "›" : "‹") : <>{state.open ? "▾" : "▴"} File contents</>}
    </button>
  );

  if (!state.open) return <div className={"contents-closed " + (side ? "side" : "bottom")}>{toggle}</div>;
  return (
    <aside
      className={"contents-panel " + (side ? "side" : "bottom")}
      aria-label="File contents"
      style={side ? { width } : { height }}
      onKeyDown={onKey}
    >
      <div
        className="contents-resizer"
        role="separator"
        aria-orientation={side ? "vertical" : "horizontal"}
        title="Drag to resize"
        onPointerDown={down}
        onPointerMove={move}
        onPointerUp={() => setDrag(null)}
        onPointerCancel={() => setDrag(null)}
      />
      {side && toggle}
      {side ? <h2 className="contents-title">File contents</h2> : <div className="contents-head">{toggle}</div>}
      {/* focusable, so a click in it takes the focus (Esc closes) and the keys scroll it */}
      <div className="contents-body" tabIndex={0}>
        {children}
      </div>
    </aside>
  );
}
