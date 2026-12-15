// A JSON box in a floating window (plan 20a §7.4): closing it with text that wasn't applied asks
// first. The suggestions' lists (style schema, matplotlib's names, the style catalogue) are
// fetched once per page.

import { lazy, Suspense, useEffect, useState } from "react";

import { api } from "./api";
import type { EditorWords, StyleCatalogue } from "./api";
import { FloatingWindow } from "./FloatingWindow";
import { callSuggestions, styleSuggestions } from "./jsonTools";
import type { SchemaNode, Suggestion } from "./jsonTools";

// The editor (CodeMirror, a third of the page's script) is loaded the first time a JSON window
// opens, not with the page: most uses of LBD never open one, and the page starts sooner without it.
const JsonEditor = lazy(() => import("./JsonEditor").then((m) => ({ default: m.JsonEditor })));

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

let catalogue: Promise<StyleCatalogue> | null = null;

/** The style forms' catalogue (every rcParam, the calls' arguments, LBD's schema), fetched once;
 * `problem` says why it can't be had (the forms say so instead of showing nothing). */
export function useStyleCatalogue(): { catalogue: StyleCatalogue | null; problem: string | null } {
  const [state, setState] = useState<{ catalogue: StyleCatalogue | null; problem: string | null }>({ catalogue: null, problem: null });
  useEffect(() => {
    if (!catalogue) {
      catalogue = api.styleCatalogue();
      catalogue.catch(() => {
        catalogue = null;            // asked again when a form opens next
      });
    }
    let live = true;
    catalogue
      .then((c) => live && setState({ catalogue: c, problem: null }))
      .catch((e) => live && setState({ catalogue: null, problem: `Can't load the list of style settings: ${(e as Error).message}` }));
    return () => {
      live = false;
    };
  }, []);
  return state;
}

interface Props {
  id: string;
  title: string;
  value: unknown;
  check?: (v: unknown) => Promise<unknown>;
  onApply: (v: unknown) => void;
  onClose: () => void;
  /** What the box holds: "style" (a style's settings), "calls" (a view's list of matplotlib
   * calls) or "view" (a whole view, its calls suggested as in "calls"). */
  holds: "style" | "calls" | "view";
  hint?: string;
}

export function JsonWindow({ id, title, value, check, onApply, onClose, holds, hint }: Props) {
  const [dirty, setDirty] = useState(false);
  const [asking, setAsking] = useState(false);
  const lists = useEditorWords();
  const { catalogue: cat } = useStyleCatalogue();
  const suggest = (where: { path: (string | number)[]; key: boolean }, items: unknown): Suggestion[] => {
    if (holds === "style") {
      const schema = (cat?.lbd_schema as SchemaNode | undefined) ?? lists?.schema;
      return schema ? styleSuggestions(schema, cat, where) : [];
    }
    if (holds === "view") {
      // inside the view's calls: as in a list of calls
      if (where.path[0] !== "calls" || !lists) return [];
      const calls = items && typeof items === "object" && !Array.isArray(items) ? (items as { calls?: unknown }).calls : undefined;
      return callSuggestions(lists.words, { ...where, path: where.path.slice(1) }, calls);
    }
    return lists ? callSuggestions(lists.words, where, items) : [];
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
      <Suspense fallback={<div className="muted pad">Loading the editor…</div>}>
        <JsonEditor
          value={value}
          check={check}
          onApply={(v) => {
            setAsking(false);
            onApply(v);
          }}
          pathPrefix={holds === "calls" ? "calls" : ""}
          suggest={suggest}
          onDirtyChange={setDirty}
          hint={hint}
        />
      </Suspense>
    </FloatingWindow>
  );
}
