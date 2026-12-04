// The viewer's colours: the ⚙ setting "theme" is "system" (follow the operating system), "light"
// or "dark". styles.css has the light colours on :root and the dark ones on
// :root[data-theme="dark"]; this file sets that attribute.
//
// The setting lives on the server (settings.json), so every page and every later session uses it.
// A copy is kept in this browser too, so the page starts in the right colours before the
// server's answer arrives (no white flash in dark mode).
//
// A plugin's colour theme (plan 30, 3c) goes over it: its colours set LBD's colour names (the
// variables of styles.css) on the page, its light ones in light mode, its dark ones in dark mode
// (without dark ones: LBD's own dark colours). Colours only; figures keep theirs.
import type { PluginTheme, Theme } from "./api";

const STORE_KEY = "lbd-theme";
const PLUGIN_STORE_KEY = "lbd-plugin-theme";
const darkQuery = window.matchMedia("(prefers-color-scheme: dark)");
let current: Theme = "light";   // the default (plan 32 item 10) until the setting is known
let plugin: PluginTheme | null = null;
let set: string[] = [];         // the colour names the plugin's theme set on the page now

function show() {
  const dark = current === "dark" || (current === "system" && darkQuery.matches);
  const root = document.documentElement;
  root.dataset.theme = dark ? "dark" : "light";
  for (const name of set) root.style.removeProperty(`--${name}`);
  const colours = plugin ? (dark ? plugin.dark_colors : plugin.colors) : {};
  set = Object.keys(colours);
  for (const [name, value] of Object.entries(colours)) root.style.setProperty(`--${name}`, value);
  if (plugin) root.dataset.pluginTheme = plugin.id;
  else delete root.dataset.pluginTheme;
}

// "System" follows the operating system also when it switches while the page is open.
darkQuery.addEventListener("change", show);

/** Use this theme now, and remember it in this browser for the next page load. */
export function applyTheme(theme: Theme) {
  current = theme;
  show();
  try {
    localStorage.setItem(STORE_KEY, theme);
  } catch {
    /* storage unavailable: the next load starts light until the server answers */
  }
}

/** A plugin's colours over the theme (null: LBD's own), remembered in this browser too. */
export function applyPluginTheme(theme: PluginTheme | null) {
  plugin = theme;
  show();
  try {
    if (theme) localStorage.setItem(PLUGIN_STORE_KEY, JSON.stringify(theme));
    else localStorage.removeItem(PLUGIN_STORE_KEY);
  } catch {
    /* storage unavailable: LBD's own colours until the server answers */
  }
}

/** Before the first render: the theme this browser used last (else light, the default). */
export function applyStoredTheme() {
  let stored: string | null = null;
  try {
    stored = localStorage.getItem(STORE_KEY);
  } catch {
    /* storage unavailable */
  }
  current = stored === "system" || stored === "dark" ? stored : "light";   // nothing stored: the default, light
  try {
    const p = JSON.parse(localStorage.getItem(PLUGIN_STORE_KEY) ?? "null") as PluginTheme | null;
    plugin = p && typeof p === "object" && p.colors && p.dark_colors ? p : null;
  } catch {
    plugin = null;
  }
  show();
}
