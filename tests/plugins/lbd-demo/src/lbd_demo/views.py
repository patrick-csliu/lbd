"""The demo's lists and facts (side bar views, the Library section, the inspector tab, the status
bar): fixed, made-up items. LBD draws them; the plugin only returns what they hold."""


def runs(ctx=None):
    return [{"label": "Cooldown 12", "count": 41}, {"label": "Cooldown 11", "count": 128}, {"label": "Unsorted", "count": 9}]


def results(ctx=None):
    return [{"label": "Peak fit · row 1", "detail": "centre 7.00012 GHz ± 3 kHz"}]


def groups(ctx=None):
    return [{"label": "Fitted", "count": 59}, {"label": "Not fitted yet", "count": 12}, {"label": "Fit failed", "count": 1}]


def inspector(ctx=None):
    return [("Panel", "1 of 1"), ("Traces shown", "21")]


def status(ctx=None):
    return "Demo: ready"
