import { copyPath } from "./fileActions";
import { useToast } from "./toast";

/** A path on one line: the folder is cut at its end when it is too long ("C:\Data\…"), the
 * file's name stays whole; the full path in the tooltip and a copy button. The Library's selected
 * file and the Figure page's file header show their path this way. */
export function PathLine({ path }: { path: string }) {
  const toast = useToast();
  const cut = Math.max(path.lastIndexOf("/"), path.lastIndexOf("\\")) + 1;
  return (
    <div className="path-line small muted" title={path}>
      <span className="path-folder">{path.slice(0, cut)}</span>
      <span className="path-name">{path.slice(cut)}</span>
      <button className="icon subtle" aria-label="Copy the path" title="Copy the path" onClick={() => copyPath(path, toast)}>
        ⧉
      </button>
    </div>
  );
}
