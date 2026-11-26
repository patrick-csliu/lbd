/**
 * One rule for a file's name on every page (F-1212): its title, with the file name beside it where
 * the two differ; the file name alone when the file has no title. Tabs with the same text are told
 * apart by their file names (or folders, for the same file name).
 *
 * This file imports nothing, so its tests run in plain Node (viewer/web/tests/fileName.test.mjs).
 */

/** The last part of a path. */
function nameOf(path: string): string {
  const parts = path.split(/[\\/]+/).filter(Boolean);
  return parts[parts.length - 1] ?? path;
}

/** "series 045.lbd" → "series 045" (and a file being written: without .lbd.writing). */
export function stem(name: string): string {
  return name.replace(/\.lbd(\.writing)?$/i, "");
}

/** The file name to show beside a title, or null when the title says it already (or there is none). */
export function fileBeside(title: string | null | undefined, path: string): string | null {
  const name = nameOf(path);
  const t = (title ?? "").trim();
  return t && t !== name && t !== stem(name) ? name : null;
}

/** What names a file where there is room for one text: its title, else its file name. */
export function mainName(title: string | null | undefined, path: string): string {
  return (title ?? "").trim() || nameOf(path);
}

/** The folder a path is in, as its last part ("2026-03" of "D:/Data/2026-03/run.lbd"). */
function folderName(path: string): string {
  const parts = path.split(/[\\/]+/).filter(Boolean);
  return parts.length > 1 ? parts[parts.length - 2] : "";
}

/** Each tab's text: the file's main name; tabs whose texts are equal get their file name beside
 *  it ("Power sweep · series 057.lbd"), or, with the same file name too, their folder. */
export function tabTexts(tabs: { path: string; title?: string | null }[]): Record<string, string> {
  const main = tabs.map((t) => mainName(t.title, t.path));
  const out: Record<string, string> = {};
  tabs.forEach((t, i) => {
    let text = main[i];
    if (main.filter((x) => x === text).length > 1) {
      const name = nameOf(t.path);
      const sameName = tabs.filter((u, k) => main[k] === text && nameOf(u.path) === name).length > 1;
      const beside = sameName ? folderName(t.path) : name;
      if (beside && beside !== text) text = `${text} · ${beside}`;
    }
    out[t.path] = text;
  });
  return out;
}
