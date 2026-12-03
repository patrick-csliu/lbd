import { Icon } from "./icons";

// Links into the documentation. The viewer serves the built docs site at /docs/ (offline).

/** URL of a documentation page, e.g. docsUrl("styles/settings.html", "frame"). */
export function docsUrl(page = "index.html", anchor?: string): string {
  return `/docs/${page}${anchor ? `#${anchor}` : ""}`;
}

/** A small help icon (a "?" in a circle, the icon set's `help`) that opens a documentation page in a
 * new tab: the same icon wherever help is offered (plan 29, item 10g). */
export function HelpLink({ page, anchor, topic }: { page: string; anchor?: string; topic: string }) {
  return (
    <a className="help-link" href={docsUrl(page, anchor)} target="_blank" rel="noopener" title={`Help: ${topic}`} aria-label={`Help: ${topic}`}>
      <Icon name="help" />
    </a>
  );
}
