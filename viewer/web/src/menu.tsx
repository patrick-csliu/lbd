import type React from "react";
import type { LabelNode } from "./api";
import { LabelPathInput } from "./labelPath";
import { FormEvent, KeyboardEvent, MouseEvent, RefObject, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { focusNow, giveFocusBack, overlayRoot, useFocusReturn } from "./overlay";

/** One entry of a menu (right-click menus, the tab menus, ☰): a choice, or with `items` a submenu
 * that opens beside it (▸); "-" is a separator line. An entry with neither `onClick` nor `items`
 * is greyed: a note, e.g. "No plugin adds tools". */
export type MenuEntry =
  | {
      label: string;
      onClick?: () => void;
      danger?: boolean;
      disabled?: boolean;
      title?: string;
      /** a short greyed word after the label (e.g. "page", "window") */
      hint?: string;
      /** a tick entry: ticked or not */
      check?: boolean;
      /** a submenu, opened beside this entry on hover, a click or → */
      items?: MenuEntry[];
    }
  | "-";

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

/** A menu: the right-click menus, the tab menus and ☰ (one component, so they work the same
 * everywhere, plan 35 §1). Closes on a choice, Escape, a click or mouse-wheel scroll elsewhere,
 * or resizing; a menu taller than the window scrolls (a wheel turn in it scrolls it). An entry
 * with ▸ opens its submenu beside it on hover, on a click, or with → (and Enter or Space); ←
 * and Esc close that submenu again, ↑ ↓ Home End move in a box. A submenu that doesn't fit on
 * the right opens on the left, and in a window too narrow for both, over its menu. `opener`: the
 * button that toggles the menu (a press on it isn't a click elsewhere). */
export function ContextMenu({ menu, onClose, label, opener }: { menu: MenuAt; onClose: () => void; label?: string; opener?: RefObject<HTMLElement | null> }) {
  const ref = useRef<HTMLDivElement>(null);
  const [root] = useState(overlayRoot);
  useFocusReturn(ref);                     // closed: the focus goes back to what opened it
  // placed (and its first entry focused) when it opens or moves, not when its entries change
  const at = useMemo(() => ({ x: menu.x, y: menu.y }), [menu.x, menu.y]);
  // the focus on its first entry: after useFocusReturn has seen what had it (a child's effect runs first)
  useLayoutEffect(() => {
    ref.current?.querySelector<HTMLButtonElement>(":scope > button:not(:disabled)")?.focus();
  }, [at]);

  useEffect(() => {
    const away = (e: Event) => {
      const t = e.target as Node;
      if (!ref.current?.contains(t) && !(e.type === "mousedown" && opener?.current?.contains(t))) onClose();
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
  }, [onClose, opener]);

  // on the page's body (or in the open modal dialog): above floating windows, whatever opened it
  return createPortal(<MenuBox boxRef={ref} items={menu.items} at={at} label={label} onDone={onClose} focusFirst={0} />, root);
}

/** Where a menu box goes: at a point (the first box), or beside an entry of its menu (a submenu). */
type BoxAt = { x: number; y: number } | { entry: DOMRect; menu: DOMRect };

const EDGE = 4;            // px kept free at the window's edges
const HOVER_WAIT = 200;    // ms before a hovered entry opens or closes a submenu (time for a diagonal move to it)

/** Place a menu box inside the window: a submenu beside its entry, on the right of its menu, else
 * on the left, else (a narrow window) over its menu. */
function placeBox(el: HTMLElement, at: BoxAt) {
  // measured at the window's top left, where it has all the room: near the right edge it
  // would be measured narrower and its items wrapped (F-1803)
  el.style.left = "0px";
  el.style.top = "0px";
  const { width, height } = el.getBoundingClientRect();
  const W = window.innerWidth, H = window.innerHeight;
  let left: number, top: number;
  if ("entry" in at) {
    left = at.menu.right - 2;
    if (left + width > W - EDGE) left = at.menu.left - width + 2;
    if (left < EDGE) left = W - width - EDGE;
    top = at.entry.top - 5;                 // its first entry level with the entry (padding, border)
  } else {
    left = Math.min(at.x, W - width - EDGE);
    top = at.y;
  }
  el.style.left = `${Math.max(EDGE, left)}px`;
  el.style.top = `${Math.max(EDGE, Math.min(top, H - height - EDGE))}px`;
}

/** One box of a menu, with its open submenu beside it (inside it in the page, so a click in the
 * submenu isn't a click outside the menu, and the menu's role holds its submenus' entries). */
function MenuBox({ boxRef, items, at, label, onDone, onBack, onHover, focusFirst }: {
  boxRef?: RefObject<HTMLDivElement | null>;
  items: MenuEntry[];
  at: BoxAt;
  label?: string;
  /** close the whole menu (a choice, Esc in the first box, Tab) */
  onDone: () => void;
  /** a submenu's ← and Esc: it closes, the focus goes back to its entry */
  onBack?: () => void;
  /** the mouse came into this submenu: its menu keeps it open */
  onHover?: () => void;
  /** changed: the focus goes to the first entry (opened from the keyboard); 0: it doesn't */
  focusFirst: number;
}) {
  const own = useRef<HTMLDivElement>(null);
  const ref = boxRef ?? own;
  const [open, setOpen] = useState<{ index: number; focus: number } | null>(null);
  const timer = useRef<number | undefined>(undefined);
  const buttons = useRef<(HTMLButtonElement | null)[]>([]);
  useEffect(() => () => window.clearTimeout(timer.current), []);

  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    placeBox(el, at);
    if (focusFirst) el.querySelector<HTMLButtonElement>(":scope > button:not(:disabled)")?.focus();
  }, [at, focusFirst]);   // eslint-disable-line react-hooks/exhaustive-deps

  const later = (f: () => void) => {
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(f, HOVER_WAIT);
  };
  const openSub = (index: number, focus: boolean) => {
    window.clearTimeout(timer.current);
    setOpen((o) => ({ index, focus: focus ? (o?.focus ?? 0) + 1 : 0 }));
  };
  const back = () => {
    const i = open?.index;
    setOpen(null);
    if (i !== undefined) buttons.current[i]?.focus();
  };

  const onKeyDown = (e: KeyboardEvent) => {
    // a key in a submenu is that box's (it is inside this one in the page)
    if ((e.target as HTMLElement).closest("[role=menu]") !== ref.current) return;
    const list = [...(ref.current?.querySelectorAll<HTMLButtonElement>(":scope > button:not(:disabled)") ?? [])];
    const i = list.indexOf(document.activeElement as HTMLButtonElement);
    const at = buttons.current.indexOf(document.activeElement as HTMLButtonElement);
    const entry = at >= 0 ? items[at] : undefined;
    if (e.key === "Escape") (onBack ?? onDone)();
    else if (e.key === "ArrowLeft" && onBack) onBack();
    else if (e.key === "ArrowRight" && entry && entry !== "-" && entry.items) openSub(at, true);
    else if (e.key === "ArrowDown") list[(i + 1) % list.length]?.focus();
    else if (e.key === "ArrowUp") list[(i - 1 + list.length) % list.length]?.focus();
    else if (e.key === "Home") list[0]?.focus();
    else if (e.key === "End") list[list.length - 1]?.focus();
    else if (e.key === "Tab") onDone();
    else return;
    e.preventDefault();
    e.stopPropagation();                   // one Esc closes one thing: not also a drawer under it
  };

  const sub = open !== null ? items[open.index] : undefined;
  const subButton = open !== null ? buttons.current[open.index] : null;
  const subAt = useMemo<BoxAt | null>(
    () => (subButton && ref.current ? { entry: subButton.getBoundingClientRect(), menu: ref.current.getBoundingClientRect() } : null),
    [open?.index, subButton],   // eslint-disable-line react-hooks/exhaustive-deps
  );

  return (
    <div
      ref={ref}
      className="context-menu"
      role="menu"
      aria-label={label}
      onKeyDown={onKeyDown}
      onContextMenu={(e) => e.preventDefault()}
      onMouseEnter={() => {
        window.clearTimeout(timer.current);
        onHover?.();
      }}
    >
      {items.map((item, i) => {
        if (item === "-") return <div key={i} className="menu-separator" role="separator" />;
        const hasSub = !!item.items;
        return (
          <button
            key={i}
            ref={(b) => {
              buttons.current[i] = b;
            }}
            role={item.check === undefined ? "menuitem" : "menuitemcheckbox"}
            aria-checked={item.check}
            aria-haspopup={hasSub ? "menu" : undefined}
            aria-expanded={hasSub ? open?.index === i : undefined}
            className={[item.danger ? "danger" : "", hasSub && open?.index === i ? "open" : ""].filter(Boolean).join(" ") || undefined}
            disabled={item.disabled || (!item.onClick && !hasSub)}
            title={item.title}
            onMouseEnter={() => later(() => (hasSub ? openSub(i, false) : setOpen(null)))}
            onClick={(e) => {
              if (hasSub) return openSub(i, e.detail === 0);   // detail 0: Enter or Space, the focus goes in
              onDone();
              item.onClick?.();
            }}
          >
            {item.check !== undefined && <span className="menu-check" aria-hidden>{item.check ? "✓" : ""}</span>}
            <span className="menu-label">{item.label}</span>
            {item.hint && <span className="menu-hint">{item.hint}</span>}
            {hasSub && <span className="menu-arrow" aria-hidden>▸</span>}
          </button>
        );
      })}
      {sub && sub !== "-" && sub.items && subAt && (
        <MenuBox
          key={open!.index}
          items={sub.items}
          at={subAt}
          label={sub.label}
          onDone={onDone}
          onBack={back}
          onHover={() => window.clearTimeout(timer.current)}
          focusFirst={open!.focus}
        />
      )}
    </div>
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
