// Messages (plan 29, item 10h): three kinds, each one component, the same on every page:
// - Problem (red): something didn't happen ("This plot can't be shown"); never folds;
// - Warning (yellow): it was done, but look at this; a long one folds (item 11);
// - Note (neutral): done, or information.
// `inline` draws one as a line under a field instead of a box over a part of the page.

import { useState } from "react";
import type { ReactNode } from "react";
import { FoldMark } from "./Fold";
import "./ui.css";

export function Problem({ children, inline, className = "" }: { children: ReactNode; inline?: boolean; className?: string }) {
  return (
    <div className={`msg msg-problem${inline ? " inline" : ""} ${className}`} role="alert">
      {children}
    </div>
  );
}

export function Note({ children, inline, className = "" }: { children: ReactNode; inline?: boolean; className?: string }) {
  return (
    <div className={`msg msg-note${inline ? " inline" : ""} ${className}`} role="status">
      {children}
    </div>
  );
}

/** A note as said on its own file's page: without the file's name in front ("rabi.lbd: …"), which
 * the page already shows (plan 29, item 11). Only the file's own name is taken off. */
export function withoutFileName(note: string, fileName: string): string {
  return note.startsWith(`${fileName}: `) ? note.slice(fileName.length + 2) : note;
}

/** The heading of a plot's notes, the same on Explore and Figure: "⚠ 2 notes about this plot". */
export const plotNotesTitle = (n: number) => `⚠ ${n} note${n === 1 ? "" : "s"} about this plot`;

/** Notes longer than this many (one note, or more than one) fold. */
const FOLDS_FROM = 2;

/** A short fingerprint of the notes, so a folded box opens again when they change. */
function fingerprint(items: string[]): string {
  let h = 0;
  for (const c of items.join("\n")) h = (h * 31 + c.charCodeAt(0)) | 0;
  return String(h >>> 0);
}

/**
 * A warning: one text (`children`), or a list of notes (`items`, each said once). A list folds
 * under a heading (`title(n)`, e.g. "⚠ 2 notes about this plot"): open at first; folded, it shows
 * the first note's start. With `foldKey`, being folded is remembered in this browser for that key
 * while the notes are the same; new or changed notes open it again, so nothing new is missed.
 * Open, it is at most a few lines tall and scrolls inside.
 */
export function Warning({
  children,
  items,
  title,
  foldKey,
  inline,
  className = "",
  label,
}: {
  children?: ReactNode;
  items?: string[];
  title?: (n: number) => string;
  foldKey?: string;
  inline?: boolean;
  className?: string;
  /** the list's name, for screen readers: "Notes about this plot" */
  label?: string;
}) {
  const notes = items ? items.filter((w, i) => items.indexOf(w) === i) : null;
  const key = foldKey && notes ? `lbd-folded:${foldKey}` : null;
  const print = notes ? fingerprint(notes) : "";
  const [folded, setFolded] = useState<string | null>(() => {
    try {
      return key ? localStorage.getItem(key) : null;
    } catch {
      return null;
    }
  });
  if (!notes) {
    return (
      <div className={`msg msg-warning${inline ? " inline" : ""} ${className}`} role="status">
        {children}
      </div>
    );
  }
  if (!notes.length) return null;
  const isFolded = folded === print;
  const toggle = () => {
    const next = isFolded ? null : print;
    setFolded(next);
    try {
      if (!key) return;
      if (next) localStorage.setItem(key, next);
      else localStorage.removeItem(key);
    } catch {
      /* not remembered */
    }
  };
  const foldable = notes.length >= FOLDS_FROM || notes[0].length > 160;
  const heading = title ? title(notes.length) : `⚠ ${notes.length} note${notes.length === 1 ? "" : "s"}`;
  return (
    <div className={`msg msg-warning msg-list ${className}`} role="status">
      {foldable && (
        <button className="msg-head" aria-expanded={!isFolded} onClick={toggle}>
          <FoldMark open={!isFolded} />
          <span>{heading}</span>
          {isFolded && <span className="msg-first">{notes[0]}</span>}
        </button>
      )}
      {(!foldable || !isFolded) && (
        <ul className="msg-items" aria-label={label}>
          {notes.map((w) => (
            <li key={w}>{w}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
