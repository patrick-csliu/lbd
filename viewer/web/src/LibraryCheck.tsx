/** The Library's "Check folders now" (plan 16, 16.21): looks through the open folders at once,
 * for a file that should be there but isn't listed yet. Nothing silent: it says "Checking…", then
 * how many files are new (or that nothing is new), and names every folder it couldn't read.
 * Also how the folders are watched (WatchingNote), so a slow file can be explained. */
import { Dispatch, SetStateAction, useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, AwayFolder, baseName, FolderWatch, formatBytes, LeftBehind, LibraryCheck } from "./api";
import { clockTime, localTime } from "./libraryColumns";
import { Warning } from "./ui/messages";
import { CloseButton } from "./ui/buttons";
import { networkTrashText } from "./fileActions";
import { ConfirmRequest, systemNames } from "./menu";
import { useToast } from "./toast";

type Outcome = { state: "checking" } | { state: "done"; found: LibraryCheck } | { state: "failed"; message: string };

function plural(n: number, word: string): string {
  return `${n} ${word}${n === 1 ? "" : "s"}`;
}

/** "3 new files, 1 changed" or "Nothing new". */
export function checkSummary(found: LibraryCheck): string {
  const parts: string[] = [];
  if (found.new.length) parts.push(`${plural(found.new.length, "new file")}`);
  if (found.changed.length) parts.push(`${found.changed.length} changed`);
  if (found.moved.length) parts.push(`${found.moved.length} moved or renamed`);
  if (found.gone.length) parts.push(`${found.gone.length} gone`);
  return parts.length ? parts.join(", ") : "Nothing new";
}

function seconds(s: number | null): string {
  return s === null ? "" : s >= 60 && s % 60 === 0 ? `${s / 60} min` : `${s} s`;
}

/** How the open folders are watched (plan 16, 16.20), for the status line: by the system's
 * notifications (a new file in about a second) or timed checks; point at it for each folder. */
export function WatchingNote({ watching }: { watching: FolderWatch[] | undefined }) {
  if (!watching || watching.length === 0) return null;
  const notified = watching.filter((w) => w.how === "notifications");
  const timed = watching.filter((w) => w.how === "timed");
  const everies = [...new Set(timed.map((w) => seconds(w.every)))];
  const timedText = `checked every ${everies.join(" or ")}`;
  const text = !timed.length
    ? "New files: noticed at once"
    : !notified.length
      ? `New files: ${watching.length === 1 ? "the folder is" : "the folders are"} ${timedText}`
      : `New files: noticed at once in ${notified.length}, ${timedText} in ${timed.length} of the folders`;
  const tip =
    watching
      .map((w) => (w.how === "notifications" ? `${w.path}: the system tells LBD at once` : `${w.path}: checked every ${seconds(w.every)} (${w.reason})`))
      .join("\n") + "\nEvery folder is also checked in full every few minutes, and by Check folders now.";
  return (
    <span className="library-watching muted" title={tip}>
      {text}
    </span>
  );
}

/**
 * Files left after a program stopped (plan 24 decision 14), for the status line: temporary files
 * of a save, a finish or the label file, over an hour old. Only shown: they are moved to the
 * Recycle Bin when the user says so, after a question that lists them, never by themselves.
 */
export function LeftBehindNote({
  left,
  watching,
  platform,
  setConfirm,
  onMoved,
}: {
  left: LeftBehind | undefined;
  watching: FolderWatch[] | undefined;
  platform: string;
  setConfirm: Dispatch<SetStateAction<ConfirmRequest | null>>;
  onMoved: () => void;
}) {
  const toast = useToast();
  if (!left || left.count === 0) return null;
  const { trash } = systemNames(platform);
  const files = `${plural(left.count, "file")}, ${formatBytes(left.bytes)}`;
  const network = left.folders.some((f) => watching?.some((w) => w.path === f.folder && w.network));
  const many = left.count > 1;
  const ask = () =>
    setConfirm({
      title: `Move ${many ? `these ${left.count} files` : "this file"} to the ${trash}?`,
      text:
        `Temporary ${many ? "files" : "file"} of a save or a finish that stopped (${files}); the data is in the .lbd and ` +
        `.lbd.writing files beside ${many ? "them" : "it"}. ` +
        (network ? networkTrashText(trash, many) : `You can restore ${many ? "them" : "it"} from the ${trash}.`),
      body: (
        <ul className="library-left-behind-list">
          {left.files.map((f) => (
            <li key={f.path}>
              {f.path} <span className="muted">{formatBytes(f.size)}</span>
            </li>
          ))}
        </ul>
      ),
      action: `Move to ${trash}`,
      danger: true,
      onConfirm: async () => {
        try {
          const r = await api.libraryTrashLeftBehind(left.files.map((f) => f.path));
          if (r.trashed.length) toast(`Moved ${plural(r.trashed.length, "file")} to the ${trash}`);
          for (const s of r.skipped) toast(s.reason, "error");
        } finally {
          onMoved();
        }
      },
    });
  return (
    <span className="library-left-behind warn" title={left.files.map((f) => `${f.path} (${formatBytes(f.size)})`).join("\n")}>
      Left after a program stopped: {files}.{" "}
      <button className="link" onClick={ask}>
        Move {many ? "them" : "it"} to the {trash}?
      </button>
    </span>
  );
}

/** The button (for the Library's top bar) and what it found (for under the status line).
 * `onChecked`: the index may have changed: show the list again now. */
export function useFolderCheck(onChecked: () => void) {
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const check = useCallback(() => {
    // (also the notice's "Check again", AwayNotice)
    setOutcome({ state: "checking" });
    api
      .libraryCheck()
      .then((found) => {
        setOutcome({ state: "done", found });
        onChecked();
      })
      .catch((e) => setOutcome({ state: "failed", message: `The folders couldn't be checked: ${(e as Error).message}` }));
  }, [onChecked]);

  const button = (
    <button
      className="library-check-button"
      onClick={check}
      disabled={outcome?.state === "checking"}
      title="Look through the open folders now for new, changed and removed data files (they are noticed by themselves too: see Help)"
    >
      Check folders now
    </button>
  );

  let result = null;
  if (outcome) {
    const errors = outcome.state === "done" ? outcome.found.errors : [];
    result = (
      <div className={"library-check" + (outcome.state === "failed" || errors.length ? " warn" : "")} role="status" aria-label="Check folders now">
        <span>
          {outcome.state === "checking" && "Checking the folders…"}
          {outcome.state === "done" && checkSummary(outcome.found)}
          {outcome.state === "failed" && outcome.message}
        </span>
        {errors.length > 0 && (
          <span className="library-check-errors">
            {" · "}Couldn't read:
            <ul>
              {errors.map((e) => (
                <li key={e.path}>
                  <code>{e.path}</code>: {e.error}
                </li>
              ))}
            </ul>
          </span>
        )}
        {outcome.state !== "checking" && (
          <CloseButton what="what the check found" onClick={() => setOutcome(null)} />
        )}
      </div>
    );
  }
  return { button, result, check };
}

/** "since 14:02" today, else "since 2026-12-01 14:02". */
export function sinceText(seconds: number): string {
  const today = new Date().toDateString() === new Date(seconds * 1000).toDateString();
  return `since ${today ? clockTime(seconds) : localTime(seconds)}`;
}

/** Asked by the notice's "Remove from the Library…": the folder list asks first, as from its menu. */
export const REMOVE_ROOT_EVENT = "lbd-library-remove-root";

/** ☰ → File asks the Library for one of its tools (plan 30d, 2b): "add-folder" shows its Add folder
 * form, "check" runs Check folders now. The page goes to the Library first; the Library is made
 * again each time it is shown, so the ask waits here until the Library takes it. */
export type LibraryAsk = "add-folder" | "check";
let libraryAsked: LibraryAsk | null = null;
const LIBRARY_ASK_EVENT = "lbd-library-ask";

export function askLibrary(what: LibraryAsk) {
  libraryAsked = what;
  window.dispatchEvent(new CustomEvent(LIBRARY_ASK_EVENT));
}

/** The Library does `act` when asked for `what` (now, or when it is next shown). */
export function useLibraryAsk(what: LibraryAsk, act: () => void) {
  const latest = useRef(act);
  latest.current = act;
  useEffect(() => {
    const take = () => {
      if (libraryAsked !== what) return;
      libraryAsked = null;
      latest.current();
    };
    take();
    window.addEventListener(LIBRARY_ASK_EVENT, take);
    return () => window.removeEventListener(LIBRARY_ASK_EVENT, take);
  }, [what]);
}

/**
 * The folders of the Library that can't be reached or listed now (plan 29 item 4, rows 2-4 and
 * 14), above the list: LBD can't tell a deleted folder from an offline one (a network drive, a
 * USB drive, a paused sync), so its files stay listed, marked "not reachable", nothing is read
 * again or lost meanwhile. **Check again** looks now; for an open folder, **Choose its new
 * place…** (it was renamed or moved: its files and labels follow, nothing is read again) and
 * **Remove from the Library…** (asks first, as from the folder's menu).
 */
export function AwayNotice({ away, onCheck, checking, onRootsChanged }: { away: AwayFolder[] | undefined; onCheck: () => void; checking: boolean; onRootsChanged: (roots: string[]) => void }) {
  const toast = useToast();
  if (!away?.length) return null;
  const choose = async (f: AwayFolder) => {
    try {
      const picked = await api.pickFolder();
      if (!picked.path) return;
      const r = await api.moveRoot(f.folder, picked.path);
      toast(`The Library follows ${baseName(f.folder)} to ${picked.path} (${plural(r.moved, "file")})`);
      onRootsChanged(r.roots);
    } catch (e) {
      toast((e as Error).message, e instanceof ApiError && e.status === 501 ? "info" : "error");
    }
  };
  return (
    <div className="library-away" aria-label="Folders that can't be reached">
      {away.map((f) => (
        <Warning key={f.folder} className="library-away-one">
          <span title={`${f.folder}: ${f.reason}`}>
            <strong>{baseName(f.folder)}</strong> {f.exists ? "can't be read" : "can't be found"} ({sinceText(f.since)})
            {f.open
              ? f.exists
                ? `: ${f.reason}. Its ${plural(f.files, "file")} stay listed as they were; check again once it can be read, or remove it from the Library.`
                : ": reconnect it, choose its new place, or remove it from the Library. Its files stay listed as they were until then."
              : `: ${f.reason}. Its ${plural(f.files, "file")} stay listed as they were until it can be read again.`}
          </span>{" "}
          <span className="library-away-actions">
            <button className="small" onClick={onCheck} disabled={checking}>
              Check again
            </button>
            {f.open && !f.exists && (
              <button className="small" onClick={() => void choose(f)} title="It was renamed or moved: point the Library to where it is now; its files and labels follow, nothing is read again">
                Choose its new place…
              </button>
            )}
            {f.open && (
              <button className="small danger" onClick={() => window.dispatchEvent(new CustomEvent(REMOVE_ROOT_EVENT, { detail: f.folder }))}>
                Remove from the Library…
              </button>
            )}
          </span>
        </Warning>
      ))}
    </div>
  );
}
