// The places a figure's look can grow by (plan 30, 0f; GET /api/places): their entries are LBD's own
// and any registered later (a plugin's). Read once per page load; while the server hasn't answered,
// or if it can't, the page shows LBD's own, as before.

import { useEffect, useState } from "react";

import { api } from "./api";
import type { Places } from "./api";
import { COMPLEX_MODES } from "./FileView";
import { usePlugins } from "./plugins/plugins";

// read again when the plugins change (their value forms come and go with them: plan 30, 3a)
let asked: { revision: number; answer: Promise<Places | null> } | null = null;

function places(revision: number): Promise<Places | null> {
  if (!asked || asked.revision !== revision) {
    asked = { revision, answer: api.places().catch(() => null) }; // not known: LBD's own only (a drawing still says why)
  }
  return asked.answer;
}

export function usePlaces(): Places | null {
  const { revision } = usePlugins();
  const [p, setP] = useState<Places | null>(null);
  useEffect(() => {
    let current = true;
    places(revision).then((r) => current && setP(r));
    return () => {
      current = false;
    };
  }, [revision]);
  return p;
}

/** The Complex values list for plot type `kind`: LBD's own forms in the page's words, then those
 *  registered later that are offered for it. A plugin's are Explore's only (`page`; plan 30, 3a):
 *  a figure is drawn the same by every language, without plugins. */
export function useComplexModes(kind: string, page: "explore" | "figure" = "explore"): [string, string][] {
  const p = usePlaces();
  const more = (p?.value_forms ?? []).filter((f) => !COMPLEX_MODES.some(([m]) => m === f.name) && (f.kinds === null || f.kinds.includes(kind)) && !(f.plugin && page === "figure"));
  return [...COMPLEX_MODES, ...more.map((f): [string, string] => [f.name, f.title])];
}
