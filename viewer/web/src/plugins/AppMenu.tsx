// ☰ The app menu (plan 30, layout experiment): global things that aren't daily work, in groups,
// and one submenu per plugin under Tools, so a plugin's rarely used commands need no buttons on the
// pages. Entries that aren't built yet say so.

import { useRef, useState } from "react";
import type { ReactNode, RefObject } from "react";

import { useOutsideClose } from "../menu";
import { useToast } from "../toast";
import { DEMO, demoSays, setDemoOn, useDemoPlugin } from "./demoPlugin";
import { setOutputOpen } from "../OutputPanel";

interface Item {
  label: string;
  hint?: string;
  onClick?: () => void;
  /** a submenu, opened beside this entry */
  items?: Item[];
  check?: boolean;
  plugin?: string;
}
type Entry = Item | "-";

export function AppMenu(props: {
  onPage: (page: "styles" | "sdk") => void;
  onSettings: (section?: string) => void;
  docsUrl: string;
}) {
  const [open, setOpen] = useState(false);
  const [sub, setSub] = useState<string | null>(null);
  const button = useRef<HTMLButtonElement>(null);
  const toast = useToast();
  const demo = useDemoPlugin();

  const later = (what: string) => () => toast(`${what}: not built yet (layout experiment).`);
  const close = (f?: () => void) => () => {
    setOpen(false);
    setSub(null);
    f?.();
  };

  const groups: [string, Entry[]][] = [
    [
      "File",
      [
        { label: "Add a folder…", onClick: later("Add a folder") },
        { label: "Open a file…", onClick: later("Open a file") },
        "-",
        { label: "Check folders now", onClick: later("Check folders now (it is also on the Library page)") },
        { label: "Rebuild the Library…", hint: "plan 29", onClick: later("Rebuild the Library") },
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
        { label: "Add a plugin…", onClick: later("Add a plugin from a file or folder") },
        { label: "Start without plugins", hint: "--no-plugins", onClick: later("Restart without plugins") },
        "-",
        { label: DEMO.name, check: demo, hint: demo ? "on" : "off", onClick: () => setDemoOn(!demo) },
      ],
    ],
    [
      "Tools",
      demo
        ? [
            {
              label: DEMO.name,
              plugin: DEMO.id,
              items: [
                ...DEMO.menuCommands.map((c) => ({ label: c.title, onClick: () => toast(demoSays(c)) })),
                { label: `${DEMO.name} settings…`, onClick: () => props.onSettings("plugins") },
              ],
            },
          ]
        : [{ label: "No plugin adds tools", onClick: undefined }],
    ],
    [
      "Help",
      [
        { label: "Output", hint: "logs", onClick: () => setOutputOpen(true) },
        { label: "Documentation", onClick: () => window.open(props.docsUrl, "_blank", "noopener") },
        { label: "Keyboard shortcuts", onClick: later("Keyboard shortcuts") },
        { label: "Report a problem", onClick: later("Report a problem") },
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
          <button role="menuitem" aria-haspopup="menu" aria-expanded={sub === key} onClick={() => setSub(sub === key ? null : key)} title={e.plugin ? `Added by the plugin ${e.plugin}` : undefined}>
            {e.plugin && <span className="plugin-mark" aria-hidden>⧉</span>}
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
      <button key={key} role={e.check === undefined ? "menuitem" : "menuitemcheckbox"} aria-checked={e.check} disabled={!e.onClick} onClick={close(e.onClick)}>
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
