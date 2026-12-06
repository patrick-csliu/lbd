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

import { api } from "../api";
import type { Convertible, ConverterChoice, ConvertPlanFile, JsonObject } from "../api";
import type { SchemaNode } from "../jsonTools";
import { ConfirmDialog } from "../menu";
import type { ConfirmRequest } from "../menu";
import { showInOutput } from "../OutputPanel";
import { SchemaForm } from "../SchemaForm";
import { useToast } from "../toast";
import { cut, MESSAGE_MAX } from "./plugins";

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
  converter: string;
  parameters: JsonObject;
  again: string[];
}

function Asking({ question }: { question: ConvertQuestion }) {
  const { files, toast } = question;
  const choices = choicesOf(files);
  const first = choices.find((c) => c.ref === question.converter) ?? choices[0];
  const chosen = useRef<Chosen>({ converter: first?.ref ?? "", parameters: {}, again: [] });
  const request: ConfirmRequest = useMemo(
    () => ({
      title: files.length === 1 ? `Convert ${files[0].name} to .lbd` : `Convert ${files.length} files to .lbd`,
      text:
        files.length === 1
          ? "A plugin reads the file; LBD writes the new .lbd file next to it. The file itself is not changed, and no file is overwritten."
          : "A plugin reads each file; LBD writes the new .lbd files next to them. The files themselves are not changed, and no file is overwritten.",
      action: "Convert",
      body: <Form files={files} choices={choices} first={first ?? null} onChange={(c) => (chosen.current = c)} />,
      onConfirm: async () => {
        const c = chosen.current;
        const take = files.filter((f) => f.converters.some((x) => x.ref === c.converter) && (!f.before || c.again.includes(f.path)));
        if (!c.converter || take.length === 0) throw new Error("No file to convert: none is taken by this converter, or each was converted before and not ticked to convert again.");
        const r = await api.convert(take.map((f) => f.path), c.converter, c.parameters, c.again);
        const plugin = c.converter.split(":")[0];
        toast(r.text, r.files.some((f) => f.state === "failed") ? "warning" : "info");
        for (const f of r.files) {
          for (const n of f.notes) toast(cut(n, MESSAGE_MAX), "info");
          if (f.state === "failed" && f.error)
            toast(cut(f.error, MESSAGE_MAX), "error", f.call ? { label: "Show in Output", onClick: () => showInOutput(plugin, f.call!) } : undefined);
        }
      },
    }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [question],
  );
  return <ConfirmDialog request={request} onClose={() => show(null)} />;
}

function Form({ files, choices, first, onChange }: { files: ConvertPlanFile[]; choices: ConverterChoice[]; first: ConverterChoice | null; onChange: (c: Chosen) => void }) {
  const [converter, setConverter] = useState(first?.ref ?? "");
  const [parameters, setParameters] = useState<JsonObject>({});
  const [again, setAgain] = useState<string[]>([]);
  const current = choices.find((c) => c.ref === converter) ?? null;
  const tell = (c: Partial<Chosen>) => onChange({ converter, parameters, again, ...c });
  return (
    <div className="convert-form">
      {choices.length > 1 && (
        <label className="convert-choice">
          Converter{" "}
          <select
            value={converter}
            onChange={(e) => {
              setConverter(e.target.value);
              setParameters({});
              tell({ converter: e.target.value, parameters: {} });
            }}
          >
            {choices.map((c) => (
              <option key={c.ref} value={c.ref}>
                {c.title} ({c.plugin_name})
              </option>
            ))}
          </select>
        </label>
      )}
      {choices.length === 1 && current && (
        <p className="small">
          With {current.title} ({current.plugin_name} {current.version}).
        </p>
      )}
      <ul className="convert-files">
        {files.map((f) => {
          const takes = f.converters.some((c) => c.ref === converter);
          return (
            <li key={f.path}>
              <span title={f.path}>{f.name}</span>
              {f.problem ? (
                <span className="muted"> — can't be converted: {f.problem}</span>
              ) : !takes ? (
                <span className="muted"> — not taken by this converter</span>
              ) : f.before ? (
                <div className="convert-before warn">
                  {f.before}{" "}
                  <label>
                    <input
                      type="checkbox"
                      checked={again.includes(f.path)}
                      onChange={(e) => {
                        const next = e.target.checked ? [...again, f.path] : again.filter((p) => p !== f.path);
                        setAgain(next);
                        tell({ again: next });
                      }}
                    />{" "}
                    Convert it again
                  </label>
                </div>
              ) : null}
            </li>
          );
        })}
      </ul>
      {current && Object.keys(current.parameters).length > 0 && (
        <SchemaForm
          schema={{ type: "object", properties: current.parameters } as SchemaNode}
          value={parameters}
          onChange={(v) => {
            setParameters(v);
            tell({ parameters: v });
          }}
          label={current.title}
        />
      )}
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
