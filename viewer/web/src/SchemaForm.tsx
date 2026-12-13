// SchemaForm: a form drawn from a JSON Schema (draft 2020-12), the Styles form's fields taken out so
// any form of settings uses the same ones (plan 30 step 0c): the Styles form's LBD choices and fixed
// scales, and a plugin's parameters and settings (`30-implementation.md` §0.5). What each schema
// node is drawn as, and LBD's own keywords (`x-lbd-kind: range | point | file`,
// `x-lbd-unit-from`), is in schemaFields.ts.
//
// The value a form edits holds only what was set: an empty field takes the value below it (a
// layer's in the Styles form, the schema's `default` in SchemaForm), shown as a grey placeholder or
// as the first choice. Numbers are typed freely and applied when you leave the field or press
// Enter, and only when they are numbers in the field's range: otherwise the field says why and
// nothing is stored. A file field is a typed path with a Choose… button beside it (the system's
// file dialog, starting in your folders; plan 30 leftover #17).

import { useId, useState } from "react";
import type { ReactNode } from "react";

import { api } from "./api";

import { Icon } from "./icons";
import type { SchemaNode } from "./jsonTools";
import { fieldOf, fieldValueText, jsonValue, numberProblem, pairValue, rangeText, shownFields, shownValue } from "./schemaFields.ts";
import type { Field } from "./schemaFields.ts";
import { titleOf } from "./styleLayers.ts";
import type { Json, JsonObject } from "./styleLayers.ts";
import { RemoveButton } from "./ui/buttons";
import { FoldMark } from "./ui/Fold";
import { useToast } from "./toast";

export { numberProblem, rangeText, shownValue };

/** The lists a text field may offer (`x-choices` in a schema: "cmap", "marker"), from the server
 * (/api/editor/words); drawn once per form by `ChoiceLists`. */
export interface ChoiceListsValue {
  cmaps: string[];
  markers: string[];
}

// ---- the form ---------------------------------------------------------------------------------

/**
 * A form for an object schema: one field per property, a group (that folds) per object property.
 * `value` holds what is set; `onChange` gets the new value (a field emptied is left out).
 * `unitOf(name)`: the unit a number with `x-lbd-unit-from: <name>` is in (shown beside it).
 */
export function SchemaForm({ schema, value, onChange, unitOf, lists = null, label = "set", afterFirst, inMore }: { schema: SchemaNode; value: JsonObject; onChange: (v: JsonObject) => void; unitOf?: (name: string) => string | undefined; lists?: ChoiceListsValue | null; label?: string; /** shown below the first field */ afterFirst?: ReactNode; /** shown first under More settings */ inMore?: ReactNode }) {
  const defs = schema.$defs ?? {};
  const root = fieldOf(schema, defs);
  return (
    <div className="style-form schema-form">
      <div className="style-form-body">
        {root.kind === "group" ? (
          <SchemaFields node={root.node} defs={defs} value={value} onChange={(v) => onChange(v ?? {})} path={[]} depth={0} unitOf={unitOf} lists={lists} label={label} afterFirst={afterFirst} inMore={inMore} />
        ) : (
          <p className="error-text small" role="alert">
            This form can't be shown: its schema is not an object with properties ({root.why || `it is a ${root.kind}`}).
          </p>
        )}
      </div>
      <ChoiceLists lists={lists} />
    </div>
  );
}

interface FieldsProps {
  node: SchemaNode;
  defs: Record<string, SchemaNode>;
  value: JsonObject | undefined;
  onChange: (v: JsonObject | undefined) => void;
  path: string[];
  depth: number;
  unitOf?: (name: string) => string | undefined;
  lists: ChoiceListsValue | null;
  label: string;
  afterFirst?: ReactNode;
  inMore?: ReactNode;
}

/** The fields of an object node, in the schema's order. */
function SchemaFields({ node, defs, value, onChange, path, depth, unitOf, lists, label, afterFirst, inMore }: FieldsProps) {
  const set = (key: string, v: Json | undefined) => {
    const next: JsonObject = { ...(value ?? {}) };
    if (v === undefined) delete next[key];
    else next[key] = v;
    onChange(Object.keys(next).length ? next : undefined);
  };
  const { plain, more } = shownFields(node, value);
  const [open, setOpen] = useState(false);
  const one = (key: string) => {
        const raw = node.properties![key];
        const field = fieldOf(raw, defs);
        const title = typeof field.node.title === "string" ? field.node.title : titleOf(key);
        const description = String(field.node.description ?? "");
        const p = [...path, key];
        const mine = value?.[key];
        if (field.kind === "group") {
          const inner = mine && typeof mine === "object" && !Array.isArray(mine) ? (mine as JsonObject) : undefined;
          return (
            <SchemaGroup key={key} title={title} sampleKey={p.join(".")} depth={depth} badge={inner ? Object.keys(inner).length : 0} help={description}>
              {() => <SchemaFields node={field.node} defs={defs} value={inner} onChange={(v) => set(key, v)} path={p} depth={depth + 1} unitOf={unitOf} lists={lists} label={label} />}
            </SchemaGroup>
          );
        }
        return <SchemaFieldRow key={key} field={field} defs={defs} title={title} description={description} path={p} value={mine} onChange={(v) => set(key, v)} unitOf={unitOf} lists={lists} label={label} />;
  };
  // the fields a schema marks x-lbd-advanced are folded; what differs from the default among them is counted
  const set_ = more.filter((key) => value?.[key] !== undefined && JSON.stringify(value[key]) !== JSON.stringify(node.properties![key].default)).length;
  return (
    <>
      {plain.slice(0, 1).map(one)}
      {afterFirst}
      {plain.slice(1).map(one)}
      {(more.length > 0 || !!inMore) && (
        <details className="schema-more" open={open} onToggle={(e) => setOpen(e.currentTarget.open)}>
          <summary>
            <FoldMark open={open} /> More settings{set_ ? <span className="badge accent">{set_} set</span> : null}
          </summary>
          {open && inMore}
          {open && more.map(one)}
        </details>
      )}
    </>
  );
}

/** One field of SchemaForm: its name, its input, where its value comes from (set here, or the
 * default), and its description. */
function SchemaFieldRow({ field, defs, title, description, path, value, onChange, unitOf, lists, label }: { field: Field; defs: Record<string, SchemaNode>; title: string; description: string; path: string[]; value: Json | undefined; onChange: (v: Json | undefined) => void; unitOf?: (name: string) => string | undefined; lists: ChoiceListsValue | null; label: string }) {
  const id = `schema-${path.join("-")}-${useId()}`;
  const fallback = field.node.default as Json | undefined;
  const set = value !== undefined;
  return (
    <div className={`style-field${set ? " is-changed" : ""}`} data-field={path.join(".")} data-kind={field.kind}>
      <label className="style-field-name" htmlFor={field.kind === "range" || field.kind === "point" || field.kind === "list" ? undefined : id} title={description || undefined}>
        {title}
      </label>
      <span className="style-field-control">
        <SchemaControl id={id} field={field} defs={defs} label={title} value={value} below={fallback === undefined ? "not set" : fieldValueText(field, fallback)} placeholder={fallback === undefined ? "" : shownValue(fallback)} belowValue={fallback} effective={set ? value : fallback} onChange={onChange} unit={field.unitFrom && unitOf ? unitOf(field.unitFrom) : undefined} lists={lists} />
      </span>
      {set && <ResetMark fallback={fallback} label={label} onReset={() => onChange(undefined)} />}
      {field.kind === "json" && <small className="muted style-field-help">Written as JSON: {field.why}.</small>}
      {description && <small className="muted style-field-help">{description}</small>}
    </div>
  );
}

/** A field of SchemaForm that is set: a small mark that takes the default again. A field not set
 * has none: its placeholder (or first choice) already shows the default, and in a plugin's form
 * there is no other layer a value could come from (P-2: the Styles page's chips took the room). */
function ResetMark({ fallback, label, onReset }: { fallback: Json | undefined; label: string; onReset: () => void }) {
  const back = fallback === undefined ? "not set" : `the default, ${shownValue(fallback)}`;
  return (
    <button type="button" className="src-chip changed schema-reset" title={`Set by ${label}; click to take ${back} again`} aria-label={`Take ${back} again`} onClick={onReset}>
      <Icon name="reset" />
    </button>
  );
}

/** A group of a form: rendered only while open (a few hundred settings stay cheap); `forceOpen`
 * while searching. `sampleKey` names the group (the Styles page shows its sample figure). */
export function SchemaGroup({ title, sampleKey, depth, defaultOpen = false, forceOpen = false, badge = 0, help, children }: { title: string; sampleKey: string; depth: number; defaultOpen?: boolean; forceOpen?: boolean; badge?: number; help?: string; children: () => React.ReactNode }) {
  const [open, setOpen] = useState(defaultOpen);
  const shown = open || forceOpen;
  return (
    <details className={`style-group depth-${depth}`} data-group={sampleKey} data-title={title} open={shown} onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary title={help}>
        <FoldMark open={shown} />
        {title}
        {badge > 0 && <span className="badge accent">{badge} changed</span>}
      </summary>
      <div className="style-group-body">{shown && children()}</div>
    </details>
  );
}

/** A setting's state from what is saved and what the form holds now (undefined: not set): "below" (a
 * layer below gives its value), "set" (saved here) or "unsaved" (changed or removed, not saved yet). */
export type RowState = "below" | "set" | "unsaved";
export function rowState(now: Json | undefined, saved: Json | undefined): RowState {
  if (JSON.stringify(now) !== JSON.stringify(saved)) return "unsaved";
  return now === undefined ? "below" : "set";
}

/** The mark at the end of a style setting's row (Styles page, Figure's Style section and All style
 * settings): where its value comes from, when a layer below gives it; a button that removes it, when
 * it is saved here; a back arrow, while a change isn't saved, its tooltip saying what was. The bar
 * left of the row (`row-set`, `row-unsaved` in styles.css) shows the same state.
 * `what`: the setting's name; `label`: whose settings these are ("this preset", "this file"). */
export function RowMark({ what, now, saved, below, belowFrom, label, text, onRemove, onBack }: {
  what: string;
  now: Json | undefined;
  saved: Json | undefined;
  below: Json | undefined;
  belowFrom: string;
  label: string;
  text: (v: Json | undefined) => string;
  onRemove: () => void;
  onBack: () => void;
}) {
  const state = rowState(now, saved);
  const from = belowFrom || "matplotlib";
  if (state === "below")
    return (
      <span className="row-mark">
        <span className="row-src">{from}</span>
      </span>
    );
  if (state === "set")
    return (
      <span className="row-mark">
        <button type="button" className="row-remove" title={`Set by ${label}. Remove it from ${label}: uses ${from}, ${text(below)}`} aria-label={`Remove ${what} from ${label}`} onClick={onRemove}>
          <Icon name="close" />
        </button>
      </span>
    );
  const was = saved === undefined ? `not set (${from}: ${text(below)})` : text(saved);
  const words =
    now === undefined
      ? `Not saved: removed from ${label}, was ${text(saved)}`
      : JSON.stringify(now) === JSON.stringify(below)
        ? `Not saved: same as ${from}, so not kept when saved`
        : `Not saved, was ${was}`;
  return (
    <span className="row-mark">
      <button type="button" className="row-back" title={`${words}. Click: back to ${was}`} aria-label={`${what}: back to ${was}`} onClick={onBack}>
        ↶
      </button>
    </span>
  );
}

/** The colour map and marker lists the text fields offer (`list=`), once per form. */
export function ChoiceLists({ lists }: { lists: ChoiceListsValue | null }) {
  if (!lists) return null;
  return (
    <>
      <datalist id="style-form-cmap">
        {lists.cmaps.map((c) => (
          <option key={c} value={c} />
        ))}
      </datalist>
      <datalist id="style-form-marker">
        {lists.markers.map((c) => (
          <option key={c} value={c} />
        ))}
      </datalist>
    </>
  );
}

// ---- one field's input ------------------------------------------------------------------------

/**
 * The input of one field, by its kind (schemaFields.ts `fieldOf`). `value`: what is set here
 * (undefined: nothing, the value below is taken; null: automatic); `below`: what an empty field
 * takes, in words (a choice's first option; also the placeholder unless `placeholder` is given); `belowValue` the same as a value (a
 * range's or point's placeholders); `effective`: the value drawn (whether "auto" is ticked).
 * A nullable field that isn't a choice has an "auto" box (null: LBD, or the plugin, chooses).
 */
export function SchemaControl({ field, defs = {}, label, value, below, placeholder = below, belowValue, effective, onChange, unit, lists = null, id }: { field: Field; defs?: Record<string, SchemaNode>; label: string; value: Json | undefined; below: string; placeholder?: string; belowValue?: Json; effective?: Json; onChange: (v: Json | undefined) => void; unit?: string; lists?: ChoiceListsValue | null; id?: string }) {
  const node = field.node;
  let control: React.ReactNode;
  // a plugin's form: the default is simply the one chosen (choosing it again sets nothing); the
  // Styles form has no default of its own: "Not set" takes the layer below's
  const plain = belowValue !== undefined && belowValue !== null;
  const notSet = plain ? null : <option value="">{below === "not set" ? "Not set" : `Not set · ${below}`}</option>;
  const chosen = (v: Json) => onChange(plain && JSON.stringify(v) === JSON.stringify(belowValue) ? undefined : v);
  const now = value === undefined && plain ? belowValue : value;
  if (field.kind === "bool") {
    control = (
      <select id={id} aria-label={id ? undefined : label} value={now === undefined ? "" : String(now)} onChange={(e) => (e.target.value === "" ? onChange(undefined) : chosen(e.target.value === "true"))}>
        {notSet}
        <option value="true">yes</option>
        <option value="false">no</option>
      </select>
    );
  } else if (field.kind === "choice") {
    const texts = field.choices.map((c) => String(c));
    control = (
      <select id={id} aria-label={id ? undefined : label} value={now === undefined ? "" : now === null ? "__auto" : String(now)} onChange={(e) => (e.target.value === "" ? onChange(undefined) : e.target.value === "__auto" ? onChange(null) : chosen(field.choices[texts.indexOf(e.target.value)]))}>
        {notSet}
        {field.nullable && <option value="__auto">automatic</option>}
        {texts.map((o, i) => (
          <option key={o} value={o}>
            {field.labels[i] ?? o}
          </option>
        ))}
      </select>
    );
  } else if (field.kind === "number") {
    control = <NumberInput id={id} title={label} node={node} value={value === null ? undefined : (value as number | undefined)} placeholder={placeholder} onChange={onChange} auto={value === null} />;
  } else if (field.kind === "file") {
    control = <FileInput id={id} label={label} value={value} placeholder={value === null ? "automatic" : placeholder || "a file's path"} onChange={onChange} />;
  } else if (field.kind === "text") {
    const list = node["x-choices"] === "cmap" && lists?.cmaps ? "style-form-cmap" : node["x-choices"] === "marker" && lists?.markers ? "style-form-marker" : undefined;
    control = (
      <input
        id={id}
        aria-label={id ? undefined : label}
        list={list}
        value={value === undefined || value === null ? "" : String(value)}
        placeholder={value === null ? "automatic" : placeholder}
        onChange={(e) => onChange(e.target.value === "" ? undefined : e.target.value)}
      />
    );
  } else if (field.kind === "range" || field.kind === "point") {
    const shown = Array.isArray(value) ? (value as Json[]) : undefined;
    const under = Array.isArray(belowValue) ? (belowValue as Json[]) : [];
    control = (
      <PairInput
        title={label}
        names={field.names}
        items={field.parts}
        value={shown?.every((x) => typeof x === "number") ? (shown as number[]) : undefined}
        placeholders={field.names.map((_, i) => (under[i] === undefined ? "" : shownValue(under[i])))}
        onChange={onChange}
      />
    );
  } else if (field.kind === "list") {
    control = <ListInput field={field} defs={defs} label={label} value={Array.isArray(value) ? (value as Json[]) : undefined} below={Array.isArray(belowValue) ? (belowValue as Json[]) : undefined} onChange={onChange} lists={lists} />;
  } else if (field.kind === "group") {
    const inner = value && typeof value === "object" && !Array.isArray(value) ? (value as JsonObject) : undefined;
    control = (
      <span className="schema-group-inline">
        <SchemaFields node={node} defs={defs} value={inner} onChange={onChange} path={[label]} depth={1} lists={lists} label="set" />
      </span>
    );
  } else {
    control = (
      <TextInput
        id={id}
        title={label}
        value={value === undefined ? "" : JSON.stringify(value)}
        placeholder={placeholder}
        problem={(t) => {
          const r = jsonValue(t);
          return "problem" in r ? r.problem : null;
        }}
        onChange={(t) => {
          if (t === undefined) return onChange(undefined);
          const r = jsonValue(t);
          if ("value" in r) onChange(r.value);
        }}
      />
    );
  }
  return (
    <>
      {control}
      {unit && (field.kind === "number" || field.kind === "range" || field.kind === "point") && <span className="muted small schema-unit">{unit}</span>}
      {field.nullable && field.kind !== "bool" && field.kind !== "choice" && (
        <label className="check auto" title="Automatic: LBD chooses">
          <input type="checkbox" checked={(effective === undefined ? value : effective) === null} onChange={(e) => onChange(e.target.checked ? null : undefined)} />
          auto
        </label>
      )}
    </>
  );
}

/** A file's path (`x-lbd-kind: file`): typed, or chosen with Choose… in the system's file dialog,
 * which starts in your first folder. Where there is no dialog, it says so and the path is typed. */
function FileInput({ id, label, value, placeholder, onChange }: { id?: string; label: string; value: Json | undefined; placeholder: string; onChange: (v: Json | undefined) => void }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const choose = async () => {
    setBusy(true);
    try {
      const { path } = await api.pluginPickSettingFile();
      if (path) onChange(path);
    } catch (e) {
      toast(`No file was chosen: ${e instanceof Error ? e.message : String(e)}. Type or paste the file's path instead.`, "error");
    } finally {
      setBusy(false);
    }
  };
  return (
    <span className="schema-file">
      <input id={id} aria-label={id ? undefined : label} value={value === undefined || value === null ? "" : String(value)} placeholder={placeholder} onChange={(e) => onChange(e.target.value === "" ? undefined : e.target.value)} />
      <button type="button" onClick={() => void choose()} disabled={busy} aria-label={`Choose a file for ${label}`} title="Choose the file in the system's dialog, starting in your folders">
        Choose…
      </button>
    </span>
  );
}

/** A list of values of one kind: each item its own input and a remove button; + Add appends the
 * item's default. An empty list here takes the value below. */
function ListInput({ field, defs, label, value, below, onChange, lists }: { field: Field; defs: Record<string, SchemaNode>; label: string; value: Json[] | undefined; below: Json[] | undefined; onChange: (v: Json | undefined) => void; lists: ChoiceListsValue | null }) {
  const item = fieldOf(field.item ?? {}, defs);
  const items = value ?? [];
  const put = (next: Json[]) => onChange(next.length ? next : undefined);
  return (
    <span className="style-pair schema-list" role="list" aria-label={label}>
      {value === undefined && below !== undefined && <span className="muted small">{below.length ? shownValue(below) : "empty"}</span>}
      {items.map((v, i) => (
        <span key={i} className="style-pair-item" role="listitem">
          <SchemaControl field={item} defs={defs} label={`${label} ${i + 1}`} value={v} below="" onChange={(x) => put(items.map((y, j) => (j === i ? (x === undefined ? itemDefault(item) : x) : y)))} lists={lists} />
          <RemoveButton what={`${label} ${i + 1}`} onClick={() => put(items.filter((_, j) => j !== i))} />
        </span>
      ))}
      <button type="button" onClick={() => put([...(value ?? below ?? []), itemDefault(item)])}>
        + Add
      </button>
    </span>
  );
}

/** A new list item's value: its default, else the plainest value of its kind. */
export function itemDefault(field: Field): Json {
  if (field.node.default !== undefined) return field.node.default as Json;
  if (field.nullable) return null;
  switch (field.kind) {
    case "bool":
      return false;
    case "choice":
      return field.choices[0] ?? null;
    case "number":
      return typeof field.node.minimum === "number" ? field.node.minimum : 0;
    case "text":
    case "file":
      return "";
    case "range":
    case "point":
      return [0, 0];
    case "list":
      return [];
    case "group":
      return {};
    default:
      return null;
  }
}

// ---- inputs (the Styles form, the Figure page's Style section, the cycle's table) -------------------

/** A text typed freely as a draft and applied when you leave the field or press Enter; empty takes
 * the value below (undefined); Esc puts the value back. `problem`: why the text can't be applied
 * (the field is marked, says why, and nothing is sent). */
export function TextInput({ title, value, placeholder, onChange, id, list, problem }: { title: string; value: string; placeholder: string; onChange: (v: string | undefined) => void; id?: string; list?: string; problem?: (t: string) => string | null }) {
  const [draft, setDraft] = useState<string | null>(null);
  const why = draft !== null && draft.trim() !== "" && problem ? problem(draft) : null;
  const commit = () => {
    if (draft === null || why) return;
    setDraft(null);
    const next = draft.trim() === "" ? undefined : draft.trim();
    if (next !== (value === "" ? undefined : value)) onChange(next);
  };
  return (
    <input
      id={id}
      aria-label={id ? undefined : title}
      list={list}
      className={why ? "bad" : undefined}
      aria-invalid={why ? true : undefined}
      title={why ?? undefined}
      value={draft ?? value}
      placeholder={placeholder}
      onChange={(e) => setDraft(e.target.value)}
      onBlur={commit}
      onKeyDown={(e) => {
        if (e.key === "Enter") commit();
        else if (e.key === "Escape" && draft !== null) {
          e.stopPropagation();
          setDraft(null);
        }
      }}
    />
  );
}

/** A number (plan 21.5k): typed freely as a draft and applied when you leave the field or press
 * Enter (one step to undo; the arrow keys of a number field apply at once), and only when it is a
 * number in the setting's range: otherwise the field is marked, says the range, and nothing is
 * sent. Empty takes the value below; Esc puts the value back. */
export function NumberInput({ title, node, value, placeholder, onChange, auto, id, spin }: { title: string; node: SchemaNode | undefined; value: number | undefined; placeholder: string; onChange: (v: Json | undefined) => void; auto?: boolean; id?: string; spin?: boolean }) {
  const [draft, setDraft] = useState<string | null>(null);
  const shownText = draft ?? (value === undefined ? "" : String(value));
  const problem = draft !== null && draft.trim() !== "" ? numberProblem(node, draft) : null;
  const commit = () => {
    if (draft === null || problem) return;              // nothing typed, or kept and marked
    setDraft(null);
    const next = draft.trim() === "" ? undefined : Number(draft);
    if (next !== value) onChange(next);
  };
  return (
    <>
    <input
      id={id}
      aria-label={id ? undefined : title}
      type={spin ? "number" : "text"}
      inputMode="decimal"
      className={problem ? "bad" : undefined}
      aria-invalid={problem ? true : undefined}
      title={problem ?? (rangeText(node) || undefined)}
      value={shownText}
      placeholder={auto ? "automatic" : placeholder}
      onChange={(e) => setDraft(e.target.value)}
      onBlur={commit}
      onKeyDown={(e) => {
        if (e.key === "Enter") commit();
        else if (e.key === "Escape" && draft !== null) {
          e.stopPropagation();                            // only the field, not the window around it
          setDraft(null);
        }
      }}
      onKeyUp={(e) => spin && (e.key === "ArrowUp" || e.key === "ArrowDown") && commit()}
    />
      {problem && <NotUsed why={problem} />}
    </>
  );
}

/** Below a field: why what was typed isn't used (F-3214: a red border alone said nothing). */
function NotUsed({ why }: { why: string }) {
  return (
    <small className="error-text field-why" role="alert">
      {why}. Not used.
    </small>
  );
}

/** A fixed number of numbers (a range: from, to; a point: across, up): applied when you leave the
 * fields or press Enter, once every one is a number in its range; all empty takes the value below. */
export function PairInput({ title, names, items, value, placeholders, onChange }: { title: string; names: string[]; items: SchemaNode[]; value: number[] | undefined; placeholders: string[]; onChange: (v: Json | undefined) => void }) {
  const [draft, setDraft] = useState<string[] | null>(null);
  const texts = draft ?? names.map((_, i) => (value && value[i] !== undefined ? String(value[i]) : ""));
  const read = pairValue(texts, items, names);
  const problems = "problems" in read ? read.problems : names.map(() => null);
  const commit = () => {
    if (draft === null) return;
    if ("empty" in read) {
      setDraft(null);
      onChange(undefined);
    } else if ("value" in read) {
      setDraft(null);
      onChange(read.value);
    }                                                  // otherwise: kept, marked, nothing sent
  };
  return (
    <span className="style-pair" onBlur={(e) => !e.currentTarget.contains(e.relatedTarget as Node | null) && commit()}>
      {names.map((name, i) => {
        const why = problems[i];
        return (
          <label key={name} className="style-pair-item">
            {name}
            <input
              aria-label={`${title} ${name}`}
              type="number"
              step={0.01}
              inputMode="decimal"
              className={draft !== null && why ? "bad" : undefined}
              title={draft !== null && why ? why : rangeText(items[i])}
              value={texts[i]}
              placeholder={placeholders[i]}
              onChange={(e) => setDraft(texts.map((t, j) => (j === i ? e.target.value : t)))}
              onKeyDown={(e) => e.key === "Enter" && commit()}
              onKeyUp={(e) => (e.key === "ArrowUp" || e.key === "ArrowDown") && commit()}   // a nudge applies at once
            />
          </label>
        );
      })}
      {draft !== null && problems.some((w) => w) && <NotUsed why={problems.find((w) => w)!} />}
    </span>
  );
}
