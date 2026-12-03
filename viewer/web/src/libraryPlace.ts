import type { LibraryFacets, LibraryRow, SearchProblem } from "./api";

/**
 * What the Library page leaves behind when another page is shown, for this browser tab only (a
 * reload starts afresh). The Library page is made again each time it is shown (Explore and Figure
 * are only hidden), so nothing of this can live in it; it is kept here, outside every component.
 *
 * - Where the list was, per search (plan 29, item 1). One place: the last search's, in its view
 *   (the list's rows and the Pictures view's lines of cards are different heights): `placeKey`.
 *   Another search starts at the top, as before.
 * - The last answers (plan 32, item 7): the rows of the pages in view with the total, and the
 *   counts of the left boxes, each with the Library's change counter (`generation`) they were
 *   read at. Coming back shows them at once, at the remembered place; they are read again only
 *   when the counter has changed meanwhile, and then in place (the old rows stay until the new
 *   ones arrive). One set: the last search's.
 */

let place: { key: string; top: number; shown: string | null } | null = null;
let size: { height: number; width: number } | null = null;

/** The key of a search's place: the search with its order, and the view. */
export function placeKey(queryKey: string, pictures: boolean): string {
  return `${pictures ? "pictures" : "list"}|${queryKey}`;
}

/** Where the list was when this search was last shown (`top`, px), and the selected file if it
 *  was in view then (`shown`: it is kept in view when the list comes back, e.g. in a smaller
 *  window); null: from the top. */
export function rememberedPlace(key: string): { top: number; shown: string | null } | null {
  return place && place.key === key ? { top: place.top, shown: place.shown } : null;
}

/** Remember where the list is for this search (each scroll and selection: a plain store, nothing
 *  is drawn). */
export function rememberPlace(key: string, top: number, shown: string | null): void {
  place = top > 0 ? { key, top, shown } : null;
}

/** The list's window size when it was last measured (null: not shown yet in this tab): the page
 *  starts with it, so the rows it asks for first are the ones it will show. */
export function rememberedSize(): { height: number; width: number } | null {
  return size;
}

export function rememberSize(height: number, width: number): void {
  if (height > 0 && width > 0) size = { height, width };
}

/** The rows last shown for a search: its pages (page number → rows) each with the change
 *  counter it was read at, the total and the search's problems. */
export interface KeptRows {
  key: string;
  total: number;
  pages: Map<number, { rows: LibraryRow[]; generation: number }>;
  problems: SearchProblem[];
}

let rows: KeptRows | null = null;

/** The rows kept for this search (its `queryKey`), or null. */
export function keptRows(key: string): KeptRows | null {
  return rows && rows.key === key ? rows : null;
}

export function keepRows(kept: KeptRows): void {
  rows = kept;
}

let facets: { key: string; generation: number; facets: LibraryFacets } | null = null;

/** The counts kept for this search and these folders (`key`), with the change counter they were
 *  read at, or null. */
export function keptFacets(key: string): { generation: number; facets: LibraryFacets } | null {
  return facets && facets.key === key ? facets : null;
}

export function keepFacets(key: string, generation: number, answer: LibraryFacets): void {
  facets = { key, generation, facets: answer };
}
