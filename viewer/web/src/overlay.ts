// Rules shared by every overlay (menus, pop-ups, floating windows, dialogs, drawers, messages), so
// each follows them the same way (plan 26, lane U).
//
// Stacking (F-1802), from the bottom: the page; drawers and their backdrops; floating windows
// (FloatingWindow, 1000 and up, the last one touched in front); menus, pickers and suggestions
// (--z-popup); messages (--z-toast). A modal <dialog> is in the browser's top layer, above all of
// these, and makes the rest of the page inert: a menu or the messages are then put inside the
// dialog (overlayRoot), so they stay on top and can be used.

import { useEffect, useState } from "react";

// ---- where an overlay goes (F-1802) ------------------------------------------------------------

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
