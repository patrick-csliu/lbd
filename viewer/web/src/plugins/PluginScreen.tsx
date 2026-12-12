// A plugin's own screen (plan 30e, lane 3e; 30-implementation §0.10): its page's HTML (the
// manifest's `[[contributions.pages]]` `ui`), shown in an <iframe sandbox="allow-scripts"> from
// /plugin-ui/<id>/<key>/<ui> (the key: one per opening, from /api/plugins/<id>/screen-opening, so
// other websites can't tell which plugins are on, and a screen can't load another plugin's). The frame has a unique origin: it can't read LBD's page, its token, its
// storage or cookies, and its answer's CSP lets it connect nowhere. It talks to LBD only through
// LBD's lbd-screen.js, with four requests answered here:
//
// - `lbd.call(contribution, args)`: one of the same plugin's contributions ("kind/name"), as the
//   page calls it (a failure is also said with Show in Output), but saving no files (review 2 #8);
//   only the kinds a page calls
//   (commands, file actions, actions, views, inspector tabs, status items,
//   analyses: the server refuses the others). What it hands back to write into a file (results,
//   proposed metadata) is asked in LBD's own dialog, as from a menu (proposals.ts), never in the
//   screen: the screen's answer is the call's, before anything is written;
// - `lbd.selection()`: {files: the Library's selected files, file: the file open on its page};
// - `lbd.toast(text)`: a message in LBD's toasts, always as the plugin's ("<name> (plugin): …");
// - `lbd.theme()`: {scheme: "light" | "dark", colors}; `lbd.on("theme", f)` hears a change;
// - `lbd.on("file", f)`: another file was opened on the page (its path, or null);
// - `lbd.context()`: {page, for, title, file}: what this screen was opened for (plan 35 §8);
// - `lbd.openWindow(page, {for, title})`: one of the same plugin's window pages (pluginWindows.ts);
// - `lbd.setTitle(text)`: a window's own words in its title bar.
//
// **One document, one channel** (review 30e #2): the screen's document says "hello" (a message from
// this frame's window, from a unique origin, "null") with the opening's proof (LBD wrote it into
// that document only, review 2 #2), and is handed a MessageChannel's port, once; every request and
// answer goes through that port. A page the screen loads in its own place (its script can always
// navigate its frame, even before its load event) never has the proof nor the port, so it can't use
// LBD. The page also notices it: a hello without the proof, a second load of the frame, a second
// "hello", or a port that no longer answers once the frame has loaded; then the frame is removed,
// said once, and written in the plugin's log as a Warning. Calls and toasts are limited to RATE in
// any second per screen (more are refused, said once), and at most IN_FLIGHT calls wait for their
// answers at once (more are refused at once: screenRules.ts).
// A page that `opens = "window"` is shown in a floating window (PluginWindows) instead of the top bar:
// moved, resized, minimised and maximised as LBD's other floating windows (FloatingWindow.tsx), each
// copy opened for a key, kept with its place for a reload (plan 35 §8: pluginWindows.ts, windowRules.ts).

import { useEffect, useRef, useState } from "react";

import { api, ApiError } from "../api";
import type { Json, JsonObject } from "../api";
import { showInOutput } from "../OutputPanel";
import { useToast } from "../toast";
import { FloatingWindow } from "../FloatingWindow";
import { cut, failureAction, failureText, librarySelection, MESSAGE_MAX, openAskedWindows, usePlugins } from "./plugins";
import { askProposals } from "./proposals";
import type { PagePart, PartKind, Plugin } from "./plugins";
import {
  closeWindow, closeWindowsWhere, hearWindows, openWindow, raisedAt, raiseWindow, replaceCopy, setWindowsContext, setWindowShape, setWindowTitle,
  sizeOf, wasRestored, windowCopies, windowMoved,
} from "./pluginWindows";
import { IN_FLIGHT, pluginToast, RATE, refusedText, screenLimits, take } from "./screenRules";
import type { Asked } from "./screenRules";
import { closedFiles, keyProblem, refitted, startRect, titleProblem, WINDOW_MIN } from "./windowRules";

export { openPluginWindow } from "./pluginWindows";

/** A screen shown in a window: which copy, what it was opened for, its own title. */
interface InWindow {
  id: string;
  key: string | null;
  title: string;
}

const COLORS = ["bg", "panel", "text", "muted", "border", "accent", "accent-text", "danger", "warn"];
/** How long a screen's port may take to answer LBD's check after the frame loaded (ms). */
const PONG_WAIT = 5000;

/** The theme a screen is told: light or dark, and LBD's main colours (CSS values). */
export function screenTheme(): JsonObject {
  const css = getComputedStyle(document.documentElement);
  return {
    scheme: document.documentElement.dataset.theme === "dark" ? "dark" : "light",
    colors: Object.fromEntries(COLORS.map((c) => [c, css.getPropertyValue(`--${c}`).trim()])),
  };
}

/** The address of a page's screen: its `ui` file in `folder` (an opening's, or the plugin's
 *  screen folder); null when the `ui` isn't a plain path in the package (LBD's manifest check
 *  refuses those too). */
export function screenUrl(plugin: Plugin, part: PagePart, folder = plugin.info.screen): string | null {
  const parts = (part.ui ?? "").split("/");
  if (!folder || parts.some((s) => s === "" || s === "." || s === ".." || /[\\:]/.test(s))) return null;
  return folder + parts.map(encodeURIComponent).join("/");
}

export function PluginScreen({ plugin, part, file = null, inWindow }: { plugin: Plugin; part: PagePart; file?: string | null; inWindow?: InWindow }) {
  const [opened, setOpened] = useState(0);
  const src = screenUrl(plugin, part);
  if (src === null) return <p className="plugin-screen-closed muted">{`${plugin.name}'s page “${part.title}” names no HTML file in its package (its ui “${part.ui ?? ""}”); the plugin's author can fix its manifest.`}</p>;
  // a new address or Open again: a new frame, with its own channel
  return <ScreenFrame key={`${src}#${opened}`} plugin={plugin} part={part} file={file} inWindow={inWindow} src={src} openAgain={() => setOpened((n) => n + 1)} />;
}

/** A new opening of the screen (a key of its own and the proof its document shows), then its frame. */
function ScreenFrame({ plugin, part, file, inWindow, openAgain }: { plugin: Plugin; part: PagePart; file: string | null; inWindow?: InWindow; src: string; openAgain: () => void }) {
  const [opening, setOpening] = useState<{ src: string; proof: string } | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    api.pluginScreenOpening(plugin.id).then(
      (o) => {
        const src = screenUrl(plugin, part, o.screen);
        if (live && src) setOpening({ src, proof: o.proof });
      },
      (e: unknown) => live && setProblem(e instanceof Error ? e.message : String(e)),
    );
    return () => {
      live = false;
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps -- one opening per frame (Open again: a new one)
  if (problem) return <p className="plugin-screen-closed muted" role="alert">{`${plugin.name}'s page “${part.title}” couldn't be opened: ${problem}`}</p>;
  if (!opening) return <p className="muted small">{`Opening ${part.title}…`}</p>;
  return <ScreenChannel plugin={plugin} part={part} file={file} inWindow={inWindow} src={opening.src} proof={opening.proof} openAgain={openAgain} />;
}

function ScreenChannel({ plugin, part, file, inWindow, src, proof, openAgain }: { plugin: Plugin; part: PagePart; file: string | null; inWindow?: InWindow; src: string; proof: string; openAgain: () => void }) {
  const toast = useToast();
  const frame = useRef<HTMLIFrameElement>(null);
  const [left, setLeft] = useState(false);
  const latest = useRef({ plugin, part, file, toast, inWindow });
  latest.current = { plugin, part, file, toast, inWindow };
  // the frame's channel: its port, how often the frame loaded, whether the port answered LBD's check
  const link = useRef({ port: null as MessagePort | null, loads: 0, checked: false, pong: false, left: false });
  const asked = useRef({ limits: screenLimits(), said: false });

  useEffect(() => {
    const l = link.current;
    const leave = () => {
      if (l.left) return;
      l.left = true;
      l.port?.close();
      setLeft(true);
      const { plugin: p, part: page, toast: say } = latest.current;
      const action = { label: "Show in Output", onClick: () => showInOutput(p.id, null) };
      api.pluginScreenLeft(p.id, page.name).then(
        (r) => say(cut(r.text, MESSAGE_MAX), "warning", action),
        () => say(`${p.name} ${p.version} left its own screen (it loaded another page in its place); LBD closed the screen.`, "warning"),
      );
    };
    // the port is checked once the frame has loaded: the page now in the frame must answer through it
    const check = () => {
      if (l.checked || l.left || !l.port || l.loads < 1) return;
      l.checked = true;
      l.port.postMessage({ lbd: 1, event: "ping" });
      window.setTimeout(() => {
        if (!l.pong) leave();
      }, PONG_WAIT);
    };
    const onLoad = () => {
      l.loads += 1;
      if (l.loads > 1) leave();
      else check();
    };
    const answer = async (method: string, params: JsonObject): Promise<Json> => {
      const { plugin: p, toast: say } = latest.current;
      const a = asked.current;
      if (method === "call" && a.limits.waiting >= IN_FLIGHT) throw new Error(refusedText("call", "waiting")); // review 2 #7
      if (method === "call" || method === "toast" || method === "openWindow") {
        if (!take(a.limits, method as Asked, Date.now())) {
          const what = { call: "calls", toast: "messages", openWindow: "windows" }[method];
          if (!a.said) say(`${p.name}'s screen asks too often (more than ${RATE} ${what} a second); LBD refuses the rest.`, "warning");
          a.said = true;
          throw new Error(refusedText(method as Asked, "rate"));
        }
      }
      if (method === "call") {
        const [kind, name] = String(params.contribution ?? "").split("/");
        const parts = p.parts as unknown as Record<string, { name: string; title: string }[]>;
        const c = (parts[kind] ?? []).find((x) => x.name === name);
        if (!kind || !name || !c) throw new Error(`${p.name} has no contribution ${String(params.contribution)}`);
        const args = params.args && typeof params.args === "object" && !Array.isArray(params.args) ? (params.args as JsonObject) : {};
        a.limits.waiting += 1;
        try {
          const { result: r, proposals, windows } = await api.pluginScreenCall(p.id, kind as PartKind, name, args);
          for (const path of r.saved ?? []) say(`Saved ${path} (${p.name})`);
          for (const w of r.warnings) say(cut(w, MESSAGE_MAX), "warning");
          askProposals(say, proposals); // the user confirms in LBD's dialog, as from a menu
          openAskedWindows(p, windows, latest.current.file); // windows it asked to open (plan 35 §8)
          return { value: r.value, warnings: r.warnings, ...(r.saved ? { saved: r.saved } : {}), ...(r.seed !== undefined ? { seed: r.seed } : {}) };
        } catch (e) {
          if (!(e instanceof ApiError && e.plugin?.failure === "stopped")) say(cut(failureText(p, c, e), MESSAGE_MAX), "error", failureAction(e));
          throw e;
        } finally {
          a.limits.waiting -= 1;
        }
      }
      if (method === "selection") return { files: librarySelection(), file: latest.current.file };
      if (method === "toast") {
        const text = String(params.text ?? "");
        say(cut(pluginToast(p.name, text), MESSAGE_MAX)); // always as the plugin's (review 2 #14)
        return null;
      }
      if (method === "theme") return screenTheme();
      // plan 35 §8: what this screen was opened for, its window's title, the plugin's other windows
      const w = latest.current.inWindow;
      if (method === "context") return { page: latest.current.part.name, for: w?.key ?? null, title: w ? w.title : null, file: latest.current.file };
      if (method === "setTitle") {
        if (!w) throw new Error(`refused: only a window has a title of its own; “${latest.current.part.title}” is a page`);
        const problem = titleProblem(params.text);
        if (problem) throw new Error(problem);
        setWindowTitle(w.id, params.text as string);
        return null;
      }
      if (method === "openWindow") {
        const name = String(params.page ?? "");
        const page = p.parts.pages.find((x) => x.name === name && x.opens === "window");
        if (!page) {
          const have = p.parts.pages.filter((x) => x.opens === "window").map((x) => x.name);
          throw new Error(`refused: ${p.name} has no window page “${name}” (its pages with opens = "window": ${have.join(", ") || "none"})`);
        }
        const problem = keyProblem(params.for) ?? (params.title === undefined ? null : titleProblem(params.title));
        if (problem) throw new Error(problem);
        const done = openWindow(p, page, { key: (params.for as string | null | undefined) ?? null, title: (params.title as string | undefined) ?? "", file: latest.current.file });
        if (done.did === "full") throw new Error(`refused: ${done.text}`);
        return { opened: done.did };
      }
      throw new Error(`lbd.${method} isn't one of LBD's requests (call, selection, toast, theme, context, openWindow, setTitle)`);
    };
    const onPort = (e: MessageEvent) => {
      const port = l.port;
      const m = e.data as { lbd?: number; id?: number; method?: string; params?: JsonObject; event?: string } | null;
      if (!port || l.left || !m || m.lbd !== 1) return;
      if (m.event === "pong") {
        l.pong = true;
        return;
      }
      if (m.event === "press") {
        // a press in the screen never reaches this page: its window comes to the front (the press still works)
        if (latest.current.inWindow) raiseWindow(latest.current.inWindow.id);
        return;
      }
      if (typeof m.id !== "number" || typeof m.method !== "string") return;
      const params = m.params && typeof m.params === "object" ? m.params : {};
      answer(m.method, params).then(
        (result) => !l.left && port.postMessage({ lbd: 1, id: m.id, result }),
        (err: unknown) => !l.left && port.postMessage({ lbd: 1, id: m.id, error: err instanceof Error ? err.message : String(err) }),
      );
    };
    const onHello = (e: MessageEvent) => {
      const win = frame.current?.contentWindow;
      if (!win || e.source !== win || e.origin !== "null") return; // only this screen, sandboxed
      const m = e.data as { lbd?: number; method?: string; proof?: unknown } | null;
      if (!m || m.lbd !== 1 || m.method !== "hello" || l.left) return;
      if (l.port) return leave(); // a second document in the frame
      if (m.proof !== proof) return leave(); // not this opening's own document (review 2 #2)
      const channel = new MessageChannel();
      l.port = channel.port1;
      l.port.onmessage = onPort;
      win.postMessage({ lbd: 1, event: "port" }, "*", [channel.port2]);
      check();
    };
    const iframe = frame.current;
    iframe?.addEventListener("load", onLoad);
    window.addEventListener("message", onHello);
    // the theme changes (Settings, or the system's): the screen hears it
    const observer = new MutationObserver(() => !l.left && l.port?.postMessage({ lbd: 1, event: "theme", data: screenTheme() }));
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => {
      iframe?.removeEventListener("load", onLoad);
      window.removeEventListener("message", onHello);
      observer.disconnect();
      l.port?.close();
    };
  }, []);

  // another file open on the page: the screen hears it (`lbd.on("file", f)`)
  const told = useRef(file);
  useEffect(() => {
    if (told.current === file) return;
    told.current = file;
    if (!link.current.left) link.current.port?.postMessage({ lbd: 1, event: "file", data: file });
  }, [file]);

  if (left)
    return (
      <div className="plugin-screen plugin-screen-closed" role="status">
        <p>{`${plugin.name} left its own screen (it loaded another page in its place), so LBD closed it.`}</p>
        <button onClick={openAgain}>Open again</button>
      </div>
    );
  return (
    <iframe
      ref={frame}
      className="plugin-screen"
      title={`${part.title} (${plugin.name})`}
      src={src}
      sandbox="allow-scripts"
      referrerPolicy="no-referrer"
    />
  );
}

// ---- floating windows: pages with opens = "window" (plan 35 §8) -------------------------------

/** The floating windows open in this browser page. `file`: the file open on the page now (☰ →
 *  Tools opens a window for it); `files`: every file open in this browser page (a copy for a file
 *  closes with it). A copy whose plugin is no longer on, or whose page is no longer a window page,
 *  closes. */
export function PluginWindows({ on, file = null, files = [] }: { on: Plugin[]; file?: string | null; files?: string[] }) {
  const [, redraw] = useState(0);
  const toast = useToast();
  const store = usePlugins();
  useEffect(() => setWindowsContext(toast, file));
  useEffect(() => hearWindows(() => redraw((n) => n + 1)), []);
  // the plugins read (not while their list is being read the first time or can't be read)
  const known = store.revision >= 0 && !store.problem;
  const pageOf = (plugin: string, page: string) => on.find((p) => p.id === plugin)?.parts.pages.find((x) => x.name === page && x.opens === "window");
  useEffect(() => {
    if (known) closeWindowsWhere((c) => !pageOf(c.plugin, c.page));
  });
  // a file closed: its copies close
  const before = useRef<string[]>(files);
  const filesKey = files.join("\n");
  useEffect(() => {
    const gone = new Set(closedFiles(before.current, files));
    before.current = files;
    if (gone.size) closeWindowsWhere((c) => c.file !== null && gone.has(c.file));
  }, [filesKey]); // eslint-disable-line react-hooks/exhaustive-deps
  // kept from before a reload: fitted to the page's manifest now (another `size`: afresh)
  const shown = windowCopies().flatMap((c) => {
    const plugin = on.find((p) => p.id === c.plugin);
    const part = pageOf(c.plugin, c.page);
    if (!plugin || !part) return [];
    const size = sizeOf(part);
    const resizable = part.resizable !== false;
    const fresh = startRect(size, resizable, undefined, [], { w: window.innerWidth, h: window.innerHeight });
    return [{ copy: refitted(c, size, resizable, fresh), was: c, plugin, part, resizable }];
  });
  useEffect(() => {
    for (const s of shown) if (s.copy !== s.was) replaceCopy(s.copy);
  });
  return (
    <>
      {shown.map(({ copy: c, plugin, part, resizable }) => {
        const title = c.title ? `${part.title} · ${c.title}` : part.title;
        return (
          <FloatingWindow
            key={c.id}
            id={c.id}
            className="plugin-window"
            title={title}
            after={<span className="muted small plugin-window-who">{plugin.name}</span>}
            start={c.rect}
            onMoved={(r) => windowMoved(c.id, r)}
            min={WINDOW_MIN}
            resizable={resizable}
            escCloses={false}
            autoFocus={wasRestored(c.id) ? false : "title"}
            raise={raisedAt(c.id)}
            shape={c.shape}
            onShape={(s) => setWindowShape(c.id, s)}
            onClose={() => closeWindow(c.id)}
          >
            <PluginScreen plugin={plugin} part={part} file={c.file} inWindow={{ id: c.id, key: c.key, title: c.title }} />
          </FloatingWindow>
        );
      })}
    </>
  );
}
