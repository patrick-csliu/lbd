// Files saved with a preset (plan 20a §11.11, F2; plan 30 §3c): files carry the style they were saved
// with, so a changed preset doesn't change them by itself. After a preset changes, the Styles page
// offers to update the Library's files saved with it; this window lists them, grouped by what
// updating changes: the same settings as this computer's preset, or other settings (a same-named
// preset of another computer, or this one before it changed; those unticked at first, with a
// warning), each group with the settings that change. Update runs as a job in the status bar's Jobs
// (progress, Stop); a file being measured or changed since this list was read is left as it is, and
// the job says why.
//
// The Figure page's "saved in the file and on this computer" window links here (askStyleFiles):
// the Styles page opens with that preset and this window.

import { useEffect, useMemo, useState } from "react";

import { api } from "./api";
import type { StyleUser, StyleUsersGroup } from "./api";
import { FloatingWindow } from "./FloatingWindow";
import { jobsChanged } from "./JobsButton";
import { resentText } from "./fileActions";
import { otherSettingsCount } from "./styleUsersCount";
import { zonedText } from "./libraryColumns";
import { Warning } from "./ui/messages";

export type { StyleUser };

// ---- "Files using it…" asked for from another page (the Figure page's StyleDiffers) ----

export const STYLE_FILES_EVENT = "lbd:style-files";
let asked: string | null = null;

/** Open the Styles page on preset `name` with its Files using it… window (App.tsx listens). */
export function askStyleFiles(name: string) {
  asked = name;
  window.dispatchEvent(new CustomEvent(STYLE_FILES_EVENT, { detail: name }));
}

/** The preset whose files were asked for and not yet shown (the Styles page takes it once). */
export function askedStyleFiles(): string | null {
  return asked;
}

export function clearAskedStyleFiles() {
  asked = null;
}

// ---- the window ----

function shown(v: unknown): string {
  return v === undefined || v === null ? "(not set)" : JSON.stringify(v);
}

function files(n: number) {
  return `${n} file${n === 1 ? "" : "s"}`;
}

export function StyleUsersWindow({
  name,
  onClose,
  onStarted,
}: {
  name: string;
  onClose: () => void;
  /** the update's job started (its id, and how many files it updates) */
  onStarted: (job: string, count: number) => void;
}) {
  const [list, setList] = useState<StyleUser[] | null>(null);
  const [groups, setGroups] = useState<StyleUsersGroup[]>([]);
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api.styleFiles(name), api.styleFilesDifferences(name)])
      .then(([f, d]) => {
        setList(f.files);
        setGroups(d.groups);
        // the same settings: ticked; other settings: unticked (plan 30 §3c item 3)
        setChosen(new Set(f.files.filter((x) => !x.writing && x.group === "same").map((x) => x.path)));
      })
      .catch((e) => setProblem((e as Error).message));
  }, [name]);

  const byPath = useMemo(() => new Map((list ?? []).map((f) => [f.path, f])), [list]);
  // a file listed by one read and not the other (saved meanwhile) is left out: the lists agree
  const parts = groups
    .map((g) => ({ ...g, files: g.paths.map((p) => byPath.get(p)).filter((f): f is StyleUser => !!f) }))
    .filter((g) => g.files.length > 0);
  // only files known to have other settings (the not-compared ones say so in their group)
  const others = otherSettingsCount(parts);

  const tick = (paths: string[], on: boolean) =>
    setChosen((c) => {
      const n = new Set(c);
      for (const p of paths) {
        if (on) n.add(p);
        else n.delete(p);
      }
      return n;
    });

  // in a synced folder each is sent again whole: said beside the button (plan 39)
  const [resent, setResent] = useState("");
  useEffect(() => {
    let live = true;
    const timer = window.setTimeout(() => void resentText([...chosen]).then((t) => live && setResent(t)), 200);
    return () => {
      live = false;
      window.clearTimeout(timer);
    };
  }, [chosen]);

  const update = async () => {
    setBusy(true);
    try {
      const paths = [...chosen];
      const versions: Record<string, string> = {};
      for (const p of paths) {
        const v = byPath.get(p)?.version;
        if (v) versions[p] = v;
      }
      const r = await api.updateStyleFiles(name, paths, versions);
      jobsChanged();
      onStarted(r.job, paths.length);
      onClose();
    } catch (e) {
      setProblem((e as Error).message);
      setBusy(false);
    }
  };

  return (
    <FloatingWindow id="style-users" title={`Files saved with '${name}'`} onClose={onClose} width={640} height={520}>
      <div className="style-users">
        {problem && <div className="error-text small">{problem}</div>}
        {list === null ? (
          <p className="muted small">Looking in the Library…</p>
        ) : list.length === 0 ? (
          <p className="small">No file in your Library was saved with '{name}'. (Files outside the Library's folders show a ⚠ when opened.)</p>
        ) : (
          <>
            <p className="small">
              These files carry '{name}' as it was when they were saved (some maybe under an old name of it). Update the ticked ones to
              '{name}' on this computer: only their saved style changes (not their data, plot settings or own style changes), and
              they are then saved with the name '{name}'. The update runs in Jobs, in the status bar.
            </p>
            {others > 0 && (
              <Warning inline>
                {others === 1 ? "1 file was" : `${others} files were`} saved with a '{name}' that has other settings than this
                computer's. Updating gives {others === 1 ? "it" : "them"} this computer's '{name}'.
              </Warning>
            )}
            {parts.map((g, k) => {
              const heading = g.group === "same" ? `The same settings as '${name}' on this computer` : "Other settings";
              const can = g.files.filter((f) => !f.writing).map((f) => f.path);
              return (
                <section key={k} className="style-users-group" aria-label={`${heading}: ${files(g.files.length)}`}>
                  <h3>
                    {heading} <span className="muted small">({files(g.files.length)})</span>
                  </h3>
                  {g.problem ? (
                    <p className="muted small">Not compared: {g.problem}.</p>
                  ) : g.differences && g.differences.length > 0 ? (
                    <ul className="style-users-diffs small" aria-label="What updating changes">
                      {g.differences.map((d) => (
                        <li key={d.setting} title={`${shown(d.file)} → ${shown(d.computer)}`}>
                          <code>{d.setting}</code> {shown(d.file)} → {shown(d.computer)}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="muted small">Updating changes no setting.</p>
                  )}
                  <table className="style-users-table">
                    <thead>
                      <tr>
                        <th>
                          <input
                            type="checkbox"
                            aria-label={`All: ${heading}`}
                            disabled={can.length === 0}
                            checked={can.length > 0 && can.every((p) => chosen.has(p))}
                            onChange={(e) => tick(can, e.target.checked)}
                          />
                        </th>
                        <th>File</th>
                        <th>Folder</th>
                        <th>Modified</th>
                      </tr>
                    </thead>
                    <tbody>
                      {g.files.map((f) => (
                        <tr key={f.path}>
                          <td>
                            <input
                              type="checkbox"
                              aria-label={f.name}
                              disabled={!!f.writing}
                              title={f.writing ? "Being measured: update it when it is finished" : undefined}
                              checked={chosen.has(f.path)}
                              onChange={(e) => tick([f.path], e.target.checked)}
                            />
                          </td>
                          <td>
                            {f.name}
                            {f.style_name !== name && <span className="muted small"> (saved as '{f.style_name}', its old name)</span>}
                          </td>
                          <td className="muted">{f.folder || "."}</td>
                          {/* as the Library writes dates: the zone of Show dates in, never the browser's format (F-1808) */}
                          <td className="muted">{zonedText(f.mtime * 1000)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </section>
              );
            })}
            {resent && <p className="small muted">{resent}</p>}
            <div className="dialog-buttons">
              <button onClick={onClose}>Cancel</button>
              <button className="primary" disabled={busy || chosen.size === 0} onClick={() => void update()}>
                Update {files(chosen.size)}
              </button>
            </div>
          </>
        )}
      </div>
    </FloatingWindow>
  );
}
