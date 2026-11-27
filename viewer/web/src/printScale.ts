// "100% (print size)": the same real size on every screen (plan 22, 22.11).
//
// A CSS pixel is no physical length: it depends on the screen's pixel density, the system's display
// scaling and the browser's zoom, and no web standard tells a page the screen's physical size. So
// each screen is calibrated once (⚙ Settings → Display: a bar matched against a card or a ruler)
// and the viewer keeps, per screen, its PHYSICAL pixels per mm (CSS px per mm × devicePixelRatio
// at that moment). At show time CSS px per mm = stored ÷ the current devicePixelRatio, so a browser
// zoom or another display scaling (both change devicePixelRatio) cancels out.
//
// A screen is known by its size as the browser reports it (`screen.width × screen.height`, in
// CSS pixels at 100 % browser zoom in Chromium browsers). A browser zoom keeps that size, but the
// system's display scaling changes it (2560 × 1440 pixels at 125 % report 2048 × 1152), so each
// calibration also keeps the screen's physical size when it was made (CSS size × devicePixelRatio,
// plan 23 F-705): when no calibration has this screen's key, the one of the same physical size is
// used. The calibrations live in the viewer's settings (`display.screens`: {key: {px_per_mm,
// physical}}, or a plain number from before), so every browser tab and browser on this computer
// shares them; App.tsx hands them over with setCalibrations().
//
// A screen without a calibration (28.19) behaves the same, only less accurately: the first time
// the viewer sees it, it keeps an automatic calibration of the web's 96 dpi at that moment's pixel
// ratio (physical px per mm = APPROX_PX_PER_MM × devicePixelRatio), marked `approximate: true`
// (takeFirstSight(); App.tsx stores it). From then on zoom and display scaling cancel out as with
// a calibration. Its limit: when the browser was zoomed at that first sight, every size is off by
// that zoom (steadily) until the screen is calibrated, or reset (⚙ Settings → Display) unzoomed.
//
// For the Figure page's Zoom and the Styles page's Real size:
//   cssPxPerMm()       CSS px per mm on this screen now (about 96 dpi when it isn't calibrated)
//   usePrintScale()    {pxPerMm, calibrated, kept, key, physical}, again when the screen, the zoom or a calibration changes
//   takeFirstSight()   the automatic approximate calibration to store for a screen seen for the first time
//   printLabel(c)      "100% (print size)" or "100% (approximate)"

import { useSyncExternalStore } from "react";

/** CSS px per mm the web assumes (96 per inch): what 100 % is on a screen without a calibration. */
export const APPROX_PX_PER_MM = 96 / 25.4;
/** A credit card's width (ISO/IEC 7810 ID-1), the length most people have at hand. */
export const CARD_MM = 85.6;
/** Physical pixels per mm a calibration may hold: from a projector (0.5) to a dense phone (100). */
export const MIN_PHYSICAL = 0.5;
export const MAX_PHYSICAL = 100;

/** The key a screen's calibration is kept under: "2560x1440". */
export function screenKey(width: number, height: number): string {
  return `${Math.round(width)}x${Math.round(height)}`;
}

/** Physical px per mm from a calibration: a bar `barCssPx` CSS px long measured as `measuredMm`
 *  mm, at pixel ratio `dpr`. */
export function physicalPxPerMm(barCssPx: number, measuredMm: number, dpr: number): number {
  if (!(barCssPx > 0 && measuredMm > 0 && dpr > 0)) throw new Error(`a calibration needs positive lengths and pixel ratio, not ${barCssPx} px, ${measuredMm} mm, ×${dpr}`);
  return (barCssPx * dpr) / measuredMm;
}

/** CSS px per mm now, from the stored physical px per mm and the current pixel ratio. */
export function cssFromPhysical(physical: number, dpr: number): number {
  return physical / (dpr > 0 ? dpr : 1);
}

/** Whether a calibration value can be kept (the server checks the same range). */
export function validPhysical(x: unknown): boolean {
  return typeof x === "number" && Number.isFinite(x) && x >= MIN_PHYSICAL && x <= MAX_PHYSICAL;
}

/** The label of 100 %: what it means on this screen. */
export function printLabel(calibrated: boolean): string {
  return calibrated ? "100% (print size)" : "100% (approximate)";
}

/** A stored calibration: physical px per mm and the physical screen size it was made on, with
 *  `approximate: true` for the automatic one of a screen not calibrated (28.19); a plain number is
 *  the shape from before plan 23 (no physical size kept). */
export type Calibration = number | { px_per_mm: number; physical: string; approximate?: boolean };

/** A calibration to store: `physical` px per mm, made on a screen of `physicalKey` physical pixels. */
export function calibration(pxPerMm: number, physicalKey: string): Calibration {
  return { px_per_mm: pxPerMm, physical: physicalKey };
}

/** The automatic calibration of a screen not calibrated: 96 dpi at pixel ratio `dpr` (28.19). */
export function approximateCalibration(dpr: number, physicalKey: string): Calibration {
  return { px_per_mm: APPROX_PX_PER_MM * (dpr > 0 ? dpr : 1), physical: physicalKey, approximate: true };
}

/** Whether a stored calibration is the automatic approximate one. */
export function isApproximate(c: unknown): boolean {
  return !!c && typeof c === "object" && (c as { approximate?: unknown }).approximate === true;
}

/** Physical px per mm of a stored calibration (either shape), or NaN. */
export function calibrationValue(c: unknown): number {
  if (typeof c === "number") return c;
  if (c && typeof c === "object" && typeof (c as { px_per_mm?: unknown }).px_per_mm === "number") return (c as { px_per_mm: number }).px_per_mm;
  return NaN;
}

/** Whether two "WxH" keys are the same size within `slack` pixels (a scaled size rounds). */
function sameSize(a: string, b: string, slack = 2): boolean {
  const [aw, ah] = a.split("x").map(Number);
  const [bw, bh] = b.split("x").map(Number);
  return Math.abs(aw - bw) <= slack && Math.abs(ah - bh) <= slack;
}

// ---- the calibrations and this screen, kept here for every component

let calibrations: Record<string, Calibration> = {};
let known = false; // the viewer's settings have arrived (until then nothing is kept for a screen)
const listeners = new Set<() => void>();
let snapshot: PrintScale | null = null;

export interface PrintScale {
  /** CSS px per mm at 100 % on this screen now */
  pxPerMm: number;
  /** this screen has a real calibration (else pxPerMm is about 96 dpi) */
  calibrated: boolean;
  /** this screen has a kept value, a calibration or the automatic approximate one: what Reset removes */
  kept: boolean;
  /** the key of the value used ("2560x1440"), else this screen's key: what Save and Reset use */
  key: string;
  /** this screen's physical size now (CSS size × devicePixelRatio), kept with a new calibration */
  physical: string;
}

function changed(): void {
  for (const f of listeners) f();
}

/** The calibrations from the viewer's settings (`display.screens`: {key: physical px per mm}); null
 *  or undefined while the settings haven't arrived. */
export function setCalibrations(screens: Record<string, Calibration> | null | undefined): void {
  known = screens != null;
  const next = screens ?? {};
  if (JSON.stringify(next) === JSON.stringify(calibrations)) return;
  calibrations = { ...next };
  changed();
}

/** The first sight of a screen without a calibration (28.19): its automatic approximate
 *  calibration, used here at once, for the caller to store in the viewer's settings; null when
 *  this screen has a value already, or the settings haven't arrived. */
export function takeFirstSight(): { key: string; calibration: Calibration } | null {
  if (!known) return null;
  const now = compute();
  if (now.kept) return null;
  const c = approximateCalibration(typeof window === "undefined" ? 1 : window.devicePixelRatio || 1, now.physical);
  if (!validPhysical(calibrationValue(c))) return null; // a pixel ratio no screen has: 96 dpi, nothing kept
  calibrations = { ...calibrations, [now.key]: c };
  changed();
  return { key: now.key, calibration: c };
}

/** This screen's key now. */
export function currentScreenKey(): string {
  return typeof screen === "undefined" ? "0x0" : screenKey(screen.width, screen.height);
}

function compute(): PrintScale {
  const own = currentScreenKey();
  const dpr = typeof window === "undefined" ? 1 : window.devicePixelRatio || 1;
  const physical = typeof screen === "undefined" ? "0x0" : screenKey(screen.width * dpr, screen.height * dpr);
  // this screen's own calibration; else (after a display-scaling change) the one made on a screen of
  // the same physical size
  let key = own;
  if (!validPhysical(calibrationValue(calibrations[own]))) {
    const same = Object.entries(calibrations).find(
      ([, c]) => typeof c === "object" && c !== null && sameSize(c.physical, physical) && validPhysical(c.px_per_mm),
    );
    if (same) key = same[0];
  }
  const stored = calibrationValue(calibrations[key]);
  if (!validPhysical(stored)) return { pxPerMm: APPROX_PX_PER_MM, calibrated: false, kept: false, key: own, physical };
  return { pxPerMm: cssFromPhysical(stored, dpr), calibrated: !isApproximate(calibrations[key]), kept: true, key, physical };
}

/** The print scale on this screen now (always worked out afresh; the same object while nothing
 *  changed, as React's useSyncExternalStore needs). */
export function printScale(): PrintScale {
  const now = compute();
  if (!snapshot || snapshot.key !== now.key || snapshot.physical !== now.physical || snapshot.pxPerMm !== now.pxPerMm || snapshot.calibrated !== now.calibrated || snapshot.kept !== now.kept)
    snapshot = now;
  return snapshot;
}

/** CSS px per mm at 100 % on this screen now (about 96 dpi when it isn't calibrated). */
export function cssPxPerMm(): number {
  return printScale().pxPerMm;
}

// The pixel ratio changes with the browser zoom, the display scaling and a move to another
// monitor: a `resolution` media query for the current ratio fires once when it stops matching
// (then a new one is set up), and a resize covers a move to a screen of another size.
let watching: (() => void) | null = null;
function watch(): () => void {
  let query: MediaQueryList | null = null;
  const onRatio = () => {
    query?.removeEventListener("change", onRatio);
    query = window.matchMedia(`(resolution: ${window.devicePixelRatio}dppx)`);
    query.addEventListener("change", onRatio);
    changed();
  };
  const onResize = () => {
    const before = snapshot;
    if (printScale() !== before) changed();
  };
  query = window.matchMedia(`(resolution: ${window.devicePixelRatio}dppx)`);
  query.addEventListener("change", onRatio);
  window.addEventListener("resize", onResize);
  return () => {
    query?.removeEventListener("change", onRatio);
    window.removeEventListener("resize", onResize);
  };
}

function subscribe(f: () => void): () => void {
  listeners.add(f);
  if (!watching && typeof window !== "undefined") watching = watch();
  return () => {
    listeners.delete(f);
    if (!listeners.size && watching) {
      watching();
      watching = null;
    }
  };
}

/** The print scale, again when the screen, the zoom or a calibration changes. */
export function usePrintScale(): PrintScale {
  return useSyncExternalStore(subscribe, printScale);
}

// ---- opening Settings → Display from another page ("calibrate this screen")

const OPEN_EVENT = "lbd-calibrate-screen";

/** Opens ⚙ Settings → Display (App.tsx listens). */
export function openCalibration(): void {
  window.dispatchEvent(new Event(OPEN_EVENT));
}

/** App.tsx: call `open` when a page asks for Settings → Display. Returns the unsubscribe. */
export function onOpenCalibration(open: () => void): () => void {
  window.addEventListener(OPEN_EVENT, open);
  return () => window.removeEventListener(OPEN_EVENT, open);
}
