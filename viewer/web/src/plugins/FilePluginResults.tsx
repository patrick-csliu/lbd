// The plugins' results kept in a data file (plan 30e, 3d; server: plugin_results.parts): each
// plugin's part /plugins/<plugin-id>/, with what wrote it, when, what it holds, and Remove. A part that is
// sets of results of their own (a fit of one value in one direction) lists each by its name, with its own Remove. Shown
// in the file's details (FileDetails' About, FileFacts) only when the file has such a part, so a
// file without one looks as before. Read again when the file changes on disk.

import { shortMoment } from "../libraryColumns";
import { useEffect, useState } from "react";

import { api, baseName } from "../api";
import type { FilePluginPart } from "../api";
import { ConfirmDialog } from "../menu";
import type { ConfirmRequest } from "../menu";
import { useToast } from "../toast";
import { useDiskVersion } from "../watch";

export function FilePluginResults({ path }: { path: string }) {
  const toast = useToast();
  const disk = useDiskVersion("file", path);
  const [got, setGot] = useState<{ parts: FilePluginPart[]; version: string | null; error?: string } | null>(null);
  const [confirm, setConfirm] = useState<ConfirmRequest | null>(null);

  useEffect(() => {
    let live = true;
    api
      .filePluginParts(path)
      .then((r) => live && setGot(r))
      .catch((e) => live && setGot({ parts: [], version: null, error: (e as Error).message }));
    return () => {
      live = false;
    };
  }, [path, disk.version]);

  if (!got || (!got.parts.length && !got.error)) return null;
  const remove = (part: FilePluginPart) =>
    setConfirm({
      title: `Remove the results of ${part.plugin_name ?? part.plugin}?`,
      text: `LBD deletes the part /plugins/${part.plugin} of ${baseName(path)} (${part.contents}). Its data, metadata, labels and saved views stay as they are. You can bring it back for 90 days: Earlier versions, on this computer.`,
      action: "Remove",
      danger: true,
      onConfirm: async () => {
        const r = await api.removeFilePluginPart(path, part.plugin, got.version ?? "");
        setGot(r);
        toast(`The results of ${part.plugin_name ?? part.plugin} were removed from ${baseName(path)}.`);
      },
    });
  const removeSet = (part: FilePluginPart, set: FilePluginPart["sets"][number]) =>
    setConfirm({
      title: `Remove “${set.label}”?`,
      text: `LBD deletes this result of ${part.plugin_name ?? part.plugin} from ${baseName(path)}${set.meta.length ? `, and the ${set.meta.length} metadata entries written with it (${set.meta.slice(0, 3).join(", ")}${set.meta.length > 3 ? ", …" : ""})` : ""}. Its other results, its data, ${set.meta.length ? "other " : ""}metadata, labels and saved views stay as they are. You can bring it back for 90 days: Earlier versions, on this computer.`,
      action: "Remove",
      danger: true,
      onConfirm: async () => {
        const r = await api.removeFilePluginPart(path, part.plugin, got.version ?? "", set.group);
        setGot(r);
        toast(`“${set.label}” was removed from ${baseName(path)}.`);
      },
    });
  const when = (written: string) => (written ? ` · ${shortMoment(Date.parse(written) / 1000, true)}` : "");
  return (
    <>
      <dt title="Results a plugin keeps in this file (its part /plugins/<plugin-id>/), written after you confirmed">Plugins' results</dt>
      <dd className="plugin-parts">
        {got.error && <span className="muted">{`They couldn't be read: ${got.error}`}</span>}
        {got.parts.flatMap((part) =>
          part.sets.length ? (
            part.sets.map((set) => (
              <div key={`${part.plugin}/${set.group}`} className="plugin-part">
                <span title={`Made by ${part.plugin_name ?? part.plugin} ${part.version}; in the file: /plugins/${part.plugin}/${set.group}`}>
                  {set.label}
                  <span className="muted small">{`${set.curves !== null && set.curves > 1 ? ` · ${set.curves} curves` : ""}${when(set.written)}`}</span>
                </span>
                <button className="link" aria-label={`Remove ${set.label}`} onClick={() => removeSet(part, set)}>
                  Remove
                </button>
              </div>
            ))
          ) : (
            <div key={part.plugin} className="plugin-part">
              <span title={fromText(part)}>
                {`${part.plugin_name ?? part.plugin} ${part.version}`}
                <span className="muted small">{` · ${part.contents}${when(part.written)}`}</span>
              </span>
              <button className="link" onClick={() => remove(part)}>
                Remove
              </button>
            </div>
          ),
        )}
        {confirm && <ConfirmDialog request={confirm} onClose={() => setConfirm(null)} />}
      </dd>
    </>
  );
}

/** What made them, for the tooltip: the contribution and its parameters (the part's `from`). */
function fromText(part: FilePluginPart): string {
  const from = part.from;
  if (from && typeof from === "object" && !Array.isArray(from)) {
    const params = JSON.stringify(from.parameters ?? {});
    return `Written by ${part.plugin} ${part.version} (${String(from.contribution ?? "")}${params !== "{}" ? `, ${params}` : ""})`;
  }
  return `Written by ${part.plugin} ${part.version}`;
}
