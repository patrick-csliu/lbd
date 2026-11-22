import { baseName, SearchPart } from "./api";
import "./search.css";

/**
 * The Library's search (plan 22.4), shared by the Library and the Files sidebar: the chips of its
 * parts, and the note on a box that can't show some typed parts.
 */

/** Each part of the search as a chip, in plain words (the server's `chip`), each with × that
 *  removes that part from the text (`onRemove`; without it the chips are only shown). */
export function SearchChips({ parts, onRemove }: { parts: SearchPart[]; onRemove?: (part: SearchPart) => void }) {
  return (
    <>
      {parts.map((p) => {
        // a folder by its name (the whole path in the tooltip)
        const text = p.field === "in" && p.values.length === 1 && !p.regex ? `${p.negated ? "not in" : "in"}: ${baseName(p.values[0]) || p.values[0]}` : p.chip;
        const title = `${p.text}${p.top ? "" : " (inside OR or brackets)"}`;
        return (
          <span key={`${p.start}:${p.text}`} className={"chip label-chip search-chip" + (p.top ? "" : " inside") + (p.negated ? " without" : "")} title={title}>
            <span className="chip-text">{text}</span>
            {onRemove && (
              <button className="chip-x" aria-label={`Remove ${p.text} from the search`} title={`Remove ${p.text} from the search`} onClick={() => onRemove(p)}>
                ×
              </button>
            )}
          </span>
        );
      })}
    </>
  );
}

/** "+ 1 typed filter" in a box's heading: parts of the search about this box that it can't show
 *  (part of a name, a range, inside OR or brackets), so its ticks and counts aren't a surprise. */
export function TypedFilters({ count }: { count: number }) {
  if (!count) return null;
  return (
    <span className="typed-filters" title="Typed in the search box in a way this box can't show (part of a name, a range, inside OR or brackets): see its chip under the search box">
      + {count} typed filter{count === 1 ? "" : "s"}
    </span>
  );
}
