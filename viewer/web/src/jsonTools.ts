// The JSON editor's checks and helpers (plan 20a §7.4, §11.12), kept apart from the editor so they
// can be tested with plain Node (tests/jsonTools.test.mjs).
//
// Apply checks in two steps and applies nothing when either finds a problem:
//   1. the format: is it JSON (no comments, no trailing commas, no key twice)? (jsonc-parser)
//   2. the settings: the server's check answers [{path, message}], each marked where it is.
// Format writes the JSON with 2 spaces, every object one key per line, short lists of plain values
// on one line when they fit the editor's width, keys in their order (formatJson).

import { findNodeAtLocation, getLocation, parse, parseTree, printParseErrorCode } from "jsonc-parser";
import type { Node, ParseError } from "jsonc-parser";

/** A problem at a place in the text: `from`/`to` are character offsets. */
export interface Mark {
  from: number;
  to: number;
  message: string;
}

/** A problem the server found in a setting: `path` like `figure.font.size_pt` or `annotations[2].kwargs`. */
export interface Problem {
  path: string;
  message: string;
}

const ERROR_TEXT: Record<string, string> = {
  InvalidSymbol: "not JSON here",
  InvalidNumberFormat: "not a number",
  PropertyNameExpected: "a key in double quotes expected",
  ValueExpected: "a value expected",
  ColonExpected: "a colon (:) expected after the key",
  CommaExpected: "a comma expected between the items",
  CloseBraceExpected: "a closing } expected",
  CloseBracketExpected: "a closing ] expected",
  EndOfFileExpected: "nothing may follow the end of the JSON",
  InvalidCommentToken: "JSON has no comments",
  UnexpectedEndOfComment: "JSON has no comments",
  UnexpectedEndOfString: "a text isn't closed with a double quote",
  UnexpectedEndOfNumber: "a number isn't finished",
  InvalidUnicode: "a wrong \\u escape",
  InvalidEscapeCharacter: "a wrong escape after \\",
  InvalidCharacter: "a character that isn't allowed in a text (e.g. a line break)",
};

/** Line and column (both from 1) of an offset, for messages. */
export function lineCol(text: string, offset: number): { line: number; col: number } {
  const before = text.slice(0, offset);
  const line = before.split("\n").length;
  return { line, col: offset - before.lastIndexOf("\n") };
}

/** The text read as JSON, or the places where it isn't JSON (incl. a key given twice). */
export function checkFormat(text: string): { value?: unknown; marks: Mark[] } {
  if (!text.trim()) return { marks: [{ from: 0, to: 0, message: "empty: write a JSON value" }] };
  const errors: ParseError[] = [];
  const value = parse(text, errors, { disallowComments: true, allowTrailingComma: false, allowEmptyContent: false });
  // the first problem only: the ones after it usually follow from it (a missing comma makes the
  // next key "unexpected" too)
  const marks: Mark[] = errors.slice(0, 1).map((e) => {
    const code = printParseErrorCode(e.error);
    return { from: e.offset, to: e.offset + Math.max(e.length, 1), message: ERROR_TEXT[code] ?? code };
  });
  // trailing commas: jsonc-parser with allowTrailingComma false reports them as ValueExpected /
  // PropertyNameExpected; say what it is
  for (const m of marks) {
    const after = text.slice(m.from).trimStart()[0];
    const before = text.slice(0, m.from).trimEnd().slice(-1);
    if (before === "," && (after === "}" || after === "]")) m.message = "a comma before the end: JSON allows none";
  }
  if (!marks.length) {
    const tree = parseTree(text, [], { disallowComments: true });
    if (tree) marks.push(...duplicateKeys(tree));
  }
  return marks.length ? { marks } : { value, marks };
}

function duplicateKeys(node: Node): Mark[] {
  const out: Mark[] = [];
  if (node.type === "object") {
    const seen = new Map<string, Node>();
    for (const prop of node.children ?? []) {
      const key = prop.children?.[0];
      if (!key) continue;
      const name = String(key.value);
      if (seen.has(name)) {
        out.push({ from: key.offset, to: key.offset + key.length, message: `"${name}" is given twice; keep one` });
      } else {
        seen.set(name, key);
      }
    }
  }
  for (const child of node.children ?? []) out.push(...duplicateKeys(child));
  return out;
}

/** `figure.font.size_pt` or `annotations[2].kwargs` as a path of keys and indices. `prefix`
 * (e.g. "annotations"): the part the edited text doesn't hold (it holds that list itself). */
export function parsePath(path: string, prefix = ""): (string | number)[] {
  let p = path;
  if (prefix && (p === prefix || p.startsWith(prefix + ".") || p.startsWith(prefix + "["))) {
    p = p.slice(prefix.length).replace(/^\./, "");
  }
  const out: (string | number)[] = [];
  for (const m of p.matchAll(/([^.[\]]+)|\[(\d+)\]/g)) {
    if (m[2] !== undefined) out.push(Number(m[2]));
    else out.push(m[1]);
  }
  return out;
}

/** The server's problems marked where they are: at the key named by the path, or at the nearest
 * part of the path that exists (a misspelt key: at the key itself). */
export function placeProblems(text: string, problems: Problem[], prefix = ""): Mark[] {
  const tree = parseTree(text, [], { disallowComments: true });
  return problems.map((pr) => {
    if (!tree) return { from: 0, to: 0, message: pr.message };
    let path = parsePath(pr.path, prefix);
    while (path.length) {
      const node = findNodeAtLocation(tree, path);
      if (node) {
        // a property's value: mark its key (the line), else the value itself
        const parent = node.parent;
        const target = parent?.type === "property" && parent.children?.[0] ? parent.children[0] : node;
        return { from: target.offset, to: target.offset + target.length, message: pr.message };
      }
      path = path.slice(0, -1);
    }
    return { from: tree.offset, to: tree.offset + 1, message: pr.message };
  });
}

/** The JSON written readably (plan 26 item 2), keys in their order, 2 spaces per level:
 * - every object one key per line, however short, so a structure is never hidden in one line and
 *   two alike items look alike;
 * - a list of plain numbers, texts, true/false or null on one line when that line fits in `width`
 *   characters (the editor's width), else one item per line; a list holding objects or lists
 *   always one item per line. */
export function formatJson(value: unknown, width = 80): string {
  const plain = (x: unknown) => x === null || typeof x !== "object";
  const write = (v: unknown, indent: string, used: number): string => {
    if (Array.isArray(v)) {
      if (!v.length) return "[]";
      if (v.every(plain)) {
        const line = `[${v.map((x) => JSON.stringify(x) ?? "null").join(", ")}]`;
        if (used + line.length + 1 <= width) return line;     // + 1: the comma after it
      }
      const inner = indent + "  ";
      return `[\n${v.map((x) => inner + write(x, inner, inner.length)).join(",\n")}\n${indent}]`;
    }
    if (v !== null && typeof v === "object") {
      const entries = Object.entries(v).filter(([, x]) => x !== undefined);
      if (!entries.length) return "{}";
      const inner = indent + "  ";
      return `{\n${entries
        .map(([k, x]) => {
          const head = `${inner}${JSON.stringify(k)}: `;
          return head + write(x, inner, head.length);
        })
        .join(",\n")}\n${indent}}`;
    }
    return JSON.stringify(v) ?? "null";
  };
  return write(value, "", 0);
}

/** Where the cursor is: the path of the object it is in, and whether a key is being typed. */
export function whereAt(text: string, offset: number): { path: (string | number)[]; key: boolean; inArray: boolean } {
  const loc = getLocation(text, offset);
  const path = [...loc.path];
  if (loc.isAtPropertyKey) {
    path.pop();                                   // the key being typed
    return { path, key: true, inArray: false };
  }
  // a value: the path ends with its key
  return { path, key: false, inArray: typeof path[path.length - 1] === "number" };
}

/** Problems in a message from the server, if it sent any (400 answers carry `problems`). */
export function problemsOf(e: unknown): Problem[] | null {
  const p = (e as { problems?: unknown } | null)?.problems;
  return Array.isArray(p) ? (p as Problem[]) : null;
}

// ---- suggestions -------------------------------------------------------------------------

/** One suggestion: the key or value to insert, and a short text shown beside it. */
export interface Suggestion {
  label: string;
  detail?: string;
}

/** A JSON schema node (pydantic's model_json_schema), as far as suggestions need it. */
export interface SchemaNode {
  $ref?: string;
  anyOf?: SchemaNode[];
  properties?: Record<string, SchemaNode>;
  additionalProperties?: SchemaNode | boolean;
  items?: SchemaNode;
  enum?: unknown[];
  type?: string;
  description?: string;
  $defs?: Record<string, SchemaNode>;
  [k: string]: unknown;
}

function deref(node: SchemaNode | undefined, defs: Record<string, SchemaNode>): SchemaNode | undefined {
  if (!node) return undefined;
  if (node.$ref) return defs[node.$ref.split("/").pop()!];
  const inner = node.anyOf?.find((x) => x.$ref || x.properties || x.enum);
  if (inner) return { ...deref(inner, defs), description: node.description ?? inner.description };
  return node;
}

/** The schema node at a path of keys (positions in lists skipped into `items`, map keys into
 * `additionalProperties`), or undefined. */
export function schemaAt(schema: SchemaNode, path: (string | number)[]): SchemaNode | undefined {
  const defs = schema.$defs ?? {};
  let node: SchemaNode | undefined = schema;
  for (const k of path) {
    node = deref(node, defs);
    if (!node) return undefined;
    if (typeof k === "number") node = node.items;
    else if (node.properties?.[k]) node = node.properties[k];
    else if (typeof node.additionalProperties === "object") node = node.additionalProperties;
    else if (node["x-partial-of"]) node = defs[String(node["x-partial-of"])]?.properties?.[k];
    else return undefined;
  }
  return deref(node, defs);
}

/** Suggestions in a style: its settings' names (with their descriptions) where a key is typed, the
 * allowed values (an `enum`) where a value is, matplotlib's setting names in `rcparams`. */
export function styleSuggestions(schema: SchemaNode, rcparams: string[], where: { path: (string | number)[]; key: boolean }): Suggestion[] {
  const { path, key } = where;
  if (key && path.length === 1 && path[0] === "rcparams") return rcparams.map((k) => ({ label: k }));
  const node = schemaAt(schema, key ? path : path);
  if (!node) return [];
  if (key) {
    let props = node.properties;
    if (!props && node["x-partial-of"]) props = schema.$defs?.[String(node["x-partial-of"])]?.properties;
    return Object.entries(props ?? {}).map(([k, v]) => ({ label: k, detail: (v.description as string | undefined) ?? "" }));
  }
  const values = node.enum ?? node.anyOf?.flatMap((x) => x.enum ?? []);
  return (values ?? []).filter((v): v is string => typeof v === "string").map((v) => ({ label: v }));
}

const CALL_KEYS: Suggestion[] = [
  { label: "method", detail: "a matplotlib method of the target, e.g. axhline" },
  { label: "patch", detail: "a shape (matplotlib.patches), e.g. Rectangle" },
  { label: "args", detail: "its positional arguments, a list" },
  { label: "kwargs", detail: "its keyword arguments, an object" },
  { label: "on", detail: "what it is called on (default: axes)" },
  { label: "mark", detail: "a mark LBD draws: vline, hline, span, text, arrow, letter" },
];

/** Suggestions in `annotations` (a list of calls and marks): the keys of an item, `on`'s targets,
 * the methods of the item's target, patch classes, mark kinds. `items`: the list as far as it
 * can be read (to know an item's `on`). */
export function annotationSuggestions(words: { targets: string[]; methods: Record<string, string[]>; patches: string[]; marks: string[] },
  where: { path: (string | number)[]; key: boolean }, items: unknown): Suggestion[] {
  const { path, key } = where;
  if (typeof path[0] !== "number") return [];
  if (key && path.length === 1) return CALL_KEYS;
  if (key || path.length !== 2) return [];
  const item = Array.isArray(items) ? (items[path[0]] as Record<string, unknown> | undefined) : undefined;
  const target = typeof item?.on === "string" ? item.on : "axes";
  switch (path[1]) {
    case "on":
      return words.targets.map((t) => ({ label: t }));
    case "method":
      return (words.methods[target] ?? []).map((m) => ({ label: m, detail: `on ${target}` }));
    case "patch":
      return words.patches.map((p) => ({ label: p }));
    case "mark":
      return words.marks.map((m) => ({ label: m }));
  }
  return [];
}
