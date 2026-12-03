// The property cycle (matplotlib's `axes.prop_cycle`) as a table of entries (plan 29, item 5): one
// row per entry, in the order the curves take them, one column per property (colour, line style,
// marker …). The browser never reads the cycle's text: the server reads it with matplotlib
// (POST /api/style/cycle, any way of writing it) and writes a table back in one plain form
// (POST /api/style/cycle-text, checked and read back). A text no edit has touched stays as
// written; a text matplotlib refuses is shown with its reason, never as the layer below's entries.

import { useEffect, useState } from "react";

import { api } from "./api";
import type { CycleProperty, CycleTable as Table, Json } from "./api";
import { NumberInput, TextInput } from "./SchemaForm";
import { swatch } from "./styleLayers";
import { RemoveButton } from "./ui/buttons";
import { Note, Problem } from "./ui/messages";

// ---- reading a cycle: one request per text, shared by every field that shows it --------------

const read = new Map<string, Promise<Table>>();

const errorMessage = (e: unknown) => (e instanceof Error ? e.message : String(e));

/** A cycle's text as a table, from the server (remembered per text: the form and the Style section
 * ask for the same one). `undefined`: no layer sets it (matplotlib's default). */
export function readCycle(text: string | undefined): Promise<Table> {
  const key = text ?? "\u0000default";
  let p = read.get(key);
  if (!p) {
    p = api.styleCycle(text ?? null);
    p.catch(() => read.delete(key));                    // asked again next time, not remembered broken
    read.set(key, p);
  }
  return p;
}

/** The table of a cycle's stored value (a text; anything else can't be a cycle), once read:
 * null while it is being read. */
export function useCycle(value: Json | undefined): { text: Json | undefined; table: Table } | null {
  const [got, setGot] = useState<{ text: Json | undefined; table: Table } | null>(null);
  useEffect(() => {
    let live = true;
    if (value !== undefined && typeof value !== "string") {
      const problem = `a property cycle is text, e.g. "cycler('color', ['#000000', '#0072B2'])", not ${JSON.stringify(value)}`;
      setGot({ text: value, table: { props: [], entries: [], problem, colours: [], plain: null } });
      return;
    }
    readCycle(value).then(
      (table) => live && setGot({ text: value, table }),
      (e) => live && setGot({ text: value, table: { props: [], entries: [], problem: `The cycle can't be read now: ${errorMessage(e)}`, colours: [], plain: null } }),
    );
    return () => {
      live = false;
    };
  }, [value]);
  return got && got.text === value ? got : null;
}

/** What C0, C1 … stand for in a style whose cycle is `value` (its colours; matplotlib's when it has none). */
export function useCycleColours(value: Json | undefined): string[] {
  return useCycle(value)?.table.colours ?? [];
}

// ---- the table ------------------------------------------------------------------------------

type Entries = Record<string, Json>[];
interface Rows {
  props: string[];
  entries: Entries;
}

/** A value as its cell's box shows it: a text as written, a list of numbers "1, 2", else JSON
 * (a dash tuple, a colour as numbers: kept until changed). */
function cellText(kind: string, v: Json): string {
  if (typeof v === "string") return v;
  if (kind === "number_list" && Array.isArray(v) && v.every((x) => typeof x === "number")) return v.join(", ");
  return JSON.stringify(v);
}

/** The value typed into a cell, or a problem: numbers for number kinds; JSON where the text is a
 * list (a dash tuple), and for free text (markevery takes numbers and lists too); else the text. */
function cellValue(kind: string, text: string): { value: Json } | { problem: string } {
  const t = text.trim();
  if (t === "") return { problem: "Give a value: every entry needs one for each property" };
  if (kind === "number" || kind === "integer" || kind === "number_or_none" || kind === "integer_or_none") {
    const n = Number(t);
    return Number.isFinite(n) ? { value: n } : { problem: "Not a number" };
  }
  if (kind === "number_list") {
    const nums = t.split(",").map((x) => Number(x.trim()));
    return nums.every(Number.isFinite) ? { value: nums } : { problem: "Numbers, separated by commas" };
  }
  if (t.startsWith("[") || kind === "text") {
    try {
      return { value: JSON.parse(t) as Json };
    } catch {
      if (t.startsWith("[")) return { problem: "A list is written as JSON, e.g. [0, [1, 1]]" };
    }
  }
  return { value: t };
}

/** matplotlib's named line styles as dash lengths (in line widths), for the small sample. */
const DASHES: Record<string, string> = { "-": "", solid: "", "--": "3.7 1.6", dashed: "3.7 1.6", ":": "1 1.65", dotted: "1 1.65", "-.": "6.4 1.6 1 1.6", dashdot: "6.4 1.6 1 1.6" };

/** A short line drawn in a line style: a name ('--') or an on-off tuple ([0, [1, 1]]). */
function LineSample({ value }: { value: Json }) {
  let dash: string | null = null;
  if (typeof value === "string") dash = value in DASHES ? DASHES[value] : value === "None" || value === "none" || value === " " || value === "" ? "none" : null;
  else if (Array.isArray(value) && value.length === 2 && Array.isArray(value[1])) dash = (value[1] as Json[]).join(" ");
  if (dash === null) return <span className="line-sample" />;
  return (
    <svg className="line-sample" viewBox="0 0 28 8" aria-hidden="true">
      {dash !== "none" && <line x1="1" y1="4" x2="27" y2="4" stroke="currentColor" strokeWidth="1.6" strokeDasharray={dash ? dash.split(" ").map((x) => Number(x) * 1.6).join(" ") : undefined} />}
    </svg>
  );
}

/** Move-up / move-down marks of a row (small arrows, drawn like the icon set's icons). */
function Arrow({ up }: { up: boolean }) {
  return (
    <svg className="icon-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={up ? "M8 13V3M4 7l4-4 4 4" : "M8 3v10M4 9l4 4 4-4"} />
    </svg>
  );
}

/** One cell: the input of its property's kind (the rcParam's of the same property, with its bounds). */
function Cell({ prop, info, value, label, cycle, markers, onValue }: { prop: string; info: CycleProperty | undefined; value: Json; label: string; cycle: string[]; markers: string[]; onValue: (v: Json | { problem: string }) => void }) {
  const kind = info?.kind ?? "text";
  const text = cellText(kind, value);
  const commitText = (t: string | undefined) => {
    const r = cellValue(kind, t ?? "");
    onValue("value" in r ? r.value : r);
  };
  if ((kind === "number" || kind === "integer") && typeof value === "number") {
    const node = { type: kind, minimum: info?.bounds?.[0], maximum: info?.bounds?.[1] };
    return <NumberInput title={label} node={node} value={value} placeholder="" onChange={(v) => (v === undefined ? onValue({ problem: "Give a value: every entry needs one for each property" }) : onValue(v))} />;
  }
  if ((kind === "choice" || kind === "marker") && typeof value === "string") {
    const options = kind === "marker" ? ["None", ...markers] : (info?.choices ?? []).map(String);
    return (
      <select aria-label={label} value={value} onChange={(e) => onValue(e.target.value)}>
        {!options.includes(value) && <option value={value}>{value}</option>}
        {options.map((o) => (
          <option key={o} value={o}>
            {o}
          </option>
        ))}
      </select>
    );
  }
  return (
    <span className={`cycle-cell kind-${kind}`}>
      {kind === "color" && <span className="swatch" style={{ background: (typeof value === "string" && swatch(value, cycle)) || "transparent" }} title={typeof value === "string" ? value : "not shown"} />}
      {kind === "linestyle" && <LineSample value={value} />}
      <TextInput title={label} value={text} placeholder={prop} onChange={commitText} />
    </span>
  );
}

/**
 * The cycle field: `value` is the stored text as drawn (this layer's or the one below's); `mine`
 * whether this layer sets it; `from` the layer it comes from otherwise. `fill(rcparam)` is the
 * style's value of an rcParam (a new column's cells). `onText` stores a text (undefined: remove it
 * from this layer: the layer below's cycle again).
 */
export function CycleField({ label, value, mine, from, belowFrom, properties, markers, cycle, fill, onText }: { label: string; value: Json | undefined; mine: boolean; from: string; belowFrom: string; properties: CycleProperty[]; markers: string[]; cycle: string[]; fill: (rcparam: string) => Json | undefined; onText: (text: string | undefined) => void }) {
  const got = useCycle(value);
  // the table as edited, while it is being written or after it was refused (the stored text stays)
  const [draft, setDraft] = useState<(Rows & { text?: string }) | null>(null);
  const [problem, setProblem] = useState<{ text: string; entry: number | null; prop: string | null } | null>(null);
  // the stored text before the first edit, when it was written another way than the plain form
  const [was, setWas] = useState<{ text: string; n: number } | null>(null);
  const [adding, setAdding] = useState("");
  const info = (p: string) => properties.find((x) => x.prop === p || x.short === p);

  // the stored text changed elsewhere (the chip, the JSON window, another layer): an edit not
  // stored (refused) is dropped, and the table read from the new text is shown
  useEffect(() => {
    if (draft && draft.text !== value) {
      setDraft(null);
      setProblem(null);
    }
  }, [value]); // eslint-disable-line react-hooks/exhaustive-deps
  // the text just written has been read back: its table is shown
  useEffect(() => {
    if (draft?.text !== undefined && got && got.text === draft.text) setDraft(null);
  }, [got, draft]);

  if (!got && !draft) return <span className="muted small">Reading the cycle…</span>;
  const table = got?.table;
  if (!draft && table?.problem) {
    // a cycle matplotlib refuses: its text and why; nothing else is shown or changed
    return (
      <div className="cycle-refused">
        <code className="cycle-text">{typeof value === "string" ? value : JSON.stringify(value)}</code>
        <Problem inline>{table.problem}</Problem>
        {mine ? (
          <button onClick={() => onText(undefined)} title={`Removes this cycle from ${from === "changed" ? "these settings" : from}: the curves take ${belowFrom || "matplotlib"}'s cycle again`}>
            Replace with the style below's cycle
          </button>
        ) : (
          <small className="muted">from {from || "matplotlib"}: change it there</small>
        )}
      </div>
    );
  }
  const rows: Rows = draft ?? { props: table!.props, entries: table!.entries };

  const write = (next: Rows) => {
    setDraft(next);
    setProblem(null);
    api.styleCycleText(next.props, next.entries).then(
      (r) => {
        if (r.text === null) {
          setProblem({ text: r.problem ?? "matplotlib can't take this cycle", entry: r.cell?.entry ?? null, prop: r.cell?.prop ?? null });
          return;
        }
        if (mine && typeof value === "string" && table?.plain && table.plain !== value && !was) setWas({ text: value, n: next.entries.length });
        else if (was) setWas({ ...was, n: next.entries.length });
        setDraft({ ...next, text: r.text });
        onText(r.text);
      },
      (e) => setProblem({ text: `Not stored: ${errorMessage(e)}`, entry: null, prop: null }),
    );
  };
  const setCell = (i: number, p: string, v: Json | { problem: string }) => {
    if (v !== null && typeof v === "object" && !Array.isArray(v) && "problem" in v) {
      setDraft(rows);
      setProblem({ text: String(v.problem), entry: i, prop: p });
      return;
    }
    write({ props: rows.props, entries: rows.entries.map((e, j) => (j === i ? { ...e, [p]: v as Json } : e)) });
  };
  const move = (i: number, by: number) => {
    const e = [...rows.entries];
    [e[i], e[i + by]] = [e[i + by], e[i]];
    write({ props: rows.props, entries: e });
  };
  const addProperty = (p: string) => {
    const item = info(p);
    const v = item?.fill ? (fill(item.fill) ?? item.default) : (item?.default ?? "");
    write({ props: [...rows.props, p], entries: rows.entries.map((e) => ({ ...e, [p]: v })) });
  };
  const removeProperty = (p: string) => write({ props: rows.props.filter((x) => x !== p), entries: rows.entries.map(({ [p]: _, ...rest }) => rest) });
  const missing = properties.filter((x) => !rows.props.some((p) => p === x.prop || p === x.short));
  const oneEntry = rows.entries.length <= 1;
  const oneProp = rows.props.length <= 1;
  const needs = "A cycle needs at least one entry";

  return (
    <div className={`cycle-field${mine ? "" : " inherited"}`}>
      <div className="cycle-scroll">
        <table className="cycle-table" aria-label={label}>
          <thead>
            <tr>
              <th className="cycle-n" scope="col">
                #
              </th>
              {rows.props.map((p) => (
                <th key={p} scope="col">
                  <span className="cycle-prop">
                    <span title={info(p)?.rcparam ? `Input as matplotlib's ${info(p)!.rcparam}` : undefined}>{p}</span>
                    <RemoveButton what={`the property ${p}`} title={oneProp ? "A cycle needs at least one property" : `Remove ${p} from every entry`} disabled={oneProp} onClick={() => removeProperty(p)} />
                  </span>
                </th>
              ))}
              <th className="cycle-actions" scope="col">
                <span className="cycle-hidden">Entry</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.entries.map((e, i) => (
              <EntryRows key={i} i={i} n={rows.entries.length} problem={problem && problem.entry === i ? problem : null} span={rows.props.length + 2}>
                {rows.props.map((p) => (
                  <td key={p} className={problem && problem.entry === i && problem.prop === p ? "bad" : undefined}>
                    <Cell prop={p} info={info(p)} value={e[p]} label={`${label} ${i + 1} ${p}`} cycle={cycle} markers={markers} onValue={(v) => setCell(i, p, v)} />
                  </td>
                ))}
                <td className="cycle-actions">
                  <button className="ib" aria-label={`Move entry ${i + 1} up`} title="Move up (an earlier curve takes it)" disabled={i === 0} onClick={() => move(i, -1)}>
                    <Arrow up />
                  </button>
                  <button className="ib" aria-label={`Move entry ${i + 1} down`} title="Move down (a later curve takes it)" disabled={i === rows.entries.length - 1} onClick={() => move(i, 1)}>
                    <Arrow up={false} />
                  </button>
                  <RemoveButton what={`entry ${i + 1}`} title={oneEntry ? needs : "Remove this entry"} disabled={oneEntry} onClick={() => write({ props: rows.props, entries: rows.entries.filter((_, j) => j !== i) })} />
                </td>
              </EntryRows>
            ))}
          </tbody>
        </table>
      </div>
      {problem && problem.entry === null && <Problem inline>{problem.text}</Problem>}
      <div className="cycle-add">
        <button onClick={() => write({ props: rows.props, entries: [...rows.entries, { ...rows.entries[rows.entries.length - 1] }] })} title="A copy of the last entry, for one more curve">
          + Entry
        </button>
        <select
          aria-label="Add a property to every entry"
          value={adding}
          onChange={(e) => {
            setAdding("");
            if (e.target.value) addProperty(e.target.value);
          }}
        >
          <option value="">+ Property</option>
          {missing.map((x) => (
            <option key={x.prop} value={x.prop}>
              {x.prop}
            </option>
          ))}
        </select>
      </div>
      {was && (
        <Note inline>
          Written as a list of {was.n} entr{was.n === 1 ? "y" : "ies"} (was: <code>{was.text}</code>)
        </Note>
      )}
    </div>
  );
}

/** An entry's row, and the line under it saying why matplotlib refused one of its values. */
function EntryRows({ i, n, problem, span, children }: { i: number; n: number; problem: { text: string } | null; span: number; children: React.ReactNode }) {
  return (
    <>
      <tr className="cycle-entry" aria-label={`Entry ${i + 1} of ${n}`}>
        <th scope="row" className="cycle-n">
          {i + 1}
        </th>
        {children}
      </tr>
      {problem && (
        <tr className="cycle-problem">
          <td colSpan={span}>
            <Problem inline>{problem.text}</Problem>
          </td>
        </tr>
      )}
    </>
  );
}
