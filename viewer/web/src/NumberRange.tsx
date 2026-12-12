import { useEffect, useState } from "react";
import { applyOnEnter } from "./overlay";
import { rangeFromText, shownLimit as shown } from "./rangeText";

type Range = [number | null, number | null];

/** Two number boxes, "from" and "to"; empty means automatic. A wrong entry is said at the box and
 *  the last good value is kept. `factor`: the numbers are typed and shown × factor (the unit
 *  prefix the axis shows: 1e-9 for GHz of the file's Hz, plan 28a D1); `value` and `onChange` are
 *  the file's numbers. */
export default function NumberRange({
  label,
  detail,
  value,
  log,
  factor = 1,
  onChange,
}: {
  label: string;
  /** what the range is of, after the label: the axis' name and unit */
  detail?: string;
  value: Range;
  log: boolean;
  factor?: number;
  onChange: (v: Range) => void;
}) {
  // as shown: × factor, without float noise (7e9 × 1e-9 = 7, not 6.999999999)
  const inShown = (v: number | null) => (v === null || factor === 1 ? v : Number((v * factor).toPrecision(12)));
  const asShown: Range = [inShown(value[0]), inShown(value[1])];
  const [text, setText] = useState<[string, string]>([shown(asShown[0]), shown(asShown[1])]);
  const [note, setNote] = useState<string | null>(null);
  useEffect(() => setText([shown(asShown[0]), shown(asShown[1])]), [asShown[0], asShown[1]]); // eslint-disable-line react-hooks/exhaustive-deps

  const commit = () => {
    const typed = rangeFromText(text, asShown);
    // a box not changed keeps its value exactly (F-1905)
    const parsed = typed.map((v, i) => (v === asShown[i] ? value[i] : v === null || factor === 1 ? v : Number((v / factor).toPrecision(12)))) as Range;
    if (parsed.some((v) => v !== null && !Number.isFinite(v))) return fail("Type numbers, or leave a box empty for automatic");
    if (parsed[0] !== null && parsed[1] !== null && parsed[0] >= parsed[1]) return fail("'from' must be lower than 'to'");
    if (log && parsed.some((v) => v !== null && v <= 0)) return fail("A log scale needs numbers above 0");
    setNote(null);
    if (parsed[0] !== value[0] || parsed[1] !== value[1]) onChange(parsed);
  };
  const fail = (msg: string) => {
    setNote(msg);
    setText([shown(asShown[0]), shown(asShown[1])]);
  };
  const box = (i: 0 | 1, name: string) => (
    <input
      aria-label={`${label} ${name}`}
      value={text[i]}
      placeholder="auto"
      onChange={(e) => setText(i === 0 ? [e.target.value, text[1]] : [text[0], e.target.value])}
      onBlur={commit}
      onKeyDown={(e) => e.key === "Enter" && applyOnEnter(e)}
    />
  );
  return (
    <div className="field number-range">
      <span>
        {label}
        {detail && <span className="muted small"> {detail}</span>}
      </span>
      <div className="row-controls">
        {box(0, "from")}
        <span className="muted">to</span>
        {box(1, "to")}
      </div>
      {note && <span className="muted small">{note}</span>}
    </div>
  );
}
