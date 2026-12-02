// A one-line text box that grows while it has the focus (plan 28 item 13, shared in plan 29
// item 9): without the focus one line, a longer text ending in "…" (the whole text in its
// tooltip); with the focus the text wraps at word ends and the box grows downward, floating over
// what lies below (its top and width stay, nothing below moves). The Library's search box
// (SearchBox, with its marks and suggestions) and the Styles page's Description use it.

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { RefObject } from "react";
import "./ui.css";

/** Keeps a <textarea> as tall as its text while `grown`, one line otherwise; a wider or narrower
 * `container` wraps the text again. */
export function useFitToText(textarea: RefObject<HTMLTextAreaElement | null>, grown: boolean, enabled = true, container?: string) {
  const fit = () => {
    const el = textarea.current;
    if (!enabled || !el) return;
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
    const el = textarea.current;
    if (!enabled || !el) return;
    const ro = new ResizeObserver(() => fitNow.current());
    ro.observe((container && el.closest(container)) || el);
    return () => ro.disconnect();
  }, [enabled, container, textarea]);
}

/**
 * One paragraph of text, edited in a growing box: Enter or leaving the box applies it (`onCommit`,
 * only when it changed), Escape puts back the stored text. Enter never makes a new line; a stored
 * text with line breaks (written by a program) keeps them unless the text is changed.
 */
export function GrowingText({
  value,
  onCommit,
  placeholder,
  label,
  title,
  className = "",
}: {
  value: string;
  onCommit: (text: string) => void;
  placeholder?: string;
  label: string;
  title?: string;
  className?: string;
}) {
  const box = useRef<HTMLTextAreaElement>(null);
  const [draft, setDraft] = useState<string | null>(null);
  const [focused, setFocused] = useState(false);
  // Escape leaves the box without applying: its blur must not apply the draft it still sees
  const putBack = useRef(false);
  const shown = draft ?? value;
  useFitToText(box, focused, true, ".grow-field");
  const commit = () => {
    if (draft !== null && draft !== value) onCommit(draft);
    setDraft(null);
  };
  return (
    <div className={`grow-field ${className}`} title={focused ? undefined : title ?? (shown || undefined)}>
      {/* this one line keeps the box's place; the box floats over it and grows */}
      <div className="grow-sizer" aria-hidden="true">
        {" "}
      </div>
      <div className={"grow-float" + (focused ? " grown" : "")}>
        <textarea
          ref={box}
          rows={1}
          aria-label={label}
          className={shown ? "has-text" : ""}
          value={shown}
          placeholder={placeholder}
          spellCheck
          onChange={(e) => setDraft(e.target.value)}
          onFocus={() => setFocused(true)}
          onBlur={() => {
            setFocused(false);
            if (putBack.current) {
              putBack.current = false;
              setDraft(null);
            } else commit();
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault(); // one paragraph: Enter applies
              commit();
            } else if (e.key === "Escape") {
              e.stopPropagation(); // the box, not the window it is in
              putBack.current = true;
              setDraft(null);
              e.currentTarget.blur();
            }
          }}
        />
        {/* without the focus: the text on one line, ending in "…" where it is longer */}
        {!focused && shown && (
          <div className="grow-folded" aria-hidden="true">
            {shown.replace(/\s*[\r\n]+\s*/g, " ")}
          </div>
        )}
      </div>
    </div>
  );
}
