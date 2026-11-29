// The rule for a style preset's name, as the server has it (lbd.plot.presets.check_name): the
// Styles page's name questions and Import as preset check a name before sending it (F-1707, F-1710).

/** File names Windows reserves (also with an extension): no preset may be called that. */
const RESERVED = new Set(["con", "prn", "aux", "nul", ...[1, 2, 3, 4, 5, 6, 7, 8, 9].flatMap((i) => [`com${i}`, `lpt${i}`])]);

/** What is wrong with a preset name (already trimmed), or null. */
export function presetNameProblem(t: string): string | null {
  if (!t) return "Type a name";
  if (!/^[A-Za-z0-9][A-Za-z0-9 _.-]{0,63}$/.test(t) || t.endsWith("."))
    return "Use letters, digits, space, _ . - (at most 64; starting with a letter or digit, not ending with '.')";
  if (RESERVED.has(t.split(".")[0].trim().toLowerCase())) return `"${t}" can't be a style name: it is a reserved file name on Windows`;
  return null;
}

/** The name question's check: the rule, and no preset of that name yet (names ignore case). */
export function newPresetNameProblem(t: string, existing: string[]): string | null {
  const problem = presetNameProblem(t);
  if (problem) return problem;
  if (existing.some((n) => n.toLowerCase() === t.toLowerCase())) return `A style named "${t}" already exists`;
  return null;
}
