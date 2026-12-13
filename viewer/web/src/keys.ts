// Every key LBD knows, by page (plan 35 §1): the one source of ☰ → Keyboard shortcuts…, of the
// Explore plot's "?" list (cursors.ts HELP), and of the keys a plugin's function can't have (a
// key LBD uses on that page, or everywhere). A key added to LBD is added here, with its `combos`
// when it has Ctrl, Alt or ⌘ (the only keys a plugin's function may have), so a plugin key can't
// take it. docs/viewer/index.md lists the same keys for the reader.

/** The pages a key can belong to; "everywhere" holds the keys that work on every page. */
export type KeyPage = "everywhere" | "library" | "explore" | "figure";

/** One row: the keys as shown, what they do; `combos`: the same keys in KeyboardShortcuts.tsx's
 * form ("Mod+S": Ctrl+S, and ⌘S on macOS), for the clash check of plugin keys. */
export interface KeyRow {
  keys: string;
  what: string;
  combos?: string[];
}

/** The mouse and keys of an Explore plot (also its "?" list). */
export const EXPLORE_PLOT_KEYS: [string, string][] = [
  ["Click", "cursor 1 there, on the nearest stored point (maps: the cell)"],
  ["Shift + click", "cursor 2: a range, with differences and means"],
  ["Arrow keys", "move the active cursor along the data (a scatter plot has no next point: they do nothing)"],
  ["Drag a cursor", "move it; a cursor on a trace stays on that trace"],
  ["Alt + click or drag", "a free position, not on the data"],
  ["Drag or click in a cut (maps)", "the cursor nearest the mouse moves along that cut only: above the map across, beside it up and down"],
  ["Drag elsewhere", "zoom to a box (a flat box: one axis)"],
  ["Right or middle drag", "pan"],
  ["Wheel", "zoom (Shift: horizontal only, Alt: vertical only)"],
  ["On an axis (its numbers)", "wheel: zoom that axis only; drag: move it; double-click: show all of it"],
  ["Double-click ⟲ Reset view", "show everything and follow the data again"],
  ["Right-click, Shift + F10 or the Menu key", "menu: cursors, max, min, peak, cuts, Save row / column / trace as .lbd"],
  ["← →", "move the active cursor one stored point (Shift: 10)"],
  ["↑ ↓", "curves: the next / previous trace; maps: one row"],
  ["A", "switch the active cursor (1 ↔ 2); a click on a cursor's mark makes it the active one"],
  ["Move both cursors together", "ticked in the Cursors tab: dragging either cursor or the arrow keys move both"],
  ["M  N  P", "cursor 1 to the max, min, peak (where: by the cursors, as the Cursors tab says); with Shift cursor 2"],
  ["[  ]", "the first slider one step back / on"],
  ["+  −", "zoom in / out around cursor 1"],
  ["Home or 0", "show everything (Follow the data stays as it is)"],
  ["C", "cuts on / off (maps)"],
  ["K", "cursors on / off (off: a click does nothing; also: click the chosen cursor type again)"],
  ["Esc", "cancel a box; else remove the cursors"],
  ["1 … 6", "several panels: make that panel the active one"],
  ["?", "this list (every plot type)"],
  ["Ctrl, Alt or ⌘ with a key", "the browser's key, never the plot's (Ctrl + = zooms the page, Ctrl + P prints)"],
];

/** The keys of the Files sidebar and the Library's list (lists of files). */
const FILE_LIST_KEYS: KeyRow[] = [
  { keys: "↑ ↓, Page Up, Page Down, Home, End", what: "move through the list" },
  { keys: "Enter", what: "keeps the file open (the Library: opens it in Explore; Shift+Enter: in Figure)" },
  { keys: "Space", what: "stars the selected files, or takes their star off" },
  { keys: "Ctrl+click, Shift+click", what: "selects several files or tabs" },
];

/** A page's keys, in groups (a group's title says where on the page). */
export interface KeySection {
  page: KeyPage;
  title: string;
  groups: { title?: string; rows: KeyRow[] }[];
}

export const KEY_SECTIONS: KeySection[] = [
  {
    page: "everywhere",
    title: "Every page",
    groups: [
      {
        rows: [
          { keys: "Tab", what: "the next control" },
          { keys: "Menu key, Shift+F10", what: "the menu of the focused row, tab or plot" },
          { keys: "↑ ↓, → ←", what: "in a menu: the entry below or above; open or close a submenu (▸)" },
          { keys: "Esc", what: "closes what is on top (menu, pop-up, window, dialog, drawer); a plugin's window stays" },
          { keys: "Ctrl+,", what: "opens Settings", combos: ["Mod+,"] },
          { keys: "← → on a dragged edge", what: "makes a column wider or narrower (↑ ↓ for a strip below); Home: its first size" },
        ],
      },
      {
        title: "Search boxes",
        rows: [{ keys: "↑ ↓, Enter or Tab, Esc", what: "choose a suggestion, take it, close the suggestions" }],
      },
      {
        title: "Text boxes and JSON windows",
        rows: [
          { keys: "Ctrl+C, Ctrl+X, Ctrl+V, Ctrl+A", what: "copy, cut, paste, select all", combos: ["Mod+C", "Mod+X", "Mod+V", "Mod+A"] },
          { keys: "Ctrl+Z, Ctrl+Y", what: "undo, redo the typing", combos: ["Mod+Z", "Mod+Y", "Mod+Shift+Z"] },
          { keys: "Ctrl+Enter", what: "Apply (JSON windows); saves the comment (Labels)", combos: ["Mod+Enter"] },
          { keys: "Shift+Alt+F", what: "Format (JSON windows)", combos: ["Alt+Shift+F"] },
          { keys: "Ctrl+Space", what: "suggestions (JSON windows)", combos: ["Mod+Space"] },
          { keys: "Ctrl+F", what: "search in the text (JSON windows)", combos: ["Mod+F"] },
          { keys: "arrows, Shift+arrows on a window's title", what: "move, size the window" },
        ],
      },
      {
        title: "The browser's own",
        rows: [
          {
            keys: "Ctrl+T, Ctrl+W, Ctrl+N, Ctrl+Tab, Ctrl+L, Ctrl+R, Ctrl+P, Ctrl+=, Ctrl+−, Ctrl+0, F5, Alt+←, Alt+→",
            what: "new tab, close the tab, new window, next tab, address, reload, print, zoom the page, back, forward",
            combos: ["Mod+T", "Mod+W", "Mod+N", "Mod+Shift+T", "Mod+Shift+W", "Mod+Shift+N", "Mod+Tab", "Mod+Shift+Tab", "Mod+L", "Mod+R",
              "Mod+P", "Mod+=", "Mod+-", "Mod+0", "Mod+Shift+=", "Alt+ArrowLeft", "Alt+ArrowRight", "Alt+F4", "Mod+Q", "Mod+H", "Mod+M"],
          },
        ],
      },
    ],
  },
  {
    page: "library",
    title: "Library",
    groups: [
      {
        rows: [
          ...FILE_LIST_KEYS,
          { keys: "← →", what: "in the pictures: the file before or after" },
          { keys: "Ctrl+A", what: "selects every file loaded in the list", combos: ["Mod+A"] },
        ],
      },
    ],
  },
  {
    page: "explore",
    title: "Explore",
    groups: [
      {
        rows: [
          { keys: "← → on the tabs", what: "the tab before or after" },
          { keys: "← →, Page Up / Page Down, Home / End on a slider", what: "one point, bigger steps, the ends" },
        ],
      },
      { title: "Files sidebar", rows: FILE_LIST_KEYS },
      { title: "A plot (after clicking it)", rows: EXPLORE_PLOT_KEYS.map(([keys, what]) => ({ keys, what })) },
    ],
  },
  {
    page: "figure",
    title: "Figure",
    groups: [
      {
        rows: [
          { keys: "Ctrl+S", what: "Save view", combos: ["Mod+S"] },
          { keys: "Ctrl+Z, Ctrl+Y (Ctrl+Shift+Z)", what: "undo, redo (outside a text field)", combos: ["Mod+Z", "Mod+Y", "Mod+Shift+Z"] },
          { keys: "Esc", what: "cancels placing an annotation; closes the Inspector when the focus is in it" },
        ],
      },
      { title: "Files sidebar", rows: FILE_LIST_KEYS },
    ],
  },
];

/** The page names, as the keys list says them. */
export const KEY_PAGE_TITLES: Record<KeyPage, string> = Object.fromEntries(KEY_SECTIONS.map((s) => [s.page, s.title])) as Record<KeyPage, string>;

/** `combo` with "Mod" read for this system: Ctrl, and on macOS ⌘ too (LBD's keys take either). */
function expand(combo: string, mac: boolean): string[] {
  if (!combo.startsWith("Mod+")) return [combo];
  const rest = combo.slice(4);
  const withCtrl = normalize(`Ctrl+${rest}`);
  return mac ? [withCtrl, normalize(`Meta+${rest}`)] : [withCtrl];
}

/** A combo's modifiers in LBD's order: Ctrl, Alt, Shift, Meta, then the key. */
export function normalize(combo: string): string {
  const parts = combo.split("+");
  // a key named "+" isn't used (Num + is "Num +", "=" is the key with +): the last part is the key
  const key = parts[parts.length - 1];
  const mods = new Set(parts.slice(0, -1));
  return [...["Ctrl", "Alt", "Shift", "Meta"].filter((m) => mods.has(m)), key].join("+");
}

/** Which of LBD's keys `combo` is on `page` (or everywhere): its row, or null. */
export function lbdKeyOf(combo: string, page: KeyPage, mac: boolean): { section: KeySection; row: KeyRow } | null {
  for (const section of KEY_SECTIONS) {
    if (section.page !== page && section.page !== "everywhere") continue;
    for (const g of section.groups)
      for (const row of g.rows) if ((row.combos ?? []).some((c) => expand(c, mac).includes(combo))) return { section, row };
  }
  return null;
}
