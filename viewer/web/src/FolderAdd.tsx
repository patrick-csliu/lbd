// Adding a folder (plan 39 step 7): choose it, and say in the same place where it is kept. One component for the first start, the Library's
// + Add folder and ☰ → Add a folder…; the question alone also changes the answer later (the Library's folder menu, Settings → Library).
//
// What each answer means and what LBD does with it is on the page, never only in a tooltip. Nothing is chosen for the user,
// except where the system itself names the program that syncs the folder (server: folders.py).

import { useEffect, useId, useRef, useState } from "react";
import type { FormEvent, ReactNode, RefObject } from "react";

import { api, ApiError, baseName } from "./api";
import type { FolderKind } from "./api";
import { docsUrl } from "./help";
import type { ConfirmRequest } from "./menu";
import { useFocusReturn } from "./overlay";

/** Each answer: its name, a short one for lists, what it is, and what LBD does. */
export const FOLDER_KINDS: Record<FolderKind, { name: string; short: string; is: string; does: string }> = {
  local: {
    name: "Only on this computer",
    short: "only here",
    is: "No other computer gets these files.",
    does: "LBD reads every file, so you can search in all of them.",
  },
  synced: {
    name: "Synced with other computers",
    short: "synced",
    is: "Synology Drive, OneDrive, Dropbox … copy the files to other computers; they are on this disk too.",
    does: "LBD reads every file. Before it changes many files, it says how much will be sent again.",
  },
  online: {
    name: "Online only",
    short: "online only",
    is: "The files are in the cloud; opening one downloads it.",
    does: "LBD doesn't open files by itself, so search finds only their names until you open one.",
  },
};
const ORDER: FolderKind[] = ["local", "synced", "online"];

/** "Where is this folder kept?", with the meaning of every answer. */
export function FolderKindQuestion({ kind, onKind, network, sync }: { kind: FolderKind | null; onKind: (k: FolderKind) => void; network?: boolean; /** the program the system says syncs it */ sync?: string | null }) {
  const name = useId();
  return (
    <fieldset className="folder-kind">
      <legend>Where is this folder kept?</legend>
      <p className="small muted">LBD reads your files to list and search them, and writes labels and saved views into them. How it should do that depends on where the folder is.</p>
      {network && <p className="small">It is on a network drive: LBD looks for new files there every 60 seconds.</p>}
      {ORDER.map((k) => (
        <label key={k} className="check folder-kind-choice">
          <input type="radio" name={name} checked={kind === k} onChange={() => onKind(k)} />
          <span>
            <strong>{FOLDER_KINDS[k].name}</strong>
            {k === "synced" && sync && <span className="badge accent">your system says {sync} syncs it</span>}
            <br />
            {FOLDER_KINDS[k].is} <span className="muted">{FOLDER_KINDS[k].does}</span>
          </span>
        </label>
      ))}
      {kind === "synced" ? (
        <p className="small">
          Use a sync tool that keeps both copies when two computers change a file (Synology Drive, OneDrive, Dropbox and Syncthing do); one that keeps only the newest can lose
          another computer's change. More in{" "}
          <a href={docsUrl("getting-started/several-computers.html")} target="_blank" rel="noopener">
            Help → Several computers
          </a>
          .
        </p>
      ) : (
        <p className="small muted">Not sure? Choose “{FOLDER_KINDS.synced.name}”. You can change it later in Settings → Library.</p>
      )}
    </fieldset>
  );
}

/** Choose a folder, say where it is kept, add it. `onAdd` refuses by throwing: its words are shown here. */
export function FolderAdd({ onAdd, taken, first, input, narrow }: { onAdd: (path: string, kind: FolderKind) => Promise<void> | void; /** folders added already */ taken: string[]; /** the first thing on a dialog: focused */ first?: boolean; /** the path box, to focus it from outside */ input?: RefObject<HTMLInputElement | null>; /** no room for the question here (a side bar): it opens over the page */ narrow?: boolean }) {
  const [typed, setTyped] = useState("");
  const [chosen, setChosen] = useState<{ path: string; network: boolean; sync: string | null } | null>(null);
  const [kind, setKind] = useState<FolderKind | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const choose = async (path: string) => {
    setError(null);
    try {
      const got = await api.checkFolder(path);
      if (taken.includes(got.path)) return setError(`${baseName(got.path)} is in the list already.`);
      setChosen(got);
      setKind(got.sync ? "synced" : null);
    } catch (e) {
      setError((e as Error).message);
    }
  };
  const browse = async () => {
    setError(null);
    try {
      const r = await api.pickFolder();
      if (r.path) await choose(r.path);
    } catch (e) {
      // no system dialog here (e.g. Linux without tkinter): the path box still works
      setError(e instanceof ApiError && e.status === 501 ? "There is no folder dialog here: type the folder's path." : (e as Error).message);
    }
  };
  const leave = () => {
    setChosen(null);
    setKind(null);
    setError(null);
  };
  const add = async () => {
    if (!chosen || !kind) return;
    setBusy(true);
    try {
      await onAdd(chosen.path, kind);
      leave();
      setTyped("");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const problem = error && (
    <p className="error-text small" role="alert">
      {error}
    </p>
  );
  const question = chosen && (
    <>
      <p className="folder-add-path" title={chosen.path}>
        {chosen.path}
      </p>
      <FolderKindQuestion kind={kind} onKind={setKind} network={chosen.network} sync={chosen.sync} />
      {problem}
      <div className="folder-add-buttons">
        <button onClick={leave} disabled={busy}>
          Another folder
        </button>
        <button className="primary" onClick={() => void add()} disabled={!kind || busy} title={kind ? undefined : "Say first where the folder is kept"}>
          Add this folder
        </button>
      </div>
    </>
  );
  return (
    <div className="folder-add" role="group" aria-label="Add a folder">
      {question && narrow && <OverThePage onClose={leave}>{question}</OverThePage>}
      {question && !narrow ? (
        question
      ) : (
        <form
          onSubmit={(e: FormEvent) => {
            e.preventDefault();
            if (typed.trim()) void choose(typed.trim().replace(/^"(.*)"$/, "$1"));
          }}
        >
          <button type="button" onClick={() => void browse()} autoFocus={first}>
            Choose a folder…
          </button>
          <div className="row">
            <input ref={input} aria-label="A folder's path" placeholder="or type a folder's path" value={typed} onChange={(e) => setTyped(e.target.value)} />
            <button type="submit" disabled={!typed.trim()}>
              Add…
            </button>
          </div>
        </form>
      )}
      {!question && problem}
    </div>
  );
}

function OverThePage({ onClose, children }: { onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useFocusReturn(ref);
  useEffect(() => {
    const d = ref.current;
    if (d && !d.open) d.showModal();
  }, []);
  return (
    <dialog ref={ref} className="confirm-dialog folder-add-dialog" aria-label="Add a folder" onCancel={(e) => (e.preventDefault(), onClose())}>
      <h3>Add a folder</h3>
      <div className="folder-add">{children}</div>
    </dialog>
  );
}

/** Asks again for a folder that is open already: its answer, changed at once when confirmed. */
export function changeKindRequest(path: string, now: FolderKind | null, change: (kind: FolderKind) => Promise<void>): ConfirmRequest {
  let chosen = now;
  return {
    title: `Where is “${baseName(path)}” kept?`,
    action: "Change",
    body: <AskAgain path={path} now={now} onKind={(k) => (chosen = k)} />,
    onConfirm: async () => {
      if (!chosen) throw new Error("Choose one of the three first.");
      if (chosen !== now) await change(chosen);
    },
  };
}

function AskAgain({ path, now, onKind }: { path: string; now: FolderKind | null; onKind: (k: FolderKind) => void }) {
  const [kind, setKind] = useState(now);
  const [system, setSystem] = useState<{ network: boolean; sync: string | null } | null>(null);
  const asked = useRef(false);
  if (!asked.current) {
    asked.current = true;
    api.checkFolder(path).then(setSystem, () => undefined); // (a folder that is away: without the system's help)
  }
  return (
    <>
      <p className="dialog-path small muted">{path}</p>
      <FolderKindQuestion kind={kind} onKind={(k) => (setKind(k), onKind(k))} network={system?.network} sync={system?.sync} />
    </>
  );
}
