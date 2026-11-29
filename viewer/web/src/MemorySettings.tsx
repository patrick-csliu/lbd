// The "Memory for data" settings (plan 6d, server: memory.py, config.MEMORY_DEFAULTS): how much
// memory LBD leaves free for the rest of the computer, and an optional most it may use. A value
// that fits in the memory available loads whole; a bigger one is read by part. (Summaries of large
// data are made each time a file opens and deleted when it closes, 20.19: nothing to set.)

import { useEffect, useState } from "react";
import { api, AppState, MemorySettings as Settings } from "./api";
import { useToast } from "./toast";
import { Setting, SettingsGroup } from "./settingsUi";

/** A number of GB typed in a box: "" means automatic / no maximum. */
function parseGb(text: string): number | null | undefined {
  const t = text.trim();
  if (t === "") return null;
  const x = Number(t);
  return Number.isFinite(x) && x >= 0 ? x : undefined;
}

export function MemorySettings({ settings, onSettings }: { settings: Settings; onSettings: (s: AppState) => void }) {
  const toast = useToast();
  const [reserve, setReserve] = useState(settings.reserve_gb === null ? "" : String(settings.reserve_gb));
  const [maximum, setMaximum] = useState(settings.maximum_gb === null ? "" : String(settings.maximum_gb));
  useEffect(() => setReserve(settings.reserve_gb === null ? "" : String(settings.reserve_gb)), [settings.reserve_gb]);
  useEffect(() => setMaximum(settings.maximum_gb === null ? "" : String(settings.maximum_gb)), [settings.maximum_gb]);

  const put = async (key: keyof Settings, value: number | null) => {
    try {
      onSettings(await api.setMemory({ [key]: value }));
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };
  const save = (key: keyof Settings, text: string, empty: number | null) => {
    const parsed = parseGb(text);
    if (parsed === undefined) {
      toast("Type a number of GB (or leave it empty).", "error");
      return;
    }
    const value = parsed === null ? empty : parsed;
    if (settings[key] === value) return;
    void put(key, value);
  };

  // risky limits: said under the field, the value can still be kept (18.7)
  const gb = (t: string) => (parseGb(t) ?? null);
  const reserveNote = gb(reserve) !== null && gb(reserve)! < 1 && gb(reserve)! > 0
    ? "Less than 1 GB left free: the computer may slow down while LBD reads a large file."
    : null;
  const maximumNote = gb(maximum) !== null && settings.total_gb !== null && gb(maximum)! > settings.total_gb
    ? `More than this computer has (${settings.total_gb} GB): reading a large file may freeze it while the system moves programs to disk.`
    : gb(maximum) !== null && gb(maximum)! > 0 && gb(maximum)! < 0.5
      ? "Very little: large files are read part by part and slowly."
      : null;

  const number = (key: "reserve_gb" | "maximum_gb", text: string, set: (v: string) => void, label: string, placeholder: string | undefined, empty: number | null) => (
    <span className="settings-number-unit">
      <input
        className="settings-number"
        aria-label={label}
        placeholder={placeholder}
        value={text}
        onChange={(e) => set(e.target.value)}
        onBlur={() => save(key, text, empty)}
        onKeyDown={(e) => e.key === "Enter" && save(key, text, empty)}
      />
      <span className="unit">GB</span>
    </span>
  );
  return (
    <>
      <dl className="settings-facts">
        <dt>This computer</dt>
        <dd>{settings.total_gb !== null ? `${settings.total_gb} GB` : "not known"}</dd>
        {settings.room_gb !== null && (
          <>
            <dt>Available to LBD now</dt>
            <dd>{settings.room_gb} GB</dd>
          </>
        )}
      </dl>
      <p className="settings-intro">A value that fits in the memory available is read whole; a bigger one is read by part, only what is shown.</p>
      <SettingsGroup title="Limits">
        <Setting id="memory.reserve_gb" name="Leave free" help="For the rest of the computer. Empty: 0, the viewer uses what the computer reports as available (the system makes room by moving idle programs to disk). Data under 64 MB is always read whole.">
          {number("reserve_gb", reserve, setReserve, "Memory to leave free, in GB", "0", null)}
          {reserveNote && <span className="small export-warning settings-note" role="note">{reserveNote}</span>}
        </Setting>
        <Setting id="memory.maximum_gb" name="Use at most" help="Empty: no limit. Reading something larger than the free memory then asks first; with a limit, more than it is refused.">
          {number("maximum_gb", maximum, setMaximum, "Most memory to use, in GB", "no limit", null)}
          {maximumNote && <span className="small export-warning settings-note" role="note">{maximumNote}</span>}
        </Setting>
      </SettingsGroup>
    </>
  );
}
