// A window over the page that doesn't block it (plan 20a §7.4): the figure stays visible and usable
// while a JSON box or a long form is open. It opens centred, is dragged by its title bar, resized by
// its edges and corners, stays on screen (also when the browser window shrinks), and remembers its
// place and size per kind of window (`id`) in this browser. Esc or ✕ asks to close (`onClose`
// decides, e.g. asks first when there is unapplied text).

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { CloseButton } from "./ui/buttons";

import { useFocusReturn } from "./overlay";

interface Rect {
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
export function onScreen(r: Rect, view: { w: number; h: number }): Rect {
  const w = Math.max(Math.min(r.w, view.w - 16), Math.min(MIN_W, view.w));
  const h = Math.max(Math.min(r.h, view.h - 16), Math.min(MIN_H, view.h));
  const x = Math.min(Math.max(r.x, EDGE - w), view.w - EDGE);
  const y = Math.min(Math.max(r.y, 0), view.h - EDGE);
  return { x, y, w, h };
}

/** The rect moved in (and made smaller if it must) so the whole window is inside the browser
 * window, ✕ included: when the browser window gets narrower (F-1809). */
export function whole(r: Rect, view: { w: number; h: number }): Rect {
  const s = onScreen(r, view);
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

interface Props {
  /** The kind of window, for remembering its place and size (e.g. "style-json"). */
  id: string;
  title: ReactNode;
  onClose: () => void;
  children: ReactNode;
  /** Size when opened the first time. */
  width?: number;
  height?: number;
}

export function FloatingWindow({ id, title, onClose, children, width = 560, height = 480 }: Props) {
  const [rect, setRect] = useState<Rect>(() => whole(remembered(id) ?? centred(width, height), { w: window.innerWidth, h: window.innerHeight }));
  const [z, setZ] = useState(() => ++topZ);
  const rectRef = useRef(rect);
  rectRef.current = rect;
  const box = useRef<HTMLDivElement>(null);
  const innerOpen = useRef(false);            // an Esc pressed now is for a list or panel inside

  const front = useCallback(() => {
    if (z !== topZ) setZ(++topZ);
  }, [z]);

  // kept whole on screen when the browser window shrinks (F-1809: before, only its title bar)
  useEffect(() => {
    const fit = () => setRect((r) => whole(r, { w: window.innerWidth, h: window.innerHeight }));
    window.addEventListener("resize", fit);
    return () => window.removeEventListener("resize", fit);
  }, []);

  // focus inside when opened, so Esc and typing go here; back to what opened it when it closes
  useFocusReturn(box);
  useLayoutEffect(() => {
    const first = box.current?.querySelector<HTMLElement>("[data-autofocus], .cm-content, input, textarea, button");
    first?.focus();
  }, []);

  const drag = (e: React.PointerEvent, dir: Dir | "move") => {
    if (e.button !== 0) return;
    e.preventDefault();
    front();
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
        if (dir.includes("e")) w = Math.max(MIN_W, w + dx);
        if (dir.includes("s")) h = Math.max(MIN_H, h + dy);
        if (dir.includes("w")) {
          const nw = Math.max(MIN_W, w - dx);
          x += w - nw;
          w = nw;
        }
        if (dir.includes("n")) {
          const nh = Math.max(MIN_H, h - dy);
          y += h - nh;
          h = nh;
        }
      }
      setRect(onScreen({ x, y, w, h }, { w: window.innerWidth, h: window.innerHeight }));
    };
    const up = () => {
      el.removeEventListener("pointermove", move);
      el.removeEventListener("pointerup", up);
      el.removeEventListener("pointercancel", up);
      remember(id, rectRef.current);
    };
    el.addEventListener("pointermove", move);
    el.addEventListener("pointerup", up);
    el.addEventListener("pointercancel", up);
  };

  return (
    <div
      ref={box}
      className="floating"
      role="dialog"
      aria-label={typeof title === "string" ? title : undefined}
      style={{ left: rect.x, top: rect.y, width: rect.w, height: rect.h, zIndex: z }}
      onPointerDownCapture={front}
      onKeyDownCapture={(e) => {
        // what an Esc may close inside, seen before the key reaches it: the editor's suggestions
        // or its search panel (shown, not only about to be)
        innerOpen.current = e.key === "Escape" && !!(document.querySelector(".cm-tooltip-autocomplete") || box.current?.querySelector(".cm-search"));
      }}
      onKeyDown={(e) => {
        // Esc closes the innermost thing (F-1904): a field puts its value back (and stops the
        // key), the editor closes its suggestions or search panel; else the window
        if (e.key === "Escape" && !(e.defaultPrevented && innerOpen.current)) {
          e.stopPropagation();
          onClose();
        }
      }}
    >
      <div
        className="floating-title"
        tabIndex={0}
        title="Drag, or the arrow keys, to move the window; Shift+arrows to size it"
        onPointerDown={(e) => drag(e, "move")}
        onKeyDown={(e) => {
          // the key way to dragging (F-1907): arrows move it, Shift+arrows size it
          const d = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
          if (!d || e.target !== e.currentTarget) return;
          e.preventDefault();
          const r = rectRef.current;
          const next = e.shiftKey
            ? { ...r, w: Math.max(MIN_W, r.w + d[0] * KEY_STEP), h: Math.max(MIN_H, r.h + d[1] * KEY_STEP) }
            : { ...r, x: r.x + d[0] * KEY_STEP, y: r.y + d[1] * KEY_STEP };
          const fitted = onScreen(next, { w: window.innerWidth, h: window.innerHeight });
          setRect(fitted);
          remember(id, fitted);
        }}
      >
        <span className="floating-name" title={typeof title === "string" ? title : undefined}>{title}</span>
        {/* a press on it isn't the start of a drag of the window */}
        <span className="floating-close" onPointerDown={(e) => e.stopPropagation()}>
          <CloseButton what={`${typeof title === "string" ? title : "the window"} (Esc)`} onClick={onClose} />
        </span>
      </div>
      <div className="floating-body">{children}</div>
      {DIRS.map((d) => (
        <div key={d} className={`floating-edge floating-${d}`} onPointerDown={(e) => drag(e, d)} />
      ))}
    </div>
  );
}
