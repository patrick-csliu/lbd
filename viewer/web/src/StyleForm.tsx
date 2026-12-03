// The style form shared by the Styles page and the Figure page's "All style settings…" window, over
// a style of version 4 (plan 28a §3, §6): what is stored is matplotlib's (`rcparams` by name,
// `kwargs` by call) or LBD's own (`lbd`, `quantities`); a form shows it in LBD's words and units.
//
// - "Common" first: the settings most figures change, in LBD's words (styleFields.ts COMMON: Width
//   in mm, Font, Ticks for both axes, the legend's place …);
// - every rcParam of matplotlib by group, from the server's catalogue (kind, default, LBD's
//   built-in value, help from matplotlib's matplotlibrc); "not allowed" and "set by LBD" are shown
//   with the reason, never as an input;
// - the arguments of the calls LBD makes (`kwargs`), LBD's own choices (`lbd`) and fixed scales
//   (`quantities`), from LBD's schema.
//
// It shows the value of every setting and where it comes from (the layers: matplotlib's default,
// built-in, preset or the style saved in the file, the file's own changes) and edits only the top
// layer, `changes`. An empty field takes the layers below; its value shows as a grey placeholder.
// A stored value a field can't show stays as it is, shown as "set in JSON: <value>" (rule 3).

import { useId, useMemo, useState } from "react";

import type { CallEntry, CycleProperty, RcParamEntry, StyleCatalogue } from "./api";
import { CycleField, useCycleColours } from "./CycleTable";
import type { SchemaNode } from "./jsonTools";
import { applyWrites, argsShown, argText, argValue, choicesOf, COMMON, found, jsonText, matplotlibLayer, rcGroups, rcMatches, rcRefusal, rcText, rcValue, resetField, setByLbd, targetOf, targetsOf } from "./styleFields";
import type { CommonField, Shown } from "./styleFields";
import { docsUrl } from "./help";
import { countSet, getAt, matches, setAt, sourceOf, swatch, titleOf } from "./styleLayers";
import type { Json, JsonObject, Layer, Source } from "./styleLayers";
import { Icon } from "./icons";
import { RemoveButton } from "./ui/buttons";
import { FilterBox } from "./ui/FilterBox";
import { FoldMark } from "./ui/Fold";
import { GrowingText } from "./ui/GrowingText";

/** Lists the form offers (from the server: /api/editor/words). */
export interface StyleLists {
  cmaps: string[];
  markers: string[];
  prefixes: string[];
  rcparams: string[];
}

interface Props {
  catalogue: StyleCatalogue;
  /** The layers below the changes, lowest first (e.g. built-in, preset, file); matplotlib's own
   * defaults are added below them. */
  layers: Layer[];
  changes: JsonObject;
  onChange: (changes: JsonObject) => void;
  lists: StyleLists | null;
  /** What "changed" is called here (e.g. "this file", "this preset"). */
  changedLabel?: string;
  /** Where a refused setting's reason shows in full: the Styles page's preview, or the figure. */
  refusedSays?: string;
  /** The plot type in view (the Figure page): a setting it sets itself shows "set by LBD for
   *  <type>: <why>" with no input. Left out (the Styles page): a style is for every plot type, so
   *  the field keeps its input and says which types set it themselves. */
  kind?: string | null;
}

const SKIP = new Set(["lbd_style", "name"]);

// ---- LBD's own parts, from its schema -------------------------------------------------------

type Item =
  | { kind: "group"; key: string; path: string[]; title: string; description: string; children: Item[] }
  | { kind: "leaf"; key: string; path: string[]; title: string; description: string; node: SchemaNode }
  | { kind: "quantities"; key: string; path: string[]; title: string; description: string; node: SchemaNode };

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

function itemsOf(node: SchemaNode, defs: Record<string, SchemaNode>, path: string[]): Item[] {
  const out: Item[] = [];
  for (const [key, raw] of Object.entries(node.properties ?? {})) {
    const p = [...path, key];
    const n = deref(raw, defs);
    const title = titleOf(key);
    const description = String(raw.description ?? n.description ?? "");
    if (n.properties) out.push({ kind: "group", key, path: p, title, description, children: itemsOf(n, defs, p) });
    else if (typeof n.additionalProperties === "object" && n.additionalProperties)
      out.push({ kind: "quantities", key, path: p, title, description, node: deref(n.additionalProperties as SchemaNode, defs) });
    else out.push({ kind: "leaf", key, path: p, title, description, node: raw });
  }
  return out;
}

/** The items to show: those matching the search (a group's title matching shows all of it), and
 * with "Only changed" those set in the changes. */
function shownItems(items: Item[], query: string, onlyChanged: boolean, changes: JsonObject, parentMatch = false): Item[] {
  const out: Item[] = [];
  for (const it of items) {
    const hit = parentMatch || matches(query, it.path, it.title, it.description);
    const changed = getAt(changes, it.path) !== undefined;
    if (it.kind === "group") {
      const children = shownItems(it.children, query, onlyChanged, changes, hit && !!query.trim());
      if (children.length) out.push({ ...it, children });
    } else if (hit && (!onlyChanged || changed)) {
      out.push(it);
    }
  }
  return out;
}

// ---- the form -------------------------------------------------------------------------------

interface Ctx {
  layers: Layer[];
  changes: JsonObject;
  onChange: (changes: JsonObject) => void;
  set: (path: string[], v: Json | undefined) => void;
  lists: StyleLists | null;
  cycle: string[];
  /** the properties a property cycle may set, with their inputs (the catalogue's) */
  cycleProps: CycleProperty[];
  changedLabel: string;
  refusedSays: string;
  defs: Record<string, SchemaNode>;
  /** "set by LBD for <type>: <why>" for a style path (the plot type in view, else every type) */
  lbdSets: (path: string[]) => string[];
  /** a plot type is in view: what it sets itself has no input */
  locked: boolean;
}

export function StyleForm({ catalogue, layers: below, changes, onChange, lists, changedLabel = "changed", refusedSays = "the figure says why", kind = null }: Props) {
  const [query, setQuery] = useState("");
  const [onlyChanged, setOnlyChanged] = useState(false);
  const schema = catalogue.lbd_schema as SchemaNode;
  const defs = schema.$defs ?? {};
  const layers = useMemo(() => [matplotlibLayer(catalogue), ...below], [catalogue, below]);
  const lbdItems = useMemo(() => {
    const props = schema.properties ?? {};
    const out: Item[] = [];
    if (props.lbd) {
      const n = deref(props.lbd, defs);
      out.push({ kind: "group", key: "lbd", path: ["lbd"], title: "LBD's own choices (lbd)", description: String(props.lbd.description ?? n.description ?? ""), children: itemsOf(n, defs, ["lbd"]) });
    }
    if (props.quantities) {
      const n = deref(props.quantities, defs);
      out.push({ kind: "quantities", key: "quantities", path: ["quantities"], title: "Fixed scales (quantities)", description: String(props.quantities.description ?? ""), node: deref(n.additionalProperties as SchemaNode, defs) });
    }
    return out;
  }, [schema]);   // eslint-disable-line react-hooks/exhaustive-deps
  const descNode = schema.properties?.description;
  const n = countSet(Object.fromEntries(Object.entries(changes).filter(([k]) => !SKIP.has(k))) as JsonObject);
  // what C0, C1 … stand for: the colours of the cycle as matplotlib reads it (any way it is written)
  const cycle = useCycleColours(sourceOf(layers, changes, ["rcparams", "axes.prop_cycle"]).value);
  const lbdSets = (path: string[]) => setByLbd(catalogue.kinds, "style", path, kind);
  const ctx: Ctx = { layers, changes, onChange, set: (path, v) => onChange(setAt(changes, path, v)), lists, cycle, cycleProps: catalogue.cycle ?? [], changedLabel, refusedSays, defs, lbdSets, locked: kind !== null };
  const searching = !!query.trim() || onlyChanged;

  const common = COMMON.filter((f) => matchesCommon(f, query) && (!onlyChanged || f.paths.some((p) => getAt(changes, p) !== undefined)));
  const rcItems = catalogue.rcparams.filter((it) => rcMatches(query, it) && (!onlyChanged || getAt(changes, ["rcparams", it.key]) !== undefined));
  const unknownRc = unknownKeys(layers, changes, catalogue.rcparams).filter((k) => rcMatches(query, { key: k, help: "" }) && (!onlyChanged || getAt(changes, ["rcparams", k]) !== undefined));
  const calls = catalogue.kwargs.filter((c) => !searching || callShown(c, query, onlyChanged, layers, changes));
  const lbd = shownItems(lbdItems, query, onlyChanged, changes);
  const showDesc = !!descNode && matches(query, ["description"], "Description") && (!onlyChanged || changes.description !== undefined);
  const nothing = !common.length && !rcItems.length && !unknownRc.length && !calls.length && !lbd.length && !showDesc;

  return (
    <div className="style-form">
      <div className="style-form-bar">
        <FilterBox className="style-form-find" placeholder="Find a setting (e.g. tick, legend, font.size)" label="Find a setting" value={query} onChange={setQuery} />
        <label className="check">
          <input type="checkbox" checked={onlyChanged} onChange={(e) => setOnlyChanged(e.target.checked)} />
          Only changed{n ? ` (${n})` : ""}
        </label>
      </div>
      <div className="style-form-body">
        {nothing && <p className="muted small">{onlyChanged && !n ? `Nothing ${changedLabel === "changed" ? "changed" : `set by ${changedLabel}`} yet.` : "No setting matches."}</p>}
        {showDesc && <DescriptionField help={String(descNode.description ?? "")} ctx={ctx} />}
        {common.length > 0 && (
          <Group title="Common" sampleKey="common" depth={0} defaultOpen forceOpen={searching} badge={countAt(changes, COMMON.flatMap((f) => f.paths))} help="The settings most figures change, in LBD's words; each says which matplotlib setting it stores.">
            {() => <CommonFields fields={common} ctx={ctx} />}
          </Group>
        )}
        {(rcItems.length > 0 || unknownRc.length > 0) && (
          <Group title="matplotlib settings (rcparams)" sampleKey="rcparams" depth={0} forceOpen={searching} badge={countSet(getAt(changes, ["rcparams"]))} help="Every matplotlib setting (rcParam) by its name and in matplotlib's value: matplotlib's documentation describes each.">
            {() => (
              <>
                {rcGroups(rcItems).map((g) => (
                  <Group key={g.group} title={g.group} sampleKey={`rcparams.${g.group}`} depth={1} forceOpen={searching} badge={g.items.filter((it) => getAt(changes, ["rcparams", it.key]) !== undefined).length}>
                    {() => g.items.map((it) => <RcField key={it.key} item={it} ctx={ctx} />)}
                  </Group>
                ))}
                {unknownRc.map((k) => (
                  <UnknownRcField key={k} name={k} ctx={ctx} />
                ))}
              </>
            )}
          </Group>
        )}
        {calls.length > 0 && (
          <Group title="Arguments of LBD's calls (kwargs)" sampleKey="kwargs" depth={0} forceOpen={searching} badge={countSet(getAt(changes, ["kwargs"]))} help="Arguments LBD passes to the matplotlib calls it makes, by call, in the call's own argument names.">
            {() => calls.map((c) => <CallGroup key={c.call} call={c} ctx={ctx} query={query} onlyChanged={onlyChanged} forceOpen={searching} />)}
          </Group>
        )}
        {lbd.map((it) => (
          <ItemView key={it.key} item={it} ctx={ctx} depth={0} open={searching} />
        ))}
      </div>
      <StyleFormLists lists={lists} />
    </div>
  );
}

function countAt(changes: JsonObject, paths: string[][]): number {
  return new Set(paths.filter((p) => getAt(changes, p) !== undefined).map((p) => p.join("\u0000"))).size;
}

function matchesCommon(f: CommonField, query: string): boolean {
  return matches(query, f.paths.flat(), f.label, `${f.row ?? ""} ${f.help}`);
}

/** Keys in `rcparams` of a layer or the changes that matplotlib doesn't have (a typo in JSON, or a
 * setting of a newer matplotlib): shown with why they can't draw. */
function unknownKeys(layers: Layer[], changes: JsonObject, items: RcParamEntry[]): string[] {
  const known = new Set(items.map((i) => i.key));
  const out: string[] = [];
  for (const v of [...layers.map((l) => l.value), changes]) {
    const rc = getAt(v, ["rcparams"]);
    if (rc && typeof rc === "object" && !Array.isArray(rc)) for (const k of Object.keys(rc)) if (!known.has(k) && !out.includes(k)) out.push(k);
  }
  return out;
}

function callShown(c: CallEntry, query: string, onlyChanged: boolean, layers: Layer[], changes: JsonObject): boolean {
  const args = argsShown(c, layers, changes).filter((a) => !onlyChanged || getAt(changes, ["kwargs", c.call, a]) !== undefined);
  if (onlyChanged && !args.length) return false;
  const words = `${c.call} ${c.what} ${c.matplotlib}`;
  return matches(query, ["kwargs", c.call], words) || args.some((a) => matches(query, ["kwargs", c.call, a], a)) || c.arguments.some((a) => matches(query, [a], a));
}

/** A group of the form: rendered only while open (a few hundred settings stay cheap); `forceOpen`
 * while searching. `sampleKey` tells the Styles page which sample figure shows the group. */
function Group({ title, sampleKey, depth, defaultOpen = false, forceOpen = false, badge = 0, help, children }: { title: string; sampleKey: string; depth: number; defaultOpen?: boolean; forceOpen?: boolean; badge?: number; help?: string; children: () => React.ReactNode }) {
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

function ItemView({ item, ctx, depth, open }: { item: Item; ctx: Ctx; depth: number; open: boolean }) {
  if (item.kind === "group") {
    const n = countSet(getAt(ctx.changes, item.path));
    return (
      <Group title={item.title} sampleKey={item.path.join(".")} depth={depth} forceOpen={open} badge={n} help={item.description}>
        {() => item.children.map((c) => <ItemView key={c.key} item={c} ctx={ctx} depth={depth + 1} open={open} />)}
      </Group>
    );
  }
  if (item.kind === "leaf") return <LeafField item={item} ctx={ctx} />;
  return (
    <Group title={item.title} sampleKey={item.path.join(".")} depth={depth} forceOpen={open} badge={countSet(getAt(ctx.changes, item.path))} help={item.description}>
      {() => <QuantitiesField item={item} ctx={ctx} />}
    </Group>
  );
}

/** "built-in: 120" — a value below the changes, for placeholders and the first option. */
function shownValue(v: Json | undefined): string {
  if (v === undefined) return "";
  if (v === null) return "automatic";
  if (typeof v === "boolean") return v ? "yes" : "no";
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
}

export function SourceChip({ src, onReset, label }: { src: Pick<Source, "from" | "inherited" | "inheritedFrom">; onReset: () => void; label: string }) {
  if (src.from === "changed") {
    return (
      <button className="src-chip changed" title={`Set by ${label}; click to take the value below again (${src.inheritedFrom || "matplotlib"}: ${shownValue(src.inherited)})`} onClick={onReset}>
        {label} <Icon name="reset" />
      </button>
    );
  }
  return <span className="src-chip">{src.from || "matplotlib"}</span>;
}

// ---- the common settings, in LBD's words ------------------------------------------------------

function CommonFields({ fields, ctx }: { fields: CommonField[]; ctx: Ctx }) {
  const rows = Array.from(new Set(fields.map((f) => f.row).filter((r): r is string => !!r)));
  const one = (f: CommonField) => <CommonSetting key={f.id} field={f} layers={ctx.layers} changes={ctx.changes} onChange={ctx.onChange} lists={ctx.lists} changedLabel={ctx.changedLabel} cycle={ctx.cycle} cycleProps={ctx.cycleProps} lbdSets={fieldSetByLbd(f, ctx.lbdSets)} locked={ctx.locked} />;
  return (
    <>
      {fields.filter((f) => !f.row).map(one)}
      {rows.map((r) => (
        <div key={r} className="common-row" role="group" aria-label={r}>
          <span className="common-row-title">{r}</span>
          {fields.filter((f) => f.row === r).map(one)}
        </div>
      ))}
    </>
  );
}

/** What the plot types set themselves among a common field's paths (each sentence once). */
export function fieldSetByLbd(field: CommonField, lbdSets: (path: string[]) => string[]): string[] {
  return Array.from(new Set(field.paths.flatMap(lbdSets)));
}

/** "set by LBD for <type>: <why>" under a field, one line per plot type. */
export function SetByLbdNotes({ texts }: { texts: string[] }) {
  return (
    <>
      {texts.map((t) => (
        <small key={t} className="muted set-by-lbd">
          {t}
        </small>
      ))}
    </>
  );
}

const shownText = (s: Shown | null): string => (s && "value" in s && s.value !== null ? (Array.isArray(s.value) ? s.value.join(", ") : typeof s.value === "boolean" ? (s.value ? "yes" : "no") : String(s.value)) : "");

/** One common setting (styleFields.ts COMMON): its control in LBD's words and units, the value
 * below as placeholder or first choice, where it comes from, and the matplotlib setting it stores.
 * Used by the style form; the Figure page's Style section may use it too (lane D). `layers`: all
 * the layers below the changes, matplotlib's defaults included. `lbdSets`: what the plot types
 * set themselves among its settings ("set by LBD for Matrix: …"); with `locked` (the plot type in
 * view sets it) the field has no input, else it keeps its input and says so below it. */
export function CommonSetting({ field, layers, changes, onChange, lists, changedLabel, cycle = [], cycleProps = [], lbdSets = [], locked = false }: { field: CommonField; layers: Layer[]; changes: JsonObject; onChange: (c: JsonObject) => void; lists: { cmaps: string[]; markers: string[] } | null; changedLabel: string; cycle?: string[]; cycleProps?: CycleProperty[]; lbdSets?: string[]; locked?: boolean }) {
  const [problem, setProblem] = useState<string | null>(null);
  const f = found(layers, changes, field.paths);
  const mine = f.from === "changed" ? field.show(f.values) : null;
  const under = field.show(f.below);
  // a cycle that isn't text is shown by the cycle's table, with why
  const inJson = mine && "json" in mine && field.input !== "cycle" ? mine.json : null;
  const belowText = "json" in under ? `set in JSON: ${jsonText(under.json)}` : shownText(under) || "not set";
  const write = (v: number | string | boolean | string[] | undefined) => {
    if (v === undefined) {
      setProblem(null);
      onChange(resetField(changes, field));
      return;
    }
    const w = field.write(v, f.values, f.below);
    if (typeof w === "string") return setProblem(w);
    setProblem(null);
    onChange(applyWrites(changes, w));
  };
  // one id per field on the page: the Figure page shows this field in each open tab (labels find their own)
  const id = `common-${field.id}-${useId()}`;
  const mineValue = mine && "value" in mine ? mine.value : null;
  let control: React.ReactNode;
  if (locked && lbdSets.length) {
    control = <span className="src-chip refused-chip">set by LBD</span>;
  } else if (field.input === "number") {
    control = (
      <NumberInput
        id={id}
        title={field.label}
        node={{ type: "number", minimum: field.bounds?.[0], maximum: field.bounds?.[1] }}
        value={typeof mineValue === "number" ? mineValue : undefined}
        placeholder={inJson !== null ? "set in JSON" : belowText}
        onChange={(v) => write(v as number | undefined)}
      />
    );
  } else if (field.input === "bool" || field.input === "choice") {
    const options = field.input === "bool" ? ["true", "false"] : choicesOf(field, lists);
    const value = mineValue === null ? "" : String(mineValue);
    control = (
      <select id={id} value={inJson !== null ? "__json" : value} onChange={(e) => (e.target.value === "__json" ? undefined : write(e.target.value === "" ? undefined : field.input === "bool" ? e.target.value === "true" : e.target.value))}>
        <option value="">{`(${f.belowFrom || "matplotlib"}: ${belowText})`}</option>
        {inJson !== null && <option value="__json">{`set in JSON: ${jsonText(inJson)}`}</option>}
        {value && !options.includes(value) && <option value={value}>{value}</option>}
        {options.map((o) => (
          <option key={o} value={o}>
            {field.input === "bool" ? (o === "true" ? "yes" : "no") : o}
          </option>
        ))}
      </select>
    );
  } else if (field.input === "cycle") {
    control = (
      <CycleField
        label={field.label}
        value={f.values[0]}
        mine={f.from === "changed"}
        from={f.from}
        belowFrom={f.belowFrom}
        properties={cycleProps}
        markers={lists?.markers ?? []}
        cycle={cycle}
        fill={(rc) => found(layers, changes, [["rcparams", rc]]).values[0]}
        onText={(t) => write(t)}
      />
    );
  } else {
    control = (
      <TextInput
        id={id}
        title={field.label}
        value={typeof mineValue === "string" || typeof mineValue === "number" ? String(mineValue) : ""}
        placeholder={inJson !== null ? "set in JSON" : belowText}
        list={field.list === "fontsizes" ? "style-form-fontsizes" : undefined}
        onChange={(t) => write(t === undefined ? undefined : t)}
      />
    );
  }
  return (
    <div className={`style-field${field.input === "cycle" ? " cycle-row" : ""}${f.from === "changed" ? " is-changed" : ""}${locked && lbdSets.length ? " refused" : ""}`} data-common={field.id} data-set-by-lbd={lbdSets.length ? "" : undefined}>
      <label className="style-field-name" htmlFor={field.input === "cycle" || (locked && lbdSets.length) ? undefined : id} title={field.help || undefined}>
        {field.label}
      </label>
      <span className="style-field-control">{control}</span>
      <SourceChip src={{ from: f.from, inherited: (f.below.length === 1 ? f.below[0] : f.below.map((x) => x ?? null)) as Json | undefined, inheritedFrom: f.belowFrom }} label={changedLabel} onReset={() => write(undefined)} />
      {inJson !== null && <small className="set-in-json">set in JSON: {jsonText(inJson)}; kept until you change it here</small>}
      {problem && (
        <small className="error-text" role="alert">
          {problem}
        </small>
      )}
      <SetByLbdNotes texts={lbdSets} />
      {field.help && <small className="muted style-field-help">{field.help}</small>}
      <TargetLine paths={field.paths} />
    </div>
  );
}

/** Under a Common field, what it writes, in one form everywhere (plan 32 item 2): "matplotlib:
 * axes.prop_cycle", "LBD's call: kwargs.scatter.s", "LBD: lbd.legend.show"; each name opens its
 * row in LBD's Help (offline) in a new tab. So a matplotlib user knows the setting at once, and
 * anyone else can read about it, or search for its name. */
export function TargetLine({ paths, short }: { paths: string[][]; short?: string }) {
  // `short`: one name for a family of settings (`axes.spines.*`), linked to the first one's row,
  // every name in the tooltip (Show every part, where each target keeps to one line)
  return (
    <small className="muted style-field-target" title={short ? paths.map((p) => targetOf(p).name).join(", ") : undefined}>
      {targetsOf(paths).map(([kind, targets], i) => (
        <span key={kind}>
          {i > 0 && " · "}
          {kind}:{" "}
          {(short ? [{ ...targets[0], name: short }] : targets).map((t, j) => (
            <span key={t.name}>
              {j > 0 && ", "}
              <a className="mono" href={docsUrl(t.page, t.anchor)} target="_blank" rel="noopener" title={short ? undefined : `About ${t.name} in LBD's Help`}>
                {t.name}
              </a>
            </span>
          ))}
        </span>
      ))}
    </small>
  );
}

// ---- inputs (shared with the Figure page, lane D) ------------------------------------------------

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

// ---- every rcParam ----------------------------------------------------------------------------

/** One rcParam: its name (matplotlib's), LBD's words for it if it is a common one, matplotlib's
 * help, its value or the one below, and where it comes from. "not allowed" / "set by LBD" with the
 * reason instead of an input. */
function RcField({ item, ctx }: { item: RcParamEntry; ctx: Ctx }) {
  const path = ["rcparams", item.key];
  const src = sourceOf(ctx.layers, ctx.changes, path);
  const mine = getAt(ctx.changes, path);
  // the plot type in view sets it itself (Figure page): shown as set by LBD, with no input
  const typeSets = ctx.lbdSets(path);
  const refusal = rcRefusal(item) || (ctx.locked && typeSets.length ? "set by LBD" : "");
  const why = item.class !== "allowed" ? (item.why ?? "") : typeSets.join("; ");
  const set = (v: Json | undefined) => ctx.set(path, v);
  let control: React.ReactNode = null;
  const mineText = rcText(item, mine);
  const belowText = rcText(item, src.inherited);
  const placeholder = src.inherited === undefined ? "" : belowText ?? `set in JSON: ${jsonText(src.inherited)}`;
  if (!refusal) {
    if (item.kind === "bool" || item.kind === "choice") {
      // a choice's values as matplotlib takes them (texts mostly); the box shows each as text
      const values: Json[] = item.kind === "bool" ? [true, false] : (item.choices ?? []);
      const options = values.map((v) => String(v));
      const chosen = (text: string): Json => values[options.indexOf(text)];
      control = (
        <select aria-label={item.key} value={mine === undefined ? "" : mineText === null ? "__json" : mineText} onChange={(e) => (e.target.value === "__json" ? undefined : set(e.target.value === "" ? undefined : chosen(e.target.value)))}>
          <option value="">{`(${src.inheritedFrom || "matplotlib"}: ${placeholder || "not set"})`}</option>
          {mine !== undefined && mineText === null && <option value="__json">{`set in JSON: ${jsonText(mine)}`}</option>}
          {options.map((o) => (
            <option key={o} value={o}>
              {item.kind === "bool" ? (o === "true" ? "yes" : "no") : o}
            </option>
          ))}
        </select>
      );
    } else {
      const list = item.kind === "cmap" ? "style-form-cmap" : item.kind === "marker" ? "style-form-marker" : item.kind === "fontsize" ? "style-form-fontsizes" : undefined;
      const sw = item.kind === "color" ? swatch(String(src.value ?? ""), ctx.cycle) : null;
      control = (
        <span className="style-text">
          {item.kind === "color" && <span className="swatch" style={{ background: sw ?? "transparent" }} title={sw ? String(src.value) : "not shown"} />}
          <TextInput
            title={item.key}
            value={mineText ?? ""}
            placeholder={mine !== undefined && mineText === null ? "set in JSON" : placeholder}
            list={list}
            problem={(t) => {
              const r = rcValue(item, t);
              return "problem" in r ? r.problem : null;
            }}
            onChange={(t) => {
              if (t === undefined) return set(undefined);
              const r = rcValue(item, t);
              if ("value" in r) set(r.value);
            }}
          />
        </span>
      );
    }
  }
  return (
    <div className={`style-field${src.from === "changed" ? " is-changed" : ""}${refusal ? " refused" : ""}`} data-rcparam={item.key} data-set-by-lbd={typeSets.length ? "" : undefined}>
      <span className="style-field-name" title={item.help || undefined}>
        {item.key}
      </span>
      <span className="style-field-control">
        {control}
        {refusal && <span className="src-chip refused-chip">{refusal}</span>}
      </span>
      {!refusal && <SourceChip src={src} label={ctx.changedLabel} onReset={() => set(undefined)} />}
      {refusal && mine !== undefined && (
        <RemoveButton what={item.key} title="Remove it: the value below again" onClick={() => set(undefined)} />
      )}
      {item.common && <small className="style-field-words">{item.common}</small>}
      {!refusal && mine !== undefined && mineText === null && <small className="set-in-json">set in JSON: {jsonText(mine)}; kept until you change it here</small>}
      {refusal && mine !== undefined && (
        <small className="error-text">
          {item.class === "allowed" ? `${jsonText(mine)} is set, but not used: ${item.key} is ${why}` : `${jsonText(mine)} is set, but ${item.key} ${why}`} ({ctx.refusedSays})
        </small>
      )}
      {!refusal && <SetByLbdNotes texts={typeSets} />}
      <small className="muted style-field-help">{refusal ? why : item.help}</small>
    </div>
  );
}

/** A key in `rcparams` that isn't one of matplotlib's settings: its value and why it can't draw. */
function UnknownRcField({ name, ctx }: { name: string; ctx: Ctx }) {
  const path = ["rcparams", name];
  const src = sourceOf(ctx.layers, ctx.changes, path);
  return (
    <div className="style-field refused" data-rcparam={name}>
      <span className="style-field-name">{name}</span>
      <span className="style-field-control">
        <code>{jsonText(src.value)}</code>
      </span>
      {src.from === "changed" ? (
        <RemoveButton what={name} title="Remove it from this style" onClick={() => ctx.set(path, undefined)} />
      ) : (
        <span className="src-chip">{src.from}</span>
      )}
      <small className="error-text">This matplotlib has no setting {name}: it can't be drawn ({ctx.refusedSays}).</small>
    </div>
  );
}

// ---- the calls' arguments (kwargs) ---------------------------------------------------------------

/** One call LBD makes: the arguments set (in a layer or here), each with its value as JSON or
 * text and where it comes from; + Argument adds one of the call's arguments. */
function CallGroup({ call, ctx, query, onlyChanged, forceOpen }: { call: CallEntry; ctx: Ctx; query: string; onlyChanged: boolean; forceOpen: boolean }) {
  const [adding, setAdding] = useState<string[]>([]);
  const [newArg, setNewArg] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const set = argsShown(call, ctx.layers, ctx.changes);
  const titleHit = matches(query, ["kwargs", call.call], `${call.call} ${call.what} ${call.matplotlib}`);
  const names = [...set, ...adding.filter((a) => !set.includes(a))].filter(
    (a) => (titleHit || matches(query, ["kwargs", call.call, a], a)) && (!onlyChanged || getAt(ctx.changes, ["kwargs", call.call, a]) !== undefined),
  );
  const add = () => {
    const a = newArg.trim();
    if (!a) return;
    if (!call.arguments.includes(a)) return setProblem(`${call.matplotlib} takes no argument '${a}' a style may give; its arguments: ${call.arguments.join(", ")}`);
    setProblem(null);
    if (!names.includes(a)) setAdding([...adding, a]);
    setNewArg("");
  };
  const listId = `style-form-args-${call.call}`;
  return (
    <Group title={call.call} sampleKey={`kwargs.${call.call}`} depth={1} forceOpen={forceOpen} badge={countSet(getAt(ctx.changes, ["kwargs", call.call]))} help={`${call.what} (${call.matplotlib})`}>
      {() => (
        <>
          <small className="muted style-field-help">
            {call.what[0].toUpperCase() + call.what.slice(1)}: matplotlib's <code>{call.matplotlib}</code>, in its own argument names. A value is JSON (a number, true, a list) or else text (a colour, a line style).
            {call.rc_groups.length > 0 && ` Its settings that are rcParams (${call.rc_groups.map((g) => `${g}.*`).join(", ")}) are set there.`}
          </small>
          {names.map((a) => (
            <ArgField key={a} call={call} arg={a} ctx={ctx} onDropped={() => setAdding(adding.filter((x) => x !== a))} />
          ))}
          <div className="rc-row">
            <input list={listId} placeholder={`argument of ${call.call}, e.g. ${call.arguments[0] ?? ""}`} aria-label={`New argument of ${call.call}`} value={newArg} onChange={(e) => setNewArg(e.target.value)} onKeyDown={(e) => e.key === "Enter" && add()} />
            <button onClick={add} disabled={!newArg.trim()}>
              + Argument
            </button>
            <datalist id={listId}>
              {call.arguments.filter((a) => !names.includes(a)).map((a) => (
                <option key={a} value={a} />
              ))}
            </datalist>
          </div>
          {problem && (
            <small className="error-text" role="alert">
              {problem}
            </small>
          )}
        </>
      )}
    </Group>
  );
}

function ArgField({ call, arg, ctx, onDropped }: { call: CallEntry; arg: string; ctx: Ctx; onDropped: () => void }) {
  const path = ["kwargs", call.call, arg];
  const src = sourceOf(ctx.layers, ctx.changes, path);
  const mine = getAt(ctx.changes, path);
  const unknown = !call.arguments.includes(arg);
  // the plot type in view sets it itself (Figure page): no input; else which types do, below it
  const typeSets = ctx.lbdSets(path);
  const locked = ctx.locked && typeSets.length > 0;
  return (
    <div className={`style-field${src.from === "changed" ? " is-changed" : ""}${locked ? " refused" : ""}`} data-argument={`${call.call}.${arg}`} data-set-by-lbd={typeSets.length ? "" : undefined}>
      <span className="style-field-name">{arg}</span>
      <span className="style-field-control">
        {locked ? (
          <span className="src-chip refused-chip">set by LBD</span>
        ) : (
        <TextInput
          title={`${call.call} ${arg}`}
          value={argText(mine)}
          placeholder={src.inherited === undefined ? "a value" : argText(src.inherited)}
          onChange={(t) => {
            if (t === undefined) {
              if (mine === undefined) onDropped();
              ctx.set(path, undefined);
            } else ctx.set(path, argValue(t));
          }}
        />
        )}
      </span>
      {src.from === "changed" || src.from === "" ? (
        <RemoveButton what={`${call.call} ${arg}`} title="Remove it here: the value below again" onClick={() => (onDropped(), ctx.set(path, undefined))} />
      ) : (
        <SourceChip src={src} label={ctx.changedLabel} onReset={() => ctx.set(path, undefined)} />
      )}
      {unknown && <small className="error-text">{call.matplotlib} takes no argument {arg} a style may give ({ctx.refusedSays})</small>}
      {locked && mine !== undefined && (
        <small className="error-text">
          {argText(mine)} is set, but not used: kwargs.{call.call}.{arg} is {typeSets.join("; ")} ({ctx.refusedSays})
        </small>
      )}
      <SetByLbdNotes texts={typeSets} />
    </div>
  );
}

// ---- LBD's own choices and fixed scales -------------------------------------------------------------

/** The style's description (plan 29 item 9a): one paragraph, as wide as the form. Without the
 * focus one line ending in "…" (the whole text in its tooltip); with the focus it grows over the
 * settings below. Enter or leaving applies, Escape puts back the stored text; empty takes the
 * layer below's. */
function DescriptionField({ help, ctx }: { help: string; ctx: Ctx }) {
  const path = ["description"];
  const src = sourceOf(ctx.layers, ctx.changes, path);
  const mine = getAt(ctx.changes, path);
  const below = typeof src.inherited === "string" ? src.inherited : "";
  return (
    <div className={`style-field description-field${src.from === "changed" ? " is-changed" : ""}`} data-field="description">
      <span className="style-field-name" title={help}>
        Description
      </span>
      <GrowingText
        className="description-box"
        label="Description"
        value={typeof mine === "string" ? mine : ""}
        placeholder={below ? `${src.inheritedFrom || "built-in"}: ${below.replace(/\s*[\r\n]+\s*/g, " ")}` : "What this style is for"}
        onCommit={(t) => ctx.set(path, t.trim() === "" ? undefined : t)}
      />
      <div className="description-foot">
        <SourceChip src={src} label={ctx.changedLabel} onReset={() => ctx.set(path, undefined)} />
        {help && <small className="muted style-field-help">{help}</small>}
      </div>
    </div>
  );
}

function LeafField({ item, ctx }: { item: Extract<Item, { kind: "leaf" }>; ctx: Ctx }) {
  const src = sourceOf(ctx.layers, ctx.changes, item.path);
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
  } else if (base.type === "number" || base.type === "integer") {
    control = <NumberInput title={item.title} node={base} value={mine === null ? undefined : (mine as number | undefined)} placeholder={shownValue(src.inherited)} onChange={set} auto={mine === null} />;
  } else {
    const list = kind === "cmap" ? ctx.lists?.cmaps : undefined;
    const id = list ? `style-form-${kind}` : undefined;
    control = (
      <input aria-label={item.title} list={id} value={mine === undefined || mine === null ? "" : String(mine)} placeholder={mine === null ? "automatic" : shownValue(src.inherited)} onChange={(e) => set(e.target.value === "" ? undefined : e.target.value)} />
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
          <label className="check auto" title="Automatic: LBD chooses">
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

/** The colour map, marker and font size lists the text fields offer (`list=`), once per form. */
export function StyleFormLists({ lists }: { lists: { cmaps: string[]; markers: string[] } | null }) {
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
                  <RemoveButton what={name} disabled={below} title={below ? "From the layer below: it can't be removed here" : "Remove this fixed scale"} onClick={() => ctx.set([...item.path, name], undefined)} />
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
