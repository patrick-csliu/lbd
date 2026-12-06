// A plugin's floating windows (plan 35 §8): which copy an opening shows, where a new one starts,
// what is kept for a reload. Pure functions, tested by tests/windowRules.test.mjs; the windows
// themselves are in PluginScreen.tsx (PluginWindows), their list in pluginWindows.ts.
//
// - A window page (`opens = "window"`) may be open several times: each copy is opened *for* a key
//   (an image's name, a value's name; LBD's own openings from ☰ → Tools give the open file).
//   Opening the same page for the same key again brings that copy to the front; without a key,
//   each opening is a new copy.
// - The manifest's `copies` (a number, or "any") limits how many copies of a page are open at once:
//   one more brings the oldest to the front instead, and says so.
// - A copy's place and size are kept per key (and with them the manifest's `size` they started
//   from: a plugin version with another `size` starts afresh).

import type { Rect } from "../FloatingWindow";

/** A window's smallest size, so its title bar and buttons always fit (the manifest's check too). */
export const WINDOW_MIN = { w: 240, h: 160 };
/** Its starting size when the manifest gives none. */
export const WINDOW_SIZE: [number, number] = [420, 360];
/** A copy's own words in its title bar, and its key: at most this many characters. */
export const TITLE_MAX = 60;
export const KEY_MAX = 200;
/** A new window starts this far from the top right, the next one further down and left. */
const FIRST = { right: 24, top: 72 };
const STEP = 24;
/** At most this many places are kept (the oldest go first). */
export const PLACES_MAX = 100;

export type Shape = "normal" | "min" | "max";

/** One open copy of a window page. */
export interface Copy {
  /** its own id in this browser page */
  id: string;
  plugin: string;
  page: string;
  /** what it was opened for (null: nothing, a copy of its own) */
  key: string | null;
  /** its own words in the title bar ("" for none) */
  title: string;
  /** the file it is for: when that file is closed, the copy closes */
  file: string | null;
  rect: Rect;
  /** the manifest's `size` its rect started from */
  size: [number, number];
  shape: Shape;
  /** when it was opened (a counter): the oldest is the first one */
  opened: number;
}

/** A kept place: the rect and the manifest's `size` it started from. */
export interface Place {
  rect: Rect;
  size: [number, number];
}

/** Where a copy's place is kept: per plugin, page and key. */
export function placeKey(plugin: string, page: string, key: string | null): string {
  return `${plugin}/${page}/${key ?? ""}`;
}

export type Opening = { do: "front"; id: string } | { do: "new" } | { do: "full"; id: string; max: number };

/** What opening `page` of `plugin` for `key` does, with the copies open now: bring the copy for
 *  that key to the front, open a new copy, or (`copies` reached) bring the oldest to the front. */
export function opening(open: Copy[], plugin: string, page: string, key: string | null, copies: number | "any" | undefined): Opening {
  const same = open.filter((c) => c.plugin === plugin && c.page === page);
  const mine = key === null ? undefined : same.find((c) => c.key === key);
  if (mine) return { do: "front", id: mine.id };
  if (typeof copies === "number" && same.length >= copies) {
    const oldest = same.reduce((a, b) => (b.opened < a.opened ? b : a));
    return { do: "full", id: oldest.id, max: copies };
  }
  return { do: "new" };
}

/** What a full page says: "at most 2 “Image” windows can be open at once". */
export function fullText(pluginName: string, pageTitle: string, max: number): string {
  return `${pluginName}: at most ${max} “${pageTitle}” window${max === 1 ? "" : "s"} can be open at once; close one to open another.`;
}

function sameSize(a: [number, number], b: [number, number]): boolean {
  return a[0] === b[0] && a[1] === b[1];
}

/** Where a new copy starts: its kept place (when the plugin's `size` is still the one it started
 *  from), else near the top right; moved down and left while another open window is exactly there
 *  (so a copy never hides another). A fixed size (`resizable` false) is always `size`. */
export function startRect(size: [number, number], resizable: boolean, place: Place | undefined, open: Rect[], view: { w: number; h: number }): Rect {
  const kept = place && sameSize(place.size, size) ? place.rect : null;
  const [w, h] = kept && resizable ? [kept.w, kept.h] : size;
  let x = kept ? kept.x : Math.max(0, view.w - w - FIRST.right);
  let y = kept ? kept.y : FIRST.top;
  for (let i = 0; i < 50 && open.some((r) => r.x === x && r.y === y); i++) {
    x = Math.max(0, x - STEP);
    y += STEP;
  }
  return { x, y, w, h };
}

/** The places with `key`'s set (kept last, so the oldest are dropped first past PLACES_MAX). */
export function withPlace(places: Record<string, Place>, key: string, place: Place): Record<string, Place> {
  const { [key]: _old, ...rest } = places;
  const entries = [...Object.entries(rest), [key, place] as [string, Place]];
  return Object.fromEntries(entries.slice(-PLACES_MAX));
}

const isNumber = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
const isRect = (r: unknown): r is Rect => !!r && typeof r === "object" && ["x", "y", "w", "h"].every((k) => isNumber((r as Record<string, unknown>)[k]));
const isSize = (s: unknown): s is [number, number] => Array.isArray(s) && s.length === 2 && s.every(isNumber);

/** The copies kept for a reload, as read back (anything else is left out). */
export function readCopies(saved: unknown): Copy[] {
  if (!Array.isArray(saved)) return [];
  return saved.filter((c): c is Copy => {
    if (!c || typeof c !== "object") return false;
    const o = c as Record<string, unknown>;
    return typeof o.id === "string" && typeof o.plugin === "string" && typeof o.page === "string"
      && (o.key === null || typeof o.key === "string") && typeof o.title === "string"
      && (o.file === null || typeof o.file === "string") && isRect(o.rect) && isSize(o.size)
      && (o.shape === "normal" || o.shape === "min" || o.shape === "max") && isNumber(o.opened);
  });
}

/** The places kept, as read back. */
export function readPlaces(saved: unknown): Record<string, Place> {
  if (!saved || typeof saved !== "object" || Array.isArray(saved)) return {};
  return Object.fromEntries(Object.entries(saved as Record<string, unknown>).filter(([, p]) => {
    const o = p as Record<string, unknown> | null;
    return !!o && isRect(o.rect) && isSize(o.size);
  })) as Record<string, Place>;
}

/** A copy kept from before a reload, fitted to the page's manifest now: a plugin version with
 *  another `size` starts it afresh at `fresh`; a fixed size keeps the manifest's size. */
export function refitted(copy: Copy, size: [number, number], resizable: boolean, fresh: Rect): Copy {
  if (!sameSize(copy.size, size)) return { ...copy, rect: fresh, size };
  return resizable ? copy : { ...copy, rect: { ...copy.rect, w: size[0], h: size[1] } };
}

/** The files open before and not now: their copies close. */
export function closedFiles(before: readonly string[], now: readonly string[]): string[] {
  const open = new Set(now);
  return before.filter((f) => !open.has(f));
}

/** Why a screen's `lbd.openWindow` or `lbd.setTitle` is refused (null: taken). */
export function titleProblem(title: unknown): string | null {
  if (typeof title !== "string") return `refused: a window's title is a text, not ${title === null ? "null" : typeof title}`;
  if (title.length > TITLE_MAX) return `refused: a window's title is at most ${TITLE_MAX} characters (this one has ${title.length})`;
  return null;
}

export function keyProblem(key: unknown): string | null {
  if (key === undefined || key === null) return null;
  if (typeof key !== "string") return `refused: what a window is for ("for") is a text, not ${typeof key}`;
  if (key.length > KEY_MAX) return `refused: what a window is for ("for") is at most ${KEY_MAX} characters`;
  return null;
}
