import { pluginFileEntries } from "./plugins/PluginParts";
import { Dispatch, SetStateAction, useState } from "react";
import { api, baseName, isLive, LabelChanges, LibraryRow, LIVE_FIGURE_TIP } from "./api";
import { ConfirmRequest, MenuEntry, systemNames } from "./menu";
import { fileEntries, MANY_FILES, renameRequest, resentText, trashRequest } from "./fileActions";
import { useToast } from "./toast";
import { openInPageEntries } from "./plugins/plugins";

/**
 * What can be done to Library rows, shared by the Library page and the Files sidebar: labels
 * (star, tags, project, users), the measurement's identity, and the file itself (open, show,
 * rename, trash). The menu is the same wherever a file is listed.
 */
export interface FileActionsContext {
  platform: string;
  login: string;
  /** the index changed because of something done here: ask for the rows again now */
  refresh: () => void;
  /** shows a confirmation or text dialog (the caller renders ConfirmDialog) */
  setConfirm: Dispatch<SetStateAction<ConfirmRequest | null>>;
  /** "explore", "figure", or a plugin page's key (plan 30d: its pages that list the file) */
  onOpenIn: (path: string, where: string) => void;
  onSaveCsv: (path: string) => void;
  onOpenInNewBrowserTab: (path: string) => void;
  onRenamed: (oldPath: string, newPath: string) => void;
  onDeleted: (path: string) => void;
}

const AWAY_TIP = "Its folder can't be reached now: it can't be opened until it is back";

export function useFileActions(ctx: FileActionsContext) {
  const toast = useToast();
  const names = systemNames(ctx.platform);
  const { setConfirm, refresh } = ctx;

  /** Run a change; tell its notes (and `done`), or why it failed; then show the index's change. */
  const run = async (what: Promise<{ notes: string[] }>, done?: string) => {
    try {
      const r = await what;
      for (const n of r.notes) toast(n, "info");
      if (done) toast(done);
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      refresh();
    }
  };
  /**
   * Run a change of labels. It may wait its turn (another program changing the same folder's
   * labels, up to 15 s on the server), so after a second the Library says it is saving; a
   * refusal comes back as an error that says the change was not made, and why.
   */
  const [saving, setSaving] = useState(0); // label changes running for over a second
  const runLabels = (what: Promise<{ notes: string[] }>, done?: string) => {
    let shown = false;
    const timer = window.setTimeout(() => {
      shown = true;
      setSaving((n) => n + 1);
    }, 1000);
    const finished = what.finally(() => {
      window.clearTimeout(timer);
      if (shown) setSaving((n) => n - 1);
    });
    return run(finished, done);
  };
  const label = async (paths: string[], changes: LabelChanges) => {
    const set = () => runLabels(api.librarySetLabels(paths, changes));
    // (labels are written into the data files too, so a sync tool sends each again)
    const resent = paths.length >= MANY_FILES ? await resentText(paths) : "";
    if (!resent) return set();
    setConfirm({ title: `Change the labels of ${paths.length} files?`, text: resent, action: "Change them", onConfirm: set });
  };
  const toggleStar = (rows: LibraryRow[]) => rows.length && label(rows.map((r) => r.path), { star: !rows.every((r) => r.star) });

  const askTrash = async (path: string) => {
    const name = baseName(path);
    const ask = await trashRequest(path, ctx.platform, async () => {
      await api.trashFile(path);
      ctx.onDeleted(path);
      toast(`Moved ${name} to the ${names.trash}`);
    });
    // its entry leaves its folder's label file at once (plan 29 item 4 row 15): restored by hand,
    // it brings back the labels written into it, not a change of the last few seconds
    setConfirm({ ...ask, text: `${ask.text} Restored, it brings back the labels written into the file itself (a moment after each change).` });
  };

  const askText = (title: string, action: string, value: string, what: string, apply: (v: string) => Promise<void>) =>
    setConfirm({
      title,
      action,
      input: { value, check: (v) => (v.trim() ? null : `Type ${what}`) },
      onConfirm: (v) => apply(v.trim()),
    });

  const askNewMeasurement = (r: LibraryRow) =>
    setConfirm({
      title: "Make this a new measurement?",
      text:
        `${r.path} gets its own identity. It is written into this file only (a small change to its header); ` +
        "the other file is not touched. Its labels are kept and stop following the other file's.",
      action: "Make it a new measurement",
      onConfirm: () => run(api.libraryResolve(r.path, "new_id"), `${r.name} is now a separate measurement`),
    });

  const askGiveIds = async (rows: LibraryRow[]) => {
    const resent = await resentText(rows.map((x) => x.path));
    setConfirm({
      title: rows.length === 1 ? "Give this file an identity?" : `Give ${rows.length} files an identity?`,
      text:
        "Files written before LBD 2.0 (or by other programs) have no hidden identity, so LBD follows them by name and date. " +
        "This writes one into each file's header (its data is not changed), so their labels follow them anywhere." +
        (resent ? ` ${resent}` : ""),
      action: "Give them an identity",
      onConfirm: () => run(api.libraryGiveIds(rows.map((x) => x.path))),
    });
  };

  /**
   * Update preview: draw the files' previews again, as a file without one gets it (its saved
   * figure view, else its first value), without a question (plan 19, 19.10): what the user asked
   * for, also for a picture chosen in Explore (Use as Library picture chooses one again).
   */
  const updatePreviews = async (paths: string[]) => {
    try {
      await api.libraryPreviewUpdate(paths, true);
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      refresh();
    }
  };

  /** The menu of `rows` (several selected files), or of the one file `r`. */
  const menuEntries = (rows: LibraryRow[], r: LibraryRow): MenuEntry[] => {
    const many = rows.length > 1;
    const paths = rows.map((x) => x.path);
    const allStarred = rows.every((x) => x.star);
    const which = many ? `${rows.length} files` : r.name;
    const withoutId = rows.filter((x) => !x.id && x.read && !x.error);
    const items: MenuEntry[] = [
      { label: allStarred ? "Unstar" : "Star", onClick: () => toggleStar(rows) },
      { label: "Add tag…", onClick: () => askText(`Add a tag to ${which}`, "Add", "", "a tag", (v) => label(paths, { add_tags: [v] })) },
      { label: "Set project…", onClick: () => askText(`Project of ${which}`, "Set", rows[0].project ?? "", "a project", (v) => label(paths, { project: v })) },
      { label: "Add user…", onClick: () => askText(`Add a user to ${which}`, "Add", ctx.login, "a user", (v) => label(paths, { add_users: [v] })) },
    ];
    // the measurement's identity (copies, older files)
    const identity: MenuEntry[] = [
      ...(!many
        ? [
            { label: "Duplicate as new measurement", onClick: () => run(api.libraryDuplicate(r.path).then((d) => ({ notes: [`Copied as ${baseName(d.path)}`, ...d.notes] }))) },
            ...(r.copies || r.conflict ? [{ label: "Make this a new measurement…", onClick: () => askNewMeasurement(r) }] : []),
          ]
        : []),
      ...(withoutId.length ? [{ label: withoutId.length === 1 ? "Give this file an identity…" : `Give ${withoutId.length} files an identity…`, onClick: () => void askGiveIds(withoutId) }] : []),
    ];
    if (identity.length) items.push("-", ...identity);
    // its Library picture: drawn again only when asked (a file's preview stays when it changes)
    const drawable = rows.filter((x) => !x.error && !x.writing);
    if (drawable.length)
      items.push("-", { label: drawable.length === 1 ? "Update preview" : `Update ${drawable.length} previews`, onClick: () => void updatePreviews(drawable.map((x) => x.path)) });
    if (!many)
      // one file: also what can be done with the file itself
      items.push(
        "-",
        // a file whose folder can't be reached now can't be opened: said (plan 29 item 4)
        { label: "Open in Explore", onClick: () => ctx.onOpenIn(r.path, "explore"), disabled: !!r.away, title: r.away ? AWAY_TIP : undefined },
        {
          label: "Open in Figure",
          onClick: () => ctx.onOpenIn(r.path, "figure"),
          disabled: isLive(r.path) || !!r.away,
          title: r.away ? AWAY_TIP : isLive(r.path) ? LIVE_FIGURE_TIP : undefined,
        },
        ...(r.away ? [] : openInPageEntries(r.path, ctx.onOpenIn)),
        { label: "Save as CSV…", onClick: () => ctx.onSaveCsv(r.path) },
        "-",
        ...fileEntries(r.path, ctx.platform, toast),
        { label: "Open in a new browser tab", onClick: () => ctx.onOpenInNewBrowserTab(r.path) },
        "-",
        { label: "Rename…", onClick: () => setConfirm(renameRequest(r.path, (newPath) => ctx.onRenamed(r.path, newPath), toast)) },
        { label: `Move to ${names.trash}…`, onClick: () => askTrash(r.path), danger: true },
        ...pluginFileEntries(toast, r.path), // plan 30: a plugin's entries, after all of LBD's
      );
    // several files: the plugins' actions on selected files, after all of LBD's (plan 30d)
    else items.push(...pluginFileEntries(toast, paths));
    return items;
  };

  return { run, runLabels, saving: saving > 0, label, toggleStar, askTrash, askText, askNewMeasurement, askGiveIds, menuEntries };
}
