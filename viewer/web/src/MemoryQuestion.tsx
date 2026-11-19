// The question asked before reading something larger than the free memory (server: memory.need,
// plan 20, 20.7 and 20.9): "This needs about 12 GB; 8 GB is free. Your computer may slow down …"
// with Try anyway (the same request again, permitted once) and Cancel (nothing read). Also the
// note after preparing large data was cancelled (20.19), with Try again.

import { ApiError } from "./api";

export interface MemoryAsk {
  /** "memory": Try anyway / Cancel; "again": cancelled while preparing, Try again */
  kind: "memory" | "again";
  message: string;
  /** send the request again; `permit`: allowed to read more than the free memory */
  retry: (permit: boolean) => void;
}

/** The question (or the cancelled note) in an error, if it is one (an ApiError with `ask` or `again`). */
export function memoryAsk(e: unknown, retry: (permit: boolean) => void): MemoryAsk | null {
  if (!(e instanceof ApiError)) return null;
  if (e.ask) return { kind: "memory", message: e.message, retry };
  if (e.again) return { kind: "again", message: e.message, retry };
  return null;
}

/** What the panel says after Cancel: what was not done, and why. */
export function cancelledText(ask: MemoryAsk): string {
  const why = ask.message.split(". ")[0];
  return `not done, as asked (Cancel): ${why.charAt(0).toLowerCase()}${why.slice(1)}. Close other programs and try again, or choose a smaller part`;
}

export function MemoryQuestion({ ask, onTry, onCancel }: { ask: MemoryAsk; onTry: () => void; onCancel: () => void }) {
  if (ask.kind === "again")
    return (
      <div className="error-box explore-error prepare-cancelled" role="status">
        <strong>{ask.message.charAt(0).toUpperCase() + ask.message.slice(1)}.</strong>
        <div className="error-actions">
          <button onClick={onTry}>Try again</button>
        </div>
      </div>
    );
  return (
    <div className="error-box explore-error memory-question" role="alertdialog" aria-label="More than the free memory">
      <strong>More memory needed than is free.</strong>
      <div className="small">{ask.message}</div>
      <div className="error-actions">
        <button onClick={onTry}>Try anyway</button>
        <button onClick={onCancel}>Cancel</button>
      </div>
    </div>
  );
}
