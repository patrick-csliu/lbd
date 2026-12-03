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
/** The narrowest a column gets when its title's first letter isn't measured (plan 28, item 14:
 * every chosen column is always shown, however narrow). */
export const MIN_COL = 16;

/** The columns of a new Library list (and after "Reset columns"); as config.py's LIBRARY_DEFAULTS. */
export const DEFAULT_COLUMNS: LibraryColumn[] = ["name", "date", "sweep"];

export type Widths = Partial<Record<LibraryColumn, number>>;

/** The chosen columns, in the order chosen (the setting's order). */
export function chosenColumns(ids: LibraryColumn[]): typeof COLUMNS {
  return ids.map((id) => COLUMNS.find((c) => c.id === id)).filter((c): c is (typeof COLUMNS)[number] => !!c);
}

/** The grid's columns. Until a width is changed, each column's own width. Once one is, every
 * column is a share of the list's width (the saved numbers are the widths in px when they were
 * set, used as shares), so all chosen columns always fit, never hidden, never scrolled sideways:
 * a wider or narrower list makes every column wider or narrower in proportion. */
export function gridTemplate(cols: typeof COLUMNS, widths: Widths, mins: Widths = {}): string {
  if (!cols.some((c) => widths[c.id])) return cols.map((c) => c.width).join(" ");
  return cols.map((c) => `minmax(${mins[c.id] ?? MIN_COL}px, ${widths[c.id] ?? c.min}fr)`).join(" ");
}

/** Column `i` made `want` px wide by moving the border it shares with its neighbour: the next
 * column, or for the last column the one before. The two together keep their width, so the
 * list's other columns don't move; neither gets narrower than its smallest (`mins`: each
 * column's, so the first letter of its title still shows). `now`: every column's width in px.
 * Gives the new widths (the same array when there is no neighbour). */
export function withWidth(now: number[], i: number, want: number, mins: number[] = []): number[] {
  const j = i < now.length - 1 ? i + 1 : i - 1;
  if (j < 0) return now;
  const pair = now[i] + now[j];
  const w = Math.max(mins[i] ?? MIN_COL, Math.min(pair - (mins[j] ?? MIN_COL), want));
  return now.map((x, k) => (k === i ? w : k === j ? pair - w : x));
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

/** A day as the narrow places write it (plan 29, item 10i): "12-01" in this year, else
 *  "2025-12-01" (year-month-day, as every date). The Files sidebar's date column and the note under
 *  the Library's preview. `day`: "2026-12-01…". */
export function shortDay(day: string): string {
  const d = day.slice(0, 10);
  return d.startsWith(`${new Date().getFullYear()}-`) ? d.slice(5) : d;
}

/** A moment in this computer's time zone, short: "12-03 14:02" (without `withTime`: "12-03"). */
export function shortMoment(seconds: number, withTime: boolean): string {
  return shortDay(localTime(seconds)) + (withTime ? ` ${clockTime(seconds)}` : "");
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

/** The folder a row's file is in, as a whole path ("D:/Data/2026" of "D:/Data/2026/run.lbd"). */
function folderPath(r: LibraryRow): string {
  return r.path.endsWith(r.name) ? r.path.slice(0, r.path.length - r.name.length).replace(/[\\/]+$/, "") : r.path;
}

/**
 * A cell's tooltip (plan 32, item 8), the same in every list (the Library's list and its Pictures
 * cards, the Files sidebar): the cell's whole text, which a narrow column cuts short, with more
 * where there is more. The name: the title and the file name, each on its line, then the folder
 * (a file without a title: its name and folder). The date: its other form (as written in the
 * file, or converted); a size: its exact number of bytes; a sweep: its axes' names. Undefined
 * when the cell is empty.
 */
export function cellTip(r: LibraryRow, c: LibraryColumn): string | undefined {
  let tip: string;
  switch (c) {
    case "name": {
      const lines = [r.title.trim() && r.title.trim() !== r.name ? r.title.trim() : "", r.name, folderPath(r), r.error ? `Can't be read: ${r.error}` : ""];
      tip = lines.filter(Boolean).join("\n");
      break;
    }
    case "date":
      tip = r.date_from_file ? `The file's own date (the file has no date of its own). ${createdTip(r)}` : createdTip(r);
      break;
    case "sweep":
      tip = r.sweep && r.sweep_axes ? `${r.sweep} (${r.sweep_axes})` : r.sweep;
      break;
    case "folder":
      tip = folderPath(r);
      break;
    case "size":
      tip = `${formatBytes(r.size)} (${r.size.toLocaleString("en-US")} bytes)`;
      break;
    case "star":
      tip = r.star ? "Starred" : "";
      break;
    case "comment":
      tip = r.comment; // every line (the cell shows the first)
      break;
    case "copies":
      tip = r.copies ? `The same measurement is also in ${r.copies} other ${r.copies === 1 ? "file" : "files"}` : "";
      break;
    default:
      tip = cellText(r, c);
  }
  return tip || undefined;
}
