// What SchemaForm (SchemaForm.tsx) draws for a JSON Schema node (draft 2020-12), without React, so
// its rules run in plain Node (viewer/web/tests/schemaFields.test.mjs). The Styles form and a
// plugin's parameters and settings (plan 30, `30-implementation.md` §0.5) are both drawn from this.
//
// A node is one of these fields:
//   bool    `type: boolean`                       a choice of yes / no
//   choice  `enum: [...]`                         a choice of its values
//           `oneOf: [{const, title}, ...]`        a choice of the consts, each shown by its title
//   number  `type: number | integer`              a number, checked against minimum / maximum;
//           with `x-lbd-unit-from: <name>`        the unit of <name> shown beside it
//   text    `type: string`                        a text
//   file    `type: string, x-lbd-kind: file`      a file's path
//   range   `type: array, x-lbd-kind: range`      two numbers: from, to
//   point   `type: array, x-lbd-kind: point`      two numbers: across, up (x, y)
//   list    `type: array`                         a list of `items`, each its own field
//   group   `type: object` with `properties`      a group of fields
//   json    anything else                         its value written as JSON, with why
// A node that may be null (`anyOf` / `oneOf` with `{type: "null"}`, or `type: [..., "null"]`) is
// "automatic" when null. `$ref` to `$defs` is followed; `title`, `description` and `default` say
// what the field is called, what it is for and what an empty field takes.

import type { SchemaNode } from "./jsonTools";
import type { Json } from "./styleLayers.ts";

export type FieldKind = "bool" | "choice" | "number" | "text" | "file" | "range" | "point" | "list" | "group" | "json";

/** LBD's own keywords: the kind of a field JSON Schema has no word for. */
export const EXTRA_KINDS = ["range", "point", "file"] as const;

export interface Field {
  kind: FieldKind;
  /** the node without its null part and `$ref`s followed (title and description kept) */
  node: SchemaNode;
  /** null (automatic) is allowed */
  nullable: boolean;
  /** choice: the values offered, and the words shown for each (a `oneOf`'s titles; else the value) */
  choices: Json[];
  labels: string[];
  /** range and point: the two numbers' nodes and names */
  parts: SchemaNode[];
  names: string[];
  /** list: each item's node */
  item: SchemaNode | null;
  /** number (and range, point): whose unit the number is in (`x-lbd-unit-from`) */
  unitFrom: string | null;
  /** json: why the node has no field of its own */
  why: string;
}

const refName = (ref: string) => ref.split("/").pop()!;

/** The node a `$ref` (or an `anyOf` holding one, from pydantic) stands for, keeping the
 * description written where it is used. */
export function deref(node: SchemaNode | undefined, defs: Record<string, SchemaNode>): SchemaNode {
  if (!node) return {};
  if (node.$ref) return { ...defs[refName(node.$ref)], description: node.description ?? defs[refName(node.$ref)]?.description };
  const ref = node.anyOf?.find((x) => x.$ref)?.$ref;
  if (ref) return { ...defs[refName(ref)], description: node.description };
  return node;
}

/** The non-null part of a nullable node, and whether null (automatic) is allowed. */
export function primitive(node: SchemaNode): { base: SchemaNode; nullable: boolean } {
  if (node.anyOf) {
    const base = node.anyOf.find((x) => x.type !== "null") ?? {};
    return { base: { ...base, description: node.description, title: node.title }, nullable: node.anyOf.some((x) => x.type === "null") };
  }
  return { base: node, nullable: false };
}

/** The field a schema node is drawn as. */
export function fieldOf(raw: SchemaNode | undefined, defs: Record<string, SchemaNode> = {}): Field {
  let node = raw ?? {};
  let nullable = false;
  // `oneOf` with null reads as `anyOf` with null (only one part can match null)
  const alternatives = (node.anyOf ?? (node.oneOf as SchemaNode[] | undefined)) as SchemaNode[] | undefined;
  if (alternatives) {
    const others = alternatives.filter((x) => x.type !== "null");
    nullable = others.length < alternatives.length;
    if (others.length === 1) node = { ...others[0], ...pick(node, ["title", "description", "default"]) };
  }
  if (Array.isArray(node.type)) {
    const types = (node.type as string[]).filter((t) => t !== "null");
    nullable = nullable || types.length < (node.type as string[]).length;
    if (types.length === 1) node = { ...node, type: types[0] };
  }
  if (node.$ref) node = { ...defs[refName(node.$ref)], ...pick(node, ["title", "description", "default"]) };
  const unitFrom = typeof node["x-lbd-unit-from"] === "string" ? (node["x-lbd-unit-from"] as string) : null;
  const field: Field = { kind: "json", node, nullable, choices: [], labels: [], parts: [], names: [], item: null, unitFrom, why: "" };
  const lbdKind = node["x-lbd-kind"];
  if (lbdKind !== undefined) {
    if (lbdKind === "file") return { ...field, kind: "file" };
    if (lbdKind === "range" || lbdKind === "point") {
      const parts = pairParts(node, defs);
      return { ...field, kind: lbdKind, parts, names: pairNames(lbdKind, parts) };
    }
    return { ...field, why: `x-lbd-kind '${String(lbdKind)}' is not one LBD knows (${EXTRA_KINDS.join(", ")})` };
  }
  if (Array.isArray(node.enum)) return { ...field, kind: "choice", choices: node.enum as Json[], labels: (node.enum as Json[]).map((v) => String(v)) };
  // `oneOf` of `const`s (each with its `title`): a choice, its values shown by their titles
  const options = alternatives?.filter((x) => x.type !== "null") ?? [];
  if (options.length > 1 && options.every((x) => x.const !== undefined))
    return {
      ...field,
      kind: "choice",
      choices: options.map((x) => x.const as Json),
      labels: options.map((x) => (typeof x.title === "string" && x.title ? x.title : String(x.const))),
    };
  if (node.type === "boolean") return { ...field, kind: "bool" };
  if (node.type === "number" || node.type === "integer") return { ...field, kind: "number" };
  if (node.type === "string") return { ...field, kind: "text" };
  if (node.type === "array") return { ...field, kind: "list", item: node.items ? deref(node.items, defs) : {} };
  if (node.type === "object" && node.properties) return { ...field, kind: "group" };
  return { ...field, why: alternatives && alternatives.filter((x) => x.type !== "null").length > 1 ? "it may be one of several kinds" : node.type ? `a value of type ${JSON.stringify(node.type)} has no field of its own` : "its schema gives no type" };
}

/** A form's fields to show with `value`, in the schema's order: those in plain view, and those under
 *  More settings (`x-lbd-advanced`). One with `x-lbd-show-when: {other: value(s)}` is left out while
 *  the other field has another value; `constraints` are set in an analysis's table and `described` ones in fields of their own, never here. */
export function shownFields(node: SchemaNode, value: Record<string, Json> | undefined): { plain: string[]; more: string[] } {
  const properties = (node.properties ?? {}) as Record<string, SchemaNode>;
  const now = (name: string) => value?.[name] ?? (properties[name]?.default as Json | undefined);
  const names = Object.keys(properties).filter((name) => {
    const p = properties[name];
    if (p["x-lbd-kind"] === "constraints" || p["x-lbd-kind"] === "described") return false;
    const when = p["x-lbd-show-when"] as Record<string, Json> | undefined;
    if (!when || typeof when !== "object") return true;
    return Object.entries(when).every(([other, wanted]) => (Array.isArray(wanted) ? wanted : [wanted]).some((w) => JSON.stringify(w) === JSON.stringify(now(other))));
  });
  return { plain: names.filter((n) => properties[n]["x-lbd-advanced"] !== true), more: names.filter((n) => properties[n]["x-lbd-advanced"] === true) };
}

function pick(node: SchemaNode, keys: string[]): SchemaNode {
  return Object.fromEntries(keys.filter((k) => node[k] !== undefined).map((k) => [k, node[k]]));
}

/** A range's or point's two numbers: `prefixItems` (each its own), else `items` for both. */
function pairParts(node: SchemaNode, defs: Record<string, SchemaNode>): SchemaNode[] {
  const prefix = node.prefixItems as SchemaNode[] | undefined;
  const parts = prefix?.length ? prefix.slice(0, 2).map((p) => deref(p, defs)) : [deref(node.items, defs), deref(node.items, defs)];
  while (parts.length < 2) parts.push({ type: "number" });
  return parts.map((p) => (p.type ? p : { ...p, type: "number" }));
}

function pairNames(kind: "range" | "point", parts: SchemaNode[]): string[] {
  const own = parts.map((p) => (typeof p.title === "string" ? p.title : ""));
  const plain = kind === "range" ? ["from", "to"] : ["x", "y"];
  return own.map((t, i) => t || plain[i]);
}

/** A value as the field shows it: a choice's words for its value (a `oneOf`'s title), else
 * shownValue. */
export function fieldValueText(field: Field, v: Json | undefined): string {
  if (field.kind === "choice" && v !== undefined && v !== null) {
    const i = field.choices.findIndex((c) => JSON.stringify(c) === JSON.stringify(v));
    if (i >= 0) return field.labels[i];
  }
  return shownValue(v);
}

/** A value below the changes or a default, as a placeholder shows it ("automatic", "yes" …). */
export function shownValue(v: Json | undefined): string {
  if (v === undefined) return "";
  if (v === null) return "automatic";
  if (typeof v === "boolean") return v ? "yes" : "no";
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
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

/** Two numbers typed (a range or a point): all empty takes the value below (`empty`); else each
 * must be a number in its range, or the problem of each box. */
export function pairValue(texts: string[], parts: SchemaNode[], names: string[]): { empty: true } | { value: number[] } | { problems: (string | null)[] } {
  if (texts.every((t) => t.trim() === "")) return { empty: true };
  const missing = texts.some((t) => t.trim() === "");
  const problems = texts.map((t, i) => (t.trim() === "" ? `Give ${names.join(" and ")}, or leave all empty` : numberProblem(parts[i], t)));
  if (missing || problems.some((p) => p !== null)) return { problems };
  return { value: texts.map(Number) };
}

/** A value written as JSON (a field of a kind the form has no input for): the value, or why not. */
export function jsonValue(text: string): { value: Json } | { problem: string } {
  try {
    return { value: JSON.parse(text) as Json };
  } catch {
    return { problem: "Not JSON: write it as JSON, e.g. 2, \"text\", [1, 2] or {\"a\": 1}" };
  }
}
