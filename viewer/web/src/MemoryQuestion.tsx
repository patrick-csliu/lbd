// The question asked before reading something larger than the free memory (server: memory.need,
// plan 20, 20.7 and 20.9): "This needs about 12 GB; 8 GB is free. Your computer may slow down …"
// with Try anyway (the same request again, permitted once) and Cancel (nothing read).

import { ApiError } from "./api";

export interface MemoryAsk {
  message: string;
  /** send the request again, allowed to read more than the free memory */
  retry: () => void;
}

/** The question in an error, if it is one (an ApiError with `ask`). */
export function memoryAsk(e: unknown, retry: () => void): MemoryAsk | null {
  return e instanceof ApiError && e.ask ? { message: e.message, retry } : null;
}

/** What the panel says after Cancel: what was not done, and why. */
export function cancelledText(ask: MemoryAsk): string {
  const why = ask.message.split(". ")[0];
  return `not done, as asked (Cancel): ${why.charAt(0).toLowerCase()}${why.slice(1)}. Close other programs and try again, or choose a smaller part`;
}

export function MemoryQuestion({ ask, onTry, onCancel }: { ask: MemoryAsk; onTry: () => void; onCancel: () => void }) {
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
