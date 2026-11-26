import { formatBytes, LibraryColumn, LibraryRow } from "./api";

/**
 * The Library's columns, and how a row shows each: shared by the Library's list and the Files
 * sidebar's columns layout (and its two-line rows).
 */

// `min`: the column's smallest width (px). Fixed-format columns (dates, sizes) get the width
// their text needs; Name and the free-text columns share what is left.
export const COLUMNS: { id: LibraryColumn; title: string; width: string; min: number }[] = [
  { id: "name", title: "Name", width: "minmax(120px, 3fr)", min: 120 },
  { id: "date", title: "Date", width: "176px", min: 176 },
  { id: "sweep", title: "Sweep size", width: "96px", min: 96 },
  { id: "values", title: "Values", width: "minmax(90px, 1.5fr)", min: 90 },
  { id: "folder", title: "Folder", width: "minmax(90px, 1.5fr)", min: 90 },
  { id: "size", title: "File size", width: "76px", min: 76 },
  { id: "file", title: "File name", width: "minmax(100px, 1.5fr)", min: 100 },
  { id: "modified", title: "Modified", width: "128px", min: 128 },
  { id: "star", title: "★", width: "32px", min: 32 },
  { id: "project", title: "Project", width: "minmax(90px, 1.2fr)", min: 90 },
  { id: "users", title: "Users", width: "minmax(90px, 1.2fr)", min: 90 },
  { id: "tags", title: "Tags", width: "minmax(90px, 1.5fr)", min: 90 },
  { id: "comment", title: "Comment", width: "minmax(100px, 2fr)", min: 100 },
  { id: "copies", title: "Copies", width: "64px", min: 64 },
];
/** When the list is too narrow for the chosen columns, they are left out in this order (first
 * the ones least needed to tell files apart) instead of the list scrolling sideways. Name stays. */
const DROP_ORDER: LibraryColumn[] = ["modified", "file", "folder", "copies", "size", "comment", "users", "tags", "project", "values", "star", "sweep", "date"];

/** The columns of a new Library list (and after "Reset columns"); as config.py's LIBRARY_DEFAULTS. */
export const DEFAULT_COLUMNS: LibraryColumn[] = ["name", "date", "sweep"];

export type Widths = Partial<Record<LibraryColumn, number>>;

/** The chosen columns, in the order chosen (the setting's order). */
export function chosenColumns(ids: LibraryColumn[]): typeof COLUMNS {
  return ids.map((id) => COLUMNS.find((c) => c.id === id)).filter((c): c is (typeof COLUMNS)[number] => !!c);
}

/** The grid's columns: a dragged width in px, the others their own; the last one also takes
 * what is left when every column has a dragged width, so the rows reach the right edge. */
export function gridTemplate(cols: typeof COLUMNS, widths: Widths): string {
  const fixed = cols.every((c) => widths[c.id]);
  return cols.map((c, i) => (widths[c.id] ? (fixed && i === cols.length - 1 ? `minmax(${widths[c.id]}px, 1fr)` : `${widths[c.id]}px`) : c.width)).join(" ");
}

/** The chosen columns that fit in `width` px (dragged widths counted as they are). */
export function fittingColumns(chosen: typeof COLUMNS, width: number, widths: Widths = {}): typeof COLUMNS {
  let shown = chosen;
  const need = (cols: typeof COLUMNS) => cols.reduce((n, c) => n + (widths[c.id] ?? c.min), 0);
  for (const id of DROP_ORDER) {
    if (need(shown) <= width || shown.length <= 1) break;
    shown = shown.filter((c) => c.id !== id);
  }
  return shown;
}

/** "2026-03-14 23:30 +08": the date as written in the file, in its own time zone (shortened, see
 * shortZone; `fullZone`: "+08:00" as written). */
export function writtenText(r: LibraryRow, fullZone = false): string {
  if (r.date_from_file || !r.created) return localTime(r.mtime);
  const m = /^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})(?::\d{2}(?:\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?$/i.exec(r.created);
  if (!m) return r.created;
  const zone = fullZone ? (m[3] === "Z" || m[3] === "z" ? "UTC" : m[3] ?? "") : shortZone(m[1], m[3]);
  return `${m[1]} ${m[2]} ${zone}`.trim();
}

/** "+08:00" → "+08" ("+05:30" stays), "Z" → "UTC"; nothing when it is this computer's own zone
 * on that day (the usual case), so the dates that differ stand out. */
export function shortZone(day: string, zone: string | undefined): string {
  if (!zone) return "";
  if (zone === "Z" || zone === "z") return new Date(`${day}T12:00:00Z`).getTimezoneOffset() === 0 ? "" : "UTC";
  const z = /^([+-])(\d{2}):?(\d{2})$/.exec(zone);
  if (!z) return zone;
  const minutes = (z[1] === "-" ? -1 : 1) * (Number(z[2]) * 60 + Number(z[3]));
  if (-new Date(`${day}T12:00:00`).getTimezoneOffset() === minutes) return "";
  return z[3] === "00" ? `${z[1]}${z[2]}` : `${z[1]}${z[2]}:${z[3]}`;
}

/** Settings → Library → Show dates in, set by the app whenever the settings change. */
let dateZone = "local";
export function setDateZone(zone: string) {
  dateZone = zone;
}

/** Whether this browser knows a time zone's name. */
export function knownZone(zone: string): boolean {
  try {
    new Intl.DateTimeFormat("en", { timeZone: zone });
    return true;
  } catch {
    return false;
  }
}

/** The zone dates are converted to: the chosen one, this computer's if there is none (or this
 * browser doesn't know the name; Settings says so). */
const zoneNow = () => (dateZone === "local" || !knownZone(dateZone) ? undefined : dateZone);

/** The zone's name for a tooltip, or null when the dates are shown as written. */
export function dateZoneName(): string | null {
  if (dateZone === "file") return null;
  return zoneNow() ?? Intl.DateTimeFormat().resolvedOptions().timeZone;
}

/** The moment of a row's date (ms), or null when the text gives none: no zone, or not a date. */
function moment(r: LibraryRow): number | null {
  if (r.date_from_file || !r.created) return r.mtime * 1000;
  if (!/(Z|[+-]\d{2}:?\d{2})$/i.test(r.created)) return null;
  const t = Date.parse(r.created);
  return Number.isNaN(t) ? null : t;
}

/** A moment (ms) as "2026-11-23 20:10" in the zone of Show dates in (Modified, Files using it…, F-1808). */
export function zonedText(ms: number): string {
  const parts = new Intl.DateTimeFormat("en-CA", { timeZone: zoneNow(), hourCycle: "h23", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" }).formatToParts(ms);
  const p = (t: string) => parts.find((x) => x.type === t)?.value ?? "";
  return `${p("year")}-${p("month")}-${p("day")} ${p("hour")}:${p("minute")}`;
}

/** The date in the lists and on the cards, as Show dates in says. */
export function createdText(r: LibraryRow): string {
  const ms = dateZone === "file" ? null : moment(r);
  return ms === null ? writtenText(r) : zonedText(ms);
}

/** The date's tooltip: the other form, so a converted date still says what the file says. */
export function createdTip(r: LibraryRow): string {
  const ms = moment(r);
  if (ms === null) return writtenText(r, true);
  if (dateZone === "file") return `${zonedText(ms)} in this computer's time zone`;
  return r.date_from_file || !r.created ? `${zonedText(ms)} (${dateZoneName()}); the file's modified time` : `${zonedText(ms)} (${dateZoneName()}); in the file: ${writtenText(r, true)}`;
}

/** "2026-03-14 23:30" in this computer's time zone. Dates and times are always written so, never
 * in the browser's language (a Chinese browser wrote "2026年3月14日 下午11:30" into English text). */
export function localTime(seconds: number): string {
  const d = new Date(seconds * 1000);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${clockTime(seconds)}`;
}

/** "23:30" (or "23:30:05" with `withSeconds`) in this computer's time zone, as localTime writes it. */
export function clockTime(seconds: number, withSeconds = false): string {
  const d = new Date(seconds * 1000);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${p(d.getHours())}:${p(d.getMinutes())}${withSeconds ? `:${p(d.getSeconds())}` : ""}`;
}

export function cellText(r: LibraryRow, c: LibraryColumn): string {
  switch (c) {
    case "name":
      return r.title || r.name;
    case "date":
      return createdText(r);
    case "sweep":
      return r.sweep;
    case "values":
      return r.value_names;
    case "folder":
      return r.folder || "·";
    case "size":
      return formatBytes(r.size);
    case "file":
      return r.name;
    case "modified":
      // a moment on the disk: in the zone of Show dates in, as the Date column (this computer's
      // when dates are shown as written: the disk writes no zone)
      return dateZone === "file" ? localTime(r.mtime) : zonedText(r.mtime * 1000);
    case "star":
      return r.star ? "★" : "";
    case "project":
      return r.project ?? "";
    case "users":
      return r.users.join(", ");
    case "tags":
      return r.tags.join(", ");
    case "comment":
      return r.comment.split("\n")[0];
    case "copies":
      return r.copies ? String(r.copies) : "";
  }
}
