/**
 * Where the Library's list was, per search (plan 29, item 1). The Library page is made again each
 * time it is shown (Explore and Figure are only hidden), so its scroll position can't live in it:
 * it is kept here, outside every component, for this browser tab only (a reload starts at the top,
 * as before). One place: the last search's, in its view (the list's rows and the Pictures view's
 * lines of cards are different heights): `placeKey`. Another search starts at the top, as before.
 */

let place: { key: string; top: number; shown: string | null } | null = null;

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
