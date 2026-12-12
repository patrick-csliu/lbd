"""Curves in an Explore session: the code stays in explore.py and reading.py."""

from lbd.plot import render as rnd

from . import Interaction


class Curve(Interaction):
    name = kind = "curve"
    model = rnd.CurveModel
    operations = True

    def setup(self):
        self.s.model = self.s._units_apart(self.s.model)
        self.s._setup_curves()
        self.s.ax.set_aspect("auto")                     # equal axes: `frame` widens the view itself

    def limits(self):
        return self.s._curve_limits()

    def right_axis(self):
        apart = getattr(self.s.model, "units_apart", None)
        if not apart:
            return None
        factor, unit, _ = apart["prefix"]
        return {"scale": float(apart["a"]), "offset": float(apart["b"]), "label": apart["label"], "unit": unit,
                "factor": float(factor)}

    def apply(self, settings, chosen, clim):
        self.s._apply_curves(chosen)

    def picture(self, pxe, pye, stat, draft, w, h):
        return self.s._curve_picture(pxe, draft, w, h)

    def read(self, cursor, kind, geo):
        from .. import reading

        return reading._curve_cursor(self.s, cursor, kind, geo, **self.line_options)

    def pick(self, px, py):
        return self.s._pick_curve(px, py)

    def find(self, what, xlim, ylim, trace, at=None, cuts=None):
        from .. import reading

        return reading._find_curve(self.s, what, xlim, trace)


INTERACTION = Curve
