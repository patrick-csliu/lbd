// Settings → Plugins (plan 30d, 2b): one card per plugin the viewer found, drawn from its manifest
// (plugins.ts): on or off, what it adds and what it declares, where it comes from and its version,
// its settings form (SchemaForm), Check, Report and Remove, and its crashes (with the crash
// question asked again after Don't ask again). Above the cards: Add a plugin… and Start without
// plugins. Nothing of a plugin runs here: what it adds and declares is read from its manifest.

import { useEffect, useState } from "react";

import { api } from "../api";
import type { Json, JsonObject, PluginCheck, PluginSettings as PluginSettingValues } from "../api";
import { useAskFirst } from "../askFirst";
import type { SchemaNode } from "../jsonTools";
import type { ConfirmRequest } from "../menu";
import { asText } from "../OutputPanel";
import { SchemaForm } from "../SchemaForm";
import { Switch } from "../settingsUi";
import { useToast } from "../toast";
import { Note, Problem, TextDialog } from "../ui/messages";
import { AddPluginDialog } from "./AddPluginDialog";
import { PluginAutomations } from "./Automations";
import { readPlugins, setPluginOn, startWithoutPlugins, usePlugins, valueText } from "./plugins";
import type { Contribution, Plugin } from "./plugins";

/** What a plugin adds, in words, for its card and the Add dialog (from its manifest). */
export function addsOf(plugin: Plugin): string[] {
  const p = plugin.parts;
  const titles = (xs: Contribution[]) => xs.map((x) => `“${x.title}”`).join(", ");
  const out: string[] = [];
  if (p.commands.length || p.actions.length) out.push(`☰ menu → Tools → ${plugin.name}: ${titles([...p.commands, ...p.actions])}`);
  const left = p.views.filter((v) => v.side === "left");
  const right = p.views.filter((v) => v.side === "right");
  if (left.length) out.push(`Left side bar: ${titles(left)}`);
  if (right.length) out.push(`Right side bar: ${titles(right)}`);
  if (p.library_sections.length) out.push(`Library: ${titles(p.library_sections)}`);
  if (p.file_actions.length) out.push(`A file's right-click menu and actions: ${titles(p.file_actions)}`);
  if (p.actions.length) out.push(`Several selected files: ${titles(p.actions)}`);
  if (p.inspector_tabs.length) out.push(`The file panel: ${titles(p.inspector_tabs)}`);
  if (p.analyses.length) out.push(`Explore → Analysis: ${titles(p.analyses)}`);
  if (p.exporters.length) out.push(`Figure → Export: ${titles(p.exporters)}`);
  if (p.converters.length) out.push(`Converts: ${titles(p.converters)}`);
  if (p.status_items.length) out.push(`Status bar: ${p.status_items.length} item${p.status_items.length === 1 ? "" : "s"}`);
  if (p.pages.length) out.push(`Pages: ${titles(p.pages)}`);
  if (p.themes.length) out.push(`Colour themes: ${titles(p.themes)}`);
  if (p.automations.length) out.push(`Background automation, off until turned on for a folder here: ${titles(p.automations)}`);
  if (Object.keys(plugin.settings).length) out.push(`Settings here: ${Object.keys(plugin.settings).length}`);
  return out;
}

/** What a plugin declares about itself, in words (the manifest's `[declares]`). */
export function declaresOf(plugin: Plugin): string[] {
  const d = (plugin.info.manifest?.declares ?? {}) as Record<string, Record<string, Json> | undefined>;
  const net = d.network;
  const files = d.files;
  const extra = d.extra;
  const hosts = Array.isArray(net?.hosts) ? net.hosts.map((h) => valueText(h)) : [];
  return [
    `Internet: ${net?.uses ? `uses it${net.why ? ` (${valueText(net.why)})` : ""}` : "doesn't use it"}`,
    ...(hosts.length ? [`Hosts it says it connects to: ${hosts.join(", ")} (LBD doesn't check these)`] : []),
    `Files: ${files?.reads === "more" ? `reads other files too${files.why ? ` (${valueText(files.why)})` : ""}` : "reads only the files LBD gives it"}`,
    `Data files: ${extra?.writes ? "asks LBD to save its results into them" : "writes nothing into them"}`,
  ];
}

/** What it adds and declares, as the card and the Add dialog show them. */
export function PluginFacts({ plugin, addsOpen = true }: { plugin: Plugin; addsOpen?: boolean }) {
  const adds = addsOf(plugin);
  return (
    <>
      {adds.length > 0 && (
        <details open={addsOpen}>
          <summary>What it adds</summary>
          <ul className="small">
            {adds.map((a) => (
              <li key={a}>{a}</li>
            ))}
          </ul>
        </details>
      )}
      {plugin.info.manifest && (
        <details>
          <summary>What it declares</summary>
          <ul className="small">
            {declaresOf(plugin).map((d) => (
              <li key={d}>{d}</li>
            ))}
          </ul>
          <p className="muted small">Declarations are the author's statements; LBD checks some of them, not all.</p>
        </details>
      )}
    </>
  );
}

/** The question before Start without plugins (Settings → Plugins and ☰ → Plugins ask the same). */
export function startWithoutQuestion(toast: ReturnType<typeof useToast>): ConfirmRequest {
  return {
    title: "Start without plugins?",
    text:
      "Every plugin is turned off until LBD is started again: their parts leave every page and their processes end. " +
      "Which plugins are on is kept, so the next start brings them back. Your open files stay open.",
    action: "Start without plugins",
    onConfirm: async () => {
      await startWithoutPlugins();
      toast("LBD runs without plugins until it is started again.");
    },
  };
}

/** Settings → Plugins: Add a plugin…, Start without plugins, and one card per plugin found. */
export function PluginSettings({ version, platform }: { version: string; platform: string }) {
  const store = usePlugins();
  const toast = useToast();
  const askFirst = useAskFirst();
  const [adding, setAdding] = useState(false);
  // opened: read again (a crash, while muted, changes the count without telling the pages)
  useEffect(() => {
    void readPlugins();
  }, []);
  return (
    <div className="plugin-settings">
      <div className="plugin-settings-top">
        <button onClick={() => setAdding(true)} disabled={!store.enabled} title={store.enabled ? "Add a plugin from its file (.whl, .lbdplugin) or folder; it is off until you turn it on" : undefined}>
          Add a plugin…
        </button>
        <span className="spacer" />
        {store.enabled && (
          <button className="link small" onClick={() => askFirst(startWithoutQuestion(toast))}>
            Start without plugins…
          </button>
        )}
      </div>
      <p className="muted small">
        A plugin is a program: it runs with your rights on this computer. Add plugins only from people you trust. A plugin you add is off until you turn it on.
      </p>
      {store.problem && <Problem>{store.problem}</Problem>}
      {!store.enabled && <Note>LBD runs without plugins (Start without plugins, or started with --no-plugins): none is loaded until LBD is started again.</Note>}
      {store.enabled && store.revision >= 0 && store.all.length === 0 && <p className="muted small">No plugin is added.</p>}
      {store.enabled && store.all.map((p) => <PluginCard key={p.id} plugin={p} version={version} platform={platform} />)}
      {adding && <AddPluginDialog onClose={() => setAdding(false)} />}
    </div>
  );
}

const SOURCES: Record<string, string> = {
  development: "a project folder (development)",
  folder: "LBD's plugin folder",
  environment: "LBD's Python",
};

/** Why Remove can't be used for this plugin here (null: it can). */
function removeBlocked(plugin: Plugin): string | null {
  if (plugin.info.plugin_dev) return "Given with --plugin-dev: start LBD without it to leave it out";
  if (plugin.info.source === "environment") return "Installed in LBD's Python: remove it there (pip uninstall)";
  return null;
}

export function PluginCard({ plugin, version, platform }: { plugin: Plugin; version: string; platform: string }) {
  const toast = useToast();
  const askFirst = useAskFirst();
  const info = plugin.info;
  const [checked, setChecked] = useState<PluginCheck | { failed: string } | null>(null);
  const [report, setReport] = useState<string | null | false>(false);
  const failed = (e: unknown) => (e instanceof Error ? e.message : String(e));

  const turn = async (on: boolean) => {
    try {
      await setPluginOn(plugin.id, on);
    } catch (e) {
      toast(`${plugin.name} wasn't turned ${on ? "on" : "off"}: ${failed(e)}`, "error");
    }
  };
  const check = async () => {
    setChecked(null);
    try {
      setChecked(await api.pluginCheck(plugin.id));
    } catch (e) {
      setChecked({ failed: failed(e) });
    }
  };
  const unmute = async () => {
    try {
      await api.pluginMute(plugin.id, false);
      await readPlugins();
      toast(`${plugin.name}: when it stops working, LBD asks again.`);
    } catch (e) {
      toast(`${plugin.name}'s crash question wasn't turned back on: ${failed(e)}`, "error");
    }
  };
  const remove = () =>
    askFirst({
      title: `Remove ${plugin.name}?`,
      text:
        (info.source === "development"
          ? "LBD forgets its project folder; the folder itself stays as it is. "
          : `Its folder in LBD's plugin folder is deleted (${info.where}), with the packages it installed there. `) +
        "Its parts leave every page and its log is removed. Kept settings come back when you add it again.",
      action: "Remove",
      danger: true,
      choices: [
        {
          label: "Its settings",
          value: "keep",
          options: [
            { value: "keep", label: "Keep them" },
            { value: "remove", label: "Remove them too" },
          ],
        },
      ],
      onConfirm: async (_value, [settings]) => {
        await api.removePlugin(plugin.id, settings === "remove");
        await readPlugins();
        toast(settings === "remove" ? `${plugin.name} and its settings were removed.` : `${plugin.name} was removed; its settings are kept.`);
      },
    });
  // Report: a text for the plugin's author, shown before it is copied (nothing is sent)
  const openReport = async () => {
    setReport(null);
    let lines: string[];
    try {
      lines = (await api.output(plugin.id)).lines.slice(-100).map(asText);
    } catch (e) {
      lines = [`(its log couldn't be read: ${failed(e)})`];
    }
    setReport(
      [
        `About the LBD plugin ${plugin.name} (${plugin.id}) ${plugin.version}`,
        `From ${SOURCES[info.source] ?? info.source}: ${info.where}`,
        `On: ${info.on ? "yes" : "no"}; usable: ${info.usable ? "yes" : `no (${info.error})`}; stopped working ${info.crashes} time${info.crashes === 1 ? "" : "s"}`,
        `LBD Viewer ${version}, system ${platform}`,
        `Browser: ${navigator.userAgent}`,
        "",
        lines.length ? "The last lines of its log:" : "Its log is empty.",
        ...lines,
      ].join("\n"),
    );
  };
  const blocked = removeBlocked(plugin);
  return (
    <div className="plugin-card" role="group" aria-label={plugin.name}>
      <div className="plugin-card-head">
        <div>
          <strong>{plugin.name}</strong>{" "}
          <span className="muted small">
            {plugin.id} {info.plugin_dev ? "development" : plugin.version}
          </span>
          {info.metadata.summary && <div className="muted small">{info.metadata.summary}</div>}
        </div>
        <span className="spacer" />
        <Switch label="On" checked={info.on} disabled={!info.usable} title={info.usable ? (info.on ? `Turn ${plugin.name} off` : `Turn ${plugin.name} on`) : (info.error ?? undefined)} onChange={(on) => void turn(on)} waits />
      </div>
      {info.error && <Problem>{info.error}</Problem>}
      {!info.on && info.changed && info.changed.length > 0 && (
        <Note>
          Turned off because its files changed since you turned it on ({info.changed.join(", ")}). Turn it on again to use it as it is now.
        </Note>
      )}
      <PluginFacts plugin={plugin} />
      {info.on && plugin.parts.automations.length > 0 && <PluginAutomations plugin={plugin} />}
      {Object.keys(plugin.settings).length > 0 && info.usable && (
        <details>
          <summary>Its settings</summary>
          <PluginSettingsForm plugin={plugin} />
        </details>
      )}
      {(info.crashes > 0 || info.muted) && (
        <div className="small plugin-crashes">
          Stopped working {info.crashes} time{info.crashes === 1 ? "" : "s"}.
          {info.muted && (
            <>
              {" "}
              LBD doesn't ask about it when it stops (Don't ask again).{" "}
              <button className="link small" onClick={() => void unmute()}>
                Ask again
              </button>
            </>
          )}
        </div>
      )}
      <div className="muted small">
        Version {plugin.version}, from {SOURCES[info.source] ?? info.source}: {info.where}
        {info.plugin_dev && " (given with --plugin-dev: on for this run)"}
      </div>
      {info.others.map((o) => (
        <div key={`${o.source} ${o.where}`} className="muted small">
          Also found, not used: {o.version} in {SOURCES[o.source] ?? o.source} ({o.where}){o.error ? `: ${o.error}` : ""}
        </div>
      ))}
      <div className="plugin-card-actions">
        <button onClick={() => void check()} title="Read its manifest again and check that this LBD and its Python can use it">
          Check
        </button>
        <button onClick={() => void openReport()} title="A text for the plugin's author, shown before you copy it">
          Report…
        </button>
        <button className="danger" onClick={remove} disabled={blocked !== null} title={blocked ?? `Remove ${plugin.name} from LBD`}>
          Remove…
        </button>
      </div>
      {checked !== null &&
        ("failed" in checked ? (
          <Problem>Not checked: {checked.failed}</Problem>
        ) : checked.problems.length ? (
          checked.problems.map((p) => <Problem key={p}>{p}</Problem>)
        ) : (
          <Note>
            Checked: {checked.name} {checked.version} can be used by this LBD ({version}): its manifest, its plugin API and the Python it needs are fine.
          </Note>
        ))}
      {report !== false && (
        <TextDialog
          title={`Report about ${plugin.name}`}
          intro="A text for the plugin's author: its version and where it comes from, LBD's version, your system and the last lines of its log. Nothing is sent: copy it into your report. File paths are in it; take out what you don't want to share."
          text={report}
          onClose={() => setReport(false)}
        />
      )}
    </div>
  );
}

/** A plugin's settings form (SchemaForm from its manifest's settings); each change is saved. The
 *  form holds what differs from each setting's default (as every LBD form: a default shows grey). */
function PluginSettingsForm({ plugin }: { plugin: Plugin }) {
  const { revision } = usePlugins();
  const [got, setGot] = useState<PluginSettingValues | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    api.pluginSettings(plugin.id).then(
      (s) => live && setGot(s),
      (e: unknown) => live && setProblem(`${plugin.name}'s settings can't be read: ${e instanceof Error ? e.message : String(e)}`),
    );
    return () => {
      live = false;
    };
  }, [plugin.id, plugin.name, revision]);
  if (!got) return problem ? <Problem>{problem}</Problem> : <p className="muted small">Reading its settings…</p>;
  const defaultOf = (key: string) => got.schema[key]?.default;
  const set: JsonObject = Object.fromEntries(Object.entries(got.values).filter(([k, v]) => JSON.stringify(v) !== JSON.stringify(defaultOf(k))));
  // a field emptied goes back to its default: every setting is sent, the server keeps only changed ones
  const save = async (values: JsonObject) => {
    const all: JsonObject = {};
    for (const key of Object.keys(got.schema)) {
      const v = key in values ? values[key] : defaultOf(key);
      if (v !== undefined) all[key] = v as Json;
    }
    try {
      setGot(await api.setPluginSettings(plugin.id, all));
      setProblem(null);
    } catch (e) {
      setProblem(`Not saved: ${e instanceof Error ? e.message : String(e)}`);
    }
  };
  return (
    <>
      {problem && <Problem>{problem}</Problem>}
      {got.notes.map((n) => (
        <Problem key={n}>{n}</Problem>
      ))}
      <SchemaForm schema={{ type: "object", properties: got.schema } as SchemaNode} value={set} onChange={(v) => void save(v)} label="you" />
    </>
  );
}
