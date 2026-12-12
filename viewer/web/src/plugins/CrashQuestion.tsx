// The crash question (plan 30, the user's choice B5; plan 30d, 2b): when a plugin's process ends
// unexpectedly or a call goes over its time limit, the server asks every page "<plugin> stopped
// working": keep it on, or turn it off, with **Don't ask again for this plugin** (undone in Settings
// → Plugins, where its crashes are still counted). The question comes by the long poll
// ("plugin_crashed", plugin_host.CrashQuestion.page()); answered in one browser tab, it leaves the
// others ("plugin_crash_answered"). Closed without an answer (Esc), the plugin stays on and the
// question is asked again at its next crash.

import { useEffect, useRef, useState, useSyncExternalStore } from "react";

import { api, ApiError } from "../api";
import { useFocusReturn } from "../overlay";
import { showInOutput } from "../OutputPanel";
import { useToast } from "../toast";
import { openSettingsAt, pluginSection } from "../SettingsDialog";
import { pluginsChanged } from "./plugins";

/** One question, as the server sends it. */
export interface CrashAsk {
  question: number;
  plugin: string;
  name: string;
  version: string;
  /** "<name> stopped working" */
  text: string;
  /** what happened (the crash's message) */
  what: string;
  /** its crashes so far */
  count: number;
}

let asked: CrashAsk[] = [];
const listeners = new Set<() => void>();
const tell = () => listeners.forEach((f) => f());

/** The server asked (the long poll's "plugin_crashed"); a newer question about the same plugin replaces it. */
export function crashAsked(q: CrashAsk) {
  asked = [...asked.filter((x) => x.plugin !== q.plugin && x.question !== q.question), q];
  tell();
  pluginsChanged(); // its crash count
}

/** Answered (here or in another browser tab): the question goes. */
export function crashAnswered(question: number) {
  asked = asked.filter((x) => x.question !== question);
  tell();
  pluginsChanged(); // muted, or off
}

function useAsked(): CrashAsk[] {
  return useSyncExternalStore(
    (f) => {
      listeners.add(f);
      return () => listeners.delete(f);
    },
    () => asked,
  );
}

/** The first question waiting, as a dialog (one at a time). */
export function CrashQuestions() {
  const all = useAsked();
  const q = all[0];
  return q ? <CrashDialog key={q.question} q={q} /> : null;
}

function CrashDialog({ q }: { q: CrashAsk }) {
  const ref = useRef<HTMLDialogElement>(null);
  useFocusReturn(ref);
  const toast = useToast();
  const [mute, setMute] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  const answer = async (keepOn: boolean) => {
    setBusy(true);
    try {
      await api.answerPluginCrash(q.plugin, q.question, keepOn, mute);
      toast(keepOn ? `${q.name} stays on${mute ? "; LBD won't ask again when it stops (Settings → Plugins can undo that)" : ""}.` : `${q.name} was turned off.`);
      crashAnswered(q.question);
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) crashAnswered(q.question); // answered in another tab
      else {
        setProblem(`Not answered: ${e instanceof Error ? e.message : String(e)}`);
        setBusy(false);
      }
    }
  };
  // closed without an answer: it stays on, and is asked about again at its next crash
  const later = () => {
    asked = asked.filter((x) => x.question !== q.question);
    tell();
  };
  return (
    <dialog
      ref={ref}
      className="confirm-dialog crash-question"
      aria-labelledby="crash-title"
      onCancel={(e) => {
        e.preventDefault();
        later();
      }}
    >
      <h3 id="crash-title">{q.text}</h3>
      <p className="crash-what">{q.what.charAt(0).toUpperCase() + q.what.slice(1)}</p>
      <p className="small">
        {q.name} {q.version} has stopped working {q.count === 1 ? "once" : `${q.count} times`}. Keep it on (it starts again at its next use), or turn it off: its parts
        leave every page until you turn it on in{" "}
        <button
          className="link small"
          onClick={() => {
            openSettingsAt(pluginSection(q.plugin));
            later();
          }}
          title={`${q.name}'s page in Settings: on or off, Check, Report and its settings`}
        >
          Settings → {q.name}
        </button>
        .{" "}
        <button
          className="link small"
          onClick={() => {
            showInOutput(q.plugin, null);
            later();
          }}
          title="Its log, in the Output panel"
        >
          Show in Output
        </button>
      </p>
      <label className="check small">
        <input type="checkbox" checked={mute} onChange={(e) => setMute(e.target.checked)} /> Don't ask again for this plugin
      </label>
      {problem && <p className="dialog-error">{problem}</p>}
      <div className="dialog-buttons">
        <button onClick={() => void answer(false)} disabled={busy}>
          Turn it off
        </button>
        <button className="primary" onClick={() => void answer(true)} disabled={busy} autoFocus>
          Keep it on
        </button>
      </div>
    </dialog>
  );
}
