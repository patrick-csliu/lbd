// Refusals and notes in the Figure page's own words (plan 21, F-010): the server speaks the plot
// settings (`right`, `curves[0]`, `figure.dpi`, value names); the page says which control it is
// about, with the labels it shows. Kept apart for plain-Node tests (tests/pageWords.test.mjs).

/** A style setting's path as the page names it (Style section, All style settings). */
const STYLE_FIELDS: Record<string, string> = {
  "figure.width_mm": "Width (mm)",
  "figure.height_mm": "Height (mm)",
  "figure.dpi": "DPI",
  "figure.font.family": "Font",
  "figure.font.size_pt": "Font size (pt)",
  "figure.axes.lines.linewidth_pt": "Line width (pt)",
  "figure.axes.lines.marker": "Markers",
  "figure.axes.lines.marker_size_pt": "Marker size (pt)",
  "figure.axes.legend.location": "Legend",
};

function styleField(path: string): string {
  return STYLE_FIELDS[path] ?? `the style setting ${path}`;
}

/** pydantic's "Input should be greater than or equal to 50" as "must be at least 50". */
function limitWords(text: string): string {
  return text
    .replace(/Input should be greater than or equal to /g, "must be at least ")
    .replace(/Input should be less than or equal to /g, "must be at most ")
    .replace(/Input should be greater than /g, "must be more than ")
    .replace(/Input should be less than /g, "must be less than ")
    .replace(/Input should be a valid number[^;]*/g, "must be a number");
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
  m = message.match(/^curves\[\d+\] \(([^)\s]+)(?: at (\d+))?\) matches no curve of this plot; not applied$/);
  if (m) return `Curves: the look set for ${label(m[1])}${m[2] ? ` (curve ${Number(m[2]) + 1})` : ""} isn't used: that curve isn't drawn.`;
  m = message.match(/^curves\[\d+\]: (.*)$/);
  if (m) return `Curves: ${m[1]}`;
  m = message.match(/^invalid style: ([\w.]+): (.*)$/);
  if (m) return `Style: ${styleField(m[1])} ${limitWords(m[2])}.`.replace(/\.\.$/, ".");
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
