// This browser tab as one of the viewer's open pages. The rules live on the server
// (viewer/src/lbd_viewer/pages.py); this file keeps the page connected to them:
//   - register (a number: Page 1, 2, ...), and report focus, so files go to the page used last;
//   - listen for commands (open, show, transfer, events, the page list) and hand them to the App,
//     one at a time, in order. Each poll confirms the commands received before (`after`), so a
//     command whose answer got lost on the way is sent again, never skipped;
//   - one long poll per browser, not per page (F-1800): a browser opens at most six connections to
//     the viewer, shared by all its tabs, and six pages each waiting in a poll of their own left
//     none for anything else (a seventh page didn't even load). The pages of one browser choose a
//     leader with the Web Locks API; the leader polls for all of them and hands each page its
//     commands over a BroadcastChannel. When the leader's tab closes, its lock goes to another page,
//     which takes over at once. Each page holds a lock of its own while it listens: a tab that
//     crashed lets go of it, and the leader says goodbye for it. (A browser without Web Locks or
//     BroadcastChannel: each page polls for itself, as before.)
//   - after sleep (laptop, frozen background tab) the viewer may have dropped the page: register
//     anew and let the App re-check its tabs (some may now be open in another page);
//   - say goodbye when the tab closes, so its files are free at once, and stop: a closing tab
//     must never register again (the answer "page gone" to its last poll can still arrive while
//     it closes; registering then left a ghost page that other pages offered as a target).
import { useEffect, useRef, useState } from "react";
import { api, ApiError, PageCommand, sessionToken } from "./api";

export interface PageInfo {
  id: string;
  number: number;
}

export interface PageHandlers {
  /** Handle one command; the next one waits until this resolves (commands keep their order). */
  onCommand: (page: PageInfo, command: PageCommand) => Promise<void> | void;
  /** The page was registered. `again`: after being dropped (sleep); re-check the open tabs. */
  onRegistered: (page: PageInfo, again: boolean) => Promise<void> | void;
  /** Handling a command failed (a bug): say so. The command counts as handled, so it isn't
   *  sent again and again. */
  onCommandFailed: (command: PageCommand, error: unknown) => void;
}

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));
const backoff = (failures: number) => Math.min(10_000, 500 * 2 ** failures);

// ---- one long poll for the whole browser (F-1800) ------------------------------------------------

/** What a page tells the browser's poll it wants: its commands, and to hear when it is gone. */
interface Listener {
  page: string;
  received: () => number; // the id of the last command it received
  deliver: (command: PageCommand) => void;
  gone: () => void; // the viewer doesn't know the page any more: register again
}

type Message =
  | { t: "join"; page: string; last: number } // a page listens (or answers "who")
  | { t: "leave"; page: string } // a page stopped listening
  | { t: "who" } // a new leader asks the pages to say they are there
  | { t: "cmd"; page: string; command: PageCommand } // the leader hands a page its command
  | { t: "gone"; page: string }; // the leader: the viewer doesn't know this page

const LOCK_CHECK_MS = 2000;

/** The pages of this browser tab's document and their share in the browser's one long poll. */
class BrowserPoll {
  private readonly prefix: string;
  private readonly channel: BroadcastChannel;
  private mine: Listener | null = null;
  private releaseMine: (() => void) | null = null;
  /** Every page of this browser that said it listens (each document keeps the list, so a new
   *  leader knows whom to check). */
  private readonly peers = new Set<string>();
  // the leader's side
  private leading = false;
  private known = new Map<string, number>(); // page -> id of the last command handed to it
  private generation = 0;
  private failures = 0;
  private denied = false;
  private stopLeading: (() => void) | null = null;
  private polling: AbortController | null = null;
  private lockCheck = 0;
  private leaderRequest: AbortController | null = null;

  constructor(token: string) {
    this.prefix = `lbd-viewer-${token}`;
    this.channel = new BroadcastChannel(`${this.prefix}-pages`);
    this.channel.onmessage = (e: MessageEvent<Message>) => this.receive(e.data);
  }

  /** Take part: wait for the leader's lock (now, or when the leader's tab goes). */
  start() {
    if (this.leaderRequest) return;
    const request = new AbortController();
    this.leaderRequest = request;
    navigator.locks
      .request(`${this.prefix}-leader`, { signal: request.signal }, () => new Promise<void>((resolve) => this.lead(resolve)))
      .catch(() => undefined); // given up (the tab is leaving): nothing to do
  }

  /** The tab is leaving (closing, or going into the back/forward cache): let go of everything. */
  stop() {
    this.unlisten();
    this.leaderRequest?.abort();
    this.leaderRequest = null;
    this.stopLeading?.();
  }

  /** This document's page listens; returns the function that stops it. */
  listen(listener: Listener): () => void {
    this.unlisten();
    this.mine = listener;
    navigator.locks
      .request(`${this.prefix}-page-${listener.page}`, () =>
        new Promise<void>((resolve) => {
          if (this.mine !== listener) return resolve(); // replaced before the lock came
          this.releaseMine = resolve;
          this.peers.add(listener.page);
          this.post({ t: "join", page: listener.page, last: listener.received() });
          if (this.leading) this.join(listener.page, listener.received());
        }),
      )
      .catch(() => undefined);
    return () => {
      if (this.mine === listener) this.unlisten();
    };
  }

  private unlisten() {
    const mine = this.mine;
    this.mine = null;
    this.releaseMine?.();
    this.releaseMine = null;
    if (!mine) return;
    this.peers.delete(mine.page);
    this.post({ t: "leave", page: mine.page });
    if (this.leading) this.known.delete(mine.page);
  }

  private post(message: Message) {
    try {
      this.channel.postMessage(message);
    } catch {
      /* the channel is closed (the tab is closing) */
    }
  }

  /** A message from another tab of this browser (or from this one, when it leads). */
  private receive(m: Message) {
    switch (m.t) {
      case "join":
        this.peers.add(m.page);
        if (this.leading) this.join(m.page, m.last);
        return;
      case "leave":
        this.peers.delete(m.page);
        if (this.leading) this.known.delete(m.page); // it said goodbye: its poll ends ("gone")
        return;
      case "who":
        if (this.mine && this.releaseMine) this.post({ t: "join", page: this.mine.page, last: this.mine.received() });
        return;
      case "cmd":
        if (this.mine?.page === m.page) this.mine.deliver(m.command);
        return;
      case "gone":
        if (this.mine?.page === m.page) this.mine.gone();
        return;
    }
  }

  /** Send to a page: this document's own directly, the others over the channel. */
  private toPage(m: Message & { page: string }) {
    if (this.mine?.page === m.page) this.receive(m);
    else this.post(m);
  }

  // ---- the leader ----------------------------------------------------------------------------

  private lead(resolve: () => void) {
    this.leading = true;
    this.known = new Map();
    this.stopLeading = () => {
      this.leading = false;
      this.stopLeading = null;
      this.generation += 1; // a poll still answering doesn't start another
      this.polling?.abort();
      this.polling = null;
      window.clearInterval(this.lockCheck);
      resolve();
    };
    if (this.mine && this.releaseMine) this.known.set(this.mine.page, this.mine.received());
    for (const p of this.peers) if (!this.known.has(p)) this.known.set(p, 0);
    this.post({ t: "who" }); // the others say they are there, with their last command
    this.lockCheck = window.setInterval(() => void this.checkLocks(), LOCK_CHECK_MS);
    // the pages whose tab is gone (the old leader's, if it crashed) first: never polled for again
    void this.checkLocks().then(() => this.poll());
  }

  private join(page: string, last: number) {
    this.known.set(page, Math.max(this.known.get(page) ?? 0, last));
    this.poll(); // a new poll with this page in it (it ends the one waiting now, on the viewer)
  }

  /** A tab that crashed or was killed lets go of its page's lock: say goodbye for it, so the other
   *  pages stop offering it at once. */
  private async checkLocks() {
    if (!this.leading) return;
    let held: Set<string>;
    try {
      const state = await navigator.locks.query();
      held = new Set((state.held ?? []).map((l) => l.name ?? ""));
    } catch {
      return;
    }
    let changed = false;
    for (const page of [...this.known.keys()]) {
      if (page === this.mine?.page || held.has(`${this.prefix}-page-${page}`)) continue;
      this.known.delete(page);
      this.peers.delete(page);
      api.pageBye(page);
      changed = true;
    }
    if (changed) this.poll();
  }

  /** Ask the viewer for the commands of every page known; the newest poll goes on. */
  private async poll() {
    if (!this.leading || this.denied) return;
    const generation = ++this.generation;
    if (!this.known.size) return; // nobody listens: a page that joins starts it again
    const afters = Object.fromEntries(this.known);
    const request = new AbortController();
    this.polling = request;
    try {
      const r = await api.pagesPoll(afters, 25, request.signal);
      this.failures = 0;
      for (const page of r.gone) {
        if (!this.known.has(page)) continue;
        this.known.delete(page);
        this.toPage({ t: "gone", page }); // it registers again, and joins with its new id
      }
      for (const [page, command] of Object.entries(r.commands)) {
        const handed = this.known.get(page);
        if (handed === undefined || command.id <= handed) continue; // left meanwhile, or handed already
        this.known.set(page, command.id); // the next poll confirms it
        this.toPage({ t: "cmd", page, command });
      }
    } catch (e) {
      if (generation !== this.generation) return; // replaced by a newer poll, or no longer leading
      if (e instanceof ApiError && e.status === 403) {
        this.denied = true; // the session is gone: every page says so (its own requests fail)
        return;
      }
      this.failures += 1; // the viewer restarting, or a network hiccup: wait, then retry
      await wait(backoff(this.failures));
    }
    if (generation === this.generation) this.poll();
  }
}

let shared: BrowserPoll | null | undefined;

/** The browser's one long poll, or null where the browser can't share one (each page polls). */
function browserPoll(): BrowserPoll | null {
  if (shared === undefined) {
    const can = typeof BroadcastChannel !== "undefined" && typeof navigator !== "undefined" && !!navigator.locks;
    shared = can ? new BrowserPoll(sessionToken()) : null;
  }
  return shared;
}

// ---- the page --------------------------------------------------------------------------------------

/** Register this tab as a page and keep it connected; returns the page once registered. */
export function usePage(handlers: PageHandlers): PageInfo | null {
  const [page, setPage] = useState<PageInfo | null>(null);
  const handlersRef = useRef(handlers);
  handlersRef.current = handlers;

  useEffect(() => {
    let stopped = false; // the App is done with this page (React unmount)
    let leaving = false; // the tab is closing, or going into the back/forward cache
    let current: PageInfo | null = null;
    let received = 0; // id of the last command received: the next poll confirms it
    let queue: PageCommand[] = []; // received, not handled yet (one at a time, in order)
    let working = false;
    let unlisten: (() => void) | null = null;
    const poll = browserPoll();

    // Until onRegistered is done (it opens the files the address asks for, which takes requests),
    // commands wait; but the page listens at once (F-2007: a page counts as gone when its first
    // poll is late, so on a slow connection a new page's tabs showed 🔒 "no longer connected").
    let ready: Promise<void> = Promise.resolve();

    const register = async (again: boolean, listen: () => void) => {
      unlisten?.();
      unlisten = null;
      const r = await api.registerPage();
      current = { id: r.page, number: r.number };
      received = 0;
      queue = [];
      setPage(current);
      document.title = `LBD Viewer · Page ${current.number}`;
      const page = current;
      let done!: () => void;
      ready = new Promise<void>((resolve) => (done = resolve));
      listen();
      try {
        await handlersRef.current.onRegistered(page, again);
      } finally {
        done();
      }
    };

    /** A command arrived (from the browser's poll, or this page's own): handle it in its turn. */
    const deliver = (command: PageCommand) => {
      if (command.id <= received || stopped || leaving) return; // sent again: handled already
      received = command.id;
      queue.push(command);
      void work();
    };
    const work = async () => {
      if (working) return;
      working = true;
      await ready;
      while (queue.length && !stopped && !leaving && current) {
        const command = queue.shift()!;
        try {
          await handlersRef.current.onCommand(current, command);
        } catch (e) {
          handlersRef.current.onCommandFailed(command, e);
        }
      }
      working = false;
    };

    const focus = () => {
      if (current) api.pageFocus(current.id).catch(() => undefined);
    };
    const visible = () => document.visibilityState === "visible" && focus();
    const bye = () => {
      leaving = true;
      unlisten?.();
      unlisten = null;
      poll?.stop();
      if (current) api.pageBye(current.id);
    };
    // Back from the back/forward cache: the goodbye was said, so join again as a new page.
    const back = (e: PageTransitionEvent) => {
      if (!e.persisted || stopped) return;
      leaving = false;
      void join(true);
    };

    /** Register, then listen: through the browser's poll, or by polling itself. */
    const join = async (again: boolean) => {
      const listen = () => {
        if (stopped || leaving || !current) return;
        if (poll) {
          poll.start();
          listenShared();
        } else void pollAlone();
      };
      try {
        await register(again, listen);
        focus();
      } catch {
        return; // no session: the App shows why (its state request fails the same way)
      }
    };

    const listenShared = () => {
      if (!poll || !current) return;
      const me = current;
      unlisten = poll.listen({
        page: me.id,
        received: () => received,
        deliver: (command) => current === me && deliver(command),
        gone: () => {
          // dropped while asleep: back as a new page, unless closing
          if (current !== me || stopped || leaving) return;
          register(true, listenShared).catch(() => undefined);
        },
      });
    };

    const pollAlone = async () => {
      let failures = 0;
      while (!stopped && !leaving && current) {
        try {
          const command = await api.pageNext(current.id, received);
          failures = 0;
          if (command) deliver(command);
        } catch (e) {
          if (stopped || leaving) return;
          if (e instanceof ApiError && e.status === 404) {
            await register(true, () => undefined).catch(() => undefined); // dropped while asleep: back as a new page
            continue;
          }
          if (e instanceof ApiError && e.status === 403) return; // session gone: the App says so
          failures += 1; // the viewer restarting, or a network hiccup: wait, then retry
          await wait(backoff(failures));
        }
      }
    };

    window.addEventListener("focus", focus);
    document.addEventListener("visibilitychange", visible);
    window.addEventListener("pagehide", bye);
    window.addEventListener("pageshow", back);
    void join(false);
    return () => {
      stopped = true;
      window.removeEventListener("focus", focus);
      document.removeEventListener("visibilitychange", visible);
      window.removeEventListener("pagehide", bye);
      window.removeEventListener("pageshow", back);
      bye();
    };
  }, []);

  return page;
}

let flashing: number | null = null;

/** Ask for the user's attention: bring the window forward if the browser allows it; otherwise
 *  flash the tab's title ("● message") until the page is looked at. */
export function attention(message: string) {
  window.focus();
  if (document.hasFocus() || flashing !== null) return;
  const title = document.title;
  let on = false;
  flashing = window.setInterval(() => {
    on = !on;
    document.title = on ? `● ${message}` : title;
  }, 900);
  const stop = () => {
    if (flashing !== null) window.clearInterval(flashing);
    flashing = null;
    document.title = title;
    window.removeEventListener("focus", stop);
  };
  window.addEventListener("focus", stop);
}
