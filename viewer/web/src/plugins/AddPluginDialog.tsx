// Add a plugin (Settings → Plugins, ☰ → Plugins; plan 30d, 2b): from its project folder (the
// folder with its pyproject.toml). Before anything is added or run, the dialog lists what each of
// its plugins adds and declares, read by the server from the manifest (the user's choices B1/B2);
// Add then adds it, off until turned on. (A plugin packed as a file is added by a later part of
// plan 30, 30f.)

import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";

import { api, ApiError } from "../api";
import type { PluginPreview } from "../api";
import { useFocusReturn } from "../overlay";
import { useToast } from "../toast";
import { Problem } from "../ui/messages";
import { PluginFacts } from "./PluginCard";
import { previewPlugin, readPlugins } from "./plugins";

export function AddPluginDialog({ onClose }: { onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useFocusReturn(ref);
  const toast = useToast();
  const [path, setPath] = useState("");
  const [preview, setPreview] = useState<PluginPreview | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    ref.current?.showModal();
  }, []);

  const failed = (e: unknown) => (e instanceof Error ? e.message : String(e));
  const look = async (folder: string) => {
    const p = folder.trim().replace(/^"(.*)"$/, "$1");
    if (!p) return;
    setPath(p);
    setPreview(null);
    setProblem(null);
    setBusy(true);
    try {
      setPreview(await api.pluginPreview(p));
    } catch (e) {
      setProblem(failed(e));
    } finally {
      setBusy(false);
    }
  };
  const browse = async () => {
    try {
      const r = await api.pluginPickFolder();
      if (r.path) await look(r.path);
    } catch (e) {
      // 501: no folder dialog on this computer: the path box still works
      if (e instanceof ApiError && e.status === 501) setProblem(`${failed(e)}.`);
      else setProblem(failed(e));
    }
  };
  const add = async () => {
    if (!preview) return;
    setBusy(true);
    try {
      await api.addPlugin(preview.folder);
      await readPlugins();
      const names = preview.plugins.map((p) => p.name).join(", ");
      toast(`Added ${names}: off until you turn it on in Settings → Plugins.`);
      onClose();
    } catch (e) {
      setProblem(failed(e));
      setBusy(false);
    }
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (preview && preview.folder === path) void add();
    else void look(path);
  };
  const usable = preview?.plugins.some((p) => p.usable) ?? false;
  const shown = preview !== null && preview.folder === path;

  return (
    <dialog
      ref={ref}
      className="confirm-dialog add-plugin-dialog"
      onCancel={(e) => {
        e.stopPropagation(); // React passes Esc on to the Settings dialog this one is in: only this one closes
        onClose();
      }}
      aria-labelledby="add-plugin-title"
    >
      <form onSubmit={submit}>
        <h3 id="add-plugin-title">Add a plugin</h3>
        <p className="small">
          Choose the plugin's project folder (the folder with its pyproject.toml). LBD first shows what it adds and declares, read from its manifest; nothing of it
          runs, and it stays off until you turn it on.
        </p>
        <div className="add-plugin-folder">
          <button type="button" onClick={() => void browse()} disabled={busy}>
            Browse…
          </button>
          <input
            value={path}
            onChange={(e) => {
              setPath(e.target.value);
              setProblem(null);
            }}
            placeholder="or paste the folder's path"
            aria-label="Plugin folder"
          />
          <button type="button" onClick={() => void look(path)} disabled={busy || !path.trim()}>
            Read it
          </button>
        </div>
        {problem && <Problem>{problem}</Problem>}
        {shown && (
          <div className="add-plugin-list" aria-label="What adding it adds">
            {preview.plugins.map((p) => {
              const plugin = previewPlugin(p, preview.folder);
              return (
                <div key={p.id} className="plugin-card" role="group" aria-label={p.name}>
                  <div>
                    <strong>{p.name}</strong> <span className="muted small">{p.id} {p.version}</span>
                    {p.metadata.summary && <div className="muted small">{p.metadata.summary}</div>}
                  </div>
                  {p.error && <Problem>{p.error}</Problem>}
                  <PluginFacts plugin={plugin} />
                </div>
              );
            })}
            <p className="muted small">A plugin is a program: it runs with your rights on this computer. Add it only if you trust where it comes from.</p>
          </div>
        )}
        <div className="dialog-buttons">
          <button type="button" onClick={onClose} autoFocus>
            Cancel
          </button>
          <button type="submit" className="primary" disabled={busy || !shown || !usable} title={shown && !usable ? "None of its plugins can be used: see why above" : undefined}>
            Add
          </button>
        </div>
      </form>
    </dialog>
  );
}
