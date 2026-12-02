import { copyPath } from "../fileActions";
import { Icon } from "../icons";
import { useToast } from "../toast";
import "./ui.css";

/** A file's path on one line, the same everywhere (plan 29, item 10e): the folder is cut at its
 * end when it is too long ("C:\Data\…"), the file's name stays whole; the full path in the
 * tooltip, and a copy button. Every file head (`FileHead`) and the Library's selected file show
 * their path this way. */
export function PathLine({ path }: { path: string }) {
  const toast = useToast();
  const cut = Math.max(path.lastIndexOf("/"), path.lastIndexOf("\\")) + 1;
  return (
    <div className="path-line small muted" title={path}>
      <span className="path-folder">{path.slice(0, cut)}</span>
      <span className="path-name">{path.slice(cut)}</span>
      <button className="ib path-copy" aria-label="Copy the path" title="Copy the path" onClick={() => void copyPath(path, toast)}>
        <Icon name="copy" />
      </button>
    </div>
  );
}
