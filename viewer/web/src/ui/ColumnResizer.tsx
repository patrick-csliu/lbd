import type { KeyboardEvent, PointerEvent } from "react";
import "./ui.css";

/** Arrow keys move a column's edge this many pixels (with Shift: STEP_BIG). */
const STEP = 10;
const STEP_BIG = 50;

/**
 * The edge of a list's column title that changes its width (plan 29, item 10d): the Library's list
 * and the Files sidebar's columns, one look (a thin line, the accent while pointed at or focused)
 * and one behaviour: drag it, or focus it (Tab) and press ← / → (Shift: bigger steps);
 * double-click where the list offers it (as wide as its title).
 */
export function ColumnResizer({
  column,
  onPointerDown,
  onStep,
  onDoubleClick,
  title,
}: {
  /** the column's name, for screen readers: "Width of the Date column" */
  column: string;
  onPointerDown: (e: PointerEvent<HTMLElement>) => void;
  /** the arrow keys: the column `delta` pixels wider (or narrower) */
  onStep: (delta: number) => void;
  onDoubleClick?: () => void;
  title: string;
}) {
  const key = (e: KeyboardEvent<HTMLElement>) => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    e.stopPropagation(); // (not the list's own arrow keys)
    const step = e.shiftKey ? STEP_BIG : STEP;
    onStep(e.key === "ArrowRight" ? step : -step);
  };
  return (
    <span
      className="col-resize"
      role="separator"
      aria-orientation="vertical"
      aria-label={`Width of the ${column} column`}
      tabIndex={0}
      title={`${title} · ← → when focused`}
      onPointerDown={onPointerDown}
      onDoubleClick={onDoubleClick}
      onKeyDown={key}
    />
  );
}
