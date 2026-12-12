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
// LBD's own choices and fixed scales are drawn with SchemaForm's fields (SchemaForm.tsx), as is any
// form made from a JSON Schema; the inputs (numbers, texts) are SchemaForm's too.

import { useId, useMemo, useState } from "react";

import type { CallEntry, CycleProperty, RcParamEntry, StyleCatalogue } from "./api";
import { CycleField, useCycleColours } from "./CycleTable";
import type { SchemaNode } from "./jsonTools";
import { applyWrites, argsShown, argText, argValue, choicesOf, COMMON, found, jsonText, matplotlibLayer, rcGroups, rcMatches, rcRefusal, rcText, rcValue, resetField, setByLbd, targetOf, targetsOf } from "./styleFields";
import type { CommonField, Shown } from "./styleFields";
import { docsUrl } from "./help";
import { ChoiceLists, NumberInput, RowMark, rowState, SchemaControl, SchemaGroup as Group, TextInput } from "./SchemaForm";
import { deref, fieldOf, primitive, shownValue } from "./schemaFields.ts";
import { countSet, getAt, matches, setAt, settingPaths, sourceOf, swatch, titleOf } from "./styleLayers";
import type { Json, JsonObject, Layer } from "./styleLayers";
import { RemoveButton } from "./ui/buttons";
import { FilterBox } from "./ui/FilterBox";
import { GrowingText } from "./ui/GrowingText";

// The inputs and the source chip moved to SchemaForm.tsx (plan 30 step 0c); still found here.
export { NumberInput, numberProblem, PairInput, rangeText, TextInput } from "./SchemaForm";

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
  /** What is saved now (the preset, or the file's own style): each row marks what differs from it. */
  saved: JsonObject;
}

const SKIP = new Set(["lbd_style", "name"]);

// ---- LBD's own parts, from its schema -------------------------------------------------------

type Item =
  | { kind: "group"; key: string; path: string[]; title: string; description: string; children: Item[] }
  | { kind: "leaf"; key: string; path: string[]; title: string; description: string; node: SchemaNode }
  | { kind: "quantities"; key: string; path: string[]; title: string; description: string; node: SchemaNode };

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
function shownItems(items: Item[], query: string, listed: (path: string[]) => boolean, parentMatch = false): Item[] {
  const out: Item[] = [];
  for (const it of items) {
    const hit = parentMatch || matches(query, it.path, it.title, it.description);
    if (it.kind === "group") {
      const children = shownItems(it.children, query, listed, hit && !!query.trim());
      if (children.length) out.push({ ...it, children });
    } else if (hit && listed(it.path)) {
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
  saved: JsonObject;
}

export function StyleForm({ catalogue, layers: below, changes, onChange, lists, changedLabel = "changed", refusedSays = "the figure says why", kind = null, saved }: Props) {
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
  const n = countSettings(changes);
  const removed = removedSettings(changes, saved);
  // what C0, C1 … stand for: the colours of the cycle as matplotlib reads it (any way it is written)
  const cycle = useCycleColours(sourceOf(layers, changes, ["rcparams", "axes.prop_cycle"]).value);
  const lbdSets = (path: string[]) => setByLbd(catalogue.kinds, "style", path, kind);
  const ctx: Ctx = { layers, changes, onChange, set: (path, v) => onChange(setAt(changes, path, v)), lists, cycle, cycleProps: catalogue.cycle ?? [], changedLabel, refusedSays, defs, lbdSets, locked: kind !== null, saved };
  const searching = !!query.trim() || onlyChanged;

  // Only changed: what is set here, and what is removed and not saved yet (its back arrow must stay
  // in reach, F-3106). The description is words about the style, not a setting: not counted, not listed.
  const listed = (path: string[]) => !onlyChanged || stateAt(ctx, path) !== "below";
  const common = COMMON.filter((f) => matchesCommon(f, query) && (!onlyChanged || f.paths.some(listed)));
  const rcItems = catalogue.rcparams.filter((it) => rcMatches(query, it) && listed(["rcparams", it.key]));
  const unknownRc = unknownKeys(layers, changes, saved, catalogue.rcparams).filter((k) => rcMatches(query, { key: k, help: "" }) && listed(["rcparams", k]));
  const calls = catalogue.kwargs.filter((c) => !searching || callShown(c, query, listed, argsOf(c, ctx)));
  const lbd = shownItems(lbdItems, query, listed);
  const showDesc = !!descNode && matches(query, ["description"], "Description") && !onlyChanged;
  const nothing = !common.length && !rcItems.length && !unknownRc.length && !calls.length && !lbd.length && !showDesc;

  return (
    <div className="style-form">
      <div className="style-form-bar">
        <FilterBox className="style-form-find" placeholder="Find a setting (e.g. tick, legend, font.size)" label="Find a setting" value={query} onChange={setQuery} />
        <label className="check">
          <input type="checkbox" checked={onlyChanged} onChange={(e) => setOnlyChanged(e.target.checked)} />
          Only changed{removed ? ` (${n}, ${removed} removed)` : n ? ` (${n})` : ""}
        </label>
      </div>
      <div className="style-form-body">
        {nothing && <p className="muted small">{onlyChanged && !n && !removed ? `Nothing ${changedLabel === "changed" ? "changed" : `set by ${changedLabel}`} yet.` : "No setting matches."}</p>}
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
            {() => calls.map((c) => <CallGroup key={c.call} call={c} ctx={ctx} query={query} listed={listed} forceOpen={searching} />)}
          </Group>
        )}
        {lbd.map((it) => (
          <ItemView key={it.key} item={it} ctx={ctx} depth={0} open={searching} />
        ))}
      </div>
      <ChoiceLists lists={lists} />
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
function unknownKeys(layers: Layer[], changes: JsonObject, saved: JsonObject, items: RcParamEntry[]): string[] {
  const known = new Set(items.map((i) => i.key));
  const out: string[] = [];
  for (const v of [...layers.map((l) => l.value), saved, changes]) {
    const rc = getAt(v, ["rcparams"]);
    if (rc && typeof rc === "object" && !Array.isArray(rc)) for (const k of Object.keys(rc)) if (!known.has(k) && !out.includes(k)) out.push(k);
  }
  return out;
}

function callShown(c: CallEntry, query: string, listed: (path: string[]) => boolean, all: string[]): boolean {
  if (!listed(["kwargs", c.call])) return false;
  const args = all.filter((a) => listed(["kwargs", c.call, a]));
  const words = `${c.call} ${c.what} ${c.matplotlib}`;
  return matches(query, ["kwargs", c.call], words) || args.some((a) => matches(query, ["kwargs", c.call, a], a)) || c.arguments.some((a) => matches(query, [a], a));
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

// ---- the common settings, in LBD's words ------------------------------------------------------

function CommonFields({ fields, ctx }: { fields: CommonField[]; ctx: Ctx }) {
  const rows = Array.from(new Set(fields.map((f) => f.row).filter((r): r is string => !!r)));
  const one = (f: CommonField) => <CommonSetting key={f.id} field={f} layers={ctx.layers} changes={ctx.changes} onChange={ctx.onChange} lists={ctx.lists} changedLabel={ctx.changedLabel} cycle={ctx.cycle} cycleProps={ctx.cycleProps} lbdSets={fieldSetByLbd(f, ctx.lbdSets)} locked={ctx.locked} saved={ctx.saved} />;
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
export function CommonSetting({ field, layers, changes, onChange, lists, changedLabel, cycle = [], cycleProps = [], lbdSets = [], locked = false, saved }: { field: CommonField; layers: Layer[]; changes: JsonObject; onChange: (c: JsonObject) => void; lists: { cmaps: string[]; markers: string[] } | null; changedLabel: string; cycle?: string[]; cycleProps?: CycleProperty[]; lbdSets?: string[]; locked?: boolean; saved: JsonObject }) {
  const [problem, setProblem] = useState<string | null>(null);
  const f = found(layers, changes, field.paths);
  const mine = f.from === "changed" ? field.show(f.values) : null;
  const under = field.show(f.below);
  // a cycle that isn't text is shown by the cycle's table, with why
  const inJson = mine && "json" in mine && field.input !== "cycle" ? mine.json : null;
  const belowText = "json" in under ? `set in JSON: ${jsonText(under.json)}` : shownText(under) || "not set";
  // the field's values below, saved and now, each as one JSON value over its paths (RowMark)
  const pack = (vs: (Json | undefined)[]): Json | undefined => (vs.every((v) => v === undefined) ? undefined : (vs.map((v) => v ?? null) as Json));
  const nowV = pack(field.paths.map((p) => getAt(changes, p)));
  const savedV = pack(field.paths.map((p) => getAt(saved, p)));
  const textOf = (v: Json | undefined) => {
    if (v === undefined) return "not set";
    const vs = v as (Json | null)[];
    const s = field.show(field.paths.map((_, i) => (vs[i] ?? f.below[i]) as Json));
    return "json" in s ? jsonText(s.json) : shownText(s) || "not set";
  };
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
        <option value="">{`Not set · ${belowText}`}</option>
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
    <div className={`style-field${field.input === "cycle" ? " cycle-row" : ""}${f.from === "changed" ? " is-changed" : ""}${locked && lbdSets.length ? " refused" : ""} row-${rowState(nowV, savedV)}`} data-common={field.id} data-set-by-lbd={lbdSets.length ? "" : undefined}>
      <label className="style-field-name" htmlFor={field.input === "cycle" || (locked && lbdSets.length) ? undefined : id} title={field.help || undefined}>
        {field.label}
      </label>
      <span className="style-field-control">{control}</span>
      <RowMark what={field.row ? `${field.row}: ${field.label}` : field.label} now={nowV} saved={savedV} below={pack(f.below)} belowFrom={f.belowFrom} label={changedLabel} text={textOf} onRemove={() => write(undefined)} onBack={() => onChange(field.paths.reduce((c, p) => setAt(c, p, getAt(saved, p)), changes))} />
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

/** One stored path's state (below, set, unsaved), its row's class for it, and its mark. */
const stateAt = (ctx: Ctx, path: string[]) => rowState(getAt(ctx.changes, path), getAt(ctx.saved, path));
const rowClass = (ctx: Ctx, path: string[]) => ` row-${stateAt(ctx, path)}`;
function PathMark({ what, ctx, path, src, text }: { what: string; ctx: Ctx; path: string[]; src: ReturnType<typeof sourceOf>; text: (v: Json | undefined) => string }) {
  const saved = getAt(ctx.saved, path);
  return <RowMark what={what} now={getAt(ctx.changes, path)} saved={saved} below={src.inherited} belowFrom={src.inheritedFrom} label={ctx.changedLabel} text={text} onRemove={() => ctx.set(path, undefined)} onBack={() => ctx.set(path, saved)} />;
}

/** A value for a tooltip: its numbers to 6 digits (a size in inches has 16). */
const shortened = (v: Json): Json => (typeof v === "number" ? Number(v.toPrecision(6)) : Array.isArray(v) ? v.map(shortened) : v);
const plainText = (v: Json | undefined) => (v === undefined ? "not set" : typeof v === "string" ? (v.length > 40 ? `${v.slice(0, 40)}…` : v) : jsonText(shortened(v)));

/** The arguments of a call with a row: set in a layer, here, or saved here and removed since. */
const argsOf = (call: CallEntry, ctx: Ctx) => argsShown(call, [...ctx.layers, { name: "saved", value: ctx.saved }], ctx.changes);

/** A style's settings without what is about the style: its format, name and description. */
const settingsOf = (style: JsonObject) => Object.fromEntries(Object.entries(style).filter(([k]) => !SKIP.has(k) && k !== "description")) as JsonObject;
/** How many settings a style sets (the form's Only changed, and the line under the Styles form). */
export const countSettings = (style: JsonObject) => countSet(settingsOf(style));
/** How many saved settings are removed here and not saved yet. */
const removedSettings = (changes: JsonObject, saved: JsonObject) => settingPaths(settingsOf(saved)).filter((p) => getAt(changes, p) === undefined).length;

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
  const textOf = (v: Json | undefined) => (v === undefined ? "not set" : (rcText(item, shortened(v)) ?? jsonText(shortened(v))));
  if (!refusal) {
    if (item.kind === "bool" || item.kind === "choice") {
      // a choice's values as matplotlib takes them (texts mostly); the box shows each as text
      const values: Json[] = item.kind === "bool" ? [true, false] : (item.choices ?? []);
      const options = values.map((v) => String(v));
      const chosen = (text: string): Json => values[options.indexOf(text)];
      control = (
        <select aria-label={item.key} value={mine === undefined ? "" : mineText === null ? "__json" : mineText} onChange={(e) => (e.target.value === "__json" ? undefined : set(e.target.value === "" ? undefined : chosen(e.target.value)))}>
          <option value="">{`Not set · ${placeholder || "matplotlib's choice"}`}</option>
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
    <div className={`style-field${src.from === "changed" ? " is-changed" : ""}${refusal ? " refused" : ""}${rowClass(ctx, path)}`} data-rcparam={item.key} data-set-by-lbd={typeSets.length ? "" : undefined}>
      <span className="style-field-name" title={item.help || undefined}>
        {item.key}
      </span>
      <span className="style-field-control">
        {control}
        {refusal && <span className="src-chip refused-chip">{refusal}</span>}
      </span>
      {!refusal && <PathMark what={item.key} ctx={ctx} path={path} src={src} text={textOf} />}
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
function CallGroup({ call, ctx, query, listed, forceOpen }: { call: CallEntry; ctx: Ctx; query: string; listed: (path: string[]) => boolean; forceOpen: boolean }) {
  const [adding, setAdding] = useState<string[]>([]);
  const [newArg, setNewArg] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const set = argsOf(call, ctx);
  const titleHit = matches(query, ["kwargs", call.call], `${call.call} ${call.what} ${call.matplotlib}`);
  const names = [...set, ...adding.filter((a) => !set.includes(a))].filter(
    (a) => (titleHit || matches(query, ["kwargs", call.call, a], a)) && listed(["kwargs", call.call, a]),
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
    <div className={`style-field${src.from === "changed" ? " is-changed" : ""}${locked ? " refused" : ""}${rowClass(ctx, path)}`} data-argument={`${call.call}.${arg}`} data-set-by-lbd={typeSets.length ? "" : undefined}>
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
      {src.from === "" && stateAt(ctx, path) === "below" ? (
        <RemoveButton what={`${call.call} ${arg}`} title="Take this empty row away" onClick={onDropped} />   // just added, no value yet
      ) : (
        <PathMark what={`${call.call} ${arg}`} ctx={ctx} path={path} src={src} text={plainText} />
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
  const unsaved = stateAt(ctx, path) === "unsaved";   // the one state it marks: no setting, so no source and no remove
  return (
    <div className={`style-field description-field${src.from === "changed" ? " is-changed" : ""}${unsaved ? " row-unsaved" : ""}`} data-field="description">
      <span className="style-field-name" title={help}>
        Description
      </span>
      <GrowingText
        className="description-box"
        label="Description"
        value={typeof mine === "string" ? mine : ""}
        placeholder="What this style is for"
        onCommit={(t) => ctx.set(path, t.trim() === "" ? undefined : t)}
      />
      <div className="description-foot">
        {unsaved && <PathMark what="Description" ctx={ctx} path={path} src={src} text={plainText} />}
        {help && <small className="muted style-field-help">{help}</small>}
      </div>
    </div>
  );
}

function LeafField({ item, ctx }: { item: Extract<Item, { kind: "leaf" }>; ctx: Ctx }) {
  const src = sourceOf(ctx.layers, ctx.changes, item.path);
  const mine = getAt(ctx.changes, item.path);
  const set = (v: Json | undefined) => ctx.set(item.path, v);
  return (
    <div className={`style-field${src.from === "changed" ? " is-changed" : ""}${rowClass(ctx, item.path)}`}>
      <span className="style-field-name" title={item.description}>
        {item.title}
      </span>
      <span className="style-field-control">
        <SchemaControl field={fieldOf(item.node, ctx.defs)} defs={ctx.defs} label={item.title} value={mine} below={`${src.inheritedFrom || "built-in"}: ${shownValue(src.inherited)}`} placeholder={shownValue(src.inherited)} effective={src.value} onChange={set} lists={ctx.lists} />
      </span>
      <PathMark what={item.title} ctx={ctx} path={item.path} src={src} text={plainText} />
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
                    } else {
                      // as in the rest of the form, but never "automatic" here: an empty field is
                      // the layer below's value, or automatic
                      const field = { ...fieldOf(n, ctx.defs), nullable: false };
                      const shown = field.kind === "number" ? (typeof v === "number" ? v : undefined) : v === null ? undefined : v;
                      control = <SchemaControl field={field} defs={ctx.defs} label={label} value={shown} below={shownValue(under) || String(base.default ?? "")} placeholder={auto} onChange={(x) => setCell(name, k, x)} lists={ctx.lists} />;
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
