"""lbd-fit's core, with fixed results: every built-in model recovers known parameters from data
with noise (a fixed seed), within its reported errors and a stated tolerance; sweeps give the
swept axes' shapes; a map is fitted as one image; users' fit scripts load, fit, and when they are
broken say what and where (file, line); bounds and held parameters work; bad input is said.

Run: uv run pytest examples/plugins/lbd-fit/tests (scripts/test_all.py's plugins suite runs them)."""

import sys
import textwrap
from pathlib import Path

import numpy as np
import pytest

PLUGIN = Path(__file__).resolve().parents[1]
NOISE = 0.02
X = np.linspace(0.0, 10.0, 400)


@pytest.fixture(autouse=True)
def plugin_code(monkeypatch):
    """The plugin's code imported from its folder; forgotten after."""
    monkeypatch.setattr(sys, "path", [str(PLUGIN / "src"), *sys.path])
    before = set(sys.modules)
    yield
    for name in set(sys.modules) - before:
        if name.startswith("lbd_fit"):
            del sys.modules[name]


def noisy(model, coords, params, seed=7, noise=NOISE):
    clean = model.evaluate(coords, params)
    return clean + noise * np.random.default_rng(seed).standard_normal(np.shape(clean))


def assert_recovered(result, truth, tolerance):
    """Each parameter within 5 of its reported errors and within `tolerance` (absolute) of the truth."""
    for name, true in truth.items():
        got, err = result.parameters[name], result.errors[name]
        assert abs(got - true) < tolerance, f"{name}: {got} vs {true}"
        assert abs(got - true) < 5 * err + 1e-12, f"{name}: {got} ± {err} vs {true}"


# ---- the built-in models recover known parameters ---------------------------------------------

CURVES = [
    ("line", {}, {"slope": 2.0, "intercept": -1.0}),
    ("exponential_decay", {}, {"amplitude": 3.0, "tau": 2.0, "offset": 0.5}),
    ("gaussian", {}, {"amplitude": 2.0, "centre": 4.0, "sigma": 0.7, "offset": 0.3}),
    ("gaussian", {}, {"amplitude": -1.0, "centre": 7.5, "sigma": 0.4, "offset": 2.0}),       # a dip
    ("lorentzian", {}, {"amplitude": -1.5, "centre": 6.0, "fwhm": 0.8, "offset": 1.0}),
    ("damped_sine", {}, {"amplitude": 1.2, "frequency": 0.8, "phase": 0.6, "tau": 4.0, "offset": 0.1}),
    ("polynomial", {"degree": 2}, {"c0": 0.5, "c1": -0.3, "c2": 0.05}),
    ("polynomial", {"degree": 3}, {"c0": 0.5, "c1": -0.3, "c2": 0.05, "c3": -0.004}),
    ("polynomial", {"degree": 4}, {"c0": 0.5, "c1": -0.3, "c2": 0.05, "c3": -0.004, "c4": 2e-4}),
    ("polynomial", {"degree": 5}, {"c0": 0.5, "c1": -0.3, "c2": 0.05, "c3": -0.004, "c4": 2e-4, "c5": -1e-5}),
    ("gaussian_sum", {"count": 3}, {"amplitude_1": 1.0, "centre_1": 2.0, "sigma_1": 0.3,
                                    "amplitude_2": 2.0, "centre_2": 5.0, "sigma_2": 0.4,
                                    "amplitude_3": 1.5, "centre_3": 8.0, "sigma_3": 0.5, "offset": 0.2}),
    ("lorentzian_sum", {"count": 2}, {"amplitude_1": 1.0, "centre_1": 3.0, "fwhm_1": 0.5,
                                      "amplitude_2": 0.7, "centre_2": 6.5, "fwhm_2": 0.8, "offset": -0.2}),
]


@pytest.mark.parametrize("name, options, truth", CURVES, ids=lambda v: v if isinstance(v, str) else None)
def test_each_curve_model_recovers_known_parameters(name, options, truth):
    import lbd_fit

    m = lbd_fit.model(name, **options)
    y = noisy(m, [X], [truth[p] for p in m.parameters])
    r = lbd_fit.fit_curve(m, X, y)
    assert_recovered(r, truth, tolerance=0.05)
    assert r.r_squared > 0.95 and r.n_points == len(X) and r.left_out == 0
    assert r.reduced_chi_squared == pytest.approx(NOISE ** 2, rel=0.2)          # the noise's variance
    assert r.fitted.shape == X.shape and np.allclose(r.residuals, y - r.fitted)
    # the settings make the same model again
    again = lbd_fit.model(r.settings["model"], **r.settings["options"])
    assert again.parameters == m.parameters


def test_a_2d_gaussian_with_rotation_is_fitted_as_an_image():
    import lbd_fit

    m = lbd_fit.model("gaussian_2d")
    xs, ys = np.linspace(-5, 5, 60), np.linspace(-4, 4, 50)
    truth = {"amplitude": 2.0, "x0": 0.5, "y0": -1.0, "sigma_x": 1.5, "sigma_y": 0.7, "angle": 0.5, "offset": 0.1}
    xx, yy = np.meshgrid(xs, ys)
    z = noisy(m, [xx, yy], [truth[p] for p in m.parameters])
    r = lbd_fit.fit_image(m, xs, ys, z, units={"x": "m", "y": "m", "value": "V"})
    assert_recovered(r, truth, tolerance=0.02)                    # within 5 of its errors too (review B8)
    assert r.fitted.shape == z.shape == (50, 60) and r.n_points == z.size and not r.notes
    assert r.units == {"amplitude": "V", "x0": "m", "y0": "m", "sigma_x": "m", "sigma_y": "m",
                       "angle": "rad", "offset": "V"}
    # coordinates of the values' shape give the same fit
    same = lbd_fit.fit_image(m, xx, yy, z)
    assert same.parameters == pytest.approx(r.parameters)


SPOT = {"amplitude": 2.0, "x0": 0.5, "y0": -1.0, "sigma_x": 1.5, "sigma_y": 0.7, "angle": 0.5, "offset": 0.1}


def spot(written, units=None, **keywords):
    """The fit of a spot made with the parameters `written` (the same spot can be written several ways)."""
    import lbd_fit

    m = lbd_fit.model("gaussian_2d")
    xs, ys = np.linspace(-5, 5, 60), np.linspace(-4, 4, 50)
    xx, yy = np.meshgrid(xs, ys)
    z = noisy(m, [xx, yy], [written[p] for p in m.parameters])
    return lbd_fit.fit_image(m, xs, ys, z, units=units or {"x": "m", "y": "m", "value": "V"}, **keywords)


@pytest.mark.parametrize("start", [
    {"sigma_x": 0.7, "sigma_y": 1.5, "angle": 0.5 - np.pi / 2},                # the axes swapped
    {"angle": 0.5 + 3 * np.pi},                                                 # turned by whole half turns
])
def test_a_2d_gaussian_is_written_one_way_angle_in_0_to_pi_and_sigma_x_the_larger(start):
    """Review A7: the same spot can be written several ways (the fit ends at the one nearest its
    start); the fit gives one: sigma_x ≥ sigma_y and the angle in [0, π)."""
    r = spot(SPOT, start=start)
    assert_recovered(r, SPOT, tolerance=0.02)
    assert 0 <= r.parameters["angle"] < np.pi and r.parameters["sigma_x"] >= r.parameters["sigma_y"]


def test_a_round_spot_says_its_angle_means_little_and_held_or_unequal_units_are_left_as_fitted():
    r = spot({**SPOT, "sigma_y": 1.5})
    assert r.notes == ["sigma_x and sigma_y are equal within their errors: the spot is round, so its angle means little."]
    held = spot({**SPOT, "angle": 0.0, "sigma_x": 0.7, "sigma_y": 1.5}, fixed={"angle": 0.0})
    assert held.parameters["sigma_x"] == pytest.approx(0.7, abs=0.02)          # its axes as held: not swapped
    apart = spot({**SPOT, "angle": 0.0, "sigma_x": 0.7, "sigma_y": 1.5}, units={"x": "s", "y": "m", "value": "V"},
                 start={"angle": 0.0})
    assert apart.parameters["sigma_x"] == pytest.approx(0.7, abs=0.02)         # each width keeps its axis's unit
    assert 0 <= apart.parameters["angle"] < np.pi


DECAYS = [
    ("exponential_decay", {"amplitude": 3.0, "tau": 2.0, "offset": 0.5}),
    ("damped_sine", {"amplitude": 1.2, "frequency": 0.8, "phase": 0.6, "tau": 4.0, "offset": 0.1}),
]


@pytest.mark.parametrize("start", [50.0, 1000.0])
@pytest.mark.parametrize("name, truth", DECAYS, ids=[d[0] for d in DECAYS])
def test_a_decay_far_from_x_0_is_counted_from_its_lowest_x(name, truth, start):
    """Review A2: a decay or a damped sine is counted from x_start, the lowest x fitted (kept in the
    result's settings), so far from x = 0 it gives the same parameters and errors as near it."""
    import lbd_fit

    y = noisy(lbd_fit.model(name, x_start=0.0), [X], list(truth.values()))
    near = lbd_fit.fit_curve(name, X, y)
    far = lbd_fit.fit_curve(name, X + start, y)                              # the same points, moved along x
    assert far.settings["options"] == {"x_start": start} and near.settings["options"] == {"x_start": 0.0}
    assert_recovered(far, truth, tolerance=0.05)
    for p in truth:
        assert far.parameters[p] == pytest.approx(near.parameters[p], rel=1e-4, abs=1e-6), p
        assert far.errors[p] == pytest.approx(near.errors[p], rel=1e-3), p
    assert far.notes[0] == f"x is counted from x_start = {start:.6g}, the lowest x fitted."
    again = lbd_fit.model(far.model, **far.settings["options"])                # the fit made again from its settings
    assert np.allclose(lbd_fit.curve(again, far.parameters, X + start), far.fitted)
    with pytest.raises(ValueError, match="x_start is a finite number"):
        lbd_fit.model(name, x_start="first")


def test_a_plane_background_is_fitted_as_an_image():
    import lbd_fit

    m = lbd_fit.model("plane")
    xs, ys = np.linspace(0, 2, 30), np.linspace(-1, 1, 20)
    xx, yy = np.meshgrid(xs, ys)
    truth = {"slope_x": 0.3, "slope_y": -0.2, "offset": 1.0}
    r = lbd_fit.fit_image(m, xs, ys, noisy(m, [xx, yy], list(truth.values())), units={"x": "s", "y": "V", "value": "A"})
    assert_recovered(r, truth, tolerance=0.01)
    assert r.units == {"slope_x": "A/s", "slope_y": "A/V", "offset": "A"}


def test_a_map_model_refuses_a_curve_and_a_curve_model_refuses_an_image():
    import lbd_fit

    with pytest.raises(lbd_fit.FitError, match="fits maps \\(2 coordinates\\); these data have 1 coordinate"):
        lbd_fit.fit_curve("plane", X, X)
    with pytest.raises(lbd_fit.FitError, match="fits curves \\(1 coordinate\\); these data have 2"):
        lbd_fit.fit_image("gaussian", X[:5], X[:4], np.zeros((4, 5)))


def test_a_curve_on_a_finer_axis_from_the_fitted_parameters():
    import lbd_fit

    fine = np.linspace(0, 10, 2001)
    drawn = lbd_fit.curve("gaussian", {"amplitude": 2, "centre": 4, "sigma": 0.5, "offset": 0}, fine)
    assert drawn.shape == fine.shape and drawn.max() == pytest.approx(2.0)
    with pytest.raises(lbd_fit.FitError, match="The parameters sigma of the model 'Gaussian' aren't given"):
        lbd_fit.curve("gaussian", {"amplitude": 2, "centre": 4, "offset": 0}, fine)


# ---- units ------------------------------------------------------------------------------------

@pytest.mark.parametrize("rule, expected", [
    ("value/x", "V/s"), ("1/x", "1/s"), ("value/x^2", "V/s^2"), ("x", "s"), ("rad", "rad"),
    ("value*x", "V*s"), ("1", ""),
    # brackets group (review A9): "/" divides by the next word or bracket
    ("value/(x)", "V/s"), ("value/(x*x)", "V/(s*s)"), ("1/(x/value)", "V/s"), ("(value/x)^2", "(V/s)^2"),
    ("value/x*x", "V*s/s"),
])
def test_a_parameters_unit_from_the_datas_units(rule, expected):
    from lbd_fit import unit_of

    assert unit_of(rule, {"x": "s", "value": "V"}) == expected


@pytest.mark.parametrize("rule, message", [("value/(x", r"a '\(' without its '\)'"), ("value)/x", r"a '\)' without its '\('")])
def test_a_unit_rule_with_brackets_that_dont_match_is_said(rule, message):
    from lbd_fit import unit_of

    with pytest.raises(ValueError, match=message):
        unit_of(rule, {"x": "s", "value": "V"})


def test_an_empty_unit_drops_out():
    from lbd_fit import unit_of

    assert unit_of("value/x", {"x": "", "value": "V"}) == "V"
    assert unit_of("1/x", {"x": "", "value": "V"}) == ""
    assert unit_of("value/x^2", {"x": "m/s", "value": "V"}) == "V/(m/s)^2"


def test_a_fits_units_follow_the_axis_and_the_values():
    import lbd_fit

    m = lbd_fit.model("damped_sine")
    truth = {"amplitude": 1.2, "frequency": 0.8, "phase": 0.6, "tau": 4.0, "offset": 0.1}
    r = lbd_fit.fit_curve(m, X, noisy(m, [X], list(truth.values())), units={"x": "s", "value": "V"})
    assert r.units == {"amplitude": "V", "frequency": "1/s", "phase": "rad", "tau": "s", "offset": "V"}
    assert [row["unit"] for row in r.rows()] == list(r.units.values())
    assert lbd_fit.fit_curve(m, X, noisy(m, [X], list(truth.values()))).units["frequency"] == ""


# ---- sweeps -----------------------------------------------------------------------------------

def sweep_data(seed=3):
    """Gaussians over x (axis 1), swept over a (3 values, axis 0) and b (4 values, axis 2): the
    amplitude follows a, the centre follows b."""
    import lbd_fit

    g = lbd_fit.model("gaussian")
    a, b = np.linspace(0, 1, 3), np.linspace(-1, 1, 4)
    values = np.empty((3, len(X), 4))
    for i in range(3):
        for j in range(4):
            values[i, :, j] = noisy(g, [X], [1 + a[i], 5 + b[j], 0.5, 0.0], seed=seed + 10 * i + j)
    return a, b, values


def test_a_sweep_gives_each_parameter_over_the_swept_axes():
    import lbd_fit

    a, b, values = sweep_data()
    done = []
    s = lbd_fit.fit_sweep("gaussian", X, values, axis=1, swept=[("a", a), ("b", b)],
                          units={"x": "s", "value": "V"}, progress=lambda k, n: done.append((k, n)))
    assert s.shape == (3, 4) and s.axis == 1
    for name in ("amplitude", "centre", "sigma", "offset"):
        assert s.parameters[name].shape == s.errors[name].shape == (3, 4)
    assert s.r_squared.shape == s.reduced_chi_squared.shape == s.n_points.shape == (3, 4)
    assert np.allclose(s.parameters["amplitude"], 1 + a[:, None], atol=0.02)
    assert np.allclose(s.parameters["centre"], 5 + b[None, :], atol=0.01)
    assert (s.n_points == len(X)).all() and not s.failed.any() and s.problems == []
    assert s.fitted.shape == values.shape and np.nanmax(np.abs(s.fitted - values)) < 6 * NOISE
    assert done[-1] == (12, 12) and len(done) == 12
    assert s.units["centre"] == "s"
    assert [row["name"] for row in s.rows((0, 0))] == ["amplitude", "centre", "sigma", "offset"]


def test_a_sweep_along_another_axis_and_with_an_x_per_curve():
    import lbd_fit

    a, b, values = sweep_data()
    along_last = np.moveaxis(values, 1, -1)                       # (3, 4, points)
    s = lbd_fit.fit_sweep("gaussian", X, along_last)              # axis -1 by default
    assert s.shape == (3, 4) and s.fitted.shape == along_last.shape
    xs = np.broadcast_to(X, along_last.shape)
    t = lbd_fit.fit_sweep("gaussian", xs, along_last)
    assert np.allclose(t.parameters["centre"], s.parameters["centre"])


def test_a_curve_that_cant_be_fitted_is_marked_with_its_position_and_the_others_are_fitted():
    import lbd_fit

    a, b, values = sweep_data()
    values[1, :, 2] = np.nan
    s = lbd_fit.fit_sweep("gaussian", X, values, axis=1, swept=[("a", a), ("b", b)])
    assert s.failed.sum() == 1 and s.failed[1, 2]
    assert np.isnan(s.parameters["centre"][1, 2]) and s.n_points[1, 2] == 0
    assert np.isnan(s.fitted[1, :, 2]).all()
    (problem,) = s.problems
    assert problem["index"] == (1, 2) and problem["at"] == "a = 0.5, b = 0.333333 (index (1, 2))"
    assert "no usable points" in problem["message"]
    assert np.isfinite(s.parameters["centre"][~s.failed]).all()


def test_a_fit_that_doesnt_converge_is_said_and_in_a_sweep_with_its_position(monkeypatch):
    import lbd_fit
    from lbd_fit import engine

    def gives_up(*args, **kwargs):
        raise RuntimeError("Optimal parameters not found: The maximum number of function evaluations is exceeded.")

    monkeypatch.setattr(engine.solver, "least", gives_up)
    with pytest.raises(lbd_fit.FitError, match="The fit didn't settle on a result.*other starting values or limits"):
        lbd_fit.fit_curve("line", X, X)
    a, b, values = sweep_data()
    s = lbd_fit.fit_sweep("gaussian", X, values, axis=1, swept=[("a", a), ("b", b)])
    assert s.failed.all() and len(s.problems) == 12
    assert s.problems[0]["at"] == "a = 0, b = -1 (index (0, 0))"
    assert "didn't settle" in s.problems[0]["message"]


def test_stop_during_a_sweep():
    import lbd_fit

    class Stopped(Exception):
        pass

    calls = []

    def check():
        calls.append(1)
        if len(calls) > 2:
            raise Stopped

    a, b, values = sweep_data()
    with pytest.raises(Stopped):
        lbd_fit.fit_sweep("gaussian", X, values, axis=1, check=check)
    assert len(calls) == 3


def test_a_sweep_refuses_what_it_cant_do():
    import lbd_fit

    with pytest.raises(lbd_fit.FitError, match="A sweep needs values over two or more axes"):
        lbd_fit.fit_sweep("gaussian", X, X)
    with pytest.raises(lbd_fit.FitError, match="A sweep fits curves"):
        lbd_fit.fit_sweep("plane", X, np.zeros((2, len(X))))
    with pytest.raises(lbd_fit.FitError, match="The fitted axis has 400 points, but x has 5"):
        lbd_fit.fit_sweep("gaussian", X[:5], np.zeros((2, len(X))))
    with pytest.raises(lbd_fit.FitError, match="There is no axis 2"):
        lbd_fit.fit_sweep("gaussian", X, np.zeros((2, len(X))), axis=2)


# ---- held parameters and bounds ---------------------------------------------------------------

def test_a_held_parameter_keeps_its_value_and_the_others_are_fitted():
    import lbd_fit

    m = lbd_fit.model("gaussian")
    truth = {"amplitude": 2.0, "centre": 4.0, "sigma": 0.7, "offset": 0.3}
    y = noisy(m, [X], list(truth.values()))
    r = lbd_fit.fit_curve(m, X, y, fixed={"offset": 0.3})
    assert r.parameters["offset"] == 0.3 and r.errors["offset"] == 0.0 and r.fixed == ("offset",)
    assert_recovered(r, {k: v for k, v in truth.items() if k != "offset"}, tolerance=0.02)
    assert [row["fixed"] for row in r.rows()] == [False, False, False, True]
    assert r.settings["fixed"] == {"offset": 0.3}
    # held at a wrong value, the others make up for it
    wrong = lbd_fit.fit_curve(m, X, y, fixed={"offset": 0.0})
    assert wrong.parameters["offset"] == 0.0 and wrong.r_squared < r.r_squared


def test_a_bound_limits_a_parameter_and_a_start_replaces_the_guess():
    import lbd_fit

    m = lbd_fit.model("gaussian")
    y = noisy(m, [X], [2.0, 4.0, 0.7, 0.3])
    r = lbd_fit.fit_curve(m, X, y, bounds={"centre": (None, 3.5)})
    assert r.parameters["centre"] <= 3.5 and r.parameters["centre"] == pytest.approx(3.5, abs=1e-3)
    assert r.settings["bounds"] == {"centre": [None, 3.5]}
    started = lbd_fit.fit_curve(m, X, y, start={"centre": 4.3, "sigma": 1.0})
    assert started.parameters["centre"] == pytest.approx(4.0, abs=0.01)
    assert started.settings["start"] == {"centre": 4.3, "sigma": 1.0}


@pytest.mark.parametrize("keywords, message", [
    ({"fixed": {"width": 1}}, "Held fixed names 'width', which the model 'Gaussian' doesn't have"),
    ({"bounds": {"sigma": (2, 1)}}, "The limits of sigma are 2 and 1: the lowest must be below the highest"),
    ({"start": {"centre": "middle"}}, "The starting value of 'centre' is 'middle', not a number"),
    ({"fixed": {"amplitude": 1, "centre": 4, "sigma": 1, "offset": 0}}, "Every parameter is held fixed"),
])
def test_wrong_held_parameters_bounds_and_starts_are_said(keywords, message):
    import lbd_fit

    with pytest.raises(lbd_fit.FitError, match=message):
        lbd_fit.fit_curve("gaussian", X, np.exp(-(X - 4) ** 2), **keywords)


# ---- bad input --------------------------------------------------------------------------------

def test_missing_values_are_left_out_and_counted():
    import lbd_fit

    m = lbd_fit.model("line")
    y = noisy(m, [X], [2.0, -1.0])
    y[[3, 50, 51]] = np.nan
    y[7] = np.inf
    r = lbd_fit.fit_curve(m, X, y)
    assert r.n_points == len(X) - 4 and r.left_out == 4
    assert "4 points with a missing or infinite value or coordinate left out." in r.notes
    assert np.isfinite(r.fitted).all()                    # the fitted curve on every point of x


@pytest.mark.parametrize("y, message", [
    (np.full(10, np.nan), "There are no usable points \\(10 missing or infinite\\)"),
    (np.array([1.0, 2.0, 3.0, np.nan]), "Too few points: 3 usable \\(1 missing or infinite\\), and the model has "
                                         "4 free parameters"),
    (np.array([1.0, 2.0, 3.0]) + 1j, "These values are complex numbers"),
])
def test_bad_input_is_said(y, message):
    import lbd_fit

    with pytest.raises(lbd_fit.FitError, match=message):
        lbd_fit.fit_curve("gaussian", np.arange(len(y), dtype=float), y)


def test_a_decay_fitted_to_noise_claims_no_certainty():
    """The covariance gave tau an error far below the number's own precision: it is missing, and said."""
    from lbd_fit import engine, models

    x = np.linspace(5.99e9, 6.01e9, 201)
    y = 0.02 * np.random.default_rng(5).standard_normal(201)
    r = engine.fit_curve("exponential_decay", x, y)
    for name in r.parameters:
        assert not r.errors[name] < 1e-13 * abs(r.parameters[name]), name
    assert engine.doubts(models.model("exponential_decay"), r, [x])


def test_a_curve_of_another_length_and_an_unknown_model_are_said():
    import lbd_fit

    with pytest.raises(lbd_fit.FitError, match="values over x of the same length"):
        lbd_fit.fit_curve("line", X, X[:-1])
    with pytest.raises(lbd_fit.FitError, match="There is no built-in model 'sinc'"):
        lbd_fit.fit_curve("sinc", X, X)
    with pytest.raises(ValueError, match="A polynomial's degree is 2 to 5, not 7"):
        lbd_fit.model("polynomial", degree=7)
    with pytest.raises(ValueError, match="The model 'gaussian' has no option degree"):
        lbd_fit.model("gaussian", degree=2)


def test_weights_give_an_absolute_reduced_chi_squared():
    import lbd_fit

    m = lbd_fit.model("line")
    y = noisy(m, [X], [2.0, -1.0], noise=0.1)
    r = lbd_fit.fit_curve(m, X, y, sigma=np.full(len(X), 0.1))
    assert r.reduced_chi_squared == pytest.approx(1.0, abs=0.2)
    assert r.settings["weighted"] is True


@pytest.mark.parametrize("scale, offset", [(1e-12, 0.0), (1e-9, 0.0), (1e-6, 0.0), (1e6, 0.0), (1e9, 0.0), (1e6, 5e9)])
@pytest.mark.parametrize("values_in", [1e-9, 1.0, 1e9])
def test_the_units_of_x_and_of_the_values_change_nothing(scale, offset, values_in):
    """The same curve with its x in seconds or in nanoseconds, its values in V or nV: the same fit (a step or a
    test made for numbers of about 1 would miss a width of 1e-9, or stop early beside a frequency of 5e9)."""
    import lbd_fit
    from lbd_fit import models

    for name, truth, along in (("gaussian", [2.0, 4.0, 0.7, 0.3], {"centre": 1, "sigma": 1}),
                               ("lorentzian", [-1.5, 6.0, 0.8, 1.0], {"centre": 1, "fwhm": 1}),
                               ("damped_sine", [1.2, 0.8, 0.6, 4.0, 0.1], {"frequency": -1, "tau": 1})):
        y = noisy(models.model(name).for_data([X]), [X], truth, noise=0.05)
        plain = lbd_fit.fit_curve(name, X, y)
        r = lbd_fit.fit_curve(name, X * scale + offset, y * values_in)
        for n, v in plain.parameters.items():
            by = scale ** along[n] if n in along else 1.0 if n == "phase" else values_in
            place = offset if n == "centre" else 0.0
            assert (r.parameters[n] - place) / by == pytest.approx(v, abs=0.01 * plain.errors[n] + 1e-6), (name, n)
            assert r.errors[n] / by == pytest.approx(plain.errors[n], rel=1e-2), (name, n)


def test_an_error_the_numbers_digits_cant_tell_is_missing_not_small():
    """A line over 10 kHz at 5 GHz: where it meets x = 0 can't be told, and isn't said to be."""
    import lbd_fit

    x = np.linspace(0.0, 1e4, 300) + 5e9
    y = 2e-3 * x - 1.0 + 0.05 * np.random.default_rng(0).standard_normal(300)
    r = lbd_fit.fit_curve("line", x, y)
    for name, true in (("slope", 2e-3), ("intercept", -1.0)):
        assert not np.isfinite(r.errors[name]) or abs(r.parameters[name] - true) < 5 * r.errors[name]


# ---- users' fit scripts -----------------------------------------------------------------------

def script(tmp_path, text, name="my_model.py"):
    path = tmp_path / name
    path.write_text(textwrap.dedent(text).lstrip(), encoding="utf-8")
    return path


GOOD = '''
"""Exponential rise"""
import numpy as np

def model(x, amplitude, rate):
    return amplitude * (1 - np.exp(-rate * x))

def guess(x, values):
    return {"amplitude": float(values.max()), "rate": 1 / float(x.max() - x.min())}

bounds = {"rate": (0, None)}
units = {"amplitude": "value", "rate": "1/x"}
'''


def test_a_users_curve_script_is_loaded_and_fitted(tmp_path):
    import lbd_fit

    m = lbd_fit.load_script(script(tmp_path, GOOD, "rise.py"))
    assert (m.name, m.title, m.parameters, m.dimensions) == ("rise", "Exponential rise", ("amplitude", "rate"), 1)
    assert m.bounds == {"rate": (0.0, None)} and m.source == str((tmp_path / "rise.py").resolve())
    y = noisy(m, [X], [2.5, 0.6])
    r = lbd_fit.fit_curve(m, X, y, units={"x": "s", "value": "V"})
    assert_recovered(r, {"amplitude": 2.5, "rate": 0.6}, tolerance=0.02)
    assert r.units == {"amplitude": "V", "rate": "1/s"}
    assert r.settings["model"] == "rise" and r.settings["script"] == m.source
    s = lbd_fit.fit_sweep(m, X, np.stack([y, 2 * y]))
    assert s.shape == (2,) and s.parameters["amplitude"] == pytest.approx([2.5, 5.0], abs=0.05)


def test_a_users_script_without_a_guess_starts_at_one(tmp_path):
    import lbd_fit

    m = lbd_fit.load_script(script(tmp_path, '''
        def model(x, a, b):
            return a * x + b
    '''))
    assert m.title == "my_model" and m.guess is None
    r = lbd_fit.fit_curve(m, X, noisy(m, [X], [2.0, -1.0]))
    assert r.parameters["a"] == pytest.approx(2.0, abs=0.01)
    assert "No guess: the parameters without a starting value started at 1." in r.notes
    assert r.units == {"a": "", "b": ""}


def test_a_users_map_script_and_a_script_of_three_coordinates(tmp_path):
    import lbd_fit

    ring = lbd_fit.load_script(script(tmp_path, '''
        import numpy as np
        title = "Ring"
        dimensions = 2

        def model(x, y, height, radius, width):
            r = np.hypot(x, y)
            return height * np.exp(-0.5 * ((r - radius) / width) ** 2)

        def guess(x, y, values):
            return [values.max(), 2.0, 0.5]
    ''', "ring.py"))
    assert ring.title == "Ring" and ring.dimensions == 2
    xs = np.linspace(-4, 4, 41)
    xx, yy = np.meshgrid(xs, xs)
    r = lbd_fit.fit_image(ring, xs, xs, noisy(ring, [xx, yy], [1.0, 2.5, 0.3]))
    assert_recovered(r, {"height": 1.0, "radius": 2.5, "width": 0.3}, tolerance=0.02)

    cube = lbd_fit.load_script(script(tmp_path, '''
        dimensions = 3

        def model(coords, a, b, c, d):
            return a * coords[0] + b * coords[1] + c * coords[2] + d

        def guess(coords, values):
            return [0, 0, 0, values.mean()]
    ''', "cube.py"))
    assert cube.coordinate_names() == ("x1", "x2", "x3")
    g = np.meshgrid(np.linspace(0, 1, 6), np.linspace(0, 2, 5), np.linspace(-1, 1, 4), indexing="ij")
    r = lbd_fit.fit(cube, g, noisy(cube, g, [1.0, -0.5, 0.25, 2.0]))
    assert_recovered(r, {"a": 1.0, "b": -0.5, "c": 0.25, "d": 2.0}, tolerance=0.03)
    assert r.fitted.shape == (6, 5, 4)


@pytest.mark.parametrize("text, line, what", [
    ("import numpy as np\ndef model(x, a)\n    return a * x\n", 2, "its Python can't be read"),
    ("import numpy as np\n\nraise RuntimeError('no data folder')\n", 3, "RuntimeError: no data folder"),
    ("import not_a_module_anywhere\n", 1, "ModuleNotFoundError"),
    ("def fit(x, a):\n    return a * x\n", None, "it has no function named model"),
    ("def model(x):\n    return x\n", 1, "model\\(\\) takes x and then at least one parameter; it takes only x\\."),
    ("def model(x, Rate):\n    return Rate * x\n", 1, "the parameter 'Rate' of model\\(\\) can't be a fit result's name: "
                                                       "a name is lowercase letters, digits and _"),
    ("def model(x, *p):\n    return x\n", 1, "model\\(\\) takes \\*p or \\*\\*p; name each parameter instead"),
    ("def model():\n    return 0\n", 1, "model\\(\\) takes x first; it takes only nothing"),
    ("dimensions = 2\ndef model(x, a):\n    return a * x\n", 2, "model\\(\\) takes x, y and then at least one parameter; it takes only x, a"),
    ("dimensions = 0\ndef model(x, a):\n    return a * x\n", 1, "dimensions is a whole number of 1 or more"),
    ("def model(x, a):\n    return a * x\n\ndef guess(x, values, extra):\n    return [1]\n", 4,
     "guess\\(\\) takes x, values only; it also takes extra"),
    ("def model(x, a):\n    return a * x\n\nbounds = {'b': (0, 1)}\n", 4, "bounds names 'b', which model\\(\\) doesn't take"),
    ("def model(x, a):\n    return a * x\n\nbounds = {'a': (1, 0)}\n", 4, "the lowest \\(1.0\\) must be below the highest"),
    ("def model(x, a):\n    return a * x\n\nunits = {'a': 3}\n", 4, "the unit of 'a' is a text"),
])
def test_a_broken_script_says_what_and_where(tmp_path, text, line, what):
    import lbd_fit

    path = script(tmp_path, text, "broken.py")
    with pytest.raises(lbd_fit.ScriptError, match=what) as caught:
        lbd_fit.load_script(path)
    assert caught.value.line == line and caught.value.path == str(path.resolve())
    where = f"{path.resolve()}, line {line}" if line else str(path.resolve())
    assert str(caught.value).startswith(f"The fit script {where}: ")


def test_a_missing_script_is_said(tmp_path):
    import lbd_fit

    with pytest.raises(lbd_fit.ScriptError, match="it can't be read"):
        lbd_fit.load_script(tmp_path / "gone.py")


FAILS_WHILE_FITTING = '''
import numpy as np

def model(x, a, b):
    if a > 10:
        raise ValueError("a is too large")
    return a * x + b

def guess(x, values):
    return [11, 0]
'''


def test_a_script_that_fails_while_fitting_says_where_and_for_which_curve(tmp_path):
    import lbd_fit

    m = lbd_fit.load_script(script(tmp_path, FAILS_WHILE_FITTING, "fails.py"))
    with pytest.raises(lbd_fit.ScriptError, match="model\\(\\) failed: ValueError: a is too large") as caught:
        lbd_fit.fit_curve(m, X, X)
    assert caught.value.line == 5
    with pytest.raises(lbd_fit.ScriptError, match="fitting the curve at t = 0 \\(index \\(0,\\)\\)") as caught:
        lbd_fit.fit_sweep(m, X, np.stack([X, X]), swept=[("t", np.array([0.0, 1.0]))])
    assert caught.value.line == 5

    bad_guess = lbd_fit.load_script(script(tmp_path, '''
        def model(x, a):
            return a * x

        def guess(x, values):
            return 1 / 0
    ''', "bad_guess.py"))
    with pytest.raises(lbd_fit.ScriptError, match="guess\\(\\) failed: ZeroDivisionError") as caught:
        lbd_fit.fit_curve(bad_guess, X, X)
    assert caught.value.line == 5


def test_a_script_whose_model_gives_wrong_values_is_said(tmp_path):
    import lbd_fit

    short = lbd_fit.load_script(script(tmp_path, '''
        def model(x, a):
            return a * x[:3]
    ''', "short.py"))
    with pytest.raises(lbd_fit.FitError, match="The model gives values of the shape \\(3,\\), not one per point"):
        lbd_fit.fit_curve(short, X, X)
    nan = lbd_fit.load_script(script(tmp_path, '''
        import numpy as np
        def model(x, a):
            return np.log(a - 2) * x
    ''', "nan.py"))
    with pytest.raises(lbd_fit.FitError, match="The model gives missing or infinite values at the starting values \\(a = 1\\)"):
        lbd_fit.fit_curve(nan, X, X)
    wrong_guess = lbd_fit.load_script(script(tmp_path, '''
        def model(x, a, b):
            return a * x + b
        def guess(x, values):
            return [1]
    ''', "wrong_guess.py"))
    with pytest.raises(lbd_fit.FitError, match="The guess gives 1 starting values; the model has 2 parameters"):
        lbd_fit.fit_curve(wrong_guess, X, X)


# ---- what a script may bring besides a model (plan 42) --------------------------------------------

DECAY = """
    import numpy as np

    def model(x, amplitude, tau, offset):
        return amplitude * np.exp(-x / tau) + offset

    def guess(x, values):
        return [values[0] - values[-1], 3.0, values[-1]]
"""


def test_a_scripts_own_fit_is_used_as_it_is_with_its_errors(tmp_path):
    """Points far off pull least squares away; the script's robust fit isn't fitted again after."""
    import lbd_fit

    own = DECAY + """
    from scipy.optimize import least_squares

    def fit(x, values, start):
        p = least_squares(lambda p: model(x, *p) - values, list(start.values()), loss="soft_l1", f_scale=0.05).x
        return {"amplitude": (p[0], 0.5), "tau": (p[1], 0.25), "offset": p[2]}
    """
    plain, robust = (lbd_fit.load_script(script(tmp_path, t, n)) for t, n in ((DECAY, "plain.py"), (own, "robust.py")))
    y = noisy(plain, [X], [3.0, 2.0, 0.5])
    y[::20] += 3.0
    a, b = lbd_fit.fit_curve(plain, X, y), lbd_fit.fit_curve(robust, X, y)
    assert abs(a.parameters["offset"] - 0.5) > 0.05 and b.parameters["offset"] == pytest.approx(0.5, abs=0.02)
    assert b.parameters["tau"] == pytest.approx(2.0, abs=0.05)
    assert (b.errors["amplitude"], b.errors["tau"]) == (0.5, 0.25) and np.isnan(b.errors["offset"])
    assert b.fitted == pytest.approx(robust.evaluate([X], list(b.parameters.values())))
    assert b.r_squared == pytest.approx(1 - np.sum(b.residuals ** 2) / np.sum((y - y.mean()) ** 2))


def own_fit(tmp_path, body, takes="", name="own.py"):
    import lbd_fit

    return lbd_fit.load_script(script(tmp_path, f"def model(x, a, b):\n    return a * x + b\n\ndef fit(x, values, start{takes}):\n    {body}\n", name))


@pytest.mark.parametrize("body, error, what", [
    ("return {'a': 1}", "ScriptError", r"fit\(\) gives no b \(it gives a\)"),
    ("return {'a': 1, 'b': 2, 'c': 3}", "ScriptError", r"fit\(\) gives c, which model\(\) doesn't take"),
    ("return [1, 2]", "ScriptError", r"fit\(\) returns its results by name"),
    ("return {'a': 'x', 'b': 2}", "ScriptError", r"fit\(\) gives 'x' for a, not a number"),
    ("return {'a': (1, -1), 'b': 2}", "ScriptError", "an error isn't negative"),
    ("return {'a': float('nan'), 'b': 2}", "FitError", "found no number for a"),
    ("return {'a': 1, 'b': 2}, [[1]]", "ScriptError", r"covariance has the shape \(1, 1\), not \(2, 2\)"),
    ("raise ValueError('no dip here')", "ScriptError", r"line 5: fit\(\) failed: ValueError: no dip here"),
])
def test_what_a_scripts_fit_gives_is_checked(tmp_path, body, error, what):
    import lbd_fit

    with pytest.raises(getattr(lbd_fit, error), match=what):
        lbd_fit.fit_curve(own_fit(tmp_path, body), X, X)


def test_held_and_limited_parameters_reach_a_scripts_fit_or_are_refused(tmp_path):
    import lbd_fit

    deaf = own_fit(tmp_path, "return {'a': 1, 'b': 2}")
    with pytest.raises(lbd_fit.FitError, match="can't hold a parameter"):
        lbd_fit.fit_curve(deaf, X, X, fixed={"b": 1.0})
    with pytest.raises(lbd_fit.FitError, match="can't limit a parameter"):
        lbd_fit.fit_curve(deaf, X, X, bounds={"b": (0, None)})
    hears = own_fit(tmp_path, "assert limits == {'a': (0.0, None), 'b': (None, None)}; return {'a': start['a'] + 1, **fixed}",
                    ", *, fixed, limits", "hears.py")
    r = lbd_fit.fit_curve(hears, X, X, fixed={"b": 4.0}, bounds={"a": (0, None)}, start={"a": 2.0})
    assert r.parameters == {"a": 3.0, "b": 4.0} and r.fixed == ("b",) and r.errors["b"] == 0
    changes = own_fit(tmp_path, "return {'a': 1, 'b': 2}", ", *, fixed", "changes.py")
    with pytest.raises(lbd_fit.FitError, match="b is held at 4, and the script's fit changed it to 2"):
        lbd_fit.fit_curve(changes, X, X, fixed={"b": 4.0})
    outside = own_fit(tmp_path, "return {'a': 1, 'b': 2}", ", *, limits", "outside.py")
    with pytest.raises(lbd_fit.FitError, match="gives b = 2, outside its limits"):
        lbd_fit.fit_curve(outside, X, X, bounds={"b": (3, None)})


def test_a_scripts_random_numbers_are_made_again_from_the_seed(tmp_path):
    import lbd_fit

    m = own_fit(tmp_path, "return {'a': rng.normal(), 'b': 0}", ", *, rng")
    one, two = (lbd_fit.fit_curve(m, X, X, rng=np.random.default_rng(5)).parameters["a"] for _ in range(2))
    assert one == two != lbd_fit.fit_curve(m, X, X, rng=np.random.default_rng(6)).parameters["a"]


def test_complex_values_are_fitted_in_both_parts_together(tmp_path):
    """A phase that only the two parts together tell; a real script on them, or this one on real values, is said."""
    import lbd_fit

    m = lbd_fit.load_script(script(tmp_path, """
        import numpy as np
        values = "complex"

        def model(x, size, rate, phase):
            return size * np.exp(1j * (rate * x + phase))

        def guess(x, values):
            return [abs(values).mean(), np.polyfit(x, np.unwrap(np.angle(values)), 1)[0], np.angle(values[0])]
    """))
    rng = np.random.default_rng(3)
    truth = {"size": 1.5, "rate": 0.8, "phase": 0.4}
    pulls = []
    for _ in range(40):
        z = m.evaluate([X], list(truth.values())) + 0.05 * (rng.standard_normal(X.size) + 1j * rng.standard_normal(X.size))
        r = lbd_fit.fit_curve(m, X, z)
        assert_recovered(r, truth, tolerance=0.02)
        pulls += [(r.parameters[n] - v) / r.errors[n] for n, v in truth.items()]
    assert 0.8 < np.std(pulls) < 1.2                         # the errors are as large as the scatter
    assert r.reduced_chi_squared == pytest.approx(0.05 ** 2, rel=0.2) and np.iscomplexobj(r.fitted)
    with pytest.raises(lbd_fit.FitError, match="fits complex values; these are real"):
        lbd_fit.fit_curve(m, X, X)
    with pytest.raises(lbd_fit.FitError, match="this model fits real values"):
        lbd_fit.fit_curve("line", X, z)
    forgot = lbd_fit.load_script(script(tmp_path, "def model(x, a):\n    return a * 1j * x\n", "forgot.py"))
    with pytest.raises(lbd_fit.FitError, match='write values = "complex" in the script'):
        lbd_fit.fit_curve(forgot, X, X)


SETTINGS = """
    titles = {"rate": "Rate", "lifetime": "Lifetime"}
    units = {"lifetime": "x"}
    settings = {
        "order": {"title": "Order", "default": 1, "min": 1, "max": 3},
        "shape": {"choices": {"round": "Round", "flat": "Flat"}, "default": "round", "help": "Which one"},
        "scale": {"default": 1.0}, "quick": {"default": True},
    }

    def model(x, rate, level, *, order, scale):
        return rate * scale * x ** order + level

    def derived(rate, level, *, at):
        return {"lifetime": 1 / rate, "total": 40 * rate + level, "per_power": rate / at["power"]}

    def check(x, values, parameters, errors, *, shape):
        return {"warnings": ["steep"] if parameters["rate"] > 1.5 else None, "notes": f"shape {shape}, lifetime {parameters['lifetime']:.1f}"}
"""


def test_settings_derived_numbers_and_the_scripts_own_warnings(tmp_path):
    import lbd_fit
    from lbd_fit.scripts import Place, with_settings

    m = lbd_fit.load_script(script(tmp_path, SETTINGS))
    assert m.settings["order"] == {"title": "Order", "default": 1, "type": "integer", "minimum": 1, "maximum": 3}
    assert m.settings["shape"]["oneOf"] == [{"const": "round", "title": "Round"}, {"const": "flat", "title": "Flat"}]
    assert [m.settings[n]["type"] for n in ("scale", "quick")] == ["number", "boolean"]
    chosen = with_settings(m, {"order": 2, "shape": "flat", "of_another_script": 3}).with_given(at=Place(power=4.0))
    y = noisy(chosen, [X], [2.0, 1.0])
    r = lbd_fit.fit_curve(chosen, X, y, units={"x": "s"})
    assert r.parameters["rate"] == pytest.approx(2.0, abs=0.01) and r.warnings == ["steep"]
    assert "shape flat, lifetime 0.5" in r.notes and r.units["lifetime"] == "s"
    assert r.derived["per_power"] == pytest.approx(r.parameters["rate"] / 4)
    assert r.derived_errors["lifetime"] == pytest.approx(r.errors["rate"] / r.parameters["rate"] ** 2, rel=1e-3)
    assert r.settings["script_settings"]["order"] == 2
    assert "steep" in lbd_fit.engine.doubts(chosen, r, [X])
    # the two depend on each other: the error of their sum isn't that of two numbers that don't
    apart = np.hypot(40 * r.errors["rate"], r.errors["level"])
    tries = [lbd_fit.fit_curve(chosen, X, noisy(chosen, [X], [2.0, 1.0], seed=s)).derived["total"] for s in range(200)]
    assert r.derived_errors["total"] == pytest.approx(np.std(tries), rel=0.2) and r.derived_errors["total"] < 0.8 * apart
    with pytest.raises(lbd_fit.ScriptError, match="no place on an axis called 'power' \\(it has none here\\)"):
        lbd_fit.fit_curve(m, X, y)
    s = lbd_fit.fit_sweep(m, X, np.stack([y, y]), swept=[("power", [1.0, 2.0])])
    assert s.parameters["per_power"][0] == pytest.approx(2 * s.parameters["per_power"][1]) and "steep (2 of 2 curves)" in s.notes
    for bad, why in (({"order": 7}, "7 is above 3"), ({"shape": "odd"}, "'odd' isn't one of 'round', 'flat'"), ({"quick": 1}, "1 isn't True or False")):
        with pytest.raises(lbd_fit.ScriptError, match=why):
            with_settings(m, bad)


def test_a_derived_numbers_error_without_a_covariance(tmp_path):
    """A script's own fit that gives errors only: a number of one parameter has an error, one of two hasn't, unless
    the fit gives it or the covariance."""
    import lbd_fit

    text = "def model(x, a, b):\n    return a * x + b\n\ndef derived(a, b):\n    return {'twice': 2 * a, 'sum': a + b}\n\n"
    def errors(returned, name):
        r = lbd_fit.fit_curve(lbd_fit.load_script(script(tmp_path, text + f"def fit(x, values, start):\n    return {returned}\n", name)), X, X)
        return r.derived_errors
    e = errors("{'a': (1, 0.1), 'b': (0, 0.2)}", "a.py")
    assert e["twice"] == pytest.approx(0.2) and np.isnan(e["sum"])
    assert errors("{'a': (1, 0.1), 'b': (0, 0.2), 'sum': (1, 0.05)}", "b.py")["sum"] == 0.05
    assert errors("({'a': 1, 'b': 0}, [[0.01, -0.01], [-0.01, 0.04]])", "c.py")["sum"] == pytest.approx(np.sqrt(0.03))


@pytest.mark.parametrize("text, what", [
    ("settings = [1]\ndef model(x, a):\n    return a * x\n", "settings is a dict"),
    ("settings = {'n': {'title': 'N'}}\ndef model(x, a):\n    return a * x\n", "the setting 'n': write"),
    ("settings = {'n': {'default': 1, 'step': 2}}\ndef model(x, a):\n    return a * x\n", "it has no 'step'"),
    ("settings = {'n': {'default': 9, 'max': 5}}\ndef model(x, a):\n    return a * x\n", "the default 9 is above 5"),
    ("settings = {'n': {'default': 'c', 'choices': ['a', 'b']}}\ndef model(x, a):\n    return a * x\n", "isn't one of its choices"),
    ("settings = {'at': {'default': 1}}\ndef model(x, a):\n    return a * x\n", "names of the plugin's own"),
    ("settings = {'n': {'default': 1}}\ndef model(x, a, n):\n    return a * x\n", r"takes the setting n as a parameter; write it after a \*"),
    ("def model(x, a, *, n):\n    return a * x\n", "takes n after the \\*, which isn't one of the script's settings"),
    ("def model(x, a):\n    return a * x\ndef derived(b):\n    return {}\n", r"derived\(\) takes parameters of model\(\) by their names \(a\), not b"),
    ("values = 'imaginary'\ndef model(x, a):\n    return a * x\n", "values is \"real\" or \"complex\""),
    ("places = ['b']\ndef model(x, a):\n    return a * x\n", "places is a list of parameters of model"),
    ("titles = {'b': 'B'}\ndef model(x, a):\n    return a * x\n", "titles names 'b'"),
    ("fit = 3\ndef model(x, a):\n    return a * x\n", "fit is not a function"),
])
def test_what_a_script_brings_is_checked_when_it_is_read(tmp_path, text, what):
    import lbd_fit

    with pytest.raises(lbd_fit.ScriptError, match=what):
        lbd_fit.load_script(script(tmp_path, text, "wrong.py"))


def test_what_a_scripts_parameters_are_gives_the_built_in_models_warnings(tmp_path):
    import lbd_fit

    m = lbd_fit.load_script(script(tmp_path, """
        import numpy as np
        places, widths, heights = ["middle"], "wide", ("high",)

        def model(x, high, middle, wide):
            return high * np.exp(-((x - middle) / wide) ** 2)

        def guess(x, values):
            return [1.0, 12.0, 4.0]
    """))
    r = lbd_fit.fit_curve(m, X, noisy(m, [X], [1.0, 12.0, 4.0]))
    assert "middle is outside the data" in lbd_fit.engine.doubts(m, r, [X])


def test_the_readmes_scripts_work_as_written(tmp_path):
    import re

    import lbd_fit
    from lbd_fit.scripts import with_settings

    blocks = [b for b in re.findall(r"```python\n(.*?)```", (PLUGIN / "README.md").read_text(encoding="utf-8"), re.S) if "def model(" in b]
    rise, turning = (lbd_fit.load_script(script(tmp_path, b, f"s{k}.py")) for k, b in enumerate(blocks))
    assert_recovered(lbd_fit.fit_curve(rise, X, noisy(rise, [X], [2.5, 0.6])), {"amplitude": 2.5, "rate": 0.6}, tolerance=0.02)
    right = with_settings(turning, {"direction": "right"})
    z = right.evaluate([X], [1.5, 0.4]) + 0.01 * np.random.default_rng(1).standard_normal(X.size)
    r = lbd_fit.fit_curve(right, X, z, units={"x": "s"})
    assert_recovered(r, {"size": 1.5, "rate": 0.4}, tolerance=0.01)
    assert r.derived["turn"] == pytest.approx(2 * np.pi / 0.4, rel=0.01) and r.units["turn"] == "s"
    assert r.warnings == ["less than one turn"]


@pytest.mark.parametrize("nearly", [0.0, 1e-17, 4.5e-16, 1e-19, -1e-22, 1e-40, 1e-300])
def test_a_value_that_is_zero_but_for_rounding_is_fitted_as_a_zero_is(nearly):
    """Steps of such a value's own size do nothing: it stayed where it was, without an error."""
    from lbd_fit import engine

    x = np.linspace(-1.0, 1.0, 50)
    y = 2 * x + 0.3 + 0.01 * np.random.default_rng(1).normal(size=50)
    got = engine.fit("line", [x], y, start={"intercept": nearly})
    assert got.parameters["intercept"] == pytest.approx(0.3, abs=0.01) and 0 < got.errors["intercept"] < 0.01

    xx, yy = np.meshgrid(np.linspace(0, 10, 101), np.linspace(-2, 2, 31))       # a spot that isn't turned: its angle ends there
    spot = 0.1 + 1.5 * np.exp(-0.5 * (((xx - 5) / 1.2) ** 2 + ((yy - 0.5) / 0.6) ** 2))
    got = engine.fit("gaussian_2d", [xx, yy], spot, start={"angle": nearly})
    assert all(np.isfinite(e) for e in got.errors.values()) and not got.notes
