// The file's side panel (plan 29, items 10c and 8): one panel on Explore and Figure, the same in
// everything. It sits at the right of its page area when the area is wide, at the bottom when it
// is narrow (one rule, `SIDE_FROM`); it has tabs (About, Values & axes, … each page passes its
// own), one button to open and close it, Escape to close it, and one resize handle at its inner
// edge (drag; double-click: the default size; the arrow keys). Closed, it is a slim bar along its
// edge with the same button and its tabs, so a tab opens it on that tab. Each page remembers its
// own state in this browser: open or closed, the tab shown, the width (right) and height (bottom).
// Plugins add tabs after the page's own (plan 30d, A14): a page names itself (`plugins`), and each
// plugin that is on and declares a tab for that page gets one, about the open file.

import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent, ReactNode } from "react";
import { usePanelTabs } from "../plugins/PluginParts";
import { useResizable } from "../resizable";
import "./ui.css";

/** A page area at least this wide (CSS px) has the panel at its right; a narrower one at its bottom.
 *  Measured without the left bar's strip (`leftBarWidth`): the panel moves at the same window width
 *  as without it (plan 30h, review-today F1), and as the CSS width rules (styles.css, `@container ex`
 *  and `figure`), which count only the left bar too (plan 32 item 1 ties them; recheck N6). */
export const SIDE_FROM = 1100;

/** The width of the left activity bar beside a work page (plugins.css `--left-bar` on .work-frame):
 *  0 outside one. A plugin's right bar isn't counted, as in the CSS width rules (recheck N6). */
export function leftBarWidth(el: HTMLElement): number {
  const frame = el.closest(".work-frame");
  if (!frame) return 0;
  return parseFloat(getComputedStyle(frame).getPropertyValue("--left-bar")) || 0;
}
/** At the bottom, an area shorter than this starts with the panel folded, so the plots keep their
 * room (a laptop at 125 %); the button or a tab opens it all the same. */
export const SHORT_BELOW = 480;

export type PanelPlace = "side" | "bottom";

export interface PanelTab {
  id: string;
  label: string;
  /** drawn only while the tab is shown */
  content: () => ReactNode;
  /** the width it needs beside the page (px): the panel opens so wide on this tab until you drag it */
  room?: number;
}

export interface SidePanelState {
  /** open as remembered (a short area may still show it folded: `SidePanel` decides) */
  open: boolean;
  tab: string;
  setOpen: (open: boolean) => void;
  /** open the panel on this tab */
  show: (tab: string) => void;
  /** a request to open it now, also where a short area folds it (counted, so each one opens) */
  asked: number;
}

function read(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function write(key: string, value: string) {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* not remembered: it starts as at first next time */
  }
}

/** The page a panel is on, and its open file: the plugins' tabs for that page are about it. */
export interface PanelPlugins {
  page: "explore" | "figure";
  path: string;
}

/** The id of a plugin's tab (`plugin:<plugin id>/<tab name>`): remembered as the page's own are. */
const isPluginTab = (t: string) => t.startsWith("plugin:");

/**
 * One page's panel state, remembered in this browser under `key` (`<key>-open`, `<key>-tab`):
 * open or closed at first as `openFirst` says, on `firstTab` the very first time. With `page`,
 * the plugins' tabs for that page count as its tabs (a plugin's tab shown last time is shown
 * again once its plugin is read; a plugin turned off: `firstTab`).
 */
export function useSidePanel(
  key: string,
  { openFirst, firstTab, tabs: own, page }: { openFirst: boolean; firstTab: string; tabs: string[]; page?: PanelPlugins["page"] },
): SidePanelState {
  const plugin = usePanelTabs(page ?? "explore", "").map((t) => t.id);
  const tabs = page ? [...own, ...plugin] : own;
  const [open, setOpenState] = useState(() => {
    const o = read(`${key}-open`);
    return o === null ? openFirst : o === "yes";
  });
  const [tab, setTabState] = useState(() => {
    const t = read(`${key}-tab`);
    return t && (tabs.includes(t) || (page && isPluginTab(t))) ? t : firstTab;
  });
  const [asked, setAsked] = useState(0);
  const setOpen = (o: boolean) => {
    setOpenState(o);
    write(`${key}-open`, o ? "yes" : "no");
    if (o) setAsked((n) => n + 1);
  };
  const show = (t: string) => {
    setTabState(t);
    write(`${key}-tab`, t);
    setOpen(true);
  };
  return { open, tab: tabs.includes(tab) ? tab : firstTab, setOpen, show, asked };
}

/** Where the panel goes in `area` (right or bottom, by its width), and whether the area is short. */
export function usePanelPlace(area: HTMLElement | null): { place: PanelPlace; short: boolean } {
  const [box, setBox] = useState({ w: 0, h: 0 });
  useEffect(() => {
    const el = area;
    if (!el) return;
    const measure = () => {
      const w = el.clientWidth + leftBarWidth(el);         // as wide as without the left bar's strip
      setBox((b) => (b.w === w && b.h === el.clientHeight ? b : { w, h: el.clientHeight }));
    };
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    measure();
    return () => ro.disconnect();
  }, [area]);
  const place: PanelPlace = box.w === 0 || box.w >= SIDE_FROM ? "side" : "bottom";        // (box.w 0: not measured yet)
  return { place, short: place === "bottom" && box.h > 0 && box.h < SHORT_BELOW };
}

export function SidePanel({
  name,
  storageKey,
  state,
  place,
  short: shortArea,
  keep = 0,
  tabs: own,
  plugins,
  area,
  width = 320,
  height = 240,
  className = "",
}: {
  /** what the panel is called in its buttons and to screen readers: "the Inspector" */
  name: string;
  /** the page's key (the sizes: `<key>-w`, `<key>-h`) */
  storageKey: string;
  state: SidePanelState;
  place: PanelPlace;
  short: boolean;
  /** the height the rest of the area needs (px): at the bottom, a panel that leaves less starts
   *  folded, as in a short area */
  keep?: number;
  tabs: PanelTab[];
  /** the page and its open file: the plugins' tabs for the page come after `tabs` (plan 30d) */
  plugins?: PanelPlugins;
  /** the page area it is in: its size bounds the panel's */
  area: HTMLElement | null;
  /** the default width (right) and height (bottom) */
  width?: number;
  height?: number;
  className?: string;
}) {
  const pluginTabs = usePanelTabs(plugins?.page ?? "explore", plugins?.path ?? "");
  const tabs: PanelTab[] = plugins ? [...own, ...pluginTabs] : own;
  const side = place === "side";
  const areaRef = useRef(area);
  areaRef.current = area;
  // The width the widest tab needs (an analysis tab: Fit), whichever tab is shown: switching tabs
  // never narrows or widens the plot beside it, which also had to be drawn again each time (plan 41).
  const room = Math.max(0, ...tabs.map((t) => t.room ?? 0));
  const wide = useResizable({ key: `${storageKey}-w`, initial: () => Math.max(width, Math.min(room, 0.3 * (area?.clientWidth ?? 0))), min: 220, maxShare: 0.5, maxOfContainer: true, side: "right", container: areaRef, resetOnDoubleClick: true });
  const tall = useResizable({ key: `${storageKey}-h`, initial: height, min: 100, maxShare: 0.65, maxOfContainer: true, side: "bottom", container: areaRef, resetOnDoubleClick: true });
  const size = side ? wide : tall;

  // an area too short for it and the rest folds it until it is asked for (the button, a tab, the
  // head's ⓘ, its size dragged), and again once the area is tall enough and short again
  // (a height chosen by hand says how much it may take: then only a short area folds it)
  const short = shortArea || (!side && !tall.chosen && !!area && area.clientHeight > 0 && area.clientHeight - tall.width < keep);
  const [anyway, setAnyway] = useState(false);
  const lastAsked = useRef(state.asked);
  useEffect(() => {
    if (state.asked !== lastAsked.current && short) setAnyway(true);
    lastAsked.current = state.asked;
  }, [state.asked, short]);
  useEffect(() => {
    if (!short) setAnyway(false);
  }, [short]);
  const shown = state.open && (!short || anyway);

  // the focus goes back to the button when the panel is closed from inside it
  const toggleRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLElement>(null);
  const close = () => {
    const inside = panelRef.current?.contains(document.activeElement);
    if (short && state.open) setAnyway(false);
    else state.setOpen(false);
    if (inside) window.setTimeout(() => toggleRef.current?.focus(), 0);
  };
  const toggle = () => (shown ? close() : state.show(state.tab));

  const label = `${name.charAt(0).toUpperCase()}${name.slice(1)}`;
  const current = tabs.find((t) => t.id === state.tab) ?? tabs[0];
  const tabKeys = (e: KeyboardEvent) => {
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
    if (!step) return;
    e.preventDefault();
    const i = tabs.findIndex((t) => t.id === current.id);
    const next = tabs[(i + step + tabs.length) % tabs.length];
    state.show(next.id);
    window.setTimeout(() => panelRef.current?.querySelector<HTMLElement>(`[role=tab][data-tab="${next.id}"]`)?.focus(), 0);
  };

  return (
    <aside
      ref={panelRef}
      className={`side-panel ${place} ${shown ? "open" : "closed"} ${className}`}
      aria-label={label}
      style={shown ? (side ? { width: size.width } : { height: size.width }) : undefined}
      onKeyDown={(e) => {
        if (e.key === "Escape" && shown && !e.defaultPrevented) {
          e.stopPropagation();
          close();
        }
      }}
    >
      {shown && (
        <div
          className="side-panel-resize"
          aria-label={`${side ? "Width" : "Height"} of ${name}`}
          title="Drag to change the size · Double-click: the default · Arrow keys"
          {...size.handle}
          onPointerDownCapture={() => setAnyway(true)} // a size chosen now is kept, however little it leaves
          onKeyDownCapture={() => setAnyway(true)}
        />
      )}
      <div className="side-panel-head">
        <div className="side-panel-tabs" role="tablist" aria-label={label} onKeyDown={tabKeys}>
          {tabs.map((t) => (
            <button
              key={t.id}
              role="tab"
              data-tab={t.id}
              aria-selected={shown && t.id === current.id}
              tabIndex={t.id === current.id ? 0 : -1}
              className={t.id === current.id ? "on" : ""}
              onClick={() => state.show(t.id)}
            >
              {t.label}
            </button>
          ))}
        </div>
        {state.open && !shown && <span className="side-panel-folded muted small">folded: too little room</span>}
        <button
          ref={toggleRef}
          className="side-panel-toggle"
          aria-expanded={shown}
          aria-label={shown ? `Hide ${name}` : `Show ${name}`}
          title={
            shown
              ? `Hide ${name} (Esc)`
              : short && state.open
                ? `Folded, so the plots keep their room. Click to open ${name} anyway`
                : `Show ${name}: ${tabs.map((t) => t.label).join(", ")}`
          }
          onClick={toggle}
        >
          <span aria-hidden="true">{side ? (shown ? "›" : "‹") : shown ? "▾" : "▴"}</span>
        </button>
      </div>
      {shown && (
        // focusable, so a click in it takes the focus (Esc closes) and the keys scroll it
        <div className="side-panel-body" role="tabpanel" aria-label={current.label} tabIndex={0}>
          {current.content()}
        </div>
      )}
    </aside>
  );
}
