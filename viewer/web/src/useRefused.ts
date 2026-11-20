// Which values a plot type can't draw, and why (plan 21, F-016), from the server's /api/kinds: a
// value list greys such a value out with the reason instead of offering a choice the figure refuses.

import { useEffect, useState } from "react";

import { api } from "./api";
import type { FileInfo, KindInfo } from "./api";

export function useRefused(info: FileInfo, kind: string): Record<string, string> {
  const [kinds, setKinds] = useState<KindInfo[] | null>(null);
  useEffect(() => {
    let current = true;
    api.kinds(info.path, {}).then(
      (k) => current && setKinds(k.kinds),
      () => current && setKinds(null),        // not known: nothing greyed out (the figure still says why)
    );
    return () => {
      current = false;
    };
  }, [info.path, info.version]);
  return kinds?.find((k) => k.name === kind)?.refused ?? {};
}
