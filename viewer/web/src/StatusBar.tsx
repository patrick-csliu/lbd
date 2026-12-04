// The status bar at the bottom of every page (plan 30 §3b, §3d.3): **≣ Output** at its left end,
// with the count of new warnings and errors in LBD's log. Jobs come with plan 30 step 0d, plugin
// items with the plugin phases (the layout experiment's stand-ins show while the demo plugin is on).

import { OutputButton, OutputPanel } from "./OutputPanel";
import { PluginStatusItems } from "./plugins/PluginParts";

export function StatusBar() {
  return (
    <footer className="status-bar">
      <OutputPanel />
      <OutputButton />
      <PluginStatusItems />
    </footer>
  );
}
