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

/** Keeps the row's active tab (`.tab.active`) wholly in view: when `deps` change (a tab opened,
 * chosen, its text changed) and also when the row or that tab changes size later (a title or a
 * font arriving after the tab: the 3.1.0 macOS test run, plan 33 item 3). A user's own sideways
 * scrolling is left alone: no size changes then. */
export function useActiveInView(row: RefObject<HTMLElement | null>, deps: unknown[]) {
  useEffect(() => {
    const el = row.current;
    if (!el) return;
    const active = el.querySelector(".tab.active");
    const show = () => scrollIntoRow(el, el.querySelector(".tab.active"));
    show();
    // widths only: the scroll bar growing under the mouse changes the row's height, and must not
    // bring the active tab back after the user scrolled away from it
    const widths = new WeakMap<Element, number>();
    const watch = new ResizeObserver((entries) => {
      let wider = false;
      for (const e of entries) {
        const w = e.target.getBoundingClientRect().width;   // its whole box (text, padding, close button)
        if (widths.has(e.target) && widths.get(e.target) !== w) wider = true;
        widths.set(e.target, w);
      }
      if (wider) show();
    });
    watch.observe(el, { box: "border-box" });
    if (active) watch.observe(active, { box: "border-box" });
    return () => watch.disconnect();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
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
