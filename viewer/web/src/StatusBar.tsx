// The status bar at the bottom of every page (plan 30 §3b, §3d.3): **≣ Output** at its left end,
// with the count of new warnings and errors in LBD's log, then **Jobs** while there is long work
// (JobsButton.tsx), then the plugins' status items (from their manifests, while they are on; a
// click opens an item's box, plan 35 §18). The bar is app chrome: its texts aren't selectable.

import { JobsButton } from "./JobsButton";
import { OutputButton, OutputPanel } from "./OutputPanel";
import { PluginStatusItems } from "./plugins/PluginParts";
import type { StatusActions } from "./plugins/PluginParts";

export function StatusBar(props: StatusActions) {
  return (
    <footer className="status-bar">
      <OutputPanel />
      <OutputButton />
      <JobsButton />
      <PluginStatusItems {...props} />
    </footer>
  );
}
