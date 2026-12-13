// Asking before LBD writes what a plugin handed back into a file (plan 30e, 3d; proposals.ts):
// results kept in the file's /plugins/<plugin-id>/ part (Keep), or metadata changes, each shown
// old → new with a tick box (Write ticked). Nothing is written before the user confirms; Cancel
// (or Esc) drops it. A file changed since the plugin ran is refused, and the dialog says why.
// Shown once for the whole page (main.tsx), like the parameters form.

import { useMemo, useRef, useState } from "react";

import { ConfirmDialog } from "../menu";
import type { ConfirmRequest } from "../menu";
import { applyProposal, dropProposal, useProposal } from "./proposals";
import type { Asked } from "./proposals";

export function PluginProposalDialog() {
  const asked = useProposal();
  return asked ? <Asking key={asked.proposal.id} proposal={asked.proposal} toast={asked.toast} /> : null;
}

function Asking({ proposal: p, toast }: { proposal: Asked; toast: Parameters<typeof applyProposal>[1] }) {
  const ticked = useRef<string[]>((p.changes ?? []).map((c) => c.key));
  const request: ConfirmRequest = useMemo(() => {
    // a plugin's own screen asks without a menu action of yours: the dialog says so (review 30h #10)
    const fromScreen = p.screen ? (
      <p className="muted small">{`Asked by ${p.plugin_name}'s own screen, not by an action you chose in LBD's menus.`}</p>
    ) : null;
    // (the title has the name of results already: what follows it is left)
    const left = p.kind === "results" && p.title && p.text.startsWith(p.title) ? p.text.slice(p.title.length).replace(/^; /, "") : p.kind === "results" ? p.text : "";
    const rest = left.charAt(0).toUpperCase() + left.slice(1);
    return p.kind === "results"
        ? {
            title: p.title ? `Save “${p.title}” in ${p.name}?` : `${p.plugin_name}: keep its results in ${p.name}?`,
            text: rest || undefined,
            action: p.title ? "Save" : "Keep",
            body: (
              <>
                {fromScreen}
                <p className="muted small">
                  {p.groups ? `LBD writes its numbers into the file (/plugins/${p.plugin})` : `LBD writes ${p.contents} into the file's part for ${p.plugin_name} (/plugins/${p.plugin})`}
                  {p.replaced ? `, in place of ${p.replaced}` : p.replaces ? `, in place of its results there now` : ""}
                  {p.groups ? ". The other saved results stay" : ""}
                  {p.changes ? ". Its data, labels and saved views stay as they are" : ". Its data, metadata, labels and saved views stay as they are"}
                  {". Remove takes them out again (the file's details)."}
                </p>
                {!!p.waiting?.length && (
                  <p className="small">
                    <strong>Not saved yet:</strong> {p.waiting.map((w) => `“${w}”`).join(", ")}. Each is saved on its own.
                  </p>
                )}
                {p.changes && <AlsoMetadata proposal={p} onChange={(keys) => (ticked.current = keys)} />}
              </>
            ),
            onConfirm: () => applyProposal(p, toast, p.changes ? ticked.current : undefined),
          }
        : {
            title: `${p.plugin_name}: change the metadata of ${p.name}?`,
            text: p.why || undefined,
            action: "Write ticked",
            body: (
              <>
                {fromScreen}
                <Changes proposal={p} onChange={(keys) => (ticked.current = keys)} />
              </>
            ),
            onConfirm: () => {
              if (ticked.current.length === 0) throw new Error("Nothing is ticked: tick the changes to write, or Cancel.");
              return applyProposal(p, toast, ticked.current);
            },
          };
  }, [p, toast]);
  return <ConfirmDialog request={request} onClose={() => dropProposal(p)} />;
}

/** The metadata offered with results: one tick for all of it, each key to see and untick below. */
function AlsoMetadata({ proposal, onChange }: { proposal: Asked; onChange: (keys: string[]) => void }) {
  const [on, setOn] = useState(true);
  const gone = proposal.kind === "results" ? proposal.gone : undefined;
  return (
    <>
      <label className="check">
        <input
          type="checkbox"
          checked={on}
          onChange={(e) => {
            setOn(e.target.checked);
            onChange(e.target.checked ? proposal.changes!.map((c) => c.key) : []);
          }}
        />{" "}
        Also as metadata, so the Library can search it
      </label>
      {on && (
        <details className="small">
          <summary>
            The {proposal.changes!.length} entries
            {gone?.length ? `; ${gone.length} of the earlier results are taken out` : ""}
          </summary>
          {!!gone?.length && <p className="muted">Taken out: {gone.join(", ")}</p>}
          <Changes proposal={proposal} onChange={onChange} />
        </details>
      )}
    </>
  );
}

function Changes({ proposal, onChange }: { proposal: Asked; onChange: (keys: string[]) => void }) {
  const [ticked, setTicked] = useState<string[]>(() => proposal.changes!.map((c) => c.key));
  const toggle = (key: string) => {
    const next = ticked.includes(key) ? ticked.filter((k) => k !== key) : [...ticked, key];
    setTicked(next);
    onChange(next);
  };
  return (
    <table className="proposal-changes">
      <thead>
        <tr>
          <th aria-label="Write" />
          <th>Key</th>
          <th>Now</th>
          <th>Proposed</th>
        </tr>
      </thead>
      <tbody>
        {proposal.changes!.map((c) => (
          <tr key={c.key}>
            <td>
              <input type="checkbox" checked={ticked.includes(c.key)} onChange={() => toggle(c.key)} aria-label={`Write ${c.key}`} />
            </td>
            <td>{c.key}</td>
            <td className={c.old_text === null ? "muted" : undefined}>{c.old_text ?? "(none)"}</td>
            <td>{c.new_text}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
