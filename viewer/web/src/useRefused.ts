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
    // (a plugin's results come and go without the file changing: asked again with other values, F-3305)
  }, [info.path, info.version, info.values.map((v) => v.name).join("|")]); // eslint-disable-line react-hooks/exhaustive-deps
  return kinds?.find((k) => k.name === kind)?.refused ?? {};
}
