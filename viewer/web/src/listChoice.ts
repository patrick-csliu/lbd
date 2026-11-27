/**
 * The one rule for choosing entries in every Library filter list (Folders, Dates, Project, Users,
 * Tags; plan 28 items 7 and 8), as in a file list:
 *
 * - a click chooses one entry (a click on the only chosen one: none);
 * - Ctrl+click (⌘+click on macOS) adds an entry, or takes it away;
 * - Shift+click chooses every entry from the last one clicked to this one, in the order the list
 *   shows them (the insides of folded entries aren't shown, so they don't count);
 * - Ctrl+Shift+click adds that range to the chosen ones.
 *
 * Whether a range means much in a list is the user's choice, not the list's. Pure functions,
 * tested in tests/listChoice.test.mjs; the lists write the chosen entries into the search
 * (searchText.ts choiceText, datesText).
 */

/** The keys held at a click: `add` Ctrl (or ⌘), `range` Shift. */
export interface ChoiceKeys {
  add: boolean;
  range: boolean;
}

export function choiceKeys(e: { ctrlKey: boolean; metaKey: boolean; shiftKey: boolean }): ChoiceKeys {
  return { add: e.ctrlKey || e.metaKey, range: e.shiftKey };
}

export interface Choice {
  /** the chosen entries, in the list's order (chosen ones the list doesn't show now at the end) */
  chosen: string[];
  /** the last entry clicked without Shift: where the next Shift+click's range starts */
  anchor: string | null;
}

/**
 * The chosen entries after a click on `entry`. `order`: the entries the list shows, in its order;
 * `anchor`: the last entry clicked without Shift. A Shift+click without an anchor the list shows
 * (nothing clicked yet, or it was folded away) is a click on that entry alone.
 */
export function clickChoice(chosen: string[], order: string[], anchor: string | null, entry: string, keys: ChoiceKeys): Choice {
  const from = anchor === null ? -1 : order.indexOf(anchor);
  const to = order.indexOf(entry);
  if (keys.range && from >= 0 && to >= 0) {
    const range = order.slice(Math.min(from, to), Math.max(from, to) + 1);
    return { chosen: inOrder(keys.add ? [...chosen, ...range] : range, order), anchor };
  }
  if (keys.add) {
    const next = chosen.includes(entry) ? chosen.filter((c) => c !== entry) : [...chosen, entry];
    return { chosen: inOrder(next, order), anchor: entry };
  }
  const alone = chosen.length === 1 && chosen[0] === entry;
  return { chosen: alone ? [] : [entry], anchor: entry };
}

/** Entries once each, in the list's order; ones it doesn't show keep their place at the end. */
function inOrder(entries: string[], order: string[]): string[] {
  const set = new Set(entries);
  const shown = order.filter((e) => set.has(e));
  const rest = [...set].filter((e) => !order.includes(e));
  return [...shown, ...rest];
}
