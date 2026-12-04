"""lbd.plugins.version: `requires_lbd` (a small part of Python's version rules); a development
build counts as the release it leads to."""

import pytest

from lbd.plugins import version as v


@pytest.mark.parametrize("text, release", [
    ("3.2.0", (3, 2, 0)), ("3.2.0-dev", (3, 2, 0)), ("3.2.0.dev0", (3, 2, 0)),
    ("3.2.0-dev+abc1234", (3, 2, 0)), ("3.2.0-dev+abc1234.modified", (3, 2, 0)), ("v3.1.1", (3, 1, 1)),
    ("3.2", (3, 2, 0)), ("hello", None), ("3.2.0rc1", None), (None, None),
])
def test_release_of(text, release):
    assert v.release_of(text) == release


@pytest.mark.parametrize("spec, version, ok", [
    (">=3.1", "3.1.0", True), (">=3.1", "3.0.9", False), (">=3.2", "3.2.0-dev", True),
    ("<4", "3.9.9", True), ("<4", "4.0.0", False), ("==3.2", "3.2.0", True), ("==3.2", "3.2.1", False),
    ("~=3.2", "3.9.0", True), ("~=3.2", "4.0.0", False), ("~=3.2", "3.1.9", False),
    ("~=3.2.1", "3.2.5", True), ("~=3.2.1", "3.3.0", False),
    (">=3.1, <4", "3.5.0", True), (">=3.1,<3.5", "3.5.0", False), ("!=3.2.0", "3.2.0-dev", False),
])
def test_fits(spec, version, ok):
    assert v.fits(spec, version) is ok


def test_a_development_build_counts_as_its_release():
    """3.2.0-dev is 3.2.0 here: a plugin written for the coming release loads on its dev builds
    (the viewer's update check orders 3.2.0-dev before 3.2.0; plugins don't)."""
    assert v.fits(">=3.2", "3.2.0-dev") and v.fits(">=3.2.0", "3.2.0.dev0+abc")
    assert v.fits("<3.2", "3.2.0-dev") is False
    assert v.fits(">=3.2", v.lbd_version()) is v.fits(">=3.2", v.lbd_version().replace("-dev", ""))


@pytest.mark.parametrize("spec", ["", "3.2", ">=3.2rc1", ">=3.*", "~=3", ">= three", "=>3.2"])
def test_a_spec_lbd_doesnt_read_is_refused_with_the_reason(spec):
    with pytest.raises(ValueError):
        v.parse_spec(spec)


def test_requires_lbd_problem_says_what_and_what_to_do():
    assert v.requires_lbd_problem("lbd-fit 1.2.0", ">=3.1", "3.2.0") is None
    text = v.requires_lbd_problem("lbd-fit 1.2.0", ">=3.3", "3.2.0-dev")
    assert text.startswith("lbd-fit 1.2.0 needs LBD >=3.3; this is LBD 3.2.0-dev.")
    assert "requires_lbd" in v.requires_lbd_problem("lbd-fit 1.2.0", "3.3", "3.2.0")


def test_python_fits():
    assert v.python_fits(">=3.9", (3, 12, 1)) and not v.python_fits(">=3.13", (3, 12, 1))
    assert v.python_fits("==3.12", (3, 12, 4)) and not v.python_fits("!=3.12", (3, 12, 4))


@pytest.mark.parametrize("text, ok", [("1.0.0", True), ("0.1", True), ("1.0.0rc1", True), ("2.0.post1", True),
                                      ("1.0.0.dev3", True), ("1.0+local.1", True), ("one", False), ("1..0", False)])
def test_plugin_versions_follow_pythons_rules(text, ok):
    assert v.is_plugin_version(text) is ok
