// Refusals and notes in the Figure page's own words (plan 21, F-010): the server speaks the plot
// settings (`right`, `lines[0]`, `rcparams.savefig.dpi`, value names); the page says which control
// it is about, with the labels it shows. Kept apart for plain-Node tests (tests/pageWords.test.mjs).

// ".ts": this module is also run by plain Node (the unit tests), which needs the extension
import { COMMON } from "./styleFields.ts";

/** A style setting's path as the page names it: the Style section's field that stores it. */
const STYLE_FIELDS: Record<string, string> = Object.fromEntries(
  COMMON.flatMap((f) => f.paths.map((p) => [p.join("."), f.row ? `${f.row} ${f.label.toLowerCase()}` : f.label])),
);

function styleField(path: string): string {
  return STYLE_FIELDS[path] ?? `the style setting ${path}`;
}

/** A refusal or note from the server, said with the page's controls and labels. `labels`: a
 *  value's or axis' name → its label as the page shows it. Messages it doesn't know stay as they are. */
export function inPageWords(message: string, labels: Record<string, string> = {}): string {
  const label = (name: string) => labels[name] || name;
  let m = message.match(/^right: every plotted value is on the right/);
  if (m) return "Left / right: every value is on the right. Choose left for one of them, or (by unit).";
  m = message.match(/^right must be a list[^,]*, not (.*)$/);
  if (m) return "Left / right: this choice can't be drawn. Choose (by unit) for the values.";
  m = message.match(/^right: (.*)$/);
  if (m) return `Left / right: ${m[1].replace(/'([^']+)'/g, (_, n: string) => label(n))}`;
  m = message.match(/^lines\[\d+\] \(([^)\s]+)(?: at (\d+))?\) matches no curve of this plot; not applied$/);
  if (m) return `Curves: the look set for ${label(m[1])}${m[2] ? ` (curve ${Number(m[2]) + 1})` : ""} isn't used: that curve isn't drawn.`;
  m = message.match(/^lines\[\d+\]: (.*)$/);
  if (m) return `Curves: ${m[1]}`;
  m = message.match(/^invalid style: ([\w.]+): (.*)$/);
  if (m) return `Style: ${styleField(m[1])}: ${m[2]}.`.replace(/\.\.$/, ".");
  if (message.startsWith("right_axes isn't used")) return "The saved right-hand axis settings aren't used: this plot has no right-hand axis.";
  return message;
}


/** "The saved limits are for another plot …": the verb agrees with the noun (one or several). */
export function forAnotherPlot(names: string[]): string {
  const plural = names.length > 1 || /s$/.test(names[0] ?? "");
  return `The saved ${names.join(", ")} ${plural ? "are" : "is"} for another plot: not shown (Back to saved view shows them).`;
}

/** "The saved colour limits are for Magnitude (dB) …": made for the saved complex mode (F-1402). */
export function forAnotherComplexMode(names: string[], mode: string): string {
  return `The saved ${names.join(", ")} are for ${mode}: not shown (back in ${mode}, or Back to saved view, shows them).`;
}
