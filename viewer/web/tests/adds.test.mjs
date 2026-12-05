// A plugin's card and the Add dialog list everything it adds (src/plugins/adds.ts; plan 30h review,
// finding 1): every kind of the manifest's contributions gets a line saying where it shows. Run
// with `npm test`.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { addsOf } from "../src/plugins/adds.ts";

// the kinds of `class Contributions` in lbd/plugins/manifest.py, in its order
const manifest = readFileSync(new URL("../../../languages/python/src/lbd/plugins/manifest.py", import.meta.url), "utf8");
const body = manifest.slice(manifest.indexOf("class Contributions("), manifest.indexOf("def items(", manifest.indexOf("class Contributions(")));
const KINDS = [...body.matchAll(/^ {4}(\w+): List\[/gm)].map((m) => m[1]);

/** One item of `kind`, titled after it, with what each kind needs. */
function item(kind) {
  const title = `T-${kind}`;
  const base = { name: kind, title };
  const more = {
    file_actions: { suffixes: [".x"] },
    views: { side: "left", pages: ["explore"] },
    inspector_tabs: { pages: ["figure"] },
    exporters: { suffix: ".csv", takes: "table" },
    pages: { opens: "page", kind: "work", files: false, file_kinds: [] },
    converters: { suffixes: [".x"] },
    readers: { suffixes: [".x"] },
    automations: { suffixes: [".lbd"] },
    plot_options: { kinds: ["curve"], options: {} },
    drawing_additions: { offered_on: ["curve"] },
    extractors: { columns: [{ name: "c", title: `T-${kind}` }] },
    status_items: {},
  };
  return { ...base, ...(more[kind] ?? {}) };
}

function pluginWith(kinds) {
  const parts = Object.fromEntries(KINDS.map((k) => [k, kinds.includes(k) ? [item(k)] : []]));
  return { id: "lbd-t", name: "T", version: "1", info: {}, parts, settings: {} };
}

test("the manifest's kinds are read", () => {
  assert.ok(KINDS.length >= 20, `found ${KINDS.join(", ")}`);
  assert.ok(KINDS.includes("readers") && KINDS.includes("plot_options"));
});

test("every kind of contribution gets a line of its own", () => {
  for (const kind of KINDS) {
    const lines = addsOf(pluginWith([kind]));
    assert.ok(lines.length > 0, `${kind}: no line`);
    // its title (a status item has none: counted)
    if (kind === "status_items") assert.match(lines.join("\n"), /status bar: 1 item/);
    else assert.match(lines.join("\n"), new RegExp(`T-${kind}`), `${kind}: ${lines.join(" | ")}`);
  }
});

test("each line says where it shows, in LBD's words", () => {
  const lines = (kind, extra = {}) => addsOf({ ...pluginWith([]), name: "LBD Demo", parts: { ...pluginWith([]).parts, [kind]: [{ ...item(kind), ...extra }] } });
  assert.deepEqual(lines("themes", { title: "Demo sunset" }), ["Settings → General → Colours: “Demo sunset”"]);
  assert.deepEqual(lines("pages", { title: "Demo window", opens: "window" }), ["☰ → Tools → LBD Demo: “Demo window” (a floating window)"]);
  assert.deepEqual(lines("file_actions", { title: "Convert to .lbd…", suffixes: [".demo.txt"] }), ["A .demo.txt file's right-click → Convert to .lbd…"]);
  assert.match(lines("inspector_tabs").join(), /^The Inspector \(Figure\)/);
  assert.match(lines("operations").join(), /^Explore → Processing → \+ Add operation/);
  assert.match(lines("plot_types").join(), /^Figure and Explore → Plot type/);
  assert.match(lines("extractors").join(), /^Library columns/);
});
