// A map or curves bigger than the memory available are summarised each time they are opened, reading
// the file part by part (server: summaries.py, plan 6d and 20.19). While Explore waits for that, this
// says why (so nobody thinks it crashed), how far it is, the time left and a Cancel button; the open
// (or new plot settings) request then answers "cancelled", and the panel offers Try again.

import { useEffect, useState } from "react";
import { api, formatBytes, SummaryJob } from "./api";

/** "about 20 s left", "about 3 min left" */
function timeLeft(seconds: number): string {
  return seconds < 90 ? `about ${Math.max(1, Math.ceil(seconds))} s left` : `about ${Math.round(seconds / 60)} min left`;
}

export function SummaryProgress({ path }: { path: string }) {
  const [job, setJob] = useState<SummaryJob | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let stop = false;
    let timer = 0;
    const poll = async () => {
      try {
        const { making } = await api.summaries();
        if (stop) return;
        setJob(making.find((j) => j.path === path) ?? null);
      } catch {
        // the server is busy or gone: the page's own request reports it
      }
      if (!stop) timer = window.setTimeout(poll, 500);
    };
    poll();
    return () => {
      stop = true;
      window.clearTimeout(timer);
    };
  }, [path]);

  if (!job) return null;
  const left = job.fraction > 0.02 ? (job.seconds / job.fraction) * (1 - job.fraction) : null;
  return (
    <div className="summary-progress" role="status">
      <div>
        This file is larger than the memory LBD may use
        {job.need ? ` (${formatBytes(job.need)}, ${formatBytes(job.free ?? 0)} free)` : ""}: preparing it for drawing ({job.what}). This
        is done each time it is opened.
      </div>
      <progress max={1} value={job.fraction} aria-label="Prepared so far" />
      <span className="muted small">
        {Math.round(job.fraction * 100)} %{left !== null ? ` · ${timeLeft(left)}` : ""}
      </span>{" "}
      <button
        onClick={() =>
          api.cancelSummary(path).catch((e) => setError(e instanceof Error ? e.message : String(e)))
        }
      >
        Cancel
      </button>
      {error && <div className="field-error">{error}</div>}
    </div>
  );
}
