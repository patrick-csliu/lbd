// Earlier versions of what LBD Viewer replaced or removed in a data file (plan 39 step 6; server: earlier.py): its saved view,
// metadata, labels and plugins' results, kept on this computer, each with Bring back. Shown in the file's details (FileDetails'
// About, FileFacts) only when there is one, folded; read again when the file changes on disk.

import { useEffect, useState } from "react";

import { api, baseName } from "./api";
import type { EarlierVersion } from "./api";
import { shortMoment } from "./libraryColumns";
import { ConfirmDialog } from "./menu";
import type { ConfirmRequest } from "./menu";
import { useToast } from "./toast";
import { FoldMark } from "./ui/Fold";
import { useDiskVersion } from "./watch";

export function FileEarlier({ path }: { path: string }) {
  const toast = useToast();
  const disk = useDiskVersion("file", path);
  const [got, setGot] = useState<{ versions: EarlierVersion[]; version: string | null } | null>(null);
  const [open, setOpen] = useState(false);
  const [confirm, setConfirm] = useState<ConfirmRequest | null>(null);
  useEffect(() => {
    let live = true;
    api.fileEarlier(path).then((r) => live && setGot(r), () => live && setGot(null)); // (can't be read now: the details say why)
    return () => {
      live = false;
    };
  }, [path, disk.version, open]);
  if (!got?.versions.length) return null;
  const back = (v: EarlierVersion) =>
    setConfirm({
      title: `Bring back ${v.title.toLowerCase()} of ${baseName(path)}?`,
      text: `${v.text}. It takes the place of what is there now, which becomes an earlier version itself. The measured data isn't touched.`,
      action: "Bring back",
      onConfirm: async () => {
        setGot(await api.bringBackEarlier(path, v.number, v.kind === "labels" ? null : got.version));
        toast(`${v.title} brought back: ${v.text}.`);
      },
    });
  return (
    <>
      <dt title="What LBD Viewer replaced or removed in this file, kept on this computer for 90 days">Earlier versions</dt>
      <dd className="plugin-parts file-earlier">
        <button className="link" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
          <FoldMark open={open} /> {got.versions.length} on this computer
        </button>
        {open &&
          got.versions.map((v) => (
            <div key={v.number} className="plugin-part">
              <span title={`Until: ${v.done}`}>
                {v.title}: {v.text}
                <span className="muted small">{` · until ${shortMoment(v.kept, true)} (${v.done})`}</span>
              </span>
              <button className="link" aria-label={`Bring back ${v.title.toLowerCase()} of ${shortMoment(v.kept, true)}`} onClick={() => back(v)}>
                Bring back
              </button>
            </div>
          ))}
        {confirm && <ConfirmDialog request={confirm} onClose={() => setConfirm(null)} />}
      </dd>
    </>
  );
}
