// A JSON box (plan 20a §7.4, §11.12): CodeMirror with JSON colours, checked only when you apply
// (Apply or Ctrl+Enter): first that it is JSON (no comments, trailing commas or keys given twice),
// then the settings themselves (the server's check), each problem marked at its line. Nothing is
// applied while there is a problem. Format (Shift+Alt+F, and on Apply) writes it readably.
// Suggestions while typing come from our own lists (the style's settings, matplotlib's names).

import { autocompletion } from "@codemirror/autocomplete";
import type { CompletionContext, CompletionResult } from "@codemirror/autocomplete";
import { json } from "@codemirror/lang-json";
import { HighlightStyle, syntaxHighlighting } from "@codemirror/language";
import { lintGutter, setDiagnostics } from "@codemirror/lint";
import type { Diagnostic } from "@codemirror/lint";
import { EditorState, Prec } from "@codemirror/state";
import { EditorView, keymap, tooltips } from "@codemirror/view";
import { tags } from "@lezer/highlight";
import { basicSetup } from "codemirror";
import { parse } from "jsonc-parser";
import { useEffect, useRef, useState } from "react";

import { ApiError } from "./api";
import { checkFormat, formatJson, lineCol, placeProblems, whereAt } from "./jsonTools";
import type { Mark, Suggestion } from "./jsonTools";

interface Props {
  /** The JSON shown when the editor opens (and after an outside change of it). */
  value: unknown;
  /** The server's check of the settings; throws an ApiError whose `problems` name the paths. */
  check?: (value: unknown) => Promise<unknown>;
  /** Called with the checked value. */
  onApply: (value: unknown) => void;
  /** The part of a problem's path the text doesn't hold (e.g. "annotations" when it is that list). */
  pathPrefix?: string;
  /** Suggestions where the cursor is (`items`: the text read as far as it goes). */
  suggest?: (where: { path: (string | number)[]; key: boolean }, items: unknown) => Suggestion[];
  /** Whether the text differs from what was last applied (to ask before closing). */
  onDirtyChange?: (dirty: boolean) => void;
  /** Shown under the buttons, e.g. what the box holds. */
  hint?: string;
}

// No height here: CodeMirror gives these classes to the suggestions' container on the page's body
// too, which would then be as tall as the window (plan 26 item 3). The editor's height is in
// styles.css (.json-editor-text .cm-editor).
const theme = EditorView.theme({
  "&": { backgroundColor: "var(--panel)", color: "var(--text)", fontSize: "13px" },
  ".cm-content": { fontFamily: "var(--mono, ui-monospace, monospace)", caretColor: "var(--text)" },
  ".cm-gutters": { backgroundColor: "var(--panel-2)", color: "var(--muted)", borderRight: "1px solid var(--border)" },
  ".cm-activeLine, .cm-activeLineGutter": { backgroundColor: "color-mix(in srgb, var(--accent, #2a6fdb) 8%, transparent)" },
  "&.cm-focused .cm-selectionBackground, .cm-selectionBackground": { backgroundColor: "color-mix(in srgb, var(--accent, #2a6fdb) 25%, transparent)" },
  ".cm-tooltip": { backgroundColor: "var(--panel)", color: "var(--text)", border: "1px solid var(--border)" },
  ".cm-scroller": { overflow: "auto" },
});

// colours from the page's tokens, so they follow the light / dark theme (styles.css --json-*)
const colours = syntaxHighlighting(
  HighlightStyle.define([
    { tag: tags.propertyName, color: "var(--json-key)" },
    { tag: tags.string, color: "var(--json-string)" },
    { tag: tags.number, color: "var(--json-number)" },
    { tag: [tags.bool, tags.null], color: "var(--json-literal)" },
    { tag: tags.invalid, color: "var(--danger)" },
  ]),
);

/** How many characters fit on a line of the editor (for Format), 80 before it is shown. */
function columns(v: EditorView | null): number {
  if (!v) return 80;
  const gutters = v.dom.querySelector<HTMLElement>(".cm-gutters")?.offsetWidth ?? 0;
  const room = v.scrollDOM.clientWidth - gutters - 16;       // the content's padding and the caret
  const ch = v.defaultCharacterWidth;
  return room > 0 && ch > 0 ? Math.max(30, Math.floor(room / ch)) : 80;
}

export function JsonEditor({ value, check, onApply, pathPrefix = "", suggest, onDirtyChange, hint }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const view = useRef<EditorView | null>(null);
  const applied = useRef(formatJson(value ?? {}));
  const [status, setStatus] = useState<{ text: string; bad: boolean } | null>(null);
  const [busy, setBusy] = useState(false);
  const props = useRef({ value, check, onApply, pathPrefix, suggest, onDirtyChange });
  props.current = { value, check, onApply, pathPrefix, suggest, onDirtyChange };

  const text = () => view.current?.state.doc.toString() ?? "";

  const mark = (marks: Mark[]) => {
    const v = view.current;
    if (!v) return;
    const len = v.state.doc.length;
    const diags: Diagnostic[] = marks.map((m) => ({
      from: Math.min(m.from, len),
      to: Math.min(Math.max(m.to, m.from), len),
      severity: "error",
      message: m.message,
    }));
    v.dispatch(setDiagnostics(v.state, diags));
    if (marks.length) {
      const t = text();
      const first = marks[0];
      const { line } = lineCol(t, Math.min(first.from, t.length));
      setStatus({ text: `Line ${line}: ${first.message}${marks.length > 1 ? ` (and ${marks.length - 1} more)` : ""}. Nothing was applied.`, bad: true });
      v.dispatch({ selection: { anchor: Math.min(first.from, len) }, scrollIntoView: true });
    }
  };

  const replace = (t: string) => {
    const v = view.current;
    if (v && t !== text()) v.dispatch({ changes: { from: 0, to: v.state.doc.length, insert: t } });
  };

  const format = (): boolean => {
    const r = checkFormat(text());
    if (r.marks.length) {
      mark(r.marks);
      return false;
    }
    replace(formatJson(r.value, columns(view.current)));
    mark([]);
    return true;
  };

  const apply = async () => {
    const r = checkFormat(text());
    if (r.marks.length) {
      mark(r.marks);
      return;
    }
    const formatted = formatJson(r.value, columns(view.current));
    replace(formatted);
    mark([]);
    const c = props.current.check;
    if (c) {
      setBusy(true);
      try {
        await c(r.value);
      } catch (e) {
        const problems = e instanceof ApiError ? e.problems : undefined;
        if (problems?.length) mark(placeProblems(formatted, problems, props.current.pathPrefix));
        else setStatus({ text: `${e instanceof Error ? e.message : String(e)}. Nothing was applied.`, bad: true });
        return;
      } finally {
        setBusy(false);
      }
    }
    applied.current = formatted;
    props.current.onDirtyChange?.(false);
    props.current.onApply(r.value);
    setStatus({ text: "Applied.", bad: false });
  };
  const applyRef = useRef(apply);
  applyRef.current = apply;
  const formatRef = useRef(format);
  formatRef.current = format;

  useEffect(() => {
    const complete = (ctx: CompletionContext): CompletionResult | null => {
      const s = props.current.suggest;
      if (!s) return null;
      const word = ctx.matchBefore(/"?[\w.:\-]*/);
      if (!word || (word.from === word.to && !ctx.explicit)) return null;
      const t = ctx.state.doc.toString();
      const where = whereAt(t, ctx.pos);
      const options = s(where, parse(t));
      if (!options.length) return null;
      const quoted = t[word.from] === '"';
      const from = quoted ? word.from + 1 : word.from;
      const closing = t[ctx.pos] === '"';
      return {
        from,
        options: options.map((o) => ({
          label: o.label,
          detail: o.detail,
          apply: quoted ? o.label + (closing ? "" : '"') : `"${o.label}"`,
        })),
        validFor: /^[\w.:\-]*$/,
      };
    };
    const v = new EditorView({
      parent: host.current!,
      state: EditorState.create({
        doc: applied.current,
        extensions: [
          basicSetup,
          json(),
          colours,
          // no soft wrapping (plan 26 item 2): a long line scrolls sideways, never breaks in two
          tooltips({ parent: document.body }),      // suggestions not cut off by the window's edge
          lintGutter(),
          theme,
          autocompletion({ override: [complete], activateOnTyping: true }),
          Prec.highest(
            keymap.of([
              { key: "Mod-Enter", run: () => (void applyRef.current(), true) },
              { key: "Shift-Alt-f", run: () => (formatRef.current(), true) },
            ]),
          ),
          EditorView.updateListener.of((u) => {
            if (u.docChanged) {
              props.current.onDirtyChange?.(u.state.doc.toString() !== applied.current);
              setStatus(null);
            }
          }),
          EditorView.contentAttributes.of({ "aria-label": "JSON", "data-autofocus": "true" }),
        ],
      }),
    });
    view.current = v;
    // laid out now: the first text written for the editor's own width
    const fitted = formatJson(props.current.value ?? {}, columns(v));
    if (fitted !== applied.current) {
      applied.current = fitted;
      replace(fitted);
    }
    return () => v.destroy();
  }, []);

  // a change from outside (the form, undo, another tab): shown, unless you are editing
  useEffect(() => {
    const t = formatJson(value ?? {}, columns(view.current));
    if (t === applied.current) return;
    const editing = text() !== applied.current;
    applied.current = t;
    if (!editing) replace(t);
    else setStatus({ text: "The settings changed elsewhere; Apply would replace them with this text.", bad: false });
  }, [value]);   // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="json-editor">
      <div className="json-editor-text" ref={host} />
      <div className="json-editor-bar">
        <button onClick={() => format()} title="Format the JSON (Shift+Alt+F)">Format</button>
        <button className="primary" disabled={busy} onClick={() => void apply()} title="Check and apply (Ctrl+Enter)">
          Apply
        </button>
        {status ? (
          <span className={status.bad ? "json-editor-status bad" : "json-editor-status"} role={status.bad ? "alert" : "status"}>
            {status.text}
          </span>
        ) : (
          hint && <span className="json-editor-status muted">{hint}</span>
        )}
      </div>
    </div>
  );
}
