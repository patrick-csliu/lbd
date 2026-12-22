// The ‹ › buttons beside a slider (plan 21.1): each moves one point; holding one walks on.
//
// Holding repeats after HOLD_DELAY_MS, then every REPEAT_MS, but never faster than the page shows
// the steps: a repeat waits until the slider shows the point the last step asked for (the
// slider's position comes from the server's answer). So a slow picture (a large map in Explore)
// is never sent a queue of steps; a held button simply moves at the pace the answers come back.
//
// The point a step asked for counts only until the slider shows it (plan 43): once it arrives, or
// the slider shows a point that isn't on the way to it (dragged, typed, a synced slider, a
// remembered view), the next press steps from the point shown. (It counted on forever: › to point 7,
// the slider dragged back to 1, then one › went to point 8.)

import { useEffect, useRef } from "react";
import type { MouseEvent, PointerEvent } from "react";

const HOLD_DELAY_MS = 400;
const REPEAT_MS = 80;

/** The step buttons' behaviour for a slider at `index` of `length` points. Returns the props of
 *  the ‹ (by −1) and › (by +1) buttons. */
export function useSteps(index: number, length: number, onIndex: (i: number) => void) {
  const shown = useRef(index);
  const asked = useRef<number | null>(null); // the point the last step asked for, until it is shown
  const began = useRef(index); // where the steps on their way began
  if (asked.current !== null && index !== shown.current) {
    const [lo, hi] = [Math.min(began.current, asked.current), Math.max(began.current, asked.current)];
    if (index === asked.current || index < lo || index > hi) asked.current = null; // arrived, or moved another way
  }
  shown.current = index;
  const points = useRef(length); // a file being measured grows while a button is held
  points.current = length;
  const onIndexRef = useRef(onIndex);
  onIndexRef.current = onIndex;
  const timers = useRef<{ delay?: number; repeat?: number }>({});

  const stop = () => {
    window.clearTimeout(timers.current.delay);
    window.clearInterval(timers.current.repeat);
    timers.current = {};
  };
  useEffect(() => stop, []);

  /** The last step asked for isn't shown yet. */
  const pending = () => asked.current !== null && asked.current !== shown.current;

  /** One step from `from`; false at an end (nothing more to do). */
  const stepFrom = (from: number, by: number): boolean => {
    const next = Math.min(Math.max(from + by, 0), points.current - 1);
    if (next === from) return false;
    if (asked.current === null) began.current = from;
    asked.current = next;
    onIndexRef.current(next);
    return true;
  };
  /** A press (click, key): one step on from the last one asked for, even before it is shown, so
   *  quick clicks each count. */
  const press = (by: number) => stepFrom(pending() ? asked.current! : shown.current, by);
  /** A repeat while held: waits until the last step is shown. */
  const repeat = (by: number) => pending() || stepFrom(shown.current, by);

  const start = (by: number) => {
    stop();
    if (!press(by)) return;
    timers.current.delay = window.setTimeout(() => {
      timers.current.repeat = window.setInterval(() => {
        if (!repeat(by)) stop();
      }, REPEAT_MS);
    }, HOLD_DELAY_MS);
    // released anywhere (also over a button that became disabled at the end): stop
    window.addEventListener("pointerup", stop, { once: true });
    window.addEventListener("pointercancel", stop, { once: true });
  };

  const button = (by: number) => ({
    // at an end: shown as disabled, but it keeps the focus (F-1911: a disabled button drops it to
    // the top of the page); a press there does nothing (stepFrom)
    "aria-disabled": by < 0 ? index <= 0 : index >= length - 1,
    onPointerDown: (e: PointerEvent) => {
      if (e.button === 0) start(by);
    },
    onPointerLeave: stop,
    // the keyboard (Enter, Space): one step per press; a mouse click was handled on pointer down
    onClick: (e: MouseEvent) => {
      if (e.detail === 0) press(by);
    },
  });
  /** The point was moved another way (the slider, a typed value): the next press steps from it. */
  const forget = () => {
    stop();
    asked.current = null;
  };
  return { previous: button(-1), next: button(1), forget };
}
