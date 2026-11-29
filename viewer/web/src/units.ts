/**
 * How the page writes a number with its unit: the same rule as the plots' axes.
 *
 * A unit gets an SI prefix only when the whole unit text is on the plots' list of units
 * (`lbd.plot.units.AUTO_UNITS`, sent by the server in /api/state). Every other unit is shown as
 * stored: already prefixed ones (mm, kHz), dB, %, a.u., counts, combined units (V/cm, V*s).
 * Their very large or small numbers are written in scientific notation instead (2e−7 V/cm).
 *
 * This file imports nothing, so its tests run in plain Node (viewer/web/tests/units.test.mjs).
 */

// The plots' list; empty until the server has sent it (then no unit gets a prefix).
let autoUnits: ReadonlySet<string> = new Set();

/** Use the plots' list of units that get a prefix (from /api/state `auto_units`). */
export function setAutoUnits(units: readonly string[]): void {
  autoUnits = new Set(units);
}

/** Whether `unit` may get a prefix: an exact match with the plots' list. */
export function takesPrefix(unit: string): boolean {
  return autoUnits.has(unit);
}

// Prefixes in steps of 1000, as on the plots (q, 10⁻³⁰, to Q, 10³⁰).
const PREFIXES: [string, number][] = [
  ["Q", 1e30], ["R", 1e27], ["Y", 1e24], ["Z", 1e21], ["E", 1e18], ["P", 1e15], ["T", 1e12],
  ["G", 1e9], ["M", 1e6], ["k", 1e3], ["", 1], ["m", 1e-3], ["µ", 1e-6], ["n", 1e-9],
  ["p", 1e-12], ["f", 1e-15], ["a", 1e-18], ["z", 1e-21], ["y", 1e-24], ["r", 1e-27], ["q", 1e-30],
];

/** The prefix for numbers up to `top` (the largest absolute value), with its factor. */
function prefixFor(top: number): [string, number] {
  if (top === 0) return ["", 1];
  // the tolerance keeps 999.99999… (a rounded 1000) in the larger prefix
  return PREFIXES.find(([, f]) => top >= f * 0.9999999) ?? PREFIXES[PREFIXES.length - 1];
}

// A number without a prefix is written in scientific notation outside this range.
const SCI_BELOW = 1e-3;
const SCI_FROM = 1e6;
const needsSci = (top: number) => top !== 0 && (top < SCI_BELOW || top >= SCI_FROM);

const minus = (s: string) => s.replace(/-/g, "−");
/** `digits` significant digits, trailing zeros dropped: 0.75 → "0.75". */
const plain = (n: number, digits: number) => minus(Number(n.toPrecision(digits)).toString());
/** Scientific notation: 2e−7, 1.5e6. */
function sci(n: number, digits: number): string {
  const [mantissa, exponent] = n.toExponential(digits - 1).split("e");
  return minus(`${Number(mantissa)}e${Number(exponent)}`);
}

/** A number with its unit: 5120310000 Hz → "5.12031 GHz", 0.75 mm → "0.75 mm". */
export function si(v: number | null | undefined, unit: string, digits = 7): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "empty";
  const col = columnSi([v], unit, digits);
  return col.unit ? `${col.show(v)} ${col.unit}` : col.show(v);
}

/** The unit the plots show for numbers up to the largest of `values` (5 GHz for Hz): its text and
 *  factor (shown = stored / factor); the unit as stored, factor 1, when it takes no prefix. */
export function shownUnit(values: (number | null | undefined)[], unit: string): { unit: string; factor: number } {
  const top = Math.max(0, ...values.map((v) => (v !== null && v !== undefined && Number.isFinite(v) ? Math.abs(v) : 0)));
  const [prefix, factor] = unit && takesPrefix(unit) ? prefixFor(top) : ["", 1];
  return { unit: prefix + unit, factor };
}

/** The numbers of one table column: a single unit with a single prefix (the largest number's),
 * so their digits line up and the unit can go in the column's head. */
export function columnSi(values: (number | null | undefined)[], unit: string, digits = 7): { unit: string; show: (v: number | null | undefined) => string } {
  const top = Math.max(0, ...values.map((v) => (v !== null && v !== undefined && Number.isFinite(v) ? Math.abs(v) : 0)));
  const [prefix, factor] = unit && takesPrefix(unit) ? prefixFor(top) : ["", 1];
  // a unit without a prefix: very large or small numbers in scientific notation; numbers without
  // any unit too (F-1509: 0.000002487562 after an operation), except whole numbers such as point
  // numbers, which are written in full
  const whole = values.every((v) => v === null || v === undefined || !Number.isFinite(v) || Number.isInteger(v));
  const write = factor === 1 && needsSci(top) && (unit || !whole) ? sci : plain;
  return {
    unit: prefix + unit,
    show: (v) => (v === null || v === undefined || !Number.isFinite(v) ? "empty" : write(v / factor, digits)),
  };
}

/** The unit of a difference of two readings: a difference of two levels is a ratio, in dB
 *  (−10 dBm − −12.8 dBm = 2.8 dB, F-1218); every other unit stays as it is. One table, for every
 *  place that writes a Δ. */
const LEVELS = new Set(["dBm", "dBW", "dBV", "dBu", "dBmV", "dBµV", "dBuV", "dBFS", "dBc", "dBi"]);
export function differenceUnit(unit: string): string {
  return LEVELS.has(unit) ? "dB" : unit;
}

/** Significant digits for two readings of one number so that they don't look the same when they
 *  differ (F-1514: 5 000 000 002.37 Hz and 5 000 000 006.9 Hz both read "5 GHz"): 7, or more, up
 *  to 15, until their texts differ. */
export function apartDigits(a: number | null | undefined, b: number | null | undefined, unit: string, from = 7): number {
  if (a === null || a === undefined || b === null || b === undefined || !Number.isFinite(a) || !Number.isFinite(b) || a === b) return from;
  // (one digit more than where they first differ: the first may still end in zeros, "5 GHz")
  for (let d = from; d < 15; d++) if (si(a, unit, d) !== si(b, unit, d)) return d === from ? from : Math.min(d + 1, 15);
  return 15;
}
