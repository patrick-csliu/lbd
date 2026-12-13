// Settings → Plugins (plan 30d, 2b; plan 35 §4): one card per plugin the viewer found, drawn from
// its manifest (plugins.ts), information only: on or off, what it adds and what it declares, where
// it comes from and its version, its crashes (with the crash question asked again after Don't ask
// again), Check, Report, Save as file… and Remove, and links to its own page and its keys. Above
// the cards: Add a plugin… and Start without plugins. Each plugin's own page in Settings
// (PluginPage) holds what you set for it: its settings form (SchemaForm) and its automations.
// Nothing of a plugin runs here: what it adds and declares is read from its manifest.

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
import { addsOf } from "./adds";
import { AddPluginDialog, bytes } from "./AddPluginDialog";
import { keyableFunctions, openKeyboardShortcuts } from "../KeyboardShortcuts";
import { openSettingsAt, pluginSection } from "../SettingsDialog";
import { PluginAutomations } from "./Automations";
import { readPlugins, setPluginOn, startWithoutPlugins, usePlugins, valueText } from "./plugins";
import { StatusCountProblems } from "./PluginParts";
import type { Plugin } from "./plugins";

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

/** What it adds and declares, as the card, the plugin's page and the Add dialog show them: folded
 * to a line each, so many plugins stay a short list. */
export function PluginFacts({ plugin, declaresFirst = false }: { plugin: Plugin; /** before adding it: what it declares, open, above what it adds */ declaresFirst?: boolean }) {
  const adds = addsOf(plugin);
  const parts = Object.values(plugin.parts).reduce((n, p) => n + p.length, 0);
  const internet = Boolean((plugin.info.manifest?.declares as Record<string, Record<string, Json> | undefined> | undefined)?.network?.uses);
  const declares = plugin.info.manifest && (
    <details key="declares" open={declaresFirst}>
      <summary>What it declares</summary>
      <ul className="small">
        {declaresOf(plugin).map((d) => (
          <li key={d}>{d}</li>
        ))}
      </ul>
      <p className="muted small">Declarations are the author's statements; LBD checks some of them, not all.</p>
    </details>
  );
  return (
    <>
      {declaresFirst && declares}
      {adds.length > 0 && (
        <details key="adds">
          <summary>
            What it adds <span className="muted small">· {parts} part{parts === 1 ? "" : "s"} · {internet ? "uses the internet" : "no internet"}</span>
          </summary>
          <ul className="small">
            {adds.map((a) => (
              <li key={a}>{a}</li>
            ))}
          </ul>
        </details>
      )}
      {!declaresFirst && declares}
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
  // the tools for adding plugins (a Python and uv's downloads): how much space they take, read on
  // opening and after the Add dialog closed (an add may have downloaded)
  const [tools, setTools] = useState<{ path: string; size: number } | null>(null);
  // opened: read again (a crash, while muted, changes the count without telling the pages)
  useEffect(() => {
    void readPlugins();
  }, []);
  useEffect(() => {
    if (adding) return;
    api.pluginTools().then(setTools, () => setTools(null));
  }, [adding]);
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
      {tools !== null && tools.size > 0 && (
        <p className="muted small plugin-tools-space">
          The tools for adding plugins that need packages (a Python and the packages downloaded) take {bytes(tools.size)} in {tools.path}. You may delete that folder while LBD is closed: LBD downloads what it needs again when a plugin is added.
        </p>
      )}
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

/** Why Save as file… can't be used for this plugin (null: it can): only a plugin added to LBD's
 * plugin folder is an installed package LBD can save whole (plugin_state.py `save_blocked`). */
function saveBlocked(plugin: Plugin): string | null {
  if (plugin.info.plugin_dev || plugin.info.source === "development") return "Used from its project folder (development): make its file there (uv build makes its wheel)";
  if (plugin.info.source === "environment") return "Installed in LBD's Python, not added to LBD: share it from where you got it";
  return null;
}

/** The plugin has something to set on its page: settings (its manifest's form) or automations. */
function hasSettings(plugin: Plugin): boolean {
  return (Object.keys(plugin.settings).length > 0 && plugin.info.manifest !== null) || plugin.parts.automations.length > 0;
}

/** A plugin's card in Settings → Plugins (plan 35 §4): information only (name, version, where it
 * comes from, what it adds and declares, its problems), on/off, Check, Report…, Save as file…
 * and Remove…; links to its own page in Settings and to the keys its functions can have. */
export function PluginCard({ plugin, version, platform }: { plugin: Plugin; version: string; platform: string }) {
  return <PluginAbout plugin={plugin} version={version} platform={platform} card />;
}

/** A plugin's own page in Settings (plan 35 §4): its information and on/off, Check, Report… (as
 * its card), then its settings form and its automations, when it has them. Its settings can be
 * filled in while it is off (the form is its manifest's; nothing of it runs). */
export function PluginPage({ plugin, version, platform }: { plugin: Plugin; version: string; platform: string }) {
  const settings = Object.keys(plugin.settings).length > 0 && plugin.info.manifest !== null;
  // opened: read again (a crash, while muted, changes the count without telling the pages)
  useEffect(() => {
    void readPlugins();
  }, []);
  return (
    <PluginAbout plugin={plugin} version={version} platform={platform} card={false}>
      {settings && (
        <div className="settings-group plugin-own-settings">
          <h4>Its settings</h4>
          <PluginSettingsForm plugin={plugin} />
        </div>
      )}
      {plugin.info.on && plugin.parts.automations.length > 0 && <PluginAutomations plugin={plugin} />}
    </PluginAbout>
  );
}

/** What the card and the plugin's page share: its information, its problems and LBD's buttons;
 * `card`: also Save as file…, Remove… and the links; `children`: the page's settings, below. */
function PluginAbout({ plugin, version, platform, card, children }: { plugin: Plugin; version: string; platform: string; card: boolean; children?: React.ReactNode }) {
  const toast = useToast();
  const askFirst = useAskFirst();
  const info = plugin.info;
  const [checked, setChecked] = useState<PluginCheck | { failed: string } | null>(null);
  const [report, setReport] = useState<string | null | false>(false);
  const [saving, setSaving] = useState(false);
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
  // Save as file… (plan 35 §19a.3): the exact package installed, to send with data or keep with a paper
  const saveAsFile = async () => {
    setSaving(true);
    try {
      const r = await api.pluginSaveAsFile(plugin.id);
      if (r.path) toast(`${plugin.name} ${plugin.version} was saved as ${r.path} (${bytes(r.size ?? null)}). Anyone can add it with Add a plugin….`);
    } catch (e) {
      toast(`${plugin.name} wasn't saved as a file: ${failed(e)}`, "error");
    } finally {
      setSaving(false);
    }
  };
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
  const unsaved = saveBlocked(plugin);
  const keyable = keyableFunctions(plugin).length;
  return (
    <div className={card ? "plugin-card" : "plugin-card plugin-page"} role="group" aria-label={plugin.name}>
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
      {info.on && plugin.parts.status_items.length > 0 && <StatusCountProblems pluginId={plugin.id} />}
      {!info.on && info.changed && info.changed.length > 0 && (
        <Note>
          Turned off because its files changed since you turned it on ({info.changed.join(", ")}). Turn it on again to use it as it is now.
        </Note>
      )}
      <PluginFacts plugin={plugin} />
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
        {card && (
          <>
            <button onClick={() => void saveAsFile()} disabled={unsaved !== null || saving} title={unsaved ?? "The plugin as it is installed here, with the packages it needs, as one .lbdplugin file: to send with data or keep with a paper. Anyone adds it with Add a plugin…"}>
              {saving ? "Saving…" : "Save as file…"}
            </button>
            <button className="danger" onClick={remove} disabled={blocked !== null} title={blocked ?? `Remove ${plugin.name} from LBD`}>
              Remove…
            </button>
          </>
        )}
      </div>
      {card && (
        <div className="plugin-card-links small">
          {/* every plugin has its own page (plan 35 §4): its information and buttons, its settings when it has some */}
          <button
            className="link small"
            onClick={() => openSettingsAt(pluginSection(plugin.id))}
            title={`${plugin.name}'s own page in Settings${hasSettings(plugin) ? `: its settings${plugin.parts.automations.length ? " and automations" : ""}` : ""}`}
          >
            Settings…
          </button>
          {keyable > 0 && (
            <button className="link small" onClick={() => openKeyboardShortcuts(plugin.id)} title="Give them keys in Keyboard shortcuts">
              {keyable} function{keyable === 1 ? "" : "s"} can have a key
            </button>
          )}
        </div>
      )}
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
      {children}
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
