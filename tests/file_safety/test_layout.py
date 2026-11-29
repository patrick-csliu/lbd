"""The suite's own layout: every part keeps to its folder, so lanes built side by side never meet."""

from pathlib import Path

HERE = Path(__file__).parent
PARTS = {"python", "matlab_julia", "viewer", "together"}


def test_tests_live_in_their_parts():
    loose = [p.name for p in HERE.glob("test_*.py") if p.name != "test_layout.py"]
    assert not loose, f"put these in one of {sorted(PARTS)}: {loose}"
    unknown = [p.name for p in HERE.iterdir() if p.is_dir() and not p.name.startswith((".", "_")) and p.name not in PARTS]
    assert not unknown, f"unknown parts {unknown}; known: {sorted(PARTS)}"
