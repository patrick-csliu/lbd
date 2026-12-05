// Background automation on a plugin's card in Settings → Plugins (plan 30e, lane 3e;
// plugin_automation.py). Each of the plugin's automations is off until turned on here for one
// folder: you choose the folder it watches and the folder its results go into (LBD writes them
// there as new files; the files it acts on are only read). Shown: the folders it is on for, the
// last file it acted on and how that ended (done, done with warnings, skipped or failed, with
// why: screenRules.ts `automationLast`), and Turn off. A list that couldn't be read (at first or
// on a later refresh) is said, and Turn on stays off until it is read again (review 2 #13).

import { useEffect, useState } from "react";

import { api } from "../api";
import type { PluginAutomation } from "../api";
import { useToast } from "../toast";
import { askParameters, formParameters, usePlugins } from "./plugins";
import type { AutomationPart, Plugin } from "./plugins";
import { automationLast } from "./screenRules";

const failed = (e: unknown) => (e instanceof Error ? e.message : String(e));

export function PluginAutomations({ plugin }: { plugin: Plugin }) {
  const toast = useToast();
  const { revision } = usePlugins();
  const [on, setOn] = useState<PluginAutomation[] | null>(null);
  // the list couldn't be read: said on the card, and Turn on stays off (an automation may be on)
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    api.pluginAutomations().then(
      (r) => {
        if (!live) return;
        setOn(r.automations);
        setProblem(null);
      },
      (e: unknown) => {
        if (!live) return;
        setProblem(failed(e));
        setOn(null); // an old list may be wrong now: Turn on waits for a good one
      },
    );
    return () => {
      live = false;
    };
  }, [revision]);

  const turnOn = async (part: AutomationPart) => {
    try {
      const folder = (await api.pluginAutomationFolder("watched")).path;
      if (!folder) return;
      const output = (await api.pluginAutomationFolder("output")).path;
      if (!output) return;
      const parameters = await askParameters(plugin, part, formParameters("automations", part));
      if (parameters === null) return;
      setOn((await api.pluginAutomationOn({ plugin: plugin.id, name: part.name, folder, output, parameters })).automations);
      toast(`${part.title} is on for ${folder}: each new file there is acted on; its results go into ${output}.`);
    } catch (e) {
      toast(`${part.title} wasn't turned on: ${failed(e)}`, "error");
    }
  };
  const turnOff = async (a: PluginAutomation, title: string) => {
    try {
      setOn((await api.pluginAutomationOff({ plugin: a.plugin, name: a.name, folder: a.folder })).automations);
      toast(`${title} is off for ${a.folder}.`);
    } catch (e) {
      toast(`${title} wasn't turned off: ${failed(e)}`, "error");
    }
  };

  return (
    <details open>
      <summary>Background automation</summary>
      <p className="muted small">
        Off until you turn it on for a folder. Then each new file there is acted on once (never one being measured); the file is only read, and
        what it makes is saved as new files in the folder you choose for its results.
      </p>
      {problem && (
        <p className="small plugin-automation-failed" role="alert">
          Couldn't read the automations: {problem}. LBD reads them again when the plugins change; reopen Settings to try now.
        </p>
      )}
      {plugin.parts.automations.map((part) => {
        const mine = (on ?? []).filter((a) => a.plugin === plugin.id && a.name === part.name);
        return (
          <div key={part.name} className="plugin-automation" role="group" aria-label={part.title}>
            <div>
              <strong className="small">{part.title}</strong>{" "}
              <span className="muted small">({part.suffixes.join(", ")} files)</span>
            </div>
            {mine.map((a) => (
              <div key={a.folder} className="small plugin-automation-rule">
                <span>
                  On for {a.folder}; results into {a.output}.
                  {a.last && (
                    <span className={a.last.state === "done" && !a.last.text ? "muted" : "plugin-automation-failed"}>
                      {" "}
                      Last: {a.last.file.split(/[\\/]/).pop()} {automationLast(a.last)}.
                    </span>
                  )}
                </span>{" "}
                <button className="small" onClick={() => void turnOff(a, part.title)}>
                  Turn off
                </button>
              </div>
            ))}
            <button className="small" onClick={() => void turnOn(part)} disabled={on === null}>
              Turn on for a folder…
            </button>
          </div>
        );
      })}
    </details>
  );
}
