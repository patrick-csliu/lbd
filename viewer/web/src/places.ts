// The places a figure's look can grow by (plan 30, 0f; GET /api/places): their entries are LBD's own
// and any registered later (a plugin's). Read once per page load; while the server hasn't answered,
// or if it can't, the page shows LBD's own, as before.

import { useEffect, useState } from "react";

import { api } from "./api";
import type { Places } from "./api";
import { COMPLEX_MODES } from "./FileView";

let asked: Promise<Places | null> | null = null;

function places(): Promise<Places | null> {
  asked ??= api.places().catch(() => null); // not known: LBD's own only (a drawing still says why)
  return asked;
}

export function usePlaces(): Places | null {
  const [p, setP] = useState<Places | null>(null);
  useEffect(() => {
    let current = true;
    places().then((r) => current && setP(r));
    return () => {
      current = false;
    };
  }, []);
  return p;
}

/** The Complex values list for plot type `kind`: LBD's own forms in the page's words, then those
 *  registered later that are offered for it. */
export function useComplexModes(kind: string): [string, string][] {
  const p = usePlaces();
  const more = (p?.value_forms ?? []).filter((f) => !COMPLEX_MODES.some(([m]) => m === f.name) && (f.kinds === null || f.kinds.includes(kind)));
  return [...COMPLEX_MODES, ...more.map((f): [string, string] => [f.name, f.title])];
}
