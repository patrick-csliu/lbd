// Room in one line (plan 36 D): what a bar holds depends on how many plugins add to it and how long
// their names are, so it is measured, never a fixed width.
import { useLayoutEffect, useRef, useState } from "react";
import type { ReactNode, RefObject } from "react";
import "./ui.css";

/**
 * One line of items that never wraps and never cuts one: those that fit show, in their order, and
 * `more` (a menu button) gets the keys of the ones that don't. Every item stays in the page, so its
 * width is known while it doesn't show; it can't be reached then. `moreWidth`: the room kept for
 * `more` when something is left out (in px).
 */
export function FitLine({ items, more, moreWidth = 70, gap = 6, className = "" }: {
  items: { key: string; node: ReactNode }[];
  more: (hidden: string[]) => ReactNode;
  moreWidth?: number;
  gap?: number;
  className?: string;
}) {
  const line = useRef<HTMLDivElement>(null);
  const [out, setOut] = useState("");          // the keys that don't fit, a line each
  const always = more([]) !== null;
  const measure = () => {
    const el = line.current;
    if (!el) return;
    // an item that shows nothing (a status item without a count yet) takes no room and is never left out
    const boxes = [...el.querySelectorAll<HTMLElement>(":scope > .fit-item")].map((x, i) => ({ key: items[i].key, width: x.getBoundingClientRect().width })).filter((b) => b.width > 0);
    const room = el.clientWidth;
    const total = boxes.reduce((a, b) => a + b.width + gap, always ? moreWidth : -gap);
    let left: typeof boxes = [];
    if (total > room) {
      let used = moreWidth;
      const n = boxes.findIndex((b) => (used += gap + b.width) > room);
      left = n < 0 ? [] : boxes.slice(n);
    }
    setOut(left.map((b) => b.key).join("\n"));
  };
  const latest = useRef(measure);
  latest.current = measure;
  useLayoutEffect(() => latest.current()); // an item came, went or changed its text
  useLayoutEffect(() => {
    const el = line.current;
    if (!el) return;
    const watch = new ResizeObserver(() => latest.current());
    watch.observe(el);
    for (const x of el.querySelectorAll(":scope > .fit-item")) watch.observe(x);
    return () => watch.disconnect();
  }, [items.map((x) => x.key).join("\n")]); // eslint-disable-line react-hooks/exhaustive-deps
  const hidden = out ? items.map((x) => x.key).filter((k) => out.split("\n").includes(k)) : [];
  return (
    <div ref={line} className={`fit-line ${className}`} style={{ gap }}>
      {items.map((x) => (
        <span key={x.key} className={hidden.includes(x.key) ? "fit-item fit-out" : "fit-item"} aria-hidden={hidden.includes(x.key) || undefined}>
          {x.node}
        </span>
      ))}
      {more(hidden)}
    </div>
  );
}

/**
 * How much of a bar is folded away so that it fits its width: 0 nothing, then one step more while it
 * is too wide, at most `most`. Found again from 0 when the width or `content` (what the bar holds)
 * changes, before the browser paints. The bar's parts must not shrink or wrap (`flex: none`).
 */
export function useFoldLevel(bar: RefObject<HTMLElement | null>, most: number, content: string): number {
  const [state, setState] = useState({ level: 0, width: 0, content });
  const now = state.content === content ? state : { level: 0, width: state.width, content };
  useLayoutEffect(() => {
    const el = bar.current;
    if (!el) return;
    const watch = new ResizeObserver(() => setState((s) => (s.width === el.clientWidth ? s : { ...s, level: 0, width: el.clientWidth })));
    watch.observe(el);
    return () => watch.disconnect();
  }, [bar]);
  useLayoutEffect(() => {
    const el = bar.current;
    if (el && el.scrollWidth > el.clientWidth && now.level < most) setState({ ...now, level: now.level + 1 });
  });
  return Math.min(now.level, most);
}
