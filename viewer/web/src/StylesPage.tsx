// The Styles page (plan 20.21, rewritten around the shared StyleForm): presets on the left, the
// form in the middle (each setting saying whether this preset sets it or takes LBD's built-in
// value), a preview on the right (a built-in sample figure, or the Figure page's file alone or
// with its own changes, plan 21.4; on top when narrow, 21.3), and the
// preset's actions above. Presets are for figures (the Figure page, exports, lbd.plot): Explore
// and the Library's previews never use them.
//
// The page never loses work silently (A5): another preset, + New or leaving the page ask first;
// a save from an outdated copy (another tab or program saved meanwhile) is refused with a choice;
// settings this LBD doesn't know are kept on save (the server keeps them).

import { ChangeEvent, CSSProperties, MutableRefObject, useCallback, useEffect, useMemo, useRef, useState } from "react";

import { api, ApiError, baseName, JsonObject, StyleEntry, StyleSample } from "./api";
import type { OlderStyle, Places, PlotSpec } from "./api";
import { HelpLink } from "./help";
import { JsonWindow, useEditorWords, useStyleCatalogue } from "./JsonWindow";
import { ConfirmDialog, ConfirmRequest } from "./menu";
import { countSettings, StyleForm, TargetLine } from "./StyleForm";
import { presetShown } from "./StyleCommon";
import { PREVIEW_PARTS, viewParts, viewWithParts, withParts } from "./previewParts";
import type { ViewPart } from "./previewParts";
import { usePlugins } from "./plugins/plugins";
import { FoldMark } from "./ui/Fold";
import { newPresetNameProblem } from "./styleNames";
import { askedStyleFiles, clearAskedStyleFiles, StyleUsersWindow } from "./StyleUsers";
import { useJobs } from "./JobsButton";
import { useToast } from "./toast";
import { Note, Problem, Warning } from "./ui/messages";
import { useMedia } from "./useMedia";
import { openCalibration, printLabel, usePrintScale } from "./printScale";
import { deepMerge } from "./util";

interface Props {
  previewPath: string | null;
  onChanged: () => void | Promise<void>;
  /** Counts style changes made anywhere (this tab, another one, another program): the list and
   * the open preset are read again (plan 20.21, bug 3). */
  styleRevision?: number;
  /** Set while this page is shown: asks before leaving it with unsaved changes (bug 1). */
  leaveGuard?: MutableRefObject<((go: () => void) => boolean) | null>;
}

/** A preset in the page's list: the presets this LBD reads, and those only an older LBD's file
 * holds (GET /api/older-styles, a list of its own, so the preset pickers never offer them);
 * `older`: the words the server gives for it (an older file of a built-in name included). */
type StyleListEntry = StyleEntry & { older?: string };

/** Who gives a preset that is there without a file of yours: "built-in" (LBD), or the plugin's name
 * (a plugin's preset, plan 30). */
function givenBy(entry: StyleEntry): string {
  return entry.plugin ?? "built-in";
}

function isOlderOnly(entry: StyleListEntry | undefined): boolean {
  return !!entry?.older && !entry.builtin;
}

/** A preset's settings without what is about the file, not a setting: `lbd_style` and `name`
 * (F-1708: the JSON window showed them, and {} and {"lbd_style": 3} counted as a change). */
function settingsOnly(p: JsonObject | null): JsonObject | null {
  if (!p) return p;
  const { lbd_style: _v, name: _n, ...rest } = p;
  return rest;
}
const same = (a: JsonObject | null, b: JsonObject | null) => JSON.stringify(settingsOnly(a)) === JSON.stringify(settingsOnly(b));

/** Below this width the preset list, the form and the preview don't fit side by side: the list
 * becomes a drop-down above the form, so the preview keeps its room (plan 21.3). */
const LIST_AS_MENU_MEDIA = "(max-width: 1199px)";
/** The page's narrow layout (styles.css "narrow screens"): the preview on top, sticky. */
const NARROW_MEDIA = "(max-width: 900px)";

/** What the preview draws: a built-in sample figure by name, or the Figure page's file. */
type PreviewPick = string;
const FILE_PICK = "file";
const PICK_KEY = "lbd-styles-preview";

/** The sample that shows a group of settings: opening the group switches to it (plan 21.4), by the
 * group's key in the form (`data-group`: "rcparams.image", "kwargs.colorbar", "lbd.right_axis" …).
 * Groups not listed keep the sample shown. */
const SAMPLE_FOR_GROUP: Record<string, string> = {
  "rcparams.image": "map",
  "kwargs.colorbar": "map",
  "lbd.colorbar": "map",
  "lbd.right_axis": "two_axes",
  "kwargs.right_lines": "two_axes",
  "rcparams.scatter": "scatter",
  "kwargs.scatter": "scatter",
  "rcparams.legend": "curves",
  "kwargs.legend": "curves",
  "lbd.legend": "curves",
  "rcparams.lines": "curves",
  // every plot type of the Figure page has its sample (plan 32 item 4)
  "lbd.matrix": "matrix",
  "kwargs.matrix_cells": "matrix",
  "kwargs.matrix_numbers": "matrix",
  "lbd.bars": "bars",
  "kwargs.bars": "bars",
  "lbd.bars3d": "bars3d",
  "kwargs.bars3d": "bars3d",
  "kwargs.view_init": "bars3d",
};

/** The remembered preview choice of this browser ({pick, real}); defaults when there is none. */
function rememberedPreview(): { pick: PreviewPick; real: boolean } {
  try {
    const v = JSON.parse(localStorage.getItem(PICK_KEY) ?? "null");
    if (v && typeof v.pick === "string") return { pick: v.pick, real: v.real === true };
  } catch {
    // storage blocked or unreadable: the defaults
  }
  return { pick: "curves", real: false };
}

function rememberPreview(v: { pick: PreviewPick; real: boolean }) {
  try {
    localStorage.setItem(PICK_KEY, JSON.stringify(v));
  } catch {
    // storage blocked: the choice lasts while the page is open
  }
}

export default function StylesPage({ previewPath, onChanged, styleRevision = 0, leaveGuard }: Props) {
  const toast = useToast();
  const lists = useEditorWords();
  const { catalogue, problem: noCatalogue } = useStyleCatalogue();
  const [list, setList] = useState<StyleListEntry[]>([]);
  // the list as last read, for `load` (an older preset is not read: it is shown as older)
  const listRef = useRef<StyleListEntry[]>([]);
  listRef.current = list;
  // the Figure page's link to Files using it… (plan 30 §3c item 5) opens the page on that preset
  const [selected, setSelected] = useState<string | null>(() => askedStyleFiles());
  const [defaults, setDefaults] = useState<JsonObject | null>(null);
  // the preset as stored (only what differs from the built-in values) and as being edited
  const [saved, setSaved] = useState<JsonObject | null>(null);
  const [working, setWorking] = useState<JsonObject | null>(null);
  // what a newer LBD wrote into the preset that this one can't use: shown, never edited, kept on save
  const [kept, setKept] = useState<JsonObject>({});
  const [version, setVersion] = useState<string | null>(null);
  const [elsewhere, setElsewhere] = useState<"changed" | "deleted" | "renamed" | null>(null);
  // the preset's new name, when it was renamed in another tab or program (F-1702)
  const [renamedTo, setRenamedTo] = useState<string | null>(null);
  const [confirm, setConfirm] = useState<ConfirmRequest | null>(null);
  const [json, setJson] = useState(false);
  const [withFile, setWithFile] = useState(false);
  const [fileStyle, setFileStyle] = useState<JsonObject | null>(null);
  const [preview, setPreview] = useState<{ url: string; sizeMm: [number, number] } | null>(null);
  const [sampleList, setSampleList] = useState<StyleSample[]>([]);
  const [pick, setPick] = useState<PreviewPick>(() => rememberedPreview().pick);
  const [realSize, setRealSize] = useState(() => rememberedPreview().real);
  // Real size: the style's mm at this screen's print scale (calibrated in ⚙ → Display, else 96 dpi)
  const print = usePrintScale();
  // a sample picked by hand stays until another is picked by hand; opening a group switches only before
  const handPicked = useRef(false);
  const formRef = useRef<HTMLDivElement>(null);
  // after a save: the Library's files saved with this preset, offered an update (20a §11.11)
  const [users, setUsers] = useState<{ name: string; count: number } | null>(null);
  const [usersOpen, setUsersOpen] = useState<string | null>(() => askedStyleFiles());
  // the update to a preset running in Jobs (plan 30 §3c): said here when it ends
  const [updating, setUpdating] = useState<{ job: string; name: string } | null>(null);
  const jobsNow = useJobs();
  const [previewError, setPreviewError] = useState<string | null>(null);
  // "Show every part" (plan 32 item 5): the parts drawn in the preview even where the style turns
  // them off; all off whenever the page opens (not remembered), so the preview starts as the style draws
  const [parts, setParts] = useState<ReadonlySet<string>>(new Set());
  // plugins' drawing additions and plot options among them (plan 30, 3c), drawn where the preview's
  // plot type offers them; none without plugins
  const pluginRevision = usePlugins().revision;
  const [places, setPlaces] = useState<Places | null>(null);
  useEffect(() => {
    let gone = false;
    api.places().then(
      (p) => !gone && setPlaces(p),
      () => !gone && setPlaces(null),
    );
    return () => {
      gone = true;
    };
  }, [pluginRevision]);
  const moreParts = useMemo(() => viewParts(places), [places]);
  const [previewKind, setPreviewKind] = useState<string | null>(null);
  const previewView = useMemo(() => viewWithParts(moreParts, parts, previewKind), [moreParts, parts, previewKind]);
  const previewViewKey = previewView ? JSON.stringify(previewView) : "";
  // the height of the preview's head and picks: the picture may take the rest of the column's
  // room but never what is under it (plan 33 item 1)
  const [topHeight, topRef] = useHeight();
  const fileInput = useRef<HTMLInputElement>(null);
  const listAsMenu = useMedia(LIST_AS_MENU_MEDIA);
  // narrow: the preview lies on top and can fold to its Save line; the form's search stays just
  // under it, so its height is told to the form (--form-bar-top)
  const narrow = useMedia(NARROW_MEDIA);
  const [hidden, setFolded] = useState(false);
  const folded = narrow && hidden;
  const [previewHeight, previewRef] = useHeight();
  const [olderOpen, setOlderOpen] = useState(false);

  const reloadList = useCallback(async () => {
    const [presets, older] = await Promise.all([
      api.styles(),
      api.olderStyles().then(
        (r) => r.older,
        (e) => {
          toast(`Can't list the presets of an older LBD: ${(e as Error).message}`, "error");
          return [] as OlderStyle[];
        },
      ),
    ]);
    const words = new Map(older.map((o) => [o.name, o.text]));
    const l: StyleListEntry[] = [
      ...presets.map((s) => (words.has(s.name) ? { ...s, older: words.get(s.name) } : s)),
      ...older.filter((o) => !presets.some((s) => s.name === o.name)).map((o) => ({ name: o.name, builtin: false, customized: false, default: false, renamed_from: [], older: o.text })),
    ];
    listRef.current = l;
    setList(l);
    return l;
  }, [toast]);

  // opens on the current default preset (bug 10)
  useEffect(() => {
    reloadList()
      .then((l) => setSelected((s) => s ?? l.find((x) => x.default)?.name ?? l[0]?.name ?? "default"))
      .catch((e) => toast(`Can't load the styles: ${(e as Error).message}`, "error"));
    api
      .styleDefaults()
      .then((d) => setDefaults(d.defaults))
      .catch((e) => toast(`Can't load the style settings: ${(e as Error).message}`, "error"));
  }, [reloadList, toast]);
  // the preset asked for by the Figure page's link is shown once (it opened the page with it)
  useEffect(() => clearAskedStyleFiles(), []);

  // the update to a preset (a job in Jobs, plan 30 §3c): how it ended, said once
  useEffect(() => {
    const job = updating && jobsNow.find((j) => j.id === updating.job);
    if (!updating || !job || job.state === "running") return;
    setUpdating(null);
    const done = job.items.filter((i) => i.state === "done").length;
    const failed = job.items.filter((i) => i.state === "failed").length;
    const left = job.items.length - done;
    const text =
      job.state === "failed"
        ? `Updating files to '${updating.name}' failed: ${job.error ?? "see Jobs"}`
        : `${job.state === "stopped" ? "Stopped: updated" : "Updated"} ${done} file${done === 1 ? "" : "s"} to '${updating.name}'` +
          (left ? `; ${left} left as ${left === 1 ? "it was" : "they were"}${failed ? " (why: see Jobs)" : ""}` : "");
    toast(text, job.state === "failed" || failed ? "warning" : "info");
  }, [jobsNow, updating, toast]);

  // the style whose settings the form holds (load), so a second load of it keeps unsaved changes
  const shownRef = useRef<string | null>(null);
  // the same, for drawing: until the clicked style's settings have arrived the form still holds the
  // one before, so it can't be typed into (what was typed would be replaced when they arrive)
  const [loadedName, setLoadedName] = useState<string | null>(null);
  // the warnings an import just said, so loading the imported preset doesn't say them again
  const toldOnImport = useRef<{ name: string; warnings: string[] } | null>(null);
  // the style chosen now: a late answer about another one is left out
  const wantedRef = useRef(selected);
  wantedRef.current = selected;
  const load = useCallback(
    async (name: string) => {
      if (isOlderOnly(listRef.current.find((x) => x.name === name))) {
        // made by an older LBD: not read, nothing to edit (plan 28a D3); the page says so
        setSaved({});
        setWorking({});
        setKept({});
        setVersion(null);
        setElsewhere(null);
        shownRef.current = name;
        setLoadedName(name);
        return;
      }
      const s = await api.style(name).catch((e) => {
        if (wantedRef.current !== name) return null;
        throw e;
      });
      if (s === null || wantedRef.current !== name) return;
      // the style already shown, read again (a second load of it): its unsaved changes stay (bug 3)
      const again = shownRef.current === name && dirtyRef.current;
      shownRef.current = name;
      setLoadedName(name);
      setSaved(s.known);
      if (!again) setWorking(s.known);
      setKept(s.kept);
      setVersion(s.version);
      setElsewhere(null);
      // a preset from a newer LBD (bug 11): its settings this LBD can't use are shown below the form
      const told = toldOnImport.current?.name === name ? toldOnImport.current.warnings : [];
      toldOnImport.current = null;
      s.warnings.filter((w) => !told.includes(w)).forEach((w) => toast(w, "warning"));
    },
    [toast],
  );
  useEffect(() => {
    if (selected) load(selected).catch((e) => toast(e.message, "error"));
  }, [selected, load, toast]);

  const dirty = useMemo(() => !same(saved, working), [saved, working]);
  const dirtyRef = useRef(dirty);
  dirtyRef.current = dirty;
  const whenLeftRef = useRef<(go: () => void) => boolean>(() => true);

  // A style changed anywhere: the list and the open preset are read again; unsaved changes here are
  // never replaced, a bar says what happened instead (bug 3).
  const firstRevision = useRef(styleRevision);
  useEffect(() => {
    if (styleRevision === firstRevision.current || !selected) return;
    const asked = selected;
    const lists = reloadList();
    api
      .style(asked)
      .then((s) => {
        if (s.version === version || wantedRef.current !== asked) return;
        if (!dirtyRef.current) {
          setSaved(s.known);
          setWorking(s.known);
          setKept(s.kept);
          setVersion(s.version);
          setElsewhere(null);
        } else setElsewhere("changed");
      })
      .catch(async (e) => {
        if (e instanceof ApiError && e.status === 404) {
          // renamed (another tab or program): the preset that remembers this name (F-1702)
          const l = await lists.catch(() => [] as StyleEntry[]);
          const to = l.find((x) => x.renamed_from?.includes(asked))?.name ?? null;
          // only if it is still the one open (a rename here has opened the new name meanwhile)
          if (wantedRef.current !== asked) return;
          if (dirtyRef.current) {
            setRenamedTo(to);
            setElsewhere(to ? "renamed" : "deleted");
          } else setSelected((s) => (s === asked ? (to ?? "default") : s));
        }
      });
    lists.catch(() => undefined);
    // only when a style changed somewhere
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [styleRevision]);

  // the open data file's own style, for the preview "with this file's own changes" (bug 5)
  useEffect(() => {
    setFileStyle(null);
    if (previewPath) api.file(previewPath).then((f) => setFileStyle(f.style)).catch(() => undefined);
  }, [previewPath]);

  // the built-in sample figures (plan 21.4)
  useEffect(() => {
    api
      .styleSamples()
      .then((r) => setSampleList(r.samples))
      .catch((e) => toast(`Can't load the sample figures: ${(e as Error).message}`, "error"));
  }, [toast]);

  // What is drawn: the pick, or Curves while the Figure page has no file for the file's button
  const shown: PreviewPick = pick === FILE_PICK && !previewPath ? "curves" : pick;
  const choosePreview = (p: PreviewPick, byHand: boolean) => {
    if (byHand) handPicked.current = true;
    setPick(p);
    rememberPreview({ pick: p, real: realSize });
  };
  const chooseRealSize = (real: boolean) => {
    setRealSize(real);
    rememberPreview({ pick, real });
  };
  const choosePreviewRef = useRef(choosePreview);
  choosePreviewRef.current = choosePreview;

  // Opening a group of the form shows the sample made for it (Colorbar → Heat map, …), unless a sample
  // was picked by hand. `toggle` doesn't bubble: listened for on the way down (capture).
  const formReady = !!defaults && !!working && !!selected;
  useEffect(() => {
    const form = formRef.current;
    if (!form) return;
    const onToggle = (e: Event) => {
      const group = e.target as HTMLDetailsElement;
      if (!(group instanceof HTMLDetailsElement)) return;
      const key = group.dataset.group ?? "";
      if (!group.open || handPicked.current) return;
      const sample = SAMPLE_FOR_GROUP[key];
      if (sample) choosePreviewRef.current(sample, false);
    };
    form.addEventListener("toggle", onToggle, true);
    return () => form.removeEventListener("toggle", onToggle, true);
  }, [formReady]);

  // The preview: the preset as edited, complete (removals show, bug 4), drawn on a sample figure,
  // or on the Figure page's file, alone or with that file's own style
  const olderSelected = isOlderOnly(list.find((s) => s.name === selected));
  const previewSeq = useRef(0);
  const previewKey = useRef(`styles-${Math.random().toString(36).slice(2)}`);
  useEffect(() => {
    if (!working || !defaults || olderSelected) return;
    let cancelled = false;
    // a newer preview cancels the one on its way (and the server drops it while it waits: plan 41, A1)
    const cancel = new AbortController();
    const n = ++previewSeq.current;
    const id = window.setTimeout(async () => {
      try {
        const complete = deepMerge(defaults, working);
        let r: { svg: string; size_mm: [number, number]; spec?: PlotSpec };
        if (shown === FILE_PICK && previewPath) {
          const style = withFile && fileStyle ? deepMerge(complete, fileStyle) : complete;
          r = await api.render(previewPath, previewView as PlotSpec | null, null, withParts(style, parts), null, false, true, cancel.signal, { key: previewKey.current, n });
        } else {
          r = await api.stylePreview(shown, withParts(complete, parts), previewView, cancel.signal);
        }
        if (!cancelled) {
          setPreviewKind(typeof r.spec?.kind === "string" ? r.spec.kind : null);
          setPreview({ url: URL.createObjectURL(new Blob([r.svg], { type: "image/svg+xml" })), sizeMm: r.size_mm });
          setPreviewError(null);
        }
      } catch (e) {
        if (!cancelled) setPreviewError((e as Error).message);
      }
    }, 250);
    return () => {
      cancelled = true;
      window.clearTimeout(id);
      cancel.abort();
    };
  }, [shown, previewPath, working, defaults, withFile, fileStyle, olderSelected, parts, previewViewKey]);
  useEffect(() => () => {
    if (preview) URL.revokeObjectURL(preview.url);
  }, [preview]);

  // leaving the page or closing the tab with unsaved changes asks first (bug 1)
  useEffect(() => {
    if (!leaveGuard) return;
    leaveGuard.current = (go) => whenLeftRef.current(go);
    return () => {
      leaveGuard.current = null;
    };
  }, [leaveGuard]);
  useEffect(() => {
    if (!dirty) return;
    const onLeave = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", onLeave);
    return () => window.removeEventListener("beforeunload", onLeave);
  }, [dirty]);

  if (!defaults || !working || !selected) return <div className="pad muted">Loading…</div>;
  const entry = list.find((s) => s.name === selected);
  const builtinLayers = [{ name: "built-in", value: defaults }];

  /** Do `go` now if nothing is unsaved (true), else ask first: Save, Discard (then go) or Cancel. */
  const whenLeft = (go: () => void): boolean => {
    if (!dirtyRef.current) return true;
    // `go` runs once this question has closed: a question it asks (+ New's name) isn't closed with it (F-704)
    const goAfter = () => window.setTimeout(go, 0);
    setConfirm({
      title: "Unsaved changes",
      text: `The style "${selected}" has changes that aren't saved.`,
      action: "Save",
      onConfirm: async () => {
        if (await save()) goAfter();
      },
      secondary: {
        label: "Discard",
        onClick: () => {
          setWorking(saved);
          dirtyRef.current = false;
          goAfter();
        },
      },
    });
    return false;
  };

  /** Save the form as preset `name` (the server's answer is kept: bug 10). `overwrite`: even if it was
   * changed elsewhere since it was loaded. True when saved. */
  const save = async (name = selected, overwrite = false): Promise<boolean> => {
    const sameName = name === selected;
    try {
      // another name (Duplicate): a new preset, never one another tab has just made (F-708)
      const s = await api.saveStyle(name, working, sameName && !overwrite ? version : null, !sameName);
      await reloadList();
      if (!sameName) setSelected(name);
      else {
        setSaved(s.known);
        setWorking(s.known);
        setKept(s.kept);
        setVersion(s.version);
        setElsewhere(null);
        dirtyRef.current = false;
      }
      await onChanged();
      toast(`Saved style "${name}"`);
      api
        .styleFiles(name)
        .then((r) => setUsers(r.files.length ? { name, count: r.files.length } : null))
        .catch(() => undefined);
      return true;
    } catch (e) {
      if (e instanceof ApiError && e.status === 409 && sameName) {
        setConfirm({
          title: "The style was changed elsewhere",
          text:
            `"${name}" was changed in another tab or program since this page loaded it. Overwrite replaces ` +
            "those changes with yours. Reload shows the style as it is now (your changes here are dropped). " +
            "Cancel keeps your changes here, unsaved.",
          action: "Overwrite",
          danger: true,
          onConfirm: async () => {
            await save(name, true);
          },
          secondary: { label: "Reload", onClick: () => load(name).catch((err) => toast((err as Error).message, "error")) },
        });
        return false;
      }
      toast((e as Error).message, "error");
      return false;
    }
  };
  whenLeftRef.current = (go) => whenLeft(go);

  /** After a rename elsewhere: this page's settings saved into the preset under its new name (F-1702). */
  // the changes here are dropped at once, so nothing reads as unsaved while the new name loads
  const showRenamed = (to: string) => {
    setWorking(saved);
    dirtyRef.current = false;
    setElsewhere(null);
    setSelected(to);
  };
  const saveAsRenamed = async (to: string) => {
    try {
      await api.saveStyle(to, working);
      setSaved(working);           // saved as shown: nothing unsaved while the new name loads
      dirtyRef.current = false;
      setElsewhere(null);
      setSelected(to);
      await reloadList();
      await onChanged();
      toast(`Saved style "${to}"`);
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  const choose = (name: string) => {
    if (name !== selected && whenLeft(() => setSelected(name))) setSelected(name);
  };

  /** Ask for a new preset name (a dialog, not the browser's prompt); `then` gets it. */
  const askName = (title: string, suggestion: string, then: (name: string) => void) => {
    setConfirm({
      title,
      text: "Letters, digits, space, _ . - (at most 64).",
      action: "OK",
      input: {
        value: suggestion,
        check: (v) => {
          // the server's name rule, checked before sending (F-1707)
          return newPresetNameProblem(v.trim(), list.map((s) => s.name));
        },
      },
      onConfirm: (v?: string) => then((v ?? "").trim()),
    });
  };

  const createNew = () => {
    if (!whenLeft(() => createNew())) return;
    askName("New style", "my style", async (name) => {
      try {
        await api.saveStyle(name, {}, null, true);
        await reloadList();
        setSelected(name);
        await onChanged();
      } catch (e) {
        toast((e as Error).message, "error");
      }
    });
  };

  // Duplicate (F-1701): the server copies the preset with what it keeps from a newer LBD; the form's
  // settings (unsaved changes too) go into the copy, the original stays as saved
  const duplicate = () =>
    askName("Duplicate", `${selected} copy`, async (name) => {
      try {
        await api.duplicateStyle(selected, name, working);
        setSaved(working);           // the copy holds them: nothing unsaved while it loads
        dirtyRef.current = false;
        await reloadList();
        setSelected(name);
        await onChanged();
        toast(`Saved style "${name}"`);
      } catch (e) {
        toast((e as Error).message, "error");
      }
    });

  // Rename (bug 13; plan 23 decision 11): the server writes the new name, moves the default to it
  // and removes the old one; unsaved changes are asked about first. Files keep the look they were
  // saved with (they carry it whole); the preset remembers its old names, so Files using it… lists
  // the files saved with them, and the bar offers to give them the new name.
  const rename = () => {
    if (!whenLeft(() => rename())) return;
    const old = selected;
    askName(`Rename "${old}"`, old, async (name) => {
      try {
        await api.renameStyle(old, name);
        setSelected(name);
        await reloadList();
        await onChanged();
        toast(`Renamed "${old}" to "${name}"`);
        api
          .styleFiles(name)
          .then((r) => setUsers(r.files.length ? { name, count: r.files.length } : null))
          .catch(() => undefined);
      } catch (e) {
        toast((e as Error).message, "error");
      }
    });
  };

  const remove = () => {
    setConfirm({
      title: entry?.builtin ? `Reset "${selected}"` : `Delete "${selected}"`,
      text: entry?.builtin
        ? `Back to the ${entry.plugin ? `${entry.plugin} plugin's` : "built-in"} settings of "${selected}"?${entry.older ? " This deletes the older LBD's file of it too." : ""}`
        : olderSelected
          ? `Delete the style "${selected}"? An older LBD made it; this LBD doesn't use it (files made since carry their own style).`
          : `Delete the style "${selected}"? Files saved with it keep their look (they carry the style). Files from older versions that only name it use the default style instead.`,
      action: entry?.builtin ? "Reset" : "Delete",
      danger: true,
      onConfirm: async () => {
        try {
          await api.deleteStyle(selected);
          const l = await reloadList();
          if (!entry?.builtin) setSelected(l.find((x) => x.default)?.name ?? "default");
          else await load(selected);
          await onChanged();
        } catch (e) {
          toast((e as Error).message, "error");
        }
      },
    });
  };

  const makeDefault = async () => {
    try {
      await api.setDefaultStyle(selected);
      await reloadList();
      await onChanged();
      toast(`"${selected}" is now the default style`);
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  const exportStyle = async (format: "lbd" | "mpl") => {
    if (dirty) toast("Exporting the saved version; save your changes first to include them.", "info");
    try {
      const name = await api.exportStyle(selected, format);
      if (name !== null) toast(`Saved ${name}`);
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  const importFile = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    if (dirtyRef.current) {
      toast(`Save or discard the changes to "${selected}" before importing.`, "error");
      return;
    }
    const text = await file.text();
    // the file's format by its suffix: matplotlib's .mplstyle (its rcParams), else a .lbd.json style file
    const format = /\.mplstyle$/i.test(file.name) ? "mpl" : "lbd";
    const suggestion = file.name.replace(/\.lbd\.json$/i, "").replace(/\.json$/i, "").replace(/\.mplstyle$/i, "");
    askName("Import as", suggestion, async (name) => {
      try {
        const made = await api.importStyle(name, text, false, format);
        // what the import said (an .mplstyle file's lines that can't be used, each naming its
        // setting; the settings kept from a newer LBD) is said here once, not again when it loads
        toldOnImport.current = { name, warnings: made.warnings };
        made.warnings.forEach((w) => toast(w, "warning"));
        await reloadList();
        setSelected(name);
        await onChanged();
        toast(`Imported "${name}"`);
      } catch (err) {
        toast((err as Error).message, "error");
      }
    });
  };

  const n = countSettings(working);   // as the form's Only changed counts them
  const usable = list.filter((s) => !isOlderOnly(s));
  const olderOnes = list.filter(isOlderOnly);

  const newAndImport = (
    <>
      <button onClick={createNew}>+ New</button>
      <button
        onClick={() => fileInput.current?.click()}
        title="Add a .lbd.json style file, or a matplotlib .mplstyle file (its settings), as a preset"
      >
        Import…
      </button>
    </>
  );

  // beside the preset's name; on a narrow page in the line that stays in view (F-3115)
  const saveButtons = (
    <>
      <button className="primary" disabled={!dirty} onClick={() => save()}>
        Save
      </button>
      <button disabled={!dirty} onClick={() => setWorking(saved)}>
        Discard changes
      </button>
    </>
  );

  // the presets: a list beside the form when there is room, else a drop-down above it (21.3)
  const presetList = (
    <aside className="style-list">
      <div className="panel-head">
        <h2>
          Styles <HelpLink page="viewer/styles-page.html" topic="the Styles page" />
        </h2>
        <div className="actions">{newAndImport}</div>
      </div>
      <ul>
        {usable.map((s) => (
          <li key={s.name}>
            <button className={s.name === selected ? "active" : ""} onClick={() => choose(s.name)} title={s.title ? s.name : undefined}>
              <span>
                {presetShown(s)}
                {s.name === selected && dirty ? " •" : ""}
              </span>
              {s.default && <span className="badge accent">default</span>}
              {s.builtin && <span className="badge">{s.customized ? `${givenBy(s)}, changed` : givenBy(s)}</span>}
            </button>
          </li>
        ))}
      </ul>
      {olderOnes.length > 0 && (
        <details className="older-styles" open={olderOpen || olderSelected} onToggle={(e) => setOlderOpen(e.currentTarget.open)}>
          <summary>
            <FoldMark open={olderOpen || olderSelected} /> Can't be used ({olderOnes.length})
          </summary>
          <p className="muted small">Made by an older LBD; this one doesn't read them. Open one to see how to make it again, or delete it.</p>
          <ul>
            {olderOnes.map((s) => (
              <li key={s.name}>
                <button className={s.name === selected ? "active" : ""} onClick={() => choose(s.name)}>
                  <span>{s.name}</span>
                </button>
              </li>
            ))}
          </ul>
        </details>
      )}
      <p className="muted small">
        Presets are for figures: the Figure page, its exports and <code>lbd.plot</code> in Python. Explore and the Library's
        pictures have their own look. The <strong>default</strong> style is used for a figure unless its file carries
        another or you pick one.
      </p>
    </aside>
  );
  const presetMenu = (
    <div className="style-picker">
      <select
        aria-label="Style"
        value={selected}
        onChange={(e) => choose(e.target.value)}
        title="Presets are for figures: the Figure page, its exports and lbd.plot in Python."
      >
        {usable.map((s) => (
          <option key={s.name} value={s.name} title={s.title ? s.name : undefined}>
            {presetShown(s)}
            {s.default ? " (default)" : ""}
            {s.builtin ? (s.customized ? ` · ${givenBy(s)}, changed` : ` · ${givenBy(s)}`) : ""}
            {s.name === selected && dirty ? " •" : ""}
          </option>
        ))}
        {olderOnes.length > 0 && (
          <optgroup label="Can't be used (made by an older LBD)">
            {olderOnes.map((s) => (
              <option key={s.name} value={s.name}>
                {s.name}
              </option>
            ))}
          </optgroup>
        )}
      </select>
      {newAndImport}
      <HelpLink page="viewer/styles-page.html" topic="the Styles page" />
    </div>
  );

  return (
    <div className={listAsMenu ? "styles-page compact" : "styles-page"}>
      <input ref={fileInput} type="file" accept=".json,application/json,.mplstyle" hidden onChange={importFile} />
      {!listAsMenu && presetList}

      <section className="style-editor">
        {listAsMenu && presetMenu}
        {elsewhere === "renamed" && renamedTo && (
          <Warning className="styles-notice">
            {`"${selected}" was renamed to "${renamedTo}" in another tab or program. Your changes here are not saved.`}{" "}
            <button onClick={() => showRenamed(renamedTo)}>Show {renamedTo}</button>{" "}
            <button onClick={() => void saveAsRenamed(renamedTo)}>Save as {renamedTo} (yours)</button>
          </Warning>
        )}
        {elsewhere && elsewhere !== "renamed" && (
          <Warning className="styles-notice">
            {elsewhere === "changed"
              ? `"${selected}" was changed in another tab or program. Your changes here are not saved.`
              : `"${selected}" was deleted in another tab or program. Your changes here are not saved.`}{" "}
            <button onClick={() => (elsewhere === "changed" ? load(selected) : (setSelected("default"), setElsewhere(null)))}>
              {elsewhere === "changed" ? "Reload" : "Discard"}
            </button>{" "}
            <button onClick={() => (elsewhere === "deleted" ? save(selected, true) : setElsewhere(null))}>
              {elsewhere === "changed" ? "Keep mine" : "Save it again"}
            </button>
          </Warning>
        )}
        {users && users.name === selected && (
          <Note className="styles-notice">
            <span>
              {users.count} file{users.count === 1 ? " in your Library was" : "s in your Library were"} saved with '{users.name}'. Update{" "}
              {users.count === 1 ? "it" : "them"} to '{users.name}' as it is now?
            </span>
            <button onClick={() => setUsersOpen(users.name)}>Choose files…</button>
            <button onClick={() => setUsers(null)}>Not now</button>
          </Note>
        )}
        {confirm && <ConfirmDialog request={confirm} onClose={() => setConfirm(null)} />}
        <div className="editor-head">
          <h2>
            {selected} <HelpLink page="styles/settings.html" topic="every style setting" />
          </h2>
          {olderSelected ? (
            <div className="actions">
              <button className="subtle" onClick={remove}>
                Delete
              </button>
            </div>
          ) : (
          <div className="actions">
            {!narrow && saveButtons}
            <button onClick={() => setJson(true)} title="This preset's settings as JSON">
              Edit as JSON…
            </button>
            <button onClick={() => setUsersOpen(selected)} title="The Library's files saved with this style; update them to it">
              Files using it…
            </button>
            <button onClick={duplicate}>Duplicate</button>
            {!entry?.builtin && <button onClick={rename}>Rename…</button>}
            {!entry?.default && <button onClick={makeDefault}>Make default</button>}
            <button onClick={() => exportStyle("lbd")} title="Download this style as a file to share or keep with your data">
              Export .lbd.json
            </button>
            <button
              onClick={() => exportStyle("mpl")}
              title="matplotlib's own style format: plt.style.use('file.mplstyle'), with the style's matplotlib settings (rcparams). LBD's call arguments (kwargs), its own choices (lbd) and fixed scales are not matplotlib settings and are not included."
            >
              Export .mplstyle
            </button>
            {(!entry?.builtin || entry.customized) && (
              <button className="subtle" onClick={remove}>
                {entry?.builtin ? "Reset" : "Delete"}
              </button>
            )}
          </div>
          )}
        </div>
        {entry?.builtin && entry.older && (
          <Note className="styles-notice">
            {`An older LBD's file of "${selected}" is on this computer: it is not read (older styles aren't converted), so "${selected}" draws with its built-in settings. Reset deletes that file.`}
          </Note>
        )}

        <div className="editor-body">
          <div className="form styles-form" ref={formRef} style={narrow ? ({ "--form-bar-top": `${previewHeight}px` } as CSSProperties) : undefined}>
            {olderSelected ? (
              <section className="older-style" role="status" aria-label="Made by an older LBD">
                <h3>Made by an older LBD, not used</h3>
                <p className="small">
                  {entry?.older}
                </p>
                <p className="small">
                  Make it again: <strong>+ New</strong> (or Duplicate a preset like it) and set what it set. Then delete this one, or keep it for an older LBD on this
                  computer.
                </p>
              </section>
            ) : catalogue ? (
              <fieldset className="until-loaded" disabled={loadedName !== selected} aria-busy={loadedName !== selected}>
                <StyleForm
                  catalogue={catalogue}
                  layers={builtinLayers}
                  changes={working}
                  onChange={setWorking}
                  lists={lists?.words ?? null}
                  changedLabel="this preset"
                  refusedSays="the preview says why"
                  saved={saved ?? {}}
                />
              </fieldset>
            ) : noCatalogue ? (
              <div className="error-box" role="alert">
                {noCatalogue}
              </div>
            ) : (
              <p className="muted small">Loading the settings…</p>
            )}
            {!olderSelected && (
              <p className="muted small">
                {n ? `${n} setting${n === 1 ? " differs" : "s differ"} from LBD's built-in values.` : "All settings are LBD's built-in values."}
              </p>
            )}
            {Object.keys(kept).length > 0 && (
              <section className="kept-settings" aria-label="Settings kept from a newer LBD">
                <h3>Kept from a newer LBD</h3>
                <p className="muted small">
                  This preset has settings this version of LBD doesn't know or can't use (a newer LBD wrote them). They aren't
                  drawn here, and Save, Export and Import keep them unchanged.
                </p>
                <pre className="kept-json">{JSON.stringify(kept, null, 2)}</pre>
              </section>
            )}
          </div>

          {/* The picture's room depends only on what is above it (plan 33 item 1): --preview-top is
              the height of the head and the picks; what is under the picture (the file's own
              settings box, Show every part …) gets what is left and scrolls in it, so opening,
              closing or showing it never resizes the picture. */}
          <div className={`styles-preview sticky-preview${folded ? " folded" : ""}`} ref={previewRef} style={{ "--preview-top": `${topHeight}px` } as CSSProperties}>
            <div className="preview-top" ref={topRef}>
            {narrow && !olderSelected && (
              <div className="styles-save-line" role="group" aria-label="This preset">
                <strong title={selected}>{selected}</strong>
                {saveButtons}
                <button className="link small" aria-expanded={!folded} onClick={() => setFolded(!folded)}>
                  {folded ? "Show the preview" : "Hide the preview"}
                </button>
              </div>
            )}
            <div className="preview-head">
              <h3>Preview</h3>
              {/* always in its place, shown or not: the picture below never moves on an edit or a save (plan 32 item 6) */}
              <span className={"preview-unsaved muted small" + (dirty ? "" : " is-hidden")} aria-hidden={!dirty}>
                Unsaved changes shown
              </span>
              <div className="segmented" role="group" aria-label="Preview size">
                <button className={realSize ? "" : "on"} aria-pressed={!realSize} onClick={() => chooseRealSize(false)} title="Scaled to fit this space">
                  Fit
                </button>
                <button
                  className={realSize ? "on" : ""}
                  aria-pressed={realSize}
                  onClick={() => chooseRealSize(true)}
                  title={`The style's width and height in mm: ${printLabel(print.calibrated)}`}
                >
                  Real size
                </button>
              </div>
            </div>
            {realSize && (
              <p className="print-scale small muted">
                {printLabel(print.calibrated)}
                {!print.calibrated && (
                  <>
                    {" · "}
                    <button className="link" onClick={openCalibration} title="⚙ Settings → Display: match a bar against a card or a ruler, once per screen">
                      Calibrate this screen
                    </button>
                  </>
                )}
              </p>
            )}
            <div className="preview-picks" role="group" aria-label="Preview figure">
              {sampleList.map((s) => (
                <button key={s.name} className={shown === s.name ? "on" : ""} aria-pressed={shown === s.name} title={`Shows ${s.shows}`} onClick={() => choosePreview(s.name, true)}>
                  {s.title}
                </button>
              ))}
              <button
                className={shown === FILE_PICK ? "on file-pick" : "file-pick"}
                aria-pressed={shown === FILE_PICK}
                disabled={!previewPath}
                title={previewPath ? `The file in front on the Figure page: ${previewPath}` : "Open a file on the Figure page to preview the style with it"}
                onClick={() => choosePreview(FILE_PICK, true)}
              >
                {previewPath ? baseName(previewPath) : "Open a file on the Figure page"}
              </button>
            </div>
            </div>
            {olderSelected && <p className="muted small">An older LBD's style is not drawn.</p>}
            {preview && !olderSelected && (
              <div className={realSize ? "sticky-picture real-size" : "sticky-picture"}>
                <img
                  src={preview.url}
                  alt="Preview of the style"
                  style={realSize ? { width: preview.sizeMm[0] * print.pxPerMm, height: preview.sizeMm[1] * print.pxPerMm } : undefined}
                />
              </div>
            )}
            <div className="preview-below">
              {shown === FILE_PICK && fileStyle && Object.keys(fileStyle).length > 0 && (
                <label className="check small">
                  <input type="checkbox" checked={withFile} onChange={(e) => setWithFile(e.target.checked)} />
                  with this file's own style settings
                </label>
              )}
              {/* under the picture, so a value the preview can't draw doesn't move it (plan 32 item 6) */}
              {previewError && <Problem>{previewError}</Problem>}
              {!olderSelected && <ShowEveryPart parts={parts} more={moreParts} onChange={setParts} />}
            </div>
          </div>
        </div>
      </section>
      {usersOpen && (
        <StyleUsersWindow
          name={usersOpen}
          onClose={() => setUsersOpen(null)}
          onStarted={(job, n) => {
            setUsers(null);
            setUpdating({ job, name: usersOpen });
            toast(`Updating ${n} file${n === 1 ? "" : "s"} to '${usersOpen}': see Jobs in the status bar`);
          }}
        />
      )}
      {json && (
        <JsonWindow
          id="preset-json"
          title={`Style "${selected}"`}
          holds="style"
          value={settingsOnly(working)}
          check={(v) => {
            if (typeof v !== "object" || v === null || Array.isArray(v)) return Promise.reject(new Error("The style must be a JSON object { … }"));
            const q = (v as JsonObject).quantities;
            if (q && typeof q === "object" && !Array.isArray(q) && Object.keys(q).some((k) => !k.trim()))
              return Promise.reject(new Error("quantities: a fixed scale needs a value name (a value's name, '<value name>.<complex mode>' or its label)"));
            return api.checkStyle(v as JsonObject);
          }}
          // the style format's version goes back in; the preset's name is its file's
          onApply={(v) => setWorking({ ...(working.lbd_style !== undefined ? { lbd_style: working.lbd_style } : {}), ...settingsOnly(v as JsonObject) })}
          onClose={() => setJson(false)}
          hint="The settings that differ from LBD's built-in values. Ctrl+Space suggests."
        />
      )}
    </div>
  );
}


/** The height of an element as it changes, and the ref that watches it (a callback ref: the
 * preview's column comes and goes with the page's loading). */
function useHeight(): [number, (el: HTMLElement | null) => void] {
  const [height, setHeight] = useState(0);
  const watch = useRef<ResizeObserver | null>(null);
  const ref = useCallback((el: HTMLElement | null) => {
    watch.current?.disconnect();
    watch.current = null;
    if (!el) return;
    const measure = () => setHeight(Math.ceil(el.getBoundingClientRect().height));
    measure();
    watch.current = new ResizeObserver(measure);
    watch.current.observe(el);
  }, []);
  return [height, ref];
}

/** Under the preview: draw parts the style turns off, to see and set how they look (plan 32
 * item 5). Preview only: the boxes change the style the page sends for the picture, never the
 * style itself; see previewParts.ts. */
function ShowEveryPart({ parts, more, onChange }: { parts: ReadonlySet<string>; more: ViewPart[]; onChange: (p: ReadonlySet<string>) => void }) {
  // LBD's parts, then each plugin's drawing addition and plot options (plan 30, 3c)
  const listed = [...PREVIEW_PARTS, ...more];
  // a narrow page has the preview on top, sticky: there the section starts folded to one line, so
  // the picture keeps its room (open it with a click); wider, it starts open
  const narrow = useMedia(NARROW_MEDIA);
  const [open, setOpen] = useState(!narrow);
  const all = listed.every((p) => parts.has(p.id));
  const some = parts.size > 0 && !all;
  const flip = (id: string) => {
    const next = new Set(parts);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    onChange(next);
  };
  return (
    <section className="show-every-part" aria-label="Show every part">
      <details open={open} onToggle={(e) => setOpen((e.currentTarget as HTMLDetailsElement).open)}>
        <summary>
          <FoldMark open={open} />
          <strong>Show every part</strong>
          <span className="muted small">{parts.size > 0 ? `${parts.size} of ${listed.length}` : "none"}</span>
          {/* in the heading, beside the count; its click ticks the box only, never folds the section */}
          <label className="check show-all small" onClick={(e) => e.stopPropagation()}>
            <input
              type="checkbox"
              checked={all}
              ref={(el) => {
                if (el) el.indeterminate = some;
              }}
              onChange={() => onChange(all ? new Set() : new Set(listed.map((p) => p.id)))}
            />
            all
          </label>
        </summary>
        {/* as many columns as the width takes, every cell one height (plan 33 item 1c) */}
        <ul>
          {listed.map((p) => (
            <li key={p.id}>
              <label className="check">
                <input type="checkbox" checked={parts.has(p.id)} onChange={() => flip(p.id)} />
                {p.label}
              </label>
              <TargetLine paths={p.paths} short={"short" in p ? p.short : undefined} />
            </li>
          ))}
        </ul>
        <p className="muted small show-every-part-note">
          Preview only, never the style: a ticked part is drawn even where the style turns it off; its look still comes from the style.
        </p>
      </details>
    </section>
  );
}
