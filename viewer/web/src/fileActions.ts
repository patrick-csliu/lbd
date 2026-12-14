// File actions shared by the Folders panel and the tab menu: show in the file manager, copy the
// path, rename. Both menus offer them, with the same words and the same checks.

import { api, baseName, formatBytes } from "./api";
import { ConfirmRequest, MenuEntry, systemNames } from "./menu";

type Toast = (message: string, kind?: "info" | "warning" | "error") => void;

/** What the Recycle Bin question adds for a folder on a network drive (plan 24 decision 11). */
export function networkTrashText(trash: string, many = false): string {
  return (
    `This folder is on a network drive. There may be no ${trash} there (the NAS may have its own), so ` +
    (many ? "the files may be deleted for good. Delete them?" : "the file may be deleted for good. Delete it?")
  );
}

/**
 * The question before Move to Recycle Bin, the same in the Library and the Folders panel. For a
 * file on a network drive it says that there may be no Recycle Bin there, so the file may be
 * deleted for good.
 */
export async function trashRequest(path: string, platform: string, onConfirm: () => Promise<void>): Promise<ConfirmRequest> {
  const { trash } = systemNames(platform);
  const name = baseName(path);
  let network = false;
  try {
    network = (await api.fileNetwork(path)).network;
  } catch {
    // the server couldn't look (the file is gone, or no longer in an open folder): asked as for a
    // local folder; moving it then fails with the server's reason, shown in the dialog
  }
  // a copy that differs from the others may hold something they don't (plan 39): said before it goes
  let only: string[] = [];
  if (name.toLowerCase().endsWith(".lbd")) only = await api.librarySame(path).then((s) => s.only_here, () => []);
  const text =
    (network ? networkTrashText(trash) : `Move "${name}" to the ${trash}? You can restore it from there.`) +
    (only.length ? ` Only this copy has: ${only.join(", ")}.` : "");
  return { title: network ? `Move "${name}" to the ${trash}?` : `Move to the ${trash}?`, text, action: `Move to ${trash}`, danger: true, onConfirm };
}

/** Changing this many files at once in a synced folder is asked first (plan 39): each is sent again whole. */
export const MANY_FILES = 20;

/** What the question before many files change says when a sync tool will send them again; "" when none is in a synced folder. */
export async function resentText(paths: string[]): Promise<string> {
  if (paths.length < 2) return "";
  const r = await api.libraryResent(paths).catch(() => ({ files: 0, bytes: 0 }));
  return r.files ? `${r.files === paths.length ? "They are" : `${r.files} of them are`} in a folder synced with other computers: the sync tool sends ${r.files === 1 ? "it" : "each"} again whole, ${formatBytes(r.bytes)} in all.` : "";
}

/** The part of a name that rename keeps (same rule as the server): ".lbd.json", else the last suffix. */
export function extension(name: string): string {
  if (name.toLowerCase().endsWith(".lbd.json")) return name.slice(-".lbd.json".length);
  const i = name.lastIndexOf(".");
  return i > 0 ? name.slice(i) : "";
}

/** Put text on the clipboard. The clipboard API first; if the browser blocks it, the older copy command. */
export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const box = document.createElement("textarea");
    box.value = text;
    box.style.position = "fixed";
    box.style.opacity = "0";
    document.body.appendChild(box);
    box.select();
    try {
      return document.execCommand("copy");
    } catch {
      return false;
    } finally {
      box.remove();
    }
  }
}

/** Why a new file name can't be used, or null. The server checks the same, plus existing names. */
export function checkNewName(oldName: string, name: string): string | null {
  const ext = extension(oldName);
  const n = name.trim();
  if (!n) return "Enter a file name.";
  if (n.includes("/") || n.includes("\\")) return "A file name can't contain / or \\.";
  if (extension(n).toLowerCase() !== ext.toLowerCase() || n.length <= ext.length)
    return `The name must end in ${ext}, so the file type stays the same.`;
  return null;
}

export async function copyPath(path: string, toast: Toast): Promise<void> {
  if (await copyText(path)) toast(`Copied: ${path}`);
  else toast(`Couldn't use the clipboard here. The path is: ${path}`, "error");
}

/** The "Rename file" dialog; `done` gets the new path once the file is renamed. */
export function renameRequest(path: string, done: (newPath: string) => void, toast: Toast): ConfirmRequest {
  const name = baseName(path);
  return {
    title: "Rename file",
    action: "Rename",
    input: { value: name, selectEnd: name.length - extension(name).length, check: (v) => checkNewName(name, v) },
    onConfirm: async (value) => {
      const r = await api.renameFile(path, value.trim());
      done(r.path);
      toast(`Renamed to ${baseName(r.path)}`);
    },
  };
}

/** Menu entries for one file: Show in folder (as the header buttons say, F-1105), Copy path, and
 * Rename… when `rename` is given. */
export function fileEntries(path: string, platform: string, toast: Toast, rename?: () => void): MenuEntry[] {
  const entries: MenuEntry[] = [
    { label: "Show in folder", title: `Opens its folder in ${systemNames(platform).fileManager}, with it selected`, onClick: () => api.reveal(path).catch((e) => toast((e as Error).message, "error")) },
    { label: "Copy path", onClick: () => copyPath(path, toast) },
  ];
  if (rename) entries.push({ label: "Rename…", onClick: rename });
  return entries;
}
