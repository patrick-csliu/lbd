// The form for a plugin's parameters (plan 30d, 2d): before a file action, an action on selected
// files or a command runs, the parameters LBD doesn't fill itself (the files) are asked here,
// drawn from the manifest's JSON Schema by SchemaForm, each showing its default. Run calls the
// plugin; Cancel (or Esc) doesn't. Asked by `askParameters` (plugins.ts), shown once for the
// whole page (main.tsx), so a right-click menu, a box or ☰ → Tools can ask the same way.

import { useMemo, useRef, useState } from "react";

import type { JsonObject } from "../api";
import type { SchemaNode } from "../jsonTools";
import { ConfirmDialog } from "../menu";
import type { ConfirmRequest } from "../menu";
import { SchemaForm } from "../SchemaForm";
import { useParametersQuestion } from "./plugins";
import type { ParametersQuestion } from "./plugins";

export function PluginParametersDialog() {
  const question = useParametersQuestion();
  return question ? <Asking question={question} /> : null;
}

function Asking({ question }: { question: ParametersQuestion }) {
  // only what the user set: a parameter left alone gets its default from LBD (plugin_state)
  const values = useRef<JsonObject>({});
  const request: ConfirmRequest = useMemo(
    () => ({
      title: `${question.plugin.name}: ${question.part.title}`,
      text: question.part.help ?? undefined,
      action: "Run",
      body: <Form question={question} onChange={(v) => (values.current = v)} />,
      onConfirm: () => {
        // a field that is needed and empty: said here, the form stays as filled in (F-3213)
        const empty = Object.entries(question.parameters).filter(([name, p]) => values.current[name] === undefined && p.default === undefined && p["x-lbd-default"] === undefined);
        if (empty.length) throw new Error(`Fill in ${empty.map(([name, p]) => `“${typeof p.title === "string" ? p.title : name}”`).join(" and ")} first.`);
        question.answer(values.current);
      },
    }),
    [question],
  );
  return <ConfirmDialog request={request} onClose={() => question.answer(null)} />;
}

function Form({ question, onChange }: { question: ParametersQuestion; onChange: (v: JsonObject) => void }) {
  const [value, setValue] = useState<JsonObject>({});
  return (
    <SchemaForm
      schema={{ type: "object", properties: question.parameters } as SchemaNode}
      value={value}
      onChange={(v) => {
        setValue(v);
        onChange(v);
      }}
      label={question.part.title}
    />
  );
}
