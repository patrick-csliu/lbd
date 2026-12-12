// The "Display" settings (plan 22, 22.11): calibrate "100% (print size)" for this screen. A bar
// is matched against a card or measured with a ruler; Save keeps this screen's physical pixels per
// mm in the viewer's settings (config.DISPLAY_DEFAULTS), so every browser on this computer shares
// it (printScale.ts uses it). The size the system reports for the screen is offered as the bar's
// starting length, never saved without the check. A screen not calibrated has the automatic
// approximate value kept when it was first seen (28.19, printScale.ts); Reset removes either, and
// a screen without a value gets the approximate one again at once.

import { Problem } from "./ui/messages";
import { useEffect, useState } from "react";
import { api, AppState, ScreenSize } from "./api";
import type { FilesView } from "./api";
import { APPROX_PX_PER_MM, calibration, CARD_MM, currentScreenKey, physicalPxPerMm, printLabel, usePrintScale, validPhysical } from "./printScale";
import type { TabNames } from "./fileName";
import { Segmented, Setting, SettingsGroup } from "./settingsUi";
import { useToast } from "./toast";

/** The bar's lengths the slider allows, in CSS px. */
const BAR_MIN = 120, BAR_MAX = 640;

/** "Tab names" (28.27): what the Explore and Figure pages' file tabs show, for every browser tab. */
function TabNamesSetting({ value, onSettings }: { value: TabNames; onSettings: (s: AppState) => void }) {
  const toast = useToast();
  const choose = async (names: TabNames) => {
    try {
      onSettings(await api.setDisplay({ tab_names: names }));
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };
  return (
    <Setting
      id="display.tab_names"
      name="Tab names"
      help="What the file tabs of Explore and the Figure page show; the other name is in the tab's tooltip. A file without a title shows its file name, and two open files with the same title show their file names too."
    >
      <Segmented<TabNames> name="tab-names" label="Tab names" value={value} onChange={choose} options={[["title", "Title"], ["file_name", "File name"]]} />
    </Setting>
  );
}

/** "Files view" (plan 30 §3b 3a.7): in a wide window, the Files view of Explore and Figure lies
 * beside the page (as before) or over it; the pin in its header changes this setting too. */
function FilesViewSetting({ value, onSettings }: { value: FilesView; onSettings: (s: AppState) => void }) {
  const toast = useToast();
  const choose = async (where: FilesView) => {
    try {
      onSettings(await api.setDisplay({ files_view: where }));
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };
  return (
    <Setting
      id="display.files_view"
      name="Files view"
      help="Where the Files sidebar (Explore, Figure and plugins' pages with files) opens in a window 1280 pixels wide or more: beside the page, which makes room for it, or over the page, which keeps its place and closes it again when you click the page. A narrower window always shows it over the page. The pin in its header changes this too."
    >
      <Segmented<FilesView> name="files-view" label="Files view" value={value} onChange={choose} options={[["beside", "Beside the page"], ["over", "Over the page"]]} />
    </Setting>
  );
}

export function DisplaySettings({ tabNames, filesView, onSettings }: { tabNames: TabNames; filesView: FilesView; onSettings: (s: AppState) => void }) {
  const toast = useToast();
  const scale = usePrintScale();
  const [system, setSystem] = useState<ScreenSize | null | undefined>(undefined); // undefined: still asking
  // the bar: a card's width at the current scale; the system's guess for a screen not calibrated yet
  const [bar, setBar] = useState(() => Math.round(CARD_MM * scale.pxPerMm));
  const [touched, setTouched] = useState(false);
  const [measured, setMeasured] = useState(String(CARD_MM));
  useEffect(() => {
    let live = true;
    api
      .screen()
      .then((s) => live && setSystem(s))
      .catch(() => live && setSystem(null)); // only a starting value: without it the bar starts at 96 dpi
    return () => {
      live = false;
    };
  }, []);
  // the system's size: the bar's starting length when this screen has no calibration and the bar
  // wasn't moved (CSS px per mm = the screen's width in CSS px ÷ its width in mm). The system says
  // its primary monitor's size: offered only when its pixels are this screen's (F-710)
  const dpr = window.devicePixelRatio || 1;
  const isThisScreen =
    !!system && typeof system.width_px === "number" && (Math.abs(screen.width * dpr - system.width_px) <= 2 || Math.abs(screen.width - system.width_px) <= 2);
  const guess = system && isThisScreen ? screen.width / system.width_mm : null;
  useEffect(() => {
    if (touched) return;
    const perMm = scale.calibrated ? scale.pxPerMm : guess ?? (scale.kept ? scale.pxPerMm : APPROX_PX_PER_MM);
    setBar(Math.min(BAR_MAX, Math.max(BAR_MIN, Math.round(CARD_MM * perMm))));
  }, [scale.calibrated, scale.kept, scale.pxPerMm, guess, touched]);

  const mm = Number(measured.replace(",", "."));
  const mmOk = Number.isFinite(mm) && mm > 0;
  const physical = mmOk ? physicalPxPerMm(bar, mm, window.devicePixelRatio || 1) : NaN;
  const physicalOk = validPhysical(physical);
  const save = async () => {
    try {
      // kept under this screen's key with its physical size: found again after a display-scaling change (F-705)
      onSettings(await api.setDisplay({ screens: { [currentScreenKey()]: calibration(physical, scale.physical) } }));
      setTouched(false);
      toast(`This screen is calibrated: ${printLabel(true)} is now its real size.`);
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };
  const forget = async () => {
    try {
      onSettings(await api.setDisplay({ screens: { [scale.key]: null } }));
      setTouched(false);
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };
  const move = (px: number) => {
    setTouched(true);
    setBar(Math.min(BAR_MAX, Math.max(BAR_MIN, Math.round(px))));
  };
  return (
    <>
      <p className="settings-intro">
        A browser can't know how big its screen is, so 100 % of a figure (the Figure page's Zoom, the Styles page's Real size) is only approximate
        (about 96 pixels per inch) until this screen is calibrated once. Either way the browser's zoom and a change of the system's display
        scaling are taken into account by themselves (both changed at once need a new calibration).
      </p>
      <p className="settings-intro">
        Without a calibration, the size is kept from the first time the viewer saw this screen. If the browser was zoomed then, every size is off
        by that zoom until the screen is calibrated, or reset here at the browser's 100 % zoom.
      </p>
      <SettingsGroup title="Print size">
        <Setting
          id="display.calibration"
          name="This screen"
          help={
            scale.calibrated
              ? `Calibrated: ${printLabel(true)} (${scale.pxPerMm.toFixed(2)} pixels per mm at this zoom). Each screen is kept by its size (${scale.key.replace("x", " × ")}).`
              : `Not calibrated: about 96 dpi, ${printLabel(false)}. Each screen is kept by its size (${scale.key.replace("x", " × ")}).`
          }
        >
          <span className={scale.calibrated ? "calibration-state ok" : "calibration-state"}>{printLabel(scale.calibrated)}</span>
        </Setting>
        <div className="calibration" data-setting="display.bar">
          <p className="small">
            Hold a card (bank or ID card, {CARD_MM} mm wide) against the bar and make the bar as long as the card; or measure the bar with a ruler and
            type its length.
          </p>
          {system && isThisScreen && !scale.calibrated && (
            <p className="small muted calibration-system">
              Your screen says it is {Math.round(system.width_mm)} mm wide; the bar starts from that. Check it with a card: some screens say a wrong size.
            </p>
          )}
          <div className="calibration-bar" style={{ width: bar }} role="img" aria-label={`Calibration bar, ${bar} pixels long`} data-css-px={bar} />
          <div className="calibration-controls">
            <button onClick={() => move(bar - 1)} aria-label="Shorter by one pixel" title="Shorter by one pixel">
              −
            </button>
            <input type="range" min={BAR_MIN} max={BAR_MAX} value={bar} onChange={(e) => move(Number(e.target.value))} aria-label="Length of the bar" />
            <button onClick={() => move(bar + 1)} aria-label="Longer by one pixel" title="Longer by one pixel">
              +
            </button>
            <label className="calibration-mm">
              The bar is
              <input type="text" inputMode="decimal" value={measured} onChange={(e) => setMeasured(e.target.value)} aria-label="Measured length of the bar in mm" size={6} />
              mm long
            </label>
          </div>
          {!mmOk && <Problem inline>Type the bar's length in mm, a number above 0.</Problem>}
          {mmOk && !physicalOk && <Problem inline>That gives {physical.toFixed(2)} pixels per mm, which no screen has: check the length.</Problem>}
          <div className="calibration-actions">
            <button className="primary" onClick={save} disabled={!physicalOk}>
              Save for this screen
            </button>
            <button
              onClick={forget}
              disabled={!scale.kept}
              title={
                scale.calibrated
                  ? "Back to the approximate 96 pixels per inch on this screen"
                  : scale.kept
                    ? "Keep the approximate 96 pixels per inch again, at the browser's zoom now"
                    : "This screen isn't calibrated"
              }
            >
              Reset
            </button>
          </div>
        </div>
      </SettingsGroup>
      <SettingsGroup title="File tabs">
        <TabNamesSetting value={tabNames} onSettings={onSettings} />
      </SettingsGroup>
      <SettingsGroup title="Side bars">
        <FilesViewSetting value={filesView} onSettings={onSettings} />
      </SettingsGroup>
    </>
  );
}
