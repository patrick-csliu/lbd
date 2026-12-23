import { MouseEvent, useEffect, useRef, useState } from "react";
import { api, AxisValues } from "./api";

/**
 * Choose positions of an axis: which curves are drawn, or which rows make a map.
 *
 * A click on a value shows only that one; Shift-click: everything from the last clicked value to
 * this one; Ctrl/⌘-click or the box: add or remove one. "All" and "None" at the top. `chosen` is
 * null when all are shown. The list folds away under its title (which still says how many are
 * shown); unless `open` says otherwise, it is folded while all are shown.
 */
interface Props {
  path: string;
  version: string | null;
  axis: string;
  title: string;
  chosen: number[] | null;
  onChange: (chosen: number[] | null) => void;
  /** Unfolded or not, remembered by the caller with `onOpen`; without `onOpen` the list remembers it itself.
   *  Undefined: folded while all are shown. */
  open?: boolean;
  onOpen?: (open: boolean) => void;
}

export default function AxisSelect({ path, version, axis, title, chosen, onChange, open, onOpen }: Props) {
  const [values, setValues] = useState<AxisValues | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [own, setOwn] = useState<boolean | undefined>(undefined); // (the second list of a plot never opened: plan 45)
  const anchor = useRef<number | null>(null);

  useEffect(() => {
    let live = true;
    api
      .axis(path, axis)
      .then((v) => live && setValues(v))
      .catch((e) => live && setError((e as Error).message));
    return () => {
      live = false;
    };
  }, [path, axis, version]);

  // Positions that can't be listed (e.g. the dimension of a data point): all are shown; the
  // reason goes to the console, never a raw message in the controls.
  if (error) {
    console.info(`${title}: ${error}`);
    return <div className="field muted small">{title}: all shown</div>;
  }
  if (!values) return <div className="field muted small">{title}: reading…</div>;
  const n = values.values.length;
  const on = new Set(chosen ?? values.values.map((_, i) => i));
  const set = (s: Set<number>) => onChange(s.size === n ? null : [...s].sort((a, b) => a - b));

  const click = (e: MouseEvent, i: number) => {
    if (e.shiftKey && anchor.current !== null) {
      const [a, b] = [anchor.current, i].sort((x, y) => x - y);
      set(new Set(Array.from({ length: b - a + 1 }, (_, k) => a + k)));
    } else if (e.ctrlKey || e.metaKey) {
      const next = new Set(on);
      if (next.has(i)) next.delete(i);
      else next.add(i);
      set(next);
      anchor.current = i;
    } else {
      set(new Set([i]));
      anchor.current = i;
    }
  };
  const toggle = (i: number) => {
    const next = new Set(on);
    if (next.has(i)) next.delete(i);
    else next.add(i);
    set(next);
    anchor.current = i;
  };

  const unfolded = (onOpen ? open : own) ?? chosen !== null;
  const legend = (
    <legend>
      <button className="link fold" aria-expanded={unfolded} onClick={() => (onOpen ?? setOwn)(!unfolded)} title={unfolded ? "Fold the list" : "Show the list"}>
        {unfolded ? "▾" : "▸"} {title}
      </button>{" "}
      <span className="muted small">{on.size === n ? `all ${n}` : `${on.size} of ${n}`}</span>
    </legend>
  );
  if (!unfolded) return <fieldset className="field axis-select folded">{legend}</fieldset>;

  return (
    <fieldset className="field axis-select">
      {legend}
      <div className="row-controls">
        <button onClick={() => onChange(null)} disabled={on.size === n}>
          All
        </button>
        <button onClick={() => onChange([])} disabled={on.size === 0}>
          None
        </button>
      </div>
      <ul className="axis-values" aria-label={title}>
        {values.values.map((v, i) => {
          // an axis the plot makes (a matrix's entries) has names: "I·Q", not its position 1
          const name = values.elements?.[i];
          const number = v === null ? "—" : `${Number(v.toPrecision(6))}${values.unit ? ` ${values.unit}` : ""}`;
          // a stored axis with names (its elements): the number and the name (plan 45)
          const spoken = name === undefined ? String(v ?? "—") : values.made ? name : `${number} ${name}`;
          return (
            <li key={i} className={on.has(i) ? "on" : ""}>
              <input type="checkbox" aria-label={`${values.label} ${spoken}`} checked={on.has(i)} onChange={() => toggle(i)} />
              <span className={name === undefined ? undefined : "named"} title={name} onClick={(e) => click(e, i)}>
                {name === undefined ? number : values.made ? name : <><span className="muted">{number}</span> {name}</>}
              </span>
            </li>
          );
        })}
      </ul>
    </fieldset>
  );
}
