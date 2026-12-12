// What a plugin's call handed back for LBD to write into a file (plan 30e, 3d; server:
// plugin_results.py): results to keep in the file's /plugins/<plugin-id>/ part, or changes to its
// metadata. Nothing is written until the user confirms in ProposalDialog (one at a time, in the
// order they came); Cancel drops it. A proposal LBD couldn't take is said at once, with the
// plugin's name and Show in Output.

import { useSyncExternalStore } from "react";

import { api } from "../api";
import type { MetaProposal, Proposal, ResultsProposal } from "../api";
import { showInOutput } from "../OutputPanel";

export type Asked = ResultsProposal | MetaProposal;
type Toast = (text: string, kind?: "info" | "warning" | "error", action?: { label: string; onClick: () => void }) => void;

let waiting: { proposal: Asked; toast: Toast; done?: () => void }[] = [];
const listeners = new Set<() => void>();

function changed() {
  listeners.forEach((f) => f());
}

/** The proposals of a call's answer: those LBD couldn't take said now, the others asked in turn.
 *  `done`: called after one is written. */
export function askProposals(toast: Toast, proposals: Proposal[] | undefined, done?: () => void): void {
  for (const p of proposals ?? []) {
    if (p.kind === "refused") {
      toast(p.text, "warning", { label: "Show in Output", onClick: () => showInOutput(p.plugin, p.call) });
    } else {
      waiting = [...waiting, { proposal: p, toast, done }];
    }
  }
  changed();
}

/** The proposal asked now (the first waiting), for the dialog. */
export function useProposal(): { proposal: Asked; toast: Toast } | null {
  return useSyncExternalStore(
    (f) => {
      listeners.add(f);
      return () => void listeners.delete(f);
    },
    () => waiting[0] ?? null,
    () => waiting[0] ?? null,
  );
}

function next(p: Asked) {
  waiting = waiting.filter((w) => w.proposal !== p);
  changed();
}

/** Write it (a metadata proposal: only `keys`); a refusal is thrown (the dialog shows it). */
export async function applyProposal(p: Asked, toast: Toast, keys?: string[]): Promise<void> {
  await api.applyPluginProposal(p.id, keys);
  const done = waiting.find((w) => w.proposal === p)?.done;
  next(p);
  done?.();
  const n = keys?.length ?? 0;
  toast(
    p.kind === "results"
      ? p.text
        ? `Saved in ${p.name}: ${p.text}.`
        : `${p.plugin_name}: its results are kept in ${p.name}.`
      : `${p.plugin_name}: ${n} metadata change${n === 1 ? "" : "s"} written into ${p.name}.`,
  );
}

/** Cancel: nothing is written (the server forgets it too). */
export function dropProposal(p: Asked): void {
  if (!waiting.some((w) => w.proposal === p)) return; // written already (the dialog closes after Keep)
  next(p);
  void api.dropPluginProposal(p.id).catch(() => {
    // already answered or forgotten: nothing to drop, nothing was written
  });
}
