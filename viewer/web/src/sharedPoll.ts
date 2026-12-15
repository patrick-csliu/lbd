// Something the page asks the server for again and again: asked once for everyone on the page who
// shows it, only while the page is visible, and at once when it becomes visible again (plan 41, A6;
// watch.ts does the same for files on disk). Plain code (no React), so its rules are tested by
// themselves (tests/sharedPoll.test.mjs).

export interface SharedPoll<T> {
  /** Call `listener` with each answer, the first one asked for now. Returns the function that stops it. */
  listen: (listener: (answer: T) => void) => () => void;
  /** Ask now, not at the next turn (something done here changed the answer). */
  askNow: () => void;
}

export function sharedPoll<T>(ask: () => Promise<T>, every: number): SharedPoll<T> {
  const listeners = new Set<(answer: T) => void>();
  let timer: ReturnType<typeof setInterval> | null = null;
  let asking = false;
  let again = false; // asked for while a request was on its way: its answer may be from before

  const check = async (): Promise<void> => {
    if (asking || document.hidden || listeners.size === 0) return;
    asking = true;
    try {
      // a failed request: the page keeps what it shows, the next turn tries again
      const answer = await ask().then(
        (a) => ({ a }),
        () => null,
      );
      if (answer) for (const l of [...listeners]) l(answer.a);
    } finally {
      asking = false;
      if (again) {
        again = false;
        void check();
      }
    }
  };
  const askNow = (): void => {
    if (asking) again = true;
    else void check();
  };
  const onVisible = (): void => {
    if (!document.hidden) askNow();
  };

  return {
    askNow,
    listen: (listener) => {
      listeners.add(listener);
      if (timer === null) {
        timer = setInterval(() => void check(), every);
        document.addEventListener("visibilitychange", onVisible);
      }
      askNow();
      return () => {
        listeners.delete(listener);
        if (listeners.size > 0 || timer === null) return;
        clearInterval(timer);
        timer = null;
        document.removeEventListener("visibilitychange", onVisible);
      };
    },
  };
}
