"""Plan 30 step 0d.5: the status bar's **Jobs** lists LBD's long work (jobs.py, /api/jobs): it shows
only while there is a job, with its progress and Stop; an ended job stays listed with how it
ended. Explore's Save as CSV is such a job."""

import re
import threading

import numpy as np
from pageui import row
from playwright.sync_api import expect
from test_explore_e2e import frames
from test_export_e2e import open_dialog, sweep  # noqa: F401  (the fixture)


def jobs_button(page):
    return page.locator(".status-bar").get_by_role("button", name=re.compile(r"^Jobs"))


def jobs_list(page):
    return page.get_by_role("dialog", name="Jobs")


def test_a_running_job_shows_its_progress_and_stops(viewer, new_page):
    page = new_page()
    expect(page.locator(".status-bar")).to_be_visible()
    expect(jobs_button(page)).to_have_count(0)                    # nothing runs: the bar is as before
    halfway = threading.Event()

    def work(job):
        job.step(0.5, "halfway through")
        halfway.set()
        while True:                                               # until Stop: step raises then
            job.step(0.5, "halfway through")
            threading.Event().wait(0.05)

    job = viewer.state.jobs.start("A long test job", "LBD", ["one.csv"], work)
    assert halfway.wait(10)
    expect(jobs_button(page)).to_have_text("Jobs (1)", timeout=30_000)
    jobs_button(page).click()
    item = jobs_list(page).get_by_role("listitem", name="A long test job")
    expect(item.locator("progress")).to_have_attribute("value", "50")
    expect(item).to_contain_text("halfway through")
    item.get_by_role("button", name="Stop").click()
    expect(item).to_contain_text("Stopped", timeout=10_000)       # ended, still listed
    assert viewer.state.jobs.get(job.id).state == "stopped"
    expect(jobs_button(page)).to_have_text("Jobs")                # none running now


def test_save_as_csv_is_listed_in_jobs(sweep, viewer, new_page):  # noqa: F811
    page = new_page("Explore")
    frames(page, lambda: row(page, "sweep.lbd").dblclick())
    dialog = open_dialog(page)
    dialog.get_by_label("table (matrix)").check()
    dialog.get_by_role("button", name="Next").click()
    dialog.get_by_role("button", name="Save…").click()
    dialog.get_by_label("File name").fill("sweep table.csv")
    dialog.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_text("Saved ")).to_be_visible()             # its own display, as before
    jobs_button(page).click()
    item = jobs_list(page).get_by_role("listitem", name="Save as CSV")
    expect(item).to_contain_text("Done")
    a = np.loadtxt(viewer.data / "sweep table.csv", delimiter=",", encoding="utf-8")
    np.testing.assert_array_equal(a[1:, 1:], sweep.values["T"].data)


def test_each_item_s_result_is_shown_and_items_of_one_name_are_rows_of_their_own(viewer, new_page):
    """Review 30e #10: a done item's words (a plugin's ctx.row) are listed, and two files of the
    same name in different folders are two rows."""
    page = new_page()
    release = threading.Event()

    def work(job):
        job.items[0].text = "3 peaks"
        job.item_done(0, "3 peaks")
        job.item_failed(1, "no data")
        job.item_failed(2, "unreadable")
        release.wait(30)

    job = viewer.state.jobs.start("Same names", "LBD", ["a.lbd", "a.lbd", "a.lbd"], work)
    try:
        expect(jobs_button(page)).to_have_text("Jobs (1)", timeout=30_000)
        jobs_button(page).click()
        item = jobs_list(page).get_by_role("listitem", name="Same names")
        expect(item).to_contain_text("a.lbd: 3 peaks")
        expect(item.locator(".job-error")).to_have_text(["a.lbd: no data", "a.lbd: unreadable"])
    finally:
        release.set()
    viewer.state.jobs.wait(job.id)
