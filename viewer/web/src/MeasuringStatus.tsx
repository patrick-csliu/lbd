// A file being measured (name.lbd.writing, plan 9; server: live.py): one status line, the same in
// Explore, Figure and the Library. It says where it is measured (here, on another computer, no sign
// lately, stopped) and how far (time left, %, points, the slow outer axes: each a setting), and
// offers Recover once the measurement stopped. The numbers never jump: every part sits in a box as
// wide as the widest text it can take (sent by the server), with digits of one width.

import { createContext, useContext, useEffect, useRef, useState } from "react";
import { api, baseName, finishedName, LiveStatus, MeasurementSettings } from "./api";
import { clockTime } from "./libraryColumns";
import { ConfirmDialog, ConfirmRequest } from "./menu";
import { useToast } from "./toast";
import { Problem } from "./ui/messages";

export const DEFAULT_MEASUREMENTS: MeasurementSettings = {
  progress: true,
  time: true,
  percent: true,
  points: true,
  axes: true,
  notify: false,
};

/** The measurement settings (App provides them from /api/state). */
export const MeasurementsContext = createContext<MeasurementSettings>(DEFAULT_MEASUREMENTS);

const POLL_MS = 2000;

// ---- one answer per file (F-1222) ------------------------------------------------------------------
// Every place that shows a file being measured (the Explore header, the Library, the file's tab)
// reads the same answer of /api/live: one poll per file and value for the whole page, so two places
// never give two point counts, and a tab's dot follows the state the status line shows.

type LiveListener = (st: LiveStatus | null, error: string | null) => void;
interface LivePoll {
  listeners: Set<LiveListener>;
  last: LiveStatus | null;
  error: string | null;
  timer: number;
}
const livePolls = new Map<string, LivePoll>();
// the state of each file, whatever value is shown: for the tabs' dots
const fileStates = new Map<string, LiveStatus["state"]>();
const stateListeners = new Set<() => void>();

function livePoll(path: string, value: string | undefined, listener: LiveListener, background: () => boolean): () => void {
  const key = `${path}\n${value ?? ""}`;
  let poll = livePolls.get(key);
  if (!poll) {
    const p: LivePoll = { listeners: new Set(), last: null, error: null, timer: 0 };
    poll = p;
    livePolls.set(key, p);
    const ask = async () => {
      if (!document.hidden || background()) {
        try {
          p.last = await api.live(path, value);
          p.error = null;
          if (fileStates.get(path) !== p.last.state) {
            fileStates.set(path, p.last.state);
            for (const l of stateListeners) l();
          }
        } catch (e) {
          p.error = (e as Error).message;
        }
        if (!p.listeners.size) return;
        for (const l of [...p.listeners]) l(p.last, p.error);
      }
      if (p.listeners.size) p.timer = window.setTimeout(ask, POLL_MS);
    };
    void ask();
  } else if (poll.last || poll.error) listener(poll.last, poll.error);
  poll.listeners.add(listener);
  const mine = poll;
  return () => {
    mine.listeners.delete(listener);
    if (!mine.listeners.size) {
      window.clearTimeout(mine.timer);
      livePolls.delete(key);
    }
  };
}

/** The state of a file being measured, as the status lines showing it last read it (undefined:
 *  none has yet): measuring, elsewhere, silent, stopped. */
export function useLiveState(path: string): LiveStatus["state"] | undefined {
  const [state, setState] = useState(() => fileStates.get(path));
  useEffect(() => {
    const update = () => setState(fileStates.get(path));
    update();
    stateListeners.add(update);
    return () => void stateListeners.delete(update);
  }, [path]);
  return state;
}

const clock = (t: number | null) => (t === null ? "" : clockTime(t));

/** A system notification, when the setting is on and the page is in the background. */
export function notifyInBackground(settings: MeasurementSettings, title: string, body: string): void {
  if (!settings.notify || !document.hidden || typeof Notification === "undefined") return;
  if (Notification.permission !== "granted") return;
  try {
    new Notification(title, { body });
  } catch {
    // a browser that refuses notifications from a page: the message in the page stays
  }
}

/** What the state is, in words. */
function headline(st: LiveStatus): string {
  switch (st.state) {
    case "measuring":
      return "Measuring";
    case "elsewhere":
      return st.computer ? `Measuring on ${st.computer}` : `Not being written on this computer (last changed ${clock(st.since)})`;
    case "silent":
      return `No sign from ${st.computer ?? "the computer measuring it"} since ${clock(st.since)}: it probably stopped, or the sync is paused`;
    case "stopped":
      return "Stopped before finishing";
    default:
      return "";
  }
}

export function MeasuringStatus({
  path,
  value,
  onRecovered,
}: {
  path: string;
  /** the value shown (its progress); else the one with the most points */
  value?: string;
  onRecovered?: (path: string, copy: boolean) => void;
}) {
  const settings = useContext(MeasurementsContext);
  const toast = useToast();
  const [st, setSt] = useState<LiveStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirm, setConfirm] = useState<ConfirmRequest | null>(null);
  const last = useRef<LiveStatus["state"] | null>(null);
  const settingsRef = useRef(settings);
  settingsRef.current = settings;

  useEffect(
    () =>
      livePoll(
        path,
        value,
        (now, failed) => {
          setError(failed);
          if (failed || !now) return;
          setSt(now);
          const was = last.current;
          last.current = now.state;
          // told once when a measurement that was going stops (or goes quiet)
          if ((was === "measuring" || was === "elsewhere") && (now.state === "stopped" || now.state === "silent")) {
            const text = `${finishedName(baseName(path))}: ${headline(now)}.`;
            toast(text, "warning");
            notifyInBackground(settingsRef.current, "LBD: a measurement stopped", text);
          }
        },
        () => settingsRef.current.notify,
      ),
    [path, value, toast],
  );

  if (error) return <Problem inline className="measuring-status">{error}</Problem>;
  if (!st || st.state === "gone") return null;
  const shown = settings.progress ? (st.progress ?? []).filter((p) => settings[p.kind]) : [];
  // stopped before its first point: nothing to recover, so no Recover… (LBD doesn't delete or
  // recycle a file being written: the user does it in its folder; plan 29, item 12a)
  const empty = st.state === "stopped" && !!st.nothing_measured;
  const canRecover = (st.state === "stopped" || st.state === "silent") && !empty;
  const elsewhere = st.state === "silent" || (st.state === "elsewhere" && st.computer !== null);
  const recover = () =>
    setConfirm({
      title: elsewhere ? "Recover a copy" : "Recover",
      text: elsewhere
        ? `This file is measured on ${st.computer ?? "another computer"} and synced here; this computer can't know whether ` +
          "that measurement still runs. Recover makes a copy here, " +
          `"${finishedName(baseName(path)).replace(/\.lbd$/i, "")} (recovered).lbd", with everything it holds now, and leaves the file ` +
          "being written as it is (changing it would travel back through the sync)."
        : "Its measurement ended without finishing the file. Recover makes it an .lbd file with everything it holds.",
      action: elsewhere ? "Make a copy" : "Recover",
      onConfirm: async () => {
        const r = await api.recoverFile(path);
        toast(r.copy ? `Copied as ${baseName(r.path)}; the file being measured is left as it is.` : `Recovered as ${baseName(r.path)}`);
        onRecovered?.(r.path, r.copy);
      },
    });
  return (
    <div className={`measuring-status ${st.state}`} role="status" aria-label="Measurement">
      <span className="measuring-dot" aria-hidden="true" />
      <strong>{empty ? "Stopped before its first point: nothing to recover" : headline(st)}</strong>
      {shown.map((p) => (
        <span key={p.kind} className="measuring-part">
          <span className="measuring-text">{p.text}</span>
          <span className="measuring-width" aria-hidden="true">
            {p.width}
          </span>
        </span>
      ))}
      {empty && (
        <button className="small" title="Opens its folder, with it selected: delete it there" onClick={() => api.reveal(path).catch((e) => toast((e as Error).message, "error"))}>
          Show in folder
        </button>
      )}
      {canRecover && (
        <button className="primary small" onClick={recover}>
          {elsewhere ? "Recover a copy…" : "Recover…"}
        </button>
      )}
      {st.note && <span className="muted small"> ({st.note})</span>}
      {confirm && <ConfirmDialog request={confirm} onClose={() => setConfirm(null)} />}
    </div>
  );
}
