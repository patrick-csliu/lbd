import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { initToken } from "./api";
import App from "./App";
import { ConvertDialogs } from "./plugins/ConvertDialog";
import { PluginParametersDialog } from "./plugins/ParametersDialog";
import { PluginProposalDialog } from "./plugins/ProposalDialog";
import { applyStoredTheme } from "./theme";
import "./styles.css";

initToken();
applyStoredTheme(); // before the first render: no white flash in dark mode

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
    {/* a plugin's parameters, asked before it runs (plan 30d): one form for every place */}
    <PluginParametersDialog />
    {/* what a plugin handed back to write into a file, asked before LBD writes it (plan 30e, 3d) */}
    <PluginProposalDialog />
    {/* Convert to .lbd… (plan 30e): one dialog for the menus and the Library's note */}
    <ConvertDialogs />
  </StrictMode>,
);
