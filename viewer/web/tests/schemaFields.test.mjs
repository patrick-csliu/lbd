// What SchemaForm draws for a JSON Schema node (src/schemaFields.ts, plan 30 step 0c): one test per
// field kind, LBD's keywords (x-lbd-kind, x-lbd-unit-from), and the checks of typed values.
// Run with `npm test` (plain Node, which reads the TypeScript file directly).
import assert from "node:assert/strict";
import { test } from "node:test";

import { fieldOf, fieldValueText, jsonValue, numberProblem, pairValue, rangeText, shownValue, shownFields } from "../src/schemaFields.ts";

test("bool: type boolean", () => {
  const f = fieldOf({ type: "boolean", default: true });
  assert.equal(f.kind, "bool");
  assert.equal(f.nullable, false);
});

test("choice: enum, its values as given; nullable with anyOf null", () => {
  assert.deepEqual(fieldOf({ enum: ["paren", "bracket", "slash"] }).choices, ["paren", "bracket", "slash"]);
  const f = fieldOf({ anyOf: [{ enum: [1, 2] }, { type: "null" }], title: "Order" });
  assert.equal(f.kind, "choice");
  assert.equal(f.nullable, true);
  assert.deepEqual(f.choices, [1, 2]);
  assert.equal(f.node.title, "Order");
});

test("choice: oneOf of consts, each shown by its title (the value without one)", () => {
  const f = fieldOf({ type: "string", title: "Start from", default: "view",
                      oneOf: [{ const: "cursors", title: "Cursors" }, { const: "view", title: "Visible range" }, { const: "all" }] });
  assert.equal(f.kind, "choice");
  assert.deepEqual(f.choices, ["cursors", "view", "all"]);
  assert.deepEqual(f.labels, ["Cursors", "Visible range", "all"]);
  assert.equal(f.node.title, "Start from");
  assert.equal(fieldValueText(f, "view"), "Visible range");
  assert.equal(fieldValueText(f, "other"), "other");
  const auto = fieldOf({ oneOf: [{ const: 1, title: "One" }, { const: 2, title: "Two" }, { type: "null" }] });
  assert.equal(auto.kind, "choice");
  assert.equal(auto.nullable, true);
  assert.deepEqual(auto.labels, ["One", "Two"]);
  assert.deepEqual(fieldOf({ enum: ["a", "b"] }).labels, ["a", "b"]);
});

test("number: number or integer, nullable with a type list; x-lbd-unit-from kept", () => {
  assert.equal(fieldOf({ type: "integer", minimum: 1 }).kind, "number");
  const f = fieldOf({ type: ["number", "null"], "x-lbd-unit-from": "x" });
  assert.equal(f.kind, "number");
  assert.equal(f.nullable, true);
  assert.equal(f.unitFrom, "x");
  assert.equal(fieldOf({ type: "number" }).unitFrom, null);
});

test("number: typed text checked against the range", () => {
  const node = { type: "integer", minimum: 1, maximum: 100 };
  assert.equal(rangeText(node), "From 1 to 100");
  assert.equal(numberProblem(node, "abc"), "Not a number");
  assert.equal(numberProblem(node, "2.5"), "A whole number");
  assert.equal(numberProblem(node, "200"), "Outside the range: from 1 to 100");
  assert.equal(numberProblem(node, " 50 "), null);
  assert.equal(rangeText({ type: "number", exclusiveMinimum: 0 }), "Above 0");
});

test("text: type string; x-choices names the list it offers", () => {
  const f = fieldOf({ anyOf: [{ type: "string", "x-choices": "cmap" }, { type: "null" }], description: "Colour map" });
  assert.equal(f.kind, "text");
  assert.equal(f.nullable, true);
  assert.equal(f.node["x-choices"], "cmap");
  assert.equal(f.node.description, "Colour map");
});

test("file: x-lbd-kind file", () => {
  assert.equal(fieldOf({ type: "string", "x-lbd-kind": "file" }).kind, "file");
});

test("range: x-lbd-kind range, two numbers named from and to (or their titles)", () => {
  const f = fieldOf({ type: "array", items: { type: "number", minimum: 0 }, minItems: 2, maxItems: 2, "x-lbd-kind": "range", "x-lbd-unit-from": "x" });
  assert.equal(f.kind, "range");
  assert.deepEqual(f.names, ["from", "to"]);
  assert.equal(f.parts[0].minimum, 0);
  assert.equal(f.unitFrom, "x");
  const g = fieldOf({ type: "array", prefixItems: [{ type: "number", title: "start" }, { type: "number", title: "stop" }], "x-lbd-kind": "range" });
  assert.deepEqual(g.names, ["start", "stop"]);
});

test("point: x-lbd-kind point, named x and y", () => {
  const f = fieldOf({ type: "array", items: { type: "number" }, "x-lbd-kind": "point" });
  assert.equal(f.kind, "point");
  assert.deepEqual(f.names, ["x", "y"]);
});

test("range and point: both numbers, or none", () => {
  const parts = [{ type: "number", minimum: 0 }, { type: "number" }];
  const names = ["from", "to"];
  assert.deepEqual(pairValue(["", " "], parts, names), { empty: true });
  assert.deepEqual(pairValue(["1", "2.5"], parts, names), { value: [1, 2.5] });
  assert.deepEqual(pairValue(["1", ""], parts, names), { problems: [null, "Give from and to, or leave all empty"] });
  assert.deepEqual(pairValue(["-1", "x"], parts, names), { problems: ["Outside the range: from 0", "Not a number"] });
});

test("list: type array, each item its own field", () => {
  const f = fieldOf({ type: "array", items: { $ref: "#/$defs/Mode" } }, { Mode: { enum: ["a", "b"] } });
  assert.equal(f.kind, "list");
  assert.deepEqual(fieldOf(f.item).choices, ["a", "b"]);
});

test("group: an object with properties, through $ref", () => {
  const defs = { Legend: { type: "object", properties: { show: { type: "boolean" } }, description: "The legend" } };
  const f = fieldOf({ $ref: "#/$defs/Legend" }, defs);
  assert.equal(f.kind, "group");
  assert.ok(f.node.properties.show);
});

test("json: a node with no field of its own says why; an unknown x-lbd-kind too", () => {
  assert.equal(fieldOf({}).kind, "json");
  assert.match(fieldOf({}).why, /no type/);
  assert.match(fieldOf({ anyOf: [{ type: "string" }, { type: "number" }] }).why, /one of several kinds/);
  const f = fieldOf({ type: "string", "x-lbd-kind": "colour" });
  assert.equal(f.kind, "json");
  assert.match(f.why, /x-lbd-kind 'colour' is not one LBD knows \(range, point, file\)/);
  assert.deepEqual(jsonValue("[1, 2]"), { value: [1, 2] });
  assert.ok("problem" in jsonValue("[1,"));
});

test("shownValue: what a placeholder says", () => {
  assert.equal(shownValue(undefined), "");
  assert.equal(shownValue(null), "automatic");
  assert.equal(shownValue(false), "no");
  assert.equal(shownValue([1, 2]), "[1,2]");
  assert.equal(shownValue(6), "6");
});

test("a form shows a field only for the choice it belongs to, and folds the advanced ones", () => {
  const node = {
    properties: {
      model: { enum: ["line", "polynomial"], default: "line" },
      degree: { type: "integer", "x-lbd-show-when": { model: "polynomial" } },
      refits: { type: "integer", "x-lbd-advanced": true },
      held: { "x-lbd-kind": "constraints" },
    },
  };
  assert.deepEqual(shownFields(node, undefined), { plain: ["model"], more: ["refits"] });
  assert.deepEqual(shownFields(node, { model: "polynomial" }), { plain: ["model", "degree"], more: ["refits"] });
});
