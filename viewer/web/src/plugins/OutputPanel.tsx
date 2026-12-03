// The Output panel (plan 30 §3b, layout experiment): logs shown like VS Code's Output panel. One
// channel for LBD and one per plugin; filter by level and text; opened from the log icon at the left
// of the status bar (or ☰ → Help → Output). The lines here are stand-ins: on this branch nothing
// is read from a real log yet.

import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";

import { useToast } from "../toast";
import { DEMO, useDemoPlugin } from "./demoPlugin";

export const LEVELS = ["Trace", "Debug", "Info", "Warning", "Error"] as const;
export type Level = (typeof LEVELS)[number];

export interface LogLine {
  n: number;
  time: string;
  level: Level;
  channel: string; // "LBD" or a plugin's id
  version: string;
  call?: number;
  text: string;
  detail?: string; // a traceback, folded under the line
}

// ---- a small store: the panel's open state and the lines, shared by the status bar and ☰ ----

let open = false;
let lines: LogLine[] = [];
let seenUpTo = 0; // lines up to this number were shown while the panel was open
const listeners = new Set<() => void>();
const emit = () => listeners.forEach((f) => f());
const subscribe = (f: () => void) => {
  listeners.add(f);
  return () => listeners.delete(f);
};
let snapshot = { open, lines, seenUpTo };
const refresh = () => {
  snapshot = { open, lines, seenUpTo };
  emit();
};

export function setOutputOpen(value: boolean) {
  open = value;
  if (open) seenUpTo = lines.length ? lines[lines.length - 1].n : 0;
  refresh();
}

function useOutput() {
  return useSyncExternalStore(subscribe, () => snapshot);
}

const pad = (v: number, w = 2) => String(v).padStart(w, "0");
function stamp(d: Date) {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}.${pad(d.getMilliseconds(), 3)}`;
}

let counter = 0;
function add(level: Level, channel: string, text: string, extra: { call?: number; detail?: string; at?: Date } = {}) {
  const version = channel === "LBD" ? "LBD 3.1.0-dev" : `${channel} ${DEMO.version}`;
  lines = [...lines, { n: ++counter, time: stamp(extra.at ?? new Date()), level, channel, version, call: extra.call, text, detail: extra.detail }].slice(-2000);
  if (open) seenUpTo = counter;
  refresh();
}

// stand-in history, so the panel has something to show
(function seed() {
  const t0 = Date.now() - 5 * 60_000;
  const at = (s: number) => new Date(t0 + s * 1000);
  add("Info", "LBD", "LBD Viewer started (port 8773)", { at: at(0) });
  add("Info", "LBD", "settings read from the config folder", { at: at(0.2) });
  add("Debug", "LBD", "Library: 214 files indexed in 0.84 s", { at: at(1.1) });
  add("Info", DEMO.id, "added from a folder (development); turned on", { at: at(2) });
  add("Info", DEMO.id, "Analysis 'Lorentz fit' on sweep_flux.lbd, 1 row", { at: at(40), call: 1 });
  add("Trace", DEMO.id, "worker received 4 096 points (complex128)", { at: at(40.01), call: 1 });
  add("Info", DEMO.id, "worked in 0.31 s", { at: at(40.3), call: 1 });
  add("Info", DEMO.id, "Analysis 'Lorentz fit' on power_sweep.lbd, 41 rows", { at: at(95), call: 2 });
  add("Warning", DEMO.id, "row 17 didn't converge after 200 steps; its results are left empty", { at: at(96.2), call: 2 });
  add("Error", DEMO.id, "the plugin failed on row 33: ValueError: array must not contain infs or NaNs", {
    at: at(96.5),
    call: 2,
    detail:
      'Traceback (most recent call last):\n  File "lbd_demo/analysis.py", line 48, in fit_row\n    popt, _ = curve_fit(lorentz, x, y, p0=guess)\n  File "scipy/optimize/_minpack_py.py", line 1000, in curve_fit\n    ydata = np.asarray_chkfinite(ydata, float)\nValueError: array must not contain infs or NaNs',
  });
  add("Info", DEMO.id, "39 of 41 rows worked in 2.4 s", { at: at(97), call: 2 });
  add("Warning", "LBD", "refused GET /api/file: 404 the file is no longer in its folder", { at: at(180) });
  add("Info", DEMO.id, "printed: using 4 worker threads", { at: at(240), call: 3 });
  seenUpTo = counter - 3; // the last few count as new
  snapshot = { open, lines, seenUpTo };
})();

// ---- the status bar's icon ----

/** The log icon at the left of the status bar: new warnings and errors since last looked at. */
export function OutputButton() {
  const s = useOutput();
  const fresh = s.lines.filter((l) => l.n > s.seenUpTo);
  const errors = fresh.filter((l) => l.level === "Error").length;
  const warnings = fresh.filter((l) => l.level === "Warning").length;
  return (
    <button
      className={"link small output-button" + (errors ? " has-errors" : "")}
      aria-pressed={s.open}
      onClick={() => setOutputOpen(!s.open)}
      title={`Output: the logs of LBD and its plugins${errors || warnings ? ` (new: ${errors} errors, ${warnings} warnings)` : ""}`}
    >
      <span aria-hidden>≣</span> Output
      {errors > 0 && <span className="output-count error">⊗ {errors}</span>}
      {warnings > 0 && <span className="output-count warning">⚠ {warnings}</span>}
    </button>
  );
}

// ---- the panel ----

const HEIGHT_KEY = "lbd.outputHeight";
function readHeight() {
  try {
    const v = Number(localStorage.getItem(HEIGHT_KEY));
    return v >= 120 ? v : 260;
  } catch {
    return 260;
  }
}

/** Shown over the lower part of the page, above the status bar; doesn't reflow the page. */
export function OutputPanel() {
  const s = useOutput();
  const demo = useDemoPlugin();
  const toast = useToast();
  const [channel, setChannel] = useState<string>("All");
  const [shown, setShown] = useState<Set<Level>>(() => new Set<Level>(["Info", "Warning", "Error"]));
  const [levelMenu, setLevelMenu] = useState(false);
  const [filter, setFilter] = useState("");
  const [follow, setFollow] = useState(true);
  const [clearedAt, setClearedAt] = useState(0);
  const [call, setCall] = useState<{ channel: string; call: number } | null>(null);
  const [folded, setFolded] = useState<Set<number>>(new Set());
  const [height, setHeight] = useState(readHeight);
  const [max, setMax] = useState(false);
  const body = useRef<HTMLDivElement>(null);

  // a stand-in for live lines: while the demo plugin is on, it prints now and then
  useEffect(() => {
    if (!demo) return;
    const t = window.setInterval(() => add(Math.random() < 0.15 ? "Warning" : "Debug", DEMO.id, `status: ${Math.floor(Math.random() * 3)} fits running`), 7000);
    return () => window.clearInterval(t);
  }, [demo]);

  const channels = ["All", "LBD", ...(demo || s.lines.some((l) => l.channel === DEMO.id) ? [DEMO.id] : [])];
  const visible = useMemo(() => {
    const parts = filter.split(",").map((p) => p.trim()).filter(Boolean);
    const want = parts.filter((p) => !p.startsWith("!")).map((p) => p.toLowerCase());
    const not = parts.filter((p) => p.startsWith("!") && p.length > 1).map((p) => p.slice(1).toLowerCase());
    return s.lines.filter((l) => {
      if (l.n <= clearedAt) return false;
      if (channel !== "All" && l.channel !== channel) return false;
      if (call && (l.channel !== call.channel || l.call !== call.call)) return false;
      if (!shown.has(l.level)) return false;
      const text = `${l.text} ${l.detail ?? ""}`.toLowerCase();
      if (want.length && !want.some((w) => text.includes(w))) return false;
      if (not.some((w) => text.includes(w))) return false;
      return true;
    });
  }, [s.lines, channel, call, shown, filter, clearedAt]);

  useEffect(() => {
    if (follow && body.current) body.current.scrollTop = body.current.scrollHeight;
  }, [visible, follow, s.open]);

  if (!s.open) return null;

  const hidden = LEVELS.filter((l) => !shown.has(l));
  const toggleLevel = (l: Level) => {
    const next = new Set(shown);
    if (next.has(l)) next.delete(l);
    else next.add(l);
    setShown(next);
  };
  const asText = (l: LogLine) =>
    `${l.time} ${l.level.toUpperCase()} [${l.version}]${l.call ? ` [call ${l.call}]` : ""} ${l.text}${l.detail ? "\n" + l.detail.replace(/^/gm, "    ") : ""}`;
  const copy = () => {
    navigator.clipboard?.writeText(visible.map(asText).join("\n")).then(
      () => toast(`Copied ${visible.length} lines.`),
      () => toast("Couldn't copy: the browser refused the clipboard."),
    );
  };
  const startDrag = (e: React.PointerEvent) => {
    e.preventDefault();
    const y0 = e.clientY;
    const h0 = height;
    const move = (ev: PointerEvent) => setHeight(Math.max(120, Math.min(window.innerHeight - 120, h0 + (y0 - ev.clientY))));
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      setHeight((h) => {
        try {
          localStorage.setItem(HEIGHT_KEY, String(h));
        } catch {
          /* only a convenience */
        }
        return h;
      });
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  return (
    <section className={"output-panel" + (max ? " max" : "")} style={max ? undefined : { height }} aria-label="Output">
      {!max && <div className="output-resize" onPointerDown={startDrag} title="Drag to change the height" />}
      <div className="output-bar">
        <strong className="output-title">Output</strong>
        <input className="output-filter" placeholder="Filter (e.g. text, !exclude)" value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Filter the lines" />
        <div className="output-levels">
          <button aria-expanded={levelMenu} onClick={() => setLevelMenu(!levelMenu)} title="Which levels to show">
            Levels{hidden.length ? ` (${hidden.length} hidden)` : ""} ▾
          </button>
          {levelMenu && (
            <div className="output-level-menu" role="menu" onMouseLeave={() => setLevelMenu(false)}>
              {LEVELS.map((l) => (
                <label key={l} className={"level-" + l.toLowerCase()}>
                  <input type="checkbox" checked={shown.has(l)} onChange={() => toggleLevel(l)} /> {l}
                </label>
              ))}
              <div className="app-menu-sep" />
              <button className="link small" onClick={() => setShown(new Set(LEVELS))}>Show all</button>
              <button className="link small" onClick={() => toast("Write: Debug: this channel would also write Debug and Trace lines from now on (kept in settings). (Layout experiment.)")}>
                Write Debug lines…
              </button>
            </div>
          )}
        </div>
        <select value={channel} onChange={(e) => { setChannel(e.target.value); setCall(null); }} aria-label="Channel">
          {channels.map((c) => (
            <option key={c} value={c}>
              {c === "All" ? "All channels" : c === "LBD" ? "LBD" : `${DEMO.name} (${c})`}
            </option>
          ))}
        </select>
        <span className="spacer" />
        <button className="icon" title="Hide the lines so far, to watch only new ones (nothing is deleted; Show them again brings them back)" onClick={() => setClearedAt(s.lines.length ? s.lines[s.lines.length - 1].n : 0)}>⌫</button>
        <button className={"icon" + (follow ? " on" : "")} aria-pressed={follow} title={follow ? "Following new lines (click to stop)" : "Follow new lines"} onClick={() => setFollow(!follow)}>⤓</button>
        <button className="icon" title="Copy the shown lines" onClick={copy}>⧉</button>
        <button className="icon" title="Open the log's folder" onClick={() => toast("Would open the folder of this channel's log file. (Layout experiment.)")}>📂</button>
        {channel !== "All" && channel !== "LBD" && (
          <button className="icon" title="Report a problem to the plugin's author (you see the text first)" onClick={() => toast(`Report: a text for ${DEMO.author} with the shown lines, the versions and the system, shown before copying. (Layout experiment.)`)}>✉</button>
        )}
        <button className="icon" title={max ? "Restore" : "Maximize"} onClick={() => setMax(!max)}>{max ? "🗗" : "🗖"}</button>
        <button className="icon" title="Close" onClick={() => setOutputOpen(false)}>✕</button>
      </div>
      {clearedAt > 0 && (
        <div className="output-call">
          Lines up to {s.lines.find((l) => l.n === clearedAt)?.time.slice(11, 19) ?? "now"} are hidden ({s.lines.filter((l) => l.n <= clearedAt).length}); the log keeps them.{" "}
          <button className="link small" onClick={() => setClearedAt(0)}>Show them again</button>
        </div>
      )}
      {call && (
        <div className="output-call">
          Only call {call.call} of {call.channel}. <button className="link small" onClick={() => setCall(null)}>Show all calls</button>
        </div>
      )}
      <div className="output-body" ref={body} onScroll={(e) => {
        const el = e.currentTarget;
        const atEnd = el.scrollHeight - el.scrollTop - el.clientHeight < 8;
        if (atEnd !== follow) setFollow(atEnd);
      }}>
        {visible.length === 0 ? (
          <p className="muted small output-empty">{clearedAt && !s.lines.some((l) => l.n > clearedAt) ? "No new lines yet." : `No lines${hidden.length || filter || call ? " match the filters" : ""}.`}</p>
        ) : (
          visible.map((l) => (
            <div key={l.n} className={"output-line level-" + l.level.toLowerCase()}>
              <span className="output-time">{l.time}</span>
              <span className="output-level">{l.level.toUpperCase()}</span>
              {channel === "All" && <span className="output-channel">[{l.channel}]</span>}
              {l.call !== undefined && (
                <button className="link output-callid" title="Show only this call's lines" onClick={() => setCall({ channel: l.channel, call: l.call! })}>
                  [call {l.call}]
                </button>
              )}
              <span className="output-text">{l.text}</span>
              {l.detail && (
                <button className="link small" onClick={() => {
                  const next = new Set(folded);
                  if (next.has(l.n)) next.delete(l.n);
                  else next.add(l.n);
                  setFolded(next);
                }}>
                  {folded.has(l.n) ? "hide details" : "details"}
                </button>
              )}
              {l.detail && folded.has(l.n) && <pre className="output-detail">{l.detail}</pre>}
            </div>
          ))
        )}
      </div>
    </section>
  );
}
