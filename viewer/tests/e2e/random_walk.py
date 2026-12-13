"""Seeded random runs in a real browser (layer 2 of the check-2 oracles, docs/developers/testing.md).

A run is a seed and a number of steps. Each step picks an action at random (with weights) from
the page's list, does it as a user would, waits until the page is quiet, and then checks every
oracle below. The first broken oracle fails the test with the seed, the steps done so far and
the command that replays it: the same seed always takes the same steps.

    walk = Walk(page, seed, steps=20, test="viewer/tests/e2e/test_random_figure_e2e.py::test_figure[3]")
    walk.run([(3, open_a_file), (2, toggle_a_control), ...], extra_checks=[...])

An action is `fn(walk) -> str | None`: what it did, in words (logged), or None when it found
nothing to do (logged as skipped). The oracles every page shares (`Watch` and `page_problems`):

- C12.1  no error in the page (an uncaught exception, console.error) and no server error (5xx);
- C9.3   no programmer's text in a visible message (an error box, a toast, a note);
- C9.4   no note shown twice;
- C13.3 / C4.1  the page fits its window: never a sideways scroll, and the Explore and Figure
         workspaces never scroll at all;
- C10.4  no doubled unit prefix anywhere on the page ("125 mmm", "kkHz").

LBD_RANDOM_SEEDS ("1,2,9") and LBD_RANDOM_STEPS override the seeds and steps of every run, to try
more once (`seeds()`, `steps()`).
"""

from __future__ import annotations

import os
import random
import re
import sys
import time
from pathlib import Path
from typing import Callable, List, Optional, Sequence, Tuple

import pytest
from playwright.sync_api import Page

# The fast oracles' files and their list of programmer's words: one place for both layers.
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tests" / "oracles"))
import fixtures  # noqa: E402
from helpers import PROGRAMMER_TEXT  # noqa: E402

# Requests that run all the time by themselves (long polls, heartbeats, status checks): a page is
# quiet when nothing else is in flight.
BACKGROUND = ("/api/pages", "/api/heartbeat", "/api/library/status", "/api/summaries", "/api/live",
              "/api/changes", "/api/updates", "/api/library/preview", "/api/screen", "/api/output")
DOUBLED_PREFIX = re.compile(r"\d\s?(mm|µµ|kk|MM|GG|nn|pp|mµ|µm)(V|Hz|s|A|K|W)\b|\b(mmm|kkHz|µmV)\b")


def write_files(folder: Path, ids: Sequence[str] = ()) -> List[str]:
    """The check-2 fixture files `ids` (tests/oracles/fixtures.py; all when empty) in `folder`:
    their file names."""
    return [p.name for p in fixtures.write_all(folder, ids).values()]


def seeds(default: Sequence[int], failing: Optional[dict] = None) -> list:
    """The seeds to run, as pytest parameters. `failing` ({seed: "F-xxxx"}): seeds that fail today
    because of a known finding, marked xfail strict (helpers.known), so a fix makes them pass and
    the mark goes. Seeds from LBD_RANDOM_SEEDS carry no marks: any failure there shows."""
    from helpers import known

    text = os.environ.get("LBD_RANDOM_SEEDS", "")
    if text.strip():
        return [int(s) for s in text.split(",") if s.strip()]
    failing = failing or {}
    unknown = sorted(set(failing) - set(default))
    assert not unknown, f"known failures for seeds this run doesn't have: {unknown}"
    return [pytest.param(s, id=str(s), marks=known(failing[s])) if s in failing else s for s in default]


def steps(default: int = 20) -> int:
    return int(os.environ.get("LBD_RANDOM_STEPS", default))


class Watch:
    """What a page did that it must never do, collected as it happens: page errors, console
    errors and answers >= 500. `in_flight` counts the requests the page waits for."""

    def __init__(self, page: Page):
        self.page = page
        self.problems: List[str] = []
        self.in_flight = 0
        self.last_change = time.monotonic()
        page.on("pageerror", self._page_error)
        page.on("console", self._console)
        page.on("response", self._response)
        page.on("request", lambda r: self._count(r, +1))
        page.on("requestfinished", lambda r: self._count(r, -1))
        page.on("requestfailed", lambda r: self._count(r, -1))

    def _page_error(self, e) -> None:
        where = [ln.strip() for ln in (getattr(e, "stack", "") or "").splitlines()[1:4]]
        self.problems.append(f"C12.1 page error: {e}" + (f" ({' / '.join(where)})" if where else ""))

    def _console(self, msg) -> None:
        # the browser's own line for an answer it got (4xx included) isn't the page's error
        if msg.type == "error" and "Failed to load resource" not in msg.text:
            self.problems.append(f"C12.1 console error: {msg.text[:300]}")

    def _response(self, r) -> None:
        if r.status >= 500:
            self.problems.append(f"C12.1 server error {r.status} on {r.request.method} {r.url.split('?')[0]}")

    def _count(self, request, step: int) -> None:
        if "/api/" in request.url and not any(b in request.url for b in BACKGROUND):
            self.in_flight = max(0, self.in_flight + step)
            self.last_change = time.monotonic()

    def settle(self, quiet: float = 0.3, longest: float = 10.0) -> None:
        """Wait until no request the page waits for has been in flight for `quiet` seconds (a
        render, a save, a list), at most `longest`."""
        end = time.monotonic() + longest
        self.page.wait_for_timeout(100)                 # the action's own request starts
        while time.monotonic() < end:
            if self.in_flight == 0 and time.monotonic() - self.last_change >= quiet:
                return
            self.page.wait_for_timeout(50)

    def take(self) -> List[str]:
        out, self.problems = self.problems, []
        return out


# Everything a page shows that a check reads, in one call: visible messages and notes, the
# page's size against its window, and the whole visible text.
_LOOK = """() => {
  const visible = (e) => !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length);
  const texts = (sel) => [...document.querySelectorAll(sel)].filter(visible).map((e) => e.innerText.trim()).filter(Boolean);
  const main = document.querySelector("main:not([hidden])");
  return {
    messages: texts(".error-box, .toast, [role=alert], .explore-note, .notice-bar, .library-detail .error-box"),
    notes: texts("[aria-label='Notes about this plot'] li"),
    scroll: [document.documentElement.scrollWidth, document.documentElement.scrollHeight, window.innerWidth, window.innerHeight],
    // the workspace on show (Library, Explore, Figure), unless the Styles page covers it
    workspace: document.querySelector(".styles-page") ? "Styles" :
      ([...document.querySelectorAll("[role=tab][aria-selected=true]")].map((t) => t.innerText.trim())
        .find((t) => ["Library", "Explore", "Figure"].includes(t)) || ""),
    text: document.body.innerText,
  };
}"""


def page_problems(page: Page) -> List[str]:
    """The oracles every page shares, read from the page as it is now."""
    look = page.evaluate(_LOOK)
    out = [f"C9.3 programmer's text shown: {t[:200]!r}" for t in look["messages"] if PROGRAMMER_TEXT.search(t)]
    out += [f"C9.4 note shown twice: {n[:120]!r}" for n in sorted(set(look["notes"])) if look["notes"].count(n) > 1]
    width, height, win_w, win_h = look["scroll"]
    if width > win_w + 1:
        out.append(f"C13.3 the page scrolls sideways ({width} px in a {win_w} px window)")
    if look["workspace"] in ("Explore", "Figure") and height > win_h + 1:
        out.append(f"C4.1 the {look['workspace']} page scrolls ({height} px in a {win_h} px window)")
    m = DOUBLED_PREFIX.search(look["text"])
    if m:
        out.append(f"C10.4 a doubled prefix on the page: {look['text'][max(0, m.start() - 30):m.end() + 10]!r}")
    return out


class Walk:
    """One seeded random run on a page (or several pages: `pages`)."""

    def __init__(self, page: Page, seed: int, steps: int, test: str, pages: Optional[List[Page]] = None):
        self.page = page
        self.pages = pages or [page]
        self.seed, self.steps, self.test = seed, steps, test
        self.rng = random.Random(seed)
        self.log: List[str] = []
        self.watches = {id(p): Watch(p) for p in self.pages}

    def watch(self, page: Page) -> Watch:
        if id(page) not in self.watches:
            self.watches[id(page)] = Watch(page)
        return self.watches[id(page)]

    def pick(self, items: Sequence):
        return items[self.rng.randrange(len(items))] if items else None

    def settle(self) -> None:
        for p in self.pages:
            self.watch(p).settle()

    def problems(self, extra_checks: Sequence[Callable[["Walk"], List[str]]] = ()) -> List[str]:
        out: List[str] = []
        for p in self.pages:
            out += self.watch(p).take()
            out += page_problems(p)
        for check in extra_checks:
            out += check(self)
        return out

    def fail(self, step: int, problems: List[str]) -> None:
        done = "\n".join(f"  {line}" for line in self.log) or "  (none)"
        when = f"step {step + 1} of {self.steps}" if step >= 0 else "the page as opened, before any step"
        raise AssertionError(
            f"seed {self.seed}, {when}:\n" + "\n".join(f"  - {p}" for p in problems)
            + f"\nsteps:\n{done}\nreplay: uv run pytest -m slow \"{self.test}\"")

    def run(self, actions: Sequence[Tuple[int, Callable[["Walk"], Optional[str]]]],
            extra_checks: Sequence[Callable[["Walk"], List[str]]] = ()) -> None:
        weights = [w for w, _ in actions]
        before = self.problems(extra_checks)                  # the page as opened: already right
        if before:
            self.fail(-1, before)
        answer = next((a for _, a in actions if a.__name__ == "answer_a_question"), None)
        for i in range(self.steps):
            action = self.rng.choices([a for _, a in actions], weights)[0]
            if answer is not None and any(question_open(p) for p in self.pages):
                action = answer                               # a question waits: a user answers it first
            try:
                did = action(self)
            except AssertionError:
                raise
            except Exception as e:                            # the action couldn't be done: say what
                lines = str(e).splitlines()
                why = [ln.strip() for ln in lines if "intercepts pointer events" in ln or "not visible" in ln]
                did = f"(couldn't: {type(e).__name__}: {lines[0][:160]}{' — ' + why[-1][:200] if why else ''})"
            self.log.append(f"{i + 1}. {action.__name__}: {did if did is not None else 'nothing to do'}")
            self.settle()
            found = self.problems(extra_checks)
            if found:
                self.fail(i, found)
        # the steps of a run that held, for a look (pytest -s or -rP shows them)
        print(f"seed {self.seed}: {self.steps} steps held\n" + "\n".join(f"  {line}" for line in self.log))


# ---- actions every page can use ------------------------------------------------------------------

# Tags the visible, enabled controls of a kind inside the first visible `root` and describes them,
# in one call. Nothing while a modal question is open elsewhere: the page behind it can't be used.
_CONTROLS = """([root, kinds]) => {
  const visible = (e) => e.checkVisibility({checkOpacity: true, checkVisibilityCSS: true}) && e.getClientRects().length > 0;
  document.querySelectorAll("[data-walk]").forEach((e) => e.removeAttribute("data-walk"));
  const box = [...document.querySelectorAll(root)].find(visible);
  if (!box) return [];
  const modal = [...document.querySelectorAll("dialog[open], [aria-modal=true]")].find(visible);
  if (modal && !modal.contains(box)) return [];
  const out = [];
  let n = 0;
  for (const e of box.querySelectorAll(kinds)) {
    if (!visible(e) || e.disabled || e.closest("[aria-hidden=true], .cm-editor, dialog")) continue;
    const id = `w${n++}`;
    e.setAttribute("data-walk", id);
    const label = e.getAttribute("aria-label") || (e.closest("label") || {}).innerText || e.name || e.placeholder || "";
    out.push({id, tag: e.tagName.toLowerCase(), type: e.type || "", label: label.trim().slice(0, 60),
              options: e.tagName === "SELECT" ? [...e.options].filter((o) => !o.disabled).map((o) => o.value) : []});
  }
  return out;
}"""


def controls(page: Page, root: str, kinds: str = "select, input[type=checkbox]") -> List[dict]:
    return page.evaluate(_CONTROLS, [root, kinds])


def change_a_control(walk: Walk, root: str, page: Optional[Page] = None, skip_labels: Sequence[str] = ()) -> Optional[str]:
    """Choose another option of a select, or flip a checkbox, inside `root`."""
    page = page or walk.page
    found = [c for c in controls(page, root) if not any(s in c["label"] for s in skip_labels)]
    c = walk.pick(found)
    if c is None:
        return None
    el = page.locator(f"[data-walk='{c['id']}']")
    if c["tag"] == "select":
        others = [o for o in c["options"] if o != el.input_value()]
        if not others:
            return None
        value = walk.pick(others)
        el.select_option(value)
        return f"{c['label'] or 'a choice'} → {value}"
    now_on = not el.is_checked()
    el.click()
    return f"{c['label'] or 'a box'} {'on' if now_on else 'off'}"


def type_in_a_field(walk: Walk, root: str, words: Sequence[str], page: Optional[Page] = None) -> Optional[str]:
    """Type one of `words` into a text or number field inside `root`, then Enter."""
    page = page or walk.page
    fields = controls(page, root, "input[type=text], input[type=number], input:not([type])")
    c = walk.pick(fields)
    if c is None:
        return None
    text = walk.pick(list(words))
    el = page.locator(f"[data-walk='{c['id']}']")
    el.fill(text)
    el.press("Enter")
    return f"{c['label'] or 'a field'} = {text!r}"


def press_a_key(walk: Walk, keys: Sequence[str], where=None) -> str:
    """A key in the page (Playwright's, never the system's), or in `where` (a locator) first focused."""
    key = walk.pick(list(keys))
    if where is not None:
        where.focus()
    walk.page.keyboard.press(key)
    return key


def question_open(page: Page) -> bool:
    """A modal question (a dialog) is open: only its own buttons can be used."""
    return page.evaluate("""() => [...document.querySelectorAll("dialog[open], [aria-modal=true]")]
        .some((e) => !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length))""")


def click_a_button(walk: Walk, root, names: Sequence[str]) -> Optional[str]:
    """Click one of the buttons named `names` that `root` (a locator) shows now."""
    if question_open(root.page if hasattr(root, "page") else walk.page):
        return None
    buttons = {n: root.get_by_role("button", name=n, exact=True) for n in names}
    shown = [n for n, b in buttons.items() if b.count() and b.first.is_visible() and b.first.is_enabled()]
    name = walk.pick(shown)
    if name is None:
        return None
    buttons[name].first.click()
    return name


def visible_one(walk: Walk, locator):
    """One of the visible elements of `locator`, at random (a plot of the tab on show), or None."""
    shown = [e for e in locator.all() if e.is_visible()]
    return walk.pick(shown)


def plot_point(walk: Walk, box) -> Tuple[float, float]:
    """A random point inside a plot area (a locator's box), away from its edges."""
    b = box.bounding_box()
    return (b["x"] + b["width"] * walk.rng.uniform(0.15, 0.85), b["y"] + b["height"] * walk.rng.uniform(0.15, 0.85))
