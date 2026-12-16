// An analysis in a tab of Explore's Inspector (plan 36 E; manifest `tab`, e.g. a fitting plugin's **Fit**).
// Top to bottom: which way (the plot's horizontal axis: a result along x and one along y are two, kept side by
// side) and what comes out of it, what to work on (one curve or every curve), its form (only what the choice made
// needs; the rest under More settings), one table that is both form and result (each number, its
// error and unit; a row opens to hold, start or limit it), one line that says whether to trust it, and,
// for every curve, each number over the swept axis. The curves are drawn on the plot from the numbers:
// where it would start before the first run, then the result. Every curve's numbers can be saved in the
// file; one curve's of a sweep are only shown.
//
// `PanelResults` (one per panel, drawing nothing itself) asks the server what its panel shows and has the
// plot draw it, so the results stay on the plots whichever tab of the Inspector is open.

import { shortMoment } from "../libraryColumns";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";

import { api, ApiError } from "../api";
import type { JsonObject, ResultsOf, TabColumn, TabOver, TabRow, TabShown } from "../api";
import type { SchemaNode } from "../jsonTools";
import { ShowInOutput } from "../OutputPanel";
import { SchemaForm } from "../SchemaForm";
import { ConfirmDialog } from "../menu";
import type { ConfirmRequest } from "../menu";
import { useToast } from "../toast";
import { FoldMark } from "../ui/Fold";
import { Icon } from "../icons";
import { apartDigits, lowToHigh, shownUnit, si, typedQuantity, withError } from "../units";
import type { AnalysisLink } from "./AnalysisPanel";
import { aboutOneCurve, changeResults, formFrom, formOf, formProblem, offeredKey, paramOfKind, parametersOf, rememberForm, resultsOf, sameSettings, scopeOf, setForm, useResults, withParams } from "./analysisStore";
import type { Constraint, Form, Offered } from "./analysisStore";
import { contributions, usePlugins } from "./plugins";
import { askProposals } from "./proposals";
import "./analysisTab.css";

/** What a panel shows, for its analyses. */
export interface PanelView {
  id: string;
  kind: string;
  /** cursor 1 is on it (it chooses the curve) */
  cursor: boolean;
  /** the curve cursor 1 is on, along the curves' own axis (not the sliders'); null without a cursor */
  picked: string | null;
  link: AnalysisLink;
  /** the values drawn */
  values: string[];
  /** each axis's place: the sliders', and cursor 1's. The server answers with the curve it took, always one
   *  the panel shows (`TabShown.at`). */
  at: Record<string, number>;
  /** the horizontal axis: the direction */
  x: string | null;
  /** its curves chosen and operations, as they are now */
  settings: JsonObject;
  /** changes when the plot does (its axes, form, session) */
  key: string;
}

/** A scatter plot has points and no horizontal axis for its curves to run along: it is chosen in the tab. */
const alongOf = (panel: PanelView, r: { along: string | null }) => (panel.kind === "scatter" && r.along ? { x: r.along } : {});

/** The analyses with a tab that are on and offered on this plot type, by tab. */
export function useAnalysisTabs(kind: string | undefined): { tab: string; offered: Offered[] }[] {
  const { on } = usePlugins();
  return useMemo(() => {
    const tabs = new Map<string, Offered[]>();
    for (const o of contributions(on, "analyses")) {
      if (!o.part.tab || !kind || !o.part.offered_on.includes(kind)) continue;
      tabs.set(o.part.tab, [...(tabs.get(o.part.tab) ?? []), o]);
    }
    return [...tabs].map(([tab, offered]) => ({ tab, offered }));
  }, [on, kind]);
}

const answerKey = (panel: string, o: Offered, value: string) => `${panel}|${offeredKey(o)}|${value}`;
const POLL_MS = 250;
const MANY_VALUES = 4;          // the values of one panel whose results are drawn

/** The analysis shown in a tab: the one chosen, else one with results, else the first. */
function chosenOf(path: string, tab: string, offered: Offered[]): Offered {
  const r = resultsOf(path);
  const has = (o: Offered) => Object.entries(r.shown).some(([k, s]) => k.includes(`|${offeredKey(o)}|`) && s.from);
  return offered.find((o) => offeredKey(o) === r.chosen[tab]) ?? offered.find(has) ?? offered[0];
}

// ---- a panel's results on its plot --------------------------------------------------------------------

/** Asks what this panel shows of the results and draws it. `starting`: the panel the tab is about, where
 *  the start is drawn until there is a result. */
export function PanelResults({ path, panel, starting }: { path: string; panel: PanelView; starting: boolean }) {
  const tabs = useAnalysisTabs(panel.kind);
  const r = useResults(path);
  const at = r.at && starting ? { ...panel.at, ...r.at } : panel.at;
  const ask = JSON.stringify([panel.key, panel.settings, at, alongOf(panel, r), r.version, tabs.map((t) => t.offered.map(offeredKey))]);
  useEffect(() => {
    if (!tabs.length) return;
    let live = true;
    const timer = window.setTimeout(async () => {
      for (const o of tabs.flatMap((t) => t.offered))
        for (const value of panel.values.slice(0, MANY_VALUES)) {
          try {
            const got = await panel.link.call((s) => api.analysisTab.shown(s, { plugin: o.plugin.id, name: o.part.name, value, at, ...alongOf(panel, r), settings: panel.settings }));
            if (!live) return;
            changeResults(path, (now) => ({ shown: { ...now.shown, [answerKey(panel.id, o, value)]: got } }));
          } catch {
            if (!live) return; // the plot closed or can't be drawn: it says so itself
          }
        }
    }, 40);
    return () => {
      live = false;
      window.clearTimeout(timer);
    };
  }, [ask]); // eslint-disable-line react-hooks/exhaustive-deps
  // what is drawn: the results of the analysis chosen in each tab, or where the next run starts
  const drawn = useMemo(() => {
    const out = { curves: [] as TabShown["curves"], lines: [] as TabShown["lines"], points: [] as TabShown["points"], start: false };
    if (!r.draw) return out;
    for (const { tab, offered } of tabs) {
      const o = chosenOf(path, tab, offered);
      for (const value of panel.values.slice(0, MANY_VALUES)) {
        const s = r.shown[answerKey(panel.id, o, value)];
        const stale = s?.from && !sameSettings(o, formOf(path, o), s.from.params) && r.start;
        if (starting && r.start && value === valueOf(path, panel) && (!s?.row || stale)) {
          out.curves.push(...r.start.curves);
          out.lines.push(...r.start.lines);
          out.start = true;
        } else if (s) {
          // all alike while the tab is about all of them; one curve's own is thicker
          const one = s.curves.length === 1 || scopeOf(r, o, s) === "one";
          out.curves.push(...s.curves.map((c) => ({ ...c, here: one && c.here !== false })));
          out.lines.push(...s.lines);
        }
        if (s) out.points.push(...s.points);
      }
    }
    return out;
  }, [r, tabs, panel.id, panel.values.join("|"), starting]);
  // without the data, while there are results to look at: a plot is never empty because of it
  const real = !drawn.start && (panel.kind === "heatmap" ? drawn.lines.length + drawn.points.length : drawn.curves.length) > 0;
  const offers = tabs.some((t) => t.offered.some((o) => o.part.hide_data));
  const alone = real && offers && !r.data;
  const without = real ? tabs.reduce((n, { tab, offered }) => n + panel.values.slice(0, MANY_VALUES).reduce((m, v) => m + (r.shown[answerKey(panel.id, chosenOf(path, tab, offered), v)]?.without ?? 0), 0), 0) : -1;
  useEffect(() => changeResults(path, (now) => ({ drawn: { ...now.drawn, [panel.id]: without } })), [path, panel.id, without]);
  useEffect(() => () => changeResults(path, (now) => ({ drawn: Object.fromEntries(Object.entries(now.drawn).filter(([k]) => k !== panel.id)) })), [path, panel.id]); // eslint-disable-line react-hooks/exhaustive-deps
  const show = panel.link.showResults;
  useEffect(() => show?.(drawn.curves.length || drawn.lines.length || drawn.points.length ? { ...drawn, alone } : null), [drawn, alone, panel.key]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => show?.(null), []); // eslint-disable-line react-hooks/exhaustive-deps
  return null;
}

/** Show or hide the results on the plots (in the bar above them), while there are any. Where there are some but
 *  none can be drawn, it stays, grey, with the reason. */
export function DrawResults({ path, kind, panels, children }: { path: string; kind: string | undefined; panels: string[]; /** what stays at the end of the bar, on the same line */ children: ReactNode }) {
  const tabs = useAnalysisTabs(kind);
  const r = useResults(path);
  const mine = Object.entries(r.shown).filter(([k]) => panels.some((id) => k.startsWith(`${id}|`))).map(([, s]) => s);
  if (!tabs.length || !(mine.some((s) => s.from) || r.start)) return <>{children}</>;
  const can = !!r.start || mine.some((s) => s.curves.length || s.lines.length || s.points.length);
  const why = mine.map((s) => s.from && (s.no_curve ?? s.apart ?? s.problem ?? (s.row?.failure ? "There is no result for this curve." : null))).find(Boolean);
  const word = tabs.map((t) => t.tab.toLowerCase()).join(", ");
  // the data can be taken away while results are drawn on some plot (not only where a run would start)
  const offers = tabs.some((t) => t.offered.some((o) => o.part.hide_data));
  const drawn = panels.map((id) => r.drawn[id] ?? -1).filter((n) => n >= 0);
  const without = drawn.reduce((n, k) => n + k, 0);
  const whyData = !r.draw ? `Show ${word} is off` : r.start ? `only where the ${word} would start is drawn: press it first` : (why ?? `no ${word} is drawn here`);
  // the dots on a map, in words
  const dots = r.draw ? mine.filter((s) => s.points.length) : [];
  const names = [...new Set(dots.flatMap((s) => (s.all?.columns ?? []).filter((c) => c.on === "x").map((c) => c.title)))];
  const [found, check] = [0, 1].map((state) => dots.some((s) => s.points.some((p) => p.state === state)));
  return (
    <>
    {names.length > 0 && (
      <span className="small muted results-dots" role="note">
        {found && <span><i className="dot" /> {names.join(", ")} of each row ({word})</span>}
        {check && <span><i className="dot hollow" /> {found ? "to check" : `${names.join(", ")} of each row (${word}), to check`}</span>}
      </span>
    )}
    {offers && !r.data && without > 0 && (
      <span className="small muted" role="status">
        {without} {without === 1 ? "curve has" : "curves have"} no {word}
      </span>
    )}
    <span className="bar-end">
    <label className={`check small draw-results${can ? "" : " cant"}`} title={can ? `Draw the ${word} over the data` : `Nothing to draw here: ${why ?? `the curves shown have no ${word}`}`}>
      <input type="checkbox" checked={r.draw} disabled={!can} onChange={(e) => changeResults(path, () => ({ draw: e.target.checked }))} /> Show {word}
    </label>
    {offers && (
      <label className={`check small draw-results${drawn.length ? "" : " cant"}`} title={drawn.length ? `The data under the ${word}. Off: only the ${word}, on the same axes` : `The data stays: ${whyData}`}>
        <input type="checkbox" checked={r.data || !drawn.length} disabled={!drawn.length} onChange={(e) => changeResults(path, () => ({ data: e.target.checked }))} /> Show data
      </label>
    )}
    {children}
    </span>
    </>
  );
}

/** The value the tab is about: the one chosen, while the panel shows it, else its first. */
function valueOf(path: string, panel: PanelView): string {
  const v = resultsOf(path).value;
  return v && panel.values.includes(v) ? v : (panel.values[0] ?? "");
}

// ---- the tab ------------------------------------------------------------------------------------------

export function AnalysisTab({ path, tab, offered, panel, labels, units, axesOf, onAlong, onAt, beside, onBeside, resultsOf: of, onSource, onValues }: {
  path: string;
  tab: string;
  offered: Offered[];
  panel: PanelView;
  /** words for the file's axes and values */
  labels: (name: string) => string;
  /** the unit of the horizontal axis, for the range */
  units: { x: string };
  /** a value's axes with more than one point: the directions it can be worked on */
  axesOf: (value: string) => { name: string; label: string; length: number }[];
  /** choose the direction: the plot's horizontal axis */
  onAlong: (axis: string) => void;
  /** go to a curve: the plot shows it */
  onAt: (at: Record<string, number>) => void;
  /** the result shown in a panel of its own beside the curves, or null */
  beside: string | null;
  /** show a result beside the curves (the same panel again), or take that panel away (null) */
  onBeside: (value: string | null, map: boolean) => void;
  /** the plot shows results of curves no panel shows: what they are of */
  resultsOf: ResultsOf | null;
  /** show the curves the results are of */
  onSource: (of: ResultsOf) => void;
  /** results were made or saved: the file's value list is read again */
  onValues: () => void;
}) {
  const r = useResults(path);
  const toast = useToast();
  const o = chosenOf(path, tab, offered);
  const value = valueOf(path, panel);
  const form = formOf(path, o);
  const answer = r.shown[answerKey(panel.id, o, value)];
  const at = { ...panel.at, ...(r.at ?? {}), ...(answer?.at ?? {}) };
  const noCurve = answer?.no_curve ?? null;
  const ofPanel = { plugin: o.plugin.id, name: o.part.name, value, at: r.at ? { ...panel.at, ...r.at } : panel.at, ...alongOf(panel, r), settings: panel.settings };
  const total = answer?.total ?? 1;
  const scope = scopeOf(r, o, answer);
  const every = scope === "all" && total > 1;      // the tab is about all the curves: no single one is named
  const sameAll = !!answer?.all && sameSettings(o, form, answer.all.params);
  const word = tab.toLowerCase();
  // (a scatter plot: its curves run along no axis of the plot)
  const scatter = panel.kind === "scatter";
  const along = scatter ? (answer?.along?.name ?? null) : panel.x;
  const unitX = scatter ? (answer?.along?.unit ?? "") : units.x;
  const valueAxes = axesOf(value);
  const directions = answer?.directions ?? valueAxes;
  const turn = (x: string) => {
    changeResults(path, () => ({ at: null, start: null, problem: null, ...(scatter ? { along: x } : {}) }));
    if (!scatter) onAlong(x);
  };
  const view = () => {
    if (scatter) return answer?.along?.ends ?? null;
    const x = panel.link.context().xlim;
    return x ? ([Math.min(...x), Math.max(...x)] as [number, number]) : null;
  };

  // a saved result opened again: the form is the one that made it
  const taken = useRef("");
  useEffect(() => {
    // … and that of the other direction, when the plot is turned to it
    const key = `${offeredKey(o)}|${value}|${answer?.along?.name}`;
    if (!answer || taken.current === key) return;
    const first = taken.current === "";
    taken.current = key;
    if (answer.from && !(first && r.forms[offeredKey(o)])) setForm(path, o, formFrom(o, answer.from.params));
  }, [answer, value]); // eslint-disable-line react-hooks/exhaustive-deps

  const same = !!answer?.from && sameSettings(o, form, answer.from.params);
  const row = answer?.row ?? null;
  // the same model with another setting: its numbers stay, greyed, until the next run; another model: where it starts
  const sameColumns = !!r.start && !!answer?.from && r.start.columns.map((c) => c.name).join() === answer.from.columns.map((c) => c.name).join();
  const showRow = row !== null && (same || sameColumns || !r.start);

  const sameAllColumns = !!r.start && !!answer?.all && r.start.columns.map((c) => c.name).join() === answer.all.columns.map((c) => c.name).join();
  const showAll = every && !!answer?.all && (sameAll || sameAllColumns || !r.start);

  // a curve chosen with the cursor: the tab is about that one
  const picked = useRef<[string, string | null]>([panel.id, panel.picked]);
  useEffect(() => {
    const [id, was] = picked.current;
    picked.current = [panel.id, panel.picked];
    if (id === panel.id && panel.picked !== null && panel.picked !== was) aboutOneCurve(path);
  }, [panel.id, panel.picked]); // eslint-disable-line react-hooks/exhaustive-deps

  // where it would start, asked when the curve or a setting changes and there is no result of them
  const wantStart = !!o.part.start && panel.values.length > 0 && answer !== undefined && !r.running && (every ? !sameAll : !row || !same) && answer.apart === null && !noCurve;
  const startKey = JSON.stringify([offeredKey(o), value, at, along, form, panel.key, panel.settings]);
  useEffect(() => {
    if (!wantStart) {
      if (r.start) changeResults(path, () => ({ start: null }));
      return;
    }
    let live = true;
    const timer = window.setTimeout(() => {
      panel.link
        .call((s) => api.analysisTab.start(s, { ...ofPanel, params: parametersOf(o, form, view()) }))
        .then(
          (got) => live && changeResults(path, () => ({ start: { key: startKey, ...got }, problem: null })),
          (e) => live && changeResults(path, () => ({ start: null, problem: { text: e instanceof Error ? e.message : String(e), error: e } })),
        );
    }, 200);
    return () => {
      live = false;
      window.clearTimeout(timer);
    };
  }, [wantStart, startKey]); // eslint-disable-line react-hooks/exhaustive-deps

  // the fields of the model chosen (a script's own settings), asked again when the window comes back: the script
  // may have been edited meanwhile
  const own = o.part.describe ? paramOfKind(o.part, "described") : undefined;
  const [fields, setFields] = useState<{ key: string; of: Record<string, JsonObject> }>({ key: "", of: {} });
  const others = Object.fromEntries(Object.entries(form.params).filter(([n]) => n !== own));
  const fieldsKey = JSON.stringify([offeredKey(o), others, o.part.parameters]);
  useEffect(() => {
    if (!own || !panel.values.length) return;
    let live = true;
    const ask = () =>
      panel.link.call((s) => api.analysisTab.describe(s, { ...ofPanel, params: parametersOf(o, { ...form, params: others }, null) })).then(
        (got) => live && setFields((had) => (had.key === fieldsKey && JSON.stringify(had.of) === JSON.stringify(got.fields) ? had : { key: fieldsKey, of: got.fields })),
        () => live && setFields({ key: fieldsKey, of: {} }),        // (why is said where it would start)
      );
    void ask();
    window.addEventListener("focus", ask);
    return () => {
      live = false;
      window.removeEventListener("focus", ask);
    };
  }, [own, fieldsKey, panel.id, panel.values.length > 0]); // eslint-disable-line react-hooks/exhaustive-deps
  const ownFields = own && fields.key === fieldsKey ? fields.of : {};

  const [formOpen, setFormOpen] = useState(true);
  const [confirm, setConfirm] = useState<ConfirmRequest | null>(null);
  const run = async () => {
    const params = parametersOf(o, form, view());
    changeResults(path, () => ({ problem: null }));
    rememberForm(o, form);
    try {
      let page = await panel.link.call((s) => api.analysisTab.run(s, { ...ofPanel, params, scope }));
      const id = page.run;
      changeResults(path, (now) => ({ running: { run: id, scope, done: 0, total: page.total }, forms: { ...now.forms, [offeredKey(o)]: form } }));
      while (page.state === "running" && resultsOf(path).running?.run === id) {
        await new Promise((ok) => window.setTimeout(ok, POLL_MS));
        page = await panel.link.call((s) => api.analysisPage(s, id, page.done));
        changeResults(path, () => ({ running: { run: id, scope, done: page.done, total: page.total } }));
      }
      const failed = page.error ?? page.made_note ?? null;
      changeResults(path, (now) => ({
        running: null,
        version: now.version + 1,
        problem: failed ? { text: failed, error: page.error ? { plugin: { id: o.plugin.id, call: page.error_call } } : null } : null,
      }));
      if (!failed) setFormOpen(false);                 // the result has the room; the form says what it was in a line
      if (scope === "all") onValues();
    } catch (e) {
      changeResults(path, () => ({ running: null, problem: { text: e instanceof Error ? e.message : String(e), error: e } }));
    }
  };
  const stop = () => {
    const id = r.running?.run;
    if (id !== undefined) panel.link.call((s) => api.analysisStop(s, id)).catch((e) => toast((e as Error).message, "error"));
  };
  const copy = async () => {
    try {
      const { text } = await panel.link.call((s) => api.analysisTab.copy(s, ofPanel));
      await navigator.clipboard.writeText(text);
      toast("Copied: paste it into a spreadsheet or your notes.");
    } catch (e) {
      toast(e instanceof ApiError ? e.message : "Couldn't use the clipboard here.", "error");
    }
  };
  /** Ask to save the results shown, or those of another direction. */
  const save = async (other?: TabShown["elsewhere"][number]) => {
    try {
      const { proposals } = await panel.link.call((s) => api.analysisTab.save(s, { ...ofPanel, ...(other ? { run: other.run, along: other.along, across: other.across } : { run: answer?.all?.run }) }));
      askProposals(toast, proposals, () => {
        changeResults(path, (now) => ({ version: now.version + 1 }));
        onValues();
      });
    } catch (e) {
      toast(e instanceof Error ? e.message : String(e), "error");
    }
  };

  const cantRun = (scope === "one" || total === 1 ? (noCurve ?? r.start?.problem ?? null) : (answer?.cant_every ?? null)) ?? formProblem(form);
  // what is saved or copied is the result shown: not an earlier one while another is made or asked for
  const busy = r.running ? `A ${word} is being made.` : null;
  const cantSave = busy ?? (answer?.all && !sameSettings(o, form, answer.all.params) ? `The settings changed since this ${word}: ${word} again first.` : answer?.all && answer.all.good + answer.all.look === 0 ? "There is no result to save." : null);
  const cantCopy = busy ?? (!row || row.state === 2 ? "There is no result to copy." : null);
  const showOne = (to: Record<string, number>) => {
    if (total > 1) aboutOneCurve(path);
    onAt(to);
  };
  const rangeDigits = form.range ? apartDigits(form.range[0], form.range[1], unitX, 4) : 4;
  const set = (f: Partial<Form>) => setForm(path, o, { ...form, ...f });
  const columns = every ? (showAll ? answer!.all!.columns : (r.start?.columns ?? answer?.from?.columns ?? [])) : showRow ? answer!.from!.columns : (r.start?.columns ?? []);
  const about = showRow ? answer!.from!.about : (r.start?.about ?? {});
  const formula = about.formula;
  const summary = [about.model ?? Object.values(about)[0], form.range ? `${si(form.range[0], unitX, rangeDigits)} to ${si(form.range[1], unitX, rangeDigits)}` : null].filter(Boolean).join(" · ");

  if (!panel.values.length)
    return of ? (
      <div className="analysis-tab">
        <p className="small">
          This plot shows a result of the {word} of {labels(of.value)} {of.across ? `over ${labels(of.along)} and ${labels(of.across)}` : `along ${labels(of.along)}`}.
        </p>
        <button onClick={() => onSource(of)}>Show its {of.across ? "map" : "curves"}</button>
      </div>
    ) : (
      <p className="muted small">Choose a value to plot first.</p>
    );
  return (
    <div className="analysis-tab-room">
    {confirm && <ConfirmDialog request={confirm} onClose={() => setConfirm(null)} />}
    <div className="analysis-tab">
      <div className="tab-part">
      {offered.length > 1 && (
        <Choice label="What" value={offeredKey(o)} options={offered.map((x) => [offeredKey(x), x.part.title, x.part.help ?? ""])} onChange={(k) => changeResults(path, (now) => ({ chosen: { ...now.chosen, [tab]: k }, start: null, problem: null }))} />
      )}
      {panel.values.length > 1 && (
        <label className="tab-field">
          <span>Value</span>
          <select value={value} onChange={(e) => changeResults(path, () => ({ value: e.target.value, start: null }))}>
            {panel.values.map((v) => (
              <option key={v} value={v}>
                {labels(v)}
              </option>
            ))}
          </select>
        </label>
      )}
      <Direction word={tab} axes={valueAxes} choices={directions} x={along} across={o.part.per_trace ? null : (answer ? axesOf(value).filter((a) => a.name !== panel.x && !answer.where.some((w) => w.name === a.name)) : [])} onAlong={turn} />
      {(answer?.elsewhere ?? []).length > 0 && (
        <p className="small muted tab-elsewhere">
          Also:{" "}
          {answer!.elsewhere.map((e, i) => (
            <span key={`${e.along}|${e.across}`}>
              {i > 0 && ", "}
              {e.across ? (
                `over ${e.label}`
              ) : (
                <button className="link small" onClick={() => turn(e.along)} title={scatter ? "Work along it" : "Turn the plot to it"}>
                  along {e.label}
                </button>
              )}
              {e.kept ? " (saved)" : " (not saved)"}
              {!e.kept && e.some && (
                <>
                  {" "}
                  <button className="link small" disabled={!!busy} aria-label={`Save the ${word} along ${e.label} in the file…`} title={busy ?? `Save it in the file (asked first). Until then it is only on this computer`} onClick={() => void save(e)}>
                    Save…
                  </button>
                </>
              )}
            </span>
          ))}
        </p>
      )}
      {total > 1 && (
        <Choice
          label="Work on"
          value={scope}
          options={[["one", "This curve", "The curve at cursor 1 (none: the first shown), at the sliders' positions"], ["all", `All ${total} curves`, "Every curve of this value, at every slider position"]]}
          onChange={(s) => changeResults(path, (now) => ({ scope: { ...now.scope, [offeredKey(o)]: s as "one" | "all" } }))}
        />
      )}
      <details className="tab-form" open={formOpen} onToggle={(e) => setFormOpen(e.currentTarget.open)}>
        <summary>
          <FoldMark open={formOpen} /> {formOpen ? "Settings" : summary || "Settings"}
        </summary>
        <SchemaForm
          schema={{ type: "object", properties: Object.fromEntries(Object.entries(o.part.parameters ?? {}).filter(([n]) => n !== paramOfKind(o.part, "range"))) } as SchemaNode}
          value={form.params}
          onChange={(params) => setForm(path, o, withParams(o, form, params))}
          label={o.part.title}
          afterFirst={
            <>
              {formula && <p className="tab-formula small">{formula}</p>}
              {own && Object.keys(ownFields).length > 0 && (
                <SchemaForm
                  schema={{ type: "object", properties: ownFields } as SchemaNode}
                  value={(form.params[own] as JsonObject | undefined) ?? {}}
                  onChange={(v) => setForm(path, o, { ...form, params: { ...form.params, [own]: v } })}
                  label={`${o.part.title}: its own settings`}
                />
              )}
            </>
          }
          inMore={paramOfKind(o.part, "range") && <Range range={form.range} unit={unitX} view={view} all={scatter} onChange={(range) => set({ range })} />}
        />
      </details>
      <div className="tab-run">
        {r.running ? (
          <>
            <button onClick={stop}>Stop</button>
            <progress max={r.running.total} value={r.running.done} aria-label="Progress" />
            <span className="muted small" role="status">
              {r.running.done} of {r.running.total}
            </span>
          </>
        ) : (
          <button className="primary" disabled={!!cantRun} title={cantRun ?? undefined} onClick={() => void run()}>
            {scope === "all" && total > 1 ? `${tab} all ${total} curves` : total > 1 ? `${tab} this curve` : tab}
          </button>
        )}
      </div>
      {r.problem && (
        <div className="field-error" role="alert">
          {r.problem.text} {r.problem.error ? <ShowInOutput error={r.problem.error} /> : null}
        </div>
      )}
      {!row && !showAll && answer?.problem && (
        <p className="tab-verdict look" role="status">
          {answer.problem}
        </p>
      )}
      {!(noCurve && !every) && cantRun && (
        <p className="field-error" role="status">
          {cantRun}
        </p>
      )}
      {noCurve && !every && (
        <p className="tab-verdict look" role="status">
          {noCurve}
        </p>
      )}
      {total > 1 && !every && !noCurve && columns.length > 0 && (
        <p className="small tab-where">
          {answer!.where.map((w) => `${w.label} = ${w.value === null ? (w.text ?? `point ${w.index + 1}`) : si(w.value, w.unit, 5)}`).join(" · ")}
          {panel.kind === "heatmap" && !panel.cursor && !r.at && <span className="muted"> (click the map to choose another row)</span>}
        </p>
      )}
      {showAll && <Counts main over={answer!.all!} word={word} stale={!sameAll} apart={answer!.apart ?? answer!.problem} onAt={showOne} />}
      {!every && showRow && <Verdict row={row!} word={word} stale={!same} apart={answer?.apart ?? null} problem={answer?.problem ?? null} />}
      {!(every ? showAll : showRow) && columns.length > 0 && (
        <p className="small muted tab-start">
          {every ? `Where it starts is drawn on the plot for one curve. Press ${tab} for the results of all.` : `Where it starts (drawn on the plot). Press ${tab} for the result.`}
        </p>
      )}
      </div>
      <div className="tab-part">
      {columns.length > 0 && (
        <Numbers
          columns={columns}
          row={!every && showRow ? row : null}
          start={every ? {} : (r.start?.numbers ?? {})}
          all={every ? (showAll ? answer!.all! : "none") : null}
          stale={every ? showAll && !sameAll : showRow && !same}
          held={form.constraints}
          canHold={!!paramOfKind(o.part, "constraints")}
          onHeld={(constraints) => set({ constraints })}
        />
      )}
      {!every && showRow && row!.state !== 2 && (row!.summary.length > 0 || answer!.from!.notes.length > 0) && <Details row={row!} notes={answer!.from!.notes} />}
      {!every && showRow && answer!.from!.scope === "one" && (
        <div className="tab-actions">
          <button className="small" disabled={!!cantCopy} onClick={() => void copy()} title={cantCopy ?? "This curve's numbers as text (stored units)"}>
            Copy numbers
          </button>
        </div>
      )}
      {answer?.all && (
        <Over
          over={answer.all}
          word={word}
          at={at}
          one={total > 1 && !every}
          onAt={showOne}
          beside={beside}
          onBeside={onBeside}
          onSave={() => void save()}
          onRemove={() => setConfirm({
            title: `Remove “${answer.all!.label}”?`,
            text: `It isn't saved in the file, so it can't be brought back. The data stays as it is.`,
            action: "Remove",
            onConfirm: async () => {
              await panel.link.call((s) => api.analysisTab.remove(s, { ...ofPanel, run: answer.all!.run }));
              changeResults(path, (now) => ({ version: now.version + 1 }));
              onValues();
            },
          })}
          busy={busy}
          cantSave={cantSave}
          onCopy={total === 1 ? () => void copy() : null}
          cantCopy={cantCopy}
        />
      )}
      </div>
    </div>
    </div>
  );
}

/** Which way the curves run, the plot's horizontal axis, and what comes out: one result per point of the
 *  other axes. `across` (an analysis of a whole map): the axes worked on together with it. */
function Direction({ word, axes, choices, x, across, onAlong }: { word: string; axes: { name: string; label: string; length: number }[]; /** the axes they can run along: all of them, or those a scatter plot shows whole */ choices: { name: string; label: string }[]; x: string | null; across: { name: string; label: string }[] | null; onAlong: (axis: string) => void }) {
  const along = axes.find((a) => a.name === x);
  if (!along) return null;                    // (a value or a changed quantity on the horizontal axis: said at Fit)
  const rest = axes.filter((a) => a !== along && !across?.some((b) => b.name === a.name));
  const n = rest.reduce((k, a) => k * a.length, 1);
  return (
    <div className="tab-direction">
      {across ? (
        <p className="small">
          {word} over {[along, ...across].map((a) => a.label).join(" and ")}
        </p>
      ) : (
        <label className="tab-field">
          <span>{word} along</span>
          <select aria-label={`${word} along`} value={along.name} disabled={choices.length < 2} title={choices === axes ? "The plot's horizontal axis" : "The axis whose points make one curve"} onChange={(e) => onAlong(e.target.value)}>
            {choices.map((a) => (
              <option key={a.name} value={a.name}>
                {a.label}
              </option>
            ))}
          </select>
        </label>
      )}
      {rest.length > 0 && (
        <p className="small muted">
          One {word.toLowerCase()} per {rest.map((a) => a.label).join(", ")}: {rest.length > 1 ? `${rest.map((a) => a.length).join(" × ")} = ` : ""}
          {n}
        </p>
      )}
    </div>
  );
}

function Choice({ label, value, options, onChange }: { label: string; value: string; options: [string, string, string][]; onChange: (v: string) => void }) {
  return (
    <div className="segmented tab-choice" role="group" aria-label={label}>
      {options.map(([v, text, tip]) => (
        <button key={v} className={v === value ? "on" : ""} aria-pressed={v === value} title={tip || undefined} onClick={() => onChange(v)}>
          {text}
        </button>
      ))}
    </div>
  );
}

// ---- the range ---------------------------------------------------------------------------------------

/** What part of the horizontal axis is used: what is in view, said in words, or a range chosen. */
function Range({ range, unit, view, all = false, onChange }: { /** without a range: all of it, not what is in view */ all?: boolean; range: [number, number] | null; unit: string; view: () => [number, number] | null; onChange: (r: [number, number] | null) => void }) {
  const shown = shownUnit(range ?? [0], unit).unit;
  const ends = range ?? [0, 0];
  return (
    <div className="tab-field tab-range">
      <span>Range</span>
      {range ? (
        <span className="tab-range-ends">
          <Quantity label="Range from" value={ends[0]} unit={unit} shown={shown} onChange={(v) => v !== undefined && onChange([v, ends[1]])} />
          <Quantity label="Range to" value={ends[1]} unit={unit} shown={shown} onChange={(v) => v !== undefined && onChange([ends[0], v])} />
          <button className="link small" onClick={() => onChange(null)} title={all ? "Every point" : "What the plot shows when you start it"}>
            {all ? "All of it" : "What is in view"}
          </button>
        </span>
      ) : (
        <span>
          {all ? "all of it" : "what is in view"}{" "}
          <button className="link small" onClick={() => onChange(view())} title="Keep a range, whatever the plot shows">
            Set a range
          </button>
        </span>
      )}
    </div>
  );
}

/** A number with a unit, typed with a prefix or in the unit beside it; empty: none. */
function Quantity({ label, value, unit, shown, onChange, check, placeholder = "", focus = false }: { label: string; value: number | undefined; unit: string; shown: string; onChange: (v: number | undefined) => void; /** why a number can't be it, or null */ check?: (v: number) => string | null; placeholder?: string; focus?: boolean }) {
  const factor = shownFactor(unit, shown);
  const text = value === undefined ? "" : String(Number((value / factor).toPrecision(12)));
  const [typed, setTyped] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const apply = () => {
    if (typed === null) return;
    if (!typed.trim()) {
      setTyped(null);
      setProblem(null);
      return onChange(undefined);
    }
    const got = typedQuantity(typed, unit, shown);
    const why = "problem" in got ? got.problem : (check?.(got.value) ?? null);
    if ("problem" in got || why) return setProblem(why);
    setTyped(null);
    setProblem(null);
    onChange(got.value);
  };
  return (
    <span className="quantity-box">
      <input aria-label={label} value={typed ?? text} placeholder={placeholder} autoFocus={focus} className={problem ? "bad" : ""} onChange={(e) => setTyped(e.target.value)} onBlur={apply} onKeyDown={(e) => e.key === "Enter" && apply()} />
      {shown && <span className="muted small">{shown}</span>}
      {problem && <small className="error-text">{problem}</small>}
    </span>
  );
}
const shownFactor = (unit: string, shown: string) => {
  const one = typedQuantity("1", unit, shown);
  return "value" in one ? one.value : 1;
};

// ---- the result ------------------------------------------------------------------------------------------

/** One line: that there is a result and how well it fits, or what to look at. It never says "good": whether the
 *  right thing was fitted is the user's to judge. */
function Verdict({ row, word, stale, apart, problem }: { row: TabRow; word: string; stale: boolean; apart: string | null; problem: string | null }) {
  return (
    <>
      {stale ? (
        <p className="tab-verdict stale" role="status">
          From the earlier settings: {word} again.
        </p>
      ) : row.state === 0 ? (
        <p className="tab-verdict found" role="status">
          <Icon name="check" /> {word.charAt(0).toUpperCase() + word.slice(1)} found
          {row.summary.slice(0, 1).map((q) => ` · ${q.title} ${si(q.value, q.unit, 4)}`)}
        </p>
      ) : row.state === 1 ? (
        <p className="tab-verdict look" role="status">
          <strong>Check this {word}:</strong> {row.doubts.length ? `${row.doubts.join("; ")}.` : `it was marked so when it was made (${word} again for the reasons).`}
        </p>
      ) : (
        <p className="tab-verdict failed" role="status">
          <strong>No result:</strong> {row.failure ?? "it didn't work here."}
        </p>
      )}
      {(apart || problem) && <p className="muted small">{apart ?? problem}</p>}
    </>
  );
}

/** The table: each number with its error and unit; a row opens to hold it, start from it or limit it. */
function Numbers({ columns, row, start, all, stale, held, canHold, onHeld }: {
  columns: TabColumn[];
  row: TabRow | null;
  start: Record<string, number | null>;
  /** about every curve: each number's lowest and highest over them ("none": no results yet); null: one curve */
  all: TabOver | "none" | null;
  stale: boolean;
  held: Record<string, Constraint>;
  canHold: boolean;
  onHeld: (c: Record<string, Constraint>) => void;
}) {
  const [open, setOpen] = useState<string | null>(null);
  const [holding, setHolding] = useState<string | null>(null);      // to be held, its number still to be typed
  const id = useId();
  const change = (name: string, c: Constraint) => {
    const next = { ...held };
    if (Object.values(c).some((v) => v !== undefined)) next[name] = c;
    else delete next[name];
    onHeld(next);
  };
  return (
    <table className={`tab-numbers${stale ? " stale" : ""}`} aria-label="Numbers">
      <tbody>
        {columns.map((c) => {
          const [v, e] = row ? (row.numbers[c.name] ?? [null, null]) : [start[c.name] ?? null, null];
          const mine = held[c.name] ?? {};
          const ends = all && all !== "none" ? all.columns.find((q) => q.name === c.name) : undefined;
          const w = all
            ? { error: "", ...(ends && ends.low !== null && ends.high !== null ? lowToHigh(ends.low, ends.high, c.unit) : mine.fixed !== undefined ? withError(mine.fixed, null, c.unit) : { value: "", unit: "" }) }
            : withError(v, e, c.unit);
          const isHeld = mine.fixed !== undefined;
          const asks = !isHeld && holding === c.name;
          const box = { unit: c.unit, shown: w.unit.startsWith("×") ? c.unit : w.unit || shownUnit([mine.fixed ?? mine.start ?? mine.low ?? mine.high], c.unit).unit };
          const limited = mine.low !== undefined || mine.high !== undefined;
          const given = all ? isHeld && (all === "none" || !ends || ends.low === ends.high) : !!row?.fixed.includes(c.name);
          return [
            <tr key={c.name} className={open === c.name ? "open" : undefined}>
              <th scope="row">{c.title}</th>
              <td className="num" title={ends && all !== "none" && ends.low !== null ? `Lowest to highest of the ${all!.good || all!.look} curves ${all!.good ? "with a result found" : "to check"}` : v === null ? undefined : `${v} ${c.unit}${e === null ? "" : ` ± ${e}`}`}>
                {w.value}
                {w.error && <span className="muted"> ± {w.error}</span>}
                {given && <span className="muted small"> held</span>}
              </td>
              <td className="unit">{w.unit}</td>
              <td className="tab-row-buttons">
                {canHold && !c.derived && (
                  <>
                    <button
                      className={`ib${isHeld ? " on" : ""}`}
                      aria-pressed={isHeld}
                      aria-label={isHeld ? `Let ${c.title} change` : `Hold ${c.title} at this value`}
                      title={isHeld ? `Held at ${si(mine.fixed, c.unit, 6)}: click to let it change` : "Hold it at this value"}
                      onClick={() => {
                        if (isHeld) return change(c.name, { ...mine, fixed: undefined });
                        // without a number there is nothing to hold it at: asked for, never 0
                        if (v !== null) return change(c.name, { ...mine, start: undefined, fixed: v });
                        setHolding(c.name);
                        setOpen(c.name);
                      }}
                    >
                      <Icon name={isHeld ? "lock" : "unlock"} />
                    </button>
                    <button className={`ib${limited || mine.start !== undefined ? " on" : ""}`} aria-expanded={open === c.name} aria-controls={`${id}-${c.name}`} aria-label={`Set ${c.title}`} title="Its value, lowest and highest" onClick={() => setOpen(open === c.name ? null : c.name)}>
                      <Icon name="more" />
                    </button>
                  </>
                )}
              </td>
            </tr>,
            open === c.name && (
              <tr key={`${c.name}-set`} id={`${id}-${c.name}`} className="tab-set">
                <td colSpan={4}>
                  <label>
                    <span>{isHeld || asks ? "Held at" : "Start from"}</span>
                    <Quantity
                      key={isHeld || asks ? "held" : "start"}
                      label={`${c.title}: ${isHeld || asks ? "held at" : "start from"}`}
                      value={isHeld ? mine.fixed : asks ? undefined : mine.start}
                      {...box}
                      placeholder={asks ? "type a value" : "from the data"}
                      focus={asks}
                      onChange={(n) => {
                        setHolding(null);
                        change(c.name, isHeld || asks ? { ...mine, start: asks ? undefined : mine.start, fixed: n } : { ...mine, start: n });
                      }}
                    />
                  </label>
                  {!isHeld && !asks && (
                    <>
                      <label>
                        <span>Lowest</span>
                        <Quantity label={`${c.title}: lowest`} value={mine.low} {...box} placeholder="none" check={(n) => (mine.high !== undefined && n >= mine.high ? `It must be below the highest, ${si(mine.high, c.unit)}` : null)} onChange={(n) => change(c.name, { ...mine, low: n })} />
                      </label>
                      <label>
                        <span>Highest</span>
                        <Quantity label={`${c.title}: highest`} value={mine.high} {...box} placeholder="none" check={(n) => (mine.low !== undefined && n <= mine.low ? `It must be above the lowest, ${si(mine.low, c.unit)}` : null)} onChange={(n) => change(c.name, { ...mine, high: n })} />
                      </label>
                    </>
                  )}
                </td>
              </tr>
            ),
          ];
        })}
      </tbody>
    </table>
  );
}

/** How good it is in numbers, and its notes, folded. */
function Details({ row, notes }: { row: TabRow; notes: string[] }) {
  const [open, setOpen] = useState(false);
  return (
    <details className="tab-details small" open={open} onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>
        <FoldMark open={open} /> Details
      </summary>
      <ul className="muted">
        {row.summary.map((q) => (
          <li key={q.name}>
            {q.title}: {si(q.value, q.unit, 6)}
          </li>
        ))}
        {notes.map((n) => (
          <li key={n}>{n}</li>
        ))}
      </ul>
    </details>
  );
}

// ---- every curve -----------------------------------------------------------------------------------------

const W = 300, H = 130, LEFT = 52, BOTTOM = 22, TOP = 8, RIGHT = 8;

/** How the results of every curve ended. */
function Counts({ over, word, main = false, stale = false, apart = null, onAt }: { over: TabOver; word: string; /** what the tab is about (else a line beside one curve's) */ main?: boolean; stale?: boolean; apart?: string | null; onAt: (at: Record<string, number>) => void }) {
  const counts = [`${over.good} found`, ...(over.look ? [`${over.look} to check`] : []), ...(over.none ? [`${over.none} without a result`] : []), ...(over.not_done ? [`${over.not_done} not done`] : [])].join(", ");
  const first = (wanted: number) => {
    const i = over.state?.findIndex((s) => s === wanted) ?? -1;
    if (i < 0) return;
    let left = i;
    const to: Record<string, number> = {};
    for (const a of [...over.axes].reverse()) {
      to[a.name] = left % a.data.length;
      left = Math.floor(left / a.data.length);
    }
    onAt(to);
  };
  const size = over.axes.reduce((n, a) => n * a.data.length, 1);
  return (
    <>
      {stale && (
        <p className="tab-verdict stale" role="status">
          From the earlier settings: {word} again.
        </p>
      )}
      <p className={stale || !main ? "small" : `tab-verdict ${over.good === size ? "found" : over.good + over.look === 0 ? "failed" : "look"}`} role="status" aria-label="All curves">
        {main && !stale && over.good === size && <Icon name="check" />} <strong>All {size} curves:</strong> {counts}
        {over.look > 0 && " "}
        {over.look > 0 && (
          <button className="link small" onClick={() => first(1)}>
            Go to the first to check
          </button>
        )}
      </p>
      {apart && <p className="muted small">{apart}</p>}
    </>
  );
}

/** The results of every curve: one of the numbers over a swept axis (a click goes to that
 *  curve), and saving them in the file. */
function Over({ over, word, at, one, onAt, beside, onBeside, onSave, onRemove, busy, cantSave, onCopy, cantCopy }: {
  over: TabOver;
  word: string;
  at: Record<string, number>;
  /** the tab is about one of them: marked in the small plot, and how all ended is said here (else above) */
  one: boolean;
  onAt: (at: Record<string, number>) => void;
  beside: string | null;
  onBeside: (value: string | null, map: boolean) => void;
  onSave: () => void;
  /** take out results that aren't saved (asks first) */
  onRemove: () => void;
  /** a run is being made: why nothing can be pressed now, or null */
  busy: string | null;
  /** why it can't be saved now, or null */
  cantSave: string | null;
  onCopy: (() => void) | null;
  cantCopy: string | null;
}) {
  const [name, setName] = useState<string | null>(null);
  const [along, setAlong] = useState<string | null>(null);
  const valueName = (c: { name: string }) => `${over.prefix}/${c.name}`;
  const map = over.axes.length > 1;
  const column = over.columns.find((c) => valueName(c) === beside) ?? over.columns.find((c) => c.name === name) ?? over.columns.find((c) => c.on === "x") ?? over.columns[0];
  const axis = over.axes.find((a) => a.name === along) ?? over.axes[0];
  return (
    <section className="tab-over" aria-label="Every curve">
      {one && <Counts over={over} word={word} onAt={onAt} />}
      {over.stale && (
        <p className="tab-verdict look" role="status">
          The data changed since this {word} was saved: {word} again.
        </p>
      )}
      {axis && column && (
        <Choice
          label="Show"
          value={beside ? "both" : "curve"}
          options={[
            ["curve", `Curve and ${word}`, `The data with its ${word}`],
            ["both", "With parameters", `Also ${column.title} over ${over.axes.map((a) => a.label).join(", ")}, in a panel: click a point to see its curve`],
          ]}
          onChange={(v) => onBeside(v === "both" ? valueName(column) : null, map)}
        />
      )}
      {axis && column?.values && (
        <>
          <div className="tab-over-head">
            <select aria-label="Number shown over the curves" value={column.name} onChange={(e) => {
              setName(e.target.value);
              if (beside) onBeside(`${over.prefix}/${e.target.value}`, map);
            }}>
              {over.columns.map((c) => (
                <option key={c.name} value={c.name}>
                  {c.title}
                </option>
              ))}
            </select>
            {over.axes.length > 1 && (
              <select aria-label="Over" value={axis.name} onChange={(e) => setAlong(e.target.value)}>
                {over.axes.map((a) => (
                  <option key={a.name} value={a.name}>
                    over {a.label}
                  </option>
                ))}
              </select>
            )}
          </div>
          <Chart over={over} column={column} axis={axis} at={at} marked={one} onAt={onAt} />
        </>
      )}
      <div className="tab-actions">
        {onCopy && (
          <button className="small" disabled={!!cantCopy} onClick={onCopy} title={cantCopy ?? "The numbers as text (stored units)"}>
            Copy numbers
          </button>
        )}
        {over.kept ? (
          <span className="muted small">Saved in the file{over.written ? ` ${shortMoment(Date.parse(over.written) / 1000, true)}` : ""}</span>
        ) : (
          <button className="small" disabled={!!cantSave} onClick={onSave} title={cantSave ?? "The numbers of every curve in this file (asked first; never the curves, never the data)"}>
            Save in file…
          </button>
        )}
        {!over.kept && (
          <button className="link small" disabled={!!busy} onClick={onRemove} title={busy ?? "Take these results away (asked first). Not saved, they stay on this computer until then"}>
            Remove
          </button>
        )}
      </div>
    </section>
  );
}

function Chart({ over, column, axis, at, marked, onAt }: { over: TabOver; column: TabOver["columns"][number]; axis: TabOver["axes"][number]; at: Record<string, number>; marked: boolean; onAt: (at: Record<string, number>) => void }) {
  // the line through the other axes' places shown now
  const points = useMemo(() => {
    const strides: Record<string, number> = {};
    let s = 1;
    for (const a of [...over.axes].reverse()) {
      strides[a.name] = s;
      s *= a.data.length;
    }
    const base = over.axes.reduce((n, a) => n + (a.name === axis.name ? 0 : (at[a.name] ?? 0) * strides[a.name]), 0);
    return axis.data.map((x, i) => {
      const k = base + i * strides[axis.name];
      return { i, x, y: column.values![k], e: column.errors?.[k] ?? null, state: over.state?.[k] ?? 0 };
    });
  }, [over, column, axis, at]);
  const real = points.filter((p): p is typeof p & { x: number; y: number } => p.x !== null && p.y !== null && p.state < 2);
  if (!real.length) return <p className="muted small">No numbers along this line.</p>;
  // the good ones set the range: one wild result mustn't flatten the rest
  const basis = real.some((p) => p.state === 0) ? real.filter((p) => p.state === 0) : real;
  const bars = basis.flatMap((p) => (p.e !== null && p.e < 1e3 * (Math.abs(p.y) || 1) ? [p.y - p.e, p.y + p.e] : [p.y]));
  const span = (lo: number, hi: number, pad: number): [number, number] => (lo === hi ? [lo - (Math.abs(lo) || 1) * 0.05, hi + (Math.abs(hi) || 1) * 0.05] : [lo - (hi - lo) * pad, hi + (hi - lo) * pad]);
  const [x0, x1] = span(Math.min(...real.map((p) => p.x)), Math.max(...real.map((p) => p.x)), 0.03);
  const [y0, y1] = span(Math.min(...bars), Math.max(...bars), 0.08);
  const px = (x: number) => LEFT + ((x - x0) / (x1 - x0)) * (W - LEFT - RIGHT);
  const py = (y: number) => H - BOTTOM - ((Math.min(Math.max(y, y0), y1) - y0) / (y1 - y0)) * (H - BOTTOM - TOP);
  // (very small or large numbers without a prefix: a power of ten beside the unit, never 0.00000000)
  const scaled = (a: number, b: number, unit: string) => {
    const u = shownUnit([a, b], unit), p = Math.floor(Math.log10(Math.max(Math.abs(a), Math.abs(b)) / u.factor || 1));
    return p >= -3 && p < 6 ? u : { unit: `×10${String(p).replace(/./g, (c) => "⁰¹²³⁴⁵⁶⁷⁸⁹"[+c] ?? "⁻")} ${u.unit}`.trim(), factor: u.factor * 10 ** p };
  };
  const ux = scaled(x0, x1, axis.unit), uy = scaled(y0, y1, column.unit);
  const tick = (v: number, f: number, a: number, b: number) => {
    const digits = Math.max(0, Math.min(8, 1 - Math.floor(Math.log10(Math.abs((b - a) / f) || 1))));
    return (v / f).toFixed(digits).replace("-", "−");
  };
  const go = (i: number) => onAt({ ...Object.fromEntries(over.axes.map((a) => [a.name, at[a.name] ?? 0])), [axis.name]: i });
  const here = at[axis.name] ?? 0;
  return (
    <svg
      className="tab-chart"
      viewBox={`0 0 ${W} ${H}`}
      role="slider"
      tabIndex={0}
      aria-label={`${column.title} over ${axis.label}: the curve shown (click a point, or ← →)`}
      aria-valuemin={1}
      aria-valuemax={axis.data.length}
      aria-valuenow={here + 1}
      onKeyDown={(ev) => {
        const step = { ArrowRight: 1, ArrowLeft: -1 }[ev.key];
        if (!step) return;
        ev.preventDefault();
        ev.stopPropagation();
        go(Math.min(Math.max(here + step, 0), axis.data.length - 1));
      }}
      onClick={(ev) => {
        const box = ev.currentTarget.getBoundingClientRect();
        const x = ((ev.clientX - box.left) / box.width) * W;
        go(real.reduce((a, b) => (Math.abs(px(b.x) - x) < Math.abs(px(a.x) - x) ? b : a)).i);
      }}
    >
      <rect x={LEFT} y={TOP} width={W - LEFT - RIGHT} height={H - BOTTOM - TOP} className="frame" />
      {[y0 + (y1 - y0) * 0.1, (y0 + y1) / 2, y1 - (y1 - y0) * 0.1].map((v) => (
        <text key={v} x={LEFT - 4} y={py(v) + 3} textAnchor="end">
          {tick(v, uy.factor, y0, y1)}
        </text>
      ))}
      <text x={LEFT} y={H - 8}>
        {tick(Math.min(...real.map((p) => p.x)), ux.factor, x0, x1)}
      </text>
      <text x={W - RIGHT} y={H - 8} textAnchor="end">
        {tick(Math.max(...real.map((p) => p.x)), ux.factor, x0, x1)}
      </text>
      <text x={(LEFT + W - RIGHT) / 2} y={H - 8} textAnchor="middle">
        {axis.label}
        {ux.unit ? ` (${ux.unit})` : ""}
      </text>
      {real.map((p) => (
        <g key={p.i} className={`${p.state === 1 ? "look" : "good"}${marked && p.i === here ? " here" : ""}`}>
          {p.e !== null && <line x1={px(p.x)} x2={px(p.x)} y1={py(p.y - p.e)} y2={py(p.y + p.e)} />}
          <circle cx={px(p.x)} cy={py(p.y)} r={marked && p.i === here ? 4.5 : 2.5} />
        </g>
      ))}
      <text x={LEFT + 4} y={TOP + 10} className="unit">
        {uy.unit}
      </text>
    </svg>
  );
}
