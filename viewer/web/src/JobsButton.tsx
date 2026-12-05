// **Jobs** in the status bar (plan 30 §3b decision 6, step 0d.5): LBD's one list of long work that
// runs in the background (server: jobs.py, /api/jobs): Explore's Save as CSV (which keeps its own
// progress display too) and a plugin's long work (a command, a file action or an action on selected
// files that runs for more than a second or reports progress: plugin_jobs.py), named by the plugin,
// with Show in Output when it failed; updating files to a style preset (StyleUsers.tsx). The item shows only while the list has a job (running, or ended in the last two minutes,
// as the server keeps them), so the status bar looks as before when nothing runs.
//
// The list is read when the page comes, again when the server says it changed (the long poll's
// "jobs_changed", App.tsx → jobsChanged), and every second while a job runs (progress alone
// doesn't change the list's revision).

import { useEffect, useRef, useState, useSyncExternalStore } from "react";

import { api } from "./api";
import { ShowInOutput } from "./OutputPanel";
import { pluginsNow } from "./plugins/plugins";
import type { JobInfo } from "./api";

// ---- the store: the list of jobs, shared by every Jobs item of the page ----

let jobs: JobInfo[] = [];
let problem: string | null = null;
const listeners = new Set<() => void>();
let timer: number | null = null;
let reading = false;
let again = false;

async function read() {
  if (reading) {
    again = true;
    return;
  }
  reading = true;
  try {
    jobs = (await api.jobs()).jobs;
    problem = null;
  } catch (e) {
    problem = `The jobs can't be read now (${e instanceof Error ? e.message : String(e)}); they are read again shortly.`;
  } finally {
    reading = false;
  }
  listeners.forEach((f) => f());
  const running = jobs.some((j) => j.state === "running") || problem !== null;
  if (running && timer === null) {
    timer = window.setInterval(() => void read(), 1000);
  } else if (!running && timer !== null) {
    window.clearInterval(timer);
    timer = null;
  }
  if (again) {
    again = false;
    void read();
  }
}

/** The server said the list changed (a job started or ended, an item finished). */
export function jobsChanged() {
  void read();
}

const subscribe = (f: () => void) => {
  if (listeners.size === 0) void read();
  listeners.add(f);
  return () => listeners.delete(f);
};
let snap: { jobs: JobInfo[]; problem: string | null } = { jobs, problem };
const snapshot = () => {
  if (snap.jobs !== jobs || snap.problem !== problem) snap = { jobs, problem };
  return snap;
};

// ---- the item and its list ----

const ENDED: Record<Exclude<JobInfo["state"], "running">, string> = {
  done: "Done",
  stopped: "Stopped",
  failed: "Failed",
};

function percent(j: JobInfo) {
  return Math.round(Math.max(0, Math.min(1, j.fraction)) * 100);
}

/** Whose job it is, as the page names it: a plugin by its name (its id when it is gone). */
function ownerName(owner: string): string {
  return pluginsNow().all.find((p) => p.id === owner)?.name ?? owner;
}

function JobRow({ job }: { job: JobInfo }) {
  const [asked, setAsked] = useState<string | null>(null);
  const stop = async () => {
    try {
      const r = await api.stopJob(job.id);
      setAsked(r.ok ? null : "It had already ended.");
    } catch (e) {
      setAsked(`Stop wasn't sent (${e instanceof Error ? e.message : String(e)}); try again.`);
    }
    jobsChanged();
  };
  const done = job.items.filter((i) => i.state === "done").length;
  // keyed by their place: two files of the same name in different folders are two rows
  const numbered = job.items.map((item, k) => ({ item, k }));
  const said = numbered.filter(({ item: i }) => i.state === "done" && i.text); // a done item's result (ctx.row)
  const failed = numbered.filter(({ item: i }) => i.state === "failed");
  const skipped = numbered.filter(({ item: i }) => i.state === "skipped");
  return (
    <div className="job" role="listitem" aria-label={job.title}>
      <div className="job-row">
        <span className="job-title">
          {job.title}
          {job.owner !== "LBD" && <span className="muted small"> · {ownerName(job.owner)}</span>}
        </span>
        {job.state === "running" ? (
          <>
            <progress max={100} value={percent(job)} aria-label={`${job.title}: how far`} />
            <span className="small">{percent(job)} %</span>
            <button className="small" onClick={stop} disabled={job.stopping}>
              {job.stopping ? "Stopping…" : "Stop"}
            </button>
          </>
        ) : (
          <span className={`job-state ${job.state}`}>{ENDED[job.state]}</span>
        )}
      </div>
      {job.state === "running" && job.text && <div className="small muted">{job.text}</div>}
      {job.items.length > 1 && (
        <div className="small muted">
          {done} of {job.items.length} done{skipped.length ? `, ${skipped.length} skipped` : ""}{failed.length ? `, ${failed.length} failed` : ""}
        </div>
      )}
      {said.map(({ item: i, k }) => (
        <div key={k} className="small">
          {i.name}: {i.text}
        </div>
      ))}
      {skipped.map(({ item: i, k }) => (
        <div key={k} className="small muted">
          {i.name}: skipped{i.text ? `: ${i.text}` : ""}
        </div>
      ))}
      {failed.map(({ item: i, k }) => (
        <div key={k} className="small job-error">
          {i.name}: {i.error}
        </div>
      ))}
      {job.error && (
        <div className="small job-error">
          {job.error}{" "}
          {job.owner !== "LBD" && job.call ? <ShowInOutput error={{ plugin: { id: job.owner, call: job.call } }} /> : null}
        </div>
      )}
      {asked && <div className="small muted">{asked}</div>}
    </div>
  );
}

/** The jobs now (running, or ended in the last two minutes), kept current. */
export function useJobs(): JobInfo[] {
  return useSyncExternalStore(subscribe, snapshot).jobs;
}

export function JobsButton() {
  const { jobs: list, problem: why } = useSyncExternalStore(subscribe, snapshot);
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const running = list.filter((j) => j.state === "running").length;
  useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent) => {
      if (box.current && !box.current.contains(e.target as Node)) setOpen(false);
    };
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", away);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);
  if (list.length === 0 && !open) return null;
  return (
    <div className="jobs-item" ref={box}>
      <button
        className="link small"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        title="Long work running in the background: its progress, and Stop"
      >
        Jobs{running ? ` (${running})` : ""}
      </button>
      {open && (
        <div className="jobs-popover" role="dialog" aria-label="Jobs">
          <strong>Jobs</strong>
          {why && <div className="small job-error">{why}</div>}
          {list.length === 0 ? (
            <div className="small muted">No jobs now.</div>
          ) : (
            <div role="list" className="jobs-list">
              {list.map((j) => (
                <JobRow key={j.id} job={j} />
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
