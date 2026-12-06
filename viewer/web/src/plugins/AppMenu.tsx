// ☰ The app menu (plan 30, laid out again by plan 35 §1): global things that aren't daily work, in
// sections, with **Plugins ▸** (manage them) and **Tools ▸** (one submenu per plugin that is on,
// from its manifest, plugins.ts), so a plugin's rarely used commands need no buttons on the pages.
// It is LBD's one menu component (menu.tsx ContextMenu), as the right-click and tab menus are.

import { useMemo, useRef, useState } from "react";

import { docsUrl } from "../help";
import { openKeyboardShortcuts } from "../KeyboardShortcuts";
import { askLibrary } from "../LibraryCheck";
import { ConfirmDialog, ContextMenu } from "../menu";
import type { ConfirmRequest, MenuAt, MenuEntry } from "../menu";
import { setOutputOpen } from "../OutputPanel";
import { rebuildQuestion } from "../SettingsDialog";
import { useToast } from "../toast";
import { AddPluginDialog } from "./AddPluginDialog";
import { startWithoutQuestion } from "./PluginCard";
import { openPluginWindow } from "./PluginScreen";
import { pluginPages, readPlugins, runAndSay, usePlugins } from "./plugins";

export function AppMenu(props: {
  /** "library", or a plugin page's key (plugins.ts pluginPages) */
  onPage: (page: string) => void;
  onSettings: (section?: string) => void;
  /** ☰ → Open a file…: the system's Open dialog, then the file in Explore (App.tsx) */
  onOpenFile: () => void;
  docsUrl: string;
}) {
  const [at, setAt] = useState<{ x: number; y: number } | null>(null);
  const button = useRef<HTMLButtonElement>(null);
  const toast = useToast();
  const plugins = usePlugins();
  const [confirm, setConfirm] = useState<ConfirmRequest | null>(null);
  const [adding, setAdding] = useState(false);
  const library = (what: "add-folder" | "check") => () => {
    props.onPage("library");
    askLibrary(what);
  };

  // ☰ → Tools ▸ <plugin> ▸: for each plugin that is on, its commands, its actions on the selected
  // files, its pages and windows, and its settings
  const tools: MenuEntry[] = plugins.on
    .filter((p) => p.parts.commands.length + p.parts.actions.length + p.parts.pages.length > 0)
    .map((p) => ({
      label: p.name,
      items: [
        ...p.parts.commands.map((c) => ({ label: c.title, title: c.help ?? undefined, onClick: () => void runAndSay(toast, p, "commands", c) })),
        ...p.parts.actions.map((a) => ({ label: a.title, title: a.help ?? undefined, onClick: () => void runAndSay(toast, p, "actions", a) })),
        ...pluginPages([p]).map((page) => ({ label: page.part.title, hint: "page", onClick: () => props.onPage(page.key) })),   // plan 30d, 2c
        // plan 30e, 3e: a page that opens as a floating window
        ...p.parts.pages.filter((w) => w.opens === "window").map((w) => ({ label: w.title, hint: "window", onClick: () => openPluginWindow(p, w) })),
        ...(Object.keys(p.settings).length ? [{ label: `${p.name} settings…`, onClick: () => props.onSettings(`plugin:${p.id}`) }] : []),
      ],
    }));

  const items: MenuEntry[] = [
    { label: "Add a folder…", onClick: library("add-folder") },
    { label: "Open a file…", onClick: props.onOpenFile },
    { label: "Check folders now", onClick: library("check") },
    { label: "Rebuild the Library…", onClick: () => setConfirm(rebuildQuestion(toast)) },
    "-",
    {
      label: "Plugins",
      items: [
        { label: "Manage plugins…", onClick: () => props.onSettings("plugins") },
        // the list couldn't be read: said here, and read again at once on a click (else by itself soon)
        ...(plugins.problem ? [{ label: "Read the plugins again", hint: "not read", title: plugins.problem, onClick: () => void readPlugins() }] : []),
        ...(plugins.enabled
          ? [
              { label: "Add a plugin…", onClick: () => setAdding(true) },
              { label: "Start without plugins…", onClick: () => setConfirm(startWithoutQuestion(toast)) },
            ]
          : [{ label: "LBD runs without plugins until it is started again" }]),
      ],
    },
    { label: "Tools", items: tools.length ? tools : [{ label: "No plugin adds tools" }] },
    "-",
    { label: "Output", hint: "logs", onClick: () => setOutputOpen(true) },
    { label: "Documentation", onClick: () => window.open(props.docsUrl, "_blank", "noopener") },
    { label: "Keyboard shortcuts…", onClick: () => openKeyboardShortcuts() },
    { label: "Report a problem", onClick: () => window.open(docsUrl("getting-started/about-these-docs.html", "report-a-problem"), "_blank", "noopener") },
    "-",
    { label: "Check for updates", onClick: () => props.onSettings("about") },
    { label: "About LBD Viewer", onClick: () => props.onSettings("about") },
  ];
  const menu = useMemo<MenuAt | null>(() => (at ? { ...at, items } : null), [at, plugins]);   // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="app-menu">
      <button
        ref={button}
        className="app-menu-button"
        aria-label="App menu"
        title="App menu: files, plugins, tools, help"
        aria-haspopup="menu"
        aria-expanded={at !== null}
        onClick={() => {
          const r = button.current!.getBoundingClientRect();
          setAt(at ? null : { x: r.left, y: r.bottom + 4 });
        }}
      >
        ☰
      </button>
      {menu && <ContextMenu menu={menu} label="App menu" opener={button} onClose={() => setAt(null)} />}
      {confirm && <ConfirmDialog request={confirm} onClose={() => setConfirm(null)} />}
      {adding && <AddPluginDialog onClose={() => setAdding(false)} />}
    </div>
  );
}
