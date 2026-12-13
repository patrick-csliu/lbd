// How the page writes numbers with units (src/units.ts): the cases of plan 16, item 16.1.
// Run with `npm test` (plain Node, which reads the TypeScript file directly).
import assert from "node:assert/strict";
import { test } from "node:test";

import { apartDigits, columnSi, differenceUnit, lowToHigh, setAutoUnits, si, typedQuantity, withError } from "../src/units.ts";

// The plots' list (lbd.plot.units.AUTO_UNITS); the page gets it from /api/state, and
// viewer/tests/test_endpoints.py checks that the server sends exactly that list.
setAutoUnits(["Hz", "s", "V", "A", "W", "Ω", "Ohm", "F", "H", "T", "K", "m", "g", "J", "C", "S", "Pa", "N", "eV", "Wb"]);

test("units on the plots' list get a prefix", () => {
  assert.equal(si(5120310000, "Hz"), "5.12031 GHz");
  assert.equal(si(2e-6, "s"), "2 µs");
  assert.equal(si(0.002, "K"), "2 mK"); // new: K gets a prefix, as on the plots
  assert.equal(si(0.5, "C"), "500 mC"); // coulomb; °C is left alone
  assert.equal(si(1500, "m"), "1.5 km");
  assert.equal(si(0, "V"), "0 V");
  assert.equal(si(-0.0123, "V"), "−12.3 mV");
});

test("every other unit is shown as stored", () => {
  // the cases found wrong in 16.1: no prefix on top of the stored one
  assert.equal(si(0.75, "mm"), "0.75 mm");
  assert.equal(si(2500, "mm"), "2500 mm");
  assert.equal(si(5000, "kHz"), "5000 kHz"); // not 5 MHz
  assert.equal(si(0.5, "a.u."), "0.5 a.u.");
  assert.equal(si(1500, "counts"), "1500 counts");
  assert.equal(si(0.5, "min"), "0.5 min");
  // dB-type units, %, angles, ppm, other capitals, °C
  for (const unit of ["dB", "dBm", "dBc", "%", "°", "deg", "rad", "ppm", "hz", "°C", "kg"])
    assert.equal(si(0.5, unit), `0.5 ${unit}`);
  // combined units: no prefix on the first part
  for (const unit of ["V/cm", "m/s", "1/s", "V*s", "A·s", "m^2"]) assert.equal(si(0.02, unit), `0.02 ${unit}`);
});

test("very large or small numbers of a unit without a prefix use scientific notation", () => {
  assert.equal(si(2e-7, "V/cm"), "2e−7 V/cm");
  assert.equal(si(-2e-7, "V/cm"), "−2e−7 V/cm");
  assert.equal(si(1.5e6, "counts"), "1.5e6 counts");
  assert.equal(si(999999, "counts"), "999999 counts");
  assert.equal(si(0.001, "rad"), "0.001 rad");
  // numbers without a unit (point numbers) stay written in full
  assert.equal(si(1234567, ""), "1234567");
  // other numbers without a unit follow the rule (F-1509)
  assert.equal(si(0.000002487562, ""), "2.487562e−6");
  assert.equal(si(250000000.5, ""), "2.5e8");
});

test("a table column has one prefix, from its largest number", () => {
  const hz = columnSi([1.5e9, 2e6, null], "Hz");
  assert.equal(hz.unit, "GHz");
  assert.deepEqual([1.5e9, 2e6, null].map(hz.show), ["1.5", "0.002", "empty"]);
  const mm = columnSi([0.75, 2500], "mm");
  assert.equal(mm.unit, "mm");
  assert.deepEqual([0.75, 2500].map(mm.show), ["0.75", "2500"]);
  const small = columnSi([2e-7, 5e-8], "V/cm");
  assert.equal(small.unit, "V/cm");
  assert.deepEqual([2e-7, 5e-8].map(small.show), ["2e−7", "5e−8"]);
});

test("until the server has sent the list, no unit gets a prefix", () => {
  setAutoUnits([]);
  try {
    assert.equal(si(5e9, "Hz"), "5e9 Hz");
  } finally {
    setAutoUnits(["Hz"]);
  }
});

test("a difference of two levels is in dB (F-1218)", () => {
  assert.equal(differenceUnit("dBm"), "dB");
  assert.equal(differenceUnit("dBV"), "dB");
  assert.equal(differenceUnit("dB"), "dB");
  assert.equal(differenceUnit("V"), "V");
});

test("two readings that differ are written with the digits that tell them apart (F-1514)", () => {
  setAutoUnits(["Hz"]);
  const a = 5000000002.37, b = 5000000006.9;
  assert.equal(si(a, "Hz"), si(b, "Hz"));                           // 7 digits: "5 GHz" both
  const d = apartDigits(a, b, "Hz");
  assert.notEqual(si(a, "Hz", d), si(b, "Hz", d));
  assert.equal(si(a, "Hz", d), "5.000000002 GHz");
  assert.equal(apartDigits(1, 2, "Hz"), 7);                          // already apart
  assert.equal(apartDigits(1, null, "Hz"), 7);
});

test("a value shows as many digits as its error has (F-3003)", () => {
  setAutoUnits(["Hz", "s", "V"]);
  assert.deepEqual(withError(6001194123, 5632.12, "Hz"), { value: "6.001194", error: "0.000006", unit: "GHz" });
  assert.deepEqual(withError(998.835, 2.205, "nm"), { value: "998.8", error: "2.2", unit: "nm" });
  assert.deepEqual(withError(24.2e-6, 0.9e-6, "s"), { value: "24.2", error: "0.9", unit: "µs" });
  assert.deepEqual(withError(-0.8, 0.0042, ""), { value: "−0.800", error: "0.004", unit: "" });
  // smaller than its error: never written "0 ± 170" (F-3318)
  assert.deepEqual(withError(0.063, 172, "V"), { value: "0.063", error: "170", unit: "V" });
  assert.deepEqual(withError(-13.7123, 2300, ""), { value: "−13.7", error: "2300", unit: "" });
  assert.deepEqual(withError(9012.4, 252000, "xy"), { value: "9010", error: "250000", unit: "xy" });
  assert.deepEqual(withError(5, 3e-16, ""), { value: "5", error: "3e−16", unit: "" });
  assert.deepEqual(withError(0.5, null, "V"), { value: "500", error: "", unit: "mV" });
  assert.deepEqual(withError(null, 1, "V"), { value: "–", error: "", unit: "" });
  assert.deepEqual(withError(3.2e-9, 2e-11, ""), { value: "3.200", error: "0.020", unit: "× 10⁻⁹" });
});

test("a quantity is typed with or without its unit", () => {
  setAutoUnits(["Hz", "s", "V"]);
  assert.deepEqual(typedQuantity("2 MHz", "Hz", "GHz"), { value: 2e6 });
  assert.deepEqual(typedQuantity("2e6 Hz", "Hz", "GHz"), { value: 2e6 });
  assert.deepEqual(typedQuantity("6.1", "Hz", "GHz"), { value: 6.1e9 });
  assert.deepEqual(typedQuantity("−0.5", ""), { value: -0.5 });
  assert.deepEqual(typedQuantity("5 µs", "s"), { value: 5e-6 });
  assert.ok("problem" in typedQuantity("abc", "Hz") && "problem" in typedQuantity("2 V", "Hz") && "problem" in typedQuantity("2 V", ""));
});

test("the lowest and highest of several fits: one unit, as many decimals, never more digits than are read", () => {
  assert.deepEqual(lowToHigh(4.99e9, 5.0e9, "Hz"), { value: "4.99 … 5.00", unit: "GHz" });
  assert.deepEqual(lowToHigh(-0.2, 0.3, ""), { value: "−0.2 … 0.3", unit: "" });
  assert.deepEqual(lowToHigh(300, 300, "K"), { value: "300", unit: "K" });
  assert.deepEqual(lowToHigh(1.58113883008392, 1.58113883008431, "K"), { value: "1.58114", unit: "K" });   // noiseless data
  const near = lowToHigh(5.12031e9, 5.120311e9, "Hz").value.split(" … ");                               // a real difference is seen
  assert.equal(near.length, 2);
  assert.notEqual(near[0], near[1]);
  assert.match(lowToHigh(-2.129e-13, 1.804e-13, "mm").value, /^−2.13e−13 … 1.8e−13$/);
});
