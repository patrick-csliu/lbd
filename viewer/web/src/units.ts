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

/** A value with its error as people write it: the error's first digit decides how many the value
 *  shows (two digits of an error that starts with 1 or 2): 6.001194 ± 0.000006 GHz. The error "" when
 *  there is none. One prefix for both, the value's. A value smaller than its error keeps three digits (0.063 ±
 *  170 V), never a 0 that hides it. */
export function withError(v: number | null | undefined, e: number | null | undefined, unit: string): { value: string; error: string; unit: string } {
  if (v === null || v === undefined || !Number.isFinite(v)) return { value: "–", error: "", unit: "" };
  if (e === null || e === undefined || !Number.isFinite(e) || e <= 0) {
    const col = columnSi([v], unit, 6);
    return { value: col.show(v), error: "", unit: col.unit };
  }
  const { unit: shown, factor } = shownUnit([Math.max(Math.abs(v), e)], unit);
  const [a, b] = [v / factor, e / factor];
  // an error that would take more digits than anyone reads (data without noise): the value to 7
  // digits, and the error as a power of ten
  if (b < 1e-9 * Math.abs(a)) return { value: minus(String(Number(a.toPrecision(7)))), error: minus(b.toExponential(0)), unit: shown };
  const within = b > Math.abs(a);                 // smaller than its error
  const power = Math.floor(Math.log10(b));
  const digits = power - (b / 10 ** power < 2.95 ? 1 : 0);         // the place of the last digit shown
  const top = Math.floor(Math.log10(Math.max(Math.abs(a), b)));
  if (top >= 6 || top < -3) {
    // a unit without a prefix (or none): one power of ten for both
    const at = (n: number) => minus((n / 10 ** top).toFixed(Math.max(0, top - digits)));
    return { value: within ? plain(a / 10 ** top, 3) : at(a), error: `${at(b)}`, unit: `× 10${String(top).replace(/./g, (c) => "⁰¹²³⁴⁵⁶⁷⁸⁹"[+c] ?? "⁻")}${shown ? ` ${shown}` : ""}` };
  }
  const at = (n: number) => minus((Math.round(n / 10 ** digits) * 10 ** digits).toFixed(Math.max(0, -digits)));
  return { value: within ? plain(a, 3) : at(a), error: at(b), unit: shown };
}

/** The lowest and the highest of several numbers in one unit, with digits enough to tell them apart:
 *  "−0.2 … 0.3"; one number where they are the same. */
export function lowToHigh(low: number, high: number, unit: string): { value: string; unit: string } {
  // (apart by less than anyone reads, as fits of data without noise are: one number)
  if (high - low < 1e-9 * Math.max(Math.abs(low), Math.abs(high))) high = low;
  const col = columnSi([low, high], unit, low === high ? 6 : apartDigits(low, high, unit, 3));
  // (as many decimals in both: 4.99 … 5.00)
  const ends = [col.show(low), col.show(high)];
  const most = ends.some((s) => s.includes("e")) ? 0 : Math.max(...ends.map((s) => s.split(".")[1]?.length ?? 0));
  const [a, b] = low === high || !most ? ends : ends.map((s) => `${s}${s.includes(".") ? "" : "."}`.padEnd(s.split(".")[0].length + 1 + most, "0"));
  return { value: a === b ? a : `${a} … ${b}`, unit: col.unit };
}

const TYPED_PREFIXES: Record<string, number> = { f: 1e-15, p: 1e-12, n: 1e-9, µ: 1e-6, "μ": 1e-6, u: 1e-6, m: 1e-3, k: 1e3, M: 1e6, G: 1e9, T: 1e12 };

/** A number typed for a quantity in `unit` (stored): "2 MHz", "2e6 Hz" or a plain number, which is in
 *  `shown` (the unit written beside the box, e.g. GHz). The stored number, or why not. */
export function typedQuantity(text: string, unit: string, shown = unit): { value: number } | { problem: string } {
  const m = text.trim().replace(/−/g, "-").match(/^([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*(.*)$/);
  if (!m) return { problem: "Not a number" };
  const word = m[2].trim() || shown;
  const n = Number(m[1]);
  if (word === unit) return { value: n };
  if (unit && word.endsWith(unit)) {
    const f = TYPED_PREFIXES[word.slice(0, word.length - unit.length)];
    if (f !== undefined) return { value: Number((n * f).toPrecision(15)) };
  }
  return { problem: unit ? `Write it in ${unit} (${shown === unit ? `or with a prefix, as m${unit}` : `or ${shown}`})` : `A number without a unit, not "${word}"` };
}
