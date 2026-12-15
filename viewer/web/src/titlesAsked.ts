// The files' titles asked for once per browser tab, for tabs that show a file's title (fileTitles.ts).
// Plain code (no React), so its rule is tested by itself (tests/titlesAsked.test.mjs).

/** Titles read so far (null: the file has none). A file not in it is still to be read. */
export const known = new Map<string, string | null>();
// The requests on their way: every page render that still shows the file waits on the same one,
// so a title asked for under an older list of tabs still shows (plan 41, B3: it was missing until
// something else changed on the page).
const pending = new Map<string, Promise<void>>();

/** Ask for the titles of `paths` not read yet (`ask`: the server's answer for one file), and call
 *  `read` each time one of them is known. Returns a function that stops the calls (the page's
 *  render is gone); the requests go on, for the next one that asks. A file that can't be read now
 *  is asked again next time. */
export function askTitles(paths: string[], ask: (path: string) => Promise<{ title?: string | null }>, read: () => void): () => void {
  let live = true;
  for (const p of paths) {
    if (known.has(p)) continue;
    let asked = pending.get(p);
    if (!asked) {
      asked = ask(p)
        .then(
          (i) => void known.set(p, i.title || null),
          () => undefined, // gone or not readable now: asked again next time
        )
        .finally(() => pending.delete(p));
      pending.set(p, asked);
    }
    asked.then(() => {
      if (live && known.has(p)) read();
    });
  }
  return () => {
    live = false;
  };
}
