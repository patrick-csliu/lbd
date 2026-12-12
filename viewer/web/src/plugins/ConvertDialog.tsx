// Convert to .lbd… (plan 30e, 3b): a plugin's converter turns foreign files into new .lbd files;
// the plugin reads, LBD writes (plugin_files.py). Asked by `askConvert` from a file's right-click
// menu, the selected file's actions box (a file action naming a converter) and the Library's note
// of convertible files; shown once for the whole page (main.tsx), as the parameters form.
//
// The dialog says, per file, which converters take it (a choice when several do, never picked by
// name), why one can't be converted, and whether it was **converted before** (then a box to convert
// it again, unticked: never again silently; the earlier files stay, their labels aren't carried
// over). The converter's parameters are a form (SchemaForm). Convert runs it as a job (status bar →
// Jobs: progress, Stop) and says how it ended; a file that failed offers Show in Output.

import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";

import { api, baseName } from "../api";
import type { Convertible, ConverterChoice, ConvertPlanFile, JsonObject } from "../api";
import type { SchemaNode } from "../jsonTools";
import { ConfirmDialog } from "../menu";
import type { ConfirmRequest } from "../menu";
import { showInOutput } from "../OutputPanel";
import { SchemaForm } from "../SchemaForm";
import { useToast } from "../toast";
import { cut, MESSAGE_MAX, showInLibrary } from "./plugins";

type Toast = (text: string, kind?: "info" | "warning" | "error", action?: { label: string; onClick: () => void }) => void;

interface ConvertQuestion {
  files: ConvertPlanFile[];
  /** the converter asked for (a file action names one), else the first that takes the files */
  converter: string | null;
  toast: Toast;
}

let question: ConvertQuestion | null = null;
const listeners = new Set<() => void>();

function show(q: ConvertQuestion | null) {
  question = q;
  listeners.forEach((f) => f());
}

/** Ask what to convert, then convert (`converter`: "<plugin id>:<name>", or null for any). */
export async function askConvert(toast: Toast, paths: string[], converter: string | null = null): Promise<void> {
  if (paths.length === 0) return;
  try {
    const plan = await api.convertPlan(paths);
    show({ files: plan.files, converter, toast });
  } catch (e) {
    toast(`Convert to .lbd: ${(e as Error).message}`, "error");
  }
}

/** The dialog, when a conversion is asked (mounted once, main.tsx). */
export function ConvertDialogs() {
  const q = useSyncExternalStore(
    (f) => {
      listeners.add(f);
      return () => {
        listeners.delete(f);
      };
    },
    () => question,
    () => question,
  );
  return q ? <Asking question={q} /> : null;
}

/** The converters that take any of the files, each once, in the order found. */
function choicesOf(files: ConvertPlanFile[]): ConverterChoice[] {
  const seen = new Map<string, ConverterChoice>();
  for (const f of files) for (const c of f.converters) if (!seen.has(c.ref)) seen.set(c.ref, c);
  return [...seen.values()];
}

interface Chosen {
  /** each file's converter ("<plugin id>:<name>") */
  by: Record<string, string>;
  /** each converter's parameters */
  parameters: Record<string, JsonObject>;
  again: string[];
}

/** The converter of each file: the one asked for if it takes the file, else the file's first. */
function firstOf(files: ConvertPlanFile[], wanted: string | null): Record<string, string> {
  return Object.fromEntries(files.filter((f) => f.converters.length).map((f) => [f.path, (f.converters.find((c) => c.ref === wanted) ?? f.converters[0]).ref]));
}

function Asking({ question }: { question: ConvertQuestion }) {
  const { files, toast } = question;
  const choices = choicesOf(files);
  const chosen = useRef<Chosen>({ by: firstOf(files, question.converter), parameters: {}, again: [] });
  const request: ConfirmRequest = useMemo(
    () => ({
      title: files.length === 1 ? `Convert ${files[0].name} to .lbd` : `Convert ${files.length} files to .lbd`,
      text:
        files.length === 1
          ? "A plugin reads the file; LBD writes the new .lbd file next to it. The file itself is not changed, and no file is overwritten."
          : "A plugin reads each file; LBD writes the new .lbd files next to them. The files themselves are not changed, and no file is overwritten.",
      action: "Convert",
      body: <Form files={files} choices={choices} start={chosen.current} onChange={(c) => (chosen.current = c)} />,
      onConfirm: async () => {
        const c = chosen.current;
        const take = files.filter((f) => c.by[f.path] && !f.problem && (!f.before || c.again.includes(f.path)));
        if (take.length === 0) throw new Error("No file to convert: no converter takes them, or each was converted before and not ticked to convert again.");
        // one job per converter, one after the other; what each wrote is said once, together
        const written: string[] = [];
        const others: string[] = [];
        for (const ref of [...new Set(take.map((f) => c.by[f.path]))]) {
          const r = await api.convert(take.filter((f) => c.by[f.path] === ref).map((f) => f.path), ref, c.parameters[ref] ?? {}, c.again);
          const plugin = ref.split(":")[0];
          written.push(...r.files.flatMap((f) => f.written));
          for (const state of ["skipped", "failed", "stopped"]) {
            const n = r.files.filter((f) => f.state === state).length;
            if (n) others.push(`${n} ${state}`);
          }
          for (const f of r.files) {
            for (const n of f.notes) toast(cut(n, MESSAGE_MAX), "info");
            if (f.state === "failed" && f.error)
              toast(cut(f.error, MESSAGE_MAX), "error", f.call ? { label: "Show in Output", onClick: () => showInOutput(plugin, f.call!) } : undefined);
          }
        }
        toast(
          cut([`${written.length} file${written.length === 1 ? "" : "s"} written${written.length ? `: ${written.map(baseName).join(", ")}` : ""}`, ...others].join(", "), MESSAGE_MAX),
          others.length ? "warning" : "info",
          written.length ? { label: "Show in Library", onClick: () => showInLibrary(written) } : undefined,
        );
      },
    }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [question],
  );
  return <ConfirmDialog request={request} onClose={() => show(null)} />;
}

const titled = (c: ConverterChoice) => `${c.title} (${c.plugin_name})`;

function Form({ files, choices, start, onChange }: { files: ConvertPlanFile[]; choices: ConverterChoice[]; start: Chosen; onChange: (c: Chosen) => void }) {
  const [chosen, setChosen] = useState(start);
  const tell = (c: Partial<Chosen>) => {
    const next = { ...chosen, ...c };
    setChosen(next);
    onChange(next);
  };
  const used = choices.filter((c) => Object.values(chosen.by).includes(c.ref));
  return (
    <div className="convert-form">
      {used.length === 1 && files.every((f) => f.converters.length <= 1) && (
        <p className="small">
          With {used[0].title} ({used[0].plugin_name} {used[0].version}).
        </p>
      )}
      <ul className="convert-files">
        {files.map((f) => (
          <li key={f.path}>
            <span title={f.path}>{f.name}</span>
            {f.problem ? (
              <span className="muted"> — can't be converted: {f.problem}</span>
            ) : !f.converters.length ? (
              <span className="muted"> — no converter takes it</span>
            ) : f.converters.length > 1 ? (
              // several take it: a choice, for this file
              <select aria-label={files.length === 1 ? "Converter" : `Converter for ${f.name}`} value={chosen.by[f.path]} onChange={(e) => tell({ by: { ...chosen.by, [f.path]: e.target.value } })}>
                {f.converters.map((c) => (
                  <option key={c.ref} value={c.ref}>
                    {titled(c)}
                  </option>
                ))}
              </select>
            ) : (
              used.length > 1 && <span className="muted small"> with {titled(f.converters[0])}</span>
            )}
            {!f.problem && f.before && (
              <div className="convert-before warn">
                {f.before}{" "}
                <label>
                  <input
                    type="checkbox"
                    checked={chosen.again.includes(f.path)}
                    onChange={(e) => tell({ again: e.target.checked ? [...chosen.again, f.path] : chosen.again.filter((p) => p !== f.path) })}
                  />{" "}
                  Convert it again
                </label>
              </div>
            )}
          </li>
        ))}
      </ul>
      {used
        .filter((c) => Object.keys(c.parameters).length > 0)
        .map((c) => (
          <div key={c.ref}>
            {used.length > 1 && <strong className="small">{titled(c)}</strong>}
            <SchemaForm
              schema={{ type: "object", properties: c.parameters } as SchemaNode}
              value={chosen.parameters[c.ref] ?? {}}
              onChange={(v) => tell({ parameters: { ...chosen.parameters, [c.ref]: v } })}
              label={c.title}
            />
          </div>
        ))}
    </div>
  );
}

/** The Library's status line (plan 30e; plan 35 §13): files in its folders that a plugin's
 *  converter takes (their ending, and their first bytes when headers are read), named with the
 *  plugins that take them; **Show…** lists them (ConvertibleList). Nothing without plugins. The
 *  Library itself lists .lbd files only. */
export function ConvertibleNote({ convertible, onExplore }: { convertible: Convertible | undefined; onExplore: (path: string) => void }) {
  const [showing, setShowing] = useState(false);
  if (!convertible || convertible.count === 0) return null;
  const n = convertible.count;
  const names = (convertible.plugins ?? []).map((p) => p.name).join(", ");
  return (
    <span className="library-convertible" title="Files in the Library's folders that a plugin can convert to .lbd files (the Library lists .lbd files only)">
      {n === 1 ? "1 file" : `${n.toLocaleString()} files`} can be converted to .lbd{names ? ` (${names})` : ""}.{" "}
      <button className="link" onClick={() => setShowing(true)}>
        Show…
      </button>
      {showing && <ConvertibleList convertible={convertible} onExplore={onExplore} onClose={() => setShowing(false)} />}
    </span>
  );
}

function folderOf(path: string): string {
  const k = Math.max(path.lastIndexOf("/"), path.lastIndexOf("\\"));
  return k > 0 ? path.slice(0, k) : path;
}

function nameOf(path: string): string {
  return path.slice(Math.max(path.lastIndexOf("/"), path.lastIndexOf("\\")) + 1);
}

/** The files a converter takes, as a short list of their own (plan 35 §13): each with its folder
 *  and the plugin that takes it, **Convert to .lbd…** for one or all; a double-click opens one
 *  read-only in Explore when a reader of a plugin that is on takes it. It follows the status: a
 *  file converted leaves the list. */
function ConvertibleList({ convertible, onExplore, onClose }: { convertible: Convertible; onExplore: (path: string) => void; onClose: () => void }) {
  const toast = useToast();
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  const files = convertible.files;
  const more = convertible.count - files.length;
  return (
    <dialog ref={ref} className="confirm-dialog convertible-list" onCancel={onClose} aria-labelledby="convertible-title">
      <h3 id="convertible-title">Files that can be converted to .lbd</h3>
      <p className="small">
        In the Library's folders: a plugin that is on can convert them to new .lbd files, next to each. The Library lists .lbd files only.
        {files.some((f) => f.reader) ? " Double-click one to open it read-only in Explore." : ""}
      </p>
      <ul className="convertible-files" aria-label="Files that can be converted">
        {files.map((f) => (
          <li
            key={f.path}
            title={`${f.path}\n${f.reader ? "Double-click: open it read-only in Explore" : "No reader of a plugin that is on opens it: convert it to see it"}`}
            onDoubleClick={() => {
              if (!f.reader) return;
              onClose();
              onExplore(f.path);
            }}
          >
            <span className="convertible-name">{nameOf(f.path)}</span>
            <span className="convertible-folder muted small">{folderOf(f.path)}</span>
            <span className="convertible-plugin muted small">{(f.plugins ?? []).join(", ")}</span>
            <button className="small" onClick={() => void askConvert(toast, [f.path])}>
              Convert to .lbd…
            </button>
          </li>
        ))}
      </ul>
      {more > 0 && <p className="muted small">… and {more.toLocaleString()} more (the first {files.length.toLocaleString()} are listed)</p>}
      <div className="dialog-buttons">
        <button type="button" onClick={onClose} autoFocus>
          Close
        </button>
        {files.length > 1 && (
          <button type="button" className="primary" onClick={() => void askConvert(toast, files.map((f) => f.path))}>
            Convert all {files.length.toLocaleString()} to .lbd…
          </button>
        )}
      </div>
    </dialog>
  );
}
