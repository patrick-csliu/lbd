import type React from "react";
import type { LabelNode } from "./api";
import { LabelPathInput } from "./labelPath";
import { FormEvent, KeyboardEvent, MouseEvent, RefObject, useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { focusNow, giveFocusBack, overlayRoot, useFocusReturn } from "./overlay";

/** One entry of a right-click menu; "-" is a separator line. */
export type MenuEntry = { label: string; onClick: () => void; danger?: boolean; disabled?: boolean; title?: string } | "-";

export interface MenuAt {
  x: number;
  y: number;
  items: MenuEntry[];
}

/** Where to open a menu: at the mouse, or (keyboard: Menu key, Shift+F10) under the focused row. */
export function menuAt(e: MouseEvent | KeyboardEvent, items: MenuEntry[]): MenuAt {
  if ("clientX" in e && e.type === "contextmenu" && (e.clientX || e.clientY)) return { x: e.clientX, y: e.clientY, items };
  const r = (e.currentTarget as HTMLElement).getBoundingClientRect();
  return { x: r.left + 24, y: r.bottom, items };
}

/** True for the keys that open a context menu from the keyboard. */
export function isMenuKey(e: KeyboardEvent): boolean {
  return e.key === "ContextMenu" || (e.key === "F10" && e.shiftKey);
}

/** The pop-ups open now, the newest last (F-1217): Esc closes the newest one also while the focus
 * is outside it (on its button, or wherever you went), unless the Esc is for another overlay. */
const openPopups: { box: RefObject<HTMLElement | null>; close: () => void }[] = [];
if (typeof window !== "undefined") {
  window.addEventListener(
    "keydown",
    (e) => {
      const top = openPopups[openPopups.length - 1];
      if (e.key !== "Escape" || e.defaultPrevented || !top) return;
      const box = top.box.current;
      const t = e.target instanceof Element ? e.target : null;
      if (box && t && box.contains(t)) return;                           // its own key handler below
      const other = t?.closest("dialog[open], .context-menu, .floating");
      if (other && !(box && other.contains(box))) return;               // a menu or window on top
      e.preventDefault();
      e.stopPropagation();                                               // not also the page's Esc
      top.close();
    },
    true,
  );
}

/** A popover that closes like a menu: on a mouse press outside it (except on `opener`, the button
 * that toggles it) and on Escape (inside it, on its button or anywhere on the page), giving the
 * focus back to what had it when it opened. The Escape doesn't go on to the page (e.g. to clear
 * the Library's selection). */
export function useOutsideClose(ref: RefObject<HTMLElement | null>, onClose: () => void, opener?: RefObject<HTMLElement | null>) {
  const close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    const entry = { box: ref, close: () => close.current() };
    openPopups.push(entry);
    const before = focusNow().filter((el) => !ref.current?.contains(el));
    const away = (e: Event) => {
      const t = e.target as Node;
      if (ref.current?.contains(t) || opener?.current?.contains(t)) return;
      close.current();
    };
    document.addEventListener("mousedown", away, true);
    return () => {
      openPopups.splice(openPopups.indexOf(entry), 1);
      document.removeEventListener("mousedown", away, true);
      // back to the opener when the focus was inside (or nowhere); not when the user clicked elsewhere
      const now = document.activeElement;
      if (!now || now === document.body) giveFocusBack(opener?.current ? [opener.current, ...before] : before);
    };
  }, [ref, opener]);
  return (e: KeyboardEvent) => {
    if (e.key !== "Escape") return;
    e.stopPropagation();
    e.preventDefault();
    close.current();
  };
}

/** A small floating box (help, a picker) that closes as `useOutsideClose` says. */
export function Popover({ onClose, opener, className, label, children }: { onClose: () => void; opener?: RefObject<HTMLElement | null>; className: string; label: string; children: React.ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  const onKeyDown = useOutsideClose(ref, onClose, opener);
  return (
    <div ref={ref} className={className} role="dialog" aria-label={label} onKeyDown={onKeyDown}>
      {children}
    </div>
  );
}

/** A right-click menu. Closes on a choice, Escape, a click or mouse-wheel scroll elsewhere, or
 * resizing; a menu taller than the window scrolls (a wheel turn in it scrolls it). */
export function ContextMenu({ menu, onClose }: { menu: MenuAt; onClose: () => void }) {
  const ref = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState({ left: menu.x, top: menu.y });
  const [root] = useState(overlayRoot);
  useFocusReturn(ref);                     // closed: the focus goes back to what opened it

  // Keep the menu inside the window, and put the focus on its first item.
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    // measured at the window's top left, where it has all the room: near the right edge it
    // would be measured narrower and its items wrapped (F-1803)
    el.style.left = "0px";
    el.style.top = "0px";
    const { width, height } = el.getBoundingClientRect();
    const at = {
      left: Math.max(4, Math.min(menu.x, window.innerWidth - width - 4)),
      top: Math.max(4, Math.min(menu.y, window.innerHeight - height - 4)),
    };
    el.style.left = `${at.left}px`;                // also when the state is already this
    el.style.top = `${at.top}px`;
    setPos(at);
    el.querySelector<HTMLButtonElement>("button:not(:disabled)")?.focus();
  }, [menu]);

  useEffect(() => {
    const away = (e: Event) => {
      if (!ref.current?.contains(e.target as Node)) onClose();
    };
    const close = () => onClose();
    document.addEventListener("mousedown", away, true);
    document.addEventListener("wheel", away, true); // scrolling by the user; layout scrolls are ignored
    window.addEventListener("resize", close);
    window.addEventListener("blur", close);
    return () => {
      document.removeEventListener("mousedown", away, true);
      document.removeEventListener("wheel", away, true);
      window.removeEventListener("resize", close);
      window.removeEventListener("blur", close);
    };
  }, [onClose]);

  const onKeyDown = (e: KeyboardEvent) => {
    const buttons = [...(ref.current?.querySelectorAll<HTMLButtonElement>("button:not(:disabled)") ?? [])];
    const i = buttons.indexOf(document.activeElement as HTMLButtonElement);
    if (e.key === "Escape") onClose();
    else if (e.key === "ArrowDown") buttons[(i + 1) % buttons.length]?.focus();
    else if (e.key === "ArrowUp") buttons[(i - 1 + buttons.length) % buttons.length]?.focus();
    else if (e.key === "Tab") onClose();
    else return;
    e.preventDefault();
    e.stopPropagation();                   // one Esc closes one thing: not also a drawer under it
  };

  // on the page's body (or in the open modal dialog): above floating windows, whatever opened it
  return createPortal(
    <div ref={ref} className="context-menu" role="menu" style={pos} onKeyDown={onKeyDown} onContextMenu={(e) => e.preventDefault()}>
      {menu.items.map((item, i) =>
        item === "-" ? (
          <div key={i} className="menu-separator" role="separator" />
        ) : (
          <button
            key={i}
            role="menuitem"
            className={item.danger ? "danger" : ""}
            disabled={item.disabled}
            title={item.title}
            onClick={() => {
              onClose();
              item.onClick();
            }}
          >
            {item.label}
          </button>
        ),
      )}
    </div>,
    root,
  );
}

export interface ConfirmRequest {
  title: string;
  text?: string;
  /** The button that applies the change, e.g. "Rename". */
  action: string;
  danger?: boolean;
  /** A text box, e.g. for the new name: its first value, the part to select, and a check. With
   * `labels`, a label's path box with suggestions (LabelPathInput); `hint` says what the value
   * means ("under Lab A › Qubit team"). */
  input?: { value: string; selectEnd?: number; check: (value: string) => string | null; labels?: LabelNode[]; hint?: (value: string) => string };
  /** More than a line of text: e.g. counts, or a long name on a line of its own. */
  body?: React.ReactNode;
  /** Choices above the text box (e.g. "Put under" a group, "Kept in" a folder): each a list, its
   * first value, and a label. Their values are given to onConfirm, in order. */
  choices?: { label: string; options: { value: string; label: string }[]; value: string }[];
  /** Do the change. If it throws, the message is shown in the dialog and it stays open. */
  onConfirm: (value: string, choices: string[]) => Promise<void> | void;
  /** An optional third choice next to Cancel, e.g. "Reload" beside "Overwrite". */
  secondary?: { label: string; onClick: () => Promise<void> | void };
}

/** A modal dialog that asks before a change is applied. Cancel is the default button. */
export function ConfirmDialog({ request, onClose }: { request: ConfirmRequest; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useFocusReturn(ref);
  const inputRef = useRef<HTMLInputElement>(null);
  const [value, setValue] = useState(request.input?.value ?? "");
  const [chosen, setChosen] = useState<string[]>(() => (request.choices ?? []).map((c) => c.value));
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const problem = request.input ? request.input.check(value) : null;
  // A new question can come while the last one's action is still running (e.g. two settings
  // changed quickly): it starts afresh, and the last action, when it ends, doesn't close it.
  const current = useRef(request);
  current.current = request;
  const [shown, setShown] = useState(request);
  if (shown !== request) {
    setShown(request);
    setValue(request.input?.value ?? "");
    setChosen((request.choices ?? []).map((c) => c.value));
    setError(null);
    setBusy(false);
  }

  useEffect(() => {
    ref.current?.showModal();
    const input = inputRef.current;
    if (input) {
      input.focus();
      input.setSelectionRange(0, request.input?.selectEnd ?? input.value.length);
    }
  }, [request]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (problem || busy) return;
    setBusy(true);
    const asked = request;
    try {
      await asked.onConfirm(value, chosen);
      if (current.current === asked) onClose();
    } catch (err) {
      if (current.current !== asked) return; // another question is shown now
      setError((err as Error).message);
      setBusy(false);
    }
  };

  return (
    <dialog ref={ref} className="confirm-dialog" onCancel={onClose} aria-labelledby="confirm-title">
      <form onSubmit={submit}>
        <h3 id="confirm-title">{request.title}</h3>
        {request.text && <p>{request.text}</p>}
        {request.body}
        {(request.choices ?? []).map((c, i) => (
          <label key={c.label} className="dialog-choice">
            {c.label}{" "}
            <select value={chosen[i]} onChange={(e) => setChosen((old) => old.map((v, k) => (k === i ? e.target.value : v)))}>
              {c.options.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </label>
        ))}
        {request.input?.labels && (
          <LabelPathInput
            nodes={request.input.labels}
            value={value}
            onChange={(v) => {
              setValue(v);
              setError(null);
            }}
            label={request.title}
            autoFocus={false}
            inputRef={inputRef}
          />
        )}
        {request.input?.hint && !problem && <p className="dialog-hint muted small">{request.input.hint(value)}</p>}
        {request.input && !request.input.labels && (
          <input
            ref={inputRef}
            value={value}
            onChange={(e) => {
              setValue(e.target.value);
              setError(null);
            }}
            aria-label={request.title}
            aria-invalid={!!problem}
          />
        )}
        {(problem || error) && <p className="dialog-error">{error ?? problem}</p>}
        <div className="dialog-buttons">
          {/* Without a text box, Cancel has the focus, so pressing Enter changes nothing. */}
          <button type="button" onClick={onClose} autoFocus={!request.input}>
            Cancel
          </button>
          {request.secondary && (
            <button
              type="button"
              disabled={busy}
              onClick={async () => {
                await request.secondary!.onClick();
                onClose();
              }}
            >
              {request.secondary.label}
            </button>
          )}
          <button type="submit" className={request.danger ? "danger" : "primary"} disabled={!!problem || busy}>
            {request.action}
          </button>
        </div>
      </form>
    </dialog>
  );
}

/** The name of the system's file manager and trash, for menu labels. */
export function systemNames(platform: string): { fileManager: string; trash: string } {
  if (platform === "win32") return { fileManager: "Explorer", trash: "Recycle Bin" };
  if (platform === "darwin") return { fileManager: "Finder", trash: "Trash" };
  return { fileManager: "file manager", trash: "Trash" };
}
