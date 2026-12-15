// A window over the page that doesn't block it (plan 20a §7.4): the figure stays visible and usable
// while a JSON box or a long form is open. It opens centred, is dragged by its title bar, resized by
// its edges and corners, stays on screen (also when the browser window shrinks), and remembers its
// place and size per kind of window (`id`) in this browser. Esc or ✕ asks to close (`onClose`
// decides, e.g. asks first when there is unapplied text).
// A plugin's window (plan 35 §8, PluginScreen.tsx) is the same window with a few options: its own
// start place and smallest size, a fixed size (`resizable` false: moved only), its place kept by
// its owner (`onMoved`), minimise and maximise (`shape`), and Esc left to its content.

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { Icon } from "./icons";
import { CloseButton } from "./ui/buttons";

import { useFocusReturn } from "./overlay";

export interface Rect {
  x: number;
  y: number;
  w: number;
  h: number;
}

const MIN_W = 300;
const MIN_H = 180;
const EDGE = 40;            // at least this much of the window stays on screen (its title bar always)
const KEY_STEP = 20;        // px per arrow key on the title (move; with Shift: size)
let topZ = 1000;            // the last window touched is in front

function storageKey(id: string): string {
  // "-2": plan 26 opens the JSON windows larger; places kept from before are not used
  return `lbd-floating-2-${id}`;
}

function remembered(id: string): Rect | null {
  try {
    const r = JSON.parse(localStorage.getItem(storageKey(id)) ?? "null");
    if (r && ["x", "y", "w", "h"].every((k) => typeof r[k] === "number")) return r as Rect;
  } catch {
    /* no storage here (private window): opens centred */
  }
  return null;
}

function remember(id: string, r: Rect): void {
  try {
    localStorage.setItem(storageKey(id), JSON.stringify(r));
  } catch {
    /* not kept: it opens centred next time */
  }
}

/** The rect moved and sized so the window fits the browser window and its title bar can be reached. */
export function onScreen(r: Rect, view: { w: number; h: number }, min = { w: MIN_W, h: MIN_H }): Rect {
  const w = Math.max(Math.min(r.w, view.w - 16), Math.min(min.w, view.w));
  const h = Math.max(Math.min(r.h, view.h - 16), Math.min(min.h, view.h));
  const x = Math.min(Math.max(r.x, EDGE - w), view.w - EDGE);
  const y = Math.min(Math.max(r.y, 0), view.h - EDGE);
  return { x, y, w, h };
}

/** The rect moved in (and made smaller if it must) so the whole window is inside the browser
 * window, ✕ included: when the browser window gets narrower (F-1809). */
export function whole(r: Rect, view: { w: number; h: number }, min = { w: MIN_W, h: MIN_H }): Rect {
  const s = onScreen(r, view, min);
  return { ...s, x: Math.max(0, Math.min(s.x, view.w - s.w)), y: Math.max(0, Math.min(s.y, view.h - s.h)) };
}

function centred(w: number, h: number): Rect {
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const ww = Math.min(w, Math.round(vw * 0.9), vw - 32);    // at most 90 % of the window
  const hh = Math.min(h, Math.round(vh * 0.9), vh - 32);
  return { x: Math.round((vw - ww) / 2), y: Math.round((vh - hh) / 2), w: ww, h: hh };
}

type Dir = "n" | "s" | "e" | "w" | "ne" | "nw" | "se" | "sw";
const DIRS: Dir[] = ["n", "s", "e", "w", "ne", "nw", "se", "sw"];
/** Shown whole (normal), down to its title bar (min), or over the whole browser window (max). */
export type Shape = "normal" | "min" | "max";
const MAX_MARGIN = 8;

interface Props {
  /** The kind of window, for remembering its place and size (e.g. "style-json"). */
  id: string;
  title: ReactNode;
  onClose: () => void;
  children: ReactNode;
  /** Size when opened the first time. */
  width?: number;
  height?: number;
  // ---- a plugin's window (plan 35 §8); the defaults are the other windows' ----
  /** where it starts (else its remembered place, else centred) */
  start?: Rect;
  /** its place kept by its owner, after each move or resize (then nothing is kept in this browser) */
  onMoved?: (r: Rect) => void;
  /** its smallest size */
  min?: { w: number; h: number };
  /** false: a fixed size (moved only) */
  resizable?: boolean;
  /** false: Esc is left to what the window shows */
  escCloses?: boolean;
  /** false: opening it doesn't move the focus into it (a window opened again after a reload);
   *  "title": to its title bar */
  autoFocus?: boolean | "title";
  /** a new number: brought to the front (opened again) */
  raise?: number;
  /** minimised or maximised, with their buttons in the title bar (given with `onShape`) */
  shape?: Shape;
  onShape?: (shape: Shape) => void;
  /** more words in the title bar, after the title (a plugin's name) */
  after?: ReactNode;
  className?: string;
}

export function FloatingWindow({ id, title, onClose, children, width = 560, height = 480, start, onMoved, min = { w: MIN_W, h: MIN_H },
  resizable = true, escCloses = true, autoFocus = true, raise, shape = "normal", onShape, after, className = "" }: Props) {
  const view = () => ({ w: window.innerWidth, h: window.innerHeight });
  const [rect, setRect] = useState<Rect>(() => whole(start ?? remembered(id) ?? centred(width, height), view(), min));
  const [z, setZ] = useState(() => ++topZ);
  const rectRef = useRef(rect);
  rectRef.current = rect;
  const box = useRef<HTMLDivElement>(null);
  const innerOpen = useRef(false);            // an Esc pressed now is for a list or panel inside
  const keep = (r: Rect) => (onMoved ? onMoved(r) : remember(id, r));
  const sized = resizable && shape === "normal";
  const moved = shape !== "max";

  const front = useCallback(() => {
    if (z !== topZ) setZ(++topZ);
  }, [z]);
  // opened again: to the front in the same paint as what said so (a layout effect: no frame where
  // the message shows and the window is still behind)
  const raised = useRef(raise);
  useLayoutEffect(() => {
    if (raise !== raised.current) setZ(++topZ);
    raised.current = raise;
  }, [raise]);
  // a click inside a frame (a plugin's screen) never reaches this page: the focus going into it does.
  // From one frame straight to another this page gets no event (its window has no focus to lose),
  // so while the focus is in a frame, which frame has it is looked at every 200 ms.
  useEffect(() => {
    let timer: number | undefined;
    const check = () => {
      const el = document.activeElement;
      if (el instanceof HTMLIFrameElement && box.current?.contains(el)) setZ((now) => (now === topZ ? now : ++topZ));
    };
    const blur = () => {
      window.setTimeout(check, 0);
      if (timer === undefined) timer = window.setInterval(check, 200);
    };
    const focus = () => {
      if (timer !== undefined) window.clearInterval(timer);
      timer = undefined;
    };
    window.addEventListener("blur", blur);
    window.addEventListener("focus", focus);
    return () => {
      window.removeEventListener("blur", blur);
      window.removeEventListener("focus", focus);
      focus();
    };
  }, []);

  // kept whole on screen when the browser window shrinks (F-1809: before, only its title bar)
  useEffect(() => {
    const fit = () => setRect((r) => whole(r, view(), min));
    window.addEventListener("resize", fit);
    return () => window.removeEventListener("resize", fit);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // focus inside when opened, so Esc and typing go here; back to what opened it when it closes
  useFocusReturn(box, autoFocus !== false);
  useLayoutEffect(() => {
    if (autoFocus === false) return;
    const first = box.current?.querySelector<HTMLElement>(autoFocus === "title" ? ".floating-title" : "[data-autofocus], .cm-content, input, textarea, button");
    first?.focus();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const drag = (e: React.PointerEvent, dir: Dir | "move") => {
    if (e.button !== 0) return;
    e.preventDefault();
    front();
    if (dir === "move" ? !moved : !sized) return;
    const start = { px: e.clientX, py: e.clientY, r: rectRef.current };
    const el = e.currentTarget as HTMLElement;
    el.setPointerCapture(e.pointerId);
    const move = (ev: PointerEvent) => {
      const dx = ev.clientX - start.px;
      const dy = ev.clientY - start.py;
      let { x, y, w, h } = start.r;
      if (dir === "move") {
        x += dx;
        y += dy;
      } else {
        if (dir.includes("e")) w = Math.max(min.w, w + dx);
        if (dir.includes("s")) h = Math.max(min.h, h + dy);
        if (dir.includes("w")) {
          const nw = Math.max(min.w, w - dx);
          x += w - nw;
          w = nw;
        }
        if (dir.includes("n")) {
          const nh = Math.max(min.h, h - dy);
          y += h - nh;
          h = nh;
        }
      }
      setRect(onScreen({ x, y, w, h }, view(), min));
    };
    const up = () => {
      el.removeEventListener("pointermove", move);
      el.removeEventListener("pointerup", up);
      el.removeEventListener("pointercancel", up);
      keep(rectRef.current);
    };
    el.addEventListener("pointermove", move);
    el.addEventListener("pointerup", up);
    el.addEventListener("pointercancel", up);
  };

  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const shown = shape === "max" ? { x: MAX_MARGIN, y: MAX_MARGIN, w: vw - 2 * MAX_MARGIN, h: vh - 2 * MAX_MARGIN } : rect;
  const name = typeof title === "string" ? title : "the window";
  const shapeButton = (to: Shape, icon: "minimize" | "maximize" | "restore", words: string) => (
    <button type="button" className="close-button floating-shape" aria-label={`${words} ${name}`} title={`${words} ${name}`} onClick={() => onShape?.(to)}>
      <Icon name={icon} />
    </button>
  );
  return (
    <div
      ref={box}
      className={`floating ${className}` + (shape === "min" ? " floating-min" : "") + (shape === "max" ? " floating-max" : "")}
      role="dialog"
      aria-label={typeof title === "string" ? title : undefined}
      style={{ left: shown.x, top: shown.y, width: shown.w, ...(shape === "min" ? {} : { height: shown.h }), zIndex: z }}
      onPointerDownCapture={front}
      onKeyDownCapture={(e) => {
        // what an Esc may close inside, seen before the key reaches it: the editor's suggestions
        // or its search panel (shown, not only about to be)
        innerOpen.current = e.key === "Escape" && !!(document.querySelector(".cm-tooltip-autocomplete") || box.current?.querySelector(".cm-search"));
      }}
      onKeyDown={(e) => {
        // Esc closes the innermost thing (F-1904): a field puts its value back (and stops the
        // key), the editor closes its suggestions or search panel; else the window
        if (escCloses && e.key === "Escape" && !(e.defaultPrevented && innerOpen.current)) {
          e.stopPropagation();
          onClose();
        }
      }}
    >
      <div
        className="floating-title"
        tabIndex={0}
        title={sized ? "Drag, or the arrow keys, to move the window; Shift+arrows to size it" : moved ? "Drag, or the arrow keys, to move the window" : undefined}
        onPointerDown={(e) => drag(e, "move")}
        onKeyDown={(e) => {
          // the key way to dragging (F-1907): arrows move it, Shift+arrows size it
          const d = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
          if (!d || e.target !== e.currentTarget) return;
          e.preventDefault();
          if (e.shiftKey ? !sized : !moved) return;
          const r = rectRef.current;
          const next = e.shiftKey
            ? { ...r, w: Math.max(min.w, r.w + d[0] * KEY_STEP), h: Math.max(min.h, r.h + d[1] * KEY_STEP) }
            : { ...r, x: r.x + d[0] * KEY_STEP, y: r.y + d[1] * KEY_STEP };
          const fitted = onScreen(next, view(), min);
          setRect(fitted);
          keep(fitted);
        }}
      >
        <span className="floating-name" title={typeof title === "string" ? title : undefined}>{title}</span>
        {after}
        {/* a press on them isn't the start of a drag of the window */}
        <span className="floating-close" onPointerDown={(e) => e.stopPropagation()}>
          {onShape && (shape === "min" ? shapeButton("normal", "restore", "Restore") : shapeButton("min", "minimize", "Minimise"))}
          {onShape && resizable && (shape === "max" ? shapeButton("normal", "restore", "Restore") : shapeButton("max", "maximize", "Maximise"))}
          <CloseButton what={escCloses ? `${name} (Esc)` : name} onClick={onClose} />
        </span>
      </div>
      <div className="floating-body">{children}</div>
      {sized && DIRS.map((d) => (
        <div key={d} className={`floating-edge floating-${d}`} onPointerDown={(e) => drag(e, d)} />
      ))}
    </div>
  );
}
