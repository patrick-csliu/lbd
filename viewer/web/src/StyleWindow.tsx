// "All style settings…" on the Figure page (20a §7.3, plan 28a §6): the whole style form in a
// floating window, showing for every setting where its value comes from (matplotlib's default,
// built-in, the preset or the style saved in the file, this file's own changes) and editing this
// figure's unsaved changes.

import { useEffect, useState } from "react";

import { api } from "./api";
import type { JsonObject } from "./api";
import { FloatingWindow } from "./FloatingWindow";
import { useEditorWords, useStyleCatalogue } from "./JsonWindow";
import { StyleForm } from "./StyleForm";
import type { Layer } from "./styleLayers";

interface Props {
  /** The preset picked on the page, or null: the file's own (its saved style or its preset). */
  preset: string | null;
  defaultStyle: string;
  fileStyleName: string | null;
  /** The style saved whole in the file (`style_base`), if any. */
  fileStyleBase: JsonObject | null;
  fileStyle: JsonObject | null;
  changes: JsonObject;
  /** The file's own style as saved in it: what the rows' marks compare with. */
  saved: JsonObject;
  onChange: (changes: JsonObject) => void;
  onClose: () => void;
  /** The plot type in view: what it sets itself shows "set by LBD" with no input. */
  kind?: string | null;
}

/** The layers below a file's own style (20a §11.11): LBD's built-in defaults, and the preset picked
 * on the page, else the style saved whole in the file, else the file's preset (or the default).
 * matplotlib's own defaults go below them in the form (StyleForm adds them). */
export function useBaseLayers(preset: string | null, defaultStyle: string, fileStyleName: string | null, fileStyleBase: JsonObject | null): { layers: Layer[]; problem: string | null; ready: boolean } {
  const [builtin, setBuiltin] = useState<JsonObject | null>(null);
  const [presetValue, setPresetValue] = useState<{ name: string; value: JsonObject } | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const fromFile = !preset && !!fileStyleBase;
  const presetName = preset ?? fileStyleName ?? defaultStyle;
  useEffect(() => {
    api.styleDefaults().then((d) => setBuiltin(d.defaults)).catch((e) => setProblem(String(e.message ?? e)));
  }, []);
  useEffect(() => {
    if (fromFile) return;
    let live = true;
    api
      .style(presetName)
      .then((s) => live && setPresetValue({ name: presetName, value: s.resolved }))
      .catch(() =>
        // a preset named by the file that doesn't exist here (or one an older LBD made): the default is drawn
        api
          .style(defaultStyle)
          .then((s) => live && setPresetValue({ name: defaultStyle, value: s.resolved }))
          .catch((e) => live && setProblem(`Can't read the style '${defaultStyle}': ${(e as Error).message}`)),
      );
    return () => {
      live = false;
    };
  }, [presetName, defaultStyle, fromFile]);

  const layers: Layer[] = [];
  if (builtin) layers.push({ name: "built-in", value: builtin });
  if (fromFile) layers.push({ name: "saved in file", value: fileStyleBase! });
  else if (presetValue) layers.push({ name: `preset ${presetValue.name}`, value: presetValue.value });
  return { layers, problem, ready: !!builtin && (fromFile || !!presetValue) };
}

export function StyleWindow({ preset, defaultStyle, fileStyleName, fileStyleBase, fileStyle, changes, saved, onChange, onClose, kind = null }: Props) {
  const lists = useEditorWords();
  const { catalogue, problem: noCatalogue } = useStyleCatalogue();
  const { layers: base, problem, ready } = useBaseLayers(preset, defaultStyle, fileStyleName, fileStyleBase);
  const layers: Layer[] = [...base];
  if (fileStyle) layers.push({ name: "this file", value: fileStyle });

  return (
    <FloatingWindow id="file-style-form" title="All style settings" onClose={onClose} width={640} height={620}>
      {problem && <div className="error-text small">{problem}</div>}
      {noCatalogue && <div className="error-text small" role="alert">{noCatalogue}</div>}
      {catalogue && ready ? (
        <StyleForm catalogue={catalogue} layers={layers} changes={changes} onChange={onChange} lists={lists?.words ?? null} changedLabel="this file" kind={kind} saved={saved} />
      ) : (
        !noCatalogue && (
          <p className="muted small" style={{ padding: 12 }}>
            Loading the settings…
          </p>
        )
      )}
    </FloatingWindow>
  );
}
