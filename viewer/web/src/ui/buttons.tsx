// The two buttons drawn as × (plan 29, item 10g), one look each, from the icon set (never a text
// character standing in for an icon):
// - RemoveButton: removes one item of a list (a colour, a cursor, an annotation), beside it;
// - CloseButton: closes a window, a dialog or a panel, at its top right.
// Each says what it removes or closes, in its tooltip and to screen readers.

import { Icon } from "../icons";
import "./ui.css";

export function RemoveButton({ what, onClick, disabled, title }: { what: string; onClick: () => void; disabled?: boolean; title?: string }) {
  const words = title ?? `Remove ${what}`;
  return (
    <button type="button" className="remove-button" aria-label={`Remove ${what}`} title={words} disabled={disabled} onClick={onClick}>
      <Icon name="close" />
    </button>
  );
}

export function CloseButton({ what, onClick }: { what: string; onClick: () => void }) {
  return (
    <button type="button" className="close-button" aria-label={`Close ${what}`} title={`Close ${what}`} onClick={onClick}>
      <Icon name="close" />
    </button>
  );
}
