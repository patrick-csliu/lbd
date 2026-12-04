// The Styles page's Files using it… window (StyleUsers.tsx): how many files its warning "N files
// were saved with a '<name>' that has other settings than this computer's" is about.

export interface CountedGroup {
  group: string;
  problem?: string | null;
  differences?: unknown[] | null;
  files: { writing?: unknown }[];       // `writing`: set (truthy) for a file being measured
}

/** The files known to have other settings than this computer's preset: in an "other settings"
 * group that was compared (no `problem`: a style that can't be read here says "Not compared"
 * instead) and has differences, and not being measured (those can't be ticked). */
export function otherSettingsCount(groups: CountedGroup[]): number {
  return groups
    .filter((g) => g.group === "other" && !g.problem && (g.differences?.length ?? 0) > 0)
    .reduce((n, g) => n + g.files.filter((f) => !f.writing).length, 0);
}
