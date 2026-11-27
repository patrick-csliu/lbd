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

/** What the file tabs show (⚙ Settings → Display, "Tab names", 28.27; config.TAB_NAMES). */
export type TabNames = "title" | "file_name";

/** Each tab's text. "title" (the default): the file's main name; tabs whose texts are equal get
 *  their file name beside it ("Sweep · series 057.lbd"), or, with the same file name too, their
 *  folder. "file_name": the file name; equal ones get their folder beside it. */
export function tabTexts(tabs: { path: string; title?: string | null }[], names: TabNames = "title"): Record<string, string> {
  const main = tabs.map((t) => (names === "file_name" ? nameOf(t.path) : mainName(t.title, t.path)));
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

/** A path cut in three for one line that is shortened in the middle: where it starts (`head`,
 *  cut at its end when there is no room), its last folder (`last`) and the file name (`name`),
 *  which stay. "D:/Data/2026/copies B/run.lbd" → "D:/Data/2026/", "copies B/", "run.lbd". */
export function placeParts(path: string): { head: string; last: string; name: string } {
  const cut = Math.max(path.lastIndexOf("/"), path.lastIndexOf("\\")) + 1;
  const folder = path.slice(0, cut), name = path.slice(cut);
  const inner = folder.slice(0, -1);
  const lastCut = Math.max(inner.lastIndexOf("/"), inner.lastIndexOf("\\")) + 1;
  return { head: folder.slice(0, lastCut), last: folder.slice(lastCut), name };
}
