import { useEffect, useState } from "react";
import { api } from "./api";

// Titles read once per file in this browser tab (the Library's index answers at once).
const known = new Map<string, string | null>();

/** The titles of these files (null: none, or not read yet), for tabs that don't get them
 *  otherwise (the Figure page's tabs: F-1212, one name rule on every page). */
export function useFileTitles(paths: string[]): Record<string, string | null> {
  const [, setRead] = useState(0);
  const key = paths.join("\n");
  useEffect(() => {
    let live = true;
    for (const p of paths) {
      if (known.has(p)) continue;
      known.set(p, null);
      api
        .libraryFile(p)
        .then((i) => {
          known.set(p, i.title || null);
          if (live) setRead((n) => n + 1);
        })
        .catch(() => known.delete(p)); // gone or not readable now: asked again next time
    }
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return Object.fromEntries(paths.map((p) => [p, known.get(p) ?? null]));
}
