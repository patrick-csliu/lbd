// A row that scrolls sideways (the open-file tabs of Explore and Figure, plan 29 item 2): the
// mouse wheel scrolls it while the pointer is over it, and its chosen item is kept in view.

import { useEffect } from "react";
import type { RefObject } from "react";

/** A wheel that counts in lines (deltaMode 1) moves this many pixels a line. */
const LINE_PX = 16;

/**
 * While the mouse pointer is over the row, an up/down wheel scrolls it sideways (down: to the
 * right, up: to the left); a sideways wheel or a touchpad scrolls it as the browser does. The page
 * never scrolls from a wheel over the row. Anywhere else the wheel is untouched (the listener is
 * on the row only).
 */
export function useWheelSideways(row: RefObject<HTMLElement | null>) {
  useEffect(() => {
    const el = row.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      if (e.ctrlKey || Math.abs(e.deltaY) <= Math.abs(e.deltaX)) return; // zoom, or a sideways gesture: the browser's
      e.preventDefault(); // not passive (below): the page doesn't scroll instead
      const step = e.deltaMode === 1 ? e.deltaY * LINE_PX : e.deltaMode === 2 ? e.deltaY * el.clientWidth : e.deltaY;
      el.scrollLeft += step;
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  });
}

/** Scrolls the row sideways, only as far as needed, so that `item` is wholly in view (the row only:
 * unlike `scrollIntoView`, the page and its other scrolling parts never move). */
export function scrollIntoRow(row: HTMLElement | null, item: Element | null) {
  if (!row || !item) return;
  const r = row.getBoundingClientRect();
  const i = item.getBoundingClientRect();
  if (i.left < r.left) row.scrollLeft -= r.left - i.left;
  else if (i.right > r.right) row.scrollLeft += Math.min(i.right - r.right, i.left - r.left);
}
