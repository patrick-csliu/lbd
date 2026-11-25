// Rules shared by every overlay (menus, pop-ups, floating windows, dialogs, drawers, messages), so
// each follows them the same way (plan 26, lane U).
//
// Stacking (F-1802), from the bottom: the page; drawers and their backdrops; floating windows
// (FloatingWindow, 1000 and up, the last one touched in front); menus, pickers and suggestions
// (--z-popup); messages (--z-toast). A modal <dialog> is in the browser's top layer, above all of
// these, and makes the rest of the page inert: a menu or the messages are then put inside the
// dialog (overlayRoot), so they stay on top and can be used.

import { useEffect, useLayoutEffect, useState } from "react";
import type { RefObject } from "react";

// ---- the focus goes back to what opened an overlay (F-1903) -----------------------------------

const FOCUSABLE = "button:not(:disabled), [href], input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex='-1'])";

function usable(el: HTMLElement): boolean {
  return el.isConnected && el.getClientRects().length > 0 && !el.closest("[inert]");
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

/** While `open`: remember what had the focus when the overlay (`ref`) opened, and give it the
 * focus back when the overlay closes, if the focus was in the overlay or nowhere (not when you
 * clicked something else meanwhile). Used by menus, floating windows, dialogs and drawers. */
export function useFocusReturn(ref: RefObject<HTMLElement | null>, open = true): void {
  useLayoutEffect(() => {
    if (!open) return;
    const box = ref.current;
    const opener = focusNow().filter((el) => !box?.contains(el));
    return () => {
      const now = document.activeElement;
      if (now && now !== document.body && !box?.contains(now)) return;     // you went elsewhere
      // a modal dialog still open makes the page inert, where the focus can't go: closed first
      if (box instanceof HTMLDialogElement && box.open) box.close();
      giveFocusBack(opener);
    };
  }, [open]);   // eslint-disable-line react-hooks/exhaustive-deps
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
