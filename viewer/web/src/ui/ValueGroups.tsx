// The values of a file in a list (plan 36 E): its own first, as they are; then each set of results a plugin
// made or kept ("Fit of S21: Lorentzian") as one folded line, so results never mix with the data.
import { useState } from "react";
import type { ReactNode } from "react";
import type { ValueInfo } from "../api";
import { FoldMark } from "./Fold";
import "./ui.css";

/** The file's own values (and a plugin's that belong to no set), and the sets of results. */
export function valueGroups<T extends Pick<ValueInfo, "group">>(values: T[]): { own: T[]; groups: { id: string; title: string; values: T[] }[] } {
  const groups = new Map<string, { id: string; title: string; values: T[] }>();
  for (const v of values) if (v.group) groups.set(v.group.id, { ...v.group, values: [...(groups.get(v.group.id)?.values ?? []), v] });
  return { own: values.filter((v) => !v.group), groups: [...groups.values()] };
}

/** Beside the name of results that aren't in the file: they look the same otherwise. */
export function NotSaved({ values }: { values: Pick<ValueInfo, "kept">[] }) {
  return values.some((v) => v.kept === false) ? (
    <span className="badge not-saved" title="Only on this computer, not in the file: a copy of the file doesn't have it">
      not saved
    </span>
  ) : null;
}

/** In a file's head: how many sets of results aren't in the file, with their names. */
export function NotSavedCount({ values }: { values: ValueInfo[] }) {
  const sets = valueGroups(values).groups.filter((g) => g.values.some((v) => v.kept === false));
  return sets.length ? (
    <span className="badge not-saved" role="status" title={`Only on this computer, not in the file: ${sets.map((g) => g.title).join("; ")}`}>
      {sets.length === 1 ? "1 result not saved" : `${sets.length} results not saved`}
    </span>
  ) : null;
}

/** The list: `render` draws one value; a set with a value `on` starts open. */
export function ValueGroups({ values, on, render }: { values: ValueInfo[]; on: (name: string) => boolean; render: (v: ValueInfo) => ReactNode }) {
  const { own, groups } = valueGroups(values);
  return (
    <>
      {own.map(render)}
      {groups.map((g) => (
        <ResultSet key={g.id} title={g.title} values={g.values} start={g.values.some((v) => on(v.name))}>
          {g.values.map(render)}
        </ResultSet>
      ))}
    </>
  );
}

function ResultSet({ title, values, start, children }: { title: string; values: ValueInfo[]; start: boolean; children: ReactNode[] }) {
  const [open, setOpen] = useState(start);
  return (
    <details className="result-set" open={open} onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary title="Results a plugin worked out from this file">
        <FoldMark open={open} /> {title} <span className="muted small">({children.length})</span> <NotSaved values={values} />
      </summary>
      {children}
    </details>
  );
}
