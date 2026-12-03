import type { KeyboardEvent, PointerEvent as ReactPointerEvent } from "react";
import { borderMoved } from "../columnWidths";
import "./ui.css";

/** Arrow keys move a column's edge this many pixels. */
const STEP = 10;

/**
 * The edge of a list's column title that changes its width (plan 29, item 10d): the Library's list
 * and the Files sidebar's columns, one look (a thin line, the accent while pointed at or focused)
 * and one rule (plan 32, item 9, columnWidths.ts): drag it, or focus it (Tab) and press ← / →, and
 * only this column changes, the columns after it keep their widths and move; with Shift, it trades
 * width with its neighbour; a double-click gives the column its own width.
 */
export function ColumnResizer({
  column,
  onPointerDown,
  onStep,
  onDoubleClick,
  neighbour = true,
}: {
  /** the column's name, for screen readers: "Width of the Date column" */
  column: string;
  /** a drag starts (dragBorder follows it) */
  onPointerDown: (e: ReactPointerEvent<HTMLElement>) => void;
  /** the arrow keys: the column `delta` pixels wider (or narrower), with its neighbour or alone */
  onStep: (delta: number, withNeighbour: boolean) => void;
  onDoubleClick?: () => void;
  /** whether there is a column on the other side to trade with (not after the last column) */
  neighbour?: boolean;
}) {
  const key = (e: KeyboardEvent<HTMLElement>) => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    e.stopPropagation(); // (not the list's own arrow keys)
    onStep(e.key === "ArrowRight" ? STEP : -STEP, e.shiftKey);
  };
  const words = [
    "Drag: this column's width",
    neighbour ? "Shift + drag: with its neighbour" : null,
    onDoubleClick ? "double-click: its own width" : null,
    `← → when focused${neighbour ? " (Shift: with its neighbour)" : ""}`,
  ];
  return (
    <span
      className="col-resize"
      role="separator"
      aria-orientation="vertical"
      aria-label={`Width of the ${column} column`}
      tabIndex={0}
      title={words.filter(Boolean).join(" · ")}
      onPointerDown={onPointerDown}
      onDoubleClick={onDoubleClick}
      onKeyDown={key}
    />
  );
}

/**
 * Follow a drag of column `i`'s border (from ColumnResizer's onPointerDown): `now` is every
 * column's width in px when it starts, `mins` their smallest, `room` the list's width (Infinity
 * for a list that scrolls sideways). Only this column changes; with Shift held, it trades width
 * with its neighbour (columnWidths.borderMoved). `onLive` gets the widths as the pointer moves,
 * `onDone` once it is let go (not called when nothing changed).
 */
export function dragBorder(
  e: ReactPointerEvent<HTMLElement>,
  now: number[],
  i: number,
  mins: number[],
  room: number,
  onLive: (ws: number[]) => void,
  onDone: (ws: number[]) => void,
): void {
  e.preventDefault();
  e.stopPropagation();
  const x0 = e.clientX;
  let ws = now;
  const move = (ev: PointerEvent) => {
    ws = borderMoved(now, i, now[i] + ev.clientX - x0, ev.shiftKey, mins, room);
    onLive(ws);
  };
  const up = () => {
    window.removeEventListener("pointermove", move);
    window.removeEventListener("pointerup", up);
    document.body.classList.remove("resizing");
    if (ws !== now) onDone(ws);
  };
  document.body.classList.add("resizing");
  window.addEventListener("pointermove", move);
  window.addEventListener("pointerup", up);
}
