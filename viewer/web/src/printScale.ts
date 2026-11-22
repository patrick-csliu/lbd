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
// CSS pixels at 100 % browser zoom in Chromium browsers). The calibrations live in the viewer's
// settings (`display.screens`), so every browser tab and browser on this computer shares them;
// App.tsx hands them over with setCalibrations().
//
// For the Figure page's Zoom and the Styles page's Real size:
//   cssPxPerMm()       CSS px per mm on this screen now (96 dpi when it isn't calibrated)
//   usePrintScale()    {pxPerMm, calibrated, key}, again when the screen, the zoom or a calibration changes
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

// ---- the calibrations and this screen, kept here for every component

let calibrations: Record<string, number> = {};
const listeners = new Set<() => void>();
let snapshot: PrintScale | null = null;

export interface PrintScale {
  /** CSS px per mm at 100 % on this screen now */
  pxPerMm: number;
  /** this screen has a calibration (else pxPerMm is the 96 dpi approximation) */
  calibrated: boolean;
  /** this screen's key ("2560x1440") */
  key: string;
}

function changed(): void {
  for (const f of listeners) f();
}

/** The calibrations from the viewer's settings (`display.screens`: {key: physical px per mm}). */
export function setCalibrations(screens: Record<string, number> | null | undefined): void {
  const next = screens ?? {};
  if (JSON.stringify(next) === JSON.stringify(calibrations)) return;
  calibrations = { ...next };
  changed();
}

/** This screen's key now. */
export function currentScreenKey(): string {
  return typeof screen === "undefined" ? "0x0" : screenKey(screen.width, screen.height);
}

function compute(): PrintScale {
  const key = currentScreenKey();
  const stored = calibrations[key];
  if (stored === undefined || !validPhysical(stored)) return { pxPerMm: APPROX_PX_PER_MM, calibrated: false, key };
  const dpr = typeof window === "undefined" ? 1 : window.devicePixelRatio || 1;
  return { pxPerMm: cssFromPhysical(stored, dpr), calibrated: true, key };
}

/** The print scale on this screen now (always worked out afresh; the same object while nothing
 *  changed, as React's useSyncExternalStore needs). */
export function printScale(): PrintScale {
  const now = compute();
  if (!snapshot || snapshot.key !== now.key || snapshot.pxPerMm !== now.pxPerMm || snapshot.calibrated !== now.calibrated) snapshot = now;
  return snapshot;
}

/** CSS px per mm at 100 % on this screen now (96 dpi when it isn't calibrated). */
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
