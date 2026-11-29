import { ChangeEvent, KeyboardEvent, ReactNode, useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { api, baseName, SearchParse, SearchPart, SearchProblem, SearchSuggestions } from "./api";
import { docsUrl } from "./help";
import "./search.css";

/**
 * The Library's search box (plan 22.4), one component for the Library and the Files sidebar:
 * - mistakes marked where they are (a red underline) and said under the box, with whether that
 *   part is searched as plain text (the server's `as_text`);
 * - suggestions while typing (GET /api/library/suggest): ↑ ↓ choose, Enter or Tab takes one,
 *   Esc closes;
 * - ⓘ: the rules in a short table, each example a button that puts it in the box;
 * - `grows` (the Library's search, plan 28 item 13): while it has the focus, a text longer than one
 *   line wraps at word ends and the box grows downward, floating over what lies below (its top and
 *   width stay; nothing below moves); without the focus it is one line again, ending in "…".
 *   Enter never makes a new line (a search is one line of text).
 * The rules themselves are the server's (search.py): this box shows its answers, never re-reads
 * the text. Also here: the chips of a search's parts, and a box heading's "+ 1 typed filter".
 */

/** How long typing pauses before suggestions are asked for. */
const SUGGEST_AFTER_MS = 150;

type Suggestions = SearchSuggestions & { at: number };

export function SearchBox(props: {
  value: string;
  onChange: (value: string) => void;
  /** the parse of the text being searched (its `text` must be the box's value, trimmed, to mark it) */
  parsed: { text: string; parse: SearchParse } | null;
  /** the parse couldn't be asked for */
  error?: string | null;
  /** problems the list's answer adds (a pattern that took too long, a label no file has) */
  more?: SearchProblem[];
  label: string;
  placeholder: string;
  className?: string;
  /** the box grows downward over what lies below while it has the focus (see above) */
  grows?: boolean;
}) {
  const { value, onChange, parsed } = props;
  // an <input>, or with `grows` a one-line <textarea> (both have what is used here)
  const input = useRef<HTMLInputElement & HTMLTextAreaElement>(null);
  const marks = useRef<HTMLDivElement>(null);
  const listId = useId();
  const [focused, setFocused] = useState(false);
  const grown = !!props.grows && focused;

  // ---- the mistakes: marked in the box (its own parse only: the places are in its text) and said
  const offset = value.length - value.trimStart().length;
  const own = parsed && parsed.text === value.trim() ? parsed.parse.problems : [];
  const said = new Set(own.map((p) => p.message));
  const problems = [...own, ...(props.more ?? []).filter((p) => !said.has(p.message))];
  const marked = own.filter((p) => p.end > p.start).map((p) => [p.start + offset, p.end + offset] as const);
  const keepMarksAligned = () => {
    if (!marks.current || !input.current) return;
    marks.current.scrollLeft = input.current.scrollLeft;
    marks.current.scrollTop = input.current.scrollTop;
  };
  useEffect(keepMarksAligned);

  // ---- `grows`: the box as tall as its text while it has the focus, one line without it
  const fit = () => {
    const el = input.current;
    if (!props.grows || !el) return;
    el.style.height = "";
    if (!grown) {
      el.scrollTop = 0;
      el.scrollLeft = 0;
      return;
    }
    const borders = el.offsetHeight - el.clientHeight;
    el.style.height = `${Math.max(el.offsetHeight, el.scrollHeight + borders)}px`;
  };
  useLayoutEffect(fit);
  const fitNow = useRef(fit);
  fitNow.current = fit;
  useEffect(() => {
    // a wider or narrower box wraps its text again (the window, the panels beside the list)
    const el = input.current;
    if (!props.grows || !el) return;
    const ro = new ResizeObserver(() => fitNow.current());
    ro.observe(el.closest(".search-field") ?? el);
    return () => ro.disconnect();
  }, [props.grows]);

  // ---- suggestions
  const [sug, setSug] = useState<Suggestions | null>(null);
  const [active, setActive] = useState(0);
  const [sugError, setSugError] = useState<string | null>(null);
  const asked = useRef(0); // the newest question: older answers are dropped
  const timer = useRef<number | undefined>(undefined);
  const close = () => {
    window.clearTimeout(timer.current);
    asked.current++;
    setSug(null);
    setSugError(null);
  };
  const ask = (text: string, at: number, wait = SUGGEST_AFTER_MS) => {
    window.clearTimeout(timer.current);
    const n = ++asked.current;
    timer.current = window.setTimeout(() => {
      api
        .librarySuggest(text, at)
        .then((s) => {
          if (n !== asked.current) return;
          setSug(s && s.items.length ? { ...s, at } : null);
          setActive(0);
          setSugError(null);
        })
        .catch((e) => n === asked.current && (setSug(null), setSugError(`Suggestions aren't available: ${(e as Error).message}`)));
    }, wait);
  };
  useEffect(() => () => window.clearTimeout(timer.current), []);
  const take = (item: SearchSuggestions["items"][number]) => {
    if (!sug) return;
    const before = value.slice(0, sug.from) + item.insert;
    let after = value.slice(sug.to);
    const more = item.insert.endsWith(":") || item.insert.endsWith("."); // a field: its values come next
    if (!more && !/^\s/.test(after)) after = " " + after;
    const next = before + after;
    const caret = before.length + (more ? 0 : 1);
    onChange(next);
    requestAnimationFrame(() => input.current?.setSelectionRange(caret, caret));
    if (more) ask(next, caret, 0);
    else close();
  };
  const onKey = (e: KeyboardEvent<HTMLInputElement | HTMLTextAreaElement>) => {
    const items = sug?.items ?? [];
    if (e.key === "Escape" && !(sug || sugError)) {
      // the browser's own Escape empties a search box: a long search is kept (the box's × empties it)
      e.preventDefault();
      return;
    }
    if (e.key === "Enter" && !items.length) {
      e.preventDefault(); // a search is one line: Enter never makes a new line in the growing box
      return;
    }
    if (e.key === "Escape") close();
    else if (e.key === "ArrowDown" && !items.length) ask(value, e.currentTarget.selectionStart ?? value.length, 0);
    else if (!items.length) return;
    else if (e.key === "ArrowDown") setActive((a) => (a + 1) % items.length);
    else if (e.key === "ArrowUp") setActive((a) => (a - 1 + items.length) % items.length);
    else if (e.key === "Enter" || e.key === "Tab") take(items[Math.min(active, items.length - 1)]);
    else return;
    e.preventDefault();
    e.stopPropagation();
  };

  // ---- ⓘ the rules
  const [help, setHelp] = useState(false);
  const putExample = (example: string) => {
    const next = value.trim() ? `${value.trimEnd()} ${example}` : example;
    onChange(next);
    setHelp(false);
    requestAnimationFrame(() => {
      input.current?.focus();
      input.current?.setSelectionRange(next.length, next.length);
    });
  };

  const items = sug?.items ?? [];
  const field = {
    ref: input,
    role: "combobox",
    "aria-label": props.label,
    "aria-expanded": items.length > 0,
    "aria-controls": listId,
    "aria-autocomplete": "list" as const,
    "aria-activedescendant": items.length ? `${listId}-${active}` : undefined,
    "aria-invalid": problems.length > 0 || undefined,
    value,
    placeholder: props.placeholder,
    spellCheck: false,
    autoComplete: "off",
    onChange: (e: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
      // one line of text: a line break pasted into the growing box becomes a space
      const text = e.target.value.replace(/[\r\n]+/g, " "), at = e.target.selectionStart ?? text.length;
      onChange(text);
      // while a word is being typed (not after a space, nor in an emptied box: ↓ asks then)
      if (at > 0 && !/\s/.test(text[at - 1])) ask(text, at);
      else close();
    },
    onKeyDown: onKey,
    onScroll: keepMarksAligned,
    onSelect: keepMarksAligned,
    onFocus: () => setFocused(true),
    onBlur: () => {
      close();
      setFocused(false);
    },
  };
  const problemsNote = (problems.length > 0 || props.error) && (
    <>
      {problems.map((p, i) => (
        <div key={i}>
          {p.message}
          {p.as_text && <span> — that part is searched as plain text</span>}
        </div>
      ))}
      {props.error && <div>{props.error}</div>}
    </>
  );
  return (
    <div className={"search-box " + (props.className ?? "")}>
      <div className="search-row">
        <div className={"search-field" + (props.grows ? " grows" : "")}>
          {/* with `grows`: this one line keeps the box's place, the box floats over it and grows */}
          {props.grows && (
            <div className="search-sizer" aria-hidden="true">
              {" "}
            </div>
          )}
          <div className={"search-float" + (grown ? " grown" : "")}>
            <div className="search-marks" ref={marks} aria-hidden="true">
              {markedText(value, marked)}
            </div>
            {props.grows ? <textarea {...field} rows={1} className={value ? "has-text" : ""} /> : <input {...field} type="search" />}
            {/* without the focus: the text on one line, ending in "…" where it is longer */}
            {props.grows && !grown && value && (
              <div className="search-folded" aria-hidden="true">
                {value}
              </div>
            )}
            {grown && problemsNote && (
              <div className="search-problems" role="alert">
                {problemsNote}
              </div>
            )}
            {(items.length > 0 || sugError) && (
              <ul className="search-suggestions" id={listId} role="listbox" aria-label="Suggestions">
                {items.map((item, i) => (
                  <li
                    key={item.insert + i}
                    id={`${listId}-${i}`}
                    role="option"
                    aria-selected={i === active}
                    className={i === active ? "active" : ""}
                    onMouseDown={(e) => e.preventDefault()} // keeps the focus in the box
                    onMouseEnter={() => setActive(i)}
                    onClick={() => take(item)}
                  >
                    <span className="suggestion-label">{item.label}</span>
                    {item.detail && <span className="suggestion-detail">{item.detail}</span>}
                  </li>
                ))}
                {sugError && <li className="suggestion-error">{sugError}</li>}
              </ul>
            )}
          </div>
        </div>
        <button
          className="icon subtle search-help-button"
          aria-label="Search rules"
          aria-expanded={help}
          title="How to search: words, without, or, fields, numbers and dates"
          onClick={() => setHelp((h) => !h)}
        >
          ⓘ
        </button>
      </div>
      {help && <SearchRules onExample={putExample} onClose={() => setHelp(false)} />}
      {/* while the box is grown the note is said under it, and here only keeps its room (nothing moves) */}
      {problemsNote && (
        <div className={grown ? "search-problems-room" : "search-problems"} role={grown ? undefined : "alert"} aria-hidden={grown || undefined}>
          {problemsNote}
        </div>
      )}
    </div>
  );
}

/** The box's text with the marked ranges in <mark> (drawn under the transparent box). */
function markedText(text: string, ranges: (readonly [number, number])[]): ReactNode[] {
  const out: ReactNode[] = [];
  let at = 0;
  for (const [start, end] of [...ranges].sort((a, b) => a[0] - b[0])) {
    const s = Math.max(start, at), e = Math.min(end, text.length);
    if (e <= s) continue;
    out.push(text.slice(at, s), <mark key={s}>{text.slice(s, e)}</mark>);
    at = e;
  }
  out.push(text.slice(at));
  return out;
}

/** The rules in short, each example a button (plan 22.4); the whole page: docs/viewer/search.md. */
const RULES: [string, string[]][] = [
  ["Files with every word (inside the text)", ["alpha beta"]],
  ["These words together, in this order", ['"two words"']],
  ["Without it", ["-word"]],
  ["Either (capital OR)", ["alpha OR beta"]],
  ["Grouped", ["(alpha OR beta) -draft"]],
  ["One field", ["name:run", "title:alpha"]],
  ["A folder: any part of its path / one folder and those inside it", ["folder:2026/03", 'in:"D:/Data/2026"']],
  ["Any of the values / all of them", ["tag:paper,draft", "tag:paper tag:draft"]],
  ["A label and the labels under it", ['tag:"paper"']],
  ["Numbers, sizes and dates compared", ["points:>1000", "size:>100MB", "date:>=2026-01-15"]],
  ["A range (* for no end)", ["points:10..50", "date:2026-01..*"]],
  ["One metadata entry (with units)", ["meta.sample:A12", "meta.length:<5mm"]],
  ["States", ["is:starred", "has:view", "no:tag"]],
  ["A pattern", ["name:/^run_0[3-5]/"]],
];

function SearchRules({ onExample, onClose }: { onExample: (example: string) => void; onClose: () => void }) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const onKey = (e: globalThis.KeyboardEvent) => e.key === "Escape" && onClose();
    const onDown = (e: MouseEvent) => {
      const t = e.target as HTMLElement;
      if (!box.current?.contains(t) && !t.closest(".search-help-button")) onClose();
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener("mousedown", onDown);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("mousedown", onDown);
    };
  }, [onClose]);
  return (
    <div className="search-rules" role="dialog" aria-label="Search rules" ref={box}>
      <table>
        <tbody>
          {RULES.map(([what, examples]) => (
            <tr key={what}>
              <th scope="row">{what}</th>
              <td>
                {examples.map((x) => (
                  <button key={x} className="search-example" title="Put it in the search box" onClick={() => onExample(x)}>
                    {x}
                  </button>
                ))}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="small">
        Case doesn't matter. A mistake is said under the box, and that part is searched as plain text.{" "}
        <a href={docsUrl("viewer/search.html")} target="_blank" rel="noopener">
          All the rules and fields
        </a>
      </p>
    </div>
  );
}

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
