// Settings → General → For another computer (plan 39 step 8): LBD's settings and presets saved to a file, and taken from one. What would
// change is listed first, and either part can be left out; the server keeps a preset of the same name beside the one here.

import { useRef, useState } from "react";
import type { ChangeEvent } from "react";

import { api } from "./api";
import type { AppState, SettingsFromFile } from "./api";
import type { ConfirmRequest } from "./menu";
import { Setting, SettingsGroup } from "./settingsUi";
import { useToast } from "./toast";

/** Settings that are chosen elsewhere than in the Settings dialog. */
const ELSEWHERE: Record<string, string> = { columns: "Library: columns", column_widths: "Library: widths of the columns", file_beside: "Library: the file beside the list", list_view: "Library: list or pictures", card_main: "Library: the main line of a picture", card_fields: "Library: what stands under a picture", sidebar_layout: "Files sidebar: layout", sidebar_main: "Files sidebar: main line", sidebar_fields: "Files sidebar: fields" };

/** A setting's name as the Settings dialog has it ("Theme"), else the part it belongs to ("Explore"). */
function nameOf(key: string, names: Record<string, string>): string {
  const [group, name] = key.includes(".") ? key.split(".") : ["", key];
  return names[key] ?? ELSEWHERE[name] ?? (group ? group[0].toUpperCase() + group.slice(1) : name).replace(/_/g, " ") + (group ? `: ${name.replace(/_/g, " ")}` : "");
}

const plain = (v: unknown) => (v === null ? "none" : typeof v === "boolean" ? (v ? "on" : "off") : typeof v === "object" ? null : String(v).replace(/_/g, " "));

export function SettingsFileGroup({ names, onSettings, onAsk }: { names: Record<string, string>; onSettings: (s: AppState) => void; onAsk: (r: ConfirmRequest) => void }) {
  const toast = useToast();
  const input = useRef<HTMLInputElement>(null);
  const save = async () => {
    try {
      const saved = await api.settingsToFile();
      if (saved !== null) toast(`Saved ${saved}`); // null: the Save dialog was cancelled
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };
  const take = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = ""; // the same file can be chosen again
    if (!file) return;
    try {
      const content = await file.text();
      const what = await api.settingsFromFile(content);
      const anything = what.settings.length > 0 || what.presets.length > 0 || what.default_preset !== null;
      if (!anything && !what.refused.length) return toast(`Everything in ${file.name} is here already.`);
      const chosen = { settings: what.settings.length > 0 || what.default_preset !== null, presets: what.presets.length > 0 };
      onAsk({
        title: `Take settings from “${file.name}”?`,
        action: "Take them",
        body: <WhatChanges what={what} names={names} chosen={chosen} />,
        onConfirm: async () => {
          if (!chosen.settings && !chosen.presets) throw new Error("Nothing is ticked: choose what to take, or Cancel.");
          const done = await api.settingsFromFile(content, chosen);
          onSettings(await api.state());
          toast(`Taken: ${done.settings.length + (done.default_preset ? 1 : 0)} settings, ${done.presets.length} presets.`);
        },
      });
    } catch (err) {
      toast((err as Error).message, "error");
    }
  };
  return (
    <SettingsGroup title="For another computer">
      <Setting
        id="general.settings_file"
        name="Settings and presets"
        help="Save them to a file and take them from it on another computer. What belongs to one computer stays there: folders, memory, screen size, plugins."
      >
        <div className="row">
          <button onClick={() => void save()}>Save to a file…</button>
          <button onClick={() => input.current?.click()}>Take from a file…</button>
          <input ref={input} type="file" accept=".json,application/json" aria-label="A file with LBD's settings" hidden onChange={(e) => void take(e)} />
        </div>
      </Setting>
    </SettingsGroup>
  );
}

function WhatChanges({ what, names, chosen }: { what: SettingsFromFile; names: Record<string, string>; chosen: { settings: boolean; presets: boolean } }) {
  const [on, setOn] = useState({ ...chosen });
  const tick = (part: "settings" | "presets", to: boolean) => {
    chosen[part] = to;
    setOn({ ...chosen });
  };
  const rows = [
    ...what.settings.map((x) => {
      const [now, then] = [plain(x.now), plain(x.new)];
      return [nameOf(x.key, names), now !== null && then !== null ? `${now} → ${then}` : "changes"];
    }),
    ...(what.default_preset !== null ? [["Preset for new figures", what.default_preset]] : []),
  ];
  return (
    <div className="settings-from-file">
      {rows.length > 0 && (
        <>
          <label className="check">
            <input type="checkbox" checked={on.settings} onChange={(e) => tick("settings", e.target.checked)} />
            <strong>{rows.length === 1 ? "1 setting changes here" : `${rows.length} settings change here`}</strong>
          </label>
          <ul className="small">
            {rows.map(([name, text]) => (
              <li key={name}>
                {name}: <span className="muted">{text}</span>
              </li>
            ))}
          </ul>
        </>
      )}
      {what.presets.length > 0 && (
        <>
          <label className="check">
            <input type="checkbox" checked={on.presets} onChange={(e) => tick("presets", e.target.checked)} />
            <strong>{what.presets.length === 1 ? "1 preset is added" : `${what.presets.length} presets are added`}</strong>
          </label>
          <ul className="small">
            {what.presets.map((p) => (
              <li key={p.name}>
                {p.as}
                {p.as !== p.name && <span className="muted"> (another “{p.name}” is here already; both are kept)</span>}
              </li>
            ))}
          </ul>
        </>
      )}
      {what.same > 0 && <p className="small muted">{what.same === 1 ? "1 preset is" : `${what.same} presets are`} the same here.</p>}
      {what.refused.length > 0 && (
        <>
          <p className="small">These can't be used here and are left out:</p>
          <ul className="small">
            {what.refused.map((t) => (
              <li key={t}>{t}</li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
