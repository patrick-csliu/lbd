// The plugins' results kept in a data file (plan 30e, 3d; server: plugin_results.parts): each
// plugin's part /plugins/<plugin-id>/, with what wrote it, when, what it holds, and Remove. Shown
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
      text: `LBD deletes the part /plugins/${part.plugin} of ${baseName(path)} (${part.contents}). Its data, metadata, labels and saved views stay as they are. This can't be undone.`,
      action: "Remove",
      danger: true,
      onConfirm: async () => {
        const r = await api.removeFilePluginPart(path, part.plugin, got.version ?? "");
        setGot(r);
        toast(`The results of ${part.plugin_name ?? part.plugin} were removed from ${baseName(path)}.`);
      },
    });
  return (
    <>
      <dt title="Results a plugin keeps in this file (its part /plugins/<plugin-id>/), written after you confirmed">Plugins' results</dt>
      <dd className="plugin-parts">
        {got.error && <span className="muted">{`They couldn't be read: ${got.error}`}</span>}
        {got.parts.map((part) => (
          <div key={part.plugin} className="plugin-part">
            <span title={fromText(part)}>
              {`${part.plugin_name ?? part.plugin} ${part.version}`}
              <span className="muted small">{` · ${part.contents}${part.written ? ` · ${shortMoment(Date.parse(part.written) / 1000, true)}` : ""}`}</span>
            </span>
            <button className="link" onClick={() => remove(part)}>
              Remove
            </button>
          </div>
        ))}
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
