// A plugin's own screen (plan 30e, lane 3e; 30-implementation §0.10): its page's HTML (the
// manifest's `[[contributions.pages]]` `ui`), shown in an <iframe sandbox="allow-scripts"> from
// /plugin-ui/<id>/<ui>. The frame has a unique origin: it can't read LBD's page, its token, its
// storage or cookies, and its answer's CSP lets it connect nowhere. It talks to LBD only by
// postMessage, through LBD's lbd-screen.js, with four requests answered here:
//
// - `lbd.call(contribution, args)`: one of the same plugin's contributions ("kind/name"), as the
//   page calls it (a failure is also said with Show in Output). What it hands back to write into a
//   file (results, proposed metadata) is asked in LBD's own dialog, as from a menu (proposals.ts),
//   never in the screen: the screen's answer is the call's, before anything is written;
// - `lbd.selection()`: {files: the Library's selected files, file: the file open on its page};
// - `lbd.toast(text)`: a message in LBD's toasts, with the plugin's name;
// - `lbd.theme()`: {scheme: "light" | "dark", colors}; `lbd.on("theme", f)` hears a change.
//
// Only messages from this frame's window (and from a unique origin, "null") are answered.
// A page that `opens = "window"` is shown in a floating window (PluginWindows) instead of the top bar.

import { useEffect, useRef, useState } from "react";

import { api, ApiError } from "../api";
import type { Json, JsonObject } from "../api";
import { useToast } from "../toast";
import { CloseButton } from "../ui/buttons";
import { cut, failureAction, failureText, librarySelection, MESSAGE_MAX } from "./plugins";
import { askProposals } from "./proposals";
import type { PagePart, PartKind, Plugin } from "./plugins";

const COLORS = ["bg", "panel", "text", "muted", "border", "accent", "accent-text", "danger", "warn"];

/** The theme a screen is told: light or dark, and LBD's main colours (CSS values). */
export function screenTheme(): JsonObject {
  const css = getComputedStyle(document.documentElement);
  return {
    scheme: document.documentElement.dataset.theme === "dark" ? "dark" : "light",
    colors: Object.fromEntries(COLORS.map((c) => [c, css.getPropertyValue(`--${c}`).trim()])),
  };
}

/** The address of a page's screen: its `ui` file under /plugin-ui/<id>/. */
export function screenUrl(plugin: Plugin, part: PagePart): string {
  const ui = part.ui ?? "";
  return `/plugin-ui/${encodeURIComponent(plugin.id)}/${ui.split("/").map(encodeURIComponent).join("/")}`;
}

export function PluginScreen({ plugin, part, file = null }: { plugin: Plugin; part: PagePart; file?: string | null }) {
  const toast = useToast();
  const frame = useRef<HTMLIFrameElement>(null);
  const fileRef = useRef(file);
  fileRef.current = file;

  useEffect(() => {
    const answer = async (method: string, params: JsonObject): Promise<Json> => {
      if (method === "call") {
        const [kind, name] = String(params.contribution ?? "").split("/");
        const parts = plugin.parts as unknown as Record<string, { name: string; title: string }[]>;
        const c = (parts[kind] ?? []).find((x) => x.name === name);
        if (!kind || !name || !c) throw new Error(`${plugin.name} has no contribution ${String(params.contribution)}`);
        const args = params.args && typeof params.args === "object" && !Array.isArray(params.args) ? (params.args as JsonObject) : {};
        try {
          const { result: r, proposals } = await api.pluginCall(plugin.id, kind as PartKind, name, args);
          for (const path of r.saved ?? []) toast(`Saved ${path} (${plugin.name})`);
          for (const w of r.warnings) toast(cut(w, MESSAGE_MAX), "warning");
          askProposals(toast, proposals); // the user confirms in LBD's dialog, as from a menu
          return { value: r.value, warnings: r.warnings, ...(r.saved ? { saved: r.saved } : {}), ...(r.seed !== undefined ? { seed: r.seed } : {}) };
        } catch (e) {
          if (!(e instanceof ApiError && e.plugin?.failure === "stopped")) toast(cut(failureText(plugin, c, e), MESSAGE_MAX), "error", failureAction(e));
          throw e;
        }
      }
      if (method === "selection") return { files: librarySelection(), file: fileRef.current };
      if (method === "toast") {
        const text = String(params.text ?? "");
        toast(cut(text.startsWith(plugin.name) ? text : `${plugin.name}: ${text}`, MESSAGE_MAX));
        return null;
      }
      if (method === "theme") return screenTheme();
      throw new Error(`lbd.${method} isn't one of LBD's requests (call, selection, toast, theme)`);
    };
    const onMessage = (e: MessageEvent) => {
      const win = frame.current?.contentWindow;
      if (!win || e.source !== win || e.origin !== "null") return; // only this screen, sandboxed
      const m = e.data as { lbd?: number; id?: number; method?: string; params?: JsonObject } | null;
      if (!m || m.lbd !== 1 || typeof m.id !== "number" || typeof m.method !== "string") return;
      const params = m.params && typeof m.params === "object" ? m.params : {};
      answer(m.method, params).then(
        (result) => win.postMessage({ lbd: 1, id: m.id, result }, "*"),
        (err: unknown) => win.postMessage({ lbd: 1, id: m.id, error: err instanceof Error ? err.message : String(err) }, "*"),
      );
    };
    window.addEventListener("message", onMessage);
    // the theme changes (Settings, or the system's): the screen hears it
    const observer = new MutationObserver(() => frame.current?.contentWindow?.postMessage({ lbd: 1, event: "theme", data: screenTheme() }, "*"));
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => {
      window.removeEventListener("message", onMessage);
      observer.disconnect();
    };
  }, [plugin, toast]);

  return (
    <iframe
      ref={frame}
      className="plugin-screen"
      title={`${part.title} (${plugin.name})`}
      src={screenUrl(plugin, part)}
      sandbox="allow-scripts"
      referrerPolicy="no-referrer"
    />
  );
}

// ---- floating windows: pages with opens = "window" ---------------------------------------------

interface Opened {
  key: string;
  plugin: Plugin;
  part: PagePart;
}
let windows: Opened[] = [];
const listeners = new Set<() => void>();

/** Open a plugin's page that `opens = "window"` as a floating window (again: brought to the front). */
export function openPluginWindow(plugin: Plugin, part: PagePart) {
  const key = `${plugin.id}/${part.name}`;
  windows = [...windows.filter((w) => w.key !== key), { key, plugin, part }];
  listeners.forEach((f) => f());
}

function closePluginWindow(key: string) {
  windows = windows.filter((w) => w.key !== key);
  listeners.forEach((f) => f());
}

/** The floating windows open now; one whose plugin is no longer on closes. */
export function PluginWindows({ on }: { on: Plugin[] }) {
  const [, redraw] = useState(0);
  useEffect(() => {
    const f = () => redraw((n) => n + 1);
    listeners.add(f);
    return () => {
      listeners.delete(f);
    };
  }, []);
  const shown = windows.filter((w) => on.some((p) => p.id === w.plugin.id));
  return (
    <>
      {shown.map((w, i) => (
        <div key={w.key} className="plugin-window" role="dialog" aria-label={w.part.title} style={{ right: 24 + 24 * i, top: 72 + 24 * i }}>
          <div className="plugin-window-head">
            <strong>{w.part.title}</strong>
            <span className="muted small">{w.plugin.name}</span>
            <span className="spacer" />
            <CloseButton what={w.part.title} onClick={() => closePluginWindow(w.key)} />
          </div>
          <PluginScreen plugin={w.plugin} part={w.part} />
        </div>
      ))}
    </>
  );
}
