import { useEffect, useState } from "react";
import { api, KindInfo } from "./api";
import { PLOT_KINDS } from "./plotKinds";

/**
 * The Plot type choice of Explore and Figure: the types the server knows, for this file. A type
 * that can't be used is greyed and says why. `onChoose` also gets the values that type can draw.
 */
export function PlotKindSelect({ path, value, first, page, onChoose }: { path: string; value: string; first?: string; page: "explore" | "figure"; onChoose: (kind: string, values: string[] | null) => void }) {
  const [kinds, setKinds] = useState<KindInfo[] | null>(null);
  useEffect(() => {
    let current = true;
    api.kinds(path, first ? { values: [first] } : {}).then(
      (r) => current && setKinds(r.kinds),
      () => current && setKinds(null), // the choice still works: the server says why when asked
    );
    return () => {
      current = false;
    };
  }, [path, first]);
  const known = (name: string) => PLOT_KINDS.find((k) => k.kind === name);
  const order = page === "figure" ? ["curve", "scatter", "heatmap"] : ["curve", "heatmap"];
  // a histogram is computed (it counts the values): Explore only (20.18)
  const names = [...order, ...(kinds ?? []).map((k) => k.name).filter((n) => !order.includes(n) && known(n) && (page === "figure" ? n !== "histogram" : known(n)?.explore))];
  // one name for a type on both pages (F-1105): the server's title, or these while it hasn't answered
  const title = (name: string, k?: KindInfo) => k?.title ?? { curve: "Curves", heatmap: "Heat map", scatter: "Scatter" }[name] ?? name;
  return (
    <select aria-label="Plot type" value={value} onChange={(e) => onChoose(e.target.value, kinds?.find((k) => k.name === e.target.value)?.values ?? null)}>
      {names.map((name) => {
        const k = kinds?.find((x) => x.name === name);
        // when the value shown doesn't fit, another that does is taken; greyed: none does
        const off = !!k?.why && k.values.length === 0;
        return (
          <option key={name} value={name} disabled={off} title={off ? k?.why ?? undefined : undefined}>
            {title(name, k)}
            {off && page === "explore" ? ` (${k?.why})` : ""}
          </option>
        );
      })}
    </select>
  );
}
