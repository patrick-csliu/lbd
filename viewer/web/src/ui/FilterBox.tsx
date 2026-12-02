// The box that narrows a list as you type (plan 29, item 10f): the Styles page's settings, the
// Settings dialog, labels, metadata, folders. One behaviour and one look; its words start with
// "Find …". Its height follows the controls beside it (the page's `className` sets the size), so
// it never looks out of place. (The Library's search, a search language, is SearchBox.)

import { useRef } from "react";
import { Icon } from "../icons";
import "./ui.css";

export function FilterBox({
  value,
  onChange,
  placeholder,
  label,
  className = "",
}: {
  value: string;
  onChange: (value: string) => void;
  /** "Find a setting…" */
  placeholder: string;
  /** for screen readers: "Find a setting" */
  label: string;
  className?: string;
}) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <span className={`filter-box ${className}`}>
      {/* type "text" with the searchbox role: the browser draws no ✕ of its own beside ours */}
      <input
        ref={input}
        type="text"
        role="searchbox"
        value={value}
        placeholder={placeholder}
        aria-label={label}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Escape" && value) {
            e.stopPropagation(); // the first Escape empties the box, not closes what it is in
            onChange("");
          }
        }}
      />
      {value && (
        <button
          type="button"
          className="filter-box-clear"
          aria-label="Empty the box"
          title="Empty the box (Esc)"
          onClick={() => {
            onChange("");
            input.current?.focus();
          }}
        >
          <Icon name="close" />
        </button>
      )}
    </span>
  );
}
