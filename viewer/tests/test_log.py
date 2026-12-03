"""LBD's log (log.py, plan 30 §3b/§3d.3): one line format with level, version, cause and where; a
traceback stays with its line; 1 MB plus one older file; reading never waits for the writer."""

import logging
import threading

import pytest

from lbd_viewer import VERSION_SHOWN, log


@pytest.fixture()
def logfile(tmp_path):
    path = log.setup(tmp_path)
    yield path
    for h in list(logging.getLogger(log.LOGGER).handlers):
        if isinstance(h, log._Handler):
            logging.getLogger(log.LOGGER).removeHandler(h)
            h.close()


def test_a_line_has_time_level_version_cause_where_and_message(logfile):
    log.write("Warning", "its id 'hello' is not a UUID; reading it without one", cause=log.YOUR_FILE,
              where="Explore · sweep.lbd · S (V)")
    text = logfile.read_text(encoding="utf-8")
    head = text.splitlines()[-1]
    assert head.endswith(f" WARNING [LBD {VERSION_SHOWN}] [your file] Explore · sweep.lbd · S (V): its id 'hello' "
                         "is not a UUID; reading it without one")
    assert head[:4].isdigit() and head[10] == " " and head[19] == "."      # 2026-12-04 14:02:11.204
    line = log.read(logfile)[-1]
    assert line["level"] == "Warning" and line["cause"] == "your file" and line["version"] == VERSION_SHOWN
    assert line["text"] == "Explore · sweep.lbd · S (V): its id 'hello' is not a UUID; reading it without one"


def test_round_trip_of_every_level_and_cause(logfile):
    for level in log.LEVELS:
        for cause in (*log.CAUSES, None):
            log.write(level, f"{level} about {cause}", cause=cause)
    lines = log.read(logfile)
    # written from Info up: Trace and Debug are not
    assert {line["level"] for line in lines} == {"Info", "Warning", "Error"}
    got = {(line["level"], line["cause"], line["text"]) for line in lines}
    for level in ("Info", "Warning", "Error"):
        for cause in log.CAUSES:
            assert (level, cause, f"{level} about {cause}") in got
        assert (level, log.PROGRAM, f"{level} about None") in got     # LBD's own line


def test_an_unknown_cause_is_refused(logfile):
    with pytest.raises(ValueError, match="unknown cause"):
        log.write("Info", "x", cause="the weather")


def test_a_traceback_stays_with_its_line(logfile):
    try:
        raise ZeroDivisionError("a test")
    except ZeroDivisionError as e:
        log.write("Error", "unexpected error on POST /api/render", exc=e)
    log.write("Info", "the next line")
    text = logfile.read_text(encoding="utf-8")
    assert "\n    Traceback (most recent call last):" in text and "\n    ZeroDivisionError: a test" in text
    a, b = log.read(logfile)[-2:]
    assert a["cause"] == log.LBD_BUG and a["text"] == "unexpected error on POST /api/render"
    assert a["detail"].startswith("Traceback") and a["detail"].endswith("ZeroDivisionError: a test")
    assert b["text"] == "the next line" and b["detail"] == ""


def test_lines_of_the_viewer_modules_go_to_the_log_from_info_up(logfile):
    logging.getLogger("lbd_viewer").info("the Library read 3 files")
    logging.getLogger("lbd_viewer").debug("not written")
    texts = [line["text"] for line in log.read(logfile)]
    assert "the Library read 3 files" in texts and "not written" not in texts


def test_rotation_keeps_one_older_file(logfile, monkeypatch):
    handler = next(h for h in logging.getLogger(log.LOGGER).handlers if isinstance(h, log._Handler))
    monkeypatch.setattr(handler, "maxBytes", 2000)
    for i in range(200):
        log.write("Info", f"line {i:03d} " + "x" * 40)
    files = sorted(p.name for p in logfile.parent.iterdir() if p.name.startswith("viewer.log"))
    assert files == ["viewer.log", "viewer.log.1"]
    lines = log.read(logfile)
    numbers = [int(line["text"].split()[1]) for line in lines if line["text"].startswith("line ")]
    assert numbers == sorted(numbers) and numbers[-1] == 199          # the older file first, in order
    assert len(numbers) < 200                                          # the oldest are gone


def test_ids_order_lines_and_after_gives_only_new_ones(logfile):
    for i in range(5):
        log.write("Info", f"first {i}")
    last = log.read(logfile)[-1]["id"]
    for i in range(3):
        log.write("Info", f"second {i}")
    assert [line["text"] for line in log.read(logfile, after=last)] == ["second 0", "second 1", "second 2"]
    ids = [line["id"] for line in log.read(logfile)]
    assert len(set(ids)) == len(ids)


def test_views_are_filters_by_cause(logfile):
    log.write("Warning", "a file", cause=log.YOUR_FILE)
    log.write("Warning", "an action", cause=log.YOUR_ACTION)
    log.write("Error", "the disk", cause=log.THE_COMPUTER)
    log.write("Error", "a bug", cause=log.LBD_BUG)
    log.write("Info", "started")
    texts = lambda view: [line["text"] for line in log.read(logfile, view=view)]     # noqa: E731
    assert texts("files") == ["a file", "an action", "the disk"]
    assert texts("lbd") == ["a bug", "started"]
    assert texts("all") == ["a file", "an action", "the disk", "a bug", "started"]


def test_a_line_of_an_older_lbd_is_read_as_its_own(tmp_path):
    text = ("2026-11-01 10:00:00,123 ERROR [LBD 3.1.1] unexpected error on GET /api/file\n"
            "Traceback (most recent call last):\n  File \"x.py\", line 1\nValueError: x\n"
            "2026-11-01 10:00:01,000 WARNING [LBD 3.1.1] refused GET /api/x: 404\n")
    a, b = log.parse(text)
    assert a["cause"] == log.LBD_BUG and a["time"] == "2026-11-01 10:00:00.123" and "ValueError: x" in a["detail"]
    assert b["cause"] == log.PROGRAM and b["level"] == "Warning"


def test_reading_while_writing(logfile):
    """Reading takes no lock of the writer's: lines written from another thread while reading
    are all there afterwards, each whole (a line not finished yet is left for the next read)."""
    stop = threading.Event()
    seen, broken = [], []

    def reader():
        while not stop.is_set():
            broken.extend(line for line in log.read(logfile)
                          if not (line["text"].startswith("line ") and line["text"].endswith("end")))
            seen.append(1)

    t = threading.Thread(target=reader)
    t.start()
    try:
        for i in range(400):
            log.write("Info", f"line {i} " + "y" * 100 + " end")
    finally:
        stop.set()
        t.join()
    assert seen and not broken and len([line for line in log.read(logfile) if line["text"].startswith("line ")]) == 400
