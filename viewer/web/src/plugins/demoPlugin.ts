// The plugin layout experiment (plan 30, branch plugin-design): where plugins would appear in the
// viewer. Nothing here is real plugin support. `DEMO` stands in for what the server would send
// about one installed plugin (its manifest, research report 04's form); the switch below stands in
// for turning it on and off (kept in this browser only). Every action only says what it would do.

import { useSyncExternalStore } from "react";

/** One command a plugin adds (☰ → Tools, right-click menus, the selected file's actions box). */
export interface PluginCommand {
  id: string;
  title: string;
  /** what it would do, said when it is chosen in this experiment */
  does: string;
}

/** A list a plugin shows in a side bar view or a Library section: LBD draws it. */
export interface PluginListItem {
  label: string;
  count?: number;
  detail?: string;
}

export interface PluginView {
  id: string;
  title: string;
  /** a short glyph for the activity bar (a real plugin would bring a small SVG icon) */
  icon: string;
  side: "left" | "right";
  items: PluginListItem[];
}

export interface PluginField {
  id: string;
  type: "number" | "choice" | "boolean" | "range" | "text";
  title: string;
  unit?: string;
  options?: string[];
  value: string | number | boolean;
  help?: string;
}

export interface PluginManifest {
  id: string;
  name: string;
  version: string;
  author: string;
  source: string;
  description: string;
  declares: { network: string; files: string; extra: string };
  /** what it adds, in words, for Settings → Plugins */
  adds: string[];
  menuCommands: PluginCommand[];
  fileCommands: PluginCommand[];
  views: PluginView[];
  librarySection: { title: string; items: PluginListItem[] };
  analysis: { title: string; fields: PluginField[]; results: { columns: string[]; rows: string[][] } };
  inspectorTab: { title: string; lines: [string, string][] };
  exporters: { title: string; suffix: string }[];
  statusItem: string;
  theme: { name: string; accent: string };
  settings: PluginField[];
}

export const DEMO: PluginManifest = {
  id: "lbd-demo",
  name: "LBD Demo (every place)",
  version: "0.1.0",
  author: "LBD developers",
  source: "Added from a folder: lbd-demo (development)",
  description:
    "Puts one item in every place a plugin can use, so the layout can be checked. It does nothing real: each button says what it would do.",
  declares: { network: "Doesn't use the internet", files: "Reads only the files you give it", extra: "Writes nothing into data files" },
  adds: [
    "☰ menu: Tools ▸ LBD Demo (3 commands)",
    "Left side bar: the view “Demo runs”",
    "Right side bar: the view “Demo results”",
    "Library: the section “Demo groups”, and an actions box for the selected file",
    "Right-click on a file: 2 commands",
    "Explore: the analysis “Demo peak fit” and the inspector tab “Demo”",
    "Figure: the export format “Demo table (.csv)”",
    "Status bar: one item; Jobs: its long work",
    "A colour theme: “Demo sunset”",
  ],
  menuCommands: [
    { id: "convert-folder", title: "Convert a folder…", does: "convert every file it can read in a folder into new .lbd files" },
    { id: "fit-selected", title: "Fit every selected file…", does: "fit each selected file and save one summary file" },
    { id: "summary", title: "Make a summary of selected files", does: "write a new .lbd with one row per file" },
  ],
  fileCommands: [
    { id: "convert", title: "Convert to .lbd…", does: "make a new .lbd file from this one" },
    { id: "fit-file", title: "Fit this file", does: "open it in Explore with its fit" },
  ],
  views: [
    {
      id: "runs",
      title: "Demo runs",
      icon: "◎",
      side: "left",
      items: [
        { label: "Cooldown 12", count: 41, detail: "2026-11" },
        { label: "Cooldown 11", count: 128, detail: "2026-10" },
        { label: "Cooldown 10", count: 77, detail: "2026-09" },
        { label: "Unsorted", count: 9 },
      ],
    },
    {
      id: "results",
      title: "Demo results",
      icon: "Σ",
      side: "right",
      items: [
        { label: "Peak fit · row 1", detail: "centre 7.00012 GHz ± 3 kHz" },
        { label: "Peak fit · row 2", detail: "centre 7.00011 GHz ± 3 kHz" },
        { label: "Peak fit · row 3", detail: "2 points in range; needs at least 6" },
      ],
    },
  ],
  librarySection: {
    title: "Demo groups",
    items: [
      { label: "Fitted", count: 59 },
      { label: "Not fitted yet", count: 12 },
      { label: "Fit failed", count: 1 },
    ],
  },
  analysis: {
    title: "Demo peak fit",
    fields: [
      { id: "range", type: "range", title: "Fit range", unit: "GHz", value: "6.995 – 7.005", help: "From the cursors, the visible range, or all" },
      { id: "background", type: "choice", title: "Background", options: ["Constant", "Linear", "None"], value: "Constant" },
      { id: "width", type: "number", title: "Start width", unit: "MHz", value: 0.5 },
      { id: "errors", type: "boolean", title: "Show errors", value: true },
    ],
    results: {
      columns: ["Row", "Centre", "Width", "Points"],
      rows: [
        ["1", "7.00012 GHz ± 3 kHz", "0.58 MHz ± 0.02", "201"],
        ["2", "7.00011 GHz ± 3 kHz", "0.59 MHz ± 0.02", "201"],
        ["3", "⚠ 2 points in the fit range; this fit needs at least 6", "", "2"],
      ],
    },
  },
  inspectorTab: {
    title: "Demo",
    lines: [
      ["Panel", "1 of 1"],
      ["Traces shown", "21"],
      ["Last demo fit", "12:04, 3 rows"],
    ],
  },
  exporters: [{ title: "Demo table", suffix: ".csv" }],
  statusItem: "Demo: ready",
  theme: { name: "Demo sunset", accent: "#c2571a" },
  settings: [
    { id: "decimals", type: "number", title: "Digits shown in results", value: 4, help: "How many significant digits the results table shows" },
    { id: "mode", type: "choice", title: "Start values from", options: ["Cursors", "Visible range", "Whole data"], value: "Cursors" },
    { id: "folder", type: "text", title: "Folder for summaries", value: "(next to the first file)" },
    { id: "notify", type: "boolean", title: "Say when a long fit is done", value: true },
  ],
};

// ---- the plugin's on/off switch (this browser only; the real one is kept beside the plugin) ----

const KEY = "lbd-demo-plugin-on";
const listeners = new Set<() => void>();

function read(): boolean {
  try {
    return localStorage.getItem(KEY) === "on"; // off until turned on: LBD as without plugins (plan 30 §3b)
  } catch {
    return false; // storage unavailable: off
  }
}

let on = read();

export function demoOn(): boolean {
  return on;
}

export function setDemoOn(next: boolean): void {
  on = next;
  try {
    localStorage.setItem(KEY, next ? "on" : "off");
  } catch {
    /* not remembered */
  }
  listeners.forEach((l) => l());
}

/** True while the demo plugin is on; pages redraw when it is turned on or off. */
export function useDemoPlugin(): boolean {
  return useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    demoOn,
    demoOn,
  );
}

/** What a demo command says instead of doing it. */
export function demoSays(command: { title: string; does: string }): string {
  return `${DEMO.name}: “${command.title}” would ${command.does}. (Layout experiment: nothing was done.)`;
}
