// Settings → General → "Open LBD Viewer in" (plan 40): LBD's own window, a Chrome or Edge window,
// or a browser tab, with the meaning of each and whether this computer has it. The setting is this
// computer's (another computer may have other browsers); it is used from LBD Viewer's next start.

import { useEffect, useId, useState } from "react";
import { api, OpenIn, OpenInState } from "./api";
import { SettingsGroup } from "./settingsUi";
import { useToast } from "./toast";

const WAYS: OpenIn[] = ["window", "browser-window", "tab"];

const MEANING: Record<OpenIn, { name: string; is: string }> = {
  window: {
    name: "LBD's own window",
    is: "A window of its own, with LBD's name and icon, no address bar and no tabs. Starting LBD again brings it to the front.",
  },
  "browser-window": {
    name: "A Chrome or Edge window",
    is: "A window of Chrome, Edge, Chromium or Brave without their address bar and tabs.",
  },
  tab: {
    name: "A browser tab",
    is: "A tab of your default browser, beside your other tabs.",
  },
};

export function OpenInSetting() {
  const toast = useToast();
  const name = useId();
  const [now, setNow] = useState<OpenInState | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    api.openIn().then(setNow, (e) => setProblem((e as Error).message));
  }, []);

  const choose = async (way: OpenIn) => {
    try {
      setNow(await api.setOpenIn(way));
      toast(`LBD Viewer opens in ${MEANING[way].name.replace(/^A /, "a ")} from its next start.`);
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  return (
    <SettingsGroup title="Open LBD Viewer in">
      <fieldset className="folder-kind" data-setting="open_in" aria-label="Open LBD Viewer in">
        <p className="small muted">
          How LBD Viewer shows its pages on this computer. Used from its next start; the pages open now stay as they are. If this computer can't, LBD uses the next way down and
          says why.
        </p>
        {problem && <p className="error-text small">{problem}</p>}
        {now &&
          WAYS.map((w) => {
            const missing = now.available[w];
            return (
              <label key={w} className="check folder-kind-choice">
                <input type="radio" name={name} checked={now.open_in === w} onChange={() => void choose(w)} />
                <span>
                  <strong>{MEANING[w].name}</strong>
                  {w === "window" && <span className="badge accent">recommended</span>}
                  {now.opened_in === w && <span className="badge">this page</span>}
                  <br />
                  {MEANING[w].is}
                  {missing && <span className="muted"> Not on this computer: {missing}.</span>}
                </span>
              </label>
            );
          })}
      </fieldset>
    </SettingsGroup>
  );
}
