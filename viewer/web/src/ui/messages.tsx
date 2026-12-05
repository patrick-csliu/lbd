// Messages (plan 29, item 10h): three kinds, each one component, the same on every page:
// - Problem (red): something didn't happen ("This plot can't be shown");
// - Warning (yellow): it was done, but look at this;
// - Note (neutral): done, or information.
// `inline` draws one as a line under a field instead of a box over a part of the page.
//
// On a plot (Explore and Figure, plan 30 §3d.1) they show where they take none of the plot's room:
// - PlotProblem: a problem that leaves nothing to draw, in the plot area itself, where the picture
//   would be; it goes when its cause goes;
// - PlotMessages: warnings (and errors that leave the plot drawn) in one box floating at the top
//   right of the panel: closed by its ×, or by itself after a countdown that waits while the
//   pointer is on it or it has the focus; a message that asks you to do something doesn't count
//   down. A closed message doesn't come back: it is in the Output panel (each is written in LBD's
//   log when first shown), and the status bar's Output counts it.

import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { api } from "../api";
import type { Cause } from "../api";
import { ShowInOutput } from "../OutputPanel";
import { useFocusReturn } from "../overlay";
import { useToast } from "../toast";
import { CloseButton } from "./buttons";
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

/**
 * A warning: one text (`children`), or a list of notes (`items`, each said once). A list folds
 * under a heading (`title(n)`, e.g. "⚠ 2 notes from reading this file"): open at first.
 * Open, it is at most a few lines tall and scrolls inside.
 */
export function Warning({
  children,
  items,
  title,
  inline,
  className = "",
  label,
}: {
  children?: ReactNode;
  items?: string[];
  title?: (n: number) => string;
  inline?: boolean;
  className?: string;
  /** the list's name, for screen readers: "Notes about this plot" */
  label?: string;
}) {
  const notes = items ? items.filter((w, i) => items.indexOf(w) === i) : null;
  const [folded, setFolded] = useState(false);
  if (!notes) {
    return (
      <div className={`msg msg-warning${inline ? " inline" : ""} ${className}`} role="status">
        {children}
      </div>
    );
  }
  if (!notes.length) return null;
  const foldable = notes.length >= FOLDS_FROM || notes[0].length > 160;
  const heading = title ? title(notes.length) : `⚠ ${notes.length} note${notes.length === 1 ? "" : "s"}`;
  return (
    <div className={`msg msg-warning msg-list ${className}`} role="status">
      {foldable && (
        <button className="msg-head" aria-expanded={!folded} onClick={() => setFolded(!folded)}>
          <FoldMark open={!folded} />
          <span>{heading}</span>
          {folded && <span className="msg-first">{notes[0]}</span>}
        </button>
      )}
      {(!foldable || !folded) && (
        <ul className="msg-items" aria-label={label}>
          {notes.map((w) => (
            <li key={w}>{w}</li>
          ))}
        </ul>
      )}
    </div>
  );
}

// ---- on a plot (plan 30 §3d.1) -------------------------------------------------------------------

/** A problem that leaves nothing to draw: in the plot area itself (its parent is positioned), over
 * where the picture would be. */
export function PlotProblem({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <div className={`plot-problem ${className}`} role="alert">
      <div className="msg msg-problem">{children}</div>
    </div>
  );
}

/** One message on a plot: its words, its cause (from the server: `causes`), and whether it asks
 * you to do something (`action`: a button beside it; it then doesn't count down). */
export interface PlotMessage {
  text: string;
  cause?: Cause;
  /** "error": a problem that left the plot drawn (the last picture) */
  level?: "warning" | "error";
  action?: ReactNode;
  /** already in LBD's log (the server wrote it with the refused request) */
  logged?: boolean;
  /** a plugin's failure: its plugin and call, for **Show in Output** (plan 30 §3b) */
  plugin?: { id: string; call: number | null };
}

/** How long a box stays (ms): about 8 s, longer for a long text (1 s more per 25 characters past
 * 120), at most 30 s. */
export function countdownMs(texts: string[]): number {
  const length = texts.reduce((n, t) => n + t.length, 0);
  return Math.min(30_000, 8_000 + Math.max(0, length - 120) * 40);
}

// Kept for the page's life: a closed message stays closed (per place), and each message is
// written in the log once per place.
const closedAt = new Map<string, Set<string>>();
const loggedAt = new Set<string>();

function closedOf(scope: string): Set<string> {
  let s = closedAt.get(scope);
  if (!s) closedAt.set(scope, (s = new Set()));
  return s;
}

/**
 * A plot's warnings in one box floating at the top right of its panel (its parent is positioned).
 * `scope` names the place (a panel of a file): a message closed there doesn't come back there.
 * `where` says it in the log ("Explore · sweep.lbd"); `path` is the file, for Report it.
 */
export function PlotMessages({
  items,
  scope,
  where,
  path,
  className = "",
  label = "Notes about this plot",
}: {
  items: PlotMessage[];
  scope: string;
  where: string;
  path?: string | null;
  className?: string;
  label?: string;
}) {
  const [, setClosedNow] = useState(0);
  const [report, setReport] = useState(false); // a Report it dialog is open: no countdown meanwhile
  const closed = closedOf(scope);
  const seen = new Set<string>();
  const shown = items.filter((m) => {
    if (closed.has(m.text) || seen.has(m.text)) return false;
    seen.add(m.text);
    return true;
  });
  const key = shown.map((m) => m.text).join("\n");
  const asks = shown.some((m) => m.action);

  // each message in LBD's log when first shown here (the refused requests' are there already)
  useEffect(() => {
    for (const m of shown) {
      const id = `${scope}\n${m.text}`;
      if (m.logged || loggedAt.has(id)) continue;
      loggedAt.add(id);
      api.outputLine({ level: m.level === "error" ? "Error" : "Warning", cause: m.cause ?? "your action", where, text: m.text }).catch(() => {
        loggedAt.delete(id); // tried again when shown again
      });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, scope, where]);

  const close = () => {
    for (const m of shown) closed.add(m.text);
    setClosedNow((n) => n + 1);
  };

  // the countdown: runs while neither the pointer nor the focus is on the box; starts again when
  // other messages come
  const total = countdownMs(shown.map((m) => m.text));
  const [left, setLeft] = useState(total);
  const held = useRef({ hover: false, focus: false });
  const [paused, setPaused] = useState(false);
  useEffect(() => setLeft(total), [key, total]);
  useEffect(() => {
    if (!key || asks || report) return;
    const step = 100;
    const t = window.setInterval(() => {
      if (held.current.hover || held.current.focus) return;
      setLeft((ms) => ms - step);
    }, step);
    return () => window.clearInterval(t);
  }, [key, asks, report]);
  useEffect(() => {
    if (left <= 0 && key && !asks) close();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [left]);

  if (!shown.length) return null;
  const hold = (what: "hover" | "focus", on: boolean) => {
    held.current[what] = on;
    setPaused(held.current.hover || held.current.focus);
  };
  const errors = shown.some((m) => m.level === "error");
  return (
    <div
      className={`msg ${errors ? "msg-problem" : "msg-warning"} msg-list plot-messages ${className}`}
      role="status"
      data-countdown={asks ? "none" : paused || report ? "paused" : "running"}
      onPointerEnter={() => hold("hover", true)}
      onPointerLeave={() => hold("hover", false)}
      onFocus={() => hold("focus", true)}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) hold("focus", false);
      }}
    >
      <div className="plot-messages-head">
        <span>{plotNotesTitle(shown.length)}</span>
        <CloseButton what="these notes (they stay in Output)" onClick={close} />
      </div>
      <ul className="msg-items" aria-label={label}>
        {shown.map((m) => (
          <li key={m.text}>
            {m.text}
            {m.plugin && <> <ShowInOutput error={{ plugin: m.plugin }} /></>}
            {m.action && <span className="plot-message-action"> {m.action}</span>}
            {m.cause === "your file" && path && <ReportIt path={path} message={m.text} onOpen={setReport} />}
          </li>
        ))}
      </ul>
      {!asks && <div className="plot-messages-countdown" style={{ width: `${Math.max(0, (100 * left) / total)}%` }} aria-hidden />}
    </div>
  );
}

/** **Think the file is fine? Report it**, after a *your file* message (plan 30 §3d.2): opens the
 * report's text, shown before it is copied. */
export function ReportIt({ path, message, onOpen }: { path: string; message: string; onOpen?: (open: boolean) => void }) {
  const [open, setOpen] = useState(false);
  const show = (on: boolean) => {
    setOpen(on);
    onOpen?.(on);
  };
  return (
    <>
      {" "}
      <button className="link small report-it" onClick={() => show(true)}>
        Think the file is fine? Report it
      </button>
      {open && <ReportDialog path={path} message={message} onClose={() => show(false)} />}
    </>
  );
}

/** A text shown before it is copied (Report it, the Output panel's Report): nothing is sent. */
export function TextDialog({ title, intro, text, onClose }: { title: string; intro: string; text: string | null; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useFocusReturn(ref);
  const toast = useToast();
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  const copy = () => {
    if (text === null) return;
    navigator.clipboard?.writeText(text).then(
      () => toast("Copied: paste it into your bug report."),
      () => toast("Couldn't copy: the browser refused the clipboard. Select the text and copy it."),
    );
  };
  return (
    <dialog
      ref={ref}
      className="confirm-dialog text-dialog"
      onCancel={(e) => {
        e.stopPropagation(); // React passes Esc on to a dialog this one is in (Settings): only this one closes
        onClose();
      }}
      aria-labelledby="text-dialog-title"
    >
      <h3 id="text-dialog-title">{title}</h3>
      <p>{intro}</p>
      <textarea readOnly value={text ?? "…"} rows={14} aria-label={title} />
      <div className="dialog-buttons">
        <button onClick={copy} disabled={text === null}>
          Copy
        </button>
        <button onClick={onClose}>Close</button>
      </div>
    </dialog>
  );
}

/** Think the file is fine? Report it: the text of a bug report (the message, the file's structure
 * without its data, LBD's version), made by the viewer and shown before copying. */
export function ReportDialog({ path, message, onClose }: { path: string; message: string; onClose: () => void }) {
  const [text, setText] = useState<string | null>(null);
  useEffect(() => {
    api.outputReport(path, message).then(
      (r) => setText(r.text),
      (e) => setText(`The report couldn't be made: ${e instanceof Error ? e.message : String(e)}`),
    );
  }, [path, message]);
  return (
    <TextDialog
      title="Report it"
      intro="A text for a bug report about this message: the message, the file's structure (names, shapes, types, units; never its data) and LBD's version. Nothing is sent: copy it into your report."
      text={text}
      onClose={onClose}
    />
  );
}
