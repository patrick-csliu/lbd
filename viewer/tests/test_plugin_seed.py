"""Plan 30e step 15 (lane 3e): random numbers with a saved seed. A contribution that declares
`random = true` gets `ctx.rng`, seeded with a seed LBD chooses (or the one asked for) and hands back
with the result, so the same data, parameters and seed give the same numbers again."""

import numpy as np
import pytest

import lbd.plugins as lp
from lbd_viewer.plugin_host import SEED_MAX, CallRefused, PluginFailure, UnknownContribution
from lbd_viewer.server import AppState

from plugin_helpers import TEST_PLUGINS, make_plugin

DEMO = TEST_PLUGINS / "lbd-demo"


@pytest.fixture()
def host(cfg, tmp_path):
    make_plugin(tmp_path / "plugins", "lbd-norandom", """
    def noise(grid=None, ctx=None):
        return grid.with_values(grid.a + ctx.rng.standard_normal(grid.a.shape))
""", """
        [[contributions.operations]]
        name = "noise"
        title = "Noise without random"
        function = "PACKAGE.calls:noise"
        """, name="No random")
    state = AppState(cfg, token="t")
    state.plugins.use_options(dev_folders=[DEMO, *(tmp_path / "plugins").glob("*")])
    yield state.plugins.host
    state.close()


def grid():
    return lp.Grid(a=np.zeros((2, 5)), x=np.arange(5.0), value=lp.Quantity("v"), xq=lp.Quantity("x"))


def noise(host, seed=None):
    r = host.call("lbd-demo", "operations/add_noise", {"scale": 1.0}, {"grid": grid()}, seed=seed)
    return r, np.asarray(r.value.a)


def test_the_same_seed_gives_the_same_numbers(host):
    r1, a1 = noise(host, seed=42)
    r2, a2 = noise(host, seed=42)
    _, a3 = noise(host, seed=43)
    assert r1.seed == r2.seed == 42 and np.array_equal(a1, a2) and not np.array_equal(a1, a3)
    assert np.array_equal(a1, np.random.default_rng(42).standard_normal((2, 5)))


def test_lbd_chooses_a_seed_and_hands_it_back(host):
    r, a = noise(host)
    assert isinstance(r.seed, int) and 0 <= r.seed < SEED_MAX
    assert r.extras()["seed"] == r.seed
    _, again = noise(host, seed=r.seed)
    assert np.array_equal(a, again)


@pytest.mark.parametrize("seed", [-1, SEED_MAX, 1.5, "7", True])
def test_a_seed_that_isnt_a_whole_number_in_range_is_refused(host, seed):
    with pytest.raises(CallRefused, match="a seed is a whole number"):
        noise(host, seed=seed)


def test_without_random_there_is_no_seed_and_no_rng(host):
    with pytest.raises(UnknownContribution, match="random = true"):
        host.call("lbd-norandom", "operations/noise", {}, {"grid": grid()}, seed=1)
    with pytest.raises(PluginFailure, match="random = true"):
        host.call("lbd-norandom", "operations/noise", {}, {"grid": grid()})
