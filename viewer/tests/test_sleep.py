"""The computer sleeps with a viewer page open, simulated (plan 20, 20.11; the real check, a
laptop really asleep, is done by hand).

During a sleep the clock moves on (on Windows the monotonic clock counts the sleep) while nothing
runs: no tick of the idle watch, no heartbeat, no poll. Here one fake clock is shared by the idle
watch (cli.py, `--idle-exit`) and the page rules (pages.py) and jumps forward an hour, longer than
both the idle time (90 s) and `stale_after` (40 s). What the rules say then:

- The viewer keeps running: the first look of the idle watch after waking notices the sleep and
  gives the pages WAKE_GRACE seconds to send their next heartbeat (IdleWatch).
- The page itself was dropped meanwhile (rule 2: no poll for `stale_after` seconds) and its files
  were released. Its next poll is told so ("reload"); the page then registers again as a new page
  and takes its tabs' files back (pages.ts on a 404, App.tsx `onRegistered(again)`). A file that
  another page opened meanwhile stays there: this page's tab of it can't be saved (rule 1).
"""

from fastapi.testclient import TestClient

from lbd_viewer.cli import WAKE_GRACE, IdleWatch
from lbd_viewer.pages import Pages, UnknownPage
from lbd_viewer.server import AppState, create_app

IDLE = 90.0          # `--idle-exit`'s default
HOUR = 3600.0
HEARTBEAT = 10.0     # every open page (App.tsx)


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class Viewer:
    """The viewer's two clocked parts on one clock: the idle watch and the page rules. `awake`
    pages poll and send heartbeats while time runs (`run`); a sleep (`sleep`) stops all of it."""

    def __init__(self):
        self.clock = Clock()
        self.watch = IdleWatch(IDLE, self.clock)
        self.pages = Pages(clock=self.clock, stale_after=40, ack_timeout=3, transfer_timeout=5,
                           new_tab_timeout=15)
        self.last_heartbeat = None
        self.started = self.clock.now
        self.stopped = False
        self.awake = set()               # page ids that poll and send heartbeats

    def open_page(self):
        page = self.pages.register()
        self.pages.start_poll(page.id)
        self.awake.add(page.id)
        self.last_heartbeat = self.clock.now
        return page

    def run(self, seconds: float):
        """Time runs as usual: the watch looks every TICK, awake pages poll and send heartbeats."""
        end = self.clock.now + seconds
        while self.clock.now < end and not self.stopped:
            self.clock.now += IdleWatch.TICK
            for page_id in self.awake:
                self.pages.start_poll(page_id)
            if self.awake and self.clock.now % HEARTBEAT < IdleWatch.TICK:
                self.last_heartbeat = self.clock.now
            self.stopped = self.watch.should_stop(self.last_heartbeat, self.started)

    def sleep(self, seconds: float):
        """The computer sleeps: the clock moves on, nothing else happens."""
        self.clock.now += seconds

    def wake(self):
        """The first look of the idle watch after waking (it runs before any page does)."""
        self.stopped = self.watch.should_stop(self.last_heartbeat, self.started)


def come_back(viewer: Viewer, page, tabs):
    """What a page does when its poll says it is gone (pages.ts, App.tsx): register again and
    take its tabs' files back. Returns the new page and, per file, the page number that has it
    open instead (None: this page has it again)."""
    try:
        viewer.pages.start_poll(page.id)
    except UnknownPage as e:
        assert "reload" in str(e)
    else:
        raise AssertionError("the page wasn't dropped during the sleep")
    viewer.awake.discard(page.id)
    again = viewer.open_page()
    owners = {}
    for path in tabs:
        other = viewer.pages.acquire(again.id, path)
        owners[path] = other.number if other is not None else None
    return again, owners


def test_a_page_open_through_a_long_sleep_keeps_its_viewer_and_gets_its_files_back():
    v = Viewer()
    page = v.open_page()
    assert v.pages.acquire(page.id, "a.lbd") is None
    v.run(60)
    assert not v.stopped

    v.sleep(HOUR)
    v.wake()
    assert not v.stopped                            # the long silence was a sleep: not yet
    assert v.pages.owner("a.lbd") is None           # the page was dropped: its file is free

    again, owners = come_back(v, page, ["a.lbd"])
    assert again.number == 1                        # the lowest free number, its old one
    assert owners == {"a.lbd": None}
    assert v.pages.owner("a.lbd").id == again.id
    v.run(WAKE_GRACE + 600)                         # its heartbeats keep the viewer running
    assert not v.stopped
    assert [p.id for p in v.pages.live_pages()] == [again.id]


def test_a_page_that_comes_back_after_the_grace_finds_its_viewer_gone():
    """No heartbeat within WAKE_GRACE after waking (the tab was closed meanwhile, or its browser is
    still frozen): as with no page, the viewer stops."""
    v = Viewer()
    page = v.open_page()
    v.run(20)
    v.sleep(HOUR)
    v.awake.discard(page.id)                        # the page doesn't come back in time
    v.wake()
    assert not v.stopped
    v.run(WAKE_GRACE + 2 * IdleWatch.TICK)
    assert v.stopped


def test_a_file_opened_elsewhere_during_the_silence_stays_there():
    """A background tab frozen by the browser (silent longer than the idle time) while another
    page went on: the viewer kept running for the other page, which opened the same file. The
    frozen page, back, gets its other file again but not that one."""
    v = Viewer()
    frozen, other = v.open_page(), v.open_page()
    assert v.pages.acquire(frozen.id, "a.lbd") is None
    assert v.pages.acquire(frozen.id, "b.lbd") is None
    v.awake.discard(frozen.id)
    v.run(IDLE + 30)                                # the other page's heartbeats keep it running
    assert not v.stopped
    assert v.pages.owner("a.lbd") is None           # the frozen page was dropped
    assert v.pages.acquire(other.id, "a.lbd") is None

    again, owners = come_back(v, frozen, ["a.lbd", "b.lbd"])
    assert owners == {"a.lbd": other.number, "b.lbd": None}
    assert again.number == 1 and other.number == 2
    v.run(600)
    assert not v.stopped


def test_over_http_a_page_back_from_a_sleep_registers_again_and_reopens_its_file(cfg, data_dir):
    """The same as the web page sees it: its poll answers 404 with "reload", it registers again
    and acquires its tab's file again."""
    clock = Clock()
    state = AppState(cfg, token="t0k", pages=Pages(clock=clock, stale_after=40))
    c = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    c.headers["X-LBD-Token"] = "t0k"
    c.post("/api/roots", json={"path": str(data_dir)}).raise_for_status()
    path = str(data_dir / "curve.lbd")
    try:
        page = c.post("/api/pages").json()["page"]
        c.get(f"/api/pages/{page}/next", params={"wait": 0}).raise_for_status()
        assert c.post(f"/api/pages/{page}/acquire", json={"path": path}).json() == {"path": path}

        clock.now += HOUR                                     # the computer slept

        r = c.get(f"/api/pages/{page}/next", params={"wait": 0})
        assert r.status_code == 404 and "reload" in r.json()["detail"]
        assert c.get("/api/pages").json() == {"pages": []}    # its file was released
        again = c.post("/api/pages").json()
        assert again["number"] == 1
        c.get(f"/api/pages/{again['page']}/next", params={"wait": 0}).raise_for_status()
        assert c.post(f"/api/pages/{again['page']}/acquire", json={"path": path}).json() == {"path": path}
        assert c.get("/api/pages").json() == {"pages": [{"page": again["page"], "number": 1, "files": [path]}]}
    finally:
        state.close()
