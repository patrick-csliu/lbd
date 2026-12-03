import type { MouseEvent, ReactNode } from "react";
import { PathLine } from "./PathLine";
import "./ui.css";

/**
 * A file's head (plan 29, item 10a), the same on every page that shows one file (Explore,
 * Figure, a picture, a style file): a compact bar with the file's title, its path (shown while
 * there is room, `PathLine`), a status (a measurement's), and the page's own buttons at the right
 * end: its main action as a text button (Open in Figure, Open in Explore, Plot), the others as
 * icon buttons (folder, info, labels, ⋯). A page passes only what is its own, never a style.
 */
export function FileHead({
  title,
  path,
  lead,
  status,
  actions,
  onContextMenu,
}: {
  title: string;
  /** none: a head of several files or of a list (the Library's "3 files selected") */
  path?: string;
  /** before the title: the Library's star */
  lead?: ReactNode;
  status?: ReactNode;
  actions?: ReactNode;
  onContextMenu?: (e: MouseEvent) => void;
}) {
  return (
    <div className="file-head-box">
      <div className="file-head-bar" onContextMenu={onContextMenu}>
        {lead}
        <h1 title={title}>{title}</h1>
        {path && <PathLine path={path} />}
        {status}
        {actions && <span className="file-head-actions">{actions}</span>}
      </div>
    </div>
  );
}
