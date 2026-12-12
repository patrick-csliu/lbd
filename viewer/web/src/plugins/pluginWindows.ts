// The plugins' floating windows open in this browser page (plan 35 §8): their list, kept for a
// reload with each copy's place (in this browser page's session storage, as the page's open
// panels), and each copy's place and size kept per key for the next time it opens, in any browser
// page (in the browser's local storage, as other panel sizes). The rules are in windowRules.ts; the
// windows are drawn by PluginWindows (PluginScreen.tsx).

import type { Rect } from "../FloatingWindow";
import { fullText, opening, placeKey, readCopies, readPlaces, startRect, WINDOW_SIZE, withPlace } from "./windowRules";
import type { Copy, Place, Shape } from "./windowRules";
import type { PagePart, Plugin } from "./plugins";

const COPIES_KEY = "lbd-plugin-windows";
const PLACES_KEY = "lbd-plugin-window-places";

type Say = (text: string, kind?: "info" | "warning" | "error") => void;

/** Where each is kept: the open windows per browser page, their places for every page. */
function storage(key: string): Storage {
  return key === PLACES_KEY ? localStorage : sessionStorage;
}

function load<T>(key: string, read: (v: unknown) => T, empty: T): T {
  try {
    return read(JSON.parse(storage(key).getItem(key) ?? "null"));
  } catch {
    return empty; // no storage here (a private window), or not ours: nothing kept
  }
}

function save(key: string, value: unknown): void {
  try {
    storage(key).setItem(key, JSON.stringify(value));
  } catch {
    /* not kept: the windows don't come back after a reload, or open at their first place */
  }
}

/** The copies open now, the ones opened again after a reload marked (they don't take the focus). */
let copies: Copy[] = load(COPIES_KEY, readCopies, []);
const restored = new Set(copies.map((c) => c.id));
/** The places kept (read each time: another browser page may have moved a window since). */
const places = (): Record<string, Place> => load(PLACES_KEY, readPlaces, {});
/** a copy brought to the front: a new number */
const raised = new Map<string, number>();
let counter = copies.reduce((n, c) => Math.max(n, c.opened), 0);
const listeners = new Set<() => void>();
/** how the windows speak (set by PluginWindows), and the file open on the page now (☰ → Tools opens a window for it) */
let say: Say = () => undefined;
let fileNow: string | null = null;

function changed(): void {
  save(COPIES_KEY, copies);
  listeners.forEach((f) => f());
}

export function windowCopies(): readonly Copy[] {
  return copies;
}

export function wasRestored(id: string): boolean {
  return restored.has(id);
}

/** This copy to the front (a press inside its screen). */
export function raiseWindow(id: string): void {
  raised.set(id, (raised.get(id) ?? 0) + 1);
  changed();
}

export function raisedAt(id: string): number | undefined {
  return raised.get(id);
}

export function hearWindows(f: () => void): () => void {
  listeners.add(f);
  return () => {
    listeners.delete(f);
  };
}

export function setWindowsContext(speak: Say, file: string | null): void {
  say = speak;
  fileNow = file;
}

export function sizeOf(part: PagePart): [number, number] {
  return part.size ?? WINDOW_SIZE;
}

export interface OpenFor {
  /** what the copy is for (null: a copy of its own) */
  key: string | null;
  title?: string;
  /** the file it is for (closed with it) */
  file: string | null;
}

/** Open a plugin's window page (`opens = "window"`): the copy for `key` to the front if open, else a
 *  new copy, or (its `copies` reached) the oldest to the front, said. Returns what it did ("full":
 *  with the words said). */
export function openWindow(plugin: Plugin, part: PagePart, what: OpenFor): { did: "front" | "new" } | { did: "full"; text: string } {
  const o = opening(copies, plugin.id, part.name, what.key, part.copies);
  if (o.do !== "new") {
    raised.set(o.id, (raised.get(o.id) ?? 0) + 1);
    copies = copies.map((c) => (c.id === o.id && c.shape === "min" ? { ...c, shape: "normal" } : c));
    changed();
    if (o.do === "front") return { did: "front" };
    const text = fullText(plugin.name, part.title, o.max);
    say(text, "warning");
    return { did: "full", text };
  }
  const size = sizeOf(part);
  const place = places()[placeKey(plugin.id, part.name, what.key)];
  const rect = startRect(size, part.resizable !== false, place, copies.map((c) => c.rect), { w: window.innerWidth, h: window.innerHeight });
  counter += 1;
  const id = `${plugin.id}/${part.name}/${counter}`;
  copies = [...copies, { id, plugin: plugin.id, page: part.name, key: what.key, title: what.title ?? "", file: what.file, rect, size, shape: "normal", opened: counter }];
  changed();
  return { did: "new" };
}

/** ☰ → Tools → a window page: opened for the file open on the page (a copy of its own without one). */
export function openPluginWindow(plugin: Plugin, part: PagePart): void {
  openWindow(plugin, part, { key: fileNow, file: fileNow });
}

export function closeWindow(id: string): void {
  copies = copies.filter((c) => c.id !== id);
  raised.delete(id);
  changed();
}

/** Close every copy `drop` names (its plugin turned off, its file closed). */
export function closeWindowsWhere(drop: (c: Copy) => boolean): void {
  if (copies.some(drop)) {
    copies = copies.filter((c) => !drop(c));
    changed();
  }
}

/** A copy moved or resized: kept for a reload, and as its key's place for the next opening. */
export function windowMoved(id: string, rect: Rect): void {
  const c = copies.find((x) => x.id === id);
  if (!c) return;
  copies = copies.map((x) => (x.id === id ? { ...x, rect } : x));
  save(PLACES_KEY, withPlace(places(), placeKey(c.plugin, c.page, c.key), { rect, size: c.size }));
  changed();
}

export function setWindowShape(id: string, shape: Shape): void {
  copies = copies.map((c) => (c.id === id ? { ...c, shape } : c));
  changed();
}

export function setWindowTitle(id: string, title: string): void {
  copies = copies.map((c) => (c.id === id ? { ...c, title } : c));
  changed();
}

/** A copy kept from before a reload, made to fit its page's manifest now (windowRules `refitted`). */
export function replaceCopy(copy: Copy): void {
  copies = copies.map((c) => (c.id === copy.id ? copy : c));
  changed();
}
