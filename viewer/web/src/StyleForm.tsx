// The style form shared by the Styles page and the Figure page's "All style settings…" window
// (plan 20.21a, b, f; 20a §7.3, §11.10). Generated from the style's JSON schema, folded by
// matplotlib's object tree (figure → font, axes → frame, ticks, legend …).
//
// It shows the value of every setting and where it comes from (the layers: built-in, preset or
// the style saved in the file, the file's own changes) and edits only the top layer, `changes`:
// - an empty field takes the layers below ("from preset"); its value shows as a grey placeholder;
// - "automatic" is a value of its own (null), for settings that have one;
// - "Only changed" lists what `changes` sets; the search box keeps the settings that match.

import { useMemo, useState } from "react";

import { countSet, getAt, matches, setAt, sourceOf, swatch, titleOf } from "./styleLayers";
import type { Json, JsonObject, Layer, Source } from "./styleLayers";
import type { SchemaNode } from "./jsonTools";

/** Lists the form offers (from the server: /api/editor/words). */
export interface StyleLists {
  cmaps: string[];
  markers: string[];
  prefixes: string[];
  rcparams: string[];
}

interface Props {
  schema: SchemaNode;
  /** The layers below the changes, lowest first (e.g. built-in, preset, file). */
  layers: Layer[];
  changes: JsonObject;
  onChange: (changes: JsonObject) => void;
  lists: StyleLists | null;
  /** What "changed" is called here (e.g. "this file", "this preset"). */
  changedLabel?: string;
  /** Where a refused matplotlib setting's reason shows (F-1710): the Styles page's preview, or the figure. */
  refusedSays?: string;
}

// ---- the schema as a tree of items ----------------------------------------------------------

type Item =
  | { kind: "group"; key: string; path: string[]; title: string; description: string; children: Item[] }
  | { kind: "leaf"; key: string; path: string[]; fallback?: string[]; title: string; description: string; node: SchemaNode }
  | { kind: "list"; key: string; path: string[]; title: string; description: string; node: SchemaNode }
  | { kind: "quantities"; key: string; path: string[]; title: string; description: string; node: SchemaNode }
  | { kind: "rcparams"; key: string; path: string[]; title: string; description: string };

const SKIP = new Set(["lbd_style", "name"]);

function deref(node: SchemaNode | undefined, defs: Record<string, SchemaNode>): SchemaNode {
  if (!node) return {};
  if (node.$ref) return { ...defs[node.$ref.split("/").pop()!], description: node.description ?? defs[node.$ref.split("/").pop()!]?.description };
  const ref = node.anyOf?.find((x) => x.$ref)?.$ref;
  if (ref) return { ...defs[ref.split("/").pop()!], description: node.description };
  return node;
}

/** The non-null part of a nullable node, and whether null (automatic) is allowed. */
function primitive(node: SchemaNode): { base: SchemaNode; nullable: boolean } {
  if (node.anyOf) {
    const base = node.anyOf.find((x) => x.type !== "null") ?? {};
    return { base: { ...base, description: node.description, title: node.title }, nullable: node.anyOf.some((x) => x.type === "null") };
  }
  return { base: node, nullable: false };
}

function itemsOf(node: SchemaNode, defs: Record<string, SchemaNode>, path: string[], fallback?: string[]): Item[] {
  const out: Item[] = [];
  for (const [key, raw] of Object.entries(node.properties ?? {})) {
    if (!path.length && SKIP.has(key)) continue;
    const p = [...path, key];
    const fb = fallback ? [...fallback, key] : undefined;
    const n = deref(raw, defs);
    const title = titleOf(key);
    const description = String(raw.description ?? n.description ?? "");
    if (raw["x-partial-of"]) {
      // xaxis / yaxis: the shared axis' settings, each falling back on it (`axis`)
      const of = defs[String(raw["x-partial-of"])] ?? {};
      out.push({ kind: "group", key, path: p, title, description, children: itemsOf(of, defs, p, [...path, "axis"]) });
    } else if (n.properties) {
      out.push({ kind: "group", key, path: p, title, description, children: itemsOf(n, defs, p, fb) });
    } else if (typeof n.additionalProperties === "object" && n.additionalProperties) {
      // a map of records (a fixed scale per quantity): a table, a column per field
      out.push({ kind: "quantities", key, path: p, title, description, node: deref(n.additionalProperties as SchemaNode, defs) });
    } else if (n.type === "object") {
      // a map of free values (matplotlib's settings by name)
      out.push({ kind: "rcparams", key, path: p, title, description });
    } else if (n.type === "array" || raw["x-list-of"]) {
      out.push({ kind: "list", key, path: p, title, description, node: n });
    } else {
      out.push({ kind: "leaf", key, path: p, fallback: fb, title, description, node: raw });
    }
  }
  return out;
}

/** The items to show: those matching the search (a group's title matching shows all of it), and
 * with "Only changed" those set in the changes. */
function shown(items: Item[], query: string, onlyChanged: boolean, changes: JsonObject, parentMatch = false): Item[] {
  const out: Item[] = [];
  for (const it of items) {
    const hit = parentMatch || matches(query, it.path, it.title, it.description);
    const changed = getAt(changes, it.path) !== undefined;
    if (it.kind === "group") {
      const children = shown(it.children, query, onlyChanged, changes, hit && !!query.trim());
      if (children.length) out.push({ ...it, children });
    } else if (hit && (!onlyChanged || changed)) {
      out.push(it);
    }
  }
  return out;
}

// ---- the form -------------------------------------------------------------------------------

export function StyleForm({ schema, layers, changes, onChange, lists, changedLabel = "changed", refusedSays = "the figure says why" }: Props) {
  const [query, setQuery] = useState("");
  const [onlyChanged, setOnlyChanged] = useState(false);
  const defs = schema.$defs ?? {};
  const all = useMemo(() => itemsOf(schema, defs, []), [schema]);   // eslint-disable-line react-hooks/exhaustive-deps
  const items = shown(all, query, onlyChanged, changes);
  const n = countSet(Object.fromEntries(Object.entries(changes).filter(([k]) => !SKIP.has(k))) as JsonObject);
  const cycle = (sourceOf(layers, changes, ["figure", "axes", "colors"]).value as string[] | undefined) ?? [];
  const ctx: Ctx = { layers, changes, set: (path, v) => onChange(setAt(changes, path, v)), lists, cycle, changedLabel, refusedSays, defs };
  const searching = !!query.trim() || onlyChanged;
  return (
    <div className="style-form">
      <div className="style-form-bar">
        <input type="search" placeholder="Search settings (e.g. tick, legend, font)" aria-label="Search settings" value={query} onChange={(e) => setQuery(e.target.value)} />
        <label className="check">
          <input type="checkbox" checked={onlyChanged} onChange={(e) => setOnlyChanged(e.target.checked)} />
          Only changed{n ? ` (${n})` : ""}
        </label>
      </div>
      <div className="style-form-body">
        {items.length === 0 && <p className="muted small">{onlyChanged && !n ? `Nothing ${changedLabel === "changed" ? "changed" : `set by ${changedLabel}`} yet.` : "No setting matches."}</p>}
        {items.map((it) => (
          <ItemView key={it.key} item={it} ctx={ctx} depth={0} open={searching} />
        ))}
      </div>
    </div>
  );
}

interface Ctx {
  layers: Layer[];
  changes: JsonObject;
  set: (path: string[], v: Json | undefined) => void;
  lists: StyleLists | null;
  cycle: string[];
  changedLabel: string;
  refusedSays: string;
  defs: Record<string, SchemaNode>;
}

function ItemView({ item, ctx, depth, open }: { item: Item; ctx: Ctx; depth: number; open: boolean }) {
  if (item.kind === "group") {
    const n = countSet(getAt(ctx.changes, item.path));
    return (
      <details className={`style-group depth-${depth}`} open={open || depth < 1}>
        <summary title={item.description}>
          {item.title}
          {n > 0 && <span className="badge accent">{n} changed</span>}
        </summary>
        <div className="style-group-body">
          {item.children.map((c) => (
            <ItemView key={c.key} item={c} ctx={ctx} depth={depth + 1} open={open} />
          ))}
        </div>
      </details>
    );
  }
  if (item.kind === "leaf") return <LeafField item={item} ctx={ctx} />;
  if (item.kind === "list") return <ListField item={item} ctx={ctx} />;
  if (item.kind === "quantities") return <QuantitiesField item={item} ctx={ctx} />;
  return <RcParamsField item={item} ctx={ctx} />;
}

/** "from preset: 120" — a value below the changes, for placeholders and the first option. */
function shownValue(v: Json | undefined): string {
  if (v === undefined) return "";
  if (v === null) return "automatic";
  if (typeof v === "boolean") return v ? "yes" : "no";
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
}

function SourceChip({ src, onReset, label }: { src: Source; onReset: () => void; label: string }) {
  if (src.from === "changed") {
    return (
      <button className="src-chip changed" title={`Set by ${label}; click to take the value below again (${src.inheritedFrom || "built-in"}: ${shownValue(src.inherited)})`} onClick={onReset}>
        {label} ↺
      </button>
    );
  }
  return <span className="src-chip">{src.from || "built-in"}</span>;
}

function LeafField({ item, ctx }: { item: Extract<Item, { kind: "leaf" }>; ctx: Ctx }) {
  const src = sourceOf(ctx.layers, ctx.changes, item.path, item.fallback);
  const { base, nullable } = primitive(item.node);
  const mine = getAt(ctx.changes, item.path);
  const set = (v: Json | undefined) => ctx.set(item.path, v);
  const below = `${src.inheritedFrom || "built-in"}: ${shownValue(src.inherited)}`;
  const kind = String(base["x-choices"] ?? "");
  let control: React.ReactNode;
  if (base.type === "boolean") {
    control = (
      <select aria-label={item.title} value={mine === undefined ? "" : String(mine)} onChange={(e) => set(e.target.value === "" ? undefined : e.target.value === "true")}>
        <option value="">{`(${below})`}</option>
        <option value="true">yes</option>
        <option value="false">no</option>
      </select>
    );
  } else if (base.enum) {
    control = (
      <select aria-label={item.title} value={mine === undefined ? "" : mine === null ? "__auto" : String(mine)} onChange={(e) => set(e.target.value === "" ? undefined : e.target.value === "__auto" ? null : e.target.value)}>
        <option value="">{`(${below})`}</option>
        {nullable && <option value="__auto">automatic</option>}
        {(base.enum as unknown[]).map((o) => (
          <option key={String(o)} value={String(o)}>
            {String(o)}
          </option>
        ))}
      </select>
    );
  } else if (base.type === "array" && Array.isArray(base.prefixItems)) {
    const names = (item.node["x-item-names"] as string[] | undefined) ?? (base.prefixItems as SchemaNode[]).map((_, i) => String(i + 1));
    const under = Array.isArray(src.inherited) ? (src.inherited as Json[]) : [];
    control = (
      <PairInput
        title={item.title}
        names={names}
        items={base.prefixItems as SchemaNode[]}
        value={Array.isArray(mine) ? (mine as number[]) : undefined}
        placeholders={names.map((_, i) => (under[i] === undefined ? (src.inherited === null ? "auto" : "") : String(under[i])))}
        onChange={set}
      />
    );
  } else if (base.type === "number" || base.type === "integer") {
    control = <NumberInput title={item.title} node={base} value={mine === null ? undefined : (mine as number | undefined)} placeholder={shownValue(src.inherited)} onChange={set} auto={mine === null} />;
  } else {
    const list = kind === "cmap" ? ctx.lists?.cmaps : kind === "marker" ? ctx.lists?.markers : undefined;
    const id = list ? `style-form-${kind}` : undefined;
    const sw = kind === "color" ? swatch(String(src.value ?? ""), ctx.cycle) : null;
    control = (
      <span className="style-text">
        {kind === "color" && <span className="swatch" style={{ background: sw ?? "transparent" }} title={sw ? String(src.value) : "not shown"} />}
        <input aria-label={item.title} list={id} value={mine === undefined || mine === null ? "" : String(mine)} placeholder={mine === null ? "automatic" : shownValue(src.inherited)} onChange={(e) => set(e.target.value === "" ? undefined : e.target.value)} />
        {list && (
          <datalist id={id}>
            {list.map((c) => (
              <option key={c} value={c} />
            ))}
          </datalist>
        )}
      </span>
    );
  }
  return (
    <div className={`style-field${src.from === "changed" ? " is-changed" : ""}`}>
      <span className="style-field-name" title={item.description}>
        {item.title}
      </span>
      <span className="style-field-control">
        {control}
        {nullable && base.type !== "boolean" && !base.enum && (
          <label className="check auto" title="Automatic: LBD chooses (e.g. from the font size)">
            <input type="checkbox" checked={src.value === null} onChange={(e) => set(e.target.checked ? null : undefined)} />
            auto
          </label>
        )}
      </span>
      <SourceChip src={src} label={ctx.changedLabel} onReset={() => set(undefined)} />
      {item.description && <small className="muted style-field-help">{item.description}</small>}
    </div>
  );
}

/** A style number (plan 21.5k): typed freely as a draft and applied when you leave the field or
 * press Enter (one step to undo; the arrow keys of a number field apply at once), and only when it
 * is a number in the setting's range: otherwise the field is marked, says the range, and nothing
 * is sent. Empty takes the value below; Esc puts the value back. Used by the style form and the
 * Style section's common settings. */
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
  );
}

/** The range a number setting allows, from its schema node ("From 50 to 2400"), or "". */
export function rangeText(node: SchemaNode | undefined): string {
  if (!node) return "";
  const lo = (node.minimum ?? node.exclusiveMinimum) as number | undefined;
  const hi = (node.maximum ?? node.exclusiveMaximum) as number | undefined;
  if (lo === undefined && hi === undefined) return "";
  const from = lo === undefined ? "" : `${node.exclusiveMinimum !== undefined ? "above" : "from"} ${lo}`;
  const to = hi === undefined ? "" : `${node.exclusiveMaximum !== undefined ? "below" : "to"} ${hi}`;
  const text = [from, to].filter(Boolean).join(" ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** Why the text typed can't be this setting's number (not a number, or outside its range), or null. */
export function numberProblem(node: SchemaNode | undefined, text: string): string | null {
  const t = text.trim();
  const n = Number(t);
  if (t === "" || !Number.isFinite(n)) return "Not a number";
  if (!node) return null;
  if (node.type === "integer" && !Number.isInteger(n)) return "A whole number";
  const outside =
    (typeof node.minimum === "number" && n < node.minimum) ||
    (typeof node.exclusiveMinimum === "number" && n <= node.exclusiveMinimum) ||
    (typeof node.maximum === "number" && n > node.maximum) ||
    (typeof node.exclusiveMaximum === "number" && n >= node.exclusiveMaximum);
  return outside ? `Outside the range: ${rangeText(node).toLowerCase()}` : null;
}

/** A fixed number of numbers (a position: across, up): applied when you leave the fields or press
 * Enter, once every one is a number in its range; all empty takes the value below. */
export function PairInput({ title, names, items, value, placeholders, onChange }: { title: string; names: string[]; items: SchemaNode[]; value: number[] | undefined; placeholders: string[]; onChange: (v: Json | undefined) => void }) {
  const [draft, setDraft] = useState<string[] | null>(null);
  const texts = draft ?? names.map((_, i) => (value && value[i] !== undefined ? String(value[i]) : ""));
  const problems = texts.map((t, i) => (t.trim() === "" ? null : numberProblem(items[i], t)));
  const empty = texts.every((t) => t.trim() === "");
  const missing = !empty && texts.some((t) => t.trim() === "");
  const commit = () => {
    if (draft === null) return;
    if (empty) {
      setDraft(null);
      onChange(undefined);
    } else if (!missing && problems.every((p) => p === null)) {
      setDraft(null);
      onChange(texts.map(Number));
    }                                                  // otherwise: kept, marked, nothing sent
  };
  return (
    <span className="style-pair" onBlur={(e) => !e.currentTarget.contains(e.relatedTarget as Node | null) && commit()}>
      {names.map((name, i) => {
        const why = problems[i] ?? (missing && texts[i].trim() === "" ? `Give ${names.join(" and ")}, or leave all empty` : null);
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
    </span>
  );
}

/** A list: colours as text with a swatch (C1, tab:blue, #rrggbbaa), other lists as numbers or text. */
function ListField({ item, ctx }: { item: Extract<Item, { kind: "list" }>; ctx: Ctx }) {
  const src = sourceOf(ctx.layers, ctx.changes, item.path);
  const value = (Array.isArray(src.value) ? src.value : []) as Json[];
  const itemNode = (item.node.items ?? {}) as SchemaNode;
  const colours = itemNode["x-choices"] === "color" || item.node["x-list-of"] === "color";
  const numbers = itemNode.type === "number" || itemNode.type === "integer";
  const set = (v: Json[]) => ctx.set(item.path, v);
  return (
    <div className={`style-field wide${src.from === "changed" ? " is-changed" : ""}`}>
      <span className="style-field-name" title={item.description}>
        {item.title}
      </span>
      <span className="style-values-list">
        {value.map((x, i) => (
          <span key={i} className="style-values-item">
            {colours && <span className="swatch" style={{ background: swatch(String(x), value as string[]) ?? "transparent" }} />}
            {numbers ? (
              // applied on Enter or leaving, as every number field (F-702); emptied: the number stays (× removes it)
              <NumberInput
                title={`${item.title} ${i + 1}`}
                node={itemNode}
                value={typeof x === "number" ? x : undefined}
                placeholder=""
                onChange={(n) => n !== undefined && set(value.map((y, j) => (j === i ? n : y)))}
              />
            ) : (
              <input aria-label={`${item.title} ${i + 1}`} value={String(x ?? "")} size={colours ? 9 : 6} onChange={(e) => set(value.map((y, j) => (j === i ? e.target.value : y)))} />
            )}
            <button className="icon subtle" aria-label={`Remove ${item.title} ${i + 1}`} disabled={value.length <= ((item.node.minItems as number | undefined) ?? 0)} onClick={() => set(value.filter((_, j) => j !== i))}>
              ×
            </button>
          </span>
        ))}
        <button onClick={() => set([...value, colours ? "#000000" : numbers ? 1 : ""])}>+ Add</button>
      </span>
      <SourceChip src={src} label={ctx.changedLabel} onReset={() => ctx.set(item.path, undefined)} />
      {item.description && <small className="muted style-field-help">{item.description}</small>}
    </div>
  );
}

/** Fixed scales (`quantities`): one row per quantity name. Rows from below can be changed (the
 * changes then hold their own row) but not removed here; names must be new and not empty. */
function QuantitiesField({ item, ctx }: { item: Extract<Item, { kind: "quantities" }>; ctx: Ctx }) {
  const merged: JsonObject = {};
  for (const l of ctx.layers) Object.assign(merged, (getAt(l.value, item.path) as JsonObject | undefined) ?? {});
  const mine = (getAt(ctx.changes, item.path) as JsonObject | undefined) ?? {};
  const names = Array.from(new Set([...Object.keys(merged), ...Object.keys(mine)]));
  const [problem, setProblem] = useState<string | null>(null);
  const cols = Object.entries(item.node.properties ?? {});
  const setCell = (name: string, key: string, v: Json | undefined) => ctx.set([...item.path, name, key], v);
  const rename = (from: string, to: string) => {
    const t = to.trim();
    if (t === from) return setProblem(null);
    if (!t) return setProblem("A fixed scale needs a name (a value's name or label).");
    if (names.includes(t)) return setProblem(`'${t}' is already in the list; change that row instead.`);
    const next: JsonObject = {};
    for (const [k, v] of Object.entries(mine)) next[k === from ? t : k] = v;
    setProblem(null);
    ctx.set(item.path, Object.keys(next).length ? next : undefined);
  };
  return (
    <div className="style-field wide">
      <span className="style-field-name" title={item.description}>
        {item.title}
      </span>
      <small className="muted style-field-help">{item.description}</small>
      {names.length > 0 && (
        // one block per fixed scale: its name on a line of its own, its fields below, each with its
        // title, wrapping to the form's width (F-1713: a table cut the names and "automatic")
        <div className="quantities" role="list">
            {names.map((name) => {
              const own = name in mine;
              const below = name in merged;
              return (
                <div key={name} className="quantity" role="listitem">
                  <div className="quantity-head">
                    <input
                      defaultValue={name}
                      aria-label="Quantity name"
                      disabled={below}
                      size={Math.max(12, name.length + 2)}
                      title={below ? `${name}: from the layer below, its name can't change here` : name}
                      onBlur={(e) => rename(name, e.target.value)}
                    />
                    <button className="icon subtle" aria-label={`Remove ${name}`} disabled={below} title={below ? "From the layer below: it can't be removed here" : undefined} onClick={() => ctx.set([...item.path, name], undefined)}>
                      ×
                    </button>
                    {own && below && <span className="src-chip changed">{ctx.changedLabel}</span>}
                  </div>
                  <div className="quantity-fields">
                  {cols.map(([k, n]) => {
                    const { base } = primitive(n);
                    const v = getAt(mine, [name, k]);
                    const under = getAt(merged, [name, k]);
                    const label = `${name} ${k}`;
                    // what an empty field takes: the layer below's value, or "auto" (automatic)
                    const auto = under === undefined || under === null ? "auto" : shownValue(under);
                    let control: React.ReactNode;
                    if (k === "prefix" && ctx.lists) {
                      control = (
                          <select aria-label={label} value={v === undefined ? "__below" : v === null ? "__auto" : String(v)} onChange={(e) => setCell(name, k, e.target.value === "__below" ? undefined : e.target.value === "__auto" ? null : e.target.value)}>
                            <option value="__below">{`(${auto})`}</option>
                            <option value="__auto">automatic</option>
                            <option value="">none</option>
                            {ctx.lists.prefixes.map((p) => (
                              <option key={p} value={p}>
                                {p}
                              </option>
                            ))}
                          </select>
                      );
                    } else if (base.enum) {
                      control = (
                          <select aria-label={label} value={v === undefined ? "" : String(v)} onChange={(e) => setCell(name, k, e.target.value === "" ? undefined : e.target.value)}>
                            <option value="">{`(${shownValue(under) || String(base.default ?? "")})`}</option>
                            {(base.enum as unknown[]).map((o) => (
                              <option key={String(o)} value={String(o)}>
                                {String(o)}
                              </option>
                            ))}
                          </select>
                      );
                    } else if (base.type === "number" || base.type === "integer") {
                      // the number typed is the number kept: 2.5 and -0.5 key by key (F-702)
                      control = <NumberInput title={label} node={base} value={typeof v === "number" ? v : undefined} placeholder={auto} onChange={(x) => setCell(name, k, x)} />;
                    } else {
                      control = (
                        <input
                          aria-label={label}
                          list={base["x-choices"] === "cmap" ? "style-form-cmap" : undefined}
                          value={v === undefined || v === null ? "" : String(v)}
                          placeholder={auto}
                          onChange={(e) => setCell(name, k, e.target.value === "" ? undefined : e.target.value)}
                        />
                      );
                    }
                    return (
                      <div key={k} className={`quantity-field q-${k}`}>
                        <span className="quantity-field-name" title={String(n.description ?? "")}>
                          {titleOf(k)}
                        </span>
                        {control}
                      </div>
                    );
                  })}
                  </div>
                </div>
              );
            })}
        </div>
      )}
      {problem && <div className="error-text small" role="alert">{problem}</div>}
      {ctx.lists && (
        <datalist id="style-form-cmap">
          {ctx.lists.cmaps.map((c) => (
            <option key={c} value={c} />
          ))}
        </datalist>
      )}
      <button
        onClick={() => {
          let n = 1;
          while (names.includes(`quantity${n}`)) n++;
          ctx.set([...item.path, `quantity${n}`], { scale: "linear" });
        }}
      >
        + Fixed scale
      </button>
    </div>
  );
}

/** Other matplotlib settings (`rcparams`): name and value; names from matplotlib's own list. */
function RcParamsField({ item, ctx }: { item: Extract<Item, { kind: "rcparams" }>; ctx: Ctx }) {
  const merged: JsonObject = {};
  for (const l of ctx.layers) Object.assign(merged, (getAt(l.value, item.path) as JsonObject | undefined) ?? {});
  const mine = (getAt(ctx.changes, item.path) as JsonObject | undefined) ?? {};
  const [newKey, setNewKey] = useState("");
  const allowed = ctx.lists?.rcparams;
  const keys = Array.from(new Set([...Object.keys(merged), ...Object.keys(mine)]));
  const parse = (t: string): Json => {
    try {
      return JSON.parse(t) as Json;
    } catch {
      return t;
    }
  };
  const add = () => {
    const k = newKey.trim();
    if (!k || keys.includes(k)) return;
    ctx.set([...item.path, k], "");
    setNewKey("");
  };
  return (
    <div className="style-field wide">
      <span className="style-field-name" title={item.description}>
        {item.title}
      </span>
      <small className="muted style-field-help">{item.description}</small>
      {keys.map((k) => {
        const v = k in mine ? mine[k] : merged[k];
        return (
          <div key={k} className="rc-row">
            <code>{k}</code>
            <input aria-label={k} value={typeof v === "string" ? v : JSON.stringify(v)} onChange={(e) => ctx.set([...item.path, k], parse(e.target.value))} />
            {k in mine ? (
              <button className="icon subtle" aria-label={`Remove ${k}`} onClick={() => ctx.set([...item.path, k], undefined)}>
                ×
              </button>
            ) : (
              <span className="src-chip">{"below"}</span>
            )}
            {allowed && !allowed.includes(k) && <span className="error-text small">not a setting a style may set ({ctx.refusedSays})</span>}
          </div>
        );
      })}
      <div className="rc-row">
        <input list="style-form-rc" placeholder="matplotlib setting, e.g. xtick.major.pad" aria-label="New matplotlib setting" value={newKey} onChange={(e) => setNewKey(e.target.value)} onKeyDown={(e) => e.key === "Enter" && add()} />
        <button onClick={add} disabled={!newKey.trim()}>
          + Add
        </button>
        {allowed && (
          <datalist id="style-form-rc">
            {allowed.map((k) => (
              <option key={k} value={k} />
            ))}
          </datalist>
        )}
      </div>
    </div>
  );
}
