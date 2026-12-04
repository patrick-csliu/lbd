// The status bar at the bottom of every page (plan 30 §3b, §3d.3): **≣ Output** at its left end,
// with the count of new warnings and errors in LBD's log, then **Jobs** while there is long work
// (JobsButton.tsx), then the plugins' status items (from their manifests, while they are on).

import { JobsButton } from "./JobsButton";
import { OutputButton, OutputPanel } from "./OutputPanel";
import { PluginStatusItems } from "./plugins/PluginParts";

export function StatusBar() {
  return (
    <footer className="status-bar">
      <OutputPanel />
      <OutputButton />
      <JobsButton />
      <PluginStatusItems />
    </footer>
  );
}
