"""The demo's lists and facts (side bar views, the Library section, the file panel's tab, the
status bar): fixed, made-up items, each naming its place. LBD draws them; the plugin only returns
what they hold."""


def runs(ctx=None):
    return [{"label": "Left view: Cooldown 12", "count": 41}, {"label": "Cooldown 11", "count": 128},
            {"label": "Unsorted", "count": 9}]


def results(ctx=None):
    return [{"label": "Right view: peak fit, row 1", "detail": "centre 7.00012 ± 0.00003"}]


def groups(ctx=None):
    return [{"label": "Library section: fitted", "count": 59}, {"label": "Not fitted yet", "count": 12},
            {"label": "Fit failed", "count": 1}]


def inspector(ctx=None):
    return [("Panel tab", "LBD Demo"), ("Traces shown", "21")]


def status(ctx=None):
    return "Demo: 0 jobs"
