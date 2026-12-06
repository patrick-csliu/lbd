// The left and right bars of work pages (plan 30 §3b 3a; the layout appendix, "The two activity
// bars"). Work pages (Library, Explore, Figure, a plugin's work page) have them; settings-like pages
// (Styles, Language modules) don't.
//
// - A bar is a column of icons at the page's edge, as VS Code's activity bar: a click opens that
//   view, a click on the open one closes it; one view open at a time per side. Each icon's tooltip
//   names its view and, for a plugin's, the plugin.
// - The left bar holds LBD's **Files** (on the pages that have it), then the plugins' views for the
//   page, behind a line. The right bar holds plugins' views only. **A bar with no view for the page
//   is hidden**, so without plugins the Library has no bar and no page has the right one.
// - Each view opens *over the page* (float) or *beside it* (push). A plugin's view says what it
//   prefers; LBD's Files prefers beside, unless Settings → Display says over. In a narrow window
//   (below 1280 px, as the Files drawer) every view floats, and the right bar's view always floats.
//   The pin in a view's header switches between the two in a wide window, remembered per view in
//   this browser (Files: the setting itself).
// - A floating view closes when the page beside it is clicked, and with Esc.
//
// App.tsx decides which view is open; this file draws the bars and the views' frame.

import { useEffect, useRef, useState } from "react";
import type { CSSProperties, ReactNode, RefObject } from "react";

import { api } from "./api";
import { Icon } from "./icons";
import { useFocusReturn, useFocusTrap } from "./overlay";
import { useResizable } from "./resizable";
import { CloseButton } from "./ui/buttons";
import type { Plugin } from "./plugins/plugins";

/** Over the page, or beside it. */
export type Place = "float" | "push";

/** One icon of a bar. */
export interface BarItem {
  /** "files", or a plugin's view key (`<plugin id>/<view name>`) */
  id: string;
  title: string;
  /** the plugin a view comes from (its name is in the tooltip) */
  plugin?: Plugin;
  /** a plugin's icon file (manifest `icon`): `kind`/`name` of the contribution that declares it */
  iconOf?: { kind: string; name: string } | null;
  /** LBD's own icon */
  icon?: ReactNode;
}

/** A column of view icons at the page's edge. `open`: the id of the view open (or null). */
export function ActivityBar({ side, items, open, onOpen }: { side: "left" | "right"; items: BarItem[]; open: string | null; onOpen: (id: string | null) => void }) {
  const own = items.filter((b) => !b.plugin);
  const plugins = items.filter((b) => b.plugin);
  const button = (b: BarItem) => (
    <button
      key={b.id}
      className={"activity-item" + (open === b.id ? " active" : "")}
      aria-pressed={open === b.id}
      aria-label={b.title}
      title={b.plugin ? `${b.title} (${b.plugin.name})` : b.title}
      onClick={() => onOpen(open === b.id ? null : b.id)}
    >
      {b.icon ?? <PluginIcon plugin={b.plugin} iconOf={b.iconOf} title={b.title} />}
    </button>
  );
  return (
    <nav className={`activity-bar ${side}`} aria-label={side === "left" ? "Left side bar views" : "Right side bar views"}>
      {own.map(button)}
      {own.length > 0 && plugins.length > 0 && <div className="activity-sep" role="separator" />}
      {plugins.map(button)}
    </nav>
  );
}

/** A plugin's icon (its SVG or PNG, read from its package), or the first letter of the view's title
 * while there is none (or it can't be read). */
export function PluginIcon({ plugin, iconOf, title }: { plugin?: Plugin; iconOf?: { kind: string; name: string } | null; title: string }) {
  const [url, setUrl] = useState<string | null>(null);
  const id = plugin?.id;
  const kind = iconOf?.kind;
  const name = iconOf?.name;
  useEffect(() => {
    if (!id || kind === undefined || name === undefined) return;   // kind "": the plugin's own icon (Settings' list)
    let live = true;
    let made: string | null = null;
    api.pluginIcon(id, kind, name).then(
      (u) => {
        made = u;
        if (live) setUrl(u);
        else URL.revokeObjectURL(u);
      },
      () => undefined, // the letter stays: the icon is only a picture, the tooltip names the view
    );
    return () => {
      live = false;
      if (made) URL.revokeObjectURL(made);
      setUrl(null);
    };
  }, [id, kind, name]);
  if (url) return <img className="activity-icon" src={url} alt="" width={18} height={18} />;
  return <span aria-hidden="true">{title.charAt(0).toUpperCase()}</span>;
}

// ---- where a view opens: over the page or beside it ------------------------------------------------

const PLACES_KEY = "lbd-view-places";

function loadPlaces(): Record<string, Place> {
  try {
    const v = JSON.parse(localStorage.getItem(PLACES_KEY) ?? "{}");
    return v && typeof v === "object" ? (v as Record<string, Place>) : {};
  } catch {
    return {};
  }
}

/** The places chosen with the pin of each plugin view (by its key), remembered in this browser. */
export function useViewPlaces(): [Record<string, Place>, (key: string, place: Place) => void] {
  const [places, setPlaces] = useState(loadPlaces);
  const choose = (key: string, place: Place) =>
    setPlaces((old) => {
      const next = { ...old, [key]: place };
      try {
        localStorage.setItem(PLACES_KEY, JSON.stringify(next));
      } catch {
        /* storage unavailable: kept until the page is reloaded */
      }
      return next;
    });
  return [places, choose];
}

/** The pin of a view's header (wide windows only): beside the page (pressed) or over it. */
export function PinButton({ place, what, onChange }: { place: Place; what: string; onChange: (place: Place) => void }) {
  const beside = place === "push";
  return (
    <button
      type="button"
      className={"pin-button" + (beside ? " pinned" : "")}
      aria-label="Beside the page"
      aria-pressed={beside}
      title={beside ? `${what} is beside the page: click to float it over the page` : `${what} floats over the page: click to keep it beside the page`}
      onClick={() => onChange(beside ? "float" : "push")}
    >
      <Icon name="pin" />
    </button>
  );
}

/** The frame of a plugin's view in a bar: its title and plugin, the pin, Close, the width dragged at
 * its inner edge (remembered per side). Floating, it lies over the page; Esc closes it. */
export function SideView({ side, title, plugin, place, pin, onClose, container, children }: {
  side: "left" | "right";
  title: string;
  plugin?: Plugin;
  place: Place;
  /** the pin, when the view can change its place (a wide window, the left bar) */
  pin?: ReactNode;
  onClose: () => void;
  container: RefObject<HTMLElement | null>;
  children: ReactNode;
}) {
  const ref = useRef<HTMLElement>(null);
  const size = useResizable({ key: `lbd.pluginView.${side}`, initial: side === "left" ? 270 : 300, min: 180, maxShare: 0.5, side, container });
  const floating = place === "float";
  useFocusReturn(ref, floating);
  useFocusTrap(ref, floating);                 // over the page: Tab stays in it, as in the Files drawer (F-1910)
  useEffect(() => {
    if (!floating) return;
    // an Esc a menu inside the view already used doesn't close the view too
    const onKey = (e: globalThis.KeyboardEvent) => e.key === "Escape" && !e.defaultPrevented && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [floating, onClose]);
  return (
    <aside ref={ref} className={`side-bar ${side} ${place}`} aria-label={title} style={{ width: size.width } as CSSProperties}>
      <div className="plugin-view">
        <div className="plugin-view-head">
          <strong>{title}</strong>
          {plugin && <span className="muted small">{plugin.name}</span>}
          <span className="spacer" />
          {pin}
          <CloseButton what={title} onClick={onClose} />
        </div>
        {children}
      </div>
      <div className={`side-bar-handle ${side}`} aria-label={`Width of ${title}`} {...size.handle} />
    </aside>
  );
}

/** Behind a floating view: the page, dimmed as under the Files drawer; a click closes the view. */
export function SideBackdrop({ onClose }: { onClose: () => void }) {
  return <div className="side-backdrop" onClick={onClose} aria-hidden="true" />;
}
