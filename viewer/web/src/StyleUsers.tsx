// Files saved with a preset (plan 20a §11.11, F2): files carry the style they were saved with, so a
// changed preset doesn't change them by itself. After a preset changes, the Styles page offers to
// update the Library's files saved with it; this window lists them (all ticked; untick e.g. a
// published paper's) and updates only their saved style. A file being measured or that can't be
// written is left as it is, and said why.

import { useEffect, useState } from "react";

import { api } from "./api";
import { FloatingWindow } from "./FloatingWindow";
import { zonedText } from "./libraryColumns";

export interface StyleUser {
  path: string;
  folder: string;
  name: string;
  mtime: number;
  writing: string | null;
  /** the name it was saved with: this preset's, or one of its old names (Rename, plan 23) */
  style_name: string;
}

export function StyleUsersWindow({ name, onClose, onDone }: { name: string; onClose: () => void; onDone: (n: number) => void }) {
  const [files, setFiles] = useState<StyleUser[] | null>(null);
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const [result, setResult] = useState<{ updated: string[]; skipped: { path: string; reason: string }[] } | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    api
      .styleFiles(name)
      .then((r) => {
        setFiles(r.files);
        setChosen(new Set(r.files.filter((f) => !f.writing).map((f) => f.path)));
      })
      .catch((e) => setProblem((e as Error).message));
  }, [name]);

  const update = async () => {
    setBusy(true);
    try {
      const r = await api.updateStyleFiles(name, [...chosen]);
      setResult(r);
      onDone(r.updated.length);
    } catch (e) {
      setProblem((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <FloatingWindow id="style-users" title={`Files saved with '${name}'`} onClose={onClose} width={620} height={480}>
      <div className="style-users">
        {problem && <div className="error-text small">{problem}</div>}
        {files === null ? (
          <p className="muted small">Looking in the Library…</p>
        ) : files.length === 0 ? (
          <p className="small">No file in your Library was saved with '{name}'. (Files outside the Library's folders show a ⚠ when opened.)</p>
        ) : (
          <>
            <p className="small">
              These files carry '{name}' as it was when they were saved (some maybe under an old name of it). Update the ticked ones to
              '{name}' on this computer: only their saved style changes (not their data, plot settings or own style changes), and
              they are then saved with the name '{name}'.
            </p>
            <table className="style-users-table">
              <thead>
                <tr>
                  <th>
                    <input
                      type="checkbox"
                      aria-label="All"
                      checked={chosen.size === files.filter((f) => !f.writing).length}
                      onChange={(e) => setChosen(new Set(e.target.checked ? files.filter((f) => !f.writing).map((f) => f.path) : []))}
                    />
                  </th>
                  <th>File</th>
                  <th>Folder</th>
                  <th>Modified</th>
                </tr>
              </thead>
              <tbody>
                {files.map((f) => (
                  <tr key={f.path}>
                    <td>
                      <input
                        type="checkbox"
                        aria-label={f.name}
                        disabled={!!f.writing}
                        title={f.writing ? "Being measured: update it when it is finished" : undefined}
                        checked={chosen.has(f.path)}
                        onChange={(e) =>
                          setChosen((c) => {
                            const n = new Set(c);
                            if (e.target.checked) n.add(f.path);
                            else n.delete(f.path);
                            return n;
                          })
                        }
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
            {result ? (
              <div className="small" role="status">
                <p>
                  Updated {result.updated.length} file{result.updated.length === 1 ? "" : "s"}.
                </p>
                {result.skipped.length > 0 && (
                  <ul className="error-text">
                    {result.skipped.map((s) => (
                      <li key={s.path}>
                        {s.path.split(/[\\/]/).pop()}: {s.reason}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            ) : (
              <div className="dialog-buttons">
                <button onClick={onClose}>Not now</button>
                <button className="primary" disabled={busy || chosen.size === 0} onClick={() => void update()}>
                  Update {chosen.size} file{chosen.size === 1 ? "" : "s"}
                </button>
              </div>
            )}
          </>
        )}
      </div>
    </FloatingWindow>
  );
}
