// The results of an analysis in a tab (a fitted parameter over the swept axes, in a panel of its own) and the panel of
// the curves they are of, kept on the same place (plan 37): a point chosen in the results shows its curve, and
// another curve, chosen by its sliders, its cursor or the tab, marks its point. The active panel leads
// and the other follows, never both ways at once, so they can't chase each other. Draws nothing.

import { useEffect } from "react";

import type { CursorAsk, PlotSpec } from "../api";
import { useResults } from "./analysisStore";

/** Who leads: the point in the active panel of results (`to`: the panel of its curves), or the curve of the active
 *  panel (`panels`: those of its results). */
export type Leading = { lead: "point"; to: string; at: Record<string, number> } | { lead: "curve"; from: string; panels: string[] };

interface Props {
  path: string;
  follow: Leading;
  live: Record<string, { resolved: { kind: string; spec: PlotSpec } | null } | undefined>;
  /** show the curve at a place */
  goTo: (panel: string, at: Record<string, number>) => void;
  /** a panel of results goes to a place, its cursor 1 on the point */
  mark: (panel: string, at: Record<string, number>, cursor: CursorAsk | null) => void;
}

export function FollowResults({ path, follow, live, goTo, mark }: Props) {
  const r = useResults(path);
  // the curve of the active panel: as the server answered for it (always one it shows)
  const curve = follow.lead === "curve" ? (Object.entries(r.shown).find(([k, s]) => k.startsWith(`${follow.from}|`) && s.all)?.[1] ?? null) : null;

  const point = follow.lead === "point" ? JSON.stringify([follow.to, follow.at]) : "";
  useEffect(() => {
    if (follow.lead === "point" && Object.keys(follow.at).length) goTo(follow.to, follow.at);
  }, [point]); // eslint-disable-line react-hooks/exhaustive-deps

  const shown = follow.lead === "curve" ? follow.panels.map((id) => [id, live[id]?.resolved?.spec.x, live[id]?.resolved?.spec.y, live[id]?.resolved?.spec.series, live[id]?.resolved?.spec.values]) : [];
  const marks = follow.lead === "curve" && curve ? JSON.stringify([curve.at, shown]) : "";
  useEffect(() => {
    if (follow.lead !== "curve" || !curve?.all) return;
    for (const id of follow.panels) {
      const plot = live[id]?.resolved, spec = plot?.spec;
      if (!spec) continue;
      const map = plot!.kind === "heatmap";
      const on = (axis: string | null | undefined) => {
        const a = curve.all!.axes.find((x) => x.name === axis);
        return a ? a.data[curve.at[a.name] ?? 0] : null;
      };
      const x = on(spec.x), y = map ? on(spec.y) : 0;
      const series = spec.series && spec.series !== "none" ? (curve.at[spec.series] ?? 0) : 0;
      mark(id, curve.at, x === null || y === null ? null : { x, y, ...(map ? {} : { trace: series }) });
    }
  }, [marks]); // eslint-disable-line react-hooks/exhaustive-deps
  return null;
}
