"""The tick numbers LBD chooses (lbd.plot.ticks, plan 28 item 16): a log axis over less than a
decade gets a few plain ticks; overlapping labels LBD chose are thinned; typed ticks never."""

import matplotlib
import numpy as np
import pytest

import lbd
import lbd.plot as lp
from lbd.plot import ticks

matplotlib.use("Agg")


def heat(lo, hi, n=41):
    """The user's case: a heat map over frequency (Hz, shown in GHz)."""
    d = lbd.Dataset(title="t")
    d.add_axis("freq", np.geomspace(lo, hi, n), unit="Hz", label="Frequency")
    d.add_axis("p", np.linspace(-30, 0, 5), unit="dBm", label="Power")
    d.add_value("S", np.random.default_rng(1).random((5, n)), axes=["p", "freq"], unit="V")
    return d


def counts(lo, hi):
    d = lbd.Dataset()
    d.add_axis("n", np.linspace(lo, hi, 50), label="Count")
    d.add_value("v", np.sin(np.linspace(0, 6, 50)), axes="n", unit="V")
    return d


def shown(axis, minor=False):
    """(positions, label texts) of the ticks drawn with a label, in view."""
    axis.axes.get_figure(root=True).canvas.draw()
    lo, hi = sorted(axis.get_view_interval())
    out = [(t.get_loc(), label.get_text()) for t in (axis.get_minor_ticks() if minor else axis.get_major_ticks())
           for label in (t.label1, t.label2)                # a colour bar's are on the right (label2)
           if lo <= t.get_loc() <= hi and label.get_visible() and label.get_text()]
    return [p for p, _ in out], [s for _, s in out]


@pytest.mark.parametrize("lo, hi, short", [
    (6.99, 7.01, True), (2, 9, True), (1.0001, 9.99, True), (0.5, 5, False), (1, 5, False),
    (0.2, 1, False), (1e6, 1e10, False), (-1, 5, False), (0, 5, False), (7.01, 6.99, True),
])
def test_short_log_range(lo, hi, short):
    assert ticks.short_log_range(lo, hi) is short


def test_a_log_axis_over_less_than_a_decade_gets_plain_ticks():
    """The user's case: Frequency (GHz), log x, 6.99–7.01 GHz. matplotlib alone labelled every
    minor tick "6.9925 × 10⁰" … over each other."""
    fig = lp.plot(heat(6.99e9, 7.01e9), "heatmap", "S", x="freq", y="p", axes={"xscale": "log"})
    ax = fig.axes[0]
    assert ax.get_xscale() == "log" and ax.get_xlabel() == "Frequency (GHz)"
    at, labels = shown(ax.xaxis)
    assert len(labels) >= 2 and not any("times" in s or "^" in s for s in labels)
    # the file's numbers (Hz) at the ticks, written in GHz (plan 28a, D1)
    assert [float(s.replace("$\\mathdefault{", "").rstrip("}$")) for s in labels] == pytest.approx([a * 1e-9 for a in at])
    assert shown(ax.xaxis, minor=True)[1] == []                         # no minor labels
    assert len(ax.xaxis.get_minorticklocs()) > len(at)                  # but plain minor ticks
    assert not ticks.labels_overlap(ax.xaxis, at, labels)


def test_a_log_axis_over_decades_keeps_matplotlibs_ticks():
    fig = lp.plot(heat(1e6, 1e10), "heatmap", "S", x="freq", y="p", axes={"xscale": "log"})
    _, labels = shown(fig.axes[0].xaxis)
    assert labels and all("10^{" in s for s in labels)


def test_a_short_log_colour_bar_and_vertical_axis_too():
    d = heat(1e9, 2e9)
    d.add_value("T", np.geomspace(2, 9, 41) * np.ones((5, 1)), axes=["p", "freq"], unit="K")
    fig = lp.plot(d, "heatmap", "T", x="freq", y="p", style={"quantities": {"T": {"scale": "log"}}})
    cb = fig.axes[1]
    _, labels = shown(cb.yaxis)
    assert labels and not any("times" in s or "^" in s for s in labels)
    assert shown(cb.yaxis, minor=True)[1] == []
    d2 = lbd.Dataset()
    d2.add_axis("t", np.arange(10.0))
    d2.add_value("v", np.linspace(3, 8, 10), axes="t", unit="V")
    fig = lp.plot(d2, "curve", "v", axes={"yscale": "log"})
    _, labels = shown(fig.axes[0].yaxis)
    assert len(labels) >= 2 and not any("^" in s for s in labels)


def test_overlapping_labels_are_thinned():
    """A narrow figure with long numbers: matplotlib's own labels overlap, LBD's don't."""
    d = counts(123000, 129000)
    fig = lp.plot(d, "curve", "v")
    at, labels = shown(fig.axes[0].xaxis)
    assert len(labels) >= 2 and not ticks.labels_overlap(fig.axes[0].xaxis, at, labels)
    axis = fig.axes[0].xaxis
    axis.set_major_locator(matplotlib.ticker.AutoLocator())             # matplotlib's own: they overlap
    mat_at, mat_labels = shown(axis)
    assert len(mat_labels) > len(labels) and ticks.labels_overlap(axis, mat_at, mat_labels)
    for width in (30, 40):
        fig = lp.plot(d, "curve", "v", style={"rcparams": {"figure.figsize": [width / 25.4, 64 / 25.4]}})
        at, labels = shown(fig.axes[0].xaxis)
        assert labels and not ticks.labels_overlap(fig.axes[0].xaxis, at, labels)


def test_ticks_that_fit_are_matplotlibs():
    d = counts(0, 10)
    fig = lp.plot(d, "curve", "v")
    at, _ = shown(fig.axes[0].xaxis)
    axis = fig.axes[0].xaxis
    axis.set_major_locator(matplotlib.ticker.AutoLocator())
    assert shown(axis)[0] == at


def test_typed_ticks_are_never_thinned():
    d = counts(123000, 129000)
    typed = [123000.0, 124000.0, 125000.0, 126000.0, 127000.0, 128000.0, 129000.0]
    fig = lp.plot(d, "curve", "v", axes={"xticks": typed})
    assert shown(fig.axes[0].xaxis)[0] == typed


def test_a_users_locator_or_formatter_is_kept():
    ax = lp.plot(heat(6.99e9, 7.01e9), "heatmap", "S", x="freq", y="p", axes={"xscale": "log"}).axes[0]
    ax.xaxis.set_major_formatter(matplotlib.ticker.LogFormatterSciNotation())
    ticks.use_lbd_ticks([ax])                                          # e.g. at Explore's next picture
    assert type(ax.xaxis.get_major_formatter()) is matplotlib.ticker.LogFormatterSciNotation


def test_a_new_scale_gets_lbds_ticks_again():
    """Setting a scale puts matplotlib's own ticks back (Explore's Log x): use_lbd_ticks again."""
    ax = lp.plot(heat(6.99e9, 7.01e9), "heatmap", "S", x="freq", y="p").axes[0]
    ax.set_xscale("log")
    assert type(ax.xaxis.get_major_locator()) is matplotlib.ticker.LogLocator
    ticks.use_lbd_ticks([ax])
    ticks.use_lbd_ticks([ax])                                          # twice: the same
    assert isinstance(ax.xaxis.get_major_locator(), ticks.LogTicks)
    assert not any("^" in s for s in shown(ax.xaxis)[1])


def test_zooming_out_past_a_decade_gives_log_ticks():
    ax = lp.plot(heat(6.99e9, 7.01e9), "heatmap", "S", x="freq", y="p", axes={"xscale": "log"}).axes[0]
    ax.set_xlim(0.5, 50)
    _, labels = shown(ax.xaxis)
    assert labels and all("10^{" in s for s in labels)


def test_the_ticks_are_not_chosen_again_at_every_question(monkeypatch):
    """matplotlib asks for an axis' ticks some 50 times per drawing: LBD answers from what it kept
    instead of having matplotlib choose them again each time (plan 41, A7)."""
    asked, chosen = [], []
    ask, choose = ticks.ThinnedLocator.tick_values, matplotlib.ticker.MaxNLocator.tick_values
    monkeypatch.setattr(ticks.ThinnedLocator, "tick_values", lambda self, a, b: asked.append(1) or ask(self, a, b))
    monkeypatch.setattr(matplotlib.ticker.MaxNLocator, "tick_values",
                        lambda self, a, b: chosen.append(1) or choose(self, a, b))
    fig = lp.plot(counts(0, 10), "curve", "v")
    fig.canvas.draw()
    asked.clear(), chosen.clear()
    fig.canvas.draw()
    # two axes, each chosen again only where the layout changes the axes' size while drawing
    assert len(asked) > 20 and 0 < len(chosen) <= 6


def test_larger_tick_labels_are_thinned_again_in_the_same_view():
    """The kept ticks are not used once the labels' font changed, though the view did not."""
    axis = lp.plot(counts(123000, 129000), "curve", "v").axes[0].xaxis
    before, _ = shown(axis)
    axis.axes.tick_params(axis="x", labelsize=20)
    at, labels = shown(axis)
    assert len(at) < len(before) and not ticks.labels_overlap(axis, at, labels)
