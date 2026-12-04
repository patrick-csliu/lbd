"""The demo's lists and facts (side bar views, the Library section, the file panel's tab, the
status bar): fixed, made-up items, each naming its place. LBD draws them; the plugin only returns
what they hold."""


def runs(ctx=None):
    return [{"label": "Left view: Cooldown 12", "count": 41}, {"label": "Cooldown 11", "count": 128},
            {"label": "Unsorted", "count": 9}]


def results(ctx=None):
    return [{"label": "Right view: peak fit, row 1", "detail": "centre 7.00012 ± 0.00003"}]


# --8<-- [start:groups]
def groups(ctx=None):
    """A Library section: its rows. A row with `search` filters the Library's list (a click adds
    that search to the Library's search, a second click takes it out)."""
    return [{"label": "Library section: fitted", "count": 59, "search": "tag:fitted"},
            {"label": "Not fitted yet", "count": 12, "search": "-tag:fitted"},
            {"label": "Fit failed", "count": 1}]
# --8<-- [end:groups]


def inspector(ctx=None):
    return [("Panel tab", "LBD Demo"), ("Traces shown", "21")]


def status(ctx=None):
    return "Demo: 0 jobs"
