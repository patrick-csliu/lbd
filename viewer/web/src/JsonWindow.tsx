// A JSON box in a floating window (plan 20a §7.4): closing it with text that wasn't applied asks
// first. The suggestions' lists (style schema, matplotlib's names) are fetched once per page.

import { useEffect, useState } from "react";

import { api } from "./api";
import type { EditorWords } from "./api";
import { FloatingWindow } from "./FloatingWindow";
import { JsonEditor } from "./JsonEditor";
import { annotationSuggestions, styleSuggestions } from "./jsonTools";
import type { SchemaNode, Suggestion } from "./jsonTools";

let words: Promise<{ words: EditorWords; schema: SchemaNode }> | null = null;

/** The editor's suggestion lists, fetched once. */
export function useEditorWords(): { words: EditorWords; schema: SchemaNode } | null {
  const [w, setW] = useState<{ words: EditorWords; schema: SchemaNode } | null>(null);
  useEffect(() => {
    if (!words) {
      words = Promise.all([api.editorWords(), api.styleDefaults()]).then(([ws, d]) => ({ words: ws, schema: d.schema as SchemaNode }));
      words.catch(() => {
        words = null;                // try again next time; the editor works without suggestions
      });
    }
    let live = true;
    words.then((x) => live && setW(x)).catch(() => undefined);
    return () => {
      live = false;
    };
  }, []);
  return w;
}

interface Props {
  id: string;
  title: string;
  value: unknown;
  check?: (v: unknown) => Promise<unknown>;
  onApply: (v: unknown) => void;
  onClose: () => void;
  /** What the box holds: "style" (a style's settings) or "annotations" (a list of calls and marks). */
  holds: "style" | "annotations";
  hint?: string;
}

export function JsonWindow({ id, title, value, check, onApply, onClose, holds, hint }: Props) {
  const [dirty, setDirty] = useState(false);
  const [asking, setAsking] = useState(false);
  const lists = useEditorWords();
  const suggest = (where: { path: (string | number)[]; key: boolean }, items: unknown): Suggestion[] => {
    if (!lists) return [];
    return holds === "style" ? styleSuggestions(lists.schema, lists.words.rcparams, where) : annotationSuggestions(lists.words, where, items);
  };
  // with text not applied it asks first; asked already (a second Esc): closes
  const close = () => (dirty && !asking ? setAsking(true) : onClose());
  return (
    // about 90 characters of JSON wide (plan 26 item 2), at most 90 % of the window; resizable
    <FloatingWindow id={id} title={title} onClose={close} width={800} height={560}>
      {asking && (
        <div className="notice-bar" role="alert">
          <span>This text isn't applied. Close without applying it?</span>
          <button onClick={onClose}>Close</button>
          {/* the focus here when it asks: Enter keeps editing, a second Esc closes */}
          <button
            autoFocus
            onClick={(e) => {
              const text = e.currentTarget.closest(".floating")?.querySelector<HTMLElement>(".cm-content");
              setAsking(false);
              text?.focus();                      // back to the text
            }}
          >
            Keep editing
          </button>
        </div>
      )}
      <JsonEditor
        value={value}
        check={check}
        onApply={(v) => {
          setAsking(false);
          onApply(v);
        }}
        pathPrefix={holds === "annotations" ? "annotations" : ""}
        suggest={suggest}
        onDirtyChange={setDirty}
        hint={hint}
      />
    </FloatingWindow>
  );
}
