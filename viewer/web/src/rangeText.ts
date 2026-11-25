/**
 * The "from" and "to" boxes of a range (NumberRange): what their text means. This file imports
 * nothing, so its tests run in plain Node (viewer/web/tests/rangeText.test.mjs).
 */

type Range = [number | null, number | null];

/** A limit as its box shows it: 7 significant digits, empty for automatic. */
export function shownLimit(v: number | null): string {
  return v === null ? "" : String(Number(v.toPrecision(7)));
}

/** The range the boxes' text asks for. A box whose text is still what it shows keeps its value
 *  exactly (F-1905: leaving a box without typing set the rounded number and turned Follow the
 *  data off); an empty box is automatic (null); anything else is read as a number (NaN if it
 *  isn't one). */
export function rangeFromText(text: [string, string], value: Range): Range {
  return text.map((t, i) => {
    const s = t.trim();
    if (s === shownLimit(value[i])) return value[i];
    return s === "" ? null : Number(s);
  }) as Range;
}
