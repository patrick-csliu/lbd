// The first start's questions (plan 18, 18.8): only what would cause harm or surprise if left at its
// default. Everything else stays in Settings.
// 1. The data folders, and in the same place where each is kept (FolderAdd.tsx): only on this computer, synced with other
//    computers, or online only. Asked, never guessed; LBD opens no file by itself in a folder kept online only.
// 2. If a folder is synced: how LBD edits data files (in place or copy and swap), both explained.
// 3. Which previews the Library draws: of every file (which reads every file), of the selected file
//    and rows near it, or only when asked.
// 4. Whether LBD checks online for new versions.
// Every question starts with its first answer (that can be chosen) chosen. Nothing is saved, and nothing starts (no folder
// is read), until Start: the answers are kept here until then, the folders too.
// It can't be closed: closed half-way (the page closed), it is shown again next time. Settings from
// before it, with folders in them (an upgrade), get only question 4.

import { useEffect, useRef, useState } from "react";
import { RemoveButton } from "./ui/buttons";
import { api, AppState, baseName, DataFileEdits, PreviewMode } from "./api";
import { EDIT_TEXTS } from "./askFirst";
import { FOLDER_KINDS, FolderAdd, FolderKindQuestion } from "./FolderAdd";
import type { FolderKind } from "./api";
import { PREVIEW_CHOICES } from "./LibraryPage";

/** The questions still to ask with these settings, or null when there are none. */
export function firstStartNeeded(state: AppState): "all" | "updates" | null {
  if (!state.first_start_done) return "all";
  return state.check_updates === null ? "updates" : null;
}

export function FirstStart({ state, onSettings }: { state: AppState; onSettings: (s: AppState) => void }) {
  const needed = firstStartNeeded(state);
  const ref = useRef<HTMLDialogElement>(null);
  const [step, setStep] = useState<"folders" | "edits" | "previews" | "updates">(needed === "all" ? "folders" : "updates");
  const [roots, setRoots] = useState<string[]>(state.roots); // e.g. a folder given to lbd-view
  const [kinds, setKinds] = useState<Record<string, FolderKind>>(state.folder_kinds);
  // the folder in the list whose place is being said, its question open in its row: at first one not
  // answered yet (given to lbd-view), as Next waits for it (plan 44)
  const [asking, setAsking] = useState<string | null>(() => state.roots.find((r) => !state.folder_kinds[r]) ?? null);
  // what the system says of the folders asked about, as for a folder added here (FolderAdd)
  const [found, setFound] = useState<Record<string, { network?: boolean; sync?: string | null; problem?: string }>>({});
  const [edits, setEdits] = useState<DataFileEdits>("in_place");
  const [previews, setPreviews] = useState<PreviewMode>("all");
  const [updates, setUpdates] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    const d = ref.current;
    if (d && !d.open) d.showModal();
  }, []);
  useEffect(() => {
    if (!needed || !asking) return;
    let gone = false;
    api.checkFolder(asking).then(
      ({ network, sync }) => {
        if (gone) return;
        setFound((all) => ({ ...all, [asking]: { network, sync } }));
        if (sync) setKinds((all) => (all[asking] ? all : { ...all, [asking]: "synced" })); // an answer given stays
      },
      (e) => !gone && setFound((all) => ({ ...all, [asking]: { problem: (e as Error).message } })),
    );
    return () => {
      gone = true;
    };
  }, [asking, needed]);
  if (!needed) return null;

  const anySynced = roots.some((r) => kinds[r] === "synced");
  const online = roots.some((r) => kinds[r] === "online");
  const unsaid = roots.find((r) => !kinds[r]);
  /** After folder `r` is answered or removed: the next one without an answer, or null. */
  const nextUnsaid = (r: string) => roots.find((x) => x !== r && !kinds[x]) ?? null;
  const finish = async () => {
    setSaving(true);
    setError(null);
    try {
      if (needed === "all") {
        // the Library settings first, so the folders are read as asked from the start
        await api.setLibrary({ read_headers: true, previews, notice_seen: true, ...(anySynced ? { data_file_edits: edits } : {}) });
        const saved = (await api.state()).roots; // as saved now: Start may be clicked again after a problem
        for (const r of saved) if (!roots.includes(r)) await api.removeRoot(r);
        for (const r of roots) {
          try {
            await api.addRoot(r, kinds[r]); // a folder added already is kept once
          } catch (e) {
            setStep("folders");
            throw new Error(`${(e as Error).message}. Remove it from the list, or correct its path and add it again.`);
          }
        }
      }
      onSettings(await api.setFirstStart({ check_updates: updates, ...(needed === "all" ? { first_start_done: true } : {}) }));
    } catch (e) {
      setError((e as Error).message);
      setSaving(false);
    }
  };
  const next = () =>
    setStep(step === "folders" ? (anySynced ? "edits" : "previews") : step === "edits" ? "previews" : "updates");
  const back = () =>
    setStep(step === "updates" ? "previews" : step === "previews" && anySynced ? "edits" : "folders");
  const ready = step !== "folders" || (roots.length > 0 && !unsaid);
  const waits = ready ? undefined : unsaid ? `Say first where “${baseName(unsaid) || unsaid}” is kept` : "Add a folder first";

  return (
    <dialog
      ref={ref}
      className="first-start"
      aria-label="Welcome to LBD Viewer"
      onCancel={(e) => e.preventDefault()} // it can't be closed: the answers are needed
    >
      <h2>{needed === "all" ? "Welcome to LBD Viewer" : "One question"}</h2>
      {step === "folders" && (
        <section aria-label="Your data folders">
          <p>Which folders hold your data? LBD lists the data files in them, in the Library. More can be added later.</p>
          <ul className="first-start-folders">
            {roots.map((r) => (
              <li key={r}>
                <div className="first-start-folder">
                  <span title={r}>{r}</span>
                  <button className="link small" aria-expanded={asking === r} title="Where it is kept: click to change it" onClick={() => setAsking((a) => (a === r ? null : r))}>
                    {kinds[r] ? FOLDER_KINDS[kinds[r]].short : "where is it kept?"}
                  </button>
                  <RemoveButton
                    what={r}
                    title="Remove this folder from the list"
                    onClick={() => {
                      setRoots((rs) => rs.filter((x) => x !== r));
                      if (asking === r) setAsking(nextUnsaid(r));
                    }}
                  />
                </div>
                {asking === r && (
                  // in its folder's row, under its path (a heading with the path again looked like a second folder)
                  <div className="folder-add" role="group" aria-label={`Where ${r} is kept`}>
                    <FolderKindQuestion kind={kinds[r] ?? null} onKind={(k) => setKinds((all) => ({ ...all, [r]: k }))} network={found[r]?.network} sync={found[r]?.sync} />
                    {found[r]?.problem && <p className="error-text small">{found[r].problem}</p>}
                    <div className="folder-add-buttons">
                      <button onClick={() => setAsking(nextUnsaid(r))} disabled={!kinds[r]} title={kinds[r] ? undefined : "Say first where the folder is kept"}>
                        Done
                      </button>
                    </div>
                  </div>
                )}
              </li>
            ))}
          </ul>
          {!asking && (
            <FolderAdd
              first
              taken={roots}
              onAdd={(path, kind) => {
                setRoots((rs) => [...rs, path]);
                setKinds((all) => ({ ...all, [path]: kind }));
                setError(null);
              }}
            />
          )}
          {roots.length > 0 && unsaid && <p className="small">{waits}.</p>}
        </section>
      )}
      {step === "edits" && (
        <section aria-label="How LBD edits data files">
          <p>A synced folder: how should LBD change a finished data file (its labels, a saved view, its id)?</p>
          {(Object.keys(EDIT_TEXTS) as DataFileEdits[]).map((key) => (
            <label key={key} className="check first-start-choice">
              <input type="radio" name="edits" checked={edits === key} onChange={() => setEdits(key)} />
              <span>
                <strong>{EDIT_TEXTS[key].name}</strong>: {EDIT_TEXTS[key].text}
              </span>
            </label>
          ))}
          <p className="muted small">Settings → Library → Edit data files can change it later.</p>
        </section>
      )}
      {step === "previews" && (
        <section aria-label="Draw previews of">
          <p>
            Which files should the Library draw a preview of? A preview of every file shows at once, but every file in your folders is read
            for it, in the background.
          </p>
          {PREVIEW_CHOICES.map(([mode, name]) => (
            <label key={mode} className="check">
              <input type="radio" name="previews" checked={previews === mode} onChange={() => setPreviews(mode)} />
              {name}
            </label>
          ))}
          <p className="muted small">
            {online ? "Files in a folder kept online only are drawn only when you select them. " : ""}Settings → Library → Draw previews of can change it later.
          </p>
        </section>
      )}
      {step === "updates" && (
        <section aria-label="New versions">
          <p>
            Should LBD check online for new versions? Once a day when it starts, it asks GitHub for the latest release, sending only the
            program's name and version. It never downloads or installs anything by itself.
          </p>
          <label className="check">
            <input type="radio" name="updates" checked={updates === true} onChange={() => setUpdates(true)} />
            Yes, check for new versions
          </label>
          <label className="check">
            <input type="radio" name="updates" checked={updates === false} onChange={() => setUpdates(false)} />
            No, never go online
          </label>
          <p className="muted small">Settings → About can change it later.</p>
        </section>
      )}
      {error && (
        <p className="dialog-error" role="alert">
          {error}
        </p>
      )}
      <div className="row-controls first-start-buttons">
        {needed === "all" && step !== "folders" && <button onClick={back}>Back</button>}
        {step === "updates" ? (
          <button className="primary" disabled={!ready || saving} onClick={finish}>
            {needed === "all" ? "Start" : "OK"}
          </button>
        ) : (
          <button className="primary" disabled={!ready} title={waits} onClick={next}>
            Next
          </button>
        )}
      </div>
    </dialog>
  );
}
