// "What it adds" (plan 30, §3b decision 1): the plugin's card in Settings → Plugins and the Add
// dialog list every kind of contribution its manifest has, one line per place, each saying where
// it shows in LBD's own words for the place. Read from the manifest only: nothing of the plugin
// runs. tests/adds.test.mjs checks that every kind of the manifest (manifest.py `Contributions`)
// gets a line.

import type { Contribution, Plugin } from "./plugins";

const quoted = (xs: { title: string }[]) => xs.map((x) => `“${x.title}”`).join(", ");

/** ".csv", ".csv or .txt", ".a, .b or .c". */
function endings(suffixes: string[]): string {
  const s = suffixes.length ? suffixes : [".lbd"];
  return s.length < 2 ? s[0] : `${s.slice(0, -1).join(", ")} or ${s[s.length - 1]}`;
}

/** LBD's plot types by the names its menus show, a plugin's by its own name. */
const KIND_WORDS: Record<string, string> = { curve: "curves", heatmap: "heat maps", scatter: "scatter plots", matrix: "matrices", bars: "bars", bars3d: "3D bars", histogram: "histograms" };
const kindWords = (kinds: string[] | undefined) => (kinds ?? []).map((k) => KIND_WORDS[k] ?? k).join(", ");

/** "<place>: “A”, “B”", or "<place> → A" for one item of a menu (`menu`). */
function line(place: string, items: { title: string }[], menu = false): string {
  return menu && items.length === 1 ? `${place} → ${items[0].title}` : `${place}: ${quoted(items)}`;
}

/** Items grouped by a key, in the order first seen. */
function groupBy<T>(items: T[], key: (x: T) => string): [string, T[]][] {
  const out = new Map<string, T[]>();
  for (const x of items) out.set(key(x), [...(out.get(key(x)) ?? []), x]);
  return [...out];
}

/** What a plugin adds, in words, for its card and the Add dialog (from its manifest). */
export function addsOf(plugin: Plugin): string[] {
  const p = plugin.parts;
  const out: string[] = [];
  const add = (cond: unknown, text: () => string) => cond && out.push(text());
  const tools = `☰ → Tools → ${plugin.name}`;

  // menus and pages
  add(p.commands.length || p.actions.length, () => line(tools, [...p.commands, ...p.actions] as Contribution[]));
  const windows = p.pages.filter((w) => w.opens === "window");
  const ownPages = p.pages.filter((w) => w.opens !== "window");
  add(windows.length, () => `${tools}: ${quoted(windows)} (${windows.length === 1 ? "a floating window" : "floating windows"})`);
  add(ownPages.length, () => `The top bar and ${tools}: ${quoted(ownPages)} (${ownPages.length === 1 ? "a page of its own" : "pages of its own"})`);
  for (const [suffixes, actions] of groupBy(p.file_actions, (a) => endings(a.suffixes.length || !a.converter ? a.suffixes : p.converters.find((c) => c.name === a.converter)?.suffixes ?? [])))
    out.push(line(`A ${suffixes} file's right-click`, actions, true));
  add(p.actions.length, () => line("Several selected files' right-click in the Library", p.actions));
  for (const [suffixes, readers] of groupBy(p.readers, (r) => endings(r.suffixes)))
    out.push(`A ${suffixes} file's right-click → Open in Explore (read-only, not converted): ${quoted(readers)}`);
  for (const [suffixes, converters] of groupBy(p.converters, (c) => endings(c.suffixes)))
    out.push(`Converts ${suffixes} files to .lbd (a file's right-click → Convert to .lbd…, the Library's status line → Show…, and lbd convert in a terminal): ${quoted(converters)}`);

  // side bars, the Library, the Inspector, the status bar
  for (const side of ["left", "right"] as const) {
    const views = p.views.filter((v) => v.side === side);
    add(views.length, () => `The ${side} bar (${[...new Set(views.flatMap((v) => v.pages.map((pg) => pageWords(plugin, pg))))].join(", ")}): ${quoted(views)}`);
  }
  add(p.extractors.length, () => `Library columns (right-click the column titles): ${quoted(p.extractors.flatMap((e) => e.columns ?? []))}`);
  add(p.inspector_tabs.length, () => `The Inspector (${[...new Set(p.inspector_tabs.flatMap((t) => t.pages.map((pg) => pageWords(plugin, pg))))].join(", ")}): ${quoted(p.inspector_tabs)}`);
  add(p.status_items.length, () => `The status bar: ${p.status_items.length} item${p.status_items.length === 1 ? "" : "s"}`);

  // Explore
  add(p.operations.length, () => line("Explore → Processing → + Add operation", p.operations));
  add(p.analyses.length, () => line("Explore → Processing → Analysis", p.analyses));
  add(p.value_forms.length, () => line("Explore → Complex values", p.value_forms));

  // Figure and exports
  add(p.plot_types.length, () => `Figure and Explore → Plot type: ${quoted(p.plot_types)}${p.plot_types.some((t) => Object.keys(t.options ?? {}).length) ? " (its options under Figure → Data)" : ""}`);
  add(p.drawing_additions.length, () => `Figure → Data → + Add drawing: ${p.drawing_additions.map((d) => `“${d.title}”${d.offered_on?.length ? ` (on ${kindWords(d.offered_on)})` : ""}`).join(", ")}`);
  add(p.plot_options.length, () => `Figure → Data: ${p.plot_options.map((o) => `“${o.title}” (on ${kindWords(o.kinds)})`).join(", ")}`);
  add(p.axis_formats.length, () => line("Figure → Axes → Labels", p.axis_formats));
  add(p.exporters.length, () => line("Figure → Export", p.exporters));
  const dataExports = p.exporters.filter((e) => e.takes !== "figure");
  add(dataExports.length, () => line("Explore → Save as CSV… → Other formats", dataExports));

  // looks
  add(p.style_presets.length, () => line("Styles → presets", p.style_presets));
  add(p.themes.length, () => line("Settings → General → Colours", p.themes));

  // background work and settings
  add(p.automations.length, () => `Background automation, off until turned on for a folder in Settings → ${plugin.name}: ${quoted(p.automations)}`);
  add(Object.keys(plugin.settings).length, () => `Settings → ${plugin.name}: ${Object.keys(plugin.settings).length} setting${Object.keys(plugin.settings).length === 1 ? "" : "s"}`);
  return out;
}

/** A work page's name in these lines: LBD's pages, or one of the plugin's own by its title. */
function pageWords(plugin: Plugin, page: string): string {
  const own = { library: "Library", explore: "Explore", figure: "Figure" } as Record<string, string>;
  return own[page] ?? plugin.parts.pages.find((p) => p.name === page)?.title ?? page;
}
