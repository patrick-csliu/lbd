import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { initToken } from "./api";
import App from "./App";
import { PluginParametersDialog } from "./plugins/ParametersDialog";
import { applyStoredTheme } from "./theme";
import "./styles.css";

initToken();
applyStoredTheme(); // before the first render: no white flash in dark mode

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
    {/* a plugin's parameters, asked before it runs (plan 30d): one form for every place */}
    <PluginParametersDialog />
  </StrictMode>,
);
