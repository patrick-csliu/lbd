import { useEffect, useState } from "react";
import { api, baseName, StyleFileInfo } from "./api";
import { ConfirmDialog, ConfirmRequest } from "./menu";
import { mmOf } from "./styleFields";
import { newPresetNameProblem } from "./styleNames";
import { useToast } from "./toast";
import { useDiskVersion, useLatestVersion } from "./watch";
import { Icon } from "./icons";
import { FileHead } from "./ui/FileHead";

interface Props {
  path: string;
  previewPath: string | null;
  onImported: () => void | Promise<void>;
  onError: (msg: string) => void;
}

/** A .lbd.json style file from a folder: preview it on an open data file, or import it as a preset. */
export default function StyleFileView({ path, previewPath, onImported, onError }: Props) {
  const toast = useToast();
  const [info, setInfo] = useState<StyleFileInfo | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [showJson, setShowJson] = useState(false);
  const [confirm, setConfirm] = useState<ConfirmRequest | null>(null);
  // Read again when the style file changes on disk (while it is gone, the last one stays).
  const disk = useDiskVersion("file", path);
  const version = useLatestVersion(disk.version);

  useEffect(() => {
    api
      .styleFile(path)
      .then((i) => (setInfo(i), setError(null)))
      .catch((e) => setError((e as Error).message));
  }, [path, version]);

  useEffect(() => {
    if (!previewPath) return;
    let cancelled = false;
    let made: string | null = null;
    api
      .render(previewPath, null, null, null, path)
      .then((r) => {
        made = URL.createObjectURL(new Blob([r.svg], { type: "image/svg+xml" }));
        if (!cancelled) (setPreview(made), setPreviewError(null));
      })
      .catch((e) => !cancelled && setPreviewError((e as Error).message));
    return () => {
      cancelled = true;
      if (made) URL.revokeObjectURL(made);
    };
  }, [path, previewPath, version]);

  // the name is asked in LBD's dialog, with the Styles page's rule (F-1710), not the browser's prompt
  const importIt = async () => {
    if (!info) return;
    let names: string[];
    try {
      names = (await api.styles()).map((s) => s.name);
    } catch (e) {
      onError(`Can't load the styles: ${(e as Error).message}`);
      return;
    }
    setConfirm({
      title: "Import as a style preset",
      text: "Its name: letters, digits, space, _ . - (at most 64).",
      action: "Import",
      input: { value: info.name, check: (v) => newPresetNameProblem(v.trim(), names) },
      onConfirm: async (v?: string) => {
        const name = (v ?? "").trim();
        try {
          await api.importStyle(name, info.content ?? info.resolved); // as written: newer settings are kept
          toast(`Imported "${name}". It is now on the Styles page and in every Preset list.`);
          await onImported();
        } catch (e) {
          onError((e as Error).message);
        }
      },
    });
  };

  if (error) {
    return (
      <div className="file-view">
        <div className="error-box">
          <strong>Can't read this style file.</strong> {error}
        </div>
      </div>
    );
  }
  if (!info) return <div className="file-view muted pad">Loading…</div>;
  // the style's matplotlib settings (style version 4): size in inches, shown in mm as the forms do
  const rc = (info.resolved.rcparams ?? {}) as Record<string, unknown>;
  const size = Array.isArray(rc["figure.figsize"]) ? (rc["figure.figsize"] as number[]) : null;
  const family = Array.isArray(rc["font.family"]) ? (rc["font.family"] as string[]).join(", ") : String(rc["font.family"] ?? "matplotlib's default");

  return (
    <div className="file-view">
      <FileHead
        title={`Style: ${info.name}`}
        path={info.path}
        actions={
          <>
            <button className="primary" onClick={importIt}>
              Import as preset
            </button>
            <button className="ib" aria-label="Show in folder" title="Show in folder" onClick={() => api.reveal(path).catch((e) => onError(e.message))}>
              <Icon name="folder" />
            </button>
          </>
        }
      />
      {info.description && <p>{info.description}</p>}
      {info.warnings.length > 0 && (
        <ul className="warn-box" aria-label="Notes about this style file">
          {info.warnings.map((w) => (
            <li key={w}>{w}</li>
          ))}
        </ul>
      )}
      <dl className="props">
        <dt>Figure</dt>
        <dd>
          {size ? `${mmOf(size[0])} × ${mmOf(size[1])} mm` : "matplotlib's default size"}, {String(rc["savefig.dpi"] ?? "matplotlib's default")} dpi
        </dd>
        <dt>Font</dt>
        <dd>
          {family}, {String(rc["font.size"] ?? "matplotlib's default")} pt
        </dd>
      </dl>

      <h3>Preview</h3>
      {!previewPath && <p className="muted small">Open a data file in another tab to preview this style with it.</p>}
      {previewPath && <p className="muted small">With {baseName(previewPath)}</p>}
      {previewError && <div className="error-box">{previewError}</div>}
      {preview && (
        <div className="figure fit">
          <img src={preview} alt={`Preview of the style ${info.name}`} />
        </div>
      )}

      <div className="info-toggle">
        <button className="link" onClick={() => setShowJson((s) => !s)} aria-expanded={showJson}>
          {showJson ? "▾" : "▸"} All settings
        </button>
      </div>
      {showJson && <pre className="code-block">{JSON.stringify(info.resolved, null, 2)}</pre>}
      {confirm && <ConfirmDialog request={confirm} onClose={() => setConfirm(null)} />}
    </div>
  );
}
