// Rules shared by every overlay (menus, pop-ups, floating windows, dialogs, drawers, messages), so
// each follows them the same way (plan 26, lane U).
//
// Stacking (F-1802), from the bottom: the page; drawers and their backdrops; floating windows
// (FloatingWindow, 1000 and up, the last one touched in front); menus, pickers and suggestions
// (--z-popup); messages (--z-toast). A modal <dialog> is in the browser's top layer, above all of
// these, and makes the rest of the page inert: a menu or the messages are then put inside the
// dialog (overlayRoot), so they stay on top and can be used.

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { RefObject } from "react";

// ---- the focus goes back to what opened an overlay (F-1903) -----------------------------------

const FOCUSABLE = "button:not(:disabled), [href], summary, input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex='-1'])";

function usable(el: HTMLElement): boolean {
  return el.isConnected && el.getClientRects().length > 0 && !el.closest("[inert]") && getComputedStyle(el).visibility !== "hidden";
}

/** What had the focus last, with its parents as they were then: the button that opened an
 * overlay is sometimes replaced as it opens (e.g. "Show the sidebar" by "Hide the sidebar"), and
 * the focus is then nowhere when the overlay's opening is seen. */
let lastFocus: HTMLElement[] = [];
if (typeof document !== "undefined") {
  document.addEventListener("focusin", (e) => {
    const chain: HTMLElement[] = [];
    for (let el = e.target instanceof HTMLElement ? e.target : null; el && el !== document.body; el = el.parentElement) chain.push(el);
    lastFocus = chain;
  }, true);
}

/** What has the focus now (with its parents), or what had it last when the focus is nowhere. */
export function focusNow(): HTMLElement[] {
  const a = document.activeElement;
  if (!(a instanceof HTMLElement) || a === document.body) return lastFocus;
  const chain: HTMLElement[] = [];
  for (let el: HTMLElement | null = a; el && el !== document.body; el = el.parentElement) chain.push(el);
  return chain;
}

/** Give the focus back to the opener (`chain[0]`); when it is gone (or hidden), to the first thing
 * that takes the focus in its nearest parent still shown, so the next Tab goes on from near where
 * you were. */
export function giveFocusBack(chain: HTMLElement[]): void {
  for (const el of chain) {
    if (!usable(el)) continue;
    const target = el.matches(FOCUSABLE) ? el : [...el.querySelectorAll<HTMLElement>(FOCUSABLE)].find(usable);
    if (target) {
      target.focus();
      return;
    }
  }
}

/** The opener of an overlay closing in this commit (until its give-back runs). */
let handedOn: HTMLElement[] | null = null;

/** While `open`: remember what had the focus when the overlay (`ref`) opened, and give it the
 * focus back when the overlay closes, if the focus was in the overlay or nowhere (not when you
 * clicked something else meanwhile). Used by menus, floating windows, dialogs and drawers. */
export function useFocusReturn(ref: RefObject<HTMLElement | null>, open = true): void {
  const opens = useRef(0);                     // counts openings: one opened again meanwhile stays
  useLayoutEffect(() => {
    if (!open) return;
    const box = ref.current;
    // a menu's choice that opens a dialog: the menu is gone (the focus nowhere) and gives its
    // opener on to the dialog, so closing the dialog goes back to what opened the menu
    const nowhere = !document.activeElement || document.activeElement === document.body;
    const opener = (nowhere && handedOn ? handedOn : focusNow()).filter((el) => !box?.contains(el));
    const now0 = ++opens.current;
    return () => {
      handedOn = opener;
      // after React's commit: React puts the focus back where it was before a commit, which would
      // undo a focus given here while the overlay (a drawer) stays in the page
      queueMicrotask(() => {
        if (handedOn === opener) handedOn = null;
        if (opens.current !== now0) return;    // opened again (React's development double run)
        const now = document.activeElement;
        if (now && now !== document.body && !box?.contains(now)) return;     // you went elsewhere
        // a modal dialog still open makes the page inert, where the focus can't go: closed first
        if (box instanceof HTMLDialogElement && box.open) box.close();
        giveFocusBack(opener);
      });
    };
  }, [open]);   // eslint-disable-line react-hooks/exhaustive-deps
}

// ---- Enter in a one-line field keeps the focus there (F-1906) ---------------------------------

/** What names a field: its aria-label, or the text of the label around it. */
function fieldName(el: Element): string | null {
  return el.getAttribute("aria-label") ?? el.closest("label")?.textContent?.trim() ?? null;
}

/** Enter (or Ctrl+Enter in a text box) in a field that applies when you leave it: applies it the
 * same way (its blur) and keeps the focus in the field, so the next Tab goes on from there. A
 * field drawn anew by what was applied (a new element in its place): the focus goes to the new
 * one, found by its name in the nearest part of the page still there. */
export function applyOnEnter(e: { currentTarget: HTMLInputElement | HTMLTextAreaElement }): void {
  const el = e.currentTarget;
  const name = fieldName(el);
  const parents: HTMLElement[] = [];
  for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) parents.push(p);
  el.blur();                                   // its onBlur applies the value
  el.focus();
  // the redraw may come a moment later (after the figure's answer): watch for up to 3 s
  let tries = 30;
  const follow = () => {
    if (el.isConnected || (document.activeElement && document.activeElement !== document.body)) {
      if (el.isConnected && --tries > 0) window.setTimeout(follow, 100);
      return;
    }
    const place = parents.find((p) => p.isConnected);
    const again = [...(place?.querySelectorAll<HTMLElement>("input, textarea") ?? [])].find((f) => fieldName(f) === name);
    again?.focus();
  };
  window.setTimeout(follow, 0);
}

// ---- a drawer over the page holds the focus while its backdrop shows (F-1910) -----------------

/** The places Tab stops at in `box`, in order (of a group of radio buttons only the chosen one). */
function tabStops(box: HTMLElement): HTMLElement[] {
  return [...box.querySelectorAll<HTMLElement>(FOCUSABLE)].filter(
    (el) => usable(el) && !(el instanceof HTMLInputElement && el.type === "radio" && !el.checked && el.name),
  );
}

/** While `active`: Tab and Shift+Tab go round inside the drawer `ref` (the page under its
 * backdrop can't be seen, so the focus doesn't go there), and Esc closes it (`onEscape`), unless
 * something inside used that Esc (a menu). With `backdrop`, only while that backdrop is shown
 * (Explore's controls are a drawer only in a narrow panel). */
export function useFocusTrap(
  ref: RefObject<HTMLElement | null>,
  active: boolean,
  { backdrop, onEscape }: { backdrop?: RefObject<HTMLElement | null>; onEscape?: () => void } = {},
): void {
  const escape = useRef(onEscape);
  escape.current = onEscape;
  useEffect(() => {
    if (!active) return;
    const onKey = (e: KeyboardEvent) => {
      const box = ref.current;
      if (!box || e.defaultPrevented) return;
      if (backdrop && !backdrop.current?.getClientRects().length) return;     // not over the page now
      if (e.key === "Escape" && escape.current) {
        e.preventDefault();
        escape.current();
        return;
      }
      if (e.key !== "Tab") return;
      const stops = tabStops(box);
      if (!stops.length) return;
      const now = document.activeElement as HTMLElement | null;
      const i = now ? stops.indexOf(now) : -1;
      let next: HTMLElement | null = null;
      if (i < 0 && !(now && box.contains(now))) next = e.shiftKey ? stops[stops.length - 1] : stops[0];   // from outside: in
      else if (!e.shiftKey && i === stops.length - 1) next = stops[0];
      else if (e.shiftKey && i === 0) next = stops[stops.length - 1];
      if (next) {
        e.preventDefault();
        next.focus();
        return;
      }
      tabbing = { back: e.shiftKey, stops };
      window.setTimeout(() => (tabbing = null));
    };
    // the browser's own Tab left the drawer after all (a stop it skips that the list above
    // counts, e.g. a hidden one): straight back in, at the other end
    let tabbing: { back: boolean; stops: HTMLElement[] } | null = null;
    const onFocus = (e: FocusEvent) => {
      const box = ref.current;
      if (!tabbing || !box || box.contains(e.target as Node)) return;
      const { back, stops } = tabbing;
      tabbing = null;
      (back ? stops[stops.length - 1] : stops[0])?.focus();
    };
    window.addEventListener("keydown", onKey);      // after the inner elements' own keys
    document.addEventListener("focusin", onFocus);
    return () => {
      window.removeEventListener("keydown", onKey);
      document.removeEventListener("focusin", onFocus);
    };
  }, [active, ref, backdrop]);
}

/** The topmost open modal dialog, or null. */
function topModal(): HTMLDialogElement | null {
  const open = [...document.querySelectorAll<HTMLDialogElement>("dialog[open]")].filter((d) => d.matches(":modal"));
  return open[open.length - 1] ?? null;
}

/** Where an overlay opened now goes: inside the topmost modal dialog when one is open (the rest
 * of the page is inert then), else on the page's body. */
export function overlayRoot(): HTMLElement {
  return topModal() ?? document.body;
}

/** overlayRoot(), followed while `active` (something is shown): a modal dialog opening or closing
 * later moves it (e.g. a message shown before a dialog opened stays on top and usable). */
export function useOverlayRoot(active = true): HTMLElement {
  const [root, setRoot] = useState<HTMLElement>(() => overlayRoot());
  useEffect(() => {
    if (!active) return;
    const follow = () => setRoot(overlayRoot());
    const watch = new MutationObserver(follow);
    watch.observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ["open"] });
    follow();
    return () => watch.disconnect();
  }, [active]);
  return root;
}
