// ☰ The app menu (plan 30): global things that aren't daily work, in groups, and one submenu per
// plugin under Tools (from its manifest, plugins.ts), so a plugin's rarely used commands need no
// buttons on the pages. File's entries open LBD's own tools (the Library's Add folder and Check
// folders now, the Files view, Rebuild the Library's question); Plugins manages them (plan 30d, 2b).

import { useRef, useState } from "react";
import type { ReactNode, RefObject } from "react";

import { docsUrl } from "../help";
import { askLibrary } from "../LibraryCheck";
import { ConfirmDialog, useOutsideClose } from "../menu";
import type { ConfirmRequest } from "../menu";
import { setOutputOpen } from "../OutputPanel";
import { rebuildQuestion } from "../SettingsDialog";
import { useToast } from "../toast";
import { AddPluginDialog } from "./AddPluginDialog";
import { startWithoutQuestion } from "./PluginCard";
import { openPluginWindow } from "./PluginScreen";
import { pluginPages, readPlugins, runAndSay, setPluginOn, usePlugins } from "./plugins";

interface Item {
  label: string;
  hint?: string;
  /** its tooltip */
  title?: string;
  onClick?: () => void;
  /** a submenu, opened beside this entry */
  items?: Item[];
  check?: boolean;
}
type Entry = Item | "-";

export function AppMenu(props: {
  /** "library", "styles", "sdk", or a plugin page's key (plugins.ts pluginPages) */
  onPage: (page: string) => void;
  onSettings: (section?: string) => void;
  /** ☰ → File → Open a file…: the Files view, to choose one */
  onOpenFile: () => void;
  docsUrl: string;
}) {
  const [open, setOpen] = useState(false);
  const [sub, setSub] = useState<string | null>(null);
  const button = useRef<HTMLButtonElement>(null);
  const toast = useToast();
  const plugins = usePlugins();
  const [confirm, setConfirm] = useState<ConfirmRequest | null>(null);
  const [adding, setAdding] = useState(false);
  const library = (what: "add-folder" | "check") => () => {
    props.onPage("library");
    askLibrary(what);
  };
  const close = (f?: () => void) => () => {
    setOpen(false);
    setSub(null);
    f?.();
  };

  const turn = (id: string, name: string, on: boolean) =>
    void setPluginOn(id, on).catch((e: unknown) => toast(`${name} wasn't turned ${on ? "on" : "off"}: ${e instanceof Error ? e.message : String(e)}`, "error"));
  // ☰ → Tools: one submenu per plugin that is on: its commands, its actions on selected files
  const tools: Entry[] = plugins.on
    .filter((p) => p.parts.commands.length + p.parts.actions.length + p.parts.pages.length > 0)
    .map((p) => ({
      label: p.name,
      items: [
        ...p.parts.commands.map((c) => ({ label: c.title, onClick: () => void runAndSay(toast, p, "commands", c) })),
        ...p.parts.actions.map((a) => ({ label: a.title, onClick: () => void runAndSay(toast, p, "actions", a) })),
        ...pluginPages([p]).map((page) => ({ label: page.part.title, hint: "page", onClick: () => props.onPage(page.key) })),   // plan 30d, 2c
        // plan 30e, 3e: a page that opens as a floating window
        ...p.parts.pages.filter((w) => w.opens === "window").map((w) => ({ label: w.title, hint: "window", onClick: () => openPluginWindow(p, w) })),
        ...(Object.keys(p.settings).length ? [{ label: `${p.name} settings…`, onClick: () => props.onSettings("plugins") }] : []),
      ],
    }));

  const groups: [string, Entry[]][] = [
    [
      "File",
      [
        { label: "Add a folder…", onClick: library("add-folder") },
        { label: "Open a file…", onClick: props.onOpenFile },
        "-",
        { label: "Check folders now", onClick: library("check") },
        { label: "Rebuild the Library…", onClick: () => setConfirm(rebuildQuestion(toast)) },
      ],
    ],
    [
      "Pages",
      [
        { label: "Styles", onClick: () => props.onPage("styles") },
        { label: "Language modules", onClick: () => props.onPage("sdk") },
      ],
    ],
    [
      "Plugins",
      [
        { label: "Manage plugins…", onClick: () => props.onSettings("plugins") },
        // the list couldn't be read: said here, and read again at once on a click (else by itself soon)
        ...(plugins.problem ? [{ label: "Read the plugins again", hint: "not read", title: plugins.problem, onClick: () => void readPlugins() }] : []),
        ...(plugins.enabled
          ? [
              { label: "Add a plugin…", onClick: () => setAdding(true) },
              { label: "Start without plugins…", onClick: () => setConfirm(startWithoutQuestion(toast)) },
            ]
          : [{ label: "LBD runs without plugins until it is started again", onClick: undefined }]),
        ...(plugins.all.length ? ["-" as const] : []),
        ...plugins.all.map((p) => ({
          label: p.name,
          check: p.info.on,
          hint: p.info.on ? "on" : "off",
          onClick: p.info.usable ? () => turn(p.id, p.name, !p.info.on) : undefined,
        })),
      ],
    ],
    ["Tools", tools.length ? tools : [{ label: "No plugin adds tools", onClick: undefined }]],
    [
      "Help",
      [
        { label: "Output", hint: "logs", onClick: () => setOutputOpen(true) },
        { label: "Documentation", onClick: () => window.open(props.docsUrl, "_blank", "noopener") },
        { label: "Report a problem", onClick: () => window.open(docsUrl("getting-started/about-these-docs.html", "report-a-problem"), "_blank", "noopener") },
        "-",
        { label: "Check for updates", onClick: () => props.onSettings("about") },
        { label: "About LBD Viewer", onClick: () => props.onSettings("about") },
      ],
    ],
  ];

  const entry = (e: Entry, i: number, path: string) => {
    if (e === "-") return <div key={i} className="app-menu-sep" role="separator" />;
    const key = `${path}/${e.label}`;
    if (e.items) {
      return (
        <div key={key} className="app-menu-sub" >
          <button role="menuitem" aria-haspopup="menu" aria-expanded={sub === key} onClick={() => setSub(sub === key ? null : key)}>
            <span className="app-menu-label">{e.label}</span>
            <span className="app-menu-hint">{sub === key ? "▾" : "▸"}</span>
          </button>
          {sub === key && (
            <div className="app-menu-panel app-menu-subpanel" role="menu">
              {e.items.map((x, j) => entry(x, j, key))}
            </div>
          )}
        </div>
      );
    }
    return (
      <button key={key} role={e.check === undefined ? "menuitem" : "menuitemcheckbox"} aria-checked={e.check} disabled={!e.onClick} title={e.title} onClick={close(e.onClick)}>
        {e.check !== undefined && <span className="app-menu-check" aria-hidden>{e.check ? "✓" : ""}</span>}
        <span className="app-menu-label">{e.label}</span>
        {e.hint && <span className="app-menu-hint">{e.hint}</span>}
      </button>
    );
  };

  return (
    <div className="app-menu">
      <button
        ref={button}
        className="app-menu-button"
        aria-label="App menu"
        title="App menu: files, pages, plugins, tools, help"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => {
          setOpen(!open);
          setSub(null);
        }}
      >
        ☰
      </button>
      {open && (
        <MenuPanel opener={button} onClose={() => setOpen(false)}>
          {groups.map(([title, entries]) => (
            <div key={title} className="app-menu-group" role="group" aria-label={title}>
              <div className="app-menu-title">{title}</div>
              {entries.map((e, i) => entry(e, i, title))}
            </div>
          ))}
        </MenuPanel>
      )}
      {confirm && <ConfirmDialog request={confirm} onClose={() => setConfirm(null)} />}
      {adding && <AddPluginDialog onClose={() => setAdding(false)} />}
    </div>
  );
}

/** The open menu: it closes as LBD's other pop-ups (useOutsideClose: a click elsewhere, Escape).
 * Only while it is open, so a closed menu never takes the page's Escape. */
function MenuPanel({ opener, onClose, children }: { opener: RefObject<HTMLButtonElement | null>; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  const onKeyDown = useOutsideClose(ref, onClose, opener);
  return (
    <div ref={ref} className="app-menu-panel" role="menu" aria-label="App menu" onKeyDown={onKeyDown}>
      {children}
    </div>
  );
}
