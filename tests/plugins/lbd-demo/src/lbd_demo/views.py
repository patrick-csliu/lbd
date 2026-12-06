"""The demo's lists and facts (side bar views, the Inspector's tab, the
status bar): fixed, made-up items, each naming its place. LBD draws them; the plugin only returns
what they hold."""

from pathlib import Path

from lbd.plugins import Count


def runs(ctx=None):
    return [{"label": "Left view: group A", "count": 41}, {"label": "Group B", "count": 128},
            {"label": "Unsorted", "count": 9}]


def results(ctx=None):
    return [{"label": "Right view: peak fit, row 1", "detail": "centre 7.00012 ± 0.00003"}]


# --8<-- [start:inspector]
def inspector(path, ctx=None):
    """A panel tab: pairs of name and value about the open file `path`."""
    return [("Panel tab", "LBD Demo"), ("File", Path(path).name), ("Traces shown", "21")]
# --8<-- [end:inspector]


# --8<-- [start:status]
def status(ctx=None):
    """The status item's box: text rows (name, value) and a counting rule that depends on a
    setting (LBD counts it in the Library; the plugin never sees the files)."""
    digits = ctx.settings.get("decimals", 4) if ctx is not None else 4
    return [("Digits shown", digits), Count(f"More than {digits} points", f"points:>{digits}")]
# --8<-- [end:status]
