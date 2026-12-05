// The Output panel (plan 30 §3b, §3d.3): LBD's log, shown like VS Code's Output panel. Its views
// come from the server (/api/output: Your files and actions, LBD, All; plugins add theirs); the
// lines are filtered by text (`!text` leaves out), level and cause. Opened from **≣ Output** at
// the left of the status bar (which counts new warnings and errors) or ☰ → Help → Output; it lies
// over the page's lower part (the Inspector at the bottom included) and doesn't move the page.
//
// Plugins (plan 30c, 1d): each plugin with a log has a view of its own (its plugin.log, from the
// server like the others); a plugin's line names who wrote it (the plugin, or LBD about it) and
// its call, whose click shows only that call's lines, as **Show in Output** after a plugin's
// failure does (`showInOutput`). Write Debug (in Levels ▾ of a plugin's view) writes its Debug and
// Trace lines too.

import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";

import { api, ViewerUnreachable } from "./api";
import type { ApiError, Cause, LogLevel, LogLine, OutputAnswer, OutputView } from "./api";
import { Popover } from "./menu";
import { useResizable } from "./resizable";
import { useToast } from "./toast";
import { CloseButton } from "./ui/buttons";
import { FilterBox } from "./ui/FilterBox";
import { TextDialog } from "./ui/messages";
import "./output.css";

export const LEVELS: LogLevel[] = ["Trace", "Debug", "Info", "Warning", "Error"];
const CAUSE_NAMES: [Cause | "LBD", string][] = [
  ["your action", "Your action"],
  ["your file", "Your file"],
  ["the computer", "The computer"],
  ["a bug in LBD", "A bug in LBD"],
  ["a plugin", "A plugin"],
  ["LBD", "LBD itself"],
];

// ---- the store: the log's lines (all views), read by a long poll, shared by the bar and ☰ ----

/** Lines kept in the page (the newest). */
const KEEP = 5000;

interface Snapshot {
  open: boolean;
  lines: LogLine[];
  /** lines up to this id were seen (shown while the panel was open, or there when the page came) */
  seenUpTo: string | null;
  views: OutputAnswer["views"];
  version: string;
  file: string;
  /** why the log can't be read now, in words */
  problem: string | null;
  /** Show in Output: the panel shows this plugin's view, only this call's lines (`n` tells one
   *  request from the next) */
  show: { plugin: string; call: number | null; n: number } | null;
}

let snap: Snapshot = { open: false, lines: [], seenUpTo: null, views: [], version: "", file: "", problem: null, show: null };
const listeners = new Set<() => void>();
const set = (change: Partial<Snapshot>) => {
  snap = { ...snap, ...change };
  listeners.forEach((f) => f());
};
const subscribe = (f: () => void) => {
  listeners.add(f);
  start();
  return () => listeners.delete(f);
};

/** Ids order the lines: their time, then their place among the lines of that millisecond. */
export function idKey(id: string): [string, number] {
  const [t, k] = id.split("#");
  return [t, Number(k) || 0];
}
export function newer(a: string, b: string | null): boolean {
  if (b === null) return true;
  const [ta, ka] = idKey(a);
  const [tb, kb] = idKey(b);
  return ta > tb || (ta === tb && ka > kb);
}

let started = false;
async function start() {
  if (started) return;
  started = true;
  let last: string | null = null;
  let first = true;
  for (;;) {
    try {
      const r: OutputAnswer = await api.output("all", last, first ? 0 : 25);
      const lines = first ? r.lines : [...snap.lines, ...r.lines];
      if (r.lines.length) last = r.lines[r.lines.length - 1].id;
      const kept = lines.slice(-KEEP);
      set({
        lines: kept,
        views: r.views,
        version: r.version,
        file: r.file,
        problem: null,
        // what was there when the page came isn't new; while the panel is open, nothing is
        seenUpTo: first || snap.open ? (last ?? snap.seenUpTo) : snap.seenUpTo,
      });
      first = false;
    } catch (e) {
      set({ problem: e instanceof ViewerUnreachable ? "The viewer isn't reached; the log comes back with it." : `The log can't be read: ${e instanceof Error ? e.message : String(e)}` });
      await new Promise((r) => window.setTimeout(r, 5000));
    }
  }
}

/** **Show in Output** after a plugin's failure: the panel opens on the plugin's view, showing
 * only the lines of that call (all of the plugin's with `call` null). */
export function showInOutput(plugin: string, call: number | null) {
  const lastId = snap.lines.length ? snap.lines[snap.lines.length - 1].id : snap.seenUpTo;
  set({ open: true, seenUpTo: lastId, show: { plugin, call, n: (snap.show?.n ?? 0) + 1 } });
}

/** The link **Show in Output** under a plugin's failure (an ApiError that names a plugin). */
export function ShowInOutput({ error }: { error: unknown }) {
  const plugin = (error as ApiError | null)?.plugin;
  if (!plugin) return null;
  return (
    <button className="link small" onClick={() => showInOutput(plugin.id, plugin.call)} title="The plugin's log, only the lines of this call">
      Show in Output
    </button>
  );
}

export function setOutputOpen(value: boolean) {
  const lastId = snap.lines.length ? snap.lines[snap.lines.length - 1].id : snap.seenUpTo;
  set({ open: value, ...(value ? { seenUpTo: lastId } : {}) });
}

function useOutput() {
  return useSyncExternalStore(subscribe, () => snap);
}

// ---- the status bar's item ----

/** **≣ Output** at the left of the status bar: new warnings and errors since last looked at; red
 * when an error is new. */
export function OutputButton() {
  const s = useOutput();
  const fresh = s.lines.filter((l) => newer(l.id, s.seenUpTo));
  const errors = fresh.filter((l) => l.level === "Error").length;
  const warnings = fresh.filter((l) => l.level === "Warning").length;
  const counts = [errors ? `${errors} new error${errors === 1 ? "" : "s"}` : "", warnings ? `${warnings} new warning${warnings === 1 ? "" : "s"}` : ""].filter(Boolean).join(", ");
  return (
    <button
      className={"link small output-button" + (errors ? " has-errors" : "")}
      aria-pressed={s.open}
      onClick={() => setOutputOpen(!s.open)}
      title={`Output: LBD's log${counts ? ` (${counts})` : ""}`}
      aria-label={`Output${counts ? `: ${counts}` : ""}`}
    >
      <span aria-hidden>≣</span> Output
      {errors > 0 && <span className="output-count error">⊗ {errors}</span>}
      {warnings > 0 && <span className="output-count warning">⚠ {warnings}</span>}
    </button>
  );
}

// ---- the panel ----

/** The filter box's words: "text" keeps lines with it, "!text" leaves them out; several, comma-separated. */
export function matches(text: string, filter: string): boolean {
  const parts = filter.split(",").map((p) => p.trim()).filter(Boolean);
  const want = parts.filter((p) => !p.startsWith("!")).map((p) => p.toLowerCase());
  const not = parts.filter((p) => p.startsWith("!") && p.length > 1).map((p) => p.slice(1).toLowerCase());
  const t = text.toLowerCase();
  return (!want.length || want.some((w) => t.includes(w))) && !not.some((w) => t.includes(w));
}

/** Where a line comes from, as in its file: its cause, or a plugin's id, version, who wrote it and its call. */
const channel = (l: LogLine) => (l.plugin ? `[${l.plugin} ${l.plugin_version ?? ""}] [${l.who ?? "plugin"}]` : `[${l.cause}]`);
const callTag = (l: LogLine) => (l.plugin && l.call != null ? ` [call ${l.call}]` : "");
export const asText = (l: LogLine) =>
  `${l.time} ${l.level.toUpperCase()} [LBD ${l.version}] ${channel(l)}${callTag(l)} ${l.text}${l.detail ? "\n" + l.detail.replace(/^/gm, "    ") : ""}`;

/** Over the lower part of the page, above the status bar; doesn't move the page. */
export function OutputPanel() {
  const s = useOutput();
  const toast = useToast();
  const [view, setView] = useState("files");
  const [shown, setShown] = useState<Set<LogLevel>>(() => new Set<LogLevel>(["Info", "Warning", "Error"]));
  const [levelMenu, setLevelMenu] = useState(false);
  const levelButton = useRef<HTMLButtonElement>(null);
  const [cause, setCause] = useState<string>("");
  const [filter, setFilter] = useState("");
  const [follow, setFollow] = useState(true);
  const [clearedAt, setClearedAt] = useState<string | null>(null);
  const [open, setOpenDetails] = useState<Set<string>>(new Set());
  const [max, setMax] = useState(false);
  const [report, setReport] = useState<string | null>(null);
  /** a plugin's view showing only one call's lines (a click on its call, or Show in Output) */
  const [onlyCall, setOnlyCall] = useState<number | null>(null);
  const [debugProblem, setDebugProblem] = useState<string | null>(null);
  const body = useRef<HTMLDivElement>(null);
  const page = useRef<HTMLElement | null>(document.body);
  const height = useResizable({ key: "lbd.outputHeight", initial: 260, min: 120, maxShare: 0.85, side: "bottom", container: page });

  const views: OutputView[] = s.views.length ? s.views : [{ id: "all", name: "All", causes: null }];
  const current = views.find((v) => v.id === view);
  const causesOfView = current?.causes ?? null;
  const pluginOfView = current?.plugin ?? null;
  const visible = useMemo(
    () =>
      s.lines.filter(
        (l) =>
          (clearedAt === null || newer(l.id, clearedAt)) &&
          (pluginOfView === null ? !l.plugin || causesOfView === null : l.plugin === pluginOfView) &&
          (onlyCall === null || l.call === onlyCall) &&
          (causesOfView === null || causesOfView.includes(l.cause)) &&
          (!cause || l.cause === cause) &&
          shown.has(l.level) &&
          matches(`${l.text} ${l.detail}`, filter),
      ),
    [s.lines, clearedAt, pluginOfView, onlyCall, causesOfView, cause, shown, filter],
  );

  // Show in Output: the plugin's view, only that call, nothing else hiding its lines
  const show = s.show;
  useEffect(() => {
    if (!show) return;
    setView(show.plugin);
    setOnlyCall(show.call);
    setClearedAt(null);
    setCause("");
    setFilter("");
    setFollow(true);
  }, [show]);

  useEffect(() => {
    if (follow && body.current) body.current.scrollTop = body.current.scrollHeight;
  }, [visible, follow, s.open]);

  if (!s.open) return null;

  const hidden = LEVELS.filter((l) => !shown.has(l));
  const toggleLevel = (l: LogLevel) => {
    const next = new Set(shown);
    if (next.has(l)) next.delete(l);
    else next.add(l);
    setShown(next);
  };
  const copy = () => {
    navigator.clipboard?.writeText(visible.map(asText).join("\n")).then(
      () => toast(`Copied ${visible.length} line${visible.length === 1 ? "" : "s"}.`),
      () => toast("Couldn't copy: the browser refused the clipboard."),
    );
  };
  const openFolder = () =>
    api.outputFolder(pluginOfView ?? undefined).catch((e) => toast(`The log's folder couldn't be opened: ${e instanceof Error ? e.message : String(e)}.${pluginOfView ? "" : ` It is ${s.file}.`}`));
  const pluginVersion = pluginOfView ? [...s.lines].reverse().find((l) => l.plugin === pluginOfView)?.plugin_version : undefined;
  const reportText = () =>
    [
      pluginOfView ? `Lines of the log of the plugin ${current?.name} (${pluginOfView}), shown in LBD's Output panel:` : "Lines of LBD's log (shown in the Output panel):",
      "",
      ...visible.slice(-200).map(asText),
      "",
      ...(pluginOfView ? [`Plugin ${pluginOfView} ${pluginVersion ?? ""}`.trimEnd()] : []),
      `LBD Viewer ${s.version}`,
      `Browser: ${navigator.userAgent}`,
    ].join("\n");
  const writeDebug = (on: boolean) => {
    if (!pluginOfView) return;
    setDebugProblem(null);
    api.outputDebug(pluginOfView, on).catch((e) => setDebugProblem(`Write Debug wasn't changed: ${e instanceof Error ? e.message : String(e)}`));
  };
  const hiddenBefore = clearedAt === null ? 0 : s.lines.filter((l) => !newer(l.id, clearedAt)).length;

  return (
    <section className={"output-panel" + (max ? " max" : "")} style={max ? undefined : { height: height.width }} aria-label="Output">
      {!max && <div className="output-resize" {...height.handle} aria-label="Height of the Output panel" title="Drag to change the height" />}
      <div className="output-bar">
        <strong className="output-title">Output</strong>
        <select
          value={view}
          onChange={(e) => {
            setView(e.target.value);
            setOnlyCall(null);
          }}
          aria-label="View"
        >
          {views.map((v) => (
            <option key={v.id} value={v.id}>
              {v.name}
            </option>
          ))}
        </select>
        <FilterBox value={filter} onChange={setFilter} placeholder="Find in the lines (!text leaves out)…" label="Find in the lines" className="output-filter" />
        <div className="output-levels">
          <button ref={levelButton} aria-expanded={levelMenu} onClick={() => setLevelMenu(!levelMenu)} title="Which levels to show">
            Levels{hidden.length ? ` (${hidden.length} hidden)` : ""} ▾
          </button>
          {levelMenu && (
            // closes as LBD's other pop-ups do: Escape, a click elsewhere (plan 30h, finding 9)
            <Popover className="output-level-menu" label="Levels" opener={levelButton} onClose={() => setLevelMenu(false)}>
              {LEVELS.map((l) => (
                <label key={l} className={"level-" + l.toLowerCase()}>
                  <input type="checkbox" checked={shown.has(l)} onChange={() => toggleLevel(l)} /> {l}
                </label>
              ))}
              <div className="app-menu-sep" />
              <button className="link small" onClick={() => setShown(new Set(LEVELS))}>
                Show all
              </button>
              {current?.plugin && (
                <>
                  <div className="app-menu-sep" />
                  <label title={current.development ? "Always on in a viewer started with --plugin-dev" : `Write ${current.name}'s Debug and Trace lines into its log (from now on)`}>
                    <input type="checkbox" checked={!!(current.debug || current.development)} disabled={!!current.development} onChange={(e) => writeDebug(e.target.checked)} /> Write Debug
                  </label>
                </>
              )}
            </Popover>
          )}
        </div>
        <select value={cause} onChange={(e) => setCause(e.target.value)} aria-label="Cause">
          <option value="">Every cause</option>
          {CAUSE_NAMES.filter(([c]) => causesOfView === null || causesOfView.includes(c)).map(([c, name]) => (
            <option key={c} value={c}>
              {name}
            </option>
          ))}
        </select>
        <span className="spacer" />
        <button className="icon" title="Clear: hide the lines so far, to watch only new ones (the log keeps them; Show them again brings them back)" aria-label="Clear" onClick={() => setClearedAt(s.lines.length ? s.lines[s.lines.length - 1].id : null)}>
          ⌫
        </button>
        <button className={"icon" + (follow ? " on" : "")} aria-pressed={follow} aria-label="Follow new lines" title={follow ? "Following new lines (click to stop)" : "Follow new lines"} onClick={() => setFollow(!follow)}>
          ⤓
        </button>
        <button className="icon" title="Copy the shown lines" aria-label="Copy the shown lines" onClick={copy}>
          ⧉
        </button>
        <button className="icon" title={`Open the log's folder (${s.file})`} aria-label="Open the log's folder" onClick={openFolder}>
          📂
        </button>
        <button className="icon" title="Report: a text for LBD's authors with the shown lines and the versions (you see it before copying)" aria-label="Report" onClick={() => setReport(reportText())}>
          ✉
        </button>
        <button className="icon" title={max ? "Restore" : "Maximize"} aria-label={max ? "Restore" : "Maximize"} onClick={() => setMax(!max)}>
          {max ? "🗗" : "🗖"}
        </button>
        <CloseButton what="the Output panel" onClick={() => setOutputOpen(false)} />
      </div>
      {s.problem && <div className="output-call">{s.problem}</div>}
      {debugProblem && <div className="output-call">{debugProblem}</div>}
      {onlyCall !== null && pluginOfView && (
        <div className="output-call">
          Only the lines of call {onlyCall} of {current?.name ?? pluginOfView}.{" "}
          <button className="link small" onClick={() => setOnlyCall(null)}>
            Show every call
          </button>
        </div>
      )}
      {clearedAt !== null && (
        <div className="output-call">
          {hiddenBefore} line{hiddenBefore === 1 ? " is" : "s are"} hidden; the log keeps them.{" "}
          <button className="link small" onClick={() => setClearedAt(null)}>
            Show them again
          </button>
        </div>
      )}
      <div
        className="output-body"
        ref={body}
        onScroll={(e) => {
          const el = e.currentTarget;
          const atEnd = el.scrollHeight - el.scrollTop - el.clientHeight < 8;
          if (atEnd !== follow) setFollow(atEnd);
        }}
      >
        {visible.length === 0 ? (
          <p className="muted small output-empty">{clearedAt !== null ? "No new lines yet." : `No lines${hidden.length || filter || cause || causesOfView ? " match the filters" : ""}.`}</p>
        ) : (
          visible.map((l) => (
            <div key={l.id} className={"output-line level-" + l.level.toLowerCase()} data-cause={l.cause}>
              <span className="output-time">{l.time}</span>
              <span className="output-level">{l.level.toUpperCase()}</span>
              <span className="output-channel">{channel(l)}</span>
              {l.plugin && l.call != null && (
                <button className="link small output-call-id" title="Show only this call's lines" onClick={() => {
                  setView(l.plugin!);
                  setOnlyCall(l.call!);
                }}>
                  [call {l.call}]
                </button>
              )}
              <span className="output-text">{l.text}</span>
              {l.detail && (
                <button
                  className="link small"
                  onClick={() => {
                    const next = new Set(open);
                    if (next.has(l.id)) next.delete(l.id);
                    else next.add(l.id);
                    setOpenDetails(next);
                  }}
                >
                  {open.has(l.id) ? "hide details" : "details"}
                </button>
              )}
              {l.detail && open.has(l.id) && <pre className="output-detail">{l.detail}</pre>}
            </div>
          ))
        )}
      </div>
      {report !== null && (
        <TextDialog
          title="Report"
          intro="A text for LBD's authors: the shown lines (at most the last 200) and the versions. Nothing is sent: copy it into your report. File paths are in it; take out what you don't want to share."
          text={report}
          onClose={() => setReport(null)}
        />
      )}
    </section>
  );
}
