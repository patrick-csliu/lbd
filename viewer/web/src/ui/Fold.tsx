// Folds (plan 29, item 10b): one component for every part of a page that folds, in two kinds by
// their job:
// - "card": a section of a page's controls (Explore's and Figure's Data, Display, Axes …): a
//   bordered card whose heading has ▾/▸, the title, its help and a badge at the right;
// - "tree": a part of one list or tree (Values and Axes in a file's panel, the Library sidebar's
//   lists, Styles' groups): a light heading with the same ▾/▸ mark and its count written "· N".
// Both remember whether they are open with `useFolds` (in this browser, one key per page).

import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import "./ui.css";

/** Told to every `useFolds` of this browser tab when one of them changes its folds, so two parts
 * that share a key (the Inspector's folds in Explore and Figure) show the same at once. */
const CHANGED = "lbd-folds-changed";

function remembered(storageKey: string, openFirst: Record<string, boolean>): Record<string, boolean> {
  try {
    return { ...openFirst, ...JSON.parse(localStorage.getItem(storageKey) ?? "{}") };
  } catch {
    return { ...openFirst };
  }
}

/** Which folds of one page are open, remembered in this browser under `storageKey`. Folds not
 * remembered yet open as `openFirst` says (closed when it doesn't name them). With `openEvent`,
 * another part of the page can open one by name: `window.dispatchEvent(new CustomEvent(openEvent,
 * { detail: name }))`. Parts that use the same key follow each other. */
export function useFolds(
  storageKey: string,
  openFirst: Record<string, boolean>,
  openEvent?: string,
): [Record<string, boolean>, (name: string, open: boolean) => void] {
  const [open, setOpen] = useState<Record<string, boolean>>(() => remembered(storageKey, openFirst));
  // the folds as they are now, also between a change and the render that shows it, so a change is
  // stored at once (a page closed right after a click keeps it)
  const now = useRef(open);
  now.current = open;
  const set = (name: string, on: boolean) => {
    if (now.current[name] === on) return;
    const next = { ...now.current, [name]: on };
    now.current = next;
    setOpen(next);
    try {
      localStorage.setItem(storageKey, JSON.stringify(next));
      // (only once it is stored: the others read it from there)
      window.setTimeout(() => window.dispatchEvent(new CustomEvent(CHANGED, { detail: storageKey })), 0);
    } catch {
      /* not remembered: it opens as at first next time */
    }
  };
  // another part with the same key changed its folds: read them again
  useEffect(() => {
    const changed = (e: Event) => {
      if ((e as CustomEvent<string>).detail !== storageKey) return;
      const stored = remembered(storageKey, openFirst);
      if (JSON.stringify(now.current) === JSON.stringify(stored)) return;
      now.current = stored;
      setOpen(stored);
    };
    window.addEventListener(CHANGED, changed);
    return () => window.removeEventListener(CHANGED, changed);
  });
  useEffect(() => {
    if (!openEvent) return;
    const show = (e: Event) => set((e as CustomEvent<string>).detail, true);
    window.addEventListener(openEvent, show);
    return () => window.removeEventListener(openEvent, show);
  });
  return [open, set];
}

/** The ▾ / ▸ mark of every fold (one size and colour everywhere). Drawn by CSS, so it isn't part of
 * the heading's text (a heading reads "Data", not "▾Data"). */
export function FoldMark({ open }: { open: boolean }) {
  return <span className={"fold-mark" + (open ? " open" : "")} aria-hidden="true" />;
}

/** A count beside a fold's title, written the same way everywhere: "· 3". */
export function FoldCount({ n }: { n: number | string }) {
  return <span className="fold-count">· {n}</span>;
}

export function Fold({
  kind,
  name,
  title,
  help,
  badge,
  count,
  open,
  onToggle,
  className = "",
  children,
}: {
  kind: "card" | "tree";
  /** its name in `useFolds` */
  name: string;
  title: ReactNode;
  /** a help link after the title (card) */
  help?: ReactNode;
  /** a short text at the heading's right end (card) */
  badge?: ReactNode;
  /** how many things it holds, shown as "· N" (tree; shown open and folded) */
  count?: number | string;
  open: boolean;
  onToggle: (name: string, open: boolean) => void;
  className?: string;
  children: ReactNode;
}) {
  if (kind === "card") {
    // <details>: the browser's own fold (Enter/Space on the heading, find-in-page opens it). A click
    // on the heading (or Enter/Space) changes it at once, not after the browser's later toggle
    // event, so it is remembered even when the page closes right after; a link in the heading
    // (its help) stays a link.
    return (
      <details className={`fold-card ${className}`} data-fold={name} open={open} onToggle={(e) => onToggle(name, (e.currentTarget as HTMLDetailsElement).open)}>
        <summary
          onClick={(e) => {
            if ((e.target as HTMLElement).closest("a, button, input, select")) return;
            e.preventDefault();
            onToggle(name, !open);
          }}
        >
          <FoldMark open={open} />
          <span className="fold-title">{title}</span>
          {help}
          {badge !== undefined && badge !== null && badge !== "" && <span className="fold-badge">{badge}</span>}
        </summary>
        <div className="fold-body">{children}</div>
      </details>
    );
  }
  return (
    <section className={`fold-tree ${className}`} data-fold={name}>
      <button className="fold-head" aria-expanded={open} onClick={() => onToggle(name, !open)}>
        <FoldMark open={open} />
        <span className="fold-title">{title}</span>
        {count !== undefined && <FoldCount n={count} />}
      </button>
      {open && <div className="fold-body">{children}</div>}
    </section>
  );
}
