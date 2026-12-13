import { useEffect, useState } from "react";
import { api, KindInfo } from "./api";
import { learnKinds } from "./plotKinds";
import { usePlugins } from "./plugins/plugins";
import type { Plugin } from "./plugins/plugins";

/**
 * The Plot type choice of Explore and Figure: the types the server knows, for this file. A type
 * that can't be used is greyed and says why. `onChoose` also gets the values that type can draw.
 * The list follows the plugins as they are turned on and off; a type that isn't there any more
 * stays the one shown, saying what is missing, so another (Curves too) can be chosen.
 */
export function PlotKindSelect({ path, value, first, offered = "", page, onChoose }: { path: string; value: string; first?: string; /** the values listed now: asked again when they change */ offered?: string; page: "explore" | "figure"; onChoose: (kind: string, values: string[] | null) => void }) {
  const [kinds, setKinds] = useState<KindInfo[] | null>(null);
  const { revision, all } = usePlugins();
  useEffect(() => {
    let current = true;
    api.kinds(path, first ? { values: [first] } : {}).then(
      (r) => {
        learnKinds(r.kinds); // the rows of types this page has none of
        if (current) setKinds(r.kinds);
      },
      () => current && setKinds(null), // the choice still works: the server says why when asked
    );
    return () => {
      current = false;
    };
  }, [path, first, revision, offered]);
  const order = page === "figure" ? ["curve", "scatter", "heatmap"] : ["curve", "heatmap"];
  // every type the server knows that this page shows: a computed one (Histogram, it counts the
  // values) is Explore only (20.18)
  const names = [...order, ...(kinds ?? []).filter((k) => !order.includes(k.name) && (page === "figure" ? k.figure : k.explore)).map((k) => k.name)];
  // one name for a type on both pages (F-1105): the server's title, or these while it hasn't answered
  const title = (name: string, k?: KindInfo) => k?.title ?? { curve: "Curves", heatmap: "Heat map", scatter: "Scatter" }[name] ?? name;
  const missing = value !== "" && value !== "auto" && kinds !== null && !names.includes(value);
  const option = (name: string) => {
    const k = kinds?.find((x) => x.name === name);
    // when the value shown doesn't fit, another that does is taken; greyed: none does
    const off = !!k?.why && k.values.length === 0;
    return (
      <option key={name} value={name} disabled={off} title={off ? k?.why ?? undefined : undefined}>
        {title(name, k)}
        {off && page === "explore" ? ` (${k?.why})` : ""}
      </option>
    );
  };
  return (
    <select aria-label="Plot type" value={value} onChange={(e) => onChoose(e.target.value, kinds?.find((k) => k.name === e.target.value)?.values ?? null)}>
      {missing && <option value={value}>{missingType(value, all)}</option>}
      {names.filter((name) => !name.includes(":")).map(option)}
      {/* the plugins' types by plugin: two plugins may give theirs the same title (F-3207) */}
      {[...new Set(names.filter((name) => name.includes(":")).map((name) => name.split(":")[0]))].map((id) => (
        <optgroup key={id} label={all.find((p) => p.id === id)?.name ?? id}>
          {names.filter((name) => name.startsWith(`${id}:`)).map(option)}
        </optgroup>
      ))}
    </select>
  );
}

/** A plugin's plot type ("<plugin id>:<name>") that isn't offered now, in words. */
function missingType(value: string, all: Plugin[]): string {
  const [id, name] = value.split(":");
  const plugin = all.find((p) => p.id === id);
  if (!plugin) return `${name ?? value}: needs ${id}, not added here`;
  return `${plugin.parts.plot_types.find((t) => t.name === name)?.title ?? name}: ${plugin.name} is off`;
}
