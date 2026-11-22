import { useEffect, useState } from "react";
import { api, LIBRARY_QUERY_KEY, LibraryQuery, SearchParse } from "./api";
import { filtersText, OldFilters } from "./searchText";

/**
 * The Library's search and order of this browser tab. They live in App, not in the Library page,
 * so that the Files sidebar of Explore and Figure lists the same files ("Library selection"), and
 * they are kept per browser tab (sessionStorage): two windows can work on two selections, and
 * reloading the page keeps them.
 *
 * Every filter is a part of the search text (plan 22.4): the left boxes write theirs into it.
 * Before that, the filters were kept as separate fields (folder, date, project, tags, users,
 * starred, conflicts); such a kept or handed-over query is read once as the text with the same
 * meaning (searchText.ts `filtersText`, the same rules as the server's), here in the page, so a
 * reload shows the list at once without asking the server first.
 */

export const NO_FILTERS: LibraryQuery = { q: "", sort: "date", order: "desc" };

const KEY = LIBRARY_QUERY_KEY;
const OLD_FIELDS = ["folder", "date", "project", "tags", "users", "starred", "conflicts"];

/** A stored or handed-over query, checked field by field: anything unexpected is left at its
 *  default; the separate filters of before plan 22 become the same text. */
export function parseLibraryQuery(text: string | null): LibraryQuery | null {
  if (!text) return null;
  try {
    const o = JSON.parse(text) as Record<string, unknown>;
    if (!o || typeof o !== "object") return null;
    const str = (v: unknown) => (typeof v === "string" ? v : "");
    const strs = (v: unknown) => (Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : []);
    let q = str(o.q);
    if (OLD_FIELDS.some((k) => k in o)) {
      const old: OldFilters = {
        folder: typeof o.folder === "string" ? o.folder : null,
        date: str(o.date),
        project: str(o.project),
        tags: strs(o.tags),
        users: strs(o.users),
        starred: o.starred === true,
        conflicts: o.conflicts === true,
        q,
      };
      q = filtersText(old);
    }
    return {
      q,
      sort: (typeof o.sort === "string" ? o.sort : NO_FILTERS.sort) as LibraryQuery["sort"],
      order: o.order === "asc" ? "asc" : "desc",
    };
  } catch {
    return null;
  }
}

/** This tab's search: handed over in the address (a new browser page made from another one,
 * see viewerUrl), else as kept for this tab. */
export function loadLibraryQuery(): LibraryQuery {
  const given = parseLibraryQuery(new URL(window.location.href).searchParams.get("library"));
  if (given) {
    saveLibraryQuery(given);
    return given;
  }
  try {
    return parseLibraryQuery(sessionStorage.getItem(KEY)) ?? NO_FILTERS;
  } catch {
    return NO_FILTERS;
  }
}

export function saveLibraryQuery(q: LibraryQuery): void {
  try {
    sessionStorage.setItem(KEY, JSON.stringify(q));
  } catch {
    /* storage unavailable: the search just isn't kept over a reload */
  }
}

/** Whether the search narrows the list (the order alone doesn't). */
export function hasFilters(q: LibraryQuery): boolean {
  return !!q.q.trim();
}

/** A search text read by the server's rules (GET /api/library/parse): its parts (the chips, the
 *  left boxes) and mistakes. `parsed.text` is the text they belong to (the places are in it);
 *  `error`: the server couldn't be asked. */
export function useSearchParse(text: string): { parsed: { text: string; parse: SearchParse } | null; error: string | null } {
  const [parsed, setParsed] = useState<{ text: string; parse: SearchParse } | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!text.trim()) {
      setParsed({ text, parse: { parts: [], problems: [] } });
      setError(null);
      return;
    }
    const stop = new AbortController();
    api
      .libraryParse(text, stop.signal)
      .then((parse) => {
        setParsed({ text, parse });
        setError(null);
      })
      .catch((e) => {
        if (stop.signal.aborted) return;
        setError(`The search couldn't be read: ${(e as Error).message}`);
      });
    return () => stop.abort();
  }, [text]);
  return { parsed, error };
}
