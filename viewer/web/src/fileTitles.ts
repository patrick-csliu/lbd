import { useEffect, useState } from "react";
import { api } from "./api";
import { askTitles, known } from "./titlesAsked";

/** The titles of these files (null: none, or not read yet), for tabs that don't get them
 *  otherwise (the Figure page's tabs: F-1212, one name rule on every page). Read once per file in
 *  this browser tab (the Library's index answers at once). */
export function useFileTitles(paths: string[]): Record<string, string | null> {
  const [, setRead] = useState(0);
  const key = paths.join("\n");
  useEffect(
    () => askTitles(paths, (p) => api.libraryFile(p), () => setRead((n) => n + 1)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [key],
  );
  return Object.fromEntries(paths.map((p) => [p, known.get(p) ?? null]));
}
