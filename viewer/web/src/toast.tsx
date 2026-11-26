import { createContext, ReactNode, useCallback, useContext, useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

import { giveFocusBack, useOverlayRoot } from "./overlay";

type Kind = "info" | "warning" | "error";
/** A button in the toast, e.g. "Undo"; the toast closes when it is clicked. */
export interface ToastAction {
  label: string;
  onClick: () => void;
}
interface Toast {
  id: number;
  text: string;
  kind: Kind;
  action?: ToastAction;
}

const ToastContext = createContext<(text: string, kind?: Kind, action?: ToastAction) => void>(() => undefined);

export function useToast() {
  return useContext(ToastContext);
}

let nextId = 1;

/** How long a message stays: warnings and errors longer, so they can be read; one with a button
 * (Undo) long enough to use it. */
function lifeMs(t: Toast): number {
  return t.action ? 8000 : { info: 3500, warning: 10000, error: 8000 }[t.kind];
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const show = useCallback((text: string, kind: Kind = "info", action?: ToastAction) => {
    const id = nextId++;
    setToasts((t) => [...t, { id, text, kind, action }]);
  }, []);
  const remove = useCallback((id: number) => setToasts((x) => x.filter((y) => y.id !== id)), []);
  // on top of everything: inside a modal dialog while one is open (overlay.ts)
  const root = useOverlayRoot(toasts.length > 0);
  return (
    <ToastContext.Provider value={show}>
      {children}
      {createPortal(
        <div className="toasts" role="status" aria-live="polite">
          {toasts.map((t) => (
            <ToastItem key={t.id} toast={t} onGone={remove} />
          ))}
        </div>,
        root,
      )}
    </ToastContext.Provider>
  );
}

/** One message. It stays while the pointer is on it or the focus is in it (its Undo or ✕), and
 * its time starts again when they leave (F-1911: it went after 8 s while being read or used). When
 * it goes with the focus in it, the focus goes back to where it was before. */
function ToastItem({ toast: t, onGone }: { toast: Toast; onGone: (id: number) => void }) {
  const box = useRef<HTMLDivElement>(null);
  const held = useRef({ pointer: false, focus: false });
  const timer = useRef<number | undefined>(undefined);
  const before = useRef<HTMLElement | null>(null);

  const start = useCallback(() => {
    window.clearTimeout(timer.current);
    if (held.current.pointer || held.current.focus) return;
    timer.current = window.setTimeout(() => onGone(t.id), lifeMs(t));
  }, [onGone, t]);
  useEffect(() => {
    start();
    return () => window.clearTimeout(timer.current);
  }, [start]);
  useLayoutEffect(() => {
    const el = box.current;
    return () => {
      // after React's commit (see useFocusReturn in overlay.ts)
      queueMicrotask(() => {
        const now = document.activeElement;
        if ((!now || now === document.body || el?.contains(now)) && before.current) giveFocusBack([before.current]);
      });
    };
  }, []);

  return (
    <div
      ref={box}
      className={`toast ${t.kind}`}
      onPointerEnter={() => {
        held.current.pointer = true;
        start();
      }}
      onPointerLeave={() => {
        held.current.pointer = false;
        start();
      }}
      onFocus={(e) => {
        if (!held.current.focus && e.relatedTarget instanceof HTMLElement && !box.current?.contains(e.relatedTarget)) before.current = e.relatedTarget;
        held.current.focus = true;
        start();
      }}
      onBlur={(e) => {
        if (box.current?.contains(e.relatedTarget as Node | null)) return;      // still inside
        held.current.focus = false;
        start();
      }}
    >
      <span>{t.text}</span>
      {t.action && (
        <button
          className="toast-action"
          onClick={() => {
            t.action!.onClick();
            onGone(t.id);
          }}
        >
          {t.action.label}
        </button>
      )}
      <button className="toast-close" aria-label="Close" title="Close" onClick={() => onGone(t.id)}>
        ×
      </button>
    </div>
  );
}
