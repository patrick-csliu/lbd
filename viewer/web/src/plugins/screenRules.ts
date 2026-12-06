// What a plugin's own screen may ask of LBD, and how its words are shown (PluginScreen.tsx,
// Automations.tsx; review 2 of plan 30e: #7, #14, #4). Pure functions, tested by
// tests/screenRules.test.mjs.

/** lbd.call, lbd.toast and lbd.openWindow a screen may ask for in any one second (each); more are refused. */
export const RATE = 5;
/** lbd.call a screen may have waiting for their answers at once; more are refused at once, so a
 *  screen can't hold the server's threads (a slow analysis waits up to its time limit). */
export const IN_FLIGHT = 2;
/** The window of RATE, in ms: sliding (any 1000 ms), not the clock's whole seconds. */
export const WINDOW_MS = 1000;

export type Asked = "call" | "toast" | "openWindow";

/** A screen's requests: when each was taken (the last WINDOW_MS), and the calls not yet answered. */
export interface ScreenLimits {
  taken: Record<Asked, number[]>;
  waiting: number;
}

export function screenLimits(): ScreenLimits {
  return { taken: { call: [], toast: [], openWindow: [] }, waiting: 0 };
}

/** Whether one more `kind` is taken at `now` (ms): at most RATE in any WINDOW_MS. */
export function take(limits: ScreenLimits, kind: Asked, now: number): boolean {
  const recent = limits.taken[kind].filter((t) => now - t < WINDOW_MS);
  limits.taken[kind] = recent;
  if (recent.length >= RATE) return false;
  recent.push(now);
  return true;
}

/** Why a request was refused, as the screen's Promise rejects with it. */
export function refusedText(kind: Asked, why: "rate" | "waiting"): string {
  if (why === "waiting") return `refused: wait for the earlier call (at most ${IN_FLIGHT} lbd.call waiting for their answers at once)`;
  return `refused: more than ${RATE} lbd.${kind} a second`;
}

/** A screen's message as LBD shows it: always as the plugin's, "<name> (plugin): <text>", so a
 *  plugin named "LBD" can't look like LBD itself. Its own "<name>: " in front isn't said twice. */
export function pluginToast(name: string, text: string): string {
  const own = text.startsWith(`${name}: `) ? text.slice(name.length + 2) : text;
  return `${name} (plugin): ${own}`;
}

/** How an automation's last file ended, on its card: "done", "done with warnings: …",
 *  "skipped: <why>" or "failed: <why>" (plugin_automation.py `_act`). */
export function automationLast(last: { state: string; text: string }): string {
  const text = last.text.trim();
  if (last.state === "failed") return `failed: ${text}`;
  if (last.state === "skipped") return `skipped: ${text.replace(/^not acted on: /, "")}`;
  return text ? `done ${text}` : "done";
}
