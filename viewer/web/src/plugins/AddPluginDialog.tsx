// Add a plugin (Settings → Plugins, ☰ → Plugins; plan 30d, 2b): from its file or a folder. Before
// anything is added or run, the dialog lists what each of its plugins adds and declares, read by
// the server from the manifest (the user's choices B1/B2); Add then adds it, off until turned on.
// Plan 30f: a file is a wheel (.whl) or a bundle (.lbdplugin, perhaps a pack of several plugins);
// a folder is a plugin's project (added for development) or an unpacked bundle. For all of them
// the dialog also lists the packages LBD installs for each plugin (with sizes, those to download
// marked), and the version an update replaces, all before anything is installed.

import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";

import { api, ApiError, shownPackage } from "../api";
import type { PluginPackage, PluginPreview } from "../api";
import { useFocusReturn } from "../overlay";
import { useToast } from "../toast";
import { Note, Problem } from "../ui/messages";
import { PluginFacts } from "./PluginCard";
import { previewPlugin, readPlugins } from "./plugins";

export function bytes(n: number | null): string {
  if (n === null) return "size not known";
  if (n >= 1 << 30) return `${(n / (1 << 30)).toFixed(1)} GB`;
  if (n >= 1 << 20) return `${(n / (1 << 20)).toFixed(1)} MB`;
  if (n >= 1 << 10) return `${(n / (1 << 10)).toFixed(1)} KB`;
  return `${n} bytes`;
}

/** The packages a plugin installs into its own folder, shown before it is added. */
function Packages({ packages, download, project }: { packages: PluginPackage[]; download: number; project: boolean }) {
  if (!packages.length) return null;
  return (
    <div className="small" role="group" aria-label="Packages it installs">
      {project ? "Packages LBD installs for it, in LBD's own data (nothing is written into the project's folder; LBD's own packages are never replaced):" : "Packages it installs into its own folder (LBD's own packages are never replaced):"}
      <ul>
        {packages.map((p) => (
          <li key={p.name}>
            {p.name} {p.version}{" "}
            <span className="muted">
              ({bytes(p.size)}, {p.source === "included" ? "in its file" : "downloaded when you add it"})
            </span>
          </li>
        ))}
      </ul>
      {download > 0 && <span className="muted">To download: {bytes(download)}.</span>}
    </div>
  );
}

export function AddPluginDialog({ onClose }: { onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useFocusReturn(ref);
  const toast = useToast();
  const [path, setPath] = useState("");
  const [preview, setPreview] = useState<PluginPreview | null>(null);
  const [shownFor, setShownFor] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState<"" | "reading" | "adding">("");
  const reading = useRef(0); // which reading is the latest: a stopped one's answer is not shown
  const token = useRef(""); // the server's name for this page's reading: Stop ends that one only
  useEffect(() => {
    ref.current?.showModal();
  }, []);

  const failed = (e: unknown) => (e instanceof Error ? e.message : String(e));
  const look = async (given: string) => {
    const p = given.trim().replace(/^"(.*)"$/, "$1");
    if (!p) return;
    setPath(p);
    setPreview(null);
    setProblem(null);
    setBusy("reading");
    const mine = ++reading.current;
    token.current = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
    try {
      const shown = await api.pluginPreview(p, token.current);
      if (mine !== reading.current) return;
      setPreview(shown);
      setShownFor(p);
    } catch (e) {
      if (mine === reading.current) setProblem(failed(e));
    } finally {
      if (mine === reading.current) setBusy("");
    }
  };
  const stop = async () => {
    reading.current += 1; // the answer still to come is not shown
    setBusy("");
    try {
      await api.pluginPreviewStop(token.current);
      setProblem("Stopped: nothing was added. Read it again when you are online, or choose another file.");
    } catch (e) {
      setProblem(failed(e));
    }
  };
  const browse = async (what: "file" | "folder") => {
    try {
      const r = what === "file" ? await api.pluginPickFile() : await api.pluginPickFolder();
      if (r.path) await look(r.path);
    } catch (e) {
      // 501: no dialog on this computer: the path box still works
      if (e instanceof ApiError && e.status === 501) setProblem(`${failed(e)}.`);
      else setProblem(failed(e));
    }
  };
  const add = async () => {
    if (!preview) return;
    setBusy("adding");
    try {
      // the packages as shown: a plugin whose packages changed since is refused, not added unseen
      // and the file's checksum as it was read: a file changed since, or a plugin not shown, is refused
      const packages = Object.fromEntries(preview.plugins.map((p) => [p.id, p.packages.map(shownPackage)]));
      const r = await api.addPlugin(preview.folder, { sha256: preview.sha256, packages });
      await readPlugins();
      const name = (id: string) => preview.plugins.find((p) => p.id === id)?.name ?? id;
      const added = r.added.map((id) => (r.updated?.[id] ? `${name(id)} (updated from ${r.updated[id]})` : name(id)));
      const refused = (r.refused ?? []).map((x) => ` ${name(x.id)} wasn't added: ${x.error}`);
      toast(`Added ${added.join(", ")}: off until you turn it on in Settings → Plugins.${refused.join("")}`, refused.length ? "warning" : "info");
      onClose();
    } catch (e) {
      setProblem(failed(e));
      setBusy("");
    }
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (preview && shownFor === path) void add();
    else void look(path);
  };
  const usable = preview?.plugins.some((p) => p.usable) ?? false;
  const shown = preview !== null && shownFor === path;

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
          Choose the plugin's file (.whl, or .lbdplugin, which may hold several plugins) or its folder (a plugin's project, with its pyproject.toml). LBD first shows
          what it adds, the packages it installs and what it declares, read from the file; nothing of it runs, and it stays off until you turn it on.
        </p>
        <div className="add-plugin-folder">
          <button type="button" onClick={() => void browse("file")} disabled={busy !== ""}>
            Choose file…
          </button>
          <button type="button" onClick={() => void browse("folder")} disabled={busy !== ""}>
            Choose folder…
          </button>
        </div>
        <div className="add-plugin-folder">
          <input
            value={path}
            onChange={(e) => {
              setPath(e.target.value);
              setProblem(null);
            }}
            placeholder="or paste the path of its file or folder"
            aria-label="Plugin file or folder"
          />
          <button type="button" onClick={() => void look(path)} disabled={busy !== "" || !path.trim()}>
            Read it
          </button>
        </div>
        {busy === "reading" && (
          <p className="muted small">
            Reading it and working out the packages it needs (a package it doesn't include is looked up online; the first time, LBD also gets the Python
            it installs packages for, which may take minutes)…{" "}
            <button type="button" onClick={() => void stop()}>
              Stop
            </button>
          </p>
        )}
        {busy === "adding" && <p className="muted small">Adding it and installing the packages it needs…</p>}
        {problem && <Problem>{problem}</Problem>}
        {shown && (
          <div className="add-plugin-list" aria-label="What adding it adds">
            {preview.plugins.length > 1 && (
              <p className="small">It holds {preview.plugins.length} plugins: each is added on its own, and you turn each on on its own.</p>
            )}
            {preview.plugins.map((p) => {
              const plugin = previewPlugin(p, preview.folder);
              return (
                <div key={p.id} className="plugin-card" role="group" aria-label={p.name}>
                  <div>
                    <strong>{p.name}</strong> <span className="muted small">{p.id} {p.version}</span>
                    {p.metadata.summary && <div className="muted small">{p.metadata.summary}</div>}
                  </div>
                  {p.error && <Problem>{p.error}</Problem>}
                  {p.update_from && !p.error && (
                    <Note>
                      Updates {p.name} {p.update_from} to {p.version}: its settings are kept, and it is off until you turn it on again.
                    </Note>
                  )}
                  {!p.error && <Packages packages={p.packages} download={p.download} project={preview.kind === "project"} />}
                  <PluginFacts plugin={plugin} declaresFirst />
                </div>
              );
            })}
          </div>
        )}
        {shown && (
          // beside Add, whatever the list above holds (F-3216)
          <p className="small add-plugin-trust">
            <strong>Add it only if you trust where it comes from.</strong>{" "}
            <span className="muted">
              A plugin is a program: it runs with your rights on this computer, and LBD can't fence it in. It stays off until you turn it on, runs in its own process, and is
              turned off when its files change.
            </span>
          </p>
        )}
        <div className="dialog-buttons">
          <button type="button" onClick={onClose} autoFocus>
            Cancel
          </button>
          <button
            type="submit"
            className="primary"
            disabled={busy !== "" || !shown || !usable}
            title={shown && !usable ? "None of its plugins can be added: see why above" : undefined}
          >
            Add
          </button>
        </div>
      </form>
    </dialog>
  );
}
